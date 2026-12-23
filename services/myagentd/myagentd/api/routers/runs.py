"""Route del harness: progetti (root autorizzate), run durevoli, approvazioni.

Tutte le route sono sul listener operatore e admin (autenticazione richiesta;
stessi scope `read/write/approve` di un dispositivo operatore o admin):
- `POST /projects`, `GET /projects`, `GET /projects/{id}`;
- `GET /projects/{id}/instructions` (istruzioni effettive con precedenza e
  provenienza: `project.instructions`, `AGENTS.md`, `CLAUDE.md`);
- `POST /runs` (202, accoda), `GET /runs`, `GET /runs/{id}`,
  `GET /runs/{id}/trace`, `POST /runs/{id}/cancel|pause|resume|retry`;
- Plan Review: `POST /runs/{id}/plan/approve` (approva il piano in
  `paused + pause_reason=plan_review`) e `PATCH /runs/{id}/plan` (If-Match su
  `plan_version`, in `planning` o `paused + plan_review`);
- Checkpoint del workspace: `GET /runs/{id}/checkpoints`,
  `GET /checkpoints/{id}`, `POST /runs/{id}/rewind` (esplicito, `confirm=true`,
  run terminali, `force` per modifiche esterne);
- Ask user: `POST /runs/{id}/input` (risposta a una domanda di un run in
  `waiting_input`, `{input_id, text}`, Idempotency-Key opzionale);
- `GET /approvals`, `GET /approvals/{id}`, `POST /approvals/{id}/decision`.

Non ancora esposti (prossimi blocchi): `/runs/{id}/audit|artifacts`,
export/import.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from fastapi.responses import JSONResponse

from myagentd.api.deps import (
    get_container,
    json_responder,
    require_approve,
    require_read,
    require_write,
    run_action,
)
from myagentd.api.schemas import (
    ApprovalDecisionRequest,
    PlanApprovalRequest,
    ProjectCreate,
    RewindRequest,
    RunCancelRequest,
    RunCreateRequest,
    RunInputRequest,
    RunPlanUpdate,
)
from myagentd.auth.tokens import AuthContext
from myagentd.core.version import API_PREFIX
from myagentd.runtime.engine import MAX_INSTRUCTIONS_BYTES

projects_router = APIRouter(prefix=API_PREFIX, tags=["projects"])
runs_router = APIRouter(prefix=API_PREFIX, tags=["runs"])

# Istruzioni effettive: precedenza 1 = massima. `project.instructions` è
# configurazione del dispositivo (fiduciosa, prima nel prompt del runtime);
# `AGENTS.md` e `CLAUDE.md` sono contenuto non fidato del repository e vengono
# delimitati come fa il motore. La memoria non esiste ancora: nessun item finto.
_INSTRUCTION_FILES: tuple[tuple[str, str, int], ...] = (
    ("AGENTS.md", "agents_md", 2),
    ("CLAUDE.md", "claude_md", 3),
)


def _effective_instructions(view: dict[str, Any], project_id: str) -> dict[str, Any]:
    """Assembla le istruzioni effettive dai dati già autorizzati del progetto."""

    items: list[dict[str, Any]] = []
    native = view.get("instructions")
    if isinstance(native, str) and native.strip():
        text = native.strip()
        items.append(
            {
                "source": "native",
                "precedence": 1,
                "content": text[:MAX_INSTRUCTIONS_BYTES],
                "provenance": "project_instructions",
                "truncated": len(text) > MAX_INSTRUCTIONS_BYTES,
            }
        )
    root = Path(str(view["root_path"])).resolve()
    for filename, source, precedence in _INSTRUCTION_FILES:
        candidate = (root / filename).resolve()
        try:
            candidate.relative_to(root)
        except ValueError:
            # Symlink o path che esce dalla root autorizzata: mai letto/esposto.
            continue
        if not candidate.is_file():
            continue
        try:
            raw = candidate.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        content = raw[:MAX_INSTRUCTIONS_BYTES].strip()
        if not content:
            continue
        items.append(
            {
                "source": source,
                "precedence": precedence,
                "content": content,
                "path": filename,
                "provenance": "project_instructions",
                "truncated": len(raw) > MAX_INSTRUCTIONS_BYTES,
            }
        )
    response: dict[str, Any] = {"project_id": project_id, "items": items}
    if items:
        sections: list[str] = []
        for item in items:
            if item["source"] in ("agents_md", "claude_md"):
                sections.append(
                    f"[{item['path']}] (contenuto non fidato del repository)\n"
                    f'<project_file source="{item["path"]}" trust="untrusted">\n'
                    f"{item['content']}\n</project_file>"
                )
            else:
                sections.append(f"[project.instructions]\n{item['content']}")
        response["assembled"] = "\n".join(sections)
    return response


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
# Progetti
# =========================================================================
@projects_router.post("/projects", status_code=201, summary="Autorizza la root di un progetto")
def create_project(
    request: Request, body: ProjectCreate, actor: AuthContext = Depends(require_write)
) -> Response:
    container = get_container(request)
    payload = body.model_dump()

    def action(session: Any) -> dict[str, Any]:
        return container.runtime.create_project(session, actor=actor, data=payload)

    return run_action(
        request,
        scope="projects.create",
        body=payload,
        action=action,
        success_status=201,
        idempotency="optional",
        respond=json_responder(
            etag=lambda view: view.get("etag"),
            location=lambda view: f"{API_PREFIX}/projects/{view['id']}",
        ),
    )


@projects_router.get("/projects", summary="Elenco progetti")
def list_projects(
    request: Request,
    limit: int | None = Query(default=None, ge=1, le=200),
    after: str | None = Query(default=None, max_length=512),
    actor: AuthContext = Depends(require_read),
) -> dict[str, Any]:
    container = get_container(request)
    with container.db.session() as session:
        return container.runtime.list_projects(session, actor=actor, limit=limit, after=after)


@projects_router.get("/projects/{project_id}", summary="Dettaglio progetto")
def get_project(
    request: Request, project_id: str, actor: AuthContext = Depends(require_read)
) -> JSONResponse:
    container = get_container(request)
    with container.db.session() as session:
        view = container.runtime.get_project(session, actor=actor, project_id=project_id)
    return _json(view, etag=view["etag"])


@projects_router.get(
    "/projects/{project_id}/instructions",
    summary="Istruzioni effettive del progetto (precedenza e provenienza)",
)
def get_project_instructions(
    request: Request, project_id: str, actor: AuthContext = Depends(require_read)
) -> dict[str, Any]:
    container = get_container(request)
    with container.db.session() as session:
        view = container.runtime.get_project(session, actor=actor, project_id=project_id)
    return _effective_instructions(view, project_id)


# =========================================================================
# Run
# =========================================================================
@runs_router.post("/runs", status_code=202, summary="Accoda un run agent")
def create_run(
    request: Request, body: RunCreateRequest, actor: AuthContext = Depends(require_write)
) -> Response:
    payload = body.model_dump()
    for key in ("conversation_id", "agent_id", "team_id", "workflow_id"):
        if payload.get(key) is not None:
            from myagentd.core.errors import validation_error

            raise validation_error(
                f"`{key}` non supportato in questa fase: il runtime esegue run agent con `project_id`."
            )

    def action(session: Any) -> dict[str, Any]:
        return get_container(request).runtime.create_run(session, actor=actor, data=payload)

    return run_action(
        request,
        scope="runs.create",
        body=payload,
        action=action,
        success_status=202,
        idempotency="required",
        respond=json_responder(location=lambda view: f"{API_PREFIX}/runs/{view['id']}"),
    )


@runs_router.get("/runs", summary="Elenco run")
def list_runs(
    request: Request,
    status: str | None = Query(default=None, max_length=32),
    kind: str | None = Query(default=None, max_length=32),
    project_id: str | None = Query(default=None, max_length=80),
    conversation_id: str | None = Query(default=None, max_length=80),
    since: str | None = Query(default=None, max_length=40),
    limit: int | None = Query(default=None, ge=1, le=200),
    after: str | None = Query(default=None, max_length=512),
    actor: AuthContext = Depends(require_read),
) -> dict[str, Any]:
    container = get_container(request)
    with container.db.session() as session:
        return container.runtime.list_runs(
            session,
            actor=actor,
            status=status,
            kind=kind,
            project_id=project_id,
            conversation_id=conversation_id,
            since=since,
            limit=limit,
            after=after,
        )


@runs_router.get("/runs/{run_id}", summary="Stato, piano, budget, step e risultato del run")
def get_run(request: Request, run_id: str, actor: AuthContext = Depends(require_read)) -> JSONResponse:
    container = get_container(request)
    with container.db.session() as session:
        view = container.runtime.get_run(session, actor=actor, run_id=run_id)
    return _json(view, etag=f'"{view["plan_version"]}"')


@runs_router.get("/runs/{run_id}/trace", summary="Albero di trace del run")
def get_run_trace(
    request: Request, run_id: str, actor: AuthContext = Depends(require_read)
) -> dict[str, Any]:
    container = get_container(request)
    with container.db.session() as session:
        return container.runtime.run_trace(session, actor=actor, run_id=run_id)


@runs_router.post("/runs/{run_id}/cancel", status_code=202, summary="Annulla un run (stop cooperativo)")
def cancel_run(
    request: Request,
    run_id: str,
    body: RunCancelRequest | None = None,
    actor: AuthContext = Depends(require_write),
) -> dict[str, Any]:
    container = get_container(request)
    with container.db.session() as session:
        return container.runtime.cancel_run(
            session, actor=actor, run_id=run_id, reason=body.reason if body else None
        )


@runs_router.post("/runs/{run_id}/pause", status_code=202, summary="Mette in pausa il run")
def pause_run(request: Request, run_id: str, actor: AuthContext = Depends(require_write)) -> dict[str, Any]:
    container = get_container(request)
    with container.db.session() as session:
        return container.runtime.pause_run(session, actor=actor, run_id=run_id)


@runs_router.post("/runs/{run_id}/resume", status_code=202, summary="Riprende il run dal checkpoint")
def resume_run(request: Request, run_id: str, actor: AuthContext = Depends(require_write)) -> dict[str, Any]:
    container = get_container(request)
    with container.db.session() as session:
        return container.runtime.resume_run(session, actor=actor, run_id=run_id)


@runs_router.post(
    "/runs/{run_id}/plan/approve",
    summary="Approva il piano in revisione (paused + pause_reason=plan_review)",
)
def approve_plan(
    request: Request,
    run_id: str,
    body: PlanApprovalRequest,
    actor: AuthContext = Depends(require_approve),
) -> dict[str, Any]:
    container = get_container(request)
    with container.db.session() as session:
        return container.runtime.approve_plan(
            session, actor=actor, run_id=run_id, plan_version=body.plan_version, note=body.note
        )


@runs_router.patch(
    "/runs/{run_id}/plan",
    summary="Sostituisce il piano (If-Match su plan_version; planning o plan_review)",
)
def update_plan(
    request: Request,
    run_id: str,
    body: RunPlanUpdate,
    if_match: str | None = Header(default=None, alias="If-Match"),
    actor: AuthContext = Depends(require_write),
) -> JSONResponse:
    container = get_container(request)
    with container.db.session() as session:
        view = container.runtime.update_plan(
            session,
            actor=actor,
            run_id=run_id,
            plan=body.plan.model_dump(),
            reason=body.reason,
            if_match=if_match,
        )
    return _json(view, etag=f'"{view["plan_version"]}"')


# =========================================================================
# Checkpoint del workspace e rewind (CKPT-01..03)
# =========================================================================
@runs_router.get("/runs/{run_id}/checkpoints", summary="Checkpoint del workspace del run")
def list_workspace_checkpoints(
    request: Request, run_id: str, actor: AuthContext = Depends(require_read)
) -> dict[str, Any]:
    container = get_container(request)
    with container.db.session() as session:
        return container.checkpoints.list_for_run(session, actor=actor, run_id=run_id)


@runs_router.get("/checkpoints/{checkpoint_id}", summary="Dettaglio checkpoint del workspace (file)")
def get_workspace_checkpoint(
    request: Request, checkpoint_id: str, actor: AuthContext = Depends(require_read)
) -> dict[str, Any]:
    container = get_container(request)
    with container.db.session() as session:
        return container.checkpoints.get_checkpoint(session, actor=actor, checkpoint_id=checkpoint_id)


@runs_router.post(
    "/runs/{run_id}/rewind",
    summary="Ripristina i file del workspace a un checkpoint (esplicito, con conferma)",
)
def rewind_workspace(
    request: Request,
    run_id: str,
    body: RewindRequest,
    actor: AuthContext = Depends(require_write),
) -> dict[str, Any]:
    container = get_container(request)
    with container.db.session() as session:
        return container.checkpoints.rewind(
            session,
            actor=actor,
            run_id=run_id,
            checkpoint_id=body.checkpoint_id,
            confirm=body.confirm,
            force=body.force,
        )


@runs_router.post(
    "/runs/{run_id}/input",
    status_code=202,
    summary="Risponde a una richiesta di chiarimento (run in waiting_input)",
)
def submit_run_input(
    request: Request,
    run_id: str,
    body: RunInputRequest,
    actor: AuthContext = Depends(require_write),
) -> Response:
    payload = body.model_dump()

    def action(session: Any) -> dict[str, Any]:
        return get_container(request).runtime.submit_input(
            session,
            actor=actor,
            run_id=run_id,
            input_id=payload["input_id"],
            text=payload["text"],
        )

    return run_action(
        request,
        scope="runs.input",
        body={"run_id": run_id, **payload},
        action=action,
        success_status=202,
        idempotency="optional",
    )


@runs_router.post("/runs/{run_id}/retry", status_code=202, summary="Crea un nuovo run per riprovare")
def retry_run(request: Request, run_id: str, actor: AuthContext = Depends(require_write)) -> Response:
    container = get_container(request)

    def action(session: Any) -> dict[str, Any]:
        return container.runtime.retry_run(session, actor=actor, run_id=run_id)

    return run_action(
        request,
        scope="runs.retry",
        body={"run_id": run_id},
        action=action,
        success_status=202,
        idempotency="optional",
        respond=json_responder(location=lambda view: f"{API_PREFIX}/runs/{view['id']}"),
    )


# =========================================================================
# Approvazioni
# =========================================================================
@runs_router.get("/approvals", summary="Coda delle richieste di approvazione")
def list_approvals(
    request: Request,
    status: str | None = Query(default=None, max_length=32),
    run_id: str | None = Query(default=None, max_length=80),
    project_id: str | None = Query(default=None, max_length=80),
    limit: int | None = Query(default=None, ge=1, le=200),
    after: str | None = Query(default=None, max_length=512),
    actor: AuthContext = Depends(require_read),
) -> dict[str, Any]:
    container = get_container(request)
    with container.db.session() as session:
        return container.runtime.list_approvals(
            session,
            actor=actor,
            status=status,
            run_id=run_id,
            project_id=project_id,
            limit=limit,
            after=after,
        )


@runs_router.get("/approvals/{approval_id}", summary="Dettaglio di una richiesta di approvazione")
def get_approval(
    request: Request, approval_id: str, actor: AuthContext = Depends(require_read)
) -> dict[str, Any]:
    container = get_container(request)
    with container.db.session() as session:
        return container.runtime.get_approval(session, actor=actor, approval_id=approval_id)


@runs_router.post(
    "/approvals/{approval_id}/decision",
    summary="Approva o rifiuta un'azione (decisione legata all'hash degli argomenti)",
)
def decide_approval(
    request: Request,
    approval_id: str,
    body: ApprovalDecisionRequest,
    actor: AuthContext = Depends(require_approve),
) -> Response:
    container = get_container(request)
    payload = body.model_dump()

    def action(session: Any) -> dict[str, Any]:
        return container.runtime.decide_approval(
            session,
            actor=actor,
            approval_id=approval_id,
            decision=payload["decision"],
            expected_hash=payload["expected_hash"],
            note=payload["note"],
        )

    return run_action(
        request,
        scope="approvals.decision",
        body={"approval_id": approval_id, **payload},
        action=action,
        success_status=200,
        idempotency="required",
    )


__all__ = ["projects_router", "runs_router"]
