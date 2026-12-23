"""Route di autenticazione, pairing e dispositivi (B-04, B-13).

- `router`: route condivise dai due listener (`complete`, `claim`, `cancel`,
  `refresh`, `me`, `logout`). Le route pubbliche di pairing non richiedono auth
  (usano il codice monouso); `cancel` accetta un admin oppure code+nonce.
- `admin_router`: route presenti SOLO sul listener admin (`bootstrap`, `start`,
  `pairings`, `confirm`, `devices`). Sul listener operatore rispondono 404
  (ADR-0012, B-13).

`PairingCompleteRequest`/`Claim`/`Start` richiedono `Idempotency-Key`; per
`bootstrap`, `confirm`, `cancel`, `refresh` è opzionale (OpenAPI).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Path, Query, Request, Response
from sqlalchemy import select

from myagentd.api.deps import (
    client_key,
    get_container,
    optional_auth,
    require_admin,
    require_admin_actor,
    require_auth,
    run_action,
)
from myagentd.api.schemas import (
    BootstrapRequest,
    PairingCancelRequest,
    PairingClaimRequest,
    PairingCompleteRequest,
    PairingStartRequest,
    RefreshRequest,
    StepUpRequest,
)
from myagentd.auth.tokens import AuthContext, hash_token
from myagentd.core.logging import iso_z
from myagentd.core.version import API_PREFIX
from myagentd.db.models import DeviceSession, PairingRequest

router = APIRouter(prefix=API_PREFIX, tags=["auth"])
admin_router = APIRouter(prefix=API_PREFIX, tags=["auth"])

PairingId = Path(min_length=1, max_length=80, description="ID della sessione di pairing")
DeviceId = Path(min_length=1, max_length=80, description="ID del dispositivo")


def _peer_rate_key(request: Request) -> str:
    """Chiave di fallback per il rate limit: peer diretto (loopback o IP).

    Usata solo da `bootstrap`, che non ha ancora un dispositivo/sessione: è la
    stessa forma di `client_key(request)`.
    """

    return client_key(request)


_UNKNOWN_RATE_SHARDS = 256


def _unknown_rate_key(prefix: str, value: str) -> str:
    """Chiave per token/ID sconosciuti dietro un peer condiviso (F-10).

    Un token o un ID sconosciuto non ricade più sull'unico bucket del peer
    (`127.0.0.1` dietro Tailscale Serve/reverse proxy): viene instradato in uno
    di 256 bucket derivati da SHA-256 (troncato, non reversibile). Token/ID
    distinti finiscono quasi sempre in bucket distinti, lo stesso valore resta
    limitato, e la cardinalità in memoria del limiter resta limitata a 256
    bucket per tipo invece di crescere con ogni valore arbitrario.
    """

    shard = int(hash_token(value)[:8], 16) % _UNKNOWN_RATE_SHARDS
    return f"{prefix}:{shard:02x}"


def _refresh_rate_key(request: Request, refresh_token: str) -> str:
    """Chiave rate limit del refresh: per dispositivo se il token è noto, altrimenti shard.

    Dietro Tailscale Serve/reverse proxy tutte le richieste arrivano da
    `127.0.0.1`: usare il dispositivo evita che un client esaurisca il bucket
    condiviso degli altri. Un token sconosciuto non ricade sul peer: va in uno
    shard stabile derivato dall'hash del token (F-10), così due token sconosciuti
    non si bloccano a vicenda e la cardinalità dei bucket resta limitata.
    """

    container = get_container(request)
    with container.db.session() as session:
        row = session.scalar(
            select(DeviceSession).where(DeviceSession.refresh_token_hash == hash_token(refresh_token))
        )
    if row is not None:
        return f"device:{row.device_id}"
    return _unknown_rate_key("unknown-token", refresh_token)


def _pairing_rate_key(request: Request, pairing_id: str) -> str:
    """Chiave rate limit del pairing: per sessione esistente, altrimenti shard (F-10)."""

    container = get_container(request)
    with container.db.session() as session:
        exists = session.get(PairingRequest, pairing_id) is not None
    if exists:
        return f"pairing:{pairing_id}"
    return _unknown_rate_key("unknown-pairing", pairing_id)


# =========================================================================
# Route condivise (listener operatore e admin)
# =========================================================================
@router.post(
    "/auth/pairing/complete",
    status_code=200,
    summary="Il nuovo dispositivo presenta codice e dati (nessun token senza conferma)",
)
def complete_pairing(body: PairingCompleteRequest, request: Request) -> Response:
    def action(session: Any) -> dict[str, Any]:
        return get_container(request).auth.complete_pairing(
            session,
            pairing_id=body.pairing_id,
            code=body.code,
            device_name=body.device.name,
            platform=body.device.platform,
            app_version=body.device.app_version,
            client_nonce=body.client_nonce,
            client_key=_pairing_rate_key(request, body.pairing_id),
        )

    return run_action(
        request,
        scope="auth.pairing.complete",
        body=body.model_dump(),
        action=action,
        success_status=200,
        idempotency="required",
    )


@router.post(
    "/auth/pairings/{pairing_id}/claim",
    status_code=200,
    summary="Il nuovo dispositivo ritira i token dopo la conferma admin",
)
def claim_pairing(
    request: Request,
    body: PairingClaimRequest,
    pairing_id: str = PairingId,
) -> Response:
    def action(session: Any) -> dict[str, Any]:
        return get_container(request).auth.claim_pairing(
            session,
            pairing_id=pairing_id,
            code=body.code,
            client_nonce=body.client_nonce,
            client_key=_pairing_rate_key(request, pairing_id),
        )

    return run_action(
        request,
        scope="auth.pairing.claim",
        body={"pairing_id": pairing_id, **body.model_dump()},
        action=action,
        success_status=200,
        idempotency="required",
    )


@router.post(
    "/auth/pairings/{pairing_id}/cancel",
    status_code=204,
    summary="Annulla una sessione di pairing",
)
def cancel_pairing(
    request: Request,
    pairing_id: str = PairingId,
    body: PairingCancelRequest | None = None,
) -> Response:
    actor: AuthContext | None = optional_auth(request)
    payload = body or PairingCancelRequest()

    def action(session: Any) -> None:
        get_container(request).auth.cancel_pairing(
            session,
            actor=actor,
            pairing_id=pairing_id,
            code=payload.code,
            client_nonce=payload.client_nonce,
            client_key=_pairing_rate_key(request, pairing_id),
        )

    return run_action(
        request,
        scope="auth.pairing.cancel",
        body={"pairing_id": pairing_id, **payload.model_dump()},
        action=action,
        success_status=204,
        idempotency="optional",
    )


@router.post("/auth/refresh", status_code=200, summary="Ruota la sessione (refresh monouso)")
def refresh_session(request: Request, body: RefreshRequest) -> Response:
    def action(session: Any) -> dict[str, Any]:
        return get_container(request).auth.refresh(
            session,
            refresh_token=body.refresh_token,
            client_key=_refresh_rate_key(request, body.refresh_token),
        )

    return run_action(
        request,
        scope="auth.refresh",
        body=body.model_dump(),
        action=action,
        success_status=200,
        idempotency="optional",
    )


@router.post("/auth/logout", status_code=204, summary="Revoca la sessione corrente")
def logout(request: Request, actor: AuthContext = Depends(require_auth)) -> Response:
    def action(session: Any) -> None:
        get_container(request).auth.logout(session, actor=actor)

    return run_action(
        request,
        scope="auth.logout",
        body={"session_id": actor.session_id},
        action=action,
        success_status=204,
        idempotency="none",
    )


@router.get("/auth/me", summary="Identità di dispositivo e sessione")
def me(request: Request, actor: AuthContext = Depends(require_auth)) -> dict[str, Any]:
    container = get_container(request)
    with container.db.session() as session:
        workspace = container.auth.workspace_ref(session, actor.workspace_id)
    return {
        "device_id": actor.device_id,
        "session_id": actor.session_id,
        "device_name": actor.device_name,
        "platform": actor.platform,
        "scopes": list(actor.scopes),
        "audience": request.app.state.role,
        "workspace": workspace,
        "session": {
            "expires_at": iso_z(actor.session_expires_at),
            "interactive_recent": container.auth.interactive_recent(actor),
        },
        "server_version": container.settings.version,
    }


# =========================================================================
# Route solo admin (listener admin; 404 sul listener operatore)
# =========================================================================
@admin_router.post(
    "/auth/bootstrap",
    status_code=200,
    summary="Bootstrap locale del primo dispositivo admin",
)
def bootstrap(request: Request, body: BootstrapRequest) -> Response:
    def action(session: Any) -> dict[str, Any]:
        device = body.device
        return get_container(request).auth.bootstrap(
            session,
            secret=body.bootstrap_secret,
            device_name=device.name if device else None,
            platform=device.platform if device else None,
            app_version=device.app_version if device else None,
            peer_host=client_key(request),
        )

    return run_action(
        request,
        scope="auth.bootstrap",
        body=body.model_dump(),
        action=action,
        success_status=200,
        idempotency="optional",
    )


@admin_router.post(
    "/auth/step-up",
    summary="Ri-autenticazione locale dell'admin (rinnova interactive_recent)",
)
def step_up(
    request: Request,
    body: StepUpRequest,
    actor: AuthContext = Depends(require_admin_actor),
) -> dict[str, Any]:
    container = get_container(request)
    with container.db.session() as session:
        return container.auth.step_up(session, actor=actor, reauth_token=body.reauth_token)


@admin_router.post(
    "/auth/pairing/start",
    status_code=201,
    summary="Avvia una sessione di pairing (admin)",
)
def start_pairing(
    request: Request,
    body: PairingStartRequest,
    actor: AuthContext = Depends(require_admin),
) -> Response:
    def action(session: Any) -> dict[str, Any]:
        return get_container(request).auth.start_pairing(
            session,
            actor=actor,
            ttl_seconds=body.ttl_seconds,
            label=body.label,
            require_confirmation=body.require_confirmation,
        )

    return run_action(
        request,
        scope="auth.pairing.start",
        body=body.model_dump(),
        action=action,
        success_status=201,
        idempotency="required",
    )


@admin_router.get("/auth/pairings", summary="Richieste di pairing (admin)")
def list_pairings(
    request: Request,
    limit: int | None = Query(default=None, ge=1, le=200),
    after: str | None = Query(default=None, max_length=512),
    actor: AuthContext = Depends(require_admin),
) -> dict[str, Any]:
    container = get_container(request)
    with container.db.session() as session:
        return container.auth.list_pairings(session, actor=actor, limit=limit, after=after)


@admin_router.post(
    "/auth/pairings/{pairing_id}/confirm",
    status_code=204,
    summary="Conferma il nuovo dispositivo in pairing (admin)",
)
def confirm_pairing(
    request: Request,
    pairing_id: str = PairingId,
    actor: AuthContext = Depends(require_admin),
) -> Response:
    def action(session: Any) -> None:
        get_container(request).auth.confirm_pairing(session, actor=actor, pairing_id=pairing_id)

    return run_action(
        request,
        scope="auth.pairing.confirm",
        body={"pairing_id": pairing_id},
        action=action,
        success_status=204,
        idempotency="optional",
    )


@admin_router.get("/devices", summary="Elenco dispositivi (admin)")
def list_devices(
    request: Request,
    limit: int | None = Query(default=None, ge=1, le=200),
    after: str | None = Query(default=None, max_length=512),
    actor: AuthContext = Depends(require_admin),
) -> dict[str, Any]:
    container = get_container(request)
    with container.db.session() as session:
        return container.auth.list_devices(session, actor=actor, limit=limit, after=after)


def _revoke(request: Request, actor: AuthContext, device_id: str) -> Response:
    def action(session: Any) -> None:
        get_container(request).auth.revoke_device(session, actor=actor, device_id=device_id)

    return run_action(
        request,
        scope="auth.device.revoke",
        body={"device_id": device_id},
        action=action,
        success_status=204,
        idempotency="optional",
    )


@admin_router.delete("/devices/{device_id}", status_code=204, summary="Revoca un dispositivo (admin)")
def delete_device(
    request: Request,
    device_id: str = DeviceId,
    actor: AuthContext = Depends(require_admin),
) -> Response:
    return _revoke(request, actor, device_id)


@admin_router.post(
    "/devices/{device_id}/revoke",
    status_code=204,
    summary="Alias di revoca dispositivo (admin)",
)
def revoke_device_alias(
    request: Request,
    device_id: str = DeviceId,
    actor: AuthContext = Depends(require_admin),
) -> Response:
    return _revoke(request, actor, device_id)


__all__ = ["admin_router", "router"]
