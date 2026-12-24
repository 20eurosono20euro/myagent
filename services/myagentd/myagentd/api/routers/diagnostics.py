"""Route admin di diagnostica e log (`GET /diagnostics`, `GET /logs`).

Servite solo sul listener admin (404 sul listener operatore, ADR-0012) e con
sessione admin recente (`require_admin`). Nessun segreto, stack trace o
percorso host non necessario: il report diagnostico dichiara cosa è stato
verificato, i log sono ri-redatti in uscita.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Request

from myagentd.api.deps import get_container, require_admin
from myagentd.auth.tokens import AuthContext
from myagentd.core.version import API_PREFIX
from myagentd.diagnostics.logs import list_logs
from myagentd.diagnostics.service import build_diagnostics

diagnostics_router = APIRouter(prefix=API_PREFIX, tags=["Diagnostics", "admin"])
logs_router = APIRouter(prefix=API_PREFIX, tags=["Logs", "admin"])

LogLevel = Literal["debug", "info", "warning", "error"]


@diagnostics_router.get("/diagnostics", summary="Report diagnostico redatto (solo admin)")
def get_diagnostics(request: Request, actor: AuthContext = Depends(require_admin)) -> dict[str, Any]:
    _ = actor
    return build_diagnostics(get_container(request))


@logs_router.get("/logs", summary="Log strutturati redatti, filtrati e paginati (solo admin)")
def get_logs(
    request: Request,
    level: LogLevel | None = Query(default=None, description="Filtra per livello di log."),
    component: str | None = Query(default=None, description="Filtra per componente."),
    run_id: str | None = Query(default=None, description="Filtra per run."),
    trace_id: str | None = Query(default=None, description="Filtra per trace_id."),
    from_ts: datetime | None = Query(
        default=None, alias="from", description="Inizio finestra (ISO 8601 UTC)."
    ),
    to_ts: datetime | None = Query(default=None, alias="to", description="Fine finestra (ISO 8601 UTC)."),
    limit: int | None = Query(default=None, ge=1, le=200),
    after: str | None = Query(default=None, max_length=512),
    actor: AuthContext = Depends(require_admin),
) -> dict[str, Any]:
    _ = actor
    container = get_container(request)
    log_dir = container.settings.resolve_paths().log_dir
    page = list_logs(
        log_dir,
        container.redactor,
        level=level,
        component=component,
        run_id=run_id,
        trace_id=trace_id,
        from_ts=from_ts,
        to_ts=to_ts,
        limit=limit,
        after=after,
    )
    return page.as_dict()


__all__ = ["LogLevel", "diagnostics_router", "logs_router"]
