"""Costruzione delle app FastAPI: listener operatore e listener admin.

Route comuni: `GET /health` (senza auth), `/status` e `/openapi.json`
(autenticati), `POST /auth/pairing/complete|claim|cancel`, `POST /auth/refresh`,
`POST /auth/logout`, `GET /auth/me`; harness (`/projects*`, `/runs*`,
`/approvals*`, incluso `/projects/{id}/instructions`); `GET /models`;
`GET /commands`; `GET /workspace`; conversazioni (`/conversations*`, `/usage*`,
`/events`, `/events/ticket`); audit in lettura (`/audit/events`,
`/audit/export`, tag `Audit`, scope `read`). Route admin (`/auth/bootstrap`,
`/auth/pairing/start`, `/auth/pairings`, `/auth/pairings/{id}/confirm`,
`/devices*`, `/providers*`, `/models/refresh`, `/backup*`, `/restores*`,
`/settings` in lettura/scrittura, `GET /diagnostics`, `GET /logs`) sono incluse
solo nell'app admin: sul listener operatore rispondono 404 (ADR-0012).
"""

from __future__ import annotations

from typing import Literal

from fastapi import FastAPI

from myagentd.api.health import router as health_router
from myagentd.api.limits import StreamConnectionLimiter
from myagentd.api.middleware import RequestContextMiddleware
from myagentd.api.problem import install_exception_handlers
from myagentd.api.routers import agents as agent_routes
from myagentd.api.routers import audit as audit_routes
from myagentd.api.routers import auth as auth_routes
from myagentd.api.routers import backup as backup_routes
from myagentd.api.routers import chat as chat_routes
from myagentd.api.routers import commands as command_routes
from myagentd.api.routers import diagnostics as diagnostics_routes
from myagentd.api.routers import providers as provider_routes
from myagentd.api.routers import runs as run_routes
from myagentd.api.routers import settings as settings_routes
from myagentd.api.routers import system as system_routes
from myagentd.api.routers import workflows as workflow_routes
from myagentd.api.routers import workspace as workspace_routes
from myagentd.core.container import AppContainer

Role = Literal["operator", "admin"]

ROLE_DESCRIPTIONS: dict[str, str] = {
    "operator": "API operatore: chat, run, approvazioni, lettura catalogo (loopback o tailnet via proxy TLS).",
    "admin": "API amministrativa: solo loopback, non proxata dalla tailnet (ADR-0012).",
}


def create_app(container: AppContainer, *, role: Role) -> FastAPI:
    """Crea l'app FastAPI per il ruolo indicato (`operator` o `admin`)."""

    settings = container.settings
    app = FastAPI(
        title=f"{settings.app_name} — API {role}",
        version=settings.version,
        description=ROLE_DESCRIPTIONS[role],
        openapi_url=None,  # schema esposto solo da una route autenticata (fase auth)
        docs_url=None,
        redoc_url=None,
    )
    app.state.container = container
    app.state.role = role
    app.state.stream_limiter = StreamConnectionLimiter()
    install_exception_handlers(app)
    app.add_middleware(
        RequestContextMiddleware,
        role=role,
        trusted_hosts=settings.trusted_hosts,
        cors_allow_origins=settings.cors_allow_origins,
        redactor=container.redactor,
        max_body_bytes=settings.max_body_bytes,
    )
    app.include_router(health_router)
    app.include_router(system_routes.router)
    if settings.openapi_enabled:
        app.include_router(system_routes.openapi_router)
    # Route auth condivise (complete/claim/cancel/refresh/me/logout) su entrambi
    # i listener; le route admin solo sul listener admin (404 sull'operatore).
    app.include_router(auth_routes.router)
    # Harness: progetti, run, approvazioni (entrambi i listener; auth richiesta).
    app.include_router(run_routes.projects_router)
    app.include_router(run_routes.runs_router)
    # Conversazioni/messaggi (chat+agent), SSE /events, ticket, usage (B-07).
    app.include_router(chat_routes.router)
    # Catalogo modelli: lettura per entrambi i listener; CRUD provider/credenziali
    # e refresh catalogo solo sul listener admin (404 sull'operatore, B-13).
    app.include_router(provider_routes.catalog_router)
    # Registro comandi slash e workspace corrente: operatore e admin.
    app.include_router(command_routes.router)
    app.include_router(workspace_routes.router)
    # Audit in lettura (eventi + export con verifica catena): operatore e admin,
    # scope read (tag OpenAPI `Audit`, non admin).
    app.include_router(audit_routes.router)
    if role == "admin":
        app.include_router(auth_routes.admin_router)
        app.include_router(provider_routes.admin_router)
        app.include_router(workflow_routes.admin_router)
        app.include_router(agent_routes.admin_router)
        # Backup/ripristino: solo listener admin (404 sull'operatore, B-11).
        app.include_router(backup_routes.admin_router)
        # Impostazioni: solo listener admin (404 sull'operatore) + admin recente.
        app.include_router(settings_routes.admin_router)
        # Diagnostica e log redatti: solo listener admin + admin recente.
        app.include_router(diagnostics_routes.diagnostics_router)
        app.include_router(diagnostics_routes.logs_router)
    return app


def create_operator_app(container: AppContainer) -> FastAPI:
    return create_app(container, role="operator")


def create_admin_app(container: AppContainer) -> FastAPI:
    return create_app(container, role="admin")


__all__ = ["Role", "create_admin_app", "create_app", "create_operator_app"]
