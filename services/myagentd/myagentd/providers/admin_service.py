"""Servizio admin di provider, credenziali, test/probe e catalogo modelli (B-05).

Regole:

- le chiavi sono write-only: si salvano solo `masked`/`fingerprint` in
  `credentials`; il segreto va cifrato nel vault (`credential_secrets`). Nessuna
  funzione di questo modulo restituisce il valore completo;
- l'AAD del vault lega il ciphertext a workspace/provider/credenziale/versione;
- la rotazione di una chiave crea una nuova versione nel vault e dismette la
  precedente (resta decifrabile finché non eliminata);
- `test`/`probe` con adapter reali richiedono `consent=true` (traffico di rete);
  l'adapter `fake` no (nessuna rete);
- gli errori dei provider sono classificati (`ErrorClass`) e aggiornano
  `state`/`cooldown` della credenziale e `health` del provider; nessun messaggio
  di errore contiene segreti (redatto con il `Redactor` di processo);
- ETag forte = `"<version>"`; PATCH/DELETE richiedono `If-Match` (412 se manca o
  non corrisponde);
- selezione/pool/lease/failover/quota/ledger sono B-06: qui non si sceglie una
  credenziale per una richiesta di chat.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from myagentd.auth.tokens import AuthContext
from myagentd.core.decimals import decimal_str, to_decimal
from myagentd.core.errors import AppError, not_found, validation_error
from myagentd.core.ids import new_id
from myagentd.core.logging import iso_z, utc_now
from myagentd.core.netguard import validate_provider_base_url
from myagentd.core.pagination import clamp_limit, decode_cursor, encode_cursor
from myagentd.core.redaction import Redactor, default_redactor, fingerprint_secret, mask_secret
from myagentd.core.settings import Settings
from myagentd.db.models import (
    Credential,
    ModelEntry,
    Provider,
    QuotaGroup,
    UsageEvent,
)
from myagentd.db.repositories import AuditRepository, CredentialRepository
from myagentd.pool.manager import WINDOW_SECONDS, CredentialPool, quota_group_consumption
from myagentd.providers.adapters import (
    AdapterCall,
    FakeAdapter,
    ProviderAdapter,
    monotonic_ms,
)
from myagentd.providers.registry import AdapterRegistry
from myagentd.providers.types import (
    ChatMessage,
    CompletionRequest,
    ErrorClass,
    ModelInfo,
    ProviderError,
)
from myagentd.secrets.errors import VaultError, VaultLockedError, VaultUnavailableError
from myagentd.secrets.repository import CredentialSecretRepository
from myagentd.secrets.vault import Vault

STRATEGIES: tuple[str, ...] = ("priority", "round_robin", "weighted_round_robin", "least_used", "sticky")
AUTH_SCHEMES: tuple[str, ...] = ("bearer", "x-api-key", "x-goog-api-key", "none")
_CONSUMABLE_ERRORS = frozenset(
    {
        ErrorClass.AUTH,
        ErrorClass.QUOTA,
        ErrorClass.BUDGET,
        ErrorClass.RATE_LIMIT,
        ErrorClass.SERVER,
        ErrorClass.TIMEOUT,
        ErrorClass.NETWORK,
        ErrorClass.UNAVAILABLE,
    }
)
_DEFAULT_COOLDOWN_SECONDS = 30.0
_AUTH_QUARANTINE: frozenset[ErrorClass] = frozenset({ErrorClass.AUTH, ErrorClass.QUOTA, ErrorClass.BUDGET})


def _parse_dt(value: object) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        dt = value
    else:
        try:
            dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError as exc:
            raise validation_error("Data/ora non valida (usare ISO 8601 UTC).") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _opt_int(value: object, field: str, *, minimum: int = 0) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise validation_error(f"`{field}` deve essere un intero.")
    if value < minimum:
        raise validation_error(f"`{field}` deve essere >= {minimum}.")
    return int(value)


class ProviderAdminService:
    def __init__(
        self,
        *,
        settings: Settings,
        vault: Vault,
        registry: AdapterRegistry,
        redactor: Redactor | None = None,
        http_transport: Any = None,
        pool: CredentialPool | None = None,
    ) -> None:
        self.settings = settings
        self.vault = vault
        self.registry = registry
        self.redactor = redactor or default_redactor
        self.http_transport = http_transport  # iniettabile nei test (httpx.MockTransport)
        self.pool = pool

    # =====================================================================
    # Helper
    # =====================================================================
    @staticmethod
    def etag_for(version: int) -> str:
        return f'"{version}"'

    def check_if_match(self, version: int, if_match: str | None) -> None:
        if if_match is None or not if_match.strip():
            raise AppError(
                "precondition_failed",
                status=412,
                detail="Header If-Match obbligatorio per questa operazione.",
                action="Leggi la risorsa, prendi l'ETag corrente e invialo in If-Match.",
                errors=[{"field": "header.If-Match", "message": "obbligatorio", "type": "missing"}],
            )
        tokens = [part.strip() for part in if_match.split(",")]
        accepted = {self.etag_for(version), str(version), "*"}
        if not any(token in accepted for token in tokens):
            raise AppError(
                "precondition_failed",
                status=412,
                detail="If-Match non corrisponde all'ETag corrente: la risorsa è stata modificata.",
                action="Rileggi la risorsa e riprova con l'ETag aggiornato.",
            )

    def _audit(
        self,
        session: Session,
        *,
        actor: AuthContext,
        action: str,
        target_type: str,
        target_id: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        AuditRepository(session, redactor=self.redactor).append(
            workspace_id=actor.workspace_id,
            actor_type="device",
            actor_id=actor.device_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            details=details or {},
        )

    def _vault(self, action: Any) -> Any:
        try:
            return action()
        except VaultLockedError as exc:
            raise AppError(
                "internal_error",
                status=503,
                detail="Il vault dei segreti è bloccato: impossibile leggere o salvare la chiave.",
                action="Riavvia myagentd con il keyring sbloccato o con la passphrase del vault, poi riprova.",
            ) from exc
        except VaultUnavailableError as exc:
            raise AppError(
                "internal_error",
                status=503,
                detail="Il vault dei segreti non è disponibile.",
                action="Abilita il vault (keyring o passphrase) nella configurazione e riavvia.",
            ) from exc
        except VaultError as exc:
            raise AppError(
                "internal_error",
                status=503,
                detail="Errore del vault dei segreti.",
                action="Controlla i log del servizio (redatti) e la diagnostica.",
            ) from exc

    def _adapter_for(self, provider: Provider) -> ProviderAdapter:
        try:
            return self.registry.get(provider.kind)
        except ProviderError as exc:
            raise validation_error(f"Provider con tipo non supportato: {provider.kind}") from exc

    def _call_for(self, provider: Provider, secret: str | None) -> AdapterCall:
        return AdapterCall(
            secret=secret,
            base_url=provider.base_url,
            auth_scheme=provider.auth_scheme,
            options=provider.adapter_options or {},
            timeout=self.settings.provider_timeout_seconds,
            transport=self.http_transport,
        )

    def _get_provider(self, session: Session, actor: AuthContext, provider_id: str) -> Provider:
        provider = session.get(Provider, provider_id)
        if provider is None or provider.workspace_id != actor.workspace_id:
            raise not_found("Provider")
        return provider

    def _require_no_lease(self, credential: Credential) -> None:
        """Blocca rotazione/eliminazione se un run in corso tiene un lease sulla credenziale."""

        if self.pool is None:
            return
        lease = self.pool.active_lease(credential.id)
        if lease is not None:
            raise AppError(
                "conflict",
                detail="Credenziale in uso da un run in corso (lease attivo): riprova a richiesta completata.",
                action="Attendi la fine del run o riprova dopo la scadenza del lease.",
            )

    def _get_credential(self, session: Session, provider: Provider, credential_id: str) -> Credential:
        credential = session.get(Credential, credential_id)
        if credential is None or credential.provider_id != provider.id:
            raise not_found("Credenziale")
        return credential

    def _resolve_quota_group(
        self, session: Session, workspace_id: str, quota_group_id: str | None, quota_group: str | None
    ) -> str | None:
        if quota_group_id is not None and quota_group is not None and quota_group_id != quota_group:
            raise validation_error("`quota_group_id` e `quota_group` presenti ma diversi.")
        chosen = quota_group_id or quota_group
        if chosen is None:
            return None
        group = session.get(QuotaGroup, chosen)
        if group is None or group.workspace_id != workspace_id:
            raise validation_error(f"gruppo di quota inesistente: {chosen}")
        return chosen

    def _effective_health(self, provider: Provider) -> dict[str, Any]:
        return {
            "status": provider.health
            if provider.health in ("unknown", "healthy", "degraded", "unavailable")
            else "unknown",
            "error_class": None,
            "checked_at": None,
            "latency_ms": None,
        }

    def _credential_counts(self, credentials: list[Credential]) -> dict[str, int]:
        total = len(credentials)
        cooldown = sum(1 for c in credentials if c.state == "cooldown")
        quarantined = sum(1 for c in credentials if c.state == "quarantined")
        disabled = sum(1 for c in credentials if not c.enabled or c.state == "disabled")
        healthy = sum(
            1 for c in credentials if c.enabled and c.state not in ("cooldown", "quarantined", "disabled")
        )
        return {
            "total": total,
            "healthy": healthy,
            "cooldown": cooldown,
            "disabled": disabled,
            "quarantined": quarantined,
        }

    def _provider_view(self, session: Session, provider: Provider) -> dict[str, Any]:
        adapter = self.registry.get(provider.kind) if self.registry.has(provider.kind) else None
        credentials = list(session.scalars(select(Credential).where(Credential.provider_id == provider.id)))
        return {
            "id": provider.id,
            "name": provider.name,
            "kind": provider.kind,
            "base_url": provider.base_url,
            "auth_scheme": provider.auth_scheme,
            "adapter_version": adapter.adapter_version if adapter is not None else "unknown",
            "adapter_options": provider.adapter_options or {},
            "enabled": provider.enabled,
            "strategy": provider.strategy,
            "default_model": provider.default_model,
            "quota_group_id": provider.quota_group_id,
            "health": self._effective_health(provider),
            "capabilities_cache": provider.capabilities_cache,
            "credential_counts": self._credential_counts(credentials),
            "created_at": iso_z(provider.created_at),
            "updated_at": iso_z(provider.updated_at),
            "etag": self.etag_for(provider.version),
        }

    def _credential_usage(self, session: Session, credential_id: str) -> dict[str, Any]:
        row = session.execute(
            select(
                func.count(UsageEvent.id),
                func.coalesce(func.sum(UsageEvent.tokens_in), 0),
                func.coalesce(func.sum(UsageEvent.tokens_out), 0),
                func.coalesce(func.sum(UsageEvent.tokens_cache), 0),
                func.coalesce(func.sum(UsageEvent.cost_usd), 0),
            ).where(UsageEvent.credential_id == credential_id)
        ).one()
        return {
            "requests": int(row[0] or 0),
            "tokens_in": int(row[1] or 0),
            "tokens_out": int(row[2] or 0),
            "tokens_cache": int(row[3] or 0),
            "cost_usd": decimal_str(row[4] or 0),
        }

    def _credential_view(self, session: Session, credential: Credential) -> dict[str, Any]:
        limits = dict(credential.limits or {})
        egress_raw = credential.egress or {}
        egress_view: str | None = None
        if isinstance(egress_raw, dict):
            value = egress_raw.get("proxy") or egress_raw.get("ref")
            if value is None and len(egress_raw) == 1:
                value = next(iter(egress_raw.values()))
            egress_view = str(value) if value is not None else None
        elif isinstance(egress_raw, str):
            egress_view = egress_raw
        return {
            "id": credential.id,
            "provider_id": credential.provider_id,
            "label": credential.label,
            "masked": credential.masked,
            "fingerprint": credential.fingerprint,
            "priority": credential.priority,
            "weight": credential.weight,
            "enabled": credential.enabled,
            "state": credential.state,
            "limits": limits,
            "usage": self._credential_usage(session, credential.id),
            "quota_group_id": credential.quota_group_id,
            "models": list(credential.models or []),
            "egress": egress_view,
            "expires_at": iso_z(credential.expires_at) if credential.expires_at else None,
            "last_error_class": credential.last_error_class,
            "last_used_at": iso_z(credential.last_used_at) if credential.last_used_at else None,
            "cooldown_until": iso_z(credential.cooldown_until) if credential.cooldown_until else None,
            "created_at": iso_z(credential.created_at),
            "updated_at": iso_z(credential.updated_at),
            "etag": self.etag_for(credential.version),
        }

    def _secret_for(self, session: Session, provider: Provider, credential: Credential) -> str:
        """Decifra il segreto corrente dal vault (mai loggato/restituito)."""

        repo = CredentialSecretRepository(session, self.vault)

        def _reveal() -> str:
            return repo.reveal(
                workspace_id=credential.workspace_id,
                provider_id=provider.id,
                credential_id=credential.id,
            )

        try:
            return self._vault(_reveal)
        except LookupError as exc:
            raise AppError(
                "internal_error",
                status=503,
                detail="La credenziale non ha un segreto nel vault.",
                action="Ruota la credenziale con un nuovo segreto.",
            ) from exc

    # =====================================================================
    # Provider CRUD
    # =====================================================================
    def list_providers(
        self, session: Session, *, actor: AuthContext, limit: int | None, after: str | None
    ) -> dict[str, Any]:
        page_size = clamp_limit(limit)
        stmt = select(Provider).where(Provider.workspace_id == actor.workspace_id)
        if after:
            cursor_at, cursor_id = decode_cursor(after)
            stmt = stmt.where(
                or_(
                    Provider.created_at < cursor_at,
                    and_(Provider.created_at == cursor_at, Provider.id < cursor_id),
                )
            )
        stmt = stmt.order_by(Provider.created_at.desc(), Provider.id.desc()).limit(page_size + 1)
        rows = list(session.scalars(stmt))
        has_more = len(rows) > page_size
        visible = rows[:page_size]
        next_cursor = encode_cursor(visible[-1].created_at, visible[-1].id) if has_more and visible else None
        return {
            "items": [self._provider_view(session, provider) for provider in visible],
            "next_cursor": next_cursor,
        }

    def get_provider(self, session: Session, *, actor: AuthContext, provider_id: str) -> dict[str, Any]:
        provider = self._get_provider(session, actor, provider_id)
        return self._provider_view(session, provider)

    def _validated_kind(self, kind: str) -> ProviderAdapter:
        if not self.registry.has(kind):
            raise validation_error(
                f"Tipo di provider non supportato: {kind}. Valori ammessi: {', '.join(self.registry.kinds)}."
            )
        return self.registry.get(kind)

    def create_provider(
        self, session: Session, *, actor: AuthContext, data: Mapping[str, Any]
    ) -> dict[str, Any]:
        name = str(data.get("name") or "").strip()
        if not name or len(name) > 100:
            raise validation_error("`name` obbligatorio (1-100 caratteri).")
        kind = str(data.get("kind") or "")
        adapter = self._validated_kind(kind)
        options = dict(data.get("adapter_options") or {})
        if not isinstance(options, dict):
            raise validation_error("`adapter_options` deve essere un oggetto.")
        try:
            base_url = validate_provider_base_url(
                kind, data.get("base_url"), options, default_base_url=adapter.default_base_url
            )
        except ValueError as exc:
            raise validation_error(str(exc)) from exc
        auth_scheme = str(data.get("auth_scheme") or adapter.default_auth_scheme)
        if auth_scheme not in AUTH_SCHEMES:
            raise validation_error(f"`auth_scheme` non supportato: {auth_scheme}")
        strategy = str(data.get("strategy") or "priority")
        if strategy not in STRATEGIES:
            raise validation_error(f"`strategy` non supportata: {strategy}")
        quota_group_id = self._resolve_quota_group(
            session, actor.workspace_id, data.get("quota_group_id"), data.get("quota_group")
        )
        default_model = data.get("default_model")
        if default_model is not None and (not isinstance(default_model, str) or not default_model.strip()):
            raise validation_error("`default_model` deve essere una stringa non vuota.")
        enabled = data.get("enabled")
        if enabled is None:
            enabled = True
        if not isinstance(enabled, bool):
            raise validation_error("`enabled` deve essere booleano.")
        existing = session.scalar(
            select(Provider).where(Provider.workspace_id == actor.workspace_id, Provider.name == name)
        )
        if existing is not None:
            raise AppError("conflict", detail=f"Esiste già un provider chiamato {name!r}.")
        provider = Provider(
            id=new_id("prov"),
            workspace_id=actor.workspace_id,
            name=name,
            kind=kind,
            base_url=base_url,
            auth_scheme=auth_scheme,
            adapter_options=options,
            strategy=strategy,
            default_model=str(default_model).strip() if default_model else None,
            quota_group_id=quota_group_id,
            enabled=enabled,
            health="unknown",
            capabilities_cache=None,
            version=1,
        )
        session.add(provider)
        session.flush()
        self._audit(
            session,
            actor=actor,
            action="provider.created",
            target_type="provider",
            target_id=provider.id,
            details={"name": name, "kind": kind, "base_url": base_url, "strategy": strategy},
        )
        return self._provider_view(session, provider)

    def update_provider(
        self,
        session: Session,
        *,
        actor: AuthContext,
        provider_id: str,
        if_match: str | None,
        data: Mapping[str, Any],
    ) -> dict[str, Any]:
        provider = self._get_provider(session, actor, provider_id)
        self.check_if_match(provider.version, if_match)
        changes = dict(data)
        if "kind" in changes and changes["kind"] not in (None, provider.kind):
            raise validation_error("`kind` non è modificabile dopo la creazione.")
        if "name" in changes:
            name = str(changes["name"] or "").strip()
            if not name or len(name) > 100:
                raise validation_error("`name` deve avere 1-100 caratteri.")
            duplicate = session.scalar(
                select(Provider).where(
                    Provider.workspace_id == actor.workspace_id,
                    Provider.name == name,
                    Provider.id != provider.id,
                )
            )
            if duplicate is not None:
                raise AppError("conflict", detail=f"Esiste già un provider chiamato {name!r}.")
            provider.name = name
        if "adapter_options" in changes or "base_url" in changes:
            options = dict(changes.get("adapter_options", provider.adapter_options or {}))
            if not isinstance(options, dict):
                raise validation_error("`adapter_options` deve essere un oggetto.")
            adapter = self._adapter_for(provider)
            candidate_base = changes.get("base_url", provider.base_url)
            try:
                base_url = validate_provider_base_url(
                    provider.kind, candidate_base, options, default_base_url=adapter.default_base_url
                )
            except ValueError as exc:
                raise validation_error(str(exc)) from exc
            provider.base_url = base_url
            provider.adapter_options = options
        if "auth_scheme" in changes and changes["auth_scheme"] is not None:
            auth_scheme = str(changes["auth_scheme"])
            if auth_scheme not in AUTH_SCHEMES:
                raise validation_error(f"`auth_scheme` non supportato: {auth_scheme}")
            provider.auth_scheme = auth_scheme
        if "strategy" in changes and changes["strategy"] is not None:
            strategy = str(changes["strategy"])
            if strategy not in STRATEGIES:
                raise validation_error(f"`strategy` non supportata: {strategy}")
            provider.strategy = strategy
        if "default_model" in changes:
            value = changes["default_model"]
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise validation_error("`default_model` deve essere una stringa non vuota.")
            provider.default_model = str(value).strip() if value else None
        if "enabled" in changes and changes["enabled"] is not None:
            if not isinstance(changes["enabled"], bool):
                raise validation_error("`enabled` deve essere booleano.")
            provider.enabled = changes["enabled"]
        if "quota_group_id" in changes or "quota_group" in changes:
            provider.quota_group_id = self._resolve_quota_group(
                session, actor.workspace_id, changes.get("quota_group_id"), changes.get("quota_group")
            )
        provider.version += 1
        session.flush()
        self._audit(
            session,
            actor=actor,
            action="provider.updated",
            target_type="provider",
            target_id=provider.id,
            details={"fields": sorted(changes), "version": provider.version},
        )
        return self._provider_view(session, provider)

    def set_provider_enabled(
        self, session: Session, *, actor: AuthContext, provider_id: str, enabled: bool
    ) -> dict[str, Any]:
        provider = self._get_provider(session, actor, provider_id)
        provider.enabled = enabled
        provider.version += 1
        session.flush()
        self._audit(
            session,
            actor=actor,
            action="provider.enabled" if enabled else "provider.disabled",
            target_type="provider",
            target_id=provider.id,
        )
        return self._provider_view(session, provider)

    def delete_provider(
        self, session: Session, *, actor: AuthContext, provider_id: str, if_match: str | None
    ) -> None:
        provider = self._get_provider(session, actor, provider_id)
        self.check_if_match(provider.version, if_match)
        name, kind = provider.name, provider.kind
        session.delete(provider)
        session.flush()
        self._audit(
            session,
            actor=actor,
            action="provider.deleted",
            target_type="provider",
            target_id=provider_id,
            details={"name": name, "kind": kind},
        )

    # =====================================================================
    # Credential CRUD + vault
    # =====================================================================
    def _limits_from(
        self, data: Mapping[str, Any], existing: Mapping[str, Any] | None = None
    ) -> dict[str, Any]:
        limits = dict(existing or {})
        if "rpm_limit" in data:
            value = _opt_int(data["rpm_limit"], "rpm_limit")
            if value is None:
                limits.pop("rpm_limit", None)
            else:
                limits["rpm_limit"] = value
        if "tpm_limit" in data:
            value = _opt_int(data["tpm_limit"], "tpm_limit")
            if value is None:
                limits.pop("tpm_limit", None)
            else:
                limits["tpm_limit"] = value
        if "budget" in data:
            budget = data["budget"]
            if budget is None:
                limits.pop("budget", None)
            elif isinstance(budget, Mapping):
                max_cost = to_decimal(budget.get("max_cost_usd"))
                if max_cost < 0:
                    raise validation_error("`budget.max_cost_usd` deve essere >= 0.")
                window = str(budget.get("window") or "month")
                if window not in ("day", "month", "total"):
                    raise validation_error("`budget.window` deve essere day, month o total.")
                limits["budget"] = {"max_cost_usd": decimal_str(max_cost), "window": window}
            else:
                raise validation_error("`budget` deve essere un oggetto {max_cost_usd, window}.")
        return limits

    @staticmethod
    def _egress_from(value: object) -> dict[str, Any]:
        if value is None:
            return {}
        if isinstance(value, Mapping):
            return dict(value)
        if isinstance(value, str):
            return {"proxy": value}
        raise validation_error("`egress` deve essere una stringa o un oggetto.")

    def list_credentials(
        self, session: Session, *, actor: AuthContext, provider_id: str, limit: int | None, after: str | None
    ) -> dict[str, Any]:
        provider = self._get_provider(session, actor, provider_id)
        page_size = clamp_limit(limit)
        stmt = select(Credential).where(
            Credential.provider_id == provider.id, Credential.workspace_id == actor.workspace_id
        )
        if after:
            cursor_at, cursor_id = decode_cursor(after)
            stmt = stmt.where(
                or_(
                    Credential.created_at < cursor_at,
                    and_(Credential.created_at == cursor_at, Credential.id < cursor_id),
                )
            )
        stmt = stmt.order_by(Credential.created_at.desc(), Credential.id.desc()).limit(page_size + 1)
        rows = list(session.scalars(stmt))
        has_more = len(rows) > page_size
        visible = rows[:page_size]
        next_cursor = encode_cursor(visible[-1].created_at, visible[-1].id) if has_more and visible else None
        return {
            "items": [self._credential_view(session, credential) for credential in visible],
            "next_cursor": next_cursor,
        }

    def create_credential(
        self, session: Session, *, actor: AuthContext, provider_id: str, data: Mapping[str, Any]
    ) -> dict[str, Any]:
        provider = self._get_provider(session, actor, provider_id)
        label = str(data.get("label") or "").strip()
        if not label or len(label) > 100:
            raise validation_error("`label` obbligatoria (1-100 caratteri).")
        secret = str(data.get("secret") or "")
        if not secret:
            raise validation_error("`secret` obbligatorio (write-only).")
        priority = data.get("priority")
        priority = 1 if priority is None else int(priority)
        if priority < 1:
            raise validation_error("`priority` deve essere >= 1.")
        weight = data.get("weight")
        weight = 1 if weight is None else int(weight)
        if weight < 0:
            raise validation_error("`weight` deve essere >= 0.")
        limits = self._limits_from(data)
        expires_at = _parse_dt(data.get("expires_at"))
        quota_group_id = self._resolve_quota_group(
            session, actor.workspace_id, data.get("quota_group_id"), data.get("quota_group")
        )
        models = data.get("models")
        if models is not None:
            if not isinstance(models, list) or not all(isinstance(item, str) for item in models):
                raise validation_error("`models` deve essere una lista di stringhe.")
            models = [item.strip() for item in models if item.strip()]
        egress = self._egress_from(data.get("egress"))
        masked = mask_secret(secret)
        fingerprint = fingerprint_secret(secret)
        duplicate = session.scalar(
            select(Credential).where(
                Credential.provider_id == provider.id, Credential.fingerprint == fingerprint
            )
        )
        if duplicate is not None:
            raise AppError(
                "conflict",
                detail="Questa chiave è già registrata nel provider (stesso fingerprint).",
                action="Usa la credenziale esistente o ruota quella.",
            )
        credential = CredentialRepository(session).create(
            workspace_id=actor.workspace_id,
            provider_id=provider.id,
            label=label,
            masked=masked,
            fingerprint=fingerprint,
            priority=priority,
            weight=weight,
            quota_group_id=quota_group_id,
        )
        credential.limits = limits
        credential.models = list(models or [])
        credential.egress = egress
        credential.expires_at = expires_at
        credential.state = "active"
        credential.enabled = True
        credential.secret_version = 1
        session.flush()
        repo = CredentialSecretRepository(session, self.vault)

        def _store() -> None:
            repo.store(
                workspace_id=actor.workspace_id,
                provider_id=provider.id,
                credential_id=credential.id,
                plaintext=secret,
                version=1,
            )

        self._vault(_store)
        self._audit(
            session,
            actor=actor,
            action="provider.credential.created",
            target_type="credential",
            target_id=credential.id,
            details={
                "provider_id": provider.id,
                "label": label,
                "masked": masked,
                "fingerprint": fingerprint,
                "priority": priority,
                "weight": weight,
            },
        )
        return self._credential_view(session, credential)

    def update_credential(
        self,
        session: Session,
        *,
        actor: AuthContext,
        provider_id: str,
        credential_id: str,
        if_match: str | None,
        data: Mapping[str, Any],
    ) -> dict[str, Any]:
        provider = self._get_provider(session, actor, provider_id)
        credential = self._get_credential(session, provider, credential_id)
        self.check_if_match(credential.version, if_match)
        if "secret" in data:
            raise validation_error("`secret` non è accettato qui: usa POST .../credentials/{id}/rotate.")
        changes = dict(data)
        if "label" in changes:
            label = str(changes["label"] or "").strip()
            if not label or len(label) > 100:
                raise validation_error("`label` deve avere 1-100 caratteri.")
            credential.label = label
        if "priority" in changes and changes["priority"] is not None:
            priority = int(changes["priority"])
            if priority < 1:
                raise validation_error("`priority` deve essere >= 1.")
            credential.priority = priority
        if "weight" in changes and changes["weight"] is not None:
            weight = int(changes["weight"])
            if weight < 0:
                raise validation_error("`weight` deve essere >= 0.")
            credential.weight = weight
        if any(key in changes for key in ("rpm_limit", "tpm_limit", "budget")):
            credential.limits = self._limits_from(changes, credential.limits or {})
        if "expires_at" in changes:
            credential.expires_at = _parse_dt(changes["expires_at"])
        if "quota_group_id" in changes or "quota_group" in changes:
            credential.quota_group_id = self._resolve_quota_group(
                session, actor.workspace_id, changes.get("quota_group_id"), changes.get("quota_group")
            )
        if "models" in changes:
            models = changes["models"]
            if models is not None:
                if not isinstance(models, list) or not all(isinstance(item, str) for item in models):
                    raise validation_error("`models` deve essere una lista di stringhe.")
                models = [item.strip() for item in models if item.strip()]
            credential.models = list(models or [])
        if "egress" in changes:
            credential.egress = self._egress_from(changes["egress"])
        credential.version += 1
        session.flush()
        self._audit(
            session,
            actor=actor,
            action="provider.credential.updated",
            target_type="credential",
            target_id=credential.id,
            details={"provider_id": provider.id, "fields": sorted(changes), "version": credential.version},
        )
        return self._credential_view(session, credential)

    def rotate_credential(
        self, session: Session, *, actor: AuthContext, provider_id: str, credential_id: str, secret: str
    ) -> dict[str, Any]:
        provider = self._get_provider(session, actor, provider_id)
        credential = self._get_credential(session, provider, credential_id)
        self._require_no_lease(credential)
        if not secret:
            raise validation_error("`secret` obbligatorio (write-only).")
        masked = mask_secret(secret)
        fingerprint = fingerprint_secret(secret)
        duplicate = session.scalar(
            select(Credential).where(
                Credential.provider_id == provider.id,
                Credential.fingerprint == fingerprint,
                Credential.id != credential.id,
            )
        )
        if duplicate is not None:
            raise AppError(
                "conflict", detail="La nuova chiave coincide con un'altra credenziale del provider."
            )
        repo = CredentialSecretRepository(session, self.vault)

        def _rotate() -> int:
            return repo.rotate_secret(
                workspace_id=credential.workspace_id,
                provider_id=provider.id,
                credential_id=credential.id,
                new_plaintext=secret,
            )

        new_version = int(self._vault(_rotate))
        credential.masked = masked
        credential.fingerprint = fingerprint
        credential.secret_version = new_version
        credential.last_error_class = None
        credential.cooldown_until = None
        if credential.state in ("quarantined", "cooldown"):
            credential.state = "active"
        credential.version += 1
        session.flush()
        self._audit(
            session,
            actor=actor,
            action="provider.credential.rotated",
            target_type="credential",
            target_id=credential.id,
            details={"provider_id": provider.id, "secret_version": new_version, "masked": masked},
        )
        return self._credential_view(session, credential)

    def set_credential_enabled(
        self, session: Session, *, actor: AuthContext, provider_id: str, credential_id: str, enabled: bool
    ) -> dict[str, Any]:
        provider = self._get_provider(session, actor, provider_id)
        credential = self._get_credential(session, provider, credential_id)
        credential.enabled = enabled
        if enabled:
            if credential.state in ("disabled", "cooldown", "quarantined"):
                credential.state = "active"
            credential.cooldown_until = None
            credential.last_error_class = None
        else:
            credential.state = "disabled"
        credential.version += 1
        session.flush()
        self._audit(
            session,
            actor=actor,
            action="provider.credential.enabled" if enabled else "provider.credential.disabled",
            target_type="credential",
            target_id=credential.id,
            details={"provider_id": provider.id},
        )
        return self._credential_view(session, credential)

    def delete_credential(
        self,
        session: Session,
        *,
        actor: AuthContext,
        provider_id: str,
        credential_id: str,
        if_match: str | None,
    ) -> None:
        provider = self._get_provider(session, actor, provider_id)
        credential = self._get_credential(session, provider, credential_id)
        self.check_if_match(credential.version, if_match)
        self._require_no_lease(credential)
        repo = CredentialSecretRepository(session, self.vault)

        def _delete_secrets() -> None:
            repo.delete(credential.id)

        self._vault(_delete_secrets)
        label = credential.label
        session.delete(credential)
        session.flush()
        self._audit(
            session,
            actor=actor,
            action="provider.credential.deleted",
            target_type="credential",
            target_id=credential_id,
            details={"provider_id": provider.id, "label": label},
        )

    # =====================================================================
    # Test/probe e stato di salute
    # =====================================================================
    def _requires_network_consent(self, provider: Provider) -> bool:
        return provider.kind != "fake"

    def _require_consent(self, provider: Provider, consent: bool | None) -> None:
        if self._requires_network_consent(provider) and consent is not True:
            raise AppError(
                "policy_denied",
                status=403,
                detail="Il test comporta traffico di rete verso il provider: serve consenso esplicito.",
                action='Invia {"consent": true} nel body della richiesta.',
            )

    def _apply_probe_result(
        self,
        session: Session,
        provider: Provider,
        credential: Credential,
        *,
        error: ProviderError | None,
        used_at: datetime | None = None,
    ) -> None:
        now = used_at or utc_now()
        if error is None:
            credential.state = "active" if credential.enabled else "disabled"
            credential.last_error_class = None
            credential.cooldown_until = None
            credential.last_used_at = now
            provider.health = "healthy"
            return
        cls = error.error_class
        credential.last_error_class = cls.value
        if cls in _AUTH_QUARANTINE:
            credential.state = "quarantined"
            credential.cooldown_until = None
        elif cls in (
            ErrorClass.RATE_LIMIT,
            ErrorClass.SERVER,
            ErrorClass.TIMEOUT,
            ErrorClass.NETWORK,
            ErrorClass.UNAVAILABLE,
        ):
            credit = error.retry_after_s if error.retry_after_s is not None else _DEFAULT_COOLDOWN_SECONDS
            credential.state = "cooldown"
            credential.cooldown_until = now + timedelta(seconds=max(1.0, min(credit, 3600.0)))
        provider.health = "degraded" if cls in _CONSUMABLE_ERRORS else provider.health

    def probe_credential(
        self,
        session: Session,
        *,
        actor: AuthContext,
        provider_id: str,
        credential_id: str,
        model: str | None,
        consent: bool | None,
    ) -> dict[str, Any]:
        provider = self._get_provider(session, actor, provider_id)
        credential = self._get_credential(session, provider, credential_id)
        adapter = self._adapter_for(provider)
        self._require_consent(provider, consent)
        chosen_model = model or provider.default_model
        if not chosen_model:
            if isinstance(adapter, FakeAdapter):
                chosen_model = str(adapter._specs(provider.adapter_options or {})[0]["id"])
            else:
                raise validation_error(
                    "Indica un modello per il probe (`model`) o imposta `default_model` del provider."
                )
        secret = self._secret_for(session, provider, credential)
        call = self._call_for(provider, secret)
        request = CompletionRequest(
            model=chosen_model,
            messages=(ChatMessage(role="user", content="ping"),),
            max_tokens=8,
        )
        started = monotonic_ms()
        try:
            result = adapter.complete(call, request)
        except ProviderError as exc:
            latency = monotonic_ms() - started
            self._apply_probe_result(session, provider, credential, error=exc)
            credential.version += 1
            session.flush()
            self._audit(
                session,
                actor=actor,
                action="provider.credential.probed",
                target_type="credential",
                target_id=credential.id,
                details={
                    "provider_id": provider.id,
                    "ok": False,
                    "error_class": exc.error_class.value,
                    "latency_ms": latency,
                },
            )
            return {
                "ok": False,
                "error_class": exc.error_class.value,
                "usage": {"tokens_in": 0, "tokens_out": 0, "tokens_cache": 0},
                "cost_estimate": None,
                "latency_ms": latency,
            }
        latency = monotonic_ms() - started
        self._apply_probe_result(session, provider, credential, error=None)
        cost = result.cost_usd
        if cost is None and isinstance(adapter, FakeAdapter):
            cost = adapter.estimate_cost(call, request)
        usage_event = UsageEvent(
            id=new_id("use"),
            workspace_id=actor.workspace_id,
            provider_id=provider.id,
            credential_id=credential.id,
            model=result.model,
            tokens_in=result.usage.tokens_in,
            tokens_out=result.usage.tokens_out,
            tokens_cache=result.usage.tokens_cache,
            cost_usd=cost if cost is not None else Decimal("0"),
            estimated=True,
        )
        session.add(usage_event)
        credential.version += 1
        session.flush()
        self._audit(
            session,
            actor=actor,
            action="provider.credential.probed",
            target_type="credential",
            target_id=credential.id,
            details={
                "provider_id": provider.id,
                "ok": True,
                "latency_ms": latency,
                "tokens_in": result.usage.tokens_in,
                "tokens_out": result.usage.tokens_out,
            },
        )
        response: dict[str, Any] = {
            "ok": True,
            "error_class": None,
            "usage": result.usage.to_dict(),
            "latency_ms": latency,
        }
        if cost is not None:
            response["cost_estimate"] = decimal_str(cost)
        return response

    def _upsert_models(
        self, session: Session, provider: Provider, models: list[ModelInfo], now: datetime
    ) -> tuple[int, int]:
        existing = {
            row.model_id: row
            for row in session.scalars(select(ModelEntry).where(ModelEntry.provider_id == provider.id))
        }
        seen: set[str] = set()
        added = updated = 0
        for info in models:
            seen.add(info.model_id)
            row = existing.get(info.model_id)
            if row is None:
                row = ModelEntry(
                    id=new_id("mdl"),
                    provider_id=provider.id,
                    model_id=info.model_id,
                    display_name=info.display_name,
                    capabilities=info.capabilities.to_dict(),
                    available=True,
                    enabled=True,
                    pricing_ref=None,
                    source=f"adapter:{provider.kind}",
                    last_refreshed_at=now,
                )
                session.add(row)
                added += 1
            else:
                row.display_name = info.display_name
                row.capabilities = info.capabilities.to_dict()
                row.available = True
                row.source = f"adapter:{provider.kind}"
                row.last_refreshed_at = now
                updated += 1
        for model_id, row in existing.items():
            if model_id not in seen:
                row.available = False
        session.flush()
        return added, updated

    def _pick_credential(self, session: Session, provider: Provider) -> Credential | None:
        credentials = list(
            session.scalars(
                select(Credential)
                .where(Credential.provider_id == provider.id)
                .order_by(Credential.priority.asc())
            )
        )
        enabled = [cred for cred in credentials if cred.enabled]
        if not enabled:
            return None
        healthy = [cred for cred in enabled if cred.state == "active"]
        return (healthy or enabled)[0]

    def test_provider(
        self,
        session: Session,
        *,
        actor: AuthContext,
        provider_id: str,
        model: str | None,
        consent: bool | None,
    ) -> dict[str, Any]:
        provider = self._get_provider(session, actor, provider_id)
        adapter = self._adapter_for(provider)
        self._require_consent(provider, consent)
        credential = self._pick_credential(session, provider)
        network_used = self._requires_network_consent(provider)
        if credential is None:
            return {
                "ok": False,
                "models": [],
                "error_class": ErrorClass.UNAVAILABLE.value,
                "latency_ms": None,
                "network_used": network_used,
                "detail": "Nessuna credenziale abilitata per il provider.",
            }
        try:
            secret = self._secret_for(session, provider, credential)
        except AppError as exc:
            return {
                "ok": False,
                "models": [],
                "error_class": ErrorClass.AUTH.value,
                "latency_ms": None,
                "network_used": network_used,
                "detail": self.redactor.redact_text(exc.detail),
            }
        call = self._call_for(provider, secret)
        started = monotonic_ms()
        try:
            models = adapter.list_models(call)
        except ProviderError as exc:
            latency = monotonic_ms() - started
            self._apply_probe_result(session, provider, credential, error=exc)
            provider.version += 1
            session.flush()
            self._audit(
                session,
                actor=actor,
                action="provider.tested",
                target_type="provider",
                target_id=provider.id,
                details={"ok": False, "error_class": exc.error_class.value, "latency_ms": latency},
            )
            return {
                "ok": False,
                "models": [],
                "error_class": exc.error_class.value,
                "latency_ms": latency,
                "network_used": network_used,
                "detail": self.redactor.redact_text(exc.message),
            }
        latency = monotonic_ms() - started
        now = utc_now()
        added, updated = self._upsert_models(session, provider, models, now)
        if isinstance(adapter, FakeAdapter):
            fake_specs = {str(spec["id"]): spec for spec in adapter._specs(provider.adapter_options or {})}
            for row in session.scalars(select(ModelEntry).where(ModelEntry.provider_id == provider.id)):
                spec = fake_specs.get(row.model_id)
                if spec and isinstance(spec.get("pricing"), dict) and row.pricing_ref is None:
                    row.pricing_ref = f"fake-pricing:{provider.kind}:v1"
        provider.health = "healthy"
        provider.capabilities_cache = {
            "models": [info.model_id for info in models],
            "model_count": len(models),
            "refreshed_at": iso_z(now),
            "source": f"adapter:{provider.kind}",
        }
        provider.version += 1
        session.flush()
        self._audit(
            session,
            actor=actor,
            action="provider.tested",
            target_type="provider",
            target_id=provider.id,
            details={
                "ok": True,
                "latency_ms": latency,
                "models_seen": len(models),
                "models_added": added,
                "models_updated": updated,
            },
        )
        wanted = model.strip() if isinstance(model, str) and model.strip() else None
        filtered = [info for info in models if wanted is None or info.model_id == wanted]
        if wanted is not None and not filtered:
            return {
                "ok": False,
                "models": [],
                "error_class": ErrorClass.INVALID_REQUEST.value,
                "latency_ms": latency,
                "network_used": network_used,
                "detail": f"Modello richiesto non trovato: {wanted}",
            }
        return {
            "ok": True,
            "models": [
                {
                    "model_id": info.model_id,
                    "display_name": info.display_name,
                    "capabilities": info.capabilities.to_dict(),
                }
                for info in filtered
            ],
            "error_class": None,
            "latency_ms": latency,
            "network_used": network_used,
            "detail": None,
        }

    # =====================================================================
    # Catalogo modelli
    # =====================================================================
    def _model_view(self, row: ModelEntry, provider: Provider) -> dict[str, Any]:
        return {
            "provider_id": row.provider_id,
            "provider_name": provider.name,
            "model_id": row.model_id,
            "display_name": row.display_name,
            "capabilities": row.capabilities or {},
            "available": row.available,
            "enabled": row.enabled,
            "pricing_ref": row.pricing_ref,
            "source": row.source,
            "last_refreshed_at": iso_z(row.last_refreshed_at) if row.last_refreshed_at else None,
        }

    def list_models(
        self,
        session: Session,
        *,
        provider_id: str | None,
        capability: str | None,
        q: str | None,
        limit: int | None,
        after: str | None,
    ) -> dict[str, Any]:
        page_size = clamp_limit(limit)
        stmt = select(ModelEntry, Provider).join(Provider, Provider.id == ModelEntry.provider_id)
        if provider_id:
            stmt = stmt.where(ModelEntry.provider_id == provider_id)
        rows: list[tuple[ModelEntry, Provider]] = [
            (model, provider) for model, provider in session.execute(stmt).all()
        ]
        if capability:
            rows = [
                (model, provider)
                for model, provider in rows
                if bool((model.capabilities or {}).get(capability, False))
            ]
        if q:
            needle = q.strip().lower()
            rows = [
                (model, provider)
                for model, provider in rows
                if needle in model.model_id.lower()
                or needle in model.display_name.lower()
                or needle in provider.name.lower()
            ]
        rows.sort(key=lambda pair: (pair[0].created_at, pair[0].id), reverse=True)
        if after:
            cursor_at, cursor_id = decode_cursor(after)
            rows = [
                pair
                for pair in rows
                if (pair[0].created_at < cursor_at)
                or (pair[0].created_at == cursor_at and pair[0].id < cursor_id)
            ]
        has_more = len(rows) > page_size
        visible = rows[:page_size]
        next_cursor = (
            encode_cursor(visible[-1][0].created_at, visible[-1][0].id) if has_more and visible else None
        )
        return {
            "items": [self._model_view(model, provider) for model, provider in visible],
            "next_cursor": next_cursor,
        }

    def refresh_models(
        self, session: Session, *, actor: AuthContext, provider_id: str | None
    ) -> dict[str, Any]:
        now = utc_now()
        if provider_id:
            providers = [self._get_provider(session, actor, provider_id)]
        else:
            providers = list(
                session.scalars(
                    select(Provider).where(
                        Provider.workspace_id == actor.workspace_id, Provider.enabled.is_(True)
                    )
                )
            )
        results: list[dict[str, Any]] = []
        for provider in providers:
            adapter = self._adapter_for(provider)
            credential = self._pick_credential(session, provider)
            if credential is None:
                results.append(
                    {
                        "provider_id": provider.id,
                        "ok": False,
                        "models_seen": 0,
                        "models_added": 0,
                        "models_updated": 0,
                        "error_class": ErrorClass.UNAVAILABLE.value,
                    }
                )
                continue
            try:
                secret = self._secret_for(session, provider, credential)
                models = adapter.list_models(self._call_for(provider, secret))
            except ProviderError as exc:
                self._apply_probe_result(session, provider, credential, error=exc)
                provider.version += 1
                results.append(
                    {
                        "provider_id": provider.id,
                        "ok": False,
                        "models_seen": 0,
                        "models_added": 0,
                        "models_updated": 0,
                        "error_class": exc.error_class.value,
                    }
                )
                continue
            except AppError:
                results.append(
                    {
                        "provider_id": provider.id,
                        "ok": False,
                        "models_seen": 0,
                        "models_added": 0,
                        "models_updated": 0,
                        "error_class": ErrorClass.AUTH.value,
                    }
                )
                continue
            added, updated = self._upsert_models(session, provider, models, now)
            provider.health = "healthy"
            provider.capabilities_cache = {
                "models": [info.model_id for info in models],
                "model_count": len(models),
                "refreshed_at": iso_z(now),
                "source": f"adapter:{provider.kind}",
            }
            provider.version += 1
            results.append(
                {
                    "provider_id": provider.id,
                    "ok": True,
                    "models_seen": len(models),
                    "models_added": added,
                    "models_updated": updated,
                    "error_class": None,
                }
            )
        session.flush()
        self._audit(
            session,
            actor=actor,
            action="provider.models_refreshed",
            target_type="provider",
            target_id=provider_id or "*",
            details={
                "providers": len(results),
                "ok": sum(1 for item in results if item["ok"]),
            },
        )
        return {"refreshed_at": iso_z(now), "providers": results}

    # =====================================================================
    # Quota group (B-06): CRUD, consumo, reset
    # =====================================================================
    @staticmethod
    def _window_name(seconds: int) -> str:
        for name, value in WINDOW_SECONDS.items():
            if value == int(seconds):
                return name
        return "minute"

    @staticmethod
    def _quota_group_credential_ids(session: Session, group: QuotaGroup) -> list[str]:
        direct = list(session.scalars(select(Credential.id).where(Credential.quota_group_id == group.id)))
        via_provider = list(
            session.scalars(
                select(Credential.id)
                .join(Provider, Provider.id == Credential.provider_id)
                .where(Provider.quota_group_id == group.id)
            )
        )
        return sorted(set(direct) | set(via_provider))

    def _get_quota_group(self, session: Session, actor: AuthContext, group_id: str) -> QuotaGroup:
        group = session.get(QuotaGroup, group_id)
        if group is None or group.workspace_id != actor.workspace_id:
            raise not_found("Quota group")
        return group

    def quota_group_view(self, session: Session, group: QuotaGroup) -> dict[str, Any]:
        consumption = quota_group_consumption(session, group)
        window = self._window_name(group.window_seconds)
        budget_window = window if window in ("day", "month") else "total"
        return {
            "id": group.id,
            "name": group.name,
            "notes": group.notes,
            "rpm_limit": group.rpm_limit,
            "tpm_limit": group.tpm_limit,
            "budget": (
                {"max_cost_usd": decimal_str(group.budget_usd), "window": budget_window}
                if group.budget_usd is not None
                else None
            ),
            "window": window,
            "reset_at": iso_z(group.reset_at) if group.reset_at else None,
            "consumption": {
                "rpm_used": consumption["rpm_used"],
                "tpm_used": consumption["tpm_used"],
                "cost_usd": decimal_str(consumption["cost_usd"]),
                "window_started_at": iso_z(consumption["window_started_at"]),
                "resets_at": iso_z(consumption["resets_at"]),
                "estimated": consumption["estimated"],
            },
            "credential_ids": self._quota_group_credential_ids(session, group),
            "created_at": iso_z(group.created_at),
            "updated_at": iso_z(group.updated_at),
            "etag": self.etag_for(group.version),
        }

    def _apply_quota_group_fields(
        self, session: Session, *, actor: AuthContext, group: QuotaGroup, data: dict[str, Any]
    ) -> None:
        if "name" in data and data["name"] is not None:
            name = str(data["name"]).strip()
            if not name:
                raise validation_error("`name` non può essere vuoto.")
            duplicate = session.scalar(
                select(QuotaGroup).where(
                    QuotaGroup.workspace_id == actor.workspace_id,
                    QuotaGroup.name == name,
                    QuotaGroup.id != group.id,
                )
            )
            if duplicate is not None:
                raise AppError("conflict", detail=f"Esiste già un quota group chiamato {name!r}.")
            group.name = name
        if "window" in data and data["window"] is not None:
            window = str(data["window"])
            if window not in WINDOW_SECONDS:
                raise validation_error("`window` deve essere minute|hour|day|month.")
            group.window_seconds = WINDOW_SECONDS[window]
        if "rpm_limit" in data:
            group.rpm_limit = data["rpm_limit"]
        if "tpm_limit" in data:
            group.tpm_limit = data["tpm_limit"]
        if "budget" in data:
            budget = data["budget"]
            if budget is None:
                group.budget_usd = None
            else:
                group.budget_usd = to_decimal(budget.get("max_cost_usd"))
        if "reset_at" in data:
            value = data["reset_at"]
            if isinstance(value, str):
                value = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if value is not None and value.tzinfo is None:
                value = value.replace(tzinfo=UTC)
            group.reset_at = value.astimezone(UTC) if value is not None else None
        if "notes" in data:
            notes = data["notes"]
            group.notes = str(notes).strip()[:500] if isinstance(notes, str) and notes.strip() else None

    def list_quota_groups(
        self, session: Session, *, actor: AuthContext, limit: int | None, after: str | None
    ) -> dict[str, Any]:
        page_size = clamp_limit(limit)
        stmt = select(QuotaGroup).where(QuotaGroup.workspace_id == actor.workspace_id)
        if after:
            cursor_at, cursor_id = decode_cursor(after)
            stmt = stmt.where(
                or_(
                    QuotaGroup.created_at < cursor_at,
                    and_(QuotaGroup.created_at == cursor_at, QuotaGroup.id < cursor_id),
                )
            )
        stmt = stmt.order_by(QuotaGroup.created_at.desc(), QuotaGroup.id.desc()).limit(page_size + 1)
        rows = list(session.scalars(stmt))
        has_more = len(rows) > page_size
        visible = rows[:page_size]
        next_cursor = encode_cursor(visible[-1].created_at, visible[-1].id) if has_more and visible else None
        return {
            "items": [self.quota_group_view(session, group) for group in visible],
            "next_cursor": next_cursor,
        }

    def get_quota_group(self, session: Session, *, actor: AuthContext, group_id: str) -> dict[str, Any]:
        return self.quota_group_view(session, self._get_quota_group(session, actor, group_id))

    def create_quota_group(
        self, session: Session, *, actor: AuthContext, data: dict[str, Any]
    ) -> dict[str, Any]:
        name = str(data.get("name") or "").strip()
        if not name:
            raise validation_error("`name` obbligatorio.")
        window = str(data.get("window") or "minute")
        if window not in WINDOW_SECONDS:
            raise validation_error("`window` deve essere minute|hour|day|month.")
        duplicate = session.scalar(
            select(QuotaGroup).where(QuotaGroup.workspace_id == actor.workspace_id, QuotaGroup.name == name)
        )
        if duplicate is not None:
            raise AppError("conflict", detail=f"Esiste già un quota group chiamato {name!r}.")
        budget = data.get("budget")
        reset_at = data.get("reset_at")
        if isinstance(reset_at, str):
            reset_at = datetime.fromisoformat(reset_at.replace("Z", "+00:00"))
        if reset_at is not None and reset_at.tzinfo is None:
            reset_at = reset_at.replace(tzinfo=UTC)
        group = QuotaGroup(
            id=new_id("qg"),
            workspace_id=actor.workspace_id,
            name=name,
            rpm_limit=data.get("rpm_limit"),
            tpm_limit=data.get("tpm_limit"),
            budget_usd=to_decimal(budget.get("max_cost_usd")) if isinstance(budget, dict) else None,
            window_seconds=WINDOW_SECONDS[window],
            reset_at=reset_at.astimezone(UTC) if reset_at is not None else None,
            notes=(
                str(data["notes"]).strip()[:500]
                if isinstance(data.get("notes"), str) and data["notes"].strip()
                else None
            ),
            version=1,
        )
        session.add(group)
        session.flush()
        self._audit(
            session,
            actor=actor,
            action="quota_group.created",
            target_type="quota_group",
            target_id=group.id,
            details={"name": group.name, "window": window},
        )
        return self.quota_group_view(session, group)

    def update_quota_group(
        self,
        session: Session,
        *,
        actor: AuthContext,
        group_id: str,
        data: dict[str, Any],
        if_match: str | None,
    ) -> dict[str, Any]:
        group = self._get_quota_group(session, actor, group_id)
        self.check_if_match(group.version, if_match)
        self._apply_quota_group_fields(session, actor=actor, group=group, data=data)
        group.version += 1
        session.flush()
        self._audit(
            session,
            actor=actor,
            action="quota_group.updated",
            target_type="quota_group",
            target_id=group.id,
            details={"fields": sorted(data)},
        )
        return self.quota_group_view(session, group)

    def delete_quota_group(
        self, session: Session, *, actor: AuthContext, group_id: str, if_match: str | None
    ) -> None:
        group = self._get_quota_group(session, actor, group_id)
        self.check_if_match(group.version, if_match)
        linked = self._quota_group_credential_ids(session, group)
        linked_providers = list(
            session.scalars(
                select(Provider.id).where(
                    Provider.workspace_id == actor.workspace_id, Provider.quota_group_id == group.id
                )
            )
        )
        if linked or linked_providers:
            raise AppError(
                "conflict",
                detail="Quota group ancora collegato a credenziali/provider: scollega prima di eliminarlo.",
                action="Imposta quota_group_id=null su credenziali/provider collegati e riprova.",
            )
        name = group.name
        session.delete(group)
        session.flush()
        self._audit(
            session,
            actor=actor,
            action="quota_group.deleted",
            target_type="quota_group",
            target_id=group_id,
            details={"name": name},
        )

    def reset_quota_group(
        self,
        session: Session,
        *,
        actor: AuthContext,
        group_id: str,
        reason: str,
        reset_counters: bool,
        clear_quarantine: bool,
    ) -> dict[str, Any]:
        group = self._get_quota_group(session, actor, group_id)
        if not reason or not reason.strip():
            raise validation_error("`reason` obbligatorio per il reset.")
        now = utc_now()
        cleared = 0
        if clear_quarantine:
            credential_ids = self._quota_group_credential_ids(session, group)
            if credential_ids:
                credentials = list(
                    session.scalars(select(Credential).where(Credential.id.in_(credential_ids)))
                )
                for credential in credentials:
                    if credential.state in ("quarantined", "cooldown"):
                        credential.state = "active" if credential.enabled else "disabled"
                        credential.cooldown_until = None
                        credential.last_error_class = None
                        cleared += 1
        if reset_counters:
            group.reset_at = now
        group.version += 1
        session.flush()
        self._audit(
            session,
            actor=actor,
            action="quota_group.reset",
            target_type="quota_group",
            target_id=group.id,
            details={
                "reason": reason.strip()[:500],
                "reset_counters": reset_counters,
                "clear_quarantine": clear_quarantine,
                "cleared_credentials": cleared,
                "reset_at": iso_z(group.reset_at) if group.reset_at else None,
            },
        )
        view = self.quota_group_view(session, group)
        view["reset"] = {
            "reason": reason.strip()[:500],
            "reset_counters": reset_counters,
            "clear_quarantine": clear_quarantine,
            "cleared_credentials": cleared,
            "reset_at": iso_z(group.reset_at) if group.reset_at else None,
        }
        return view


__all__ = ["AUTH_SCHEMES", "STRATEGIES", "ProviderAdminService"]
