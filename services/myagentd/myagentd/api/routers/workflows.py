"""Route admin delle definizioni workflow (E-06, parte 1).

CRUD versionato + validazione. Nessuna esecuzione: il motore dei workflow arriva
in una fetta successiva. Solo listener admin (404 sull'operatore, ADR-0012).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from fastapi.responses import JSONResponse

from myagentd.api.deps import get_container, json_responder, require_admin, run_action
from myagentd.api.schemas import WorkflowCreate, WorkflowUpdate, WorkflowValidateRequest
from myagentd.auth.tokens import AuthContext
from myagentd.core.version import API_PREFIX

admin_router = APIRouter(prefix=API_PREFIX, tags=["workflows"])


def _json(
    view: dict[str, Any], *, status: int = 200, etag: str | None = None, location: str | None = None
) -> JSONResponse:
    headers: dict[str, str] = {}
    if etag:
        headers["ETag"] = etag
    if location:
        headers["Location"] = location
    return JSONResponse(status_code=status, content=view, headers=headers)


@admin_router.get("/workflows", summary="Elenco definizioni workflow")
def list_workflows(
    request: Request,
    limit: int | None = Query(default=None, ge=1, le=200),
    after: str | None = Query(default=None, max_length=512),
    actor: AuthContext = Depends(require_admin),
) -> dict[str, Any]:
    container = get_container(request)
    with container.db.session() as session:
        return container.workflows.list_workflows(session, actor=actor, limit=limit, after=after)


@admin_router.post("/workflows", status_code=201, summary="Crea una definizione workflow")
def create_workflow(
    request: Request, body: WorkflowCreate, actor: AuthContext = Depends(require_admin)
) -> Response:
    container = get_container(request)
    payload = body.model_dump()

    def action(session: Any) -> dict[str, Any]:
        return container.workflows.create_workflow(session, actor=actor, data=payload)

    return run_action(
        request,
        scope="workflows.create",
        body=payload,
        action=action,
        success_status=201,
        idempotency="optional",
        respond=json_responder(
            etag=lambda view: view.get("etag"),
            location=lambda view: f"{API_PREFIX}/workflows/{view['id']}",
        ),
    )


@admin_router.get("/workflows/{workflow_id}", summary="Dettaglio definizione workflow")
def get_workflow(request: Request, workflow_id: str, actor: AuthContext = Depends(require_admin)) -> Response:
    container = get_container(request)
    with container.db.session() as session:
        view = container.workflows.get_workflow(session, actor=actor, workflow_id=workflow_id)
    return _json(view, etag=view["etag"])


@admin_router.patch("/workflows/{workflow_id}", summary="Aggiorna definizione workflow (If-Match)")
def update_workflow(
    request: Request,
    workflow_id: str,
    body: WorkflowUpdate,
    if_match: str | None = Header(default=None, alias="If-Match"),
    actor: AuthContext = Depends(require_admin),
) -> Response:
    container = get_container(request)
    with container.db.session() as session:
        view = container.workflows.update_workflow(
            session,
            actor=actor,
            workflow_id=workflow_id,
            data=body.model_dump(exclude_unset=True),
            if_match=if_match,
        )
    return _json(view, etag=view["etag"])


@admin_router.delete(
    "/workflows/{workflow_id}", status_code=204, summary="Elimina definizione workflow (If-Match)"
)
def delete_workflow(
    request: Request,
    workflow_id: str,
    if_match: str | None = Header(default=None, alias="If-Match"),
    actor: AuthContext = Depends(require_admin),
) -> Response:
    container = get_container(request)
    with container.db.session() as session:
        container.workflows.delete_workflow(session, actor=actor, workflow_id=workflow_id, if_match=if_match)
    return Response(status_code=204)


@admin_router.post("/workflows/{workflow_id}/validate", summary="Valida schema e semantica")
def validate_workflow(
    request: Request,
    workflow_id: str,
    body: WorkflowValidateRequest | None = None,
    actor: AuthContext = Depends(require_admin),
) -> dict[str, Any]:
    container = get_container(request)
    yaml_text = body.yaml if body is not None else None
    with container.db.session() as session:
        return container.workflows.validate(
            session, actor=actor, workflow_id=workflow_id, yaml_text=yaml_text
        )


__all__ = ["admin_router"]
