"""Servizio di definizioni workflow: CRUD versionato e validazione (E-06, parte 1).

Le definizioni sono YAML versionati e validati prima del salvataggio; nessuna
esecuzione parte da qui (il motore dei workflow arriva in una fetta successiva).
ETag forte = `"<version>"`; PATCH/DELETE richiedono `If-Match` (412 se manca o
non corrisponde). Nessun contenuto YAML finisce nei log o nell'audit: solo nome,
versione, conteggi e codice dell'azione.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from myagentd.auth.tokens import AuthContext
from myagentd.core.errors import AppError, not_found, validation_error
from myagentd.core.ids import new_id
from myagentd.core.logging import iso_z, utc_now
from myagentd.core.pagination import clamp_limit, decode_cursor, encode_cursor
from myagentd.core.redaction import Redactor, default_redactor
from myagentd.core.settings import Settings
from myagentd.db.models import Workflow
from myagentd.db.repositories import AuditRepository
from myagentd.workflows.validation import validate_workflow_yaml


class WorkflowService:
    def __init__(self, *, settings: Settings, redactor: Redactor | None = None) -> None:
        self.settings = settings
        self.redactor = redactor or default_redactor

    # =====================================================================
    # Helper
    # =====================================================================
    @staticmethod
    def etag_for(version: int) -> str:
        return f'"{version}"'

    def check_if_match(self, version: int, if_match: str | None) -> None:
        if if_match is None or not if_match.strip():
            raise AppError(
                "precondition_failed",
                status=412,
                detail="Header If-Match obbligatorio per questa operazione.",
                action="Leggi il workflow, prendi l'ETag corrente e invialo in If-Match.",
                errors=[{"field": "header.If-Match", "message": "obbligatorio", "type": "missing"}],
            )
        tokens = [part.strip() for part in if_match.split(",")]
        accepted = {self.etag_for(version), str(version), "*"}
        if not any(token in accepted for token in tokens):
            raise AppError(
                "precondition_failed",
                status=412,
                detail="If-Match non corrisponde all'ETag corrente: il workflow è stato modificato.",
                action="Rileggi il workflow e riprova con l'ETag aggiornato.",
            )

    def _audit(
        self,
        session: Session,
        *,
        actor: AuthContext,
        action: str,
        workflow: Workflow,
        details: dict[str, Any] | None = None,
    ) -> None:
        AuditRepository(session).append(
            workspace_id=actor.workspace_id,
            actor_type="device",
            actor_id=actor.device_id,
            action=action,
            target_type="workflow",
            target_id=workflow.id,
            details=details or {},
        )

    def _get(self, session: Session, actor: AuthContext, workflow_id: str) -> Workflow:
        row = session.get(Workflow, workflow_id)
        if row is None or row.workspace_id != actor.workspace_id:
            raise not_found("Workflow")
        return row

    @staticmethod
    def _issue_errors(report: dict[str, Any]) -> list[dict[str, Any]]:
        return [
            {
                "field": str(issue.get("path") or "/"),
                "message": str(issue.get("message") or "errore di validazione"),
                "type": str(issue.get("code") or "invalid"),
            }
            for issue in report.get("errors") or []
            if isinstance(issue, dict)
        ]

    @staticmethod
    def _validate_or_400(yaml_text: str) -> dict[str, Any]:
        report = validate_workflow_yaml(yaml_text)
        if not report["valid"]:
            errors = WorkflowService._issue_errors(report)
            raise validation_error(
                f"Definizione workflow non valida ({len(report['errors'])} errori).",
                errors=errors[:50],
            )
        return report

    def _view(self, row: Workflow) -> dict[str, Any]:
        validation = row.validation if isinstance(row.validation, dict) else None
        return {
            "id": row.id,
            "name": row.name,
            "description": row.description,
            "version": row.version,
            "yaml": row.yaml,
            "validation": validation,
            "created_at": iso_z(row.created_at),
            "updated_at": iso_z(row.updated_at),
            "etag": self.etag_for(row.version),
        }

    # =====================================================================
    # CRUD
    # =====================================================================
    def list_workflows(
        self, session: Session, *, actor: AuthContext, limit: int | None, after: str | None
    ) -> dict[str, Any]:
        page_size = clamp_limit(limit)
        stmt = select(Workflow).where(Workflow.workspace_id == actor.workspace_id)
        if after:
            cursor_at, cursor_id = decode_cursor(after)
            stmt = stmt.where(
                or_(
                    Workflow.created_at < cursor_at,
                    and_(Workflow.created_at == cursor_at, Workflow.id < cursor_id),
                )
            )
        stmt = stmt.order_by(Workflow.created_at.desc(), Workflow.id.desc()).limit(page_size + 1)
        rows = list(session.scalars(stmt))
        has_more = len(rows) > page_size
        visible = rows[:page_size]
        next_cursor = encode_cursor(visible[-1].created_at, visible[-1].id) if has_more and visible else None
        return {"items": [self._view(row) for row in visible], "next_cursor": next_cursor}

    def get_workflow(self, session: Session, *, actor: AuthContext, workflow_id: str) -> dict[str, Any]:
        return self._view(self._get(session, actor, workflow_id))

    def create_workflow(
        self, session: Session, *, actor: AuthContext, data: dict[str, Any]
    ) -> dict[str, Any]:
        name = str(data.get("name") or "").strip()
        if not name:
            raise validation_error("`name` obbligatorio.")
        if len(name) > 100:
            raise validation_error("`name` troppo lungo (massimo 100 caratteri).")
        description = data.get("description")
        if description is not None and not isinstance(description, str):
            raise validation_error("`description` deve essere una stringa o null.")
        yaml_text = data.get("yaml")
        if not isinstance(yaml_text, str) or not yaml_text.strip():
            raise validation_error("`yaml` obbligatorio.")
        duplicate = session.scalar(
            select(Workflow).where(Workflow.workspace_id == actor.workspace_id, Workflow.name == name)
        )
        if duplicate is not None:
            raise AppError("conflict", detail=f"Esiste già un workflow chiamato {name!r}.")
        report = self._validate_or_400(yaml_text)
        report = {**report, "checked_at": iso_z(utc_now())}
        row = Workflow(
            id=new_id("wf"),
            workspace_id=actor.workspace_id,
            name=name,
            description=str(description).strip()[:500]
            if isinstance(description, str) and description.strip()
            else None,
            yaml=yaml_text,
            version=1,
            validation=report,
        )
        session.add(row)
        session.flush()
        self._audit(
            session,
            actor=actor,
            action="workflow.created",
            workflow=row,
            details={"name": row.name, "version": row.version},
        )
        return self._view(row)

    def update_workflow(
        self,
        session: Session,
        *,
        actor: AuthContext,
        workflow_id: str,
        data: dict[str, Any],
        if_match: str | None,
    ) -> dict[str, Any]:
        row = self._get(session, actor, workflow_id)
        self.check_if_match(row.version, if_match)
        fields = sorted(data)
        if not fields:
            raise validation_error("Nessun campo da aggiornare.")
        if "name" in data and data["name"] is not None:
            name = str(data["name"]).strip()
            if not name:
                raise validation_error("`name` non può essere vuoto.")
            if len(name) > 100:
                raise validation_error("`name` troppo lungo (massimo 100 caratteri).")
            duplicate = session.scalar(
                select(Workflow).where(
                    Workflow.workspace_id == actor.workspace_id,
                    Workflow.name == name,
                    Workflow.id != row.id,
                )
            )
            if duplicate is not None:
                raise AppError("conflict", detail=f"Esiste già un workflow chiamato {name!r}.")
            row.name = name
        if "description" in data:
            description = data["description"]
            if description is not None and not isinstance(description, str):
                raise validation_error("`description` deve essere una stringa o null.")
            row.description = (
                str(description).strip()[:500]
                if isinstance(description, str) and description.strip()
                else None
            )
        if "yaml" in data:
            yaml_text = data["yaml"]
            if not isinstance(yaml_text, str) or not yaml_text.strip():
                raise validation_error("`yaml` non può essere vuoto.")
            report = self._validate_or_400(yaml_text)
            report = {**report, "checked_at": iso_z(utc_now())}
            row.yaml = yaml_text
            row.validation = report
        elif row.validation is None:
            # definizione salvata prima della validazione: la si rivalida
            report = self._validate_or_400(row.yaml)
            row.validation = {**report, "checked_at": iso_z(utc_now())}
        row.version += 1
        session.flush()
        self._audit(
            session,
            actor=actor,
            action="workflow.updated",
            workflow=row,
            details={"fields": fields, "version": row.version},
        )
        return self._view(row)

    def delete_workflow(
        self, session: Session, *, actor: AuthContext, workflow_id: str, if_match: str | None
    ) -> None:
        row = self._get(session, actor, workflow_id)
        self.check_if_match(row.version, if_match)
        self._audit(
            session,
            actor=actor,
            action="workflow.deleted",
            workflow=row,
            details={"name": row.name, "version": row.version},
        )
        session.delete(row)
        session.flush()

    def validate(
        self,
        session: Session,
        *,
        actor: AuthContext,
        workflow_id: str,
        yaml_text: str | None,
    ) -> dict[str, Any]:
        row = self._get(session, actor, workflow_id)
        if isinstance(yaml_text, str):
            report = validate_workflow_yaml(yaml_text)
        else:
            report = validate_workflow_yaml(row.yaml)
        return {**report, "checked_at": iso_z(utc_now())}


__all__ = ["WorkflowService"]
