"""Pool multi-chiave (B-06, docs/02-architecture.md §6.2, docs/03-security.md §6).

Responsabilità:

- **selezione** della credenziale per una chiamata: filtra per abilitata, non in
  cooldown/quarantena, non scaduta, modello ammesso, lease libero, RPM/TPM e
  budget (credenziale + quota group) disponibili; ordina per priorità (numero
  più basso = prima) e dentro la stessa priorità applica la strategia
  (`priority`, `round_robin`, `weighted_round_robin`, `least_used`, `sticky`);
- **lease** con TTL per richieste in volo (blocca eliminazione/rotazione);
- **cooldown/quarantena** per credenziale: auth/quota/budget → quarantena;
  rate limit → cooldown con `Retry-After` o default; server/timeout/network →
  cooldown + circuit breaker (dopo N fallimenti consecutivi);
- **quota group**: il pool applica il minimo tra limite della chiave e tetto del
  gruppo (RPM/TPM in finestra 60s, budget nella finestra del gruppo); il reset
  amministrativo (`reset_at`) azzera i contatori tagliando gli eventi precedenti;
- **budget ledger minimo**: prenotazione in memoria del costo stimato durante la
  chiamata (usata da `reserve_pending`/`release_pending`); con un solo worker i
  contatori da `usage_events` sono comunque coerenti in sequenza.

Errori di failover: auth/quota/budget/rate_limit/server/timeout/network/
unavailable → si prova la credenziale successiva; `invalid_request` e `unknown`
→ nessun retry (errore del client/provider, non della chiave).
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import Integer, cast, func, select
from sqlalchemy.orm import Session

from myagentd.core.decimals import to_decimal
from myagentd.core.logging import iso_z, utc_now
from myagentd.core.redaction import Redactor, default_redactor
from myagentd.core.settings import Settings
from myagentd.db.models import Credential, Provider, QuotaGroup, UsageEvent
from myagentd.db.repositories import AuditRepository
from myagentd.providers.types import ErrorClass, ProviderError
from myagentd.secrets.errors import VaultError
from myagentd.secrets.repository import CredentialSecretRepository
from myagentd.secrets.vault import Vault

FAILOVER_CLASSES = frozenset(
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
QUARANTINE_CLASSES = frozenset({ErrorClass.AUTH, ErrorClass.QUOTA, ErrorClass.BUDGET})
WINDOW_SECONDS: dict[str, int] = {"minute": 60, "hour": 3600, "day": 86400, "month": 2_592_000}
BUDGET_WINDOW_SECONDS: dict[str, int | None] = {"day": 86_400, "month": 2_592_000, "total": None}
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


class PoolUnavailable(Exception):
    """Nessuna credenziale/provider eleggibile (motivo leggibile per il run)."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


@dataclass(slots=True)
class Lease:
    id: str
    credential_id: str
    holder: str
    expires_at: datetime


@dataclass(slots=True)
class PoolTarget:
    provider: Provider
    credential: Credential
    secret: str
    model: str
    lease_id: str


def _window_start(now: datetime, seconds: int | None, reset_at: datetime | None) -> datetime:
    start = _EPOCH if seconds is None else now - timedelta(seconds=seconds)
    if reset_at is not None and reset_at > start:
        return reset_at
    return start


def _credential_ids_for_group(session: Session, group: QuotaGroup) -> list[str]:
    direct = list(session.scalars(select(Credential.id).where(Credential.quota_group_id == group.id)))
    via_provider = list(
        session.scalars(
            select(Credential.id)
            .join(Provider, Provider.id == Credential.provider_id)
            .where(Provider.quota_group_id == group.id)
        )
    )
    return sorted(set(direct) | set(via_provider))


def quota_group_consumption(
    session: Session, group: QuotaGroup, *, now: datetime | None = None
) -> dict[str, Any]:
    """Consumo aggregato del gruppo (RPM/TPM nella finestra 60s, costo nella finestra gruppo)."""

    current = now or utc_now()
    window_seconds = int(group.window_seconds or 60)
    reset_at = group.reset_at
    since_budget = _window_start(current, window_seconds, reset_at)
    since_rate = _window_start(current, 60, reset_at)
    ids = _credential_ids_for_group(session, group)
    rpm_used = tpm_used = 0
    cost = to_decimal(0)
    estimated = False
    if ids:
        row = session.execute(
            select(
                func.count(UsageEvent.id),
                func.coalesce(func.sum(UsageEvent.tokens_in + UsageEvent.tokens_out), 0),
            ).where(UsageEvent.credential_id.in_(ids), UsageEvent.created_at >= since_rate)
        ).one()
        rpm_used = int(row[0] or 0)
        tpm_used = int(row[1] or 0)
        budget_row = session.execute(
            select(
                func.coalesce(func.sum(UsageEvent.cost_usd), 0),
                func.coalesce(func.sum(cast(UsageEvent.estimated, Integer)), 0),
            ).where(UsageEvent.credential_id.in_(ids), UsageEvent.created_at >= since_budget)
        ).one()
        cost = to_decimal(budget_row[0] or 0)
        estimated = bool(budget_row[1] or 0)
    return {
        "rpm_used": rpm_used,
        "tpm_used": tpm_used,
        "cost_usd": cost,
        "window_started_at": since_budget,
        "resets_at": since_budget + timedelta(seconds=window_seconds),
        "estimated": estimated,
    }


class CredentialPool:
    def __init__(
        self,
        *,
        settings: Settings,
        vault: Vault,
        redactor: Redactor | None = None,
    ) -> None:
        self.settings = settings
        self.vault = vault
        self.redactor = redactor or default_redactor
        self._lock = threading.Lock()
        self._leases: dict[str, Lease] = {}
        self._rr: dict[str, int] = {}
        self._wrr: dict[str, dict[str, int]] = {}
        self._sticky: dict[tuple[str, str], str] = {}
        self._uses: dict[str, int] = {}
        self._circuit: dict[str, int] = {}
        self._pending: dict[tuple[str, str], Decimal] = {}

    # =====================================================================
    # Lease
    # =====================================================================
    def _purge_leases(self, now: datetime) -> None:
        for key, lease in list(self._leases.items()):
            if lease.expires_at <= now:
                self._leases.pop(key, None)

    def acquire_lease(self, credential_id: str, holder: str, *, ttl: float | None = None) -> str:
        now = utc_now()
        lease_id = f"lease_{secrets_token()}"
        expires_at = now + timedelta(seconds=ttl if ttl is not None else self.settings.pool_lease_ttl_seconds)
        with self._lock:
            self._purge_leases(now)
            self._leases[lease_id] = Lease(
                id=lease_id, credential_id=credential_id, holder=holder, expires_at=expires_at
            )
        return lease_id

    def release_lease(self, lease_id: str | None) -> None:
        if not lease_id:
            return
        with self._lock:
            self._leases.pop(lease_id, None)

    def active_lease(self, credential_id: str, *, now: datetime | None = None) -> Lease | None:
        current = now or utc_now()
        with self._lock:
            self._purge_leases(current)
            for lease in self._leases.values():
                if lease.credential_id == credential_id:
                    return lease
        return None

    # =====================================================================
    # Budget ledger minimo (prenotazione in memoria)
    # =====================================================================
    def reserve_pending(self, *, credential_id: str, group_id: str | None, amount: Decimal) -> None:
        if amount <= 0:
            return
        with self._lock:
            key = ("cred", credential_id)
            self._pending[key] = self._pending.get(key, to_decimal(0)) + amount
            if group_id:
                gkey = ("group", group_id)
                self._pending[gkey] = self._pending.get(gkey, to_decimal(0)) + amount

    def release_pending(self, *, credential_id: str, group_id: str | None, amount: Decimal) -> None:
        if amount <= 0:
            return
        with self._lock:
            for key in [("cred", credential_id)] + ([("group", group_id)] if group_id else []):
                current = self._pending.get(key, to_decimal(0)) - amount
                if current <= 0:
                    self._pending.pop(key, None)
                else:
                    self._pending[key] = current

    def _pending_for(self, kind: str, key: str) -> Decimal:
        with self._lock:
            return self._pending.get((kind, key), to_decimal(0))

    # =====================================================================
    # Stato runtime: cooldown / quarantena / circuit breaker
    # =====================================================================
    def _audit(
        self,
        session: Session,
        *,
        workspace_id: str,
        action: str,
        target_type: str,
        target_id: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        AuditRepository(session).append(
            workspace_id=workspace_id,
            actor_type="runtime",
            actor_id="runtime",
            action=action,
            target_type=target_type,
            target_id=target_id,
            details=details or {},
        )

    def record_success(
        self, session: Session, credential: Credential, *, now: datetime | None = None
    ) -> None:
        current = now or utc_now()
        with self._lock:
            self._circuit.pop(credential.id, None)
        credential.last_used_at = current
        credential.last_error_class = None
        credential.cooldown_until = None
        if credential.enabled:
            credential.state = "active"
        session.flush()

    def record_failure(
        self,
        session: Session,
        credential: Credential,
        error: ProviderError,
        *,
        now: datetime | None = None,
    ) -> None:
        """Aggiorna stato/cooldown della credenziale secondo la classe d'errore."""

        current = now or utc_now()
        cls = error.error_class
        credential.last_error_class = cls.value
        details: dict[str, Any] = {
            "credential_id": credential.id,
            "error_class": cls.value,
            "retryable": error.retryable,
        }
        if cls in QUARANTINE_CLASSES:
            credential.state = "quarantined"
            credential.cooldown_until = None
            self._audit(
                session,
                workspace_id=credential.workspace_id,
                action="credential.quarantined",
                target_type="credential",
                target_id=credential.id,
                details=details,
            )
        elif cls in FAILOVER_CLASSES:
            cooldown = float(error.retry_after_s) if error.retry_after_s is not None else None
            if cls is ErrorClass.RATE_LIMIT and cooldown is None:
                cooldown = float(self.settings.pool_rate_limit_cooldown_seconds)
            with self._lock:
                failures = self._circuit.get(credential.id, 0) + 1
                self._circuit[credential.id] = failures
            if cls in (ErrorClass.SERVER, ErrorClass.TIMEOUT, ErrorClass.NETWORK, ErrorClass.UNAVAILABLE):
                if failures >= self.settings.pool_circuit_failures:
                    cooldown = float(self.settings.pool_circuit_cooldown_seconds)
                    details["circuit_open"] = True
                elif cooldown is None:
                    cooldown = float(self.settings.pool_default_cooldown_seconds)
            else:
                cooldown = (
                    cooldown if cooldown is not None else float(self.settings.pool_default_cooldown_seconds)
                )
            until = current + timedelta(seconds=max(1.0, min(cooldown or 30.0, 3600.0)))
            credential.state = "cooldown"
            credential.cooldown_until = until
            details.update({"cooldown_until": iso_z(until), "failures": failures})
            self._audit(
                session,
                workspace_id=credential.workspace_id,
                action="credential.cooldown",
                target_type="credential",
                target_id=credential.id,
                details=details,
            )
        else:
            # invalid_request / unknown: errore non della chiave, nessun cambio di stato
            self._audit(
                session,
                workspace_id=credential.workspace_id,
                action="credential.error",
                target_type="credential",
                target_id=credential.id,
                details=details,
            )
        session.flush()

    # =====================================================================
    # Selezione
    # =====================================================================
    @staticmethod
    def _model_for(provider: Provider, run_input: Any) -> str:
        requested = run_input.get("model") if isinstance(run_input, dict) else None
        if isinstance(requested, str) and requested.strip():
            return requested.strip()
        if provider.default_model:
            return provider.default_model
        if provider.kind == "fake":
            specs = (provider.adapter_options or {}).get("models")
            if isinstance(specs, list) and specs and isinstance(specs[0], dict) and specs[0].get("id"):
                return str(specs[0]["id"])
            return "fake-chat"
        raise PoolUnavailable("model_required: indica `model` nel run o imposta `default_model` sul provider")

    @staticmethod
    def resolve_model(provider: Provider, run_input: Any = None) -> str:
        """Modello risolto per il provider senza richiedere una credenziale.

        Con `run_input` vuoto usa il default del provider (o `fake-chat` per
        l'adapter fake), come la selezione pinnata del verifier.
        """

        return CredentialPool._model_for(provider, run_input if run_input is not None else {})

    def reveal_credential(self, session: Session, provider: Provider, credential: Credential) -> str:
        """Rivela il segreto di una credenziale specifica (per l'eredità del target del parent)."""

        return self._reveal(session, provider, credential)

    def _reveal(self, session: Session, provider: Provider, credential: Credential) -> str:
        repo = CredentialSecretRepository(session, self.vault)
        try:
            return repo.reveal(
                workspace_id=credential.workspace_id,
                provider_id=provider.id,
                credential_id=credential.id,
            )
        except VaultError as exc:
            raise PoolUnavailable("vault_locked: il vault dei segreti non è disponibile") from exc
        except LookupError as exc:
            raise PoolUnavailable("credential_missing: la credenziale non ha un segreto nel vault") from exc

    def _spent(self, session: Session, *, credential_id: str, since: datetime) -> tuple[int, int, Decimal]:
        row = session.execute(
            select(
                func.count(UsageEvent.id),
                func.coalesce(func.sum(UsageEvent.tokens_in + UsageEvent.tokens_out), 0),
                func.coalesce(func.sum(UsageEvent.cost_usd), 0),
            ).where(UsageEvent.credential_id == credential_id, UsageEvent.created_at >= since)
        ).one()
        return int(row[0] or 0), int(row[1] or 0), to_decimal(row[2] or 0)

    def _group_consumption(self, session: Session, group: QuotaGroup, now: datetime) -> dict[str, Any]:
        return quota_group_consumption(session, group, now=now)

    def _eligible(
        self,
        session: Session,
        *,
        provider: Provider,
        credential: Credential,
        model: str,
        holder: str,
        excluded: set[str],
        now: datetime,
    ) -> bool:
        if credential.id in excluded:
            return False
        if not credential.enabled or credential.state not in ("active", "cooldown"):
            return False
        if credential.cooldown_until is not None and credential.cooldown_until > now:
            return False
        # state="cooldown" con cooldown_until scaduto → di nuovo eleggibile
        # (record_success riporterà lo stato ad "active").
        if credential.expires_at is not None and credential.expires_at <= now:
            return False
        if credential.models and model not in credential.models:
            return False
        lease = self.active_lease(credential.id, now=now)
        if lease is not None and lease.holder != holder:
            return False
        limits = credential.limits or {}
        rpm = limits.get("rpm_limit")
        tpm = limits.get("tpm_limit")
        budget = limits.get("budget") if isinstance(limits.get("budget"), dict) else None
        # Finestre della credenziale
        since_rate = _window_start(now, 60, None)
        req_60, tok_60, _ = self._spent(session, credential_id=credential.id, since=since_rate)
        if isinstance(rpm, int) and req_60 >= rpm:
            return False
        if isinstance(tpm, int) and tok_60 >= tpm:
            return False
        if budget is not None:
            window_name = str(budget.get("window") or "month")
            seconds = BUDGET_WINDOW_SECONDS.get(window_name, 2_592_000)
            since_budget = _window_start(now, seconds, None)
            _, _, spent = self._spent(session, credential_id=credential.id, since=since_budget)
            max_cost = to_decimal(budget.get("max_cost_usd"))
            if spent + self._pending_for("cred", credential.id) >= max_cost:
                return False
        # Quota group (tetto condiviso, minimo tra chiave e gruppo)
        group_id = credential.quota_group_id or provider.quota_group_id
        if group_id:
            group = session.get(QuotaGroup, group_id)
            if group is not None and group.workspace_id == credential.workspace_id:
                consumption = self._group_consumption(session, group, now)
                if group.rpm_limit is not None and consumption["rpm_used"] >= group.rpm_limit:
                    return False
                if group.tpm_limit is not None and consumption["tpm_used"] >= group.tpm_limit:
                    return False
                if group.budget_usd is not None and consumption["cost_usd"] + self._pending_for(
                    "group", group.id
                ) >= to_decimal(group.budget_usd):
                    return False
        return True

    def _choose_by_strategy(self, provider: Provider, candidates: list[Credential], run: Any) -> Credential:
        strategy = provider.strategy or "priority"
        if strategy == "sticky":
            # Affinità conversazione+provider → credenziale finché è eleggibile
            # (anche quando un solo candidato resta: l'affinità si aggiorna).
            conversation_id = getattr(run, "conversation_id", None)
            key = (provider.id, conversation_id or getattr(run, "id", ""))
            candidate_ids = {cred.id for cred in candidates}
            with self._lock:
                affinity = self._sticky.get(key)
                if affinity in candidate_ids:
                    return next(cred for cred in candidates if cred.id == affinity)
                chosen = candidates[0]
                self._sticky[key] = chosen.id
                return chosen
        if len(candidates) == 1:
            return candidates[0]
        if strategy == "round_robin":
            with self._lock:
                index = self._rr.get(provider.id, 0)
                self._rr[provider.id] = index + 1
            return candidates[index % len(candidates)]
        if strategy == "weighted_round_robin":
            weights = {cred.id: max(1, int(cred.weight or 1)) for cred in candidates}
            total = sum(weights.values())
            with self._lock:
                state = self._wrr.setdefault(provider.id, {})
                for cred in candidates:
                    state[cred.id] = state.get(cred.id, 0) + weights[cred.id]
                chosen = max(candidates, key=lambda cred: state.get(cred.id, 0))
                state[chosen.id] -= total
                for cred in candidates:
                    if cred.id not in weights:
                        state.pop(cred.id, None)
            return chosen
        if strategy == "least_used":
            return min(
                candidates,
                key=lambda cred: (self._uses.get(cred.id, 0), cred.created_at, cred.id),
            )
        # priority (default): prima credenziale eleggibile nell'ordine priorità/creazione
        return candidates[0]

    def select_target(
        self,
        session: Session,
        run: Any,
        *,
        excluded: set[str] | None = None,
        provider_id: str | None = None,
        model: str | None = None,
    ) -> PoolTarget:
        """Sceglie provider+credenziale+modello per il run (failover esclude le già fallite).

        `provider_id`/`model` sono override per una selezione mirata (es. il
        verifier indipendente di Auto Prompting v2): quando il provider è
        pinnato e `model` non è indicato si usa il default del provider, non il
        modello del run del generatore. Le regole di eleggibilità (enabled,
        cooldown, quarantena, lease, limiti, budget, quota group) restano le
        stesse del pool.
        """

        now = utc_now()
        excluded = set(excluded or ())
        model_override = model.strip() if isinstance(model, str) and model.strip() else None
        pinned_provider = bool(provider_id and str(provider_id).strip())
        if pinned_provider:
            wanted_provider: Any = str(provider_id).strip()
        else:
            wanted_provider = run.input.get("provider_id") if isinstance(run.input, dict) else None
        if wanted_provider:
            provider = session.get(Provider, str(wanted_provider))
            providers = (
                [provider]
                if provider is not None and provider.workspace_id == run.workspace_id and provider.enabled
                else []
            )
            if not providers:
                raise PoolUnavailable(
                    f"provider_unavailable: provider {wanted_provider} non trovato o disabilitato"
                )
        else:
            providers = list(
                session.scalars(
                    select(Provider)
                    .where(Provider.workspace_id == run.workspace_id, Provider.enabled.is_(True))
                    .order_by(Provider.created_at.asc())
                )
            )
        last_reason = "provider_unavailable: nessun provider abilitato"
        for provider in providers:
            try:
                if model_override is not None:
                    chosen_model = model_override
                elif pinned_provider:
                    # Provider pinnato senza modello esplicito: default del
                    # provider, non il modello eventualmente pinnato dal run.
                    chosen_model = self._model_for(provider, {})
                else:
                    chosen_model = self._model_for(provider, run.input)
            except PoolUnavailable as exc:
                last_reason = exc.reason
                continue
            credentials = list(
                session.scalars(
                    select(Credential)
                    .where(Credential.provider_id == provider.id, Credential.workspace_id == run.workspace_id)
                    .order_by(Credential.priority.asc(), Credential.created_at.asc())
                )
            )
            eligible = [
                cred
                for cred in credentials
                if self._eligible(
                    session,
                    provider=provider,
                    credential=cred,
                    model=chosen_model,
                    holder=str(run.id),
                    excluded=excluded,
                    now=now,
                )
            ]
            if not eligible:
                last_reason = (
                    f"provider_unavailable: nessuna credenziale eleggibile per {provider.name!r} "
                    "(disabilitate/in cooldown/quarantena/lease/limiti/budget)"
                )
                continue
            best_priority = min(cred.priority for cred in eligible)
            candidates = [cred for cred in eligible if cred.priority == best_priority]
            chosen = self._choose_by_strategy(provider, candidates, run)
            secret = self._reveal(session, provider, chosen)
            lease_id = self.acquire_lease(chosen.id, holder=str(run.id))
            with self._lock:
                self._uses[chosen.id] = self._uses.get(chosen.id, 0) + 1
            return PoolTarget(
                provider=provider,
                credential=chosen,
                secret=secret,
                model=chosen_model,
                lease_id=lease_id,
            )
        raise PoolUnavailable(last_reason)


def secrets_token() -> str:
    import secrets

    return secrets.token_hex(8)


__all__ = [
    "BUDGET_WINDOW_SECONDS",
    "FAILOVER_CLASSES",
    "QUARANTINE_CLASSES",
    "WINDOW_SECONDS",
    "CredentialPool",
    "Lease",
    "PoolTarget",
    "PoolUnavailable",
    "quota_group_consumption",
]
