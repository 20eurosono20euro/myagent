"""Dipendenze FastAPI: container, autenticazione, audience admin, idempotenza."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from myagentd.auth.idempotency import Idempotency
from myagentd.auth.tokens import AuthContext
from myagentd.core.container import AppContainer
from myagentd.core.errors import AppError, forbidden, unauthenticated


def get_container(request: Request) -> AppContainer:
    container: AppContainer = request.app.state.container
    return container


def client_key(request: Request) -> str:
    """Chiave per rate limit: host del peer (loopback/IP) o `unknown`."""

    client = request.client
    if client is None or not client.host:
        return "unknown"
    return client.host


def bearer_token(request: Request) -> str | None:
    """Estrae il Bearer token; header presente ma malformato → 401."""

    header = request.headers.get("authorization")
    if header is None:
        return None
    scheme, separator, token = header.partition(" ")
    token = token.strip()
    if not separator or scheme.lower() != "bearer" or not token:
        raise unauthenticated(
            "Schema di autorizzazione non supportato: usa `Authorization: Bearer <access_token>`."
        )
    return token


def optional_auth(request: Request) -> AuthContext | None:
    token = bearer_token(request)
    if token is None:
        return None
    container = get_container(request)
    with container.db.session() as session:
        return container.auth.authenticate(session, token)


def require_auth(request: Request) -> AuthContext:
    ctx = optional_auth(request)
    if ctx is None:
        raise unauthenticated("Autenticazione richiesta: invia `Authorization: Bearer <access_token>`.")
    return ctx


def require_admin(request: Request) -> AuthContext:
    """Sessione admin locale con scope `admin` e freschezza sufficiente."""

    ctx = require_auth(request)
    get_container(request).auth.assert_admin(ctx)
    return ctx


def require_admin_actor(request: Request) -> AuthContext:
    """Sessione con scope `admin`, senza richiedere la freschezza (per lo step-up)."""

    ctx = require_auth(request)
    if not ctx.has_scope("admin"):
        raise forbidden(
            "Questa operazione richiede una sessione admin locale.",
            action="Usa l'app desktop locale o la CLI sull'host del backend.",
        )
    return ctx


def idempotency_key(request: Request, *, required: bool) -> str | None:
    raw = request.headers.get("idempotency-key")
    if raw is None:
        if not required:
            return None
        raise AppError(
            "validation_error",
            status=400,
            detail="Header Idempotency-Key obbligatorio per questa operazione.",
            action="Invia una chiave univoca (es. UUID) nell'header Idempotency-Key.",
            errors=[{"field": "header.Idempotency-Key", "message": "obbligatorio", "type": "missing"}],
        )
    key = raw.strip()
    if not key or len(key) > 200 or any(ord(ch) < 33 or ord(ch) > 126 for ch in key):
        raise AppError(
            "validation_error",
            status=400,
            detail="Idempotency-Key non valido (1-200 caratteri ASCII visibili).",
            action="Usa una chiave univoca e valida.",
            errors=[
                {"field": "header.Idempotency-Key", "message": "formato non valido", "type": "value_error"}
            ],
        )
    return key


def _respond(result: dict[str, Any] | None, status: int) -> Response:
    if result is None:
        return Response(status_code=204)
    return JSONResponse(status_code=status, content=result)


def run_action(
    request: Request,
    *,
    scope: str,
    body: dict[str, Any],
    action: Callable[[Session], dict[str, Any] | None],
    success_status: int = 200,
    idempotency: str = "required",
) -> Response:
    """Esegue un'azione in una transazione, con idempotenza opzionale o obbligatoria.

    - `idempotency="required"`: header obbligatorio (400 se manca);
    - `idempotency="optional"`: replay solo se l'header è presente;
    - `idempotency="none"`: nessuna gestione idempotente.
    Replay con stessa chiave e stesso body → stessa risposta, senza rieseguire
    l'azione; body diverso → 409 `idempotency_conflict`. In caso di errore la
    transazione fa rollback e non viene memorizzata una risposta.
    """

    container = get_container(request)
    key: str | None = None
    if idempotency != "none":
        key = idempotency_key(request, required=(idempotency == "required"))
    with container.db.session() as session:
        if key is not None:
            replay = Idempotency.lookup(
                session, scope=scope, key=key, body=body, identity=container.auth.identity
            )
            if replay is not None:
                return _respond(replay.body, replay.status)
        result = action(session)
        effective_status = 204 if result is None else success_status
        if key is not None:
            Idempotency.store(
                session,
                scope=scope,
                key=key,
                body=body,
                status=effective_status,
                response=result,
                identity=container.auth.identity,
                ttl_seconds=container.settings.idempotency_ttl_seconds,
            )
        return _respond(result, effective_status)


__all__ = [
    "bearer_token",
    "client_key",
    "get_container",
    "idempotency_key",
    "optional_auth",
    "require_admin",
    "require_admin_actor",
    "require_auth",
    "run_action",
]
