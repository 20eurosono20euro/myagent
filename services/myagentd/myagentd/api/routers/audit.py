"""Route audit (`GET /audit/events`, `GET /audit/export`), entrambi i listener.

Tag OpenAPI ``Audit`` (non ``admin``): accessibili sul listener operatore e
admin con scope ``read``; ciascun listener vede solo il workspace della
sessione. I filtri non supportati dal modello persistito sono derivati in modo
dichiarato (vedi ``myagentd.diagnostics.audit``): l'esito è esplicito in
``details`` o derivato dall'azione, l'attore non interattivo diventa
``system``. L'export verifica l'intera catena SHA-256 e dichiara i caveat
(checkpoint non persistito, export filtrato/troncato).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Request

from myagentd.api.deps import get_container, require_read
from myagentd.auth.tokens import AuthContext
from myagentd.core.version import API_PREFIX
from myagentd.diagnostics.audit import AuditFilters, export_audit, list_audit_events

router = APIRouter(prefix=API_PREFIX, tags=["Audit"])

Outcome = Literal["success", "failure", "denied"]


@router.get("/audit/events", summary="Eventi di audit paginati con filtri")
def get_audit_events(
    request: Request,
    from_ts: datetime | None = Query(
        default=None, alias="from", description="Inizio finestra (ISO 8601 UTC)."
    ),
    to_ts: datetime | None = Query(default=None, alias="to", description="Fine finestra (ISO 8601 UTC)."),
    action: str | None = Query(default=None, description="Filtra per azione."),
    outcome: Outcome | None = Query(default=None, description="Filtra per esito."),
    run_id: str | None = Query(default=None, description="Filtra per run."),
    project_id: str | None = Query(default=None, description="Filtra per progetto."),
    device_id: str | None = Query(default=None, description="Filtra per dispositivo."),
    limit: int | None = Query(default=None, ge=1, le=200),
    after: str | None = Query(default=None, max_length=512),
    actor: AuthContext = Depends(require_read),
) -> dict[str, Any]:
    container = get_container(request)
    filters = AuditFilters(
        from_ts=from_ts,
        to_ts=to_ts,
        action=action,
        outcome=outcome,
        run_id=run_id,
        project_id=project_id,
        device_id=device_id,
    )
    with container.db.session() as session:
        return list_audit_events(
            session,
            workspace_id=actor.workspace_id,
            redactor=container.redactor,
            filters=filters,
            limit=limit,
            after=after,
        )


@router.get("/audit/export", summary="Esporta l'audit con verifica della catena di hash")
def get_audit_export(
    request: Request,
    from_ts: datetime | None = Query(
        default=None, alias="from", description="Inizio finestra (ISO 8601 UTC)."
    ),
    to_ts: datetime | None = Query(default=None, alias="to", description="Fine finestra (ISO 8601 UTC)."),
    action: str | None = Query(default=None, description="Filtra per azione."),
    outcome: Outcome | None = Query(default=None, description="Filtra per esito."),
    run_id: str | None = Query(default=None, description="Filtra per run."),
    project_id: str | None = Query(default=None, description="Filtra per progetto."),
    actor: AuthContext = Depends(require_read),
) -> dict[str, Any]:
    container = get_container(request)
    filters = AuditFilters(
        from_ts=from_ts,
        to_ts=to_ts,
        action=action,
        outcome=outcome,
        run_id=run_id,
        project_id=project_id,
    )
    with container.db.session() as session:
        return export_audit(
            session,
            workspace_id=actor.workspace_id,
            redactor=container.redactor,
            filters=filters,
        )


__all__ = ["Outcome", "router"]
