"""Servizio di autenticazione: bootstrap, pairing, sessioni, dispositivi.

Modello (docs/03-security.md §3, docs/api/contract.md §3, OpenAPI):

- **bootstrap** locale (solo admin listener e solo loopback, solo se non esistono
  dispositivi): segreto monouso in `runtime_dir/bootstrap.json` (0600, TTL breve);
  crea il dispositivo admin locale e una sessione (access + refresh).
- **pairing**: un dispositivo admin avvia (`start`) e ottiene codice monouso +
  QR; il nuovo dispositivo presenta il codice (`complete`) e resta
  `pending_confirmation` senza token; l'admin conferma (`confirm`, crea il
  dispositivo); il nuovo dispositivo ritira i token (`claim`). Solo con
  `require_confirmation=false` esplicito `complete` emette già i token.
- **sessioni**: access token opaco breve (15 min), refresh monouso rotante; il
  riuso di un refresh già ruotato revoca l'intera famiglia ed è auditato.
- **pairing**: codice monouso con hash Argon2id, scadenza, rate limit per IP e
  per pairing, nessun token senza conferma. Codici e nonce non compaiono mai nei
  log/audit.
- **dispositivi**: scope espliciti (`read`, `write`, `approve`, `admin`); un
  dispositivo revocato invalida tutte le sessioni.
- le azioni admin richiedono scope `admin` e una sessione recente
  (`admin_recent_seconds`); le route admin esistono solo sul listener admin
  (404 sul listener operatore, ADR-0012).
"""

from __future__ import annotations

import contextlib
import hmac
import json
import os
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.orm import Session

from myagentd.auth.identity import ServerIdentity
from myagentd.auth.rate_limit import RateLimiter, RateLimitResult, rate_limit_headers
from myagentd.auth.tokens import (
    ADMIN_SCOPES,
    OPERATOR_SCOPES,
    AuthContext,
    hash_token,
    new_access_token,
    new_refresh_token,
    tokens_equal,
)
from myagentd.core.errors import AppError, forbidden, not_found, unauthenticated
from myagentd.core.ids import new_id
from myagentd.core.logging import iso_z, utc_now
from myagentd.core.pagination import clamp_limit, decode_cursor, encode_cursor
from myagentd.core.paths import AppPaths
from myagentd.core.redaction import Redactor, default_redactor, set_process_redactor
from myagentd.core.settings import Settings
from myagentd.db.models import Device, DeviceSession, PairingRequest, Workspace
from myagentd.db.repositories import LOCAL_WORKSPACE_ID, AuditRepository, WorkspaceRepository

BOOTSTRAP_FILENAME = "bootstrap.json"
ADMIN_REAUTH_FILENAME = "admin-token.json"
PAIRING_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # niente 0/O/1/I
PAIRING_CODE_LENGTH = 8
_PAIRING_HASHER = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)

LOOPBACK_PEERS = frozenset({"127.0.0.1", "::1", "localhost"})
_TERMINAL_PAIRING_STATUSES = frozenset({"completed", "cancelled", "expired"})


def is_loopback_peer(host: str | None) -> bool:
    return (host or "").strip().lower() in LOOPBACK_PEERS


def generate_pairing_code() -> str:
    """Codice monouso leggibile `XXXX-XXXX` (8 caratteri dall'alfabeto senza ambiguità)."""

    raw = "".join(secrets.choice(PAIRING_ALPHABET) for _ in range(PAIRING_CODE_LENGTH))
    return f"{raw[:4]}-{raw[4:]}"


def normalize_pairing_code(code: str) -> str:
    return "".join(ch for ch in code.upper() if ch.isalnum())


def hash_pairing_code(code: str, hasher: PasswordHasher | None = None) -> str:
    normalized = normalize_pairing_code(code)
    return (hasher or _PAIRING_HASHER).hash(normalized)


def verify_pairing_code(code_hash: str, code: str, hasher: PasswordHasher | None = None) -> bool:
    normalized = normalize_pairing_code(code)
    if len(normalized) != PAIRING_CODE_LENGTH:
        return False
    try:
        return (hasher or _PAIRING_HASHER).verify(code_hash, normalized)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


class AuthService:
    def __init__(
        self,
        *,
        settings: Settings,
        paths: AppPaths,
        redactor: Redactor | None = None,
        rate_limiter: RateLimiter | None = None,
        identity: ServerIdentity | None = None,
        pairing_hasher: PasswordHasher | None = None,
    ) -> None:
        self.settings = settings
        self.paths = paths
        self.redactor = redactor or default_redactor
        # Il Redactor attivo del processo serve ai repository (audit) anche
        # quando un chiamante non lo passa esplicitamente (F-06/N-01).
        set_process_redactor(self.redactor)
        self.rate_limiter = rate_limiter or RateLimiter()
        self.identity = identity or ServerIdentity(paths.data_dir)
        self.pairing_hasher = pairing_hasher or _PAIRING_HASHER
        self.bootstrap_file: Path = paths.runtime_dir / BOOTSTRAP_FILENAME
        self.admin_reauth_file: Path = paths.runtime_dir / ADMIN_REAUTH_FILENAME

    # =====================================================================
    # Helper interni
    # =====================================================================
    def _audit(
        self,
        session: Session,
        *,
        workspace_id: str,
        actor_type: str,
        actor_id: str | None,
        action: str,
        target_type: str | None = None,
        target_id: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        AuditRepository(session, redactor=self.redactor).append(
            workspace_id=workspace_id,
            actor_type=actor_type,
            actor_id=actor_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            details=details or {},
        )

    def _rate_limited(self, code: str, result: RateLimitResult) -> AppError:
        detail = (
            "Troppi tentativi di pairing. Riprova più tardi."
            if code == "pairing_rate_limited"
            else "Troppe richieste. Riprova più tardi."
        )
        return AppError(
            code,
            status=429,
            detail=detail,
            action=f"Riprova tra {max(1, result.reset_after)} secondi.",
            headers=rate_limit_headers(result),
        )

    def _check_rate(
        self, bucket: str, key: str, limit: int, *, code: str = "rate_limited"
    ) -> RateLimitResult:
        result = self.rate_limiter.check(bucket, key, limit=limit, window_seconds=60)
        if not result.allowed:
            raise self._rate_limited(code, result)
        return result

    def _check_pairing_attempts(self, pairing_id: str) -> None:
        result = self.rate_limiter.check(
            "pairing_attempts",
            pairing_id,
            limit=self.settings.rate_limit_pairing_attempts,
            window_seconds=60,
            consume=False,
        )
        if not result.allowed:
            raise self._rate_limited("pairing_rate_limited", result)

    def _pairing_failed(self, pairing_id: str) -> None:
        self.rate_limiter.record("pairing_attempts", pairing_id, window_seconds=60)

    @staticmethod
    def _effective_status(row: PairingRequest, now: datetime) -> str:
        if row.status in ("pending", "pending_confirmation", "confirmed") and row.expires_at <= now:
            return "expired"
        return row.status

    # =====================================================================
    # Bootstrap locale
    # =====================================================================
    def _write_bootstrap(self, *, secret: str, now: datetime, expires_at: datetime) -> None:
        self.bootstrap_file.parent.mkdir(parents=True, exist_ok=True)
        with contextlib.suppress(OSError):
            self.bootstrap_file.parent.chmod(0o700)
        payload = {
            "secret": secret,
            "created_at": iso_z(now),
            "expires_at": iso_z(expires_at),
        }
        tmp = self.bootstrap_file.with_name(f".{self.bootstrap_file.name}.tmp-{os.getpid()}")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(json.dumps(payload, ensure_ascii=False) + "\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, self.bootstrap_file)
            with contextlib.suppress(OSError):
                self.bootstrap_file.chmod(0o600)
        finally:
            if tmp.exists():
                with contextlib.suppress(OSError):
                    tmp.unlink()

    def _read_bootstrap(self) -> tuple[str, datetime] | None:
        if not self.bootstrap_file.exists():
            return None
        try:
            data = json.loads(self.bootstrap_file.read_text(encoding="utf-8"))
            secret = str(data["secret"])
            expires_at = datetime.fromisoformat(str(data["expires_at"]))
        except (OSError, json.JSONDecodeError, KeyError, ValueError):
            return None
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)
        if not secret:
            return None
        return secret, expires_at.astimezone(UTC)

    def _clear_bootstrap(self) -> None:
        with contextlib.suppress(FileNotFoundError):
            self.bootstrap_file.unlink()

    def ensure_bootstrap_secret(self, session: Session) -> None:
        """Crea/ruota il segreto di bootstrap se non esistono dispositivi; lo rimuove se esistono."""

        device_count = int(session.scalar(select(func.count()).select_from(Device)) or 0)
        if device_count > 0:
            self._clear_bootstrap()
            return
        now = utc_now()
        existing = self._read_bootstrap()
        if existing is not None and existing[1] > now:
            return
        self._write_bootstrap(
            secret="bts_" + secrets.token_urlsafe(32),
            now=now,
            expires_at=now + timedelta(seconds=self.settings.bootstrap_ttl_seconds),
        )

    def bootstrap_token(self) -> tuple[str, datetime] | None:
        """Segreto di bootstrap corrente per la CLI (None se assente/scaduto)."""

        current = self._read_bootstrap()
        if current is None or current[1] <= utc_now():
            return None
        return current

    # ------------------------------------------------------------------ step-up admin
    def _write_reauth_file(self, *, token: str, now: datetime, expires_at: datetime) -> None:
        path = self.admin_reauth_file
        path.parent.mkdir(parents=True, exist_ok=True)
        with contextlib.suppress(OSError):
            path.parent.chmod(0o700)
        payload = {"token": token, "created_at": iso_z(now), "expires_at": iso_z(expires_at)}
        tmp = path.with_name(f".{path.name}.tmp-{os.getpid()}")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(json.dumps(payload, ensure_ascii=False) + "\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, path)
            with contextlib.suppress(OSError):
                path.chmod(0o600)
        finally:
            if tmp.exists():
                with contextlib.suppress(OSError):
                    tmp.unlink()

    def _read_reauth_file(self) -> tuple[str, datetime] | None:
        path = self.admin_reauth_file
        if not path.exists():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            token = str(data["token"])
            expires_at = datetime.fromisoformat(str(data["expires_at"]))
        except (OSError, json.JSONDecodeError, KeyError, ValueError):
            return None
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)
        if not token:
            return None
        return token, expires_at.astimezone(UTC)

    def issue_admin_reauth_token(self) -> tuple[str, datetime]:
        """Crea un token monouso di step-up admin (CLI locale, file runtime 0600).

        Il token prova la presenza fisica sull'host: serve a rinnovare
        `authenticated_at` di una sessione admin non più recente. TTL breve
        (`admin_reauth_ttl_seconds`, default 120s); un nuovo token sostituisce
        il precedente.
        """

        now = utc_now()
        token = "rts_" + secrets.token_urlsafe(32)
        expires_at = now + timedelta(seconds=self.settings.admin_reauth_ttl_seconds)
        self._write_reauth_file(token=token, now=now, expires_at=expires_at)
        return token, expires_at

    def admin_reauth_expiry(self) -> datetime | None:
        current = self._read_reauth_file()
        if current is None or current[1] <= utc_now():
            return None
        return current[1]

    def step_up(self, session: Session, *, actor: AuthContext, reauth_token: str) -> dict[str, Any]:
        """Ri-autenticazione locale: token monouso → rinnova `authenticated_at` della famiglia.

        Contratto (docs/api/openapi.yaml `/auth/step-up`): 403 `reauth_token_invalid`
        per token mancante/invalido/scaduto/riusato, **senza distinguere** (nessun
        oracolo). 200 → `{reauthenticated, authenticated_at, admin_recent_until}`.
        """

        self._check_rate("step_up", actor.device_id, self.settings.rate_limit_auth_per_minute)
        now = utc_now()

        def _invalid() -> AppError:
            return AppError(
                "reauth_token_invalid",
                status=403,
                detail="Token di ri-autenticazione non valido, scaduto o già utilizzato.",
                action="Esegui `myagentd admin-token` sull'host del backend e riprova entro il TTL.",
            )

        path = self.admin_reauth_file
        current = self._read_reauth_file() if path.exists() else None
        if current is None:
            if path.exists():
                with contextlib.suppress(OSError):
                    path.unlink()
            raise _invalid()
        stored_token, expires_at = current
        if expires_at <= now:
            with contextlib.suppress(OSError):
                path.unlink()
            raise _invalid()
        if not hmac.compare_digest(stored_token, reauth_token):
            self.rate_limiter.record("step_up", actor.device_id, window_seconds=60)
            raise _invalid()
        # Monouso: il token viene invalidato prima di aggiornare la sessione.
        with contextlib.suppress(OSError):
            path.unlink()
        session.execute(
            update(DeviceSession)
            .where(DeviceSession.family_id == actor.family_id)
            .values(authenticated_at=now)
        )
        self._audit(
            session,
            workspace_id=actor.workspace_id,
            actor_type="device",
            actor_id=actor.device_id,
            action="auth.step_up",
            target_type="session",
            target_id=actor.session_id,
            details={"family_id": actor.family_id, "ttl_seconds": self.settings.admin_reauth_ttl_seconds},
        )
        session.flush()
        return {
            "reauthenticated": True,
            "authenticated_at": iso_z(now),
            "admin_recent_until": iso_z(now + timedelta(seconds=self.settings.admin_recent_seconds)),
        }

    def bootstrap(
        self,
        session: Session,
        *,
        secret: str,
        device_name: str | None,
        platform: str | None,
        app_version: str | None,
        peer_host: str | None,
    ) -> dict[str, Any]:
        """Registra il primo dispositivo admin locale (solo loopback, solo se vuoto)."""

        self._check_rate("auth", peer_host or "unknown", self.settings.rate_limit_auth_per_minute)
        if not is_loopback_peer(peer_host):
            raise forbidden(
                "Il bootstrap è consentito solo da loopback.",
                action="Esegui il bootstrap dall'host che ospita myagentd.",
            )
        device_count = int(session.scalar(select(func.count()).select_from(Device)) or 0)
        if device_count > 0:
            raise AppError(
                "conflict",
                detail="Bootstrap già eseguito: esistono dispositivi registrati.",
                action="Usa il pairing per aggiungere un dispositivo o ripristina l'accesso admin.",
            )
        now = utc_now()
        current = self._read_bootstrap()
        if current is None or current[1] <= now:
            raise forbidden(
                "Segreto di bootstrap non valido o scaduto.",
                action="Riavvia myagentd per generare un nuovo segreto o usa `myagentd bootstrap-token`.",
            )
        stored_secret, _ = current
        if not hmac.compare_digest(stored_secret, secret):
            raise forbidden(
                "Segreto di bootstrap non valido o scaduto.",
                action="Riavvia myagentd per generare un nuovo segreto o usa `myagentd bootstrap-token`.",
            )
        workspace = WorkspaceRepository(session).get_or_create_local()
        device = Device(
            id=new_id("dev"),
            workspace_id=workspace.id,
            name=(device_name or "Dispositivo locale")[:100],
            platform=(platform or "linux")[:32],
            app_version=(app_version or "unknown")[:64],
            scopes=list(ADMIN_SCOPES),
            status="active",
        )
        session.add(device)
        session.flush()
        tokens = self._issue_tokens(session, device, now=now)
        device.last_seen_at = now
        self._audit(
            session,
            workspace_id=workspace.id,
            actor_type="local",
            actor_id=None,
            action="auth.bootstrap",
            target_type="device",
            target_id=device.id,
            details={"platform": device.platform, "name": device.name},
        )
        self._clear_bootstrap()
        return tokens

    # =====================================================================
    # Token e sessioni
    # =====================================================================
    def _issue_tokens(
        self,
        session: Session,
        device: Device,
        *,
        family_id: str | None = None,
        now: datetime | None = None,
        authenticated_at: datetime | None = None,
    ) -> dict[str, Any]:
        issued_at = now or utc_now()
        first_auth = authenticated_at or issued_at
        access_token = new_access_token()
        refresh_token = new_refresh_token()
        self.redactor.register(access_token)
        self.redactor.register(refresh_token)
        row = DeviceSession(
            id=new_id("sess"),
            device_id=device.id,
            family_id=family_id or new_id("fam"),
            access_token_hash=hash_token(access_token),
            refresh_token_hash=hash_token(refresh_token),
            access_expires_at=issued_at + timedelta(seconds=self.settings.access_token_ttl_seconds),
            refresh_expires_at=issued_at + timedelta(seconds=self.settings.refresh_token_ttl_seconds),
            authenticated_at=first_auth,
            created_at=issued_at,
        )
        session.add(row)
        session.flush()
        return {
            "device_id": device.id,
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "Bearer",
            "expires_in": self.settings.access_token_ttl_seconds,
            "server_version": self.settings.version,
            "scopes": list(device.scopes),
        }

    def authenticate(self, session: Session, token: str) -> AuthContext:
        """Risolve un access token in `AuthContext`; 401 se invalido/scaduto/revocato."""

        self.redactor.register(token)
        now = utc_now()
        row = session.scalar(
            select(DeviceSession).where(DeviceSession.access_token_hash == hash_token(token))
        )
        if row is None:
            raise unauthenticated("Sessione non valida.")
        if row.revoked_at is not None:
            raise unauthenticated("Sessione revocata.", action="Effettua di nuovo login o pairing.")
        if row.access_expires_at <= now:
            raise unauthenticated(
                "Access token scaduto.",
                action="Rinnova la sessione con POST /api/v1/auth/refresh.",
            )
        device = session.get(Device, row.device_id)
        if device is None or device.status != "active":
            raise unauthenticated(
                "Dispositivo revocato o non attivo.", action="Effettua di nuovo il pairing."
            )
        device.last_seen_at = now
        session.flush()
        return AuthContext(
            device_id=device.id,
            session_id=row.id,
            family_id=row.family_id,
            workspace_id=device.workspace_id,
            scopes=tuple(device.scopes),
            device_name=device.name,
            platform=device.platform,
            authenticated_at=row.authenticated_at,
            session_expires_at=row.access_expires_at,
        )

    def assert_admin(self, ctx: AuthContext) -> None:
        """Verifica scope admin e freschezza della sessione (azioni sensibili)."""

        if not ctx.has_scope("admin"):
            raise forbidden(
                "Questa operazione richiede una sessione admin locale.",
                action="Usa l'app desktop locale o la CLI sull'host del backend.",
            )
        age = (utc_now() - ctx.authenticated_at).total_seconds()
        if age > self.settings.admin_recent_seconds:
            raise forbidden(
                "La sessione admin non è abbastanza recente per questa operazione.",
                action=(
                    "Esegui `myagentd admin-token` sull'host del backend e invia il token a "
                    "POST /api/v1/auth/step-up, poi riprova (il refresh non rinnova la freschezza)."
                ),
            )

    def interactive_recent(self, ctx: AuthContext) -> bool:
        """True se la PRIMA autenticazione interattiva è entro `admin_recent_seconds`.

        Il refresh ruota i token ma eredita `authenticated_at`: non rinnova la
        freschezza, quindi un refresh automatico non rende perpetua una sessione
        admin "recente".
        """

        age = (utc_now() - ctx.authenticated_at).total_seconds()
        return age <= self.settings.admin_recent_seconds

    def _revoke_family(self, session: Session, family_id: str, *, reason: str, now: datetime) -> int:
        rows = list(
            session.scalars(
                select(DeviceSession).where(
                    DeviceSession.family_id == family_id, DeviceSession.revoked_at.is_(None)
                )
            )
        )
        for row in rows:
            row.revoked_at = now
            row.revoked_reason = reason
        session.flush()
        return len(rows)

    def refresh(self, session: Session, *, refresh_token: str, client_key: str) -> dict[str, Any]:
        """Rotazione monouso: riuso → 401 e revoca della famiglia (persistita)."""

        self._check_rate("auth", client_key, self.settings.rate_limit_auth_per_minute)
        self.redactor.register(refresh_token)
        now = utc_now()
        row = session.scalar(
            select(DeviceSession).where(DeviceSession.refresh_token_hash == hash_token(refresh_token))
        )
        if row is None:
            raise unauthenticated("Refresh token non valido.", action="Effettua di nuovo login o pairing.")
        device = session.get(Device, row.device_id)
        if row.rotated_at is not None:
            # Riuso di un refresh già ruotato: revoca la famiglia e PERSISTI prima
            # di rispondere 401 (l'eccezione farebbe rollback della transazione).
            workspace_id = device.workspace_id if device is not None else LOCAL_WORKSPACE_ID
            revoked = self._revoke_family(session, row.family_id, reason="refresh_reuse", now=now)
            self._audit(
                session,
                workspace_id=workspace_id,
                actor_type="device",
                actor_id=row.device_id,
                action="auth.session.refresh_reuse",
                target_type="session",
                target_id=row.id,
                details={"family_id": row.family_id, "revoked_sessions": revoked},
            )
            session.commit()
            raise unauthenticated(
                "Refresh token già utilizzato: la sessione è stata revocata.",
                action="Effettua di nuovo login o pairing.",
            )
        if row.revoked_at is not None:
            raise unauthenticated("Sessione revocata.", action="Effettua di nuovo login o pairing.")
        if row.refresh_expires_at <= now:
            raise unauthenticated("Refresh token scaduto.", action="Effettua di nuovo login o pairing.")
        if device is None or device.status != "active":
            raise unauthenticated("Dispositivo revocato o non attivo.", action="Effettua di nuovo pairing.")
        row.rotated_at = now
        row.revoked_at = now
        row.revoked_reason = "rotated"
        tokens = self._issue_tokens(
            session, device, family_id=row.family_id, now=now, authenticated_at=row.authenticated_at
        )
        device.last_seen_at = now
        self._audit(
            session,
            workspace_id=device.workspace_id,
            actor_type="device",
            actor_id=device.id,
            action="auth.session.refreshed",
            target_type="session",
            target_id=tokens.get("session_id", row.id),
            details={"family_id": row.family_id},
        )
        return tokens

    def logout(self, session: Session, *, actor: AuthContext) -> None:
        now = utc_now()
        row = session.get(DeviceSession, actor.session_id)
        if row is not None and row.revoked_at is None:
            row.revoked_at = now
            row.revoked_reason = "logout"
            self._audit(
                session,
                workspace_id=actor.workspace_id,
                actor_type="device",
                actor_id=actor.device_id,
                action="auth.logout",
                target_type="session",
                target_id=actor.session_id,
            )
            session.flush()

    # =====================================================================
    # Pairing
    # =====================================================================
    def _pairing_view(self, row: PairingRequest, now: datetime) -> dict[str, Any]:
        status = self._effective_status(row, now)
        requesting: dict[str, str] | None = None
        if row.device_name is not None or row.device_platform is not None:
            requesting = {
                "name": row.device_name or "",
                "platform": row.device_platform or "unknown",
                "app_version": row.device_app_version or "unknown",
            }
        return {
            "pairing_id": row.id,
            "status": status,
            "require_confirmation": row.require_confirmation,
            "label": row.label,
            "expires_at": iso_z(row.expires_at),
            "created_at": iso_z(row.created_at),
            "device_id": row.requested_device_id,
            "requesting_device": requesting,
        }

    def start_pairing(
        self,
        session: Session,
        *,
        actor: AuthContext,
        ttl_seconds: int,
        label: str | None,
        require_confirmation: bool,
    ) -> dict[str, Any]:
        """Avvia una sessione di pairing (admin). Il codice in chiaro torna solo qui."""

        self._check_rate(
            "pairing_start",
            actor.device_id,
            self.settings.rate_limit_pairing_start_per_minute,
            code="pairing_rate_limited",
        )
        now = utc_now()
        expires_at = now + timedelta(seconds=ttl_seconds)
        code = generate_pairing_code()
        row = PairingRequest(
            id=new_id("pair"),
            workspace_id=actor.workspace_id,
            code_hash=hash_pairing_code(code, self.pairing_hasher),
            label=label,
            status="pending",
            require_confirmation=require_confirmation,
            created_at=now,
            expires_at=expires_at,
        )
        session.add(row)
        session.flush()
        self.redactor.register(code)
        fingerprint = self.identity.fingerprint()
        server_url = self.settings.server_public_url
        qr_payload = {
            "v": 1,
            "server_url": server_url,
            "pairing_id": row.id,
            "code": code,
            "fingerprint": fingerprint,
            "expires_at": iso_z(expires_at),
        }
        self._audit(
            session,
            workspace_id=actor.workspace_id,
            actor_type="device",
            actor_id=actor.device_id,
            action="auth.pairing.started",
            target_type="pairing",
            target_id=row.id,
            details={"require_confirmation": require_confirmation, "ttl_seconds": ttl_seconds},
        )
        return {
            "pairing_id": row.id,
            "code": code,
            "qr_payload": qr_payload,
            "expires_at": iso_z(expires_at),
            "server": {"url": server_url, "fingerprint": fingerprint},
            "require_confirmation": require_confirmation,
            "status": "pending",
            "pending_device": None,
        }

    def list_pairings(
        self, session: Session, *, actor: AuthContext, limit: int | None, after: str | None
    ) -> dict[str, Any]:
        """Elenca le richieste di pairing del solo workspace dell'admin (F-15)."""

        page_size = clamp_limit(limit)
        stmt = select(PairingRequest).where(PairingRequest.workspace_id == actor.workspace_id)
        if after:
            cursor_at, cursor_id = decode_cursor(after)
            stmt = stmt.where(
                or_(
                    PairingRequest.created_at < cursor_at,
                    and_(PairingRequest.created_at == cursor_at, PairingRequest.id < cursor_id),
                )
            )
        stmt = stmt.order_by(PairingRequest.created_at.desc(), PairingRequest.id.desc()).limit(page_size + 1)
        rows = list(session.scalars(stmt))
        has_more = len(rows) > page_size
        visible = rows[:page_size]
        now = utc_now()
        next_cursor = encode_cursor(visible[-1].created_at, visible[-1].id) if has_more and visible else None
        return {"items": [self._pairing_view(row, now) for row in visible], "next_cursor": next_cursor}

    def complete_pairing(
        self,
        session: Session,
        *,
        pairing_id: str,
        code: str,
        device_name: str,
        platform: str,
        app_version: str,
        client_nonce: str,
        client_key: str,
    ) -> dict[str, Any]:
        """Il nuovo dispositivo presenta codice e dati; senza conferma niente token."""

        now = utc_now()
        self._check_rate("auth", client_key, self.settings.rate_limit_auth_per_minute)
        self._check_pairing_attempts(pairing_id)
        row = session.get(PairingRequest, pairing_id)
        if row is None:
            self._pairing_failed(pairing_id)
            raise AppError(
                "pairing_expired",
                detail="Sessione di pairing inesistente o scaduta.",
                action="Chiedi un nuovo codice all'admin.",
            )
        if not verify_pairing_code(row.code_hash, code, self.pairing_hasher):
            self._pairing_failed(pairing_id)
            raise AppError(
                "pairing_expired",
                detail="Codice di pairing non valido o scaduto.",
                action="Chiedi un nuovo codice all'admin.",
            )
        status = self._effective_status(row, now)
        if status == "expired":
            if row.status not in _TERMINAL_PAIRING_STATUSES:
                row.status = "expired"
                session.flush()
            raise AppError(
                "pairing_expired",
                detail="Sessione di pairing scaduta.",
                action="Chiedi un nuovo codice all'admin.",
            )
        if status == "pending_confirmation":
            raise AppError(
                "pairing_pending",
                detail="Il dispositivo è già in attesa di conferma admin.",
                action="Attendi la conferma admin, poi chiama POST /api/v1/auth/pairings/{pairing_id}/claim.",
            )
        if status == "confirmed":
            raise AppError(
                "conflict",
                detail="Pairing già confermato: usa claim per ritirare le credenziali.",
                action="Chiama POST /api/v1/auth/pairings/{pairing_id}/claim.",
            )
        if status != "pending":
            code_name = "pairing_expired" if status == "expired" else "conflict"
            raise AppError(
                code_name,
                detail=f"Pairing non più utilizzabile (stato: {status}).",
                action="Chiedi un nuovo codice all'admin.",
            )

        row.device_name = device_name[:100]
        row.device_platform = platform[:32]
        row.device_app_version = app_version[:64]
        row.client_nonce_hash = hash_token(client_nonce)

        if row.require_confirmation:
            row.status = "pending_confirmation"
            session.flush()
            self._audit(
                session,
                workspace_id=row.workspace_id,
                actor_type="device",
                actor_id=None,
                action="auth.pairing.completed",
                target_type="pairing",
                target_id=row.id,
                details={
                    "device_name": row.device_name,
                    "platform": row.device_platform,
                    "require_confirmation": True,
                },
            )
            return {
                "status": "pending_confirmation",
                "pairing_id": row.id,
                "expires_at": iso_z(row.expires_at),
                "device_id": None,
                "access_token": None,
                "refresh_token": None,
                "token_type": None,
                "expires_in": None,
            }

        # require_confirmation=false: impostazione admin esplicita, credenziale subito
        device = Device(
            id=new_id("dev"),
            workspace_id=row.workspace_id,
            name=row.device_name,
            platform=row.device_platform or "unknown",
            app_version=row.device_app_version,
            scopes=list(OPERATOR_SCOPES),
            status="active",
        )
        session.add(device)
        session.flush()
        row.requested_device_id = device.id
        row.status = "completed"
        row.claimed_at = now
        device.last_seen_at = now
        tokens = self._issue_tokens(session, device, now=now)
        self._audit(
            session,
            workspace_id=row.workspace_id,
            actor_type="device",
            actor_id=device.id,
            action="auth.pairing.completed",
            target_type="pairing",
            target_id=row.id,
            details={"device_name": device.name, "platform": device.platform, "require_confirmation": False},
        )
        return {
            "status": "paired",
            "pairing_id": row.id,
            "expires_at": iso_z(row.expires_at),
            "device_id": device.id,
            "access_token": tokens["access_token"],
            "refresh_token": tokens["refresh_token"],
            "token_type": tokens["token_type"],
            "expires_in": tokens["expires_in"],
        }

    def confirm_pairing(self, session: Session, *, actor: AuthContext, pairing_id: str) -> None:
        """Conferma admin: crea il dispositivo richiedente e abilita il claim."""

        now = utc_now()
        row = session.get(PairingRequest, pairing_id)
        if row is None or row.workspace_id != actor.workspace_id:
            raise not_found("Sessione di pairing")
        status = self._effective_status(row, now)
        if status == "expired":
            if row.status not in _TERMINAL_PAIRING_STATUSES:
                row.status = "expired"
                session.flush()
            raise AppError(
                "pairing_expired",
                detail="Sessione di pairing scaduta.",
                action="Avvia un nuovo pairing.",
            )
        if status == "pending":
            raise AppError(
                "conflict",
                detail="Il dispositivo non ha ancora presentato la richiesta di pairing.",
                action="Chiedi al nuovo dispositivo di completare il pairing, poi conferma.",
            )
        if status == "confirmed":
            return  # idempotente
        if status == "pending_confirmation":
            device = Device(
                id=new_id("dev"),
                workspace_id=row.workspace_id,
                name=row.device_name or "Dispositivo",
                platform=row.device_platform or "unknown",
                app_version=row.device_app_version,
                scopes=list(OPERATOR_SCOPES),
                status="active",
            )
            session.add(device)
            session.flush()
            row.requested_device_id = device.id
            row.status = "confirmed"
            row.confirmed_at = now
            session.flush()
            self._audit(
                session,
                workspace_id=row.workspace_id,
                actor_type="device",
                actor_id=actor.device_id,
                action="auth.pairing.confirmed",
                target_type="pairing",
                target_id=row.id,
                details={"device_id": device.id, "device_name": device.name, "platform": device.platform},
            )
            return
        if status == "completed":
            raise AppError(
                "conflict",
                detail="Pairing già completato: il dispositivo ha già ritirato le credenziali.",
            )
        if status == "cancelled":
            raise AppError("conflict", detail="Pairing annullato.")
        raise AppError("conflict", detail=f"Pairing non confermabile (stato: {status}).")

    def claim_pairing(
        self,
        session: Session,
        *,
        pairing_id: str,
        code: str,
        client_nonce: str,
        client_key: str,
    ) -> dict[str, Any]:
        """Dopo la conferma admin, emette access + refresh token per il nuovo dispositivo."""

        now = utc_now()
        self._check_rate("auth", client_key, self.settings.rate_limit_auth_per_minute)
        self._check_pairing_attempts(pairing_id)
        row = session.get(PairingRequest, pairing_id)
        if row is None:
            self._pairing_failed(pairing_id)
            raise AppError(
                "pairing_expired",
                detail="Sessione di pairing inesistente o scaduta.",
                action="Chiedi un nuovo codice all'admin.",
            )
        if not verify_pairing_code(row.code_hash, code, self.pairing_hasher):
            self._pairing_failed(pairing_id)
            raise AppError(
                "pairing_expired",
                detail="Codice di pairing non valido o scaduto.",
                action="Chiedi un nuovo codice all'admin.",
            )
        status = self._effective_status(row, now)
        if status == "expired":
            if row.status not in _TERMINAL_PAIRING_STATUSES:
                row.status = "expired"
                session.flush()
            raise AppError(
                "pairing_expired",
                detail="Sessione di pairing scaduta.",
                action="Chiedi un nuovo codice all'admin.",
            )
        if status in ("pending", "pending_confirmation"):
            self._pairing_failed(pairing_id)
            raise AppError(
                "pairing_not_confirmed",
                detail="Il pairing non è ancora stato confermato da un dispositivo admin.",
                action="Attendi la conferma admin e riprova.",
            )
        if status == "completed":
            raise AppError(
                "conflict",
                detail="Pairing già utilizzato: le credenziali sono già state emesse.",
                action="Effettua un nuovo pairing se ti servono nuove credenziali.",
            )
        if status == "cancelled":
            raise AppError("conflict", detail="Pairing annullato.")
        if status != "confirmed":
            raise AppError("conflict", detail=f"Pairing non utilizzabile (stato: {status}).")

        stored_nonce = row.client_nonce_hash
        if stored_nonce is None or not tokens_equal(stored_nonce, hash_token(client_nonce)):
            self._pairing_failed(pairing_id)
            raise AppError(
                "pairing_expired",
                detail="Codice o nonce di pairing non validi.",
                action="Ripeti complete e claim con gli stessi dati, o chiedi un nuovo codice.",
            )
        device = session.get(Device, row.requested_device_id) if row.requested_device_id else None
        if device is None or device.status != "active":
            raise AppError(
                "pairing_expired",
                detail="Il dispositivo del pairing non è più disponibile.",
                action="Chiedi un nuovo codice all'admin.",
            )
        row.status = "completed"
        row.claimed_at = now
        device.last_seen_at = now
        tokens = self._issue_tokens(session, device, now=now)
        self._audit(
            session,
            workspace_id=row.workspace_id,
            actor_type="device",
            actor_id=device.id,
            action="auth.pairing.claimed",
            target_type="pairing",
            target_id=row.id,
            details={"device_id": device.id},
        )
        return tokens

    def cancel_pairing(
        self,
        session: Session,
        *,
        actor: AuthContext | None,
        pairing_id: str,
        code: str | None,
        client_nonce: str | None,
        client_key: str,
    ) -> None:
        """Annulla un pairing: da sessione admin oppure dal richiedente con code+nonce.

        F-15: una sessione operatore autenticata dello stesso workspace non basta;
        serve la prova del richiedente (codice monouso + `client_nonce`, gli
        stessi usati in `complete`). Il pairing di un altro workspace non è
        visibile nemmeno a una sessione admin (404, nessun IDOR).
        """

        now = utc_now()
        row = session.get(PairingRequest, pairing_id)
        if row is None:
            raise not_found("Sessione di pairing")
        if actor is not None and actor.is_admin:
            if row.workspace_id != actor.workspace_id:
                raise not_found("Sessione di pairing")
            actor_type: str = "device"
            actor_id: str | None = actor.device_id
        else:
            self._check_rate("auth", client_key, self.settings.rate_limit_auth_per_minute)
            self._check_pairing_attempts(pairing_id)
            if not code or not client_nonce:
                raise forbidden(
                    "Serve una sessione admin oppure il codice e il client_nonce del pairing.",
                    action="Chiama cancel dal dispositivo richiedente con code e client_nonce, o da una sessione admin.",
                )
            if not verify_pairing_code(row.code_hash, code, self.pairing_hasher):
                self._pairing_failed(pairing_id)
                raise forbidden(
                    "Codice o nonce di pairing non validi.",
                    action="Verifica di usare gli stessi dati di complete.",
                )
            stored_nonce = row.client_nonce_hash
            if stored_nonce is None or not tokens_equal(stored_nonce, hash_token(client_nonce)):
                self._pairing_failed(pairing_id)
                raise forbidden(
                    "Codice o nonce di pairing non validi.",
                    action="Verifica di usare gli stessi dati di complete.",
                )
            actor_type = "device"
            actor_id = row.requested_device_id or (actor.device_id if actor is not None else None)

        status = self._effective_status(row, now)
        if status == "completed":
            raise AppError(
                "conflict",
                detail="Il pairing è già completato e non può essere annullato.",
            )
        if status == "cancelled":
            return  # idempotente
        if status == "expired":
            if row.status not in _TERMINAL_PAIRING_STATUSES:
                row.status = "expired"
                session.flush()
            raise AppError("conflict", detail="Il pairing è già scaduto.")
        row.status = "cancelled"
        row.cancelled_at = now
        session.flush()
        self._audit(
            session,
            workspace_id=row.workspace_id,
            actor_type=actor_type,
            actor_id=actor_id,
            action="auth.pairing.cancelled",
            target_type="pairing",
            target_id=row.id,
            details={"by_admin": actor is not None},
        )

    # =====================================================================
    # Dispositivi
    # =====================================================================
    def _device_view(self, device: Device, *, current_device_id: str) -> dict[str, Any]:
        view: dict[str, Any] = {
            "id": device.id,
            "name": device.name,
            "platform": device.platform,
            "status": device.status,
            "last_seen_at": iso_z(device.last_seen_at) if device.last_seen_at else None,
            "last_access_at": iso_z(device.last_seen_at) if device.last_seen_at else None,
            "expires_at": None,
            "scopes": list(device.scopes),
            "created_at": iso_z(device.created_at),
            "current": device.id == current_device_id,
        }
        if device.app_version is not None:
            view["app_version"] = device.app_version
        return view

    def list_devices(
        self, session: Session, *, actor: AuthContext, limit: int | None, after: str | None
    ) -> dict[str, Any]:
        page_size = clamp_limit(limit)
        stmt = select(Device).where(Device.workspace_id == actor.workspace_id)
        if after:
            cursor_at, cursor_id = decode_cursor(after)
            stmt = stmt.where(
                or_(
                    Device.created_at < cursor_at,
                    and_(Device.created_at == cursor_at, Device.id < cursor_id),
                )
            )
        stmt = stmt.order_by(Device.created_at.desc(), Device.id.desc()).limit(page_size + 1)
        rows = list(session.scalars(stmt))
        has_more = len(rows) > page_size
        visible = rows[:page_size]
        next_cursor = encode_cursor(visible[-1].created_at, visible[-1].id) if has_more and visible else None
        return {
            "items": [self._device_view(device, current_device_id=actor.device_id) for device in visible],
            "next_cursor": next_cursor,
        }

    def _active_admin_devices(
        self, session: Session, workspace_id: str, *, exclude_id: str | None = None
    ) -> int:
        devices = list(
            session.scalars(
                select(Device).where(Device.workspace_id == workspace_id, Device.status == "active")
            )
        )
        return sum(1 for item in devices if "admin" in (item.scopes or []) and item.id != exclude_id)

    def revoke_device(self, session: Session, *, actor: AuthContext, device_id: str) -> None:
        now = utc_now()
        device = session.get(Device, device_id)
        if device is None or device.workspace_id != actor.workspace_id:
            raise not_found("Dispositivo")
        # Non è possibile revocare l'ultimo dispositivo admin attivo (niente
        # auto-lockout dal desktop; il CLI locale resta la via di recupero).
        if (
            device.status == "active"
            and "admin" in (device.scopes or [])
            and self._active_admin_devices(session, device.workspace_id, exclude_id=device.id) == 0
        ):
            raise AppError(
                "conflict",
                detail="Non è possibile revocare l'ultimo dispositivo admin attivo.",
                action="Aggiungi o riattiva un altro dispositivo admin, oppure usa la CLI locale per il recupero.",
            )
        if device.status != "revoked":
            device.status = "revoked"
            device.revoked_at = now
        session.execute(
            update(DeviceSession)
            .where(DeviceSession.device_id == device.id, DeviceSession.revoked_at.is_(None))
            .values(revoked_at=now, revoked_reason="device_revoked")
        )
        self._audit(
            session,
            workspace_id=actor.workspace_id,
            actor_type="device",
            actor_id=actor.device_id,
            action="auth.device.revoked",
            target_type="device",
            target_id=device.id,
            details={"device_name": device.name, "platform": device.platform},
        )
        session.flush()

    def workspace_ref(self, session: Session, workspace_id: str) -> dict[str, str]:
        workspace = session.get(Workspace, workspace_id)
        if workspace is None:
            return {"id": workspace_id, "name": "Workspace locale"}
        return {"id": workspace.id, "name": workspace.name}


__all__ = [
    "ADMIN_REAUTH_FILENAME",
    "BOOTSTRAP_FILENAME",
    "PAIRING_ALPHABET",
    "PAIRING_CODE_LENGTH",
    "AuthService",
    "generate_pairing_code",
    "hash_pairing_code",
    "is_loopback_peer",
    "normalize_pairing_code",
    "verify_pairing_code",
]
