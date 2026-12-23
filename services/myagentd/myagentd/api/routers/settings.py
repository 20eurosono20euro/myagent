"""Impostazioni applicative (`GET/PATCH /settings`, contratto §10).

Solo listener admin (404 sul listener operatore, ADR-0012) e sessione admin
recente (`require_admin`): le modifiche di policy sono sensibili (R6). GET
restituisce `Settings` + header `ETag`; PATCH richiede `If-Match` (412
`precondition_failed` se manca o non combacia), fa merge parziale per sezione,
valida i campi con schema Pydantic `extra=forbid` (400 `validation_error`),
persiste in `app_settings` (contatore di versione = ETag), produce audit
`settings.updated` redatto e restituisce 200 + `ETag`.

La telemetria resta opt-in e disattivata di default; le impostazioni non
contengono segreti.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import JSONResponse

from myagentd.api.deps import get_container, require_admin
from myagentd.api.schemas import SettingsUpdate
from myagentd.auth.tokens import AuthContext
from myagentd.core.version import API_PREFIX
from myagentd.settings.service import SettingsService

admin_router = APIRouter(prefix=API_PREFIX, tags=["Settings", "admin"])


def _service(request: Request) -> SettingsService:
    return SettingsService.from_container(get_container(request))


def _json(view: dict[str, Any]) -> JSONResponse:
    return JSONResponse(status_code=200, content=view, headers={"ETag": str(view["etag"])})


@admin_router.get("/settings", summary="Impostazioni correnti (solo admin, ETag)")
def get_settings(request: Request, actor: AuthContext = Depends(require_admin)) -> JSONResponse:
    container = get_container(request)
    service = _service(request)
    with container.db.session() as session:
        view = service.get(session, workspace_id=actor.workspace_id)
    return _json(view)


@admin_router.patch("/settings", summary="Aggiorna le impostazioni (If-Match, merge parziale)")
def update_settings(
    request: Request,
    body: SettingsUpdate,
    if_match: str | None = Header(default=None, alias="If-Match"),
    actor: AuthContext = Depends(require_admin),
) -> JSONResponse:
    container = get_container(request)
    service = _service(request)
    payload = body.model_dump(exclude_unset=True)
    with container.db.session() as session:
        view = service.update(
            session,
            actor=actor,
            data=payload,
            if_match=if_match,
        )
    return _json(view)


__all__ = ["admin_router"]
