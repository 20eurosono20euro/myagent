"""Route admin di profili agente e team (M-01, parte 1: solo definizioni).

Nessuna esecuzione: i run team arrivano in una fetta successiva. CRUD
versionato con ETag forte `"<version>"`, `If-Match` obbligatorio su PATCH/DELETE,
paginazione a cursore (`limit`/`after`), `Location` su POST, audit
`agent.created/updated/deleted` e `team.created/updated/deleted` senza contenuti
sensibili. Solo listener admin (404 sull'operatore, ADR-0012).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from fastapi.responses import JSONResponse

from myagentd.api.deps import get_container, json_responder, require_admin, run_action
from myagentd.api.schemas import AgentProfileCreate, AgentProfileUpdate, TeamCreate, TeamUpdate
from myagentd.auth.tokens import AuthContext
from myagentd.core.version import API_PREFIX

admin_router = APIRouter(prefix=API_PREFIX)


def _json(
    view: dict[str, Any], *, status: int = 200, etag: str | None = None, location: str | None = None
) -> JSONResponse:
    headers: dict[str, str] = {}
    if etag:
        headers["ETag"] = etag
    if location:
        headers["Location"] = location
    return JSONResponse(status_code=status, content=view, headers=headers)


# --------------------------------------------------------------------- agenti
@admin_router.get("/agents", tags=["Agents"], summary="Elenco profili agente")
def list_agents(
    request: Request,
    limit: int | None = Query(default=None, ge=1, le=200),
    after: str | None = Query(default=None, max_length=512),
    actor: AuthContext = Depends(require_admin),
) -> dict[str, Any]:
    container = get_container(request)
    with container.db.session() as session:
        return container.agents_teams.list_agents(session, actor=actor, limit=limit, after=after)


@admin_router.post("/agents", status_code=201, tags=["Agents"], summary="Crea un profilo agente")
def create_agent(
    request: Request, body: AgentProfileCreate, actor: AuthContext = Depends(require_admin)
) -> Response:
    container = get_container(request)
    payload = body.model_dump(exclude_unset=True)

    def action(session: Any) -> dict[str, Any]:
        return container.agents_teams.create_agent(session, actor=actor, data=payload)

    return run_action(
        request,
        scope="agents.create",
        body=payload,
        action=action,
        success_status=201,
        idempotency="optional",
        respond=json_responder(
            etag=lambda view: view.get("etag"),
            location=lambda view: f"{API_PREFIX}/agents/{view['id']}",
        ),
    )


@admin_router.get("/agents/{agent_id}", tags=["Agents"], summary="Dettaglio profilo agente")
def get_agent(request: Request, agent_id: str, actor: AuthContext = Depends(require_admin)) -> Response:
    container = get_container(request)
    with container.db.session() as session:
        view = container.agents_teams.get_agent(session, actor=actor, agent_id=agent_id)
    return _json(view, etag=view["etag"])


@admin_router.patch("/agents/{agent_id}", tags=["Agents"], summary="Aggiorna un profilo agente (If-Match)")
def update_agent(
    request: Request,
    agent_id: str,
    body: AgentProfileUpdate,
    if_match: str | None = Header(default=None, alias="If-Match"),
    actor: AuthContext = Depends(require_admin),
) -> Response:
    container = get_container(request)
    with container.db.session() as session:
        view = container.agents_teams.update_agent(
            session,
            actor=actor,
            agent_id=agent_id,
            data=body.model_dump(exclude_unset=True),
            if_match=if_match,
        )
    return _json(view, etag=view["etag"])


@admin_router.delete(
    "/agents/{agent_id}", status_code=204, tags=["Agents"], summary="Elimina un profilo agente (If-Match)"
)
def delete_agent(
    request: Request,
    agent_id: str,
    if_match: str | None = Header(default=None, alias="If-Match"),
    actor: AuthContext = Depends(require_admin),
) -> Response:
    container = get_container(request)
    with container.db.session() as session:
        container.agents_teams.delete_agent(session, actor=actor, agent_id=agent_id, if_match=if_match)
    return Response(status_code=204)


# ----------------------------------------------------------------------- team
@admin_router.get("/teams", tags=["Teams"], summary="Elenco team")
def list_teams(
    request: Request,
    limit: int | None = Query(default=None, ge=1, le=200),
    after: str | None = Query(default=None, max_length=512),
    actor: AuthContext = Depends(require_admin),
) -> dict[str, Any]:
    container = get_container(request)
    with container.db.session() as session:
        return container.agents_teams.list_teams(session, actor=actor, limit=limit, after=after)


@admin_router.post("/teams", status_code=201, tags=["Teams"], summary="Crea un team")
def create_team(request: Request, body: TeamCreate, actor: AuthContext = Depends(require_admin)) -> Response:
    container = get_container(request)
    payload = body.model_dump(exclude_unset=True)

    def action(session: Any) -> dict[str, Any]:
        return container.agents_teams.create_team(session, actor=actor, data=payload)

    return run_action(
        request,
        scope="teams.create",
        body=payload,
        action=action,
        success_status=201,
        idempotency="optional",
        respond=json_responder(
            etag=lambda view: view.get("etag"),
            location=lambda view: f"{API_PREFIX}/teams/{view['id']}",
        ),
    )


@admin_router.get("/teams/{team_id}", tags=["Teams"], summary="Dettaglio team")
def get_team(request: Request, team_id: str, actor: AuthContext = Depends(require_admin)) -> Response:
    container = get_container(request)
    with container.db.session() as session:
        view = container.agents_teams.get_team(session, actor=actor, team_id=team_id)
    return _json(view, etag=view["etag"])


@admin_router.patch("/teams/{team_id}", tags=["Teams"], summary="Aggiorna un team (If-Match)")
def update_team(
    request: Request,
    team_id: str,
    body: TeamUpdate,
    if_match: str | None = Header(default=None, alias="If-Match"),
    actor: AuthContext = Depends(require_admin),
) -> Response:
    container = get_container(request)
    with container.db.session() as session:
        view = container.agents_teams.update_team(
            session,
            actor=actor,
            team_id=team_id,
            data=body.model_dump(exclude_unset=True),
            if_match=if_match,
        )
    return _json(view, etag=view["etag"])


@admin_router.delete(
    "/teams/{team_id}", status_code=204, tags=["Teams"], summary="Elimina un team (If-Match)"
)
def delete_team(
    request: Request,
    team_id: str,
    if_match: str | None = Header(default=None, alias="If-Match"),
    actor: AuthContext = Depends(require_admin),
) -> Response:
    container = get_container(request)
    with container.db.session() as session:
        container.agents_teams.delete_team(session, actor=actor, team_id=team_id, if_match=if_match)
    return Response(status_code=204)


__all__ = ["admin_router"]
