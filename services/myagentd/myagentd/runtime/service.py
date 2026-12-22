"""Servizio di controllo del runtime: progetti, run, approvazioni e worker.

Il worker (`RunWorker`) è un thread nel processo `myagentd` che preleva i run
`queued` e li esegue con `RunEngine`; un solo worker (v1) evita concorrenza sui
run. L'API `POST /runs` accoda il run e risponde `202`; lo stato si legge con
`GET /runs/{id}` e il trace con `GET /runs/{id}/trace`; le approvazioni pendenti
con `GET /approvals` e si decidono con `POST /approvals/{id}/decision` legato
all'hash degli argomenti. Rifiuto o scadenza di un'approvazione mettono il run in
`paused` (`approval_rejected`/`approval_expired`), non `cancelled`.
"""

from __future__ import annotations

import contextlib
import copy
import os
import threading
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from myagentd.auth.tokens import AuthContext
from myagentd.core.errors import AppError, not_found, validation_error
from myagentd.core.ids import new_id, new_trace_id
from myagentd.core.logging import get_logger, iso_z, utc_now
from myagentd.core.pagination import clamp_limit, decode_cursor, encode_cursor
from myagentd.core.redaction import Redactor, default_redactor, set_process_redactor
from myagentd.core.settings import Settings
from myagentd.db.engine import Database
from myagentd.db.models import Approval, Project, Run, RunStep
from myagentd.db.repositories import AuditRepository
from myagentd.policy.engine import normalize_autonomy
from myagentd.policy.modes import (
    PermissionMode,
    autonomy_for_mode,
    effective_permission_mode,
    normalize_permission_mode,
)
from myagentd.runtime.autoprompt import validate_manual_plan
from myagentd.runtime.engine import RunEngine

TERMINAL_STATUSES = frozenset({"completed", "failed", "cancelled", "budget_exhausted"})
RUN_STATUSES = (
    "queued",
    "planning",
    "running",
    "waiting_approval",
    "waiting_input",
    "paused",
    "verifying",
    "interrupted",
    "completed",
    "failed",
    "cancelled",
    "budget_exhausted",
)
SUPPORTED_RUN_KINDS = ("agent",)
# F-12 (docs/research/security-audit.md): cap sull'obiettivo del run per evitare
# che un singolo `input.task` enorme saturi memoria/DB e il prompt del provider.
MAX_TASK_CHARS = 16_000
_BUDGET_KEYS = (
    "max_iterations",
    "max_seconds",
    "max_tokens",
    "max_cost_usd",
    "max_concurrency",
    "max_tokens_per_step",
    "max_tool_calls",
    "max_loop_rounds",
)

# F-01 (docs/research/security-audit.md): la root di progetto è il confine di
# filesystem, checkpoint e sandbox. Non può essere la root di sistema, una
# directory di primo livello sensibile, la home dell'utente (o un suo antenato)
# né un percorso troppo corto: un dispositivo operatore potrebbe altrimenti
# autorizzare `/` o `$HOME` e annullare il confine.
_SENSITIVE_TOP_LEVEL_ROOTS = frozenset(
    Path(path)
    for path in (
        "/",
        "/proc",
        "/sys",
        "/dev",
        "/etc",
        "/usr",
        "/var",
        "/boot",
        "/root",
        "/run",
        "/bin",
        "/sbin",
        "/lib",
        "/lib64",
        "/opt",
        "/srv",
        "/home",
        "/tmp",
        "/mnt",
        "/media",
        "/lost+found",
    )
)
_MIN_PROJECT_ROOT_COMPONENTS = 2
_PROJECTS_BASE_ENV = "MYAGENTD_PROJECTS_BASE"
_FORBIDDEN_PROJECT_ROOT = (
    "`root_path` non consentito: indicare una directory di progetto dedicata "
    "(non la root di sistema, una directory di sistema o la home dell'utente)."
)


def _user_home_directories() -> tuple[Path, ...]:
    """Home dell'utente corrente (da `Path.home()` e, su POSIX, da passwd)."""

    candidates: list[Path] = []
    with contextlib.suppress(RuntimeError, OSError):
        candidates.append(Path.home())
    try:
        import pwd

        candidates.append(Path(pwd.getpwuid(os.getuid()).pw_dir))
    except (ImportError, KeyError, OSError):
        pass
    homes: list[Path] = []
    for candidate in candidates:
        try:
            resolved = candidate.expanduser().resolve()
        except (OSError, RuntimeError):
            continue
        if resolved not in homes:
            homes.append(resolved)
    return tuple(homes)


def _configured_projects_base() -> Path | None:
    """Directory base opzionale (`MYAGENTD_PROJECTS_BASE`); fail-closed se invalida."""

    raw = os.environ.get(_PROJECTS_BASE_ENV)
    if raw is None or not raw.strip():
        return None
    base = Path(raw.strip()).expanduser()
    try:
        resolved = base.resolve(strict=True)
    except OSError as exc:
        raise validation_error(
            f"Configurazione `{_PROJECTS_BASE_ENV}` non valida: directory non esistente o non accessibile."
        ) from exc
    if not resolved.is_dir():
        raise validation_error(f"Configurazione `{_PROJECTS_BASE_ENV}` non valida: non è una directory.")
    return resolved


def _validate_project_root(raw_root: str) -> Path:
    """Valida e risolve la root di un progetto secondo la regola F-01.

    I messaggi non includono il percorso risolto né distinguono quale regola
    abbia rifiutato il path, per non offrire un oracle aggiuntivo.
    """

    root = Path(raw_root).expanduser()
    if not root.is_absolute():
        raise validation_error("`root_path` deve essere un percorso assoluto.")
    try:
        resolved = root.resolve(strict=True)
    except OSError as exc:
        raise validation_error("`root_path` non esiste o non è accessibile.") from exc
    if not resolved.is_dir():
        raise validation_error("`root_path` deve essere una directory.")
    # Almeno due componenti sotto la root (es. `/home/neokov` ne ha due ma è la
    # home; `/tmp` ne ha una ed è già vietata): evita di autorizzare una
    # directory di primo livello per errore o per path troncato.
    if len(resolved.parts) - 1 < _MIN_PROJECT_ROOT_COMPONENTS:
        raise validation_error(_FORBIDDEN_PROJECT_ROOT)
    if resolved in _SENSITIVE_TOP_LEVEL_ROOTS:
        raise validation_error(_FORBIDDEN_PROJECT_ROOT)
    for home in _user_home_directories():
        # `is_relative_to` copre anche l'uguaglianza: rifiuta la home e ogni
        # suo antenato (es. `/home`, `/`).
        if home.is_relative_to(resolved):
            raise validation_error(_FORBIDDEN_PROJECT_ROOT)
    base = _configured_projects_base()
    if base is not None and not (resolved.is_relative_to(base) and resolved != base):
        raise validation_error(
            "`root_path` deve trovarsi all'interno della directory base dei progetti configurata."
        )
    return resolved


def _etag(version: int) -> str:
    return f'"{version}"'


def _parse_since(raw: str) -> datetime:
    """Interpreta un filtro `since` ISO 8601 (Z oppure naive = UTC)."""

    text = raw.strip()
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise validation_error("`since` deve essere una data ISO 8601.") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


class RuntimeService:
    def __init__(
        self,
        *,
        settings: Settings,
        db: Database,
        engine: RunEngine,
        redactor: Redactor | None = None,
    ) -> None:
        self.settings = settings
        self.db = db
        self.engine = engine
        self.redactor = redactor or default_redactor
        set_process_redactor(self.redactor)
        self.worker = RunWorker(engine, poll_seconds=settings.worker_poll_seconds)
        self.log = get_logger("myagentd.runtime.service", redactor=self.redactor)

    # =====================================================================
    # Worker
    # =====================================================================
    def start_worker(self) -> None:
        if self.settings.worker_enabled:
            self.worker.start()

    def stop_worker(self) -> None:
        self.worker.stop()

    # =====================================================================
    # Helper
    # =====================================================================
    def _audit(
        self,
        session: Session,
        *,
        actor: AuthContext | None,
        workspace_id: str,
        action: str,
        target_type: str,
        target_id: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        # Redazione anche qui (oltre al repository): le note manuali di piano e
        # delle approvazioni non devono mai raggiungere l'audit in chiaro.
        safe_details = self.redactor.redact(details or {})
        AuditRepository(session, redactor=self.redactor).append(
            workspace_id=workspace_id,
            actor_type="device" if actor is not None else "runtime",
            actor_id=actor.device_id if actor is not None else "runtime",
            action=action,
            target_type=target_type,
            target_id=target_id,
            details=safe_details if isinstance(safe_details, dict) else {},
        )

    # =====================================================================
    # Progetti (root autorizzate)
    # =====================================================================
    def _project_view(self, project: Project) -> dict[str, Any]:
        return {
            "id": project.id,
            "name": project.name,
            "root_path": project.root_path,
            "instructions": project.instructions,
            "index": {"status": "never_indexed", "job_id": None, "last_indexed_at": None},
            "created_at": iso_z(project.created_at),
            "updated_at": iso_z(project.updated_at),
            "etag": _etag(project.version),
        }

    def create_project(
        self, session: Session, *, actor: AuthContext, data: Mapping[str, Any]
    ) -> dict[str, Any]:
        name = str(data.get("name") or "").strip()
        if not name or len(name) > 100:
            raise validation_error("`name` obbligatorio (1-100 caratteri).")
        raw_root = data.get("root_path")
        if not isinstance(raw_root, str) or not raw_root.strip():
            raise validation_error("`root_path` obbligatorio (percorso assoluto di una directory esistente).")
        resolved = _validate_project_root(raw_root)
        instructions = data.get("instructions")
        if instructions is not None and not isinstance(instructions, str):
            raise validation_error("`instructions` deve essere una stringa.")
        if instructions is not None and len(instructions.encode("utf-8")) > 32_000:
            raise validation_error("`instructions` troppo lunghe (max 32 KB).")
        project = Project(
            id=new_id("proj"),
            workspace_id=actor.workspace_id,
            name=name,
            root_path=str(resolved),
            instructions=instructions.strip()
            if isinstance(instructions, str) and instructions.strip()
            else None,
            version=1,
        )
        session.add(project)
        session.flush()
        self._audit(
            session,
            actor=actor,
            workspace_id=actor.workspace_id,
            action="project.created",
            target_type="project",
            target_id=project.id,
            details={"name": name, "root_path": str(resolved)},
        )
        return self._project_view(project)

    def list_projects(
        self, session: Session, *, actor: AuthContext, limit: int | None, after: str | None
    ) -> dict[str, Any]:
        page_size = clamp_limit(limit)
        stmt = select(Project).where(Project.workspace_id == actor.workspace_id, Project.deleted_at.is_(None))
        if after:
            cursor_at, cursor_id = decode_cursor(after)
            stmt = stmt.where(
                or_(
                    Project.created_at < cursor_at,
                    and_(Project.created_at == cursor_at, Project.id < cursor_id),
                )
            )
        stmt = stmt.order_by(Project.created_at.desc(), Project.id.desc()).limit(page_size + 1)
        rows = list(session.scalars(stmt))
        has_more = len(rows) > page_size
        visible = rows[:page_size]
        next_cursor = encode_cursor(visible[-1].created_at, visible[-1].id) if has_more and visible else None
        return {"items": [self._project_view(project) for project in visible], "next_cursor": next_cursor}

    def get_project(self, session: Session, *, actor: AuthContext, project_id: str) -> dict[str, Any]:
        project = session.get(Project, project_id)
        if project is None or project.workspace_id != actor.workspace_id or project.deleted_at is not None:
            raise not_found("Progetto")
        return self._project_view(project)

    # =====================================================================
    # Run: creazione e viste
    # =====================================================================
    def _step_view(self, step: RunStep) -> dict[str, Any]:
        preview: str | None = None
        output = step.output or {}
        if isinstance(output, dict):
            candidate = (
                output.get("text")
                or output.get("plan")
                or output.get("output_preview")
                or output.get("error")
            )
            if isinstance(candidate, str):
                preview = self.redactor.redact_text(candidate[:240])
        return {
            "id": step.id,
            "index": step.index,
            "type": step.kind,
            "title": None,
            "status": step.status,
            "started_at": iso_z(step.started_at) if step.started_at else None,
            "ended_at": iso_z(step.finished_at) if step.finished_at else None,
            "summary": preview,
        }

    @staticmethod
    def _result_from_checkpoint(run: Run) -> dict[str, Any] | None:
        checkpoint = run.checkpoint if isinstance(run.checkpoint, dict) else {}
        final_text = checkpoint.get("final_text") if isinstance(checkpoint, dict) else None
        if isinstance(final_text, str) and final_text:
            return {"text": final_text}
        messages = checkpoint.get("messages") if isinstance(checkpoint, dict) else None
        if isinstance(messages, list):
            for message in reversed(messages):
                if (
                    isinstance(message, dict)
                    and message.get("role") == "assistant"
                    and message.get("content")
                    and not message.get("tool_calls")
                ):
                    return {"text": str(message["content"])}
        return None

    def run_view(self, session: Session, run: Run, *, include_steps: bool = True) -> dict[str, Any]:
        all_steps = list(
            session.scalars(select(RunStep).where(RunStep.run_id == run.id).order_by(RunStep.index.asc()))
        )
        steps = all_steps if include_steps else []
        approval_rows = list(session.scalars(select(Approval).where(Approval.run_id == run.id)))
        checkpoint = run.checkpoint if isinstance(run.checkpoint, dict) else {}
        usage = dict(run.usage or {})
        usage.setdefault("tokens_in", 0)
        usage.setdefault("tokens_out", 0)
        usage.setdefault("tokens_cache", 0)
        usage.setdefault("cost_usd", "0")
        usage.setdefault("estimated", True)
        verification = (
            dict(run.verification)
            if isinstance(run.verification, dict)
            else {"status": "unverified", "evidence": [], "verifier": "runtime", "checked_at": None}
        )
        return {
            "id": run.id,
            "kind": run.kind,
            "status": run.status,
            "mode": run.mode,
            "autonomy": run.autonomy,
            "permission_mode": effective_permission_mode(run),
            "project_id": run.project_id,
            "conversation_id": run.conversation_id,
            "agent_id": run.agent_id,
            "team_id": run.team_id,
            "workflow_id": run.workflow_id,
            "parent_run_id": run.parent_run_id,
            "retry_of_run_id": run.retry_of_run_id,
            "pause_reason": run.pause_reason,
            "budget": run.budget or {},
            "usage": {
                "tokens_in": int(usage.get("tokens_in") or 0),
                "tokens_out": int(usage.get("tokens_out") or 0),
                "tokens_cache": int(usage.get("tokens_cache") or 0),
                "cost_usd": str(usage.get("cost_usd") or "0"),
                "estimated": bool(usage.get("estimated", True)),
            },
            "plan": run.plan,
            "plan_version": run.plan_version,
            "verification": verification,
            "counters": {
                "iterations": int(checkpoint.get("iteration") or 0),
                "steps": len(all_steps),
                "tool_calls": int(checkpoint.get("tool_calls_used") or 0),
                "llm_calls": sum(1 for step in all_steps if step.kind in ("llm", "plan", "verify")),
                "approvals_requested": len(approval_rows),
                "approvals_pending": sum(1 for item in approval_rows if item.status == "pending"),
                "loop_rounds": int(checkpoint.get("loop_rounds") or (1 if run.started_at else 0)),
                "replans": int(checkpoint.get("replans") or 0),
                "tasks_completed": int(checkpoint.get("tasks_completed") or 0),
                "subagent_calls": int(
                    session.scalar(select(func.count()).select_from(Run).where(Run.parent_run_id == run.id))
                    or 0
                ),
                "auto_reviews": int(checkpoint.get("auto_reviews") or 0),
            },
            "steps": [self._step_view(step) for step in steps],
            "result": self._result_from_checkpoint(run),
            "created_at": iso_z(run.created_at),
            "started_at": iso_z(run.started_at) if run.started_at else None,
            "finished_at": iso_z(run.finished_at) if run.finished_at else None,
            "error": run.error,
            "pending_input": self._pending_input_view(run),
            "trace_id": run.trace_id,
        }

    def _normalize_budget(self, raw: object) -> dict[str, Any]:
        if raw is None:
            return {}
        if not isinstance(raw, Mapping):
            raise validation_error("`budget` deve essere un oggetto.")
        budget: dict[str, Any] = {}
        for key in _BUDGET_KEYS:
            if key not in raw or raw[key] is None:
                continue
            value = raw[key]
            if key == "max_cost_usd":
                try:
                    from decimal import Decimal

                    cost = Decimal(str(value))
                except Exception as exc:
                    raise validation_error("`budget.max_cost_usd` deve essere una stringa decimale.") from exc
                if cost < 0:
                    raise validation_error("`budget.max_cost_usd` deve essere >= 0.")
                budget[key] = str(cost)
                continue
            if isinstance(value, bool) or not isinstance(value, int):
                raise validation_error(f"`budget.{key}` deve essere un intero.")
            minimum = 1 if key in ("max_seconds", "max_concurrency", "max_loop_rounds") else 0
            if value < minimum:
                raise validation_error(f"`budget.{key}` deve essere >= {minimum}.")
            if key == "max_concurrency" and value > 1:
                # F-14: il runtime v1 ha un solo worker (un run alla volta); un
                # valore > 1 non può essere onorato e viene rifiutato esplicitamente.
                raise validation_error(
                    "`budget.max_concurrency` > 1 non supportato: il runtime esegue un run alla volta."
                )
            budget[key] = value
        return budget

    def create_run(self, session: Session, *, actor: AuthContext, data: Mapping[str, Any]) -> dict[str, Any]:
        kind = str(data.get("kind") or "").strip()
        if kind not in SUPPORTED_RUN_KINDS:
            raise validation_error(
                f"`kind` non supportato in questa fase: {kind!r}. Valori eseguiti dal runtime: agent."
            )
        input_raw = data.get("input")
        if not isinstance(input_raw, Mapping):
            raise validation_error("`input` deve essere un oggetto con almeno `task`.")
        input_data = dict(input_raw)
        if "permission_mode" in input_data:
            raise validation_error(
                "`input.permission_mode` non consentito: usare il campo top-level `permission_mode`."
            )
        task = input_data.get("task")
        if not isinstance(task, str) or not task.strip():
            raise validation_error("`input.task` obbligatorio (obiettivo del run).")
        if len(task) > MAX_TASK_CHARS:
            raise validation_error(f"`input.task` troppo lungo (max {MAX_TASK_CHARS} caratteri).")
        auto_prompt = input_data.get("auto_prompt") is True
        plan_review_raw = input_data.get("plan_review")
        if plan_review_raw is not None and not isinstance(plan_review_raw, bool):
            raise validation_error("`input.plan_review` deve essere booleano.")
        if plan_review_raw is True and not auto_prompt:
            raise validation_error("`input.plan_review` richiede `input.auto_prompt=true`.")
        verifier_raw = input_data.get("verifier")
        if verifier_raw is not None:
            if not auto_prompt:
                raise validation_error("`input.verifier` richiede `input.auto_prompt=true`.")
            if not isinstance(verifier_raw, Mapping):
                raise validation_error("`input.verifier` deve essere un oggetto.")
            unknown_keys = set(verifier_raw) - {"provider_id", "model", "require_independent"}
            if unknown_keys:
                raise validation_error(
                    "`input.verifier` ammette solo `provider_id`, `model` e `require_independent`."
                )
            verifier_clean: dict[str, Any] = {}
            for key in ("provider_id", "model"):
                value = verifier_raw.get(key)
                if value is None:
                    continue
                if not isinstance(value, str) or not value.strip() or len(value.strip()) > 200:
                    raise validation_error(
                        f"`input.verifier.{key}` deve essere una stringa non vuota (max 200)."
                    )
                verifier_clean[key] = value.strip()
            require_independent_raw = verifier_raw.get("require_independent")
            if require_independent_raw is not None and not isinstance(require_independent_raw, bool):
                raise validation_error("`input.verifier.require_independent` deve essere booleano.")
            if require_independent_raw is not None:
                verifier_clean["require_independent"] = require_independent_raw
            input_data["verifier"] = verifier_clean
        project_id = data.get("project_id")
        if not isinstance(project_id, str) or not project_id:
            raise validation_error(
                "`project_id` obbligatorio per un run agent: gli strumenti operano entro la root del progetto."
            )
        project = session.get(Project, project_id)
        if project is None or project.workspace_id != actor.workspace_id or project.deleted_at is not None:
            raise validation_error(f"progetto inesistente: {project_id}")
        try:
            _validate_project_root(project.root_path)
        except AppError as exc:
            # Ripete il controllo all'avvio del run: anche un progetto creato
            # prima di questa regola (o una root cambiata su disco) non deve
            # poter aprire un run con una root vietata.
            raise validation_error(
                "la root del progetto non esiste più sul filesystem o non è consentita."
            ) from exc
        raw_permission_mode = data.get("permission_mode")
        raw_autonomy = data.get("autonomy")
        permission_mode: str | None
        autonomy: str
        if raw_permission_mode is None and raw_autonomy is None:
            # Nessun campo: default da Settings.permission_mode + autonomy assisted.
            try:
                permission_mode = normalize_permission_mode(None, default=self.settings.permission_mode)
            except ValueError as exc:
                raise validation_error(str(exc)) from exc
            autonomy = "assisted"
        elif raw_permission_mode is not None and raw_autonomy is None:
            # Solo permission_mode: policy guidata dal modo, autonomy derivata per compat.
            try:
                permission_mode = normalize_permission_mode(raw_permission_mode)
            except ValueError as exc:
                raise validation_error(str(exc)) from exc
            autonomy = autonomy_for_mode(permission_mode)
        elif raw_permission_mode is None:
            # Solo autonomy: percorso legacy invariato (run.permission_mode=None).
            try:
                autonomy = normalize_autonomy(raw_autonomy, default="assisted")
            except ValueError as exc:
                raise validation_error(str(exc)) from exc
            permission_mode = None
        else:
            try:
                permission_mode = normalize_permission_mode(raw_permission_mode)
                autonomy = normalize_autonomy(raw_autonomy, default="assisted")
            except ValueError as exc:
                raise validation_error(str(exc)) from exc
            if not (permission_mode == PermissionMode.WORKSPACE_WRITE and autonomy == "assisted"):
                raise validation_error(
                    "`permission_mode` e `autonomy` sono alternativi: fornire solo uno dei due "
                    "(unica coppia equivalente ammessa: permission_mode=workspace-write e "
                    "autonomy=assisted)."
                )
        budget = self._normalize_budget(data.get("budget"))
        idempotency = data.get("idempotency")
        if idempotency is not None and (not isinstance(idempotency, str) or len(idempotency) > 200):
            raise validation_error("`idempotency` deve essere una stringa (max 200).")
        if idempotency:
            existing = session.scalar(
                select(Run).where(Run.workspace_id == actor.workspace_id, Run.idempotency_key == idempotency)
            )
            if existing is not None:
                return self.run_view(session, existing)
        run = Run(
            id=new_id("run"),
            workspace_id=actor.workspace_id,
            project_id=project.id,
            conversation_id=None,
            kind=kind,
            status="queued",
            mode="agent",
            autonomy=autonomy,
            permission_mode=permission_mode,
            input=input_data,
            plan=None,
            checkpoint=None,
            plan_version=0,
            budget=budget,
            usage={"tokens_in": 0, "tokens_out": 0, "tokens_cache": 0, "cost_usd": "0", "estimated": True},
            verification={"status": "unverified", "evidence": [], "verifier": "runtime", "checked_at": None},
            error=None,
            trace_id=new_trace_id(),
            idempotency_key=idempotency if isinstance(idempotency, str) and idempotency else None,
        )
        session.add(run)
        session.flush()
        self._audit(
            session,
            actor=actor,
            workspace_id=actor.workspace_id,
            action="run.created",
            target_type="run",
            target_id=run.id,
            details={
                "kind": kind,
                "autonomy": autonomy,
                "permission_mode": effective_permission_mode(run),
                "project_id": project.id,
                "trace_id": run.trace_id,
            },
        )
        self.engine.emit(
            session,
            workspace_id=run.workspace_id,
            type="run.status",
            run=run,
            data={"status": "queued", "previous_status": None, "reason": None},
        )
        return self.run_view(session, run)

    def get_run(self, session: Session, *, actor: AuthContext, run_id: str) -> dict[str, Any]:
        run = self._get_run(session, actor, run_id)
        return self.run_view(session, run)

    def _get_run(self, session: Session, actor: AuthContext, run_id: str) -> Run:
        run = session.get(Run, run_id)
        if run is None or run.workspace_id != actor.workspace_id:
            raise not_found("Run")
        return run

    def list_runs(
        self,
        session: Session,
        *,
        actor: AuthContext,
        status: str | None,
        kind: str | None,
        project_id: str | None,
        conversation_id: str | None,
        since: str | None = None,
        limit: int | None,
        after: str | None,
    ) -> dict[str, Any]:
        if status is not None and status not in RUN_STATUSES:
            raise validation_error(f"status non valido: {status}")
        since_dt = _parse_since(since) if since is not None else None
        page_size = clamp_limit(limit)
        stmt = select(Run).where(Run.workspace_id == actor.workspace_id)
        if status:
            stmt = stmt.where(Run.status == status)
        if kind:
            stmt = stmt.where(Run.kind == kind)
        if project_id:
            stmt = stmt.where(Run.project_id == project_id)
        if conversation_id:
            stmt = stmt.where(Run.conversation_id == conversation_id)
        if since_dt is not None:
            stmt = stmt.where(Run.updated_at >= since_dt)
        if after:
            cursor_at, cursor_id = decode_cursor(after)
            stmt = stmt.where(
                or_(
                    Run.created_at < cursor_at,
                    and_(Run.created_at == cursor_at, Run.id < cursor_id),
                )
            )
        stmt = stmt.order_by(Run.created_at.desc(), Run.id.desc()).limit(page_size + 1)
        rows = list(session.scalars(stmt))
        has_more = len(rows) > page_size
        visible = rows[:page_size]
        next_cursor = encode_cursor(visible[-1].created_at, visible[-1].id) if has_more and visible else None
        return {
            "items": [self.run_view(session, run, include_steps=False) for run in visible],
            "next_cursor": next_cursor,
        }

    # =====================================================================
    # Controllo run: cancel/pause/resume/retry, trace
    # =====================================================================
    @staticmethod
    def _pending_input_view(run: Run) -> dict[str, Any] | None:
        """InputRequest esposto in Run.pending_input solo mentre il run è in waiting_input."""

        if run.status != "waiting_input":
            return None
        pending = run.pending_input if isinstance(run.pending_input, dict) else None
        if not pending or not pending.get("input_id"):
            return None
        return {
            "input_id": str(pending.get("input_id")),
            "step_id": pending.get("step_id"),
            "prompt": str(pending.get("prompt") or ""),
            "created_at": pending.get("created_at"),
            "expires_at": pending.get("expires_at"),
        }

    def _status_event(self, session: Session, run: Run, status: str, *, reason: str | None) -> None:
        previous = run.status
        run.status = status
        if status in TERMINAL_STATUSES or status == "interrupted":
            run.finished_at = utc_now()
        self.engine.emit(
            session,
            workspace_id=run.workspace_id,
            type="run.status",
            run=run,
            data={"status": status, "previous_status": previous, "reason": reason},
        )

    def cancel_run(
        self, session: Session, *, actor: AuthContext, run_id: str, reason: str | None
    ) -> dict[str, Any]:
        run = self._get_run(session, actor, run_id)
        if run.status in TERMINAL_STATUSES:
            raise AppError("invalid_state", detail=f"Il run è già in stato terminale ({run.status}).")
        if run.status == "interrupted":
            raise AppError(
                "invalid_state", detail="Un run interrotto può essere ripreso o riprovato, non annullato."
            )
        now = utc_now()
        approvals = list(
            session.scalars(select(Approval).where(Approval.run_id == run.id, Approval.status == "pending"))
        )
        for approval in approvals:
            approval.status = "cancelled"
            approval.decided_at = now
        self._status_event(session, run, "cancelled", reason=reason or "user_cancel")
        run.pause_reason = None
        pending_input = run.pending_input if isinstance(run.pending_input, dict) else None
        if pending_input is not None:
            step_id = pending_input.get("step_id")
            if isinstance(step_id, str):
                step = session.get(RunStep, step_id)
                if step is not None and step.status == "running":
                    step.status = "failed"
                    step.finished_at = now
                    output = dict(step.output or {})
                    output["error"] = "cancelled"
                    step.output = output
            run.pending_input = None
        if run.conversation_id:
            self.engine.finalize_assistant_message(
                session,
                run,
                status="cancelled",
                error={"code": "cancelled", "message": "Run annullato."},
                usage=dict(run.usage or {}),
            )
        self._audit(
            session,
            actor=actor,
            workspace_id=run.workspace_id,
            action="run.cancelled",
            target_type="run",
            target_id=run.id,
            details={"reason": reason},
        )
        session.flush()
        return self.run_view(session, run)

    def pause_run(self, session: Session, *, actor: AuthContext, run_id: str) -> dict[str, Any]:
        run = self._get_run(session, actor, run_id)
        if run.status not in ("queued", "running", "waiting_approval"):
            raise AppError("invalid_state", detail=f"Run non pausabile nello stato attuale ({run.status}).")
        run.pause_reason = "user"
        self._status_event(session, run, "paused", reason="user")
        self._audit(
            session,
            actor=actor,
            workspace_id=run.workspace_id,
            action="run.paused",
            target_type="run",
            target_id=run.id,
            details={"reason": "user"},
        )
        session.flush()
        return self.run_view(session, run)

    def submit_input(
        self, session: Session, *, actor: AuthContext, run_id: str, input_id: str, text: str
    ) -> dict[str, Any]:
        """Risponde a una richiesta di chiarimento di un run in `waiting_input`."""

        run = self._get_run(session, actor, run_id)
        cleaned = text.strip()
        if not cleaned:
            raise validation_error(
                "`text` non può essere vuoto.",
                errors=[{"field": "body.text", "message": "obbligatorio", "type": "missing"}],
            )
        if len(cleaned) > 8000:
            raise validation_error("`text` troppo lungo (max 8000 caratteri).")
        if run.status != "waiting_input":
            raise AppError(
                "run_not_waiting_input",
                detail=f"Il run non è in attesa di una risposta (status={run.status}).",
                action="La risposta è possibile solo quando il run è waiting_input.",
            )
        pending = run.pending_input if isinstance(run.pending_input, dict) else None
        if pending is None or str(pending.get("input_id") or "") != input_id:
            raise AppError(
                "run_not_waiting_input",
                detail="`input_id` non corrisponde alla richiesta di chiarimento in attesa.",
                action="Usa `Run.pending_input.input_id` (o l'input_id dell'evento input.requested).",
            )
        if pending.get("answer") is not None:
            raise AppError("run_not_waiting_input", detail="La richiesta di chiarimento è già stata risolta.")
        now = utc_now()
        expires_raw = pending.get("expires_at")
        if isinstance(expires_raw, str) and expires_raw:
            try:
                expires_at = datetime.fromisoformat(expires_raw.replace("Z", "+00:00"))
            except ValueError:
                expires_at = None
            if expires_at is not None:
                if expires_at.tzinfo is None:
                    expires_at = expires_at.replace(tzinfo=UTC)
                if expires_at <= now:
                    self._audit(
                        session,
                        actor=actor,
                        workspace_id=run.workspace_id,
                        action="run.input.expired",
                        target_type="run",
                        target_id=run.id,
                        details={"input_id": input_id},
                    )
                    session.commit()
                    raise AppError(
                        "input_expired",
                        detail="La richiesta di chiarimento è scaduta (TTL).",
                        action="Annulla il run e rilancialo, oppure gestisci la domanda in un nuovo run.",
                    )
        pending = {
            **pending,
            "answer": {"text": cleaned, "answered_at": iso_z(now), "answered_by": actor.device_id},
        }
        run.pending_input = pending
        step_id = pending.get("step_id")
        if isinstance(step_id, str):
            step = session.get(RunStep, step_id)
            if step is not None:
                step.status = "completed"
                step.finished_at = now
                output = dict(step.output or {})
                output.update(
                    {
                        "answer": self.redactor.redact_text(cleaned[:2000]),
                        "answered_at": iso_z(now),
                        "answered_by": actor.device_id,
                        "output_preview": "Risposta utente ricevuta.",
                    }
                )
                step.output = output
        self.engine.emit(
            session,
            workspace_id=run.workspace_id,
            type="input.provided",
            run=run,
            data={
                "run_id": run.id,
                "input_id": input_id,
                "step_id": step_id,
                "answered_at": iso_z(now),
                "answered_by": actor.device_id,
            },
        )
        previous = run.status
        run.status = "queued"
        self.engine.emit(
            session,
            workspace_id=run.workspace_id,
            type="run.status",
            run=run,
            data={"status": "queued", "previous_status": previous, "reason": "input_provided"},
        )
        self._audit(
            session,
            actor=actor,
            workspace_id=run.workspace_id,
            action="run.input.provided",
            target_type="run",
            target_id=run.id,
            details={"input_id": input_id, "step_id": step_id, "input_chars": len(cleaned)},
        )
        session.flush()
        return self.run_view(session, run)

    def resume_run(self, session: Session, *, actor: AuthContext, run_id: str) -> dict[str, Any]:
        run = self._get_run(session, actor, run_id)
        if run.status == "waiting_input":
            raise AppError(
                "input_required",
                detail="Il run è in attesa di una risposta (waiting_input): non riprendibile con /resume.",
                action="Rispondi con POST /runs/{run_id}/input {input_id, text}; per annullare usa /cancel.",
            )
        if run.status == "paused" and run.pause_reason == "plan_review":
            raise AppError(
                "invalid_state",
                detail="Run in attesa di revisione del piano: non riprendibile con /resume senza approvazione.",
                action="Approva o modifica il piano con POST /runs/{run_id}/plan/approve o PATCH /runs/{run_id}/plan; per rifiutare usa /cancel.",
            )
        if run.status not in ("paused", "interrupted"):
            raise AppError(
                "invalid_state", detail=f"Run non riprendibile nello stato attuale ({run.status})."
            )
        run.pause_reason = None
        run.finished_at = None
        run.error = None
        self._status_event(session, run, "queued", reason="resume")
        self._audit(
            session,
            actor=actor,
            workspace_id=run.workspace_id,
            action="run.resumed",
            target_type="run",
            target_id=run.id,
        )
        session.flush()
        return self.run_view(session, run)

    # =====================================================================
    # Plan Review: approvazione e modifica manuale del piano
    # =====================================================================
    def approve_plan(
        self,
        session: Session,
        *,
        actor: AuthContext,
        run_id: str,
        plan_version: int,
        note: str | None,
    ) -> dict[str, Any]:
        """Approva il piano di un run in pausa per revisione (`pause_reason=plan_review`)."""

        run = self._get_run(session, actor, run_id)
        if run.status != "paused" or run.pause_reason != "plan_review":
            raise AppError(
                "invalid_state",
                detail=(
                    f"Il run non è in attesa di revisione del piano (status={run.status}, "
                    f"pause_reason={run.pause_reason})."
                ),
                action="L'approvazione del piano è possibile solo con run paused e pause_reason=plan_review.",
            )
        current_version = int(run.plan_version or 0)
        if int(plan_version) != current_version:
            raise AppError(
                "plan_version_conflict",
                detail=f"Versione del piano non aggiornata: richiesta {plan_version}, corrente {current_version}.",
                action="Ricarica il run (GET /runs/{run_id}) e approva la plan_version corrente.",
                errors=[
                    {
                        "field": "body.plan_version",
                        "message": f"atteso {current_version}",
                        "type": "mismatch",
                    }
                ],
            )
        now = utc_now()
        checkpoint = dict(run.checkpoint or {})
        checkpoint["plan_review_required"] = True
        checkpoint["plan_ready"] = True
        checkpoint["phase"] = "task"
        checkpoint["approved_plan_version"] = current_version
        checkpoint["plan_approved_by"] = actor.device_id
        checkpoint["plan_approved_at"] = iso_z(now)
        run.checkpoint = copy.deepcopy(checkpoint)
        run.pause_reason = None
        run.finished_at = None
        run.error = None
        self.engine.emit(
            session,
            workspace_id=run.workspace_id,
            type="plan.approved",
            run=run,
            data={
                "run_id": run.id,
                "plan_version": current_version,
                "approved_by": actor.device_id,
            },
        )
        # Il run torna in coda; il worker emette run.status running all'avvio effettivo.
        self._status_event(session, run, "queued", reason="plan_approved")
        self._audit(
            session,
            actor=actor,
            workspace_id=run.workspace_id,
            action="run.plan.approved",
            target_type="run",
            target_id=run.id,
            details={"plan_version": current_version, "note": note, "approved_by": actor.device_id},
        )
        session.flush()
        return self.run_view(session, run)

    def update_plan(
        self,
        session: Session,
        *,
        actor: AuthContext,
        run_id: str,
        plan: Mapping[str, Any],
        reason: str | None,
        if_match: str | None,
    ) -> dict[str, Any]:
        """Sostituisce il piano (If-Match su plan_version), in planning o plan_review."""

        run = self._get_run(session, actor, run_id)
        allowed = run.status == "planning" or (run.status == "paused" and run.pause_reason == "plan_review")
        if not allowed:
            raise AppError(
                "invalid_state",
                detail=(
                    "Il piano è modificabile solo in stato planning oppure in pausa per revisione "
                    f"(status={run.status}, pause_reason={run.pause_reason})."
                ),
                action="Attendi il plan review (paused + plan_review) o annulla/riprendi il run.",
            )
        current_version = int(run.plan_version or 0)
        if if_match is None or not str(if_match).strip():
            raise AppError(
                "precondition_failed",
                status=412,
                detail="Header If-Match obbligatorio per modificare il piano.",
                action='Invia If-Match con la plan_version corrente (es. "1" o 1).',
                errors=[{"field": "header.If-Match", "message": "obbligatorio", "type": "missing"}],
            )
        tokens = [part.strip() for part in str(if_match).split(",")]
        accepted = {
            f'"{current_version}"',
            str(current_version),
            f'W/"{current_version}"',
        }
        if "*" not in tokens and not any(token in accepted for token in tokens):
            raise AppError(
                "plan_version_conflict",
                detail=(
                    f"Versione del piano non aggiornata: If-Match {if_match.strip()} != plan_version "
                    f"corrente {current_version}."
                ),
                action="Ricarica il run (GET /runs/{run_id}) e ripeti la PATCH con la plan_version corrente.",
                errors=[
                    {
                        "field": "header.If-Match",
                        "message": f"atteso {current_version}",
                        "type": "mismatch",
                    }
                ],
            )
        try:
            new_plan = validate_manual_plan(plan)
        except ValueError as exc:
            raise validation_error(str(exc)) from exc
        new_version = current_version + 1
        run.plan = copy.deepcopy(new_plan)
        run.plan_version = new_version
        checkpoint = dict(run.checkpoint or {})
        checkpoint["plan"] = copy.deepcopy(new_plan)
        checkpoint["plan_version"] = new_version
        checkpoint["plan_source"] = "manual"
        checkpoint["plan_ready"] = False
        checkpoint["task_index"] = 0
        checkpoint["task_history"] = []
        checkpoint["messages"] = []
        if run.status == "paused":
            checkpoint["phase"] = "plan_review"
        run.checkpoint = copy.deepcopy(checkpoint)
        self.engine.emit(
            session,
            workspace_id=run.workspace_id,
            type="plan.updated",
            run=run,
            data={
                "run_id": run.id,
                "plan_version": new_version,
                "reason": "manual",
                "task_count": len(new_plan["tasks"]),
                "summary": str(new_plan.get("summary") or "")[:300],
            },
        )
        self._audit(
            session,
            actor=actor,
            workspace_id=run.workspace_id,
            action="run.plan.updated",
            target_type="run",
            target_id=run.id,
            details={
                "plan_version": new_version,
                "reason": "manual",
                "note": reason,
                "task_count": len(new_plan["tasks"]),
                "source": "manual",
            },
        )
        session.flush()
        return self.run_view(session, run)

    def retry_run(self, session: Session, *, actor: AuthContext, run_id: str) -> dict[str, Any]:
        original = self._get_run(session, actor, run_id)
        if original.status not in ("failed", "interrupted", "budget_exhausted"):
            raise AppError(
                "invalid_state",
                detail="Un run può essere riprovato solo se failed, interrupted o budget_exhausted.",
            )
        new_run = Run(
            id=new_id("run"),
            workspace_id=original.workspace_id,
            project_id=original.project_id,
            conversation_id=original.conversation_id,
            kind=original.kind,
            status="queued",
            mode=original.mode,
            autonomy=original.autonomy,
            permission_mode=original.permission_mode,
            parent_run_id=original.parent_run_id,
            retry_of_run_id=original.id,
            input=dict(original.input or {}),
            plan=None,
            checkpoint=None,
            plan_version=0,
            budget=dict(original.budget or {}),
            usage={"tokens_in": 0, "tokens_out": 0, "tokens_cache": 0, "cost_usd": "0", "estimated": True},
            verification={"status": "unverified", "evidence": [], "verifier": "runtime", "checked_at": None},
            error=None,
            trace_id=new_trace_id(),
        )
        session.add(new_run)
        session.flush()
        self._audit(
            session,
            actor=actor,
            workspace_id=original.workspace_id,
            action="run.retry_created",
            target_type="run",
            target_id=new_run.id,
            details={"retry_of_run_id": original.id},
        )
        self.engine.emit(
            session,
            workspace_id=new_run.workspace_id,
            type="run.status",
            run=new_run,
            data={"status": "queued", "previous_status": None, "reason": "retry"},
        )
        return self.run_view(session, new_run)

    def run_trace(self, session: Session, *, actor: AuthContext, run_id: str) -> dict[str, Any]:
        run = self._get_run(session, actor, run_id)
        steps = list(
            session.scalars(select(RunStep).where(RunStep.run_id == run.id).order_by(RunStep.index.asc()))
        )
        approvals = list(
            session.scalars(
                select(Approval).where(Approval.run_id == run.id).order_by(Approval.created_at.asc())
            )
        )
        nodes: list[dict[str, Any]] = []
        step_kind = {"plan": "plan", "llm": "llm_call", "tool": "tool_call"}
        for step in steps:
            step_view = self._step_view(step)
            nodes.append(
                {
                    "id": step.id,
                    "kind": step_kind.get(step.kind, "step"),
                    "name": step.kind,
                    "status": step.status,
                    "started_at": step_view["started_at"],
                    "ended_at": step_view["ended_at"],
                    "duration_ms": None,
                    "summary": step_view["summary"],
                    "children": [],
                }
            )
        for approval in approvals:
            nodes.append(
                {
                    "id": approval.id,
                    "kind": "approval",
                    "name": approval.tool_name,
                    "status": approval.status,
                    "started_at": None,
                    "ended_at": None,
                    "duration_ms": None,
                    "summary": f"{approval.action}: {approval.effect}",
                    "children": [],
                }
            )
        nodes.sort(key=lambda node: node["started_at"] or "9999")
        root = {
            "id": run.id,
            "kind": "run",
            "name": run.kind,
            "status": run.status,
            "started_at": iso_z(run.started_at) if run.started_at else None,
            "ended_at": iso_z(run.finished_at) if run.finished_at else None,
            "duration_ms": None,
            "summary": run.error.get("message") if isinstance(run.error, dict) else None,
            "usage": self.run_view(session, run, include_steps=False)["usage"],
            "children": nodes,
        }
        return {"run_id": run.id, "generated_at": iso_z(utc_now()), "root": root, "truncated": False}

    # =====================================================================
    # Approvazioni
    # =====================================================================
    def approval_view(self, session: Session, approval: Approval) -> dict[str, Any]:
        run = session.get(Run, approval.run_id) if approval.run_id else None
        view: dict[str, Any] = {
            "id": approval.id,
            "status": approval.status,
            "run_id": approval.run_id,
            "step_id": approval.step_id,
            "conversation_id": run.conversation_id if run else None,
            "project_id": run.project_id if run else None,
            "agent_id": run.agent_id if run else None,
            "team_id": run.team_id if run else None,
            "tool": approval.tool_name,
            "action": approval.action,
            "arguments": approval.args_canonical or {},
            "hash": approval.args_hash,
            "risk_class": approval.risk_class,
            "effect": approval.effect,
            "source": approval.source or "policy",
            "review": dict(approval.review) if isinstance(approval.review, dict) else None,
            "reason": None,
            "expires_at": iso_z(approval.expires_at),
            "created_at": iso_z(approval.created_at),
            "resolved_at": iso_z(approval.decided_at) if approval.decided_at else None,
            "decided_by": approval.decided_by,
            "decided_at": iso_z(approval.decided_at) if approval.decided_at else None,
            "decision": (
                "approve"
                if approval.status == "approved"
                else "deny"
                if approval.status == "denied"
                else None
            ),
            "decision_note": approval.note,
        }
        # F-06: argomenti/effetto/nota di decisione non devono mai uscire in
        # chiaro dalle API; la redazione è applicata anche se il DB contenesse
        # dati storici non redatti.
        redacted = self.redactor.redact(view)
        return redacted if isinstance(redacted, dict) else view

    def list_approvals(
        self,
        session: Session,
        *,
        actor: AuthContext,
        status: str | None,
        run_id: str | None,
        project_id: str | None,
        limit: int | None,
        after: str | None,
    ) -> dict[str, Any]:
        page_size = clamp_limit(limit)
        stmt = select(Approval).where(Approval.workspace_id == actor.workspace_id)
        if status:
            if status not in ("pending", "approved", "denied", "expired", "cancelled"):
                raise validation_error(f"status approvazione non valido: {status}")
            stmt = stmt.where(Approval.status == status)
        if run_id:
            stmt = stmt.where(Approval.run_id == run_id)
        if project_id:
            stmt = stmt.join(Run, Approval.run_id == Run.id).where(Run.project_id == project_id)
        if after:
            cursor_at, cursor_id = decode_cursor(after)
            stmt = stmt.where(
                or_(
                    Approval.created_at < cursor_at,
                    and_(Approval.created_at == cursor_at, Approval.id < cursor_id),
                )
            )
        # F-12: paginazione SQL (LIMIT page_size+1) invece di caricare tutte le
        # approvazioni del workspace in memoria e poi tagliare.
        stmt = stmt.order_by(Approval.created_at.desc(), Approval.id.desc()).limit(page_size + 1)
        rows = list(session.scalars(stmt))
        has_more = len(rows) > page_size
        visible = rows[:page_size]
        next_cursor = encode_cursor(visible[-1].created_at, visible[-1].id) if has_more and visible else None
        return {
            "items": [self.approval_view(session, approval) for approval in visible],
            "next_cursor": next_cursor,
        }

    def _get_approval(self, session: Session, actor: AuthContext, approval_id: str) -> Approval:
        approval = session.get(Approval, approval_id)
        if approval is None or approval.workspace_id != actor.workspace_id:
            raise not_found("Approvazione")
        return approval

    def get_approval(self, session: Session, *, actor: AuthContext, approval_id: str) -> dict[str, Any]:
        approval = self._get_approval(session, actor, approval_id)
        return self.approval_view(session, approval)

    def decide_approval(
        self,
        session: Session,
        *,
        actor: AuthContext,
        approval_id: str,
        decision: str,
        expected_hash: str,
        note: str | None,
    ) -> dict[str, Any]:
        if decision not in ("approve", "deny"):
            raise validation_error("`decision` deve essere approve o deny.")
        # La nota di decisione è testo libero dell'utente: redatta prima di
        # finire in DB, nella vista API e nell'audit.
        safe_note = self.redactor.redact_text(note) if note is not None else None
        approval = self._get_approval(session, actor, approval_id)
        if expected_hash != approval.args_hash:
            raise AppError(
                "approval_hash_mismatch",
                detail="L'hash degli argomenti non corrisponde all'approvazione corrente.",
                action="Rileggi l'approvazione e usa l'hash corrente; se gli argomenti sono cambiati serve una nuova approvazione.",
            )
        run = session.get(Run, approval.run_id) if approval.run_id else None
        now = utc_now()
        if approval.status != "pending":
            if approval.status == "expired":
                raise AppError("approval_expired", detail="L'approvazione è scaduta.")
            if (approval.status == "approved" and decision == "approve") or (
                approval.status == "denied" and decision == "deny"
            ):
                return self.approval_view(session, approval)  # idempotente
            raise AppError("conflict", detail=f"Approvazione già decisa (stato: {approval.status}).")
        if run is None:
            raise not_found("Run")
        if run.status in TERMINAL_STATUSES:
            raise AppError("conflict", detail=f"Il run è già terminato ({run.status}).")
        if now >= approval.expires_at:
            approval.status = "expired"
            approval.decided_at = now
            approval.note = safe_note
            if run.status in ("waiting_approval", "paused"):
                run.pause_reason = "approval_expired"
                self._status_event(session, run, "paused", reason="approval_expired")
            self.engine.emit(
                session,
                workspace_id=approval.workspace_id,
                type="approval.resolved",
                run=run,
                data={
                    "approval_id": approval.id,
                    "decision": "expired",
                    "decided_by": None,
                    "ts": iso_z(now),
                },
            )
            self._audit(
                session,
                actor=actor,
                workspace_id=approval.workspace_id,
                action="approval.expired",
                target_type="approval",
                target_id=approval.id,
                details={"run_id": run.id},
            )
            session.commit()
            raise AppError(
                "approval_expired",
                detail="L'approvazione è scaduta prima della decisione.",
                action="Riprendi il run con /resume: il modello riceverà l'esito di scadenza e potrà riformulare la richiesta.",
            )
        approval.decided_by = actor.device_id
        approval.decided_at = now
        approval.note = safe_note
        if decision == "approve":
            approval.status = "approved"
            if run.status == "waiting_approval":
                run.status = "queued"
            self.engine.emit(
                session,
                workspace_id=approval.workspace_id,
                type="approval.resolved",
                run=run,
                data={
                    "approval_id": approval.id,
                    "decision": "approve",
                    "decided_by": actor.device_id,
                    "ts": iso_z(now),
                },
            )
            self._audit(
                session,
                actor=actor,
                workspace_id=approval.workspace_id,
                action="approval.approved",
                target_type="approval",
                target_id=approval.id,
                details={"run_id": run.id, "tool": approval.tool_name, "hash": approval.args_hash},
            )
        else:
            approval.status = "denied"
            if run.status in ("waiting_approval", "paused"):
                run.pause_reason = "approval_rejected"
                self._status_event(session, run, "paused", reason="approval_rejected")
            self.engine.emit(
                session,
                workspace_id=approval.workspace_id,
                type="approval.resolved",
                run=run,
                data={
                    "approval_id": approval.id,
                    "decision": "deny",
                    "decided_by": actor.device_id,
                    "ts": iso_z(now),
                },
            )
            self._audit(
                session,
                actor=actor,
                workspace_id=approval.workspace_id,
                action="approval.denied",
                target_type="approval",
                target_id=approval.id,
                details={"run_id": run.id, "tool": approval.tool_name, "hash": approval.args_hash},
            )
        session.flush()
        return self.approval_view(session, approval)


class RunWorker:
    """Thread unico: preleva run `queued`, esegue, riparte; recovery all'avvio."""

    def __init__(self, engine: RunEngine, *, poll_seconds: float = 0.1) -> None:
        self.engine = engine
        self.poll_seconds = poll_seconds
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.log = get_logger("myagentd.runtime.worker", redactor=engine.redactor)
        self._recovered = False

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self.running:
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="myagentd-run-worker", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        self._stop.set()
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=timeout)

    def _loop(self) -> None:
        if not self._recovered:
            self._recovered = True
            try:
                recovered = self.engine.recover_interrupted()
                if recovered:
                    self.log.warning("run interrotti recuperati all'avvio", count=recovered)
            except Exception:
                self.log.exception("recovery dei run interrotti non riuscita")
        while not self._stop.is_set():
            try:
                processed = self.engine.process_next()
            except Exception:
                self.log.exception("errore nel ciclo del worker")
                processed = None
            if processed is None:
                self._stop.wait(self.poll_seconds)


__all__ = ["RUN_STATUSES", "SUPPORTED_RUN_KINDS", "TERMINAL_STATUSES", "RunWorker", "RuntimeService"]
