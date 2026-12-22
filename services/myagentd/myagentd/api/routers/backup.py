"""Route admin di backup e ripristino (B-11, MVP criterio 6).

Servite solo sul listener admin (404 sul listener operatore, ADR-0012) e con
sessione admin recente (`require_admin`). `POST /backup` e
`POST /backups/{backup_id}/restore` accodano un job (202) e ritornano subito lo
stato; l'esito si consulta con `GET /backups` e `GET /restores/{restore_id}`.
`Idempotency-Key` è opzionale su entrambe le POST (OpenAPI) e il replay
restituisce la stessa risposta senza accodare un secondo job. La passphrase
è write-only: non compare mai in risposte, log o audit.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Query, Request, Response

from myagentd.api.deps import get_container, json_responder, require_admin, run_action
from myagentd.api.schemas import BackupCreateRequest, BackupRestoreRequest
from myagentd.auth.tokens import AuthContext
from myagentd.backup.service import BackupService
from myagentd.core.version import API_PREFIX

admin_router = APIRouter(prefix=API_PREFIX, tags=["backup"])


def _service(request: Request) -> BackupService:
    return BackupService.from_container(get_container(request))


@admin_router.post("/backup", status_code=202, summary="Avvia un backup")
def create_backup(
    request: Request,
    body: BackupCreateRequest,
    actor: AuthContext = Depends(require_admin),
) -> Response:
    service = _service(request)
    payload = body.model_dump()
    idem_body = body.model_dump(mode="json")
    fresh: dict[str, Any] = {}

    def action(session: Any) -> dict[str, Any]:
        view = service.create_backup_request(session, actor=actor, data=payload)
        fresh["id"] = view["id"]
        fresh["include_secrets"] = payload["include_secrets"]
        fresh["passphrase"] = payload.get("passphrase")
        return view

    response = run_action(
        request,
        scope="backup.create",
        body=idem_body,
        action=action,
        success_status=202,
        idempotency="optional",
        respond=json_responder(),
    )
    if fresh.get("id"):
        service.launch_backup_job(
            str(fresh["id"]),
            include_secrets=bool(fresh["include_secrets"]),
            passphrase=fresh.get("passphrase"),
        )
    return response


@admin_router.get("/backups", summary="Elenco backup")
def list_backups(
    request: Request,
    status: str | None = Query(default=None, max_length=32),
    limit: int | None = Query(default=None, ge=1, le=200),
    after: str | None = Query(default=None, max_length=512),
    actor: AuthContext = Depends(require_admin),
) -> dict[str, Any]:
    _ = actor
    return _service(request).list_backups(status=status, limit=limit, after=after)


@admin_router.post(
    "/backups/{backup_id}/restore",
    status_code=202,
    summary="Avvia il ripristino da un backup",
)
def restore_backup(
    request: Request,
    backup_id: str,
    body: BackupRestoreRequest,
    actor: AuthContext = Depends(require_admin),
) -> Response:
    service = _service(request)
    payload = body.model_dump()
    idem_body = {**body.model_dump(mode="json"), "backup_id": backup_id}
    fresh: dict[str, Any] = {}

    def action(session: Any) -> dict[str, Any]:
        view = service.create_restore_request(session, actor=actor, backup_id=backup_id, data=payload)
        fresh["id"] = view["id"]
        fresh["target"] = view["target"]
        return view

    response = run_action(
        request,
        scope="backup.restore",
        body=idem_body,
        action=action,
        success_status=202,
        idempotency="optional",
        respond=json_responder(location=lambda view: f"{API_PREFIX}/restores/{view['id']}"),
    )
    if fresh.get("id"):
        service.launch_restore_job(
            str(fresh["id"]),
            backup_id=backup_id,
            passphrase=payload.get("passphrase"),
            target=Path(str(fresh["target"])),
            verify_integrity=payload.get("verify_integrity") is not False,
        )
    return response


@admin_router.get("/restores/{restore_id}", summary="Stato del ripristino")
def get_restore_job(
    request: Request,
    restore_id: str,
    actor: AuthContext = Depends(require_admin),
) -> dict[str, Any]:
    _ = actor
    return _service(request).get_restore_job(restore_id)


__all__ = ["admin_router"]
