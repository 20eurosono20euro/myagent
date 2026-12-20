"""Route di sistema: `/status` (autenticata) e `/openapi.json` (autenticata).

- `/status`: stato sintetico per il client (DB, versione, provider per nome,
  code, scheduler), nessun segreto (contratto §2, OpenAPI StatusResponse).
- `/openapi.json`: schema OpenAPI 3.1 dell'app del listener corrente; esposto
  solo se `openapi_enabled=true` (default) e richiede auth (contratto §2 e §11).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select

from myagentd.api.deps import get_container, require_auth
from myagentd.auth.tokens import AuthContext
from myagentd.core.version import API_PREFIX, API_VERSION
from myagentd.db.migrate import current_revision
from myagentd.db.models import Provider

router = APIRouter(prefix=API_PREFIX, tags=["system"])
openapi_router = APIRouter(prefix=API_PREFIX, tags=["system"])


@router.get("/status", summary="Stato dettagliato del servizio (autenticato)")
def get_status(request: Request, actor: AuthContext = Depends(require_auth)) -> dict[str, Any]:
    _ = actor
    container = get_container(request)
    settings = container.settings
    database_ok = container.db.ping()
    with container.db.session() as session:
        providers = list(session.scalars(select(Provider).order_by(Provider.name)))
        provider_views = [
            {
                "name": provider.name,
                "status": (
                    "disabled"
                    if not provider.enabled
                    else (provider.health if provider.health and provider.health != "unknown" else "unknown")
                ),
            }
            for provider in providers
        ]
    revision = current_revision(container.paths.db_path) if database_ok else None
    return {
        "status": "ok" if database_ok else "degraded",
        "version": settings.version,
        "api_version": API_VERSION,
        "uptime_s": container.uptime_s,
        "database": {"ok": database_ok, "schema_version": revision},
        "service": {"state": "running"},
        "demo_mode": False,
        "providers": provider_views,
        "queues": [],
        "scheduler": {"running": False, "next_run_at": None},
    }


@openapi_router.get("/openapi.json", summary="Schema OpenAPI 3.1 (autenticato)")
def get_openapi(request: Request, actor: AuthContext = Depends(require_auth)) -> JSONResponse:
    _ = actor
    return JSONResponse(content=request.app.openapi())


__all__ = ["openapi_router", "router"]
