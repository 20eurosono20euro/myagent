"""Workspace corrente (`GET /workspace`, contratto §4).

In v1 esiste un solo workspace locale (``ws_local``). I limiti riportati sono
quelli reali del daemon: niente quote inventate. I campi dello schema
``WorkspaceLimits`` che il runtime non applica (``max_projects``,
``max_devices``, ``max_context_tokens``) sono omessi invece di essere
valorizzati con numeri fittizi; ``max_concurrent_runs`` riflette il worker
singolo (1, oppure 0 se il worker è disabilitato).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from myagentd.api.deps import get_container, require_read
from myagentd.auth.tokens import AuthContext
from myagentd.core.errors import not_found
from myagentd.core.logging import iso_z, utc_now
from myagentd.core.version import API_PREFIX, SCHEMA_VERSION
from myagentd.db.models import Workspace
from myagentd.runtime.engine import MAX_INSTRUCTIONS_BYTES

router = APIRouter(prefix=API_PREFIX, tags=["workspace"])


def _limits(settings: Any) -> dict[str, Any]:
    """Limiti effettivi del daemon, con i nomi reali dove disponibili."""

    return {
        # Un solo worker (v1): al massimo un run in esecuzione alla volta.
        "max_concurrent_runs": 1 if settings.worker_enabled else 0,
        # Limite del corpo delle richieste HTTP (usato anche per gli upload
        # quando saranno disponibili; oggi nessun upload multipart esiste).
        "max_upload_bytes": settings.max_body_bytes,
        "run_timeout_seconds": settings.run_timeout_seconds,
        # Limiti operativi reali aggiuntivi (WorkspaceLimits consente
        # proprietà aggiuntive).
        "max_instructions_bytes": MAX_INSTRUCTIONS_BYTES,
        "max_sse_connections_per_device": settings.event_max_connections_per_device,
        "event_stream_max_seconds": settings.event_stream_max_seconds,
        "max_agent_iterations": settings.max_agent_iterations,
        "max_tool_calls": settings.max_tool_calls,
        "max_loop_rounds": settings.max_loop_rounds_cap,
    }


def _workspace_view(session: Session, workspace_id: str, settings: Any) -> dict[str, Any]:
    workspace = session.get(Workspace, workspace_id)
    if workspace is None:
        raise not_found("Workspace")
    created_at = workspace.created_at or utc_now()
    updated_at = workspace.updated_at or created_at
    return {
        "id": workspace.id,
        "name": workspace.name,
        "schema_version": str(SCHEMA_VERSION),
        "limits": _limits(settings),
        "created_at": iso_z(created_at),
        "updated_at": iso_z(updated_at),
    }


@router.get("/workspace", summary="Workspace corrente, versione schema, quote e limiti")
def get_workspace(request: Request, actor: AuthContext = Depends(require_read)) -> dict[str, Any]:
    container = get_container(request)
    with container.db.session() as session:
        return _workspace_view(session, actor.workspace_id, container.settings)


__all__ = ["router"]
