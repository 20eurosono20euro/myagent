"""Servizio dei checkpoint del workspace: cattura, elenco, dettaglio, rewind (CKPT-01..03).

- La cattura avviene all'avvio del primo run agent (kind `initial`) e dopo ogni
  tool con `risk_class` diversa da `R0_read` che può modificare il workspace
  (kind `after_tool`, anche se il tool fallisce). I tool R0 non generano snapshot.
- Metadati in DB (`workspace_checkpoints`); contenuti nello store ombra
  (`data_dir/workspace_checkpoints`, 0700/0600, blob sha256 deduplicati).
- `rewind` è esplicito (`confirm=true`), consentito solo su run terminali,
  rifiuta checkpoint `partial`/`failed` (`checkpoint_unavailable`) e rifiuta le
  modifiche esterne/non attribuibili non sovrascritte con `force=true`
  (`checkpoint_conflict` con `conflicting_files`). Le modifiche successive
  *tracciate* dai tool del run sono annullate senza `force` (è lo scopo del
  rewind); con `force` si sovrascrivono anche quelle esterne, riportate in
  `overwritten_files`. Non cambia stato del run né conversazione. Il rewind è
  rifiutato (`invalid_state`) se il run non è più terminale o se esiste un altro
  run attivo nello stesso progetto; ogni path viene rivalidato subito prima
  della sostituzione (F-09, riduce la finestra TOCTOU senza eliminarla).
- Retention: `workspace_checkpoints_keep_per_run` checkpoint per run (i più
  vecchi vengono rimossi) + GC dei blob non referenziati.
- Log: solo id/conteggi/motivi; nessun percorso o contenuto.
"""

from __future__ import annotations

import contextlib
import os
import tempfile
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from myagentd.auth.tokens import AuthContext
from myagentd.checkpoints.store import (
    DEFAULT_EXCLUDED_DIRS,
    ShadowStore,
    safe_restore_path,
    scan_workspace,
)
from myagentd.core.errors import AppError, not_found, validation_error
from myagentd.core.ids import new_id
from myagentd.core.logging import get_logger, iso_z, utc_now
from myagentd.core.paths import AppPaths
from myagentd.core.redaction import Redactor, default_redactor
from myagentd.core.settings import Settings
from myagentd.db.models import Project, Run, WorkspaceCheckpoint
from myagentd.db.repositories import AuditRepository, EventRepository

REWIND_ALLOWED_STATUSES = ("completed", "failed", "cancelled", "budget_exhausted", "interrupted")
CHECKPOINT_KINDS = ("initial", "after_tool")


class WorkspaceCheckpointService:
    def __init__(self, *, settings: Settings, paths: AppPaths, redactor: Redactor | None = None) -> None:
        self.settings = settings
        self.paths = paths
        self.redactor = redactor or default_redactor
        self.store = ShadowStore(paths.data_dir / "workspace_checkpoints")
        self.log = get_logger("myagentd.checkpoints", redactor=self.redactor)

    @property
    def enabled(self) -> bool:
        return bool(self.settings.workspace_checkpoints_enabled)

    # =====================================================================
    # Helper
    # =====================================================================
    def _audit(
        self,
        session: Session,
        *,
        workspace_id: str,
        action: str,
        target_type: str,
        target_id: str,
        details: dict[str, Any],
        actor_type: str = "runtime",
        actor_id: str | None = "runtime",
    ) -> None:
        AuditRepository(session).append(
            workspace_id=workspace_id,
            actor_type=actor_type,
            actor_id=actor_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            details=details,
        )

    def _emit(self, session: Session, *, run: Run, event_type: str, data: dict[str, Any]) -> None:
        EventRepository(session).append(
            workspace_id=run.workspace_id,
            type=event_type,
            data=data,
            run_id=run.id,
            conversation_id=run.conversation_id,
            project_id=run.project_id,
        )

    def _meta(self, row: WorkspaceCheckpoint) -> dict[str, Any]:
        return {
            "id": row.id,
            "run_id": row.run_id,
            "project_id": row.project_id,
            "kind": row.kind,
            "ordinal": row.ordinal,
            "step_id": row.step_id,
            "tool_call_id": row.tool_call_id,
            "status": row.status,
            "file_count": row.file_count,
            "bytes": row.bytes,
            "label": row.label,
            "reason": row.reason,
            "previous_checkpoint_id": row.previous_checkpoint_id,
            "created_at": iso_z(row.created_at),
        }

    @staticmethod
    def _files_of(row: WorkspaceCheckpoint) -> list[dict[str, Any]]:
        manifest = row.manifest if isinstance(row.manifest, dict) else {}
        files = manifest.get("files")
        return [item for item in files if isinstance(item, dict)] if isinstance(files, list) else []

    def _limits(self) -> tuple[int, int, int]:
        settings = self.settings
        return (
            int(settings.workspace_checkpoints_max_file_bytes),
            int(settings.workspace_checkpoints_max_files),
            int(settings.workspace_checkpoints_max_total_bytes),
        )

    # =====================================================================
    # Evidenze reali per il verifier (diff file tra snapshot iniziale e ultimo)
    # =====================================================================
    def file_changes(self, session: Session, run_id: str) -> list[dict[str, Any]]:
        """File creati/modificati/eliminati nel run (initial completo vs ultimo completo)."""

        if not self.enabled:
            return []
        rows = list(
            session.scalars(
                select(WorkspaceCheckpoint)
                .where(
                    WorkspaceCheckpoint.run_id == run_id,
                    WorkspaceCheckpoint.status == "complete",
                )
                .order_by(WorkspaceCheckpoint.ordinal.asc())
            )
        )
        initial = next((row for row in rows if row.kind == "initial"), None)
        if initial is None or not rows:
            return []
        latest = rows[-1]
        if latest.id == initial.id:
            return []
        initial_files = {
            str(item["path"]): item for item in self._files_of(initial) if isinstance(item.get("path"), str)
        }
        latest_files = {
            str(item["path"]): item for item in self._files_of(latest) if isinstance(item.get("path"), str)
        }
        changes: list[dict[str, Any]] = []
        for path in sorted(set(initial_files) | set(latest_files)):
            before = initial_files.get(path)
            after = latest_files.get(path)
            if before is None and after is not None:
                changes.append(
                    {
                        "path": path,
                        "change": "added",
                        "sha256": str(after.get("sha256") or ""),
                        "size": int(after.get("size") or 0),
                    }
                )
            elif after is None and before is not None:
                changes.append({"path": path, "change": "deleted", "sha256": "", "size": 0})
            elif (
                before is not None
                and after is not None
                and str(before.get("sha256") or "") != str(after.get("sha256") or "")
            ):
                changes.append(
                    {
                        "path": path,
                        "change": "modified",
                        "sha256": str(after.get("sha256") or ""),
                        "size": int(after.get("size") or 0),
                    }
                )
        return changes

    # =====================================================================
    # Cattura
    # =====================================================================
    def capture(
        self,
        session: Session,
        *,
        run: Run,
        project: Project,
        root: Path,
        kind: str,
        step_id: str | None = None,
        tool_call_id: str | None = None,
        label: str | None = None,
    ) -> dict[str, Any] | None:
        """Crea un checkpoint del workspace; non solleva mai (lo stato è tracciato)."""

        if not self.enabled:
            return None
        if kind not in CHECKPOINT_KINDS:
            kind = "after_tool"
        last = session.scalar(
            select(WorkspaceCheckpoint)
            .where(WorkspaceCheckpoint.run_id == run.id)
            .order_by(WorkspaceCheckpoint.ordinal.desc())
            .limit(1)
        )
        ordinal = int(last.ordinal if last is not None else 0) + 1
        previous_id = last.id if last is not None else None
        max_file_bytes, max_files, max_total_bytes = self._limits()
        manifest: dict[str, Any] = {
            "version": 1,
            "files": [],
            "excluded": [],
            "omitted": [],
            "reasons": [],
        }
        status = "complete"
        reason: str | None = None
        file_count = 0
        total_bytes = 0
        try:
            scan = scan_workspace(
                root,
                store=self.store,
                max_file_bytes=max_file_bytes,
                max_files=max_files,
                max_total_bytes=max_total_bytes,
            )
            manifest = {
                "version": 1,
                "files": [
                    {
                        "path": item.path,
                        "sha256": item.sha256,
                        "size": item.size,
                        "mode": item.mode,
                    }
                    for item in scan.files
                ],
                "excluded": scan.excluded,
                "omitted": scan.omitted,
                "reasons": list(scan.reasons),
            }
            file_count = len(scan.files)
            total_bytes = sum(item.size for item in scan.files)
            if scan.partial:
                status = "partial"
                reason = "; ".join(scan.reasons) or "partial"
        except FileNotFoundError:
            status = "failed"
            reason = "root_missing"
        except Exception as exc:
            status = "failed"
            reason = "snapshot_error"
            self.log.warning(
                "checkpoint del workspace non riuscito",
                checkpoint_kind=kind,
                run_id=run.id,
                error_type=type(exc).__name__,
            )
        try:
            row = WorkspaceCheckpoint(
                id=new_id("ckpt"),
                workspace_id=run.workspace_id,
                project_id=project.id,
                run_id=run.id,
                step_id=step_id,
                tool_call_id=tool_call_id,
                kind=kind,
                ordinal=ordinal,
                status=status,
                manifest=manifest,
                file_count=file_count,
                bytes=total_bytes,
                label=label,
                reason=reason,
                previous_checkpoint_id=previous_id,
                created_at=utc_now(),
            )
            session.add(row)
            session.flush()
            try:
                self.store.write_manifest(row.id, manifest)
            except OSError:
                self.log.warning(
                    "manifest di backup del checkpoint non scritto",
                    checkpoint_id=row.id,
                    run_id=run.id,
                )
            self._emit(
                session,
                run=run,
                event_type="checkpoint.created",
                data={
                    "checkpoint_id": row.id,
                    "run_id": run.id,
                    "kind": kind,
                    "status": status,
                    "file_count": file_count,
                    "bytes": total_bytes,
                },
            )
            self._audit(
                session,
                workspace_id=run.workspace_id,
                action="checkpoint.created",
                target_type="checkpoint",
                target_id=row.id,
                details={
                    "checkpoint_id": row.id,
                    "run_id": run.id,
                    "kind": kind,
                    "status": status,
                    "ordinal": ordinal,
                    "file_count": file_count,
                    "bytes": total_bytes,
                    "tool_call_id": tool_call_id,
                    "reason": self.redactor.redact_text(reason) if reason else None,
                },
            )
            self._prune(session, run_id=run.id)
            session.flush()
            self.log.info(
                "checkpoint del workspace creato",
                checkpoint_id=row.id,
                run_id=run.id,
                kind=kind,
                status=status,
                file_count=file_count,
                bytes=total_bytes,
            )
            return self._meta(row)
        except Exception as exc:
            self.log.warning(
                "checkpoint del workspace non registrato",
                checkpoint_kind=kind,
                run_id=run.id,
                error_type=type(exc).__name__,
            )
            return None

    def _prune(self, session: Session, *, run_id: str) -> None:
        keep = max(1, int(self.settings.workspace_checkpoints_keep_per_run))
        rows = list(
            session.scalars(
                select(WorkspaceCheckpoint)
                .where(WorkspaceCheckpoint.run_id == run_id)
                .order_by(WorkspaceCheckpoint.ordinal.asc(), WorkspaceCheckpoint.created_at.asc())
            )
        )
        excess = len(rows) - keep
        if excess <= 0:
            return
        for row in rows[:excess]:
            self.store.delete_manifest(row.id)
            session.delete(row)
        session.flush()
        referenced: set[str] = set()
        for manifest in session.scalars(select(WorkspaceCheckpoint.manifest)):
            if isinstance(manifest, dict):
                for item in manifest.get("files") or []:
                    if isinstance(item, dict) and item.get("sha256"):
                        referenced.add(str(item["sha256"]))
        try:
            removed = self.store.gc(referenced)
        except OSError:
            removed = 0
        if removed:
            self.log.info("blob orfani dei checkpoint rimossi", removed_blobs=removed, run_id=run_id)

    # =====================================================================
    # Elenco e dettaglio
    # =====================================================================
    def _get_run(self, session: Session, actor: AuthContext, run_id: str) -> Run:
        run = session.get(Run, run_id)
        if run is None or run.workspace_id != actor.workspace_id:
            raise not_found("Run")
        return run

    def list_for_run(self, session: Session, *, actor: AuthContext, run_id: str) -> dict[str, Any]:
        run = self._get_run(session, actor, run_id)
        rows = list(
            session.scalars(
                select(WorkspaceCheckpoint)
                .where(WorkspaceCheckpoint.run_id == run.id)
                .order_by(WorkspaceCheckpoint.ordinal.asc(), WorkspaceCheckpoint.created_at.asc())
            )
        )
        return {
            "run_id": run.id,
            "project_id": run.project_id,
            "items": [self._meta(row) for row in rows],
        }

    def get_checkpoint(self, session: Session, *, actor: AuthContext, checkpoint_id: str) -> dict[str, Any]:
        row = session.get(WorkspaceCheckpoint, checkpoint_id)
        if row is None or row.workspace_id != actor.workspace_id:
            raise not_found("Checkpoint")
        manifest = row.manifest if isinstance(row.manifest, dict) else {}
        raw_excluded = manifest.get("excluded")
        excluded: list[Any] = raw_excluded if isinstance(raw_excluded, list) else []
        raw_omitted = manifest.get("omitted")
        omitted: list[Any] = raw_omitted if isinstance(raw_omitted, list) else []
        raw_reasons = manifest.get("reasons")
        reasons: list[Any] = raw_reasons if isinstance(raw_reasons, list) else []
        view = self._meta(row)
        view.update(
            {
                "files": self._files_of(row),
                "excluded_count": len(excluded),
                "excluded_paths": [str(item.get("path")) for item in excluded if isinstance(item, dict)][
                    :200
                ],
                "omitted": [str(item) for item in omitted][:200],
                "reasons": [str(item) for item in reasons],
            }
        )
        return view

    # =====================================================================
    # Rewind
    # =====================================================================
    def rewind(
        self,
        session: Session,
        *,
        actor: AuthContext,
        run_id: str,
        checkpoint_id: str,
        confirm: bool,
        force: bool,
    ) -> dict[str, Any]:
        if confirm is not True:
            raise validation_error(
                "`confirm` deve essere true per confermare il ripristino esplicito.",
                errors=[{"field": "body.confirm", "message": "obbligatorio true", "type": "value_error"}],
            )
        run = self._get_run(session, actor, run_id)
        if run.status not in REWIND_ALLOWED_STATUSES:
            raise AppError(
                "invalid_state",
                detail=f"Rewind consentito solo su run terminali (status attuale: {run.status}).",
                action="Attendi la fine del run o annullalo prima di ripristinare i file.",
            )
        checkpoint = session.get(WorkspaceCheckpoint, checkpoint_id)
        if (
            checkpoint is None
            or checkpoint.workspace_id != actor.workspace_id
            or checkpoint.run_id != run.id
            or checkpoint.project_id != run.project_id
        ):
            raise not_found("Checkpoint")
        project = session.get(Project, checkpoint.project_id)
        if project is None or project.deleted_at is not None:
            raise AppError(
                "checkpoint_unavailable",
                detail="Il progetto del checkpoint non esiste più.",
                action="Nessun file è stato modificato: verifica il progetto e riprova.",
            )
        root = Path(project.root_path).resolve()
        if not root.is_dir():
            raise AppError(
                "checkpoint_unavailable",
                detail="La root del progetto del checkpoint non è più disponibile sul filesystem.",
                action="Nessun file è stato modificato: ripristina la directory del progetto.",
            )
        if checkpoint.status != "complete":
            raise AppError(
                "checkpoint_unavailable",
                detail=(
                    f"Checkpoint non completo (status={checkpoint.status}); il ripristino non è "
                    "affidabile e non viene eseguito."
                ),
                action="Scegli un checkpoint completo; nessun file è stato modificato.",
                errors=[
                    {
                        "field": "body.checkpoint_id",
                        "message": f"status {checkpoint.status}",
                        "type": "unavailable",
                    }
                ],
            )
        target_sha = {
            str(item["path"]): str(item.get("sha256") or "")
            for item in self._files_of(checkpoint)
            if isinstance(item.get("path"), str)
        }
        latest = session.scalar(
            select(WorkspaceCheckpoint)
            .where(
                WorkspaceCheckpoint.run_id == run.id,
                WorkspaceCheckpoint.status == "complete",
            )
            .order_by(WorkspaceCheckpoint.ordinal.desc())
            .limit(1)
        )
        latest_sha = {
            str(item["path"]): str(item.get("sha256") or "")
            for item in (self._files_of(latest) if latest is not None else [])
            if isinstance(item.get("path"), str)
        }
        max_file_bytes, max_files, max_total_bytes = self._limits()
        scan = scan_workspace(
            root,
            store=None,
            max_file_bytes=max_file_bytes,
            max_files=max_files,
            max_total_bytes=max_total_bytes,
        )
        current_sha = {item.path: item.sha256 for item in scan.files}
        # Conflitto = modifiche esterne/non attribuibili: lo stato attuale differisce
        # dall'ultimo checkpoint completo del run. Le modifiche successive tracciate
        # dai tool (manifest più recenti del target) sono invece annullate dal rewind.
        conflicting = sorted(
            path
            for path in set(latest_sha) | set(current_sha)
            if latest_sha.get(path) != current_sha.get(path) and target_sha.get(path) != current_sha.get(path)
        )
        if conflicting and not force:
            self._audit(
                session,
                workspace_id=run.workspace_id,
                action="checkpoint.restore_denied",
                target_type="checkpoint",
                target_id=checkpoint.id,
                details={
                    "checkpoint_id": checkpoint.id,
                    "run_id": run.id,
                    "conflict_count": len(conflicting),
                    "conflicting_files": conflicting[:100],
                    "force": False,
                },
                actor_type="device",
                actor_id=actor.device_id,
            )
            # Persisti l'audit del rifiuto anche se la richiesta termina in errore.
            session.commit()
            raise AppError(
                "checkpoint_conflict",
                detail=(
                    f"{len(conflicting)} file modificati fuori dai checkpoint del run: il ripristino "
                    "li sovrascriverebbe."
                ),
                action=(
                    "Controlla `conflicting_files` nella risposta e ripeti con force=true per "
                    "sovrascriverli consapevolmente."
                ),
                errors=[
                    {
                        "field": "body.force",
                        "message": f"{len(conflicting)} file in conflitto",
                        "type": "conflict",
                    }
                ],
                extra={"conflicting_files": conflicting[:200]},
            )
        # F-09: un rewind mentre un altro run dello stesso progetto è attivo
        # produrrebbe corse su file e checkpoint. Verifica il più tardi possibile
        # (non esiste un lock di progetto persistente; resta una finestra residua).
        active_other = session.scalar(
            select(Run.id)
            .where(
                Run.workspace_id == run.workspace_id,
                Run.project_id == run.project_id,
                Run.id != run.id,
                Run.status.not_in(REWIND_ALLOWED_STATUSES),
            )
            .limit(1)
        )
        if active_other is not None:
            raise AppError(
                "invalid_state",
                detail="Rewind non consentito mentre un altro run dello stesso progetto è attivo.",
                action=(
                    "Attendi la fine o annulla gli altri run del progetto, poi ripeti il rewind; "
                    "nessun file è stato modificato."
                ),
            )
        restored: list[str] = []
        deleted: list[str] = []
        skipped: list[str] = []
        overwritten: set[str] = set()
        now = utc_now()
        target_files = {
            str(item["path"]): item
            for item in self._files_of(checkpoint)
            if isinstance(item.get("path"), str)
        }
        for rel in sorted(target_files):
            entry = target_files[rel]
            sha = str(entry.get("sha256") or "")
            if current_sha.get(rel) == sha:
                continue
            target = safe_restore_path(root, rel)
            if target is None:
                skipped.append(rel)
                continue
            try:
                data = self.store.read_blob(sha)
            except OSError:
                skipped.append(rel)
                continue
            existed = target.exists()
            tmp: Path | None = None
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                fd, tmp_name = tempfile.mkstemp(prefix=".ckpt-", dir=target.parent)
                tmp = Path(tmp_name)
                with os.fdopen(fd, "wb") as handle:
                    handle.write(data)
                    handle.flush()
                    os.fsync(handle.fileno())
                mode = entry.get("mode")
                os.chmod(tmp, int(mode) & 0o777 if isinstance(mode, int) else 0o644)
                # Rivalidazione immediata prima della sostituzione (symlink/escape).
                if safe_restore_path(root, rel) != target:
                    skipped.append(rel)
                    with contextlib.suppress(OSError):
                        tmp.unlink()
                    continue
                os.replace(tmp, target)
            except OSError:
                skipped.append(rel)
                if tmp is not None and tmp.exists():
                    with contextlib.suppress(OSError):
                        tmp.unlink()
                continue
            restored.append(rel)
            if existed:
                overwritten.add(rel)
        for rel in sorted(set(current_sha) - set(target_files)):
            target = safe_restore_path(root, rel)
            if target is None or not target.is_file():
                skipped.append(rel)
                continue
            if safe_restore_path(root, rel) != target:
                skipped.append(rel)
                continue
            try:
                target.unlink()
            except OSError:
                skipped.append(rel)
                continue
            deleted.append(rel)
        touched_conflicts = set(conflicting) & (set(restored) | set(deleted))
        overwritten_files = sorted(overwritten | touched_conflicts)
        completed_at = now
        self._emit(
            session,
            run=run,
            event_type="checkpoint.restored",
            data={
                "checkpoint_id": checkpoint.id,
                "run_id": run.id,
                "restored_count": len(restored),
                "deleted_count": len(deleted),
                "skipped_count": len(skipped),
                "overwritten_count": len(overwritten_files),
            },
        )
        self._audit(
            session,
            workspace_id=run.workspace_id,
            action="checkpoint.restored",
            target_type="checkpoint",
            target_id=checkpoint.id,
            details={
                "checkpoint_id": checkpoint.id,
                "run_id": run.id,
                "force": bool(force),
                "restored_count": len(restored),
                "deleted_count": len(deleted),
                "skipped_count": len(skipped),
                "overwritten_count": len(overwritten_files),
                "restored_files": restored[:100],
                "deleted_files": deleted[:100],
                "skipped_files": skipped[:100],
                "overwritten_files": overwritten_files[:100],
            },
            actor_type="device",
            actor_id=actor.device_id,
        )
        session.flush()
        self.log.info(
            "checkpoint del workspace ripristinato",
            checkpoint_id=checkpoint.id,
            run_id=run.id,
            restored=len(restored),
            deleted=len(deleted),
            skipped=len(skipped),
            overwritten=len(overwritten_files),
        )
        return {
            "checkpoint_id": checkpoint.id,
            "run_id": run.id,
            "restored_files": restored,
            "deleted_files": deleted,
            "skipped_files": skipped,
            "overwritten_files": overwritten_files,
            "completed_at": iso_z(completed_at),
        }


__all__ = [
    "CHECKPOINT_KINDS",
    "DEFAULT_EXCLUDED_DIRS",
    "REWIND_ALLOWED_STATUSES",
    "WorkspaceCheckpointService",
]
