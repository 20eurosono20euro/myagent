"""Route di sistema: `/status` (autenticata) e `/openapi.json` (autenticata).

- `/status`: stato sintetico per il client (DB, versione, provider per nome,
  code, scheduler), nessun segreto (contratto §2, OpenAPI StatusResponse).
- `/openapi.json`: schema OpenAPI 3.1 dell'app del listener corrente; esposto
  solo se `openapi_enabled=true` (default) e richiede auth (contratto §2 e §11).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select

from myagentd.api.deps import get_container, require_read
from myagentd.auth.tokens import AuthContext
from myagentd.core.errors import AppError
from myagentd.core.settings import Settings
from myagentd.core.version import API_PREFIX, API_VERSION
from myagentd.db.migrate import current_revision
from myagentd.db.models import Provider

router = APIRouter(prefix=API_PREFIX, tags=["system"])
openapi_router = APIRouter(prefix=API_PREFIX, tags=["system"])


@router.get("/status", summary="Stato dettagliato del servizio (autenticato)")
def get_status(request: Request, actor: AuthContext = Depends(require_read)) -> dict[str, Any]:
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


_CONTRACT_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}


def contract_file(settings: Settings) -> Path:
    """Percorso del contratto versionato (`docs/api/openapi.yaml` di default)."""

    if settings.openapi_contract_path is not None:
        return Path(settings.openapi_contract_path).expanduser()
    return Path(__file__).resolve().parents[5] / "docs" / "api" / "openapi.yaml"


def load_contract(settings: Settings) -> dict[str, Any]:
    """Legge e valida il contratto versionato (OpenAPI 3.1 con `paths`); cache per mtime."""

    path = contract_file(settings)
    try:
        mtime = path.stat().st_mtime
    except OSError as exc:
        raise AppError(
            "internal_error",
            status=503,
            detail="Contratto OpenAPI versionato non trovato nel repository.",
            action="Verifica docs/api/openapi.yaml o imposta MYAGENTD_OPENAPI_CONTRACT_PATH.",
        ) from exc
    cached = _CONTRACT_CACHE.get(str(path))
    if cached is not None and cached[0] == mtime:
        return cached[1]
    try:
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise AppError(
            "internal_error",
            status=503,
            detail="Contratto OpenAPI versionato non leggibile o YAML non valido.",
            action="Valida docs/api/openapi.yaml (Redocly) e riprova.",
        ) from exc
    if (
        not isinstance(document, dict)
        or not str(document.get("openapi", "")).startswith("3.1")
        or not isinstance(document.get("paths"), dict)
        or not document["paths"]
        or not isinstance(document.get("info"), dict)
    ):
        raise AppError(
            "internal_error",
            status=503,
            detail="Contratto OpenAPI versionato non valido (serve OpenAPI 3.1 con info e paths).",
            action="Valida docs/api/openapi.yaml (Redocly) e riprova.",
        )
    _CONTRACT_CACHE[str(path)] = (mtime, document)
    return document


@openapi_router.get("/openapi.json", summary="Contratto OpenAPI 3.1 versionato (autenticato)")
def get_openapi(request: Request, actor: AuthContext = Depends(require_read)) -> JSONResponse:
    _ = actor
    container = get_container(request)
    return JSONResponse(content=load_contract(container.settings))


__all__ = ["contract_file", "load_contract", "openapi_router", "router"]
