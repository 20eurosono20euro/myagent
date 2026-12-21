"""Dipendenze FastAPI: container, autenticazione, scope, audience admin, idempotenza.

Scope dei token operatore (`read`/`write`/`approve`, docs/03-security.md §3.2):
gerarchia cumulativa `read < write < approve`; `admin` soddisfa tutti (i
dispositivi admin hanno comunque `read,write,approve,admin`).

- `read`: tutte le GET e le operazioni di sola lettura, inclusi i ticket SSE;
- `write`: mutazioni di progetto/run/conversazione, input ai run, modifica del
  piano, rewind dei checkpoint, creazione conversazioni/messaggi;
- `approve`: decisioni sulle approvazioni (`POST /approvals/{id}/decision`) e
  approvazione del piano (`POST /runs/{id}/plan/approve`).

Un token con `write` può quindi anche leggere; uno con `approve` può leggere,
scrivere e approvare. Un token con solo `read` non può mutare né approvare.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Literal

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from myagentd.auth.idempotency import Idempotency
from myagentd.auth.tokens import AuthContext
from myagentd.core.container import AppContainer
from myagentd.core.errors import AppError, forbidden, unauthenticated

RequiredScope = Literal["read", "write", "approve"]

# Scope accettati per ciascuno scope richiesto (gerarchia cumulativa; `admin`
# soddisfa tutto). `read` è implicito in `write`/`approve`; `write` in `approve`.
_SCOPE_ACCEPTS: dict[RequiredScope, frozenset[str]] = {
    "read": frozenset({"read", "write", "approve", "admin"}),
    "write": frozenset({"write", "approve", "admin"}),
    "approve": frozenset({"approve", "admin"}),
}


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


def has_required_scope(ctx: AuthContext, required: RequiredScope) -> bool:
    """True se il contesto soddisfa lo scope richiesto secondo la gerarchia."""

    accepted = _SCOPE_ACCEPTS[required]
    return any(scope in accepted for scope in ctx.scopes)


def assert_scope(ctx: AuthContext, required: RequiredScope) -> None:
    """Solleva 403 `forbidden` se il token non ha lo scope richiesto."""

    if has_required_scope(ctx, required):
        return
    raise forbidden(
        f"Questa operazione richiede lo scope `{required}`.",
        action=(
            "Usa un dispositivo o un token con lo scope richiesto "
            "(gerarchia: read < write < approve; admin soddisfa tutti)."
        ),
    )


def _require_scope(required: RequiredScope) -> Callable[[Request], AuthContext]:
    def _dependency(request: Request) -> AuthContext:
        ctx = require_auth(request)
        assert_scope(ctx, required)
        return ctx

    _dependency.__name__ = f"require_{required}"
    _dependency.__qualname__ = f"require_{required}"
    return _dependency


require_read = _require_scope("read")
require_write = _require_scope("write")
require_approve = _require_scope("approve")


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


def json_responder(
    *,
    etag: Callable[[dict[str, Any]], str | None] | None = None,
    location: Callable[[dict[str, Any]], str | None] | None = None,
) -> Callable[[dict[str, Any] | None, int], Response]:
    """Responder per `run_action`: JSON con status e header derivati dal body.

    Il body di replay è identico a quello originale, quindi `Location`/`ETag`
    vengono ricalcolati dal body anche sulla risposta idempotente.
    """

    def respond(result: dict[str, Any] | None, status: int) -> Response:
        if result is None:
            return Response(status_code=204)
        headers: dict[str, str] = {}
        if etag is not None:
            etag_value = etag(result)
            if etag_value:
                headers["ETag"] = etag_value
        if location is not None:
            location_value = location(result)
            if location_value:
                headers["Location"] = location_value
        return JSONResponse(status_code=status, content=result, headers=headers)

    return respond


def run_action(
    request: Request,
    *,
    scope: str,
    body: dict[str, Any],
    action: Callable[[Session], dict[str, Any] | None],
    success_status: int = 200,
    idempotency: str = "required",
    respond: Callable[[dict[str, Any] | None, int], Response] | None = None,
) -> Response:
    """Esegue un'azione in una transazione, con idempotenza opzionale o obbligatoria.

    - `idempotency="required"`: header obbligatorio (400 se manca);
    - `idempotency="optional"`: replay solo se l'header è presente;
    - `idempotency="none"`: nessuna gestione idempotente.
    - `respond`: costruttore della risposta (default JSON con status; `None` →
      204). Riceve `(body, status)` sia per l'azione fresca sia per il replay,
      così header derivati dal body (Location/ETag) sono preservati.
    Replay con stessa chiave e stesso body → stessa risposta, senza rieseguire
    l'azione; body diverso → 409 `idempotency_conflict`. In caso di errore la
    transazione fa rollback e non viene memorizzata una risposta.
    """

    container = get_container(request)
    responder = respond or _respond
    key: str | None = None
    if idempotency != "none":
        key = idempotency_key(request, required=(idempotency == "required"))
    with container.db.session() as session:
        if key is not None:
            replay = Idempotency.lookup(
                session, scope=scope, key=key, body=body, identity=container.auth.identity
            )
            if replay is not None:
                return responder(replay.body, replay.status)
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
        return responder(result, effective_status)


__all__ = [
    "assert_scope",
    "bearer_token",
    "client_key",
    "get_container",
    "has_required_scope",
    "idempotency_key",
    "json_responder",
    "optional_auth",
    "require_admin",
    "require_admin_actor",
    "require_approve",
    "require_auth",
    "require_read",
    "require_write",
    "run_action",
]
