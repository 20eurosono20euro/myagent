"""Route di provider, credenziali e catalogo modelli (B-05).

- `catalog_router` (entrambi i listener, auth qualsiasi): `GET /models`.
- `admin_router` (solo listener admin; 404 sull'operatore): CRUD provider e
  credenziali, test/probe, refresh catalogo. `secret` è write-only; nessuna
  risposta contiene il valore completo di una chiave.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from fastapi.responses import JSONResponse

from myagentd.api.deps import get_container, json_responder, require_admin, require_read, run_action
from myagentd.api.schemas import (
    CredentialCreate,
    CredentialProbeRequest,
    CredentialRotateRequest,
    CredentialUpdate,
    ModelRefreshRequest,
    ProviderCreate,
    ProviderTestRequest,
    ProviderUpdate,
    QuotaGroupCreate,
    QuotaGroupResetRequest,
    QuotaGroupUpdate,
)
from myagentd.auth.tokens import AuthContext
from myagentd.core.errors import validation_error
from myagentd.core.version import API_PREFIX

catalog_router = APIRouter(prefix=API_PREFIX, tags=["models"])
admin_router = APIRouter(prefix=API_PREFIX, tags=["providers"])

CAPABILITIES: tuple[str, ...] = ("chat", "streaming", "tools", "structured", "vision", "embeddings")


def _json(
    view: dict[str, Any], *, status: int = 200, etag: str | None = None, location: str | None = None
) -> JSONResponse:
    headers: dict[str, str] = {}
    if etag:
        headers["ETag"] = etag
    if location:
        headers["Location"] = location
    return JSONResponse(status_code=status, content=view, headers=headers)


# =========================================================================
# Catalogo modelli (operatore + admin)
# =========================================================================
@catalog_router.get("/models", summary="Catalogo unificato dei modelli")
def list_models(
    request: Request,
    provider_id: str | None = Query(default=None, max_length=80),
    capability: str | None = Query(default=None, max_length=32),
    q: str | None = Query(default=None, max_length=100),
    limit: int | None = Query(default=None, ge=1, le=200),
    after: str | None = Query(default=None, max_length=512),
    actor: AuthContext = Depends(require_read),
) -> dict[str, Any]:
    _ = actor
    if capability is not None and capability not in CAPABILITIES:
        raise validation_error(
            f"capability non valida: {capability}. Valori ammessi: {', '.join(CAPABILITIES)}."
        )
    container = get_container(request)
    with container.db.session() as session:
        return container.providers.list_models(
            session,
            provider_id=provider_id,
            capability=capability,
            q=q,
            limit=limit,
            after=after,
        )


# =========================================================================
# Provider (solo admin)
# =========================================================================
@admin_router.get("/providers", summary="Elenco provider configurati")
def list_providers(
    request: Request,
    limit: int | None = Query(default=None, ge=1, le=200),
    after: str | None = Query(default=None, max_length=512),
    actor: AuthContext = Depends(require_admin),
) -> dict[str, Any]:
    container = get_container(request)
    with container.db.session() as session:
        return container.providers.list_providers(session, actor=actor, limit=limit, after=after)


@admin_router.post("/providers", status_code=201, summary="Crea un provider")
def create_provider(
    request: Request,
    body: ProviderCreate,
    actor: AuthContext = Depends(require_admin),
) -> Response:
    container = get_container(request)
    payload = body.model_dump()

    def action(session: Any) -> dict[str, Any]:
        return container.providers.create_provider(session, actor=actor, data=payload)

    return run_action(
        request,
        scope="providers.create",
        body=payload,
        action=action,
        success_status=201,
        idempotency="optional",
        respond=json_responder(
            etag=lambda view: view.get("etag"),
            location=lambda view: f"{API_PREFIX}/providers/{view['id']}",
        ),
    )


@admin_router.get("/providers/{provider_id}", summary="Dettaglio provider")
def get_provider(
    request: Request,
    provider_id: str,
    actor: AuthContext = Depends(require_admin),
) -> JSONResponse:
    container = get_container(request)
    with container.db.session() as session:
        view = container.providers.get_provider(session, actor=actor, provider_id=provider_id)
    return _json(view, etag=view["etag"])


@admin_router.patch("/providers/{provider_id}", summary="Aggiorna un provider (If-Match)")
def update_provider(
    request: Request,
    provider_id: str,
    body: ProviderUpdate,
    if_match: str | None = Header(default=None, alias="If-Match"),
    actor: AuthContext = Depends(require_admin),
) -> JSONResponse:
    container = get_container(request)
    with container.db.session() as session:
        view = container.providers.update_provider(
            session,
            actor=actor,
            provider_id=provider_id,
            if_match=if_match,
            data=body.model_dump(exclude_unset=True),
        )
    return _json(view, etag=view["etag"])


@admin_router.delete("/providers/{provider_id}", status_code=204, summary="Elimina un provider (If-Match)")
def delete_provider(
    request: Request,
    provider_id: str,
    if_match: str | None = Header(default=None, alias="If-Match"),
    actor: AuthContext = Depends(require_admin),
) -> Response:
    container = get_container(request)
    with container.db.session() as session:
        container.providers.delete_provider(session, actor=actor, provider_id=provider_id, if_match=if_match)
    return Response(status_code=204)


@admin_router.post("/providers/{provider_id}/enable", summary="Abilita un provider")
def enable_provider(
    request: Request, provider_id: str, actor: AuthContext = Depends(require_admin)
) -> JSONResponse:
    container = get_container(request)
    with container.db.session() as session:
        view = container.providers.set_provider_enabled(
            session, actor=actor, provider_id=provider_id, enabled=True
        )
    return _json(view, etag=view["etag"])


@admin_router.post("/providers/{provider_id}/disable", summary="Disabilita un provider")
def disable_provider(
    request: Request, provider_id: str, actor: AuthContext = Depends(require_admin)
) -> JSONResponse:
    container = get_container(request)
    with container.db.session() as session:
        view = container.providers.set_provider_enabled(
            session, actor=actor, provider_id=provider_id, enabled=False
        )
    return _json(view, etag=view["etag"])


@admin_router.post("/providers/{provider_id}/test", summary="Verifica endpoint e modelli del provider")
def test_provider(
    request: Request,
    provider_id: str,
    body: ProviderTestRequest | None = None,
    actor: AuthContext = Depends(require_admin),
) -> Response:
    payload = (body or ProviderTestRequest()).model_dump()
    container = get_container(request)

    def action(session: Any) -> dict[str, Any]:
        return container.providers.test_provider(
            session,
            actor=actor,
            provider_id=provider_id,
            model=payload["model"],
            consent=payload["consent"],
        )

    return run_action(
        request,
        scope="providers.test",
        body={"provider_id": provider_id, **payload},
        action=action,
        success_status=200,
        idempotency="optional",
    )


@admin_router.post("/models/refresh", summary="Aggiorna il catalogo modelli dai provider abilitati")
def refresh_models(
    request: Request,
    body: ModelRefreshRequest | None = None,
    actor: AuthContext = Depends(require_admin),
) -> Response:
    payload = (body or ModelRefreshRequest()).model_dump()
    container = get_container(request)

    def action(session: Any) -> dict[str, Any]:
        return container.providers.refresh_models(session, actor=actor, provider_id=payload["provider_id"])

    return run_action(
        request,
        scope="models.refresh",
        body=payload,
        action=action,
        success_status=200,
        idempotency="optional",
    )


# =========================================================================
# Credenziali (solo admin)
# =========================================================================
@admin_router.get("/providers/{provider_id}/credentials", summary="Elenco credenziali (mascherate)")
def list_credentials(
    request: Request,
    provider_id: str,
    limit: int | None = Query(default=None, ge=1, le=200),
    after: str | None = Query(default=None, max_length=512),
    actor: AuthContext = Depends(require_admin),
) -> dict[str, Any]:
    container = get_container(request)
    with container.db.session() as session:
        return container.providers.list_credentials(
            session, actor=actor, provider_id=provider_id, limit=limit, after=after
        )


@admin_router.post(
    "/providers/{provider_id}/credentials",
    status_code=201,
    summary="Crea una credenziale (secret write-only, cifrato nel vault)",
)
def create_credential(
    request: Request,
    provider_id: str,
    body: CredentialCreate,
    actor: AuthContext = Depends(require_admin),
) -> Response:
    container = get_container(request)
    payload = body.model_dump()
    # Il body per l'hash idempotente deve essere JSON-serializzabile anche con
    # `expires_at`/`budget` (datetime/Decimal): l'azione usa il payload originale.
    idem_body = {"provider_id": provider_id, **body.model_dump(mode="json")}

    def action(session: Any) -> dict[str, Any]:
        return container.providers.create_credential(
            session, actor=actor, provider_id=provider_id, data=payload
        )

    return run_action(
        request,
        scope="providers.credentials.create",
        body=idem_body,
        action=action,
        success_status=201,
        idempotency="optional",
        respond=json_responder(
            etag=lambda view: view.get("etag"),
            location=lambda view: f"{API_PREFIX}/providers/{provider_id}/credentials/{view['id']}",
        ),
    )


@admin_router.patch(
    "/providers/{provider_id}/credentials/{credential_id}",
    summary="Aggiorna metadati/policy di una credenziale (If-Match)",
)
def update_credential(
    request: Request,
    provider_id: str,
    credential_id: str,
    body: CredentialUpdate,
    if_match: str | None = Header(default=None, alias="If-Match"),
    actor: AuthContext = Depends(require_admin),
) -> JSONResponse:
    container = get_container(request)
    with container.db.session() as session:
        view = container.providers.update_credential(
            session,
            actor=actor,
            provider_id=provider_id,
            credential_id=credential_id,
            if_match=if_match,
            data=body.model_dump(exclude_unset=True),
        )
    return _json(view, etag=view["etag"])


@admin_router.delete(
    "/providers/{provider_id}/credentials/{credential_id}",
    status_code=204,
    summary="Elimina una credenziale e il suo ciphertext (If-Match)",
)
def delete_credential(
    request: Request,
    provider_id: str,
    credential_id: str,
    if_match: str | None = Header(default=None, alias="If-Match"),
    actor: AuthContext = Depends(require_admin),
) -> Response:
    container = get_container(request)
    with container.db.session() as session:
        container.providers.delete_credential(
            session,
            actor=actor,
            provider_id=provider_id,
            credential_id=credential_id,
            if_match=if_match,
        )
    return Response(status_code=204)


@admin_router.post(
    "/providers/{provider_id}/credentials/{credential_id}/rotate",
    summary="Ruota il segreto di una credenziale",
)
def rotate_credential(
    request: Request,
    provider_id: str,
    credential_id: str,
    body: CredentialRotateRequest,
    actor: AuthContext = Depends(require_admin),
) -> Response:
    container = get_container(request)
    payload = body.model_dump()

    def action(session: Any) -> dict[str, Any]:
        return container.providers.rotate_credential(
            session,
            actor=actor,
            provider_id=provider_id,
            credential_id=credential_id,
            secret=payload["secret"],
        )

    return run_action(
        request,
        scope="providers.credentials.rotate",
        body={"provider_id": provider_id, "credential_id": credential_id, **payload},
        action=action,
        success_status=200,
        idempotency="optional",
        respond=json_responder(etag=lambda view: view.get("etag")),
    )


@admin_router.post(
    "/providers/{provider_id}/credentials/{credential_id}/enable",
    summary="Abilita una credenziale (kill switch admin)",
)
def enable_credential(
    request: Request,
    provider_id: str,
    credential_id: str,
    actor: AuthContext = Depends(require_admin),
) -> JSONResponse:
    container = get_container(request)
    with container.db.session() as session:
        view = container.providers.set_credential_enabled(
            session, actor=actor, provider_id=provider_id, credential_id=credential_id, enabled=True
        )
    return _json(view, etag=view["etag"])


@admin_router.post(
    "/providers/{provider_id}/credentials/{credential_id}/disable",
    summary="Disabilita una credenziale (kill switch admin)",
)
def disable_credential(
    request: Request,
    provider_id: str,
    credential_id: str,
    actor: AuthContext = Depends(require_admin),
) -> JSONResponse:
    container = get_container(request)
    with container.db.session() as session:
        view = container.providers.set_credential_enabled(
            session, actor=actor, provider_id=provider_id, credential_id=credential_id, enabled=False
        )
    return _json(view, etag=view["etag"])


@admin_router.post(
    "/providers/{provider_id}/credentials/{credential_id}/probe",
    summary="Test minimale esplicito di una credenziale (con costo stimato)",
)
def probe_credential(
    request: Request,
    provider_id: str,
    credential_id: str,
    body: CredentialProbeRequest | None = None,
    actor: AuthContext = Depends(require_admin),
) -> Response:
    payload = (body or CredentialProbeRequest()).model_dump()
    container = get_container(request)

    def action(session: Any) -> dict[str, Any]:
        return container.providers.probe_credential(
            session,
            actor=actor,
            provider_id=provider_id,
            credential_id=credential_id,
            model=payload["model"],
            consent=payload["consent"],
        )

    return run_action(
        request,
        scope="providers.credentials.probe",
        body={"provider_id": provider_id, "credential_id": credential_id, **payload},
        action=action,
        success_status=200,
        idempotency="optional",
    )


# =========================================================================
# Quota group (B-06, solo listener admin)
# =========================================================================
@admin_router.post("/quota-groups", status_code=201, summary="Crea un quota group")
def create_quota_group(
    request: Request, body: QuotaGroupCreate, actor: AuthContext = Depends(require_admin)
) -> Response:
    container = get_container(request)
    payload = body.model_dump()
    idem_body = body.model_dump(mode="json")

    def action(session: Any) -> dict[str, Any]:
        return container.providers.create_quota_group(session, actor=actor, data=payload)

    return run_action(
        request,
        scope="quota_groups.create",
        body=idem_body,
        action=action,
        success_status=201,
        idempotency="optional",
        respond=json_responder(
            etag=lambda view: view.get("etag"),
            location=lambda view: f"{API_PREFIX}/quota-groups/{view['id']}",
        ),
    )


@admin_router.get("/quota-groups", summary="Elenco quota group")
def list_quota_groups(
    request: Request,
    limit: int | None = Query(default=None, ge=1, le=200),
    after: str | None = Query(default=None, max_length=512),
    actor: AuthContext = Depends(require_admin),
) -> dict[str, Any]:
    container = get_container(request)
    with container.db.session() as session:
        return container.providers.list_quota_groups(session, actor=actor, limit=limit, after=after)


@admin_router.get("/quota-groups/{group_id}", summary="Dettaglio quota group (consumo incluso)")
def get_quota_group(request: Request, group_id: str, actor: AuthContext = Depends(require_admin)) -> Response:
    container = get_container(request)
    with container.db.session() as session:
        view = container.providers.get_quota_group(session, actor=actor, group_id=group_id)
    return _json(view, etag=view["etag"])


@admin_router.patch("/quota-groups/{group_id}", summary="Modifica quota group (If-Match)")
def update_quota_group(
    request: Request,
    group_id: str,
    body: QuotaGroupUpdate,
    if_match: str | None = Header(default=None, alias="If-Match"),
    actor: AuthContext = Depends(require_admin),
) -> Response:
    container = get_container(request)
    with container.db.session() as session:
        view = container.providers.update_quota_group(
            session,
            actor=actor,
            group_id=group_id,
            data=body.model_dump(exclude_unset=True),
            if_match=if_match,
        )
    return _json(view, etag=view["etag"])


@admin_router.delete("/quota-groups/{group_id}", status_code=204, summary="Elimina quota group (If-Match)")
def delete_quota_group(
    request: Request,
    group_id: str,
    if_match: str | None = Header(default=None, alias="If-Match"),
    actor: AuthContext = Depends(require_admin),
) -> Response:
    container = get_container(request)
    with container.db.session() as session:
        container.providers.delete_quota_group(session, actor=actor, group_id=group_id, if_match=if_match)
    return Response(status_code=204)


@admin_router.post(
    "/quota-groups/{group_id}/reset",
    summary="Reset amministrativo: azzera contatori e/o quarantena del gruppo",
)
def reset_quota_group(
    request: Request,
    group_id: str,
    body: QuotaGroupResetRequest,
    actor: AuthContext = Depends(require_admin),
) -> Response:
    container = get_container(request)
    with container.db.session() as session:
        view = container.providers.reset_quota_group(
            session,
            actor=actor,
            group_id=group_id,
            reason=body.reason,
            reset_counters=body.reset_counters,
            clear_quarantine=body.clear_quarantine,
        )
    return _json(view, etag=view["etag"])


__all__ = ["CAPABILITIES", "admin_router", "catalog_router"]
