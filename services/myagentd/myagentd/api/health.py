"""Endpoint di health (docs/api/contract.md §2): liveness minimale, senza auth."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel

from myagentd.core.container import AppContainer
from myagentd.core.version import API_VERSION

router = APIRouter(prefix=f"/api/{API_VERSION}", tags=["health"])


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    version: str
    api_version: str
    uptime_s: int


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Liveness minimale",
    description=(
        "Risponde `ok` se il processo è vivo. Nessun dettaglio interno, nessun "
        "dato di configurazione o segreto (contratto §2)."
    ),
)
def health(request: Request) -> HealthResponse:
    container: AppContainer = request.app.state.container
    return HealthResponse(
        status="ok",
        version=container.settings.version,
        api_version=API_VERSION,
        uptime_s=container.uptime_s,
    )


__all__ = ["HealthResponse", "router"]
