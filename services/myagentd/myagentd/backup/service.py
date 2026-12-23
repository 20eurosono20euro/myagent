"""Servizio di backup/ripristino (B-11): stato durevole su file, job in background.

- Lo store è `<data_dir>/backups` (0700): artefatti `*.myagentbackup` (0600) e
  metadati `<backup_id>.json` (0600); i job di ripristino stanno in
  `<data_dir>/backups/restores/<restore_id>.json`. Nessuna tabella nuova: lo
  stato dei job sopravvive al riavvio e viene riconciliato (`interrotto`) se il
  worker non è più vivo in questo processo.
- `POST /backup` crea il metadato `queued` e avvia un thread che esegue lo
  snapshot SQLite online + tar/cifratura; `POST /backups/{id}/restore` verifica
  sincronicamente l'artefatto (checksum, passphrase, manifest, path) e poi
  avvia il ripristino in background.
- Un solo ripristino attivo per target: una nuova richiesta sullo stesso target
  mentre un job è `queued`/`running` riceve `409 restore_failed`; i job
  `queued`/`running` rimasti senza worker vivo vengono riconciliati a `failed`.
- La passphrase è write-only: mai salvata nei metadati/artefatti (solo hash del
  body idempotente), registrata nel `Redactor` per log/audit, mai restituita.
- I backup non cifrati non contengono segreti (`include_secrets=false`).
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import tempfile
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from sqlalchemy.orm import Session

from myagentd.auth.identity import IDENTITY_FILENAME
from myagentd.auth.tokens import AuthContext
from myagentd.backup.archive import (
    ARTIFACT_SUFFIX,
    BackupError,
    collect_config_files,
    precheck_artifact,
    restore_from_artifact,
    snapshot_sqlite,
    write_artifact,
)
from myagentd.core.errors import AppError, not_found, validation_error
from myagentd.core.ids import new_id
from myagentd.core.logging import get_logger, iso_z, utc_now
from myagentd.core.pagination import clamp_limit, decode_cursor, encode_cursor
from myagentd.core.paths import AppPaths
from myagentd.core.redaction import Redactor, default_redactor
from myagentd.core.settings import Settings
from myagentd.db.engine import Database
from myagentd.db.repositories import LOCAL_WORKSPACE_ID, AuditRepository, WorkspaceRepository
from myagentd.secrets.vault import Argon2Params

if TYPE_CHECKING:  # pragma: no cover - solo per annotazioni
    from myagentd.core.container import AppContainer

BACKUP_STATUSES = ("queued", "running", "completed", "failed")
RESTORE_STATUSES = BACKUP_STATUSES
MAX_LABEL_LENGTH = 200
MAX_PASSPHRASE_LENGTH = 1024
# Una richiesta appena accodata non ha ancora il thread registrato nel registry
# (il router lo avvia dopo il commit della richiesta): per questa finestra un
# job `queued` non ancora "live" va comunque considerato in corso.
_RESTORE_QUEUE_GRACE_SECONDS = 60.0
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$")

# Registry dei thread vivi in questo processo (chiave = path metadati + id).
_LIVE_THREADS: dict[str, threading.Thread] = {}
_LIVE_LOCK = threading.Lock()
# Serializza read-modify-write dei file di stato all'interno del processo.
_STATE_LOCK = threading.RLock()


def _valid_id(value: str) -> bool:
    return bool(_ID_RE.match(value))


def _registry_key(meta_path: Path, job_id: str) -> str:
    return f"{meta_path.resolve()}|{job_id}"


def _parse_iso(value: object) -> datetime:
    text = str(value)
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _write_json(path: Path, data: dict[str, Any]) -> None:
    """Scrive un file di stato atomico 0600 in una directory 0700."""

    path.parent.mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(OSError):
        path.parent.chmod(0o700)
    tmp = path.with_name(f".{path.name}.tmp-{os.getpid()}-{threading.get_ident()}")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
        with contextlib.suppress(OSError):
            path.chmod(0o600)
    finally:
        if tmp.exists():
            with contextlib.suppress(OSError):
                tmp.unlink()


def _read_json(path: Path) -> dict[str, Any] | None:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return raw if isinstance(raw, dict) else None


class BackupService:
    """Backup/ripristino per un'installazione del backend."""

    def __init__(
        self,
        *,
        settings: Settings,
        paths: AppPaths,
        redactor: Redactor | None = None,
        db: Database | None = None,
        audit_actor_type: str = "system",
        audit_actor_id: str = "backup-worker",
    ) -> None:
        self.settings = settings
        self.paths = paths
        self.redactor = redactor or default_redactor
        self.db = db
        self.audit_actor_type = audit_actor_type
        self.audit_actor_id = audit_actor_id
        self.backups_dir = paths.data_dir / "backups"
        self.restores_dir = self.backups_dir / "restores"
        self.log = get_logger("myagentd.backup", redactor=self.redactor)

    @classmethod
    def from_container(cls, container: AppContainer) -> BackupService:
        return cls(
            settings=container.settings,
            paths=container.paths,
            redactor=container.redactor,
            db=container.db,
        )

    # =====================================================================
    # Helper: percorsi, stato, log/audit
    # =====================================================================
    def _argon2(self) -> Argon2Params:
        return Argon2Params(
            time_cost=self.settings.vault_argon2_time_cost,
            memory_cost_kib=self.settings.vault_argon2_memory_kib,
            parallelism=self.settings.vault_argon2_parallelism,
        )

    def _backup_meta_path(self, backup_id: str) -> Path:
        return self.backups_dir / f"{backup_id}.json"

    def _artifact_path(self, backup_id: str) -> Path:
        return self.backups_dir / f"{backup_id}{ARTIFACT_SUFFIX}"

    def _restore_meta_path(self, restore_id: str) -> Path:
        return self.restores_dir / f"{restore_id}.json"

    def _ensure_store(self) -> None:
        self.backups_dir.mkdir(parents=True, exist_ok=True)
        with contextlib.suppress(OSError):
            self.backups_dir.chmod(0o700)

    def _is_live(self, meta_path: Path, job_id: str) -> bool:
        with _LIVE_LOCK:
            thread = _LIVE_THREADS.get(_registry_key(meta_path, job_id))
        return thread is not None and thread.is_alive()

    def _register_thread(self, meta_path: Path, job_id: str, thread: threading.Thread) -> None:
        with _LIVE_LOCK:
            _LIVE_THREADS[_registry_key(meta_path, job_id)] = thread

    def _unregister_thread(self, meta_path: Path, job_id: str) -> None:
        with _LIVE_LOCK:
            _LIVE_THREADS.pop(_registry_key(meta_path, job_id), None)

    def _record_audit(
        self,
        *,
        session: Session | None = None,
        actor: AuthContext | None = None,
        action: str,
        target_type: str,
        target_id: str,
        details: dict[str, Any],
        actor_id: str | None = None,
    ) -> None:
        """Registra un evento di audit redatto (mai la passphrase o contenuti)."""

        safe_details = self.redactor.redact(details)
        if session is not None:
            workspace_id = actor.workspace_id if actor is not None else LOCAL_WORKSPACE_ID
            AuditRepository(session).append(
                workspace_id=workspace_id,
                actor_type="device" if actor is not None else "system",
                actor_id=actor.device_id if actor is not None else (actor_id or self.audit_actor_id),
                action=action,
                target_type=target_type,
                target_id=target_id,
                details=safe_details,
            )
            return
        if self.db is None:
            return
        try:
            with self.db.session() as db_session:
                WorkspaceRepository(db_session).get_or_create_local()
                AuditRepository(db_session).append(
                    workspace_id=LOCAL_WORKSPACE_ID,
                    actor_type=self.audit_actor_type,
                    actor_id=actor_id or self.audit_actor_id,
                    action=action,
                    target_type=target_type,
                    target_id=target_id,
                    details=safe_details,
                )
        except Exception:
            self.log.warning("audit del backup non scritto", action=action)

    def _normalize_backup_request(
        self, *, include_secrets: bool, passphrase: object, label: object
    ) -> tuple[str | None, str | None]:
        """Valida include_secrets/passphrase/label; registra la passphrase nel redactor."""

        clean_passphrase: str | None = None
        if passphrase is not None:
            if not isinstance(passphrase, str):
                raise validation_error("`passphrase` deve essere una stringa o null.")
            if len(passphrase) > MAX_PASSPHRASE_LENGTH:
                raise validation_error("`passphrase` troppo lunga (max 1024 caratteri).")
            if passphrase:
                clean_passphrase = passphrase
        if include_secrets and clean_passphrase is None:
            raise validation_error("`passphrase` obbligatoria (write-only) quando `include_secrets` è true.")
        if not include_secrets and clean_passphrase is not None:
            raise validation_error("`passphrase` non ammessa quando `include_secrets` è false.")
        if clean_passphrase is not None:
            self.redactor.register(clean_passphrase)
        clean_label: str | None = None
        if label is not None:
            if not isinstance(label, str):
                raise validation_error("`label` deve essere una stringa o null.")
            stripped = label.strip()
            if len(stripped) > MAX_LABEL_LENGTH:
                raise validation_error("`label` troppo lunga (max 200 caratteri).")
            clean_label = stripped or None
        return clean_passphrase, clean_label

    # =====================================================================
    # Viste
    # =====================================================================
    @staticmethod
    def backup_view(meta: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": meta.get("id"),
            "status": meta.get("status", "failed"),
            "created_at": meta.get("created_at"),
            "started_at": meta.get("started_at"),
            "finished_at": meta.get("finished_at"),
            "label": meta.get("label"),
            "include_secrets": bool(meta.get("include_secrets", False)),
            "encrypted": bool(meta.get("encrypted", False)),
            "size_bytes": meta.get("size_bytes"),
            "sha256": meta.get("sha256"),
            "error": meta.get("error"),
        }

    @staticmethod
    def restore_view(meta: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": meta.get("id"),
            "backup_id": meta.get("backup_id"),
            "status": meta.get("status", "failed"),
            "created_at": meta.get("created_at"),
            "started_at": meta.get("started_at"),
            "finished_at": meta.get("finished_at"),
            "target": meta.get("target"),
            "integrity_verified": meta.get("integrity_verified"),
            "error": meta.get("error"),
        }

    @staticmethod
    def _safe_error(code: str, message: str) -> dict[str, Any]:
        return {"code": code, "message": message, "retryable": False}

    # =====================================================================
    # Stato backup
    # =====================================================================
    def _read_backup_meta(self, backup_id: str) -> dict[str, Any] | None:
        return _read_json(self._backup_meta_path(backup_id))

    def _reconcile_backup(self, meta: dict[str, Any], *, write: bool = True) -> dict[str, Any]:
        """Marca `failed` un backup non terminale il cui worker non è più vivo."""

        if meta.get("status") in ("queued", "running"):
            backup_id = str(meta.get("id", ""))
            if not self._is_live(self._backup_meta_path(backup_id), backup_id):
                meta = {
                    **meta,
                    "status": "failed",
                    "finished_at": meta.get("finished_at") or iso_z(utc_now()),
                    "error": self._safe_error("backup_failed", "Backup interrotto prima del completamento."),
                }
                if write and backup_id:
                    _write_json(self._backup_meta_path(backup_id), meta)
        return meta

    def _update_backup(self, backup_id: str, **fields: Any) -> dict[str, Any] | None:
        path = self._backup_meta_path(backup_id)
        with _STATE_LOCK:
            meta = _read_json(path)
            if meta is None:
                return None
            meta = {**meta, **fields}
            _write_json(path, meta)
            return meta

    def _fail_backup(
        self, backup_id: str, message: str, *, code: str = "backup_failed", actor_id: str | None = None
    ) -> None:
        safe_message = self.redactor.redact_text(message)
        self._update_backup(
            backup_id,
            status="failed",
            finished_at=iso_z(utc_now()),
            error=self._safe_error(code, safe_message),
        )
        with contextlib.suppress(OSError):
            artifact = self._artifact_path(backup_id)
            if artifact.exists():
                artifact.unlink()
        self._record_audit(
            action="backup.failed",
            target_type="backup",
            target_id=backup_id,
            details={"error": code},
            actor_id=actor_id,
        )
        self.log.warning("backup fallito", backup_id=backup_id, error=code)

    def _get_backup_for_restore(self, backup_id: str) -> dict[str, Any] | None:
        with _STATE_LOCK:
            meta = self._read_backup_meta(backup_id)
            if meta is None:
                return None
            meta = self._reconcile_backup(meta)
            return meta

    # =====================================================================
    # Richiesta backup (API) + job
    # =====================================================================
    def _new_backup_meta(
        self, backup_id: str, *, include_secrets: bool, label: str | None, status: str
    ) -> dict[str, Any]:
        now = iso_z(utc_now())
        return {
            "id": backup_id,
            "status": status,
            "created_at": now,
            "started_at": None,
            "finished_at": None,
            "include_secrets": include_secrets,
            "encrypted": include_secrets,
            "size_bytes": None,
            "sha256": None,
            "error": None,
            "label": label,
        }

    def create_backup_request(
        self, session: Session, *, actor: AuthContext, data: dict[str, Any]
    ) -> dict[str, Any]:
        include_secrets = data.get("include_secrets") is True
        passphrase, label = self._normalize_backup_request(
            include_secrets=include_secrets,
            passphrase=data.get("passphrase"),
            label=data.get("label"),
        )
        _ = passphrase  # usata solo dal worker, mai persistita
        self._ensure_store()
        backup_id = new_id("bkp")
        meta = self._new_backup_meta(backup_id, include_secrets=include_secrets, label=label, status="queued")
        _write_json(self._backup_meta_path(backup_id), meta)
        self._record_audit(
            session=session,
            actor=actor,
            action="backup.created",
            target_type="backup",
            target_id=backup_id,
            details={
                "include_secrets": include_secrets,
                "encrypted": include_secrets,
                "label": label,
                "status": "queued",
            },
        )
        return self.backup_view(meta)

    def launch_backup_job(self, backup_id: str, *, include_secrets: bool, passphrase: str | None) -> None:
        meta_path = self._backup_meta_path(backup_id)
        thread = threading.Thread(
            target=self._backup_job,
            kwargs={
                "backup_id": backup_id,
                "include_secrets": include_secrets,
                "passphrase": passphrase,
            },
            name=f"myagentd-backup-{backup_id}",
            daemon=True,
        )
        self._register_thread(meta_path, backup_id, thread)
        thread.start()

    def _backup_job(self, *, backup_id: str, include_secrets: bool, passphrase: str | None) -> None:
        meta_path = self._backup_meta_path(backup_id)
        try:
            self._update_backup(backup_id, status="running", started_at=iso_z(utc_now()), error=None)
            result = self._perform_backup(backup_id, include_secrets=include_secrets, passphrase=passphrase)
            finished = iso_z(utc_now())
            self._update_backup(
                backup_id,
                status="completed",
                finished_at=finished,
                size_bytes=result.size_bytes,
                sha256=result.sha256,
                error=None,
            )
            self._record_audit(
                action="backup.completed",
                target_type="backup",
                target_id=backup_id,
                details={
                    "status": "completed",
                    "size_bytes": result.size_bytes,
                    "include_secrets": include_secrets,
                    "files": len(result.manifest.get("members", [])),
                },
            )
            self.log.info(
                "backup completato",
                backup_id=backup_id,
                size_bytes=result.size_bytes,
                include_secrets=include_secrets,
            )
        except BackupError as exc:
            self._fail_backup(backup_id, exc.message, code=exc.code)
        except Exception:
            self._fail_backup(backup_id, "Errore interno durante il backup.", code="backup_failed")
        finally:
            self._unregister_thread(meta_path, backup_id)

    def _perform_backup(self, backup_id: str, *, include_secrets: bool, passphrase: str | None) -> Any:
        self._ensure_store()
        work_dir = Path(tempfile.mkdtemp(prefix=".work-", dir=str(self.backups_dir)))
        try:
            with contextlib.suppress(OSError):
                work_dir.chmod(0o700)
            db_snapshot = work_dir / "db.snapshot"
            snapshot_sqlite(self.paths.db_path, db_snapshot, include_secrets=include_secrets)
            config_files = collect_config_files(self.paths.config_dir)
            secret_files: list[tuple[str, Path]] = []
            if include_secrets:
                if self.paths.vault_file.exists():
                    secret_files.append(("vault.json", self.paths.vault_file))
                identity = self.paths.data_dir / IDENTITY_FILENAME
                if identity.exists():
                    secret_files.append((IDENTITY_FILENAME, identity))
            return write_artifact(
                self._artifact_path(backup_id),
                backup_id=backup_id,
                include_secrets=include_secrets,
                passphrase=passphrase,
                db_snapshot=db_snapshot,
                db_name=self.paths.db_path.name,
                config_files=config_files,
                secret_files=secret_files,
                argon2=self._argon2(),
                app_version=self.settings.version,
            )
        finally:
            shutil.rmtree(work_dir, ignore_errors=True)

    # =====================================================================
    # Backup: elenco (API)
    # =====================================================================
    def list_backups(self, *, status: str | None, limit: int | None, after: str | None) -> dict[str, Any]:
        if status is not None and status not in BACKUP_STATUSES:
            raise validation_error(
                f"status non valido: {status}. Valori ammessi: {', '.join(BACKUP_STATUSES)}."
            )
        page_size = clamp_limit(limit)
        cursor = decode_cursor(after) if after else None
        rows: list[dict[str, Any]] = []
        if self.backups_dir.is_dir():
            for path in sorted(self.backups_dir.glob("*.json")):
                with _STATE_LOCK:
                    meta = _read_json(path)
                    if meta is None or not isinstance(meta.get("id"), str):
                        continue
                    meta = self._reconcile_backup(meta)
                if status is not None and meta.get("status") != status:
                    continue
                rows.append(meta)
        rows.sort(
            key=lambda item: (_parse_iso(item.get("created_at", "")), str(item.get("id", ""))),
            reverse=True,
        )
        if cursor is not None:
            cursor_dt, cursor_id = cursor
            rows = [
                item
                for item in rows
                if (_parse_iso(item.get("created_at", "")), str(item.get("id", ""))) < (cursor_dt, cursor_id)
            ]
        has_more = len(rows) > page_size
        visible = rows[:page_size]
        next_cursor = None
        if has_more and visible:
            next_cursor = encode_cursor(
                _parse_iso(visible[-1].get("created_at", "")), str(visible[-1].get("id", ""))
            )
        return {"items": [self.backup_view(item) for item in visible], "next_cursor": next_cursor}

    # =====================================================================
    # Ripristino: validazione target/sorgente
    # =====================================================================
    def _validate_api_target(self, raw: object) -> Path:
        if raw is None:
            raw = str(self.paths.data_dir)
        if not isinstance(raw, str) or not raw.strip() or len(raw) > 4096 or "\x00" in raw:
            raise validation_error("`target` non valido.")
        if any(part == ".." for part in Path(raw).parts):
            raise validation_error("`target` non può contenere componenti `..`.")
        candidate = Path(raw).expanduser()
        if not candidate.is_absolute():
            raise validation_error("`target` deve essere un percorso assoluto.")
        try:
            resolved = candidate.resolve(strict=False)
        except (OSError, RuntimeError) as exc:
            raise validation_error("`target` non valido.") from exc
        if resolved == Path("/") or resolved == Path.home():
            raise AppError(
                "restore_failed",
                detail="Target del ripristino non consentito.",
                action="Indica una directory dedicata e vuota per il ripristino.",
            )
        store = self.backups_dir.resolve(strict=False)
        if resolved == store or resolved.is_relative_to(store):
            raise AppError(
                "restore_failed",
                detail="Il target del ripristino non può essere la directory dei backup.",
                action="Indica una directory dedicata e vuota per il ripristino.",
            )
        data_dir = self.paths.data_dir.resolve(strict=False)
        if resolved == data_dir or resolved.is_relative_to(data_dir):
            raise AppError(
                "restore_failed",
                detail=(
                    "Il ripristino sulla directory dati attiva non è consentito dall'API: "
                    "arresta il servizio e usa `myagentd restore` oppure indica un target dedicato."
                ),
                action="Indica una directory vuota (verrà popolata con DB e configurazione) e riavvia il backend su di essa.",
            )
        if candidate.is_symlink() or resolved.is_symlink():
            raise AppError(
                "restore_failed",
                detail="Il target del ripristino non può essere un symlink.",
            )
        if resolved.exists():
            if not resolved.is_dir():
                raise AppError("restore_failed", detail="Il target del ripristino non è una directory.")
            try:
                non_empty = any(resolved.iterdir())
            except OSError as exc:
                raise AppError(
                    "restore_failed", detail="Il target del ripristino non è accessibile."
                ) from exc
            if non_empty:
                raise AppError(
                    "restore_failed",
                    detail="Il target del ripristino non è vuoto.",
                    action="Usa una directory pulita (nessun file) per il ripristino.",
                )
        return resolved

    def _validate_cli_target(self, target: Path) -> Path:
        raw = str(target)
        if not raw.strip() or "\x00" in raw or len(raw) > 4096:
            raise BackupError("target non valido", code="restore_failed")
        if any(part == ".." for part in Path(raw).parts):
            raise BackupError("`target` non può contenere componenti `..`.", code="restore_failed")
        candidate = Path(raw).expanduser()
        if not candidate.is_absolute():
            candidate = Path.cwd() / candidate
        try:
            resolved = candidate.resolve(strict=False)
        except (OSError, RuntimeError) as exc:
            raise BackupError("target non valido", code="restore_failed") from exc
        if resolved == Path("/") or resolved == Path.home():
            raise BackupError("target del ripristino non consentito", code="restore_failed")
        store = self.backups_dir.resolve(strict=False)
        if resolved == store or resolved.is_relative_to(store):
            raise BackupError("il target non può essere la directory dei backup", code="restore_failed")
        if candidate.is_symlink() or resolved.is_symlink():
            raise BackupError("il target non può essere un symlink", code="restore_failed")
        if resolved.exists() and not resolved.is_dir():
            raise BackupError("il target non è una directory", code="restore_failed")
        return resolved

    def _resolve_source(self, source: str) -> tuple[Path, str | None, str | None]:
        """Risolve una sorgente CLI: file artefatto oppure backup_id nello store."""

        raw = source.strip()
        if not raw:
            raise BackupError("sorgente del ripristino mancante", code="restore_failed")
        candidate = Path(raw).expanduser()
        if candidate.exists():
            if not candidate.is_file():
                raise BackupError("la sorgente del ripristino non è un file", code="restore_failed")
            return candidate.resolve(), None, None
        if "/" in raw or raw.endswith(ARTIFACT_SUFFIX):
            raise BackupError("file di backup non trovato", code="restore_failed")
        if not _valid_id(raw):
            raise BackupError("backup_id non valido", code="restore_failed")
        meta = self._get_backup_for_restore(raw)
        if meta is None:
            raise BackupError("backup non trovato", code="restore_failed")
        if meta.get("status") != "completed":
            raise BackupError("il backup non è completo", code="restore_failed")
        artifact = self._artifact_path(raw)
        if not artifact.exists():
            raise BackupError("artefatto del backup mancante", code="restore_failed")
        sha = meta.get("sha256")
        return artifact, raw, sha if isinstance(sha, str) else None

    # =====================================================================
    # Richiesta ripristino (API) + job
    # =====================================================================
    def create_restore_request(
        self, session: Session, *, actor: AuthContext, backup_id: str, data: dict[str, Any]
    ) -> dict[str, Any]:
        if not _valid_id(backup_id):
            raise validation_error("`backup_id` non valido.")
        if data.get("confirm") is not True:
            raise validation_error("`confirm` deve essere true per confermare il ripristino.")
        meta = self._get_backup_for_restore(backup_id)
        if meta is None:
            raise not_found("Backup")
        if meta.get("status") != "completed":
            raise AppError(
                "restore_failed",
                detail="Il backup non è completo o non è disponibile per il ripristino.",
                action="Attendi il completamento del backup o creane uno nuovo.",
            )
        passphrase = data.get("passphrase")
        if passphrase is not None and not isinstance(passphrase, str):
            raise validation_error("`passphrase` deve essere una stringa o null.")
        if isinstance(passphrase, str) and passphrase:
            if len(passphrase) > MAX_PASSPHRASE_LENGTH:
                raise validation_error("`passphrase` troppo lunga (max 1024 caratteri).")
            self.redactor.register(passphrase)
        else:
            passphrase = None
        encrypted = bool(meta.get("encrypted"))
        if encrypted and passphrase is None:
            raise AppError(
                "restore_failed",
                detail="Passphrase richiesta per un backup cifrato.",
                action="Fornisci la passphrase write-only usata alla creazione del backup.",
            )
        verify_integrity = data.get("verify_integrity") is not False
        target = self._validate_api_target(data.get("target"))
        if self._active_restore_for_target(target) is not None:
            raise AppError(
                "restore_failed",
                detail="Un altro ripristino è già in corso per la directory target indicata.",
                action="Attendi il completamento del ripristino in corso o indica una directory target diversa.",
            )
        artifact = self._artifact_path(backup_id)
        if not artifact.exists():
            raise AppError(
                "restore_failed",
                detail="Artefatto del backup non trovato.",
                action="Ricrea il backup o verifica la directory dei backup.",
            )
        expected_sha = meta.get("sha256") if isinstance(meta.get("sha256"), str) else None
        try:
            precheck_artifact(
                artifact,
                backup_id=backup_id,
                passphrase=passphrase,
                verify_integrity=verify_integrity,
                expected_sha256=expected_sha,
                work_dir=self.backups_dir,
            )
        except BackupError as exc:
            self.log.warning("precheck del ripristino fallito", backup_id=backup_id, error=exc.code)
            raise AppError(
                "restore_failed",
                detail=self.redactor.redact_text(exc.message),
                action="Verifica il backup (integrità/passphrase) e riprova.",
            ) from exc
        restore_id = new_id("rst")
        now = iso_z(utc_now())
        job: dict[str, Any] = {
            "id": restore_id,
            "backup_id": backup_id,
            "status": "queued",
            "created_at": now,
            "started_at": None,
            "finished_at": None,
            "target": str(target),
            "integrity_verified": None,
            "error": None,
        }
        _write_json(self._restore_meta_path(restore_id), job)
        self._record_audit(
            session=session,
            actor=actor,
            action="backup.restore.requested",
            target_type="restore",
            target_id=restore_id,
            details={
                "backup_id": backup_id,
                "target": str(target),
                "verify_integrity": verify_integrity,
                "status": "queued",
            },
        )
        return self.restore_view(job)

    def launch_restore_job(
        self,
        restore_id: str,
        *,
        backup_id: str,
        passphrase: str | None,
        target: Path,
        verify_integrity: bool,
    ) -> None:
        meta_path = self._restore_meta_path(restore_id)
        thread = threading.Thread(
            target=self._restore_job,
            kwargs={
                "restore_id": restore_id,
                "backup_id": backup_id,
                "passphrase": passphrase,
                "target": target,
                "verify_integrity": verify_integrity,
            },
            name=f"myagentd-restore-{restore_id}",
            daemon=True,
        )
        self._register_thread(meta_path, restore_id, thread)
        thread.start()

    def _update_restore(self, restore_id: str, **fields: Any) -> dict[str, Any] | None:
        path = self._restore_meta_path(restore_id)
        with _STATE_LOCK:
            meta = _read_json(path)
            if meta is None:
                return None
            meta = {**meta, **fields}
            _write_json(path, meta)
            return meta

    def _reconcile_restore(self, path: Path, meta: dict[str, Any]) -> dict[str, Any]:
        """Marca `failed` un job di ripristino non terminale il cui worker non è vivo."""

        restore_id = str(meta.get("id", ""))
        if meta.get("status") in ("queued", "running") and not self._is_live(path, restore_id):
            meta = {
                **meta,
                "status": "failed",
                "finished_at": meta.get("finished_at") or iso_z(utc_now()),
                "error": self._safe_error("restore_failed", "Ripristino interrotto prima del completamento."),
            }
            if restore_id:
                _write_json(path, meta)
        return meta

    def _active_restore_for_target(self, target: Path) -> dict[str, Any] | None:
        """Cerca un ripristino in corso per lo stesso target; riconcilia gli stale."""

        if not self.restores_dir.is_dir():
            return None
        now = utc_now()
        for path in sorted(self.restores_dir.glob("*.json")):
            with _STATE_LOCK:
                meta = _read_json(path)
                if meta is None:
                    continue
                status = meta.get("status")
                if status not in ("queued", "running"):
                    continue
                job_id = str(meta.get("id", ""))
                job_target = meta.get("target")
                if not job_id or not isinstance(job_target, str):
                    continue
                try:
                    same_target = Path(job_target).resolve(strict=False) == target
                except (OSError, RuntimeError):
                    same_target = False
                if not same_target:
                    continue
                if self._is_live(path, job_id):
                    return meta
                if status == "queued":
                    try:
                        age = (now - _parse_iso(meta.get("created_at"))).total_seconds()
                    except (TypeError, ValueError):
                        age = 0.0
                    if age <= _RESTORE_QUEUE_GRACE_SECONDS:
                        return meta
                # Job rimasto non terminale senza worker vivo: non blocca il target
                # ma viene riconciliato a `failed` come farebbe `get_restore_job`.
                _write_json(
                    path,
                    {
                        **meta,
                        "status": "failed",
                        "finished_at": meta.get("finished_at") or iso_z(now),
                        "error": self._safe_error(
                            "restore_failed", "Ripristino interrotto prima del completamento."
                        ),
                    },
                )
        return None

    def _fail_restore(
        self, restore_id: str, backup_id: str, message: str, *, actor_id: str | None = None
    ) -> None:
        safe_message = self.redactor.redact_text(message)
        self._update_restore(
            restore_id,
            status="failed",
            finished_at=iso_z(utc_now()),
            error=self._safe_error("restore_failed", safe_message),
        )
        self._record_audit(
            action="backup.restore.failed",
            target_type="restore",
            target_id=restore_id,
            details={"backup_id": backup_id, "error": "restore_failed"},
            actor_id=actor_id,
        )
        self.log.warning("ripristino fallito", restore_id=restore_id, backup_id=backup_id)

    def _restore_job(
        self,
        *,
        restore_id: str,
        backup_id: str,
        passphrase: str | None,
        target: Path,
        verify_integrity: bool,
    ) -> None:
        meta_path = self._restore_meta_path(restore_id)
        try:
            self._update_restore(
                restore_id,
                status="running",
                started_at=iso_z(utc_now()),
                error=None,
                integrity_verified=True if verify_integrity else None,
            )
            meta = self._get_backup_for_restore(backup_id)
            if meta is None or meta.get("status") != "completed":
                raise BackupError("backup non più disponibile", code="restore_failed")
            artifact = self._artifact_path(backup_id)
            expected_sha = meta.get("sha256") if isinstance(meta.get("sha256"), str) else None
            report = restore_from_artifact(
                artifact,
                target=target,
                backup_id=backup_id,
                passphrase=passphrase,
                verify_integrity=verify_integrity,
                expected_sha256=expected_sha,
                overwrite=False,
            )
            self._update_restore(
                restore_id,
                status="completed",
                finished_at=iso_z(utc_now()),
                integrity_verified=bool(report["integrity_verified"]),
                error=None,
            )
            self._record_audit(
                action="backup.restore.completed",
                target_type="restore",
                target_id=restore_id,
                details={
                    "backup_id": backup_id,
                    "target": str(target),
                    "status": "completed",
                    "integrity_verified": bool(report["integrity_verified"]),
                    "files": int(report["files"]),
                },
                actor_id="restore-worker",
            )
            self.log.info(
                "ripristino completato",
                restore_id=restore_id,
                backup_id=backup_id,
                files=int(report["files"]),
                integrity_verified=bool(report["integrity_verified"]),
            )
        except BackupError as exc:
            self._fail_restore(restore_id, backup_id, exc.message, actor_id="restore-worker")
        except Exception:
            self._fail_restore(
                restore_id,
                backup_id,
                "Errore interno durante il ripristino.",
                actor_id="restore-worker",
            )
        finally:
            self._unregister_thread(meta_path, restore_id)

    def get_restore_job(self, restore_id: str) -> dict[str, Any]:
        if not _valid_id(restore_id):
            raise validation_error("`restore_id` non valido.")
        path = self._restore_meta_path(restore_id)
        with _STATE_LOCK:
            meta = _read_json(path)
            if meta is None:
                raise not_found("Job di ripristino")
            meta = self._reconcile_restore(path, meta)
        return self.restore_view(meta)

    # =====================================================================
    # Operazioni sincrone per CLI
    # =====================================================================
    def run_backup_sync(
        self,
        *,
        include_secrets: bool,
        passphrase: str | None,
        label: str | None,
        output_dir: Path | None = None,
    ) -> dict[str, Any]:
        clean_passphrase, clean_label = self._normalize_backup_request(
            include_secrets=include_secrets, passphrase=passphrase, label=label
        )
        self._ensure_store()
        backup_id = new_id("bkp")
        meta = self._new_backup_meta(
            backup_id, include_secrets=include_secrets, label=clean_label, status="running"
        )
        meta["started_at"] = iso_z(utc_now())
        _write_json(self._backup_meta_path(backup_id), meta)
        self._record_audit(
            action="backup.created",
            target_type="backup",
            target_id=backup_id,
            details={"include_secrets": include_secrets, "encrypted": include_secrets, "label": clean_label},
            actor_id="cli",
        )
        try:
            result = self._perform_backup(
                backup_id, include_secrets=include_secrets, passphrase=clean_passphrase
            )
        except BackupError as exc:
            self._fail_backup(backup_id, exc.message, code=exc.code, actor_id="cli")
            raise
        except Exception as exc:
            self._fail_backup(
                backup_id, "Errore interno durante il backup.", code="backup_failed", actor_id="cli"
            )
            raise BackupError("backup non riuscito") from exc
        completed = self._update_backup(
            backup_id,
            status="completed",
            finished_at=iso_z(utc_now()),
            size_bytes=result.size_bytes,
            sha256=result.sha256,
            error=None,
        )
        self._record_audit(
            action="backup.completed",
            target_type="backup",
            target_id=backup_id,
            details={
                "status": "completed",
                "size_bytes": result.size_bytes,
                "include_secrets": include_secrets,
                "files": len(result.manifest.get("members", [])),
            },
            actor_id="cli",
        )
        artifact = self._artifact_path(backup_id)
        export_path: str | None = None
        if output_dir is not None:
            export_path = str(self.export_artifact(backup_id, output_dir))
        self.log.info(
            "backup completato",
            backup_id=backup_id,
            size_bytes=result.size_bytes,
            include_secrets=include_secrets,
        )
        view = self.backup_view(completed or {})
        report: dict[str, Any] = {
            **view,
            "artifact_path": str(artifact),
            "label": clean_label,
        }
        if export_path is not None:
            report["export_path"] = export_path
        return report

    def export_artifact(self, backup_id: str, output_dir: Path) -> Path:
        if not _valid_id(backup_id):
            raise BackupError("backup_id non valido")
        source = self._artifact_path(backup_id)
        if not source.is_file():
            raise BackupError("artefatto del backup non trovato")
        out = Path(output_dir).expanduser()
        if out.exists() and (out.is_symlink() or not out.is_dir()):
            raise BackupError("directory di output non valida")
        try:
            out.mkdir(parents=True, exist_ok=True)
            out.chmod(0o700)
        except OSError as exc:
            raise BackupError("directory di output non utilizzabile") from exc
        dest = out / source.name
        if dest.resolve() == source.resolve():
            return dest
        tmp = out / f".{source.name}.tmp-{os.getpid()}"
        try:
            shutil.copyfile(source, tmp)
            with contextlib.suppress(OSError):
                tmp.chmod(0o600)
            os.replace(tmp, dest)
            with contextlib.suppress(OSError):
                dest.chmod(0o600)
        except OSError as exc:
            raise BackupError("copia dell'artefatto nella directory di output non riuscita") from exc
        finally:
            if tmp.exists():
                with contextlib.suppress(OSError):
                    tmp.unlink()
        return dest

    def run_restore_sync(
        self,
        *,
        source: str,
        target: Path,
        passphrase: str | None,
        verify_integrity: bool,
        overwrite: bool,
    ) -> dict[str, Any]:
        clean_passphrase: str | None = None
        if passphrase is not None and passphrase:
            if len(passphrase) > MAX_PASSPHRASE_LENGTH:
                raise BackupError("`passphrase` troppo lunga (max 1024 caratteri).")
            clean_passphrase = passphrase
            self.redactor.register(clean_passphrase)
        artifact, backup_id, expected_sha = self._resolve_source(source)
        if backup_id is None:
            # Se il file è un artefatto presente nello store, usa l'hash registrato.
            meta = self._read_backup_meta(artifact.stem) if artifact.suffix == ARTIFACT_SUFFIX else None
            if meta is not None and isinstance(meta.get("sha256"), str):
                expected_sha = meta["sha256"]
        target_path = self._validate_cli_target(target)
        if target_path.exists():
            try:
                non_empty = any(target_path.iterdir())
            except OSError as exc:
                raise BackupError("target del ripristino non accessibile", code="restore_failed") from exc
        else:
            non_empty = False
        if non_empty and not overwrite:
            raise BackupError(
                "target del ripristino non vuoto (usa --force per sovrascrivere i file del backup)",
                code="restore_failed",
            )
        report = restore_from_artifact(
            artifact,
            target=target_path,
            backup_id=backup_id,
            passphrase=clean_passphrase,
            verify_integrity=verify_integrity,
            expected_sha256=expected_sha,
            overwrite=overwrite,
        )
        restored_db = target_path / str(report["db_name"])
        self._audit_restored(
            restored_db,
            backup_id=backup_id or str(report.get("backup_id")),
            target=target_path,
            verify_integrity=verify_integrity,
            files=int(report["files"]),
        )
        self.log.info(
            "ripristino completato",
            backup_id=backup_id or str(report.get("backup_id")),
            files=int(report["files"]),
            integrity_verified=bool(verify_integrity),
        )
        return {
            "status": "completed",
            "backup_id": backup_id or report.get("backup_id"),
            "artifact": str(artifact),
            "target": str(target_path),
            "db_name": report["db_name"],
            "files": report["files"],
            "config_files": report["config_files"],
            "secrets_included": report["secrets_included"],
            "integrity_verified": report["integrity_verified"],
        }

    def _audit_restored(
        self,
        db_path: Path,
        *,
        backup_id: str,
        target: Path,
        verify_integrity: bool,
        files: int,
    ) -> None:
        """Scrive l'audit del ripristino nel DB ripristinato (CLI headless)."""

        if not db_path.is_file():
            return
        restored_db: Database | None = None
        try:
            restored_db = Database(
                db_path,
                busy_timeout_ms=self.settings.db_busy_timeout_ms,
                synchronous=self.settings.db_synchronous,
            )
            with restored_db.session() as session:
                WorkspaceRepository(session).get_or_create_local()
                AuditRepository(session).append(
                    workspace_id=LOCAL_WORKSPACE_ID,
                    actor_type="cli",
                    actor_id="local",
                    action="backup.restore.completed",
                    target_type="backup",
                    target_id=backup_id,
                    details=self.redactor.redact(
                        {
                            "target": str(target),
                            "integrity_verified": verify_integrity,
                            "files": files,
                            "status": "completed",
                        }
                    ),
                )
        except Exception:
            self.log.warning("audit del ripristino non scritto", backup_id=backup_id)
        finally:
            if restored_db is not None:
                restored_db.dispose()


__all__ = ["BACKUP_STATUSES", "RESTORE_STATUSES", "BackupService"]
