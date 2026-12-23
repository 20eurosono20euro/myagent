"""Esecuzione programmatica delle migrazioni Alembic (B-02, SVC-06).

`upgrade_to_head` è idempotente: se lo schema è già alla revisione head non
cambia nulla. `current_revision`/`head_revision` servono a `doctor`, `/status`
e ai test di migrazione.

Backup automatico pre-migrazione (SVC-06)
-----------------------------------------
Prima di applicare un upgrade, se il database esiste già e la sua revisione
Alembic non è quella head, `upgrade_to_head` crea un backup consistente del DB:

- snapshot SQLite online (API `sqlite3.Connection.backup`, sicuro anche con
  WAL attivo) in `<data_dir>/backups/pre-migrations/` (directory `0700`);
- file `<from>_to_<head>_<UTC>.sqlite3` (`0600`, UTC `YYYYMMDDTHHMMSSffffffZ`)
  con il contenuto **completo** del DB com'era prima dell'upgrade;
- manifest JSON affiancato `<stesso-nome>.manifest.json` (`0600`) con
  `from_revision`, `to_revision`, `timestamp`, `sha256` del backup,
  `size_bytes`, `db_file` (nome del file di backup), `source_db` (nome del DB
  sorgente) e `tool_version`; nessun segreto è aggiunto al manifest (il backup
  del DB, invece, contiene i dati applicativi, comprese le tabelle dei segreti:
  va protetto con i permessi `0600` come il DB);
- vengono conservati gli ultimi 5 backup pre-migrazione; i più vecchi vengono
  rimossi insieme al proprio manifest. Vengono rimossi **solo** file con il
  formato qui sopra: altri file nella directory (inclusi backup `.myagentbackup`
  e file estranei) non vengono mai toccati.

Il backup viene saltato se: il DB è nuovo (inesistente, vuoto o senza
`alembic_version`), se è già alla revisione head, oppure se il backup è
disabilitato. Il backup è **fail-safe**: se non può essere creato, la migrazione
non parte e viene sollevato `MigrationBackupError` (sottoclasse di
`RuntimeError`, messaggio chiaro senza segreti) così l'avvio del container
fallisce in modo esplicito invece di aggiornare lo schema senza copia di
sicurezza.

Variabile d'ambiente ``MYAGENTD_MIGRATION_BACKUP``: default abilitato; i valori
`0`, `false`, `no`, `off` (case-insensitive) disabilitano il backup automatico
(escape hatch operativo: la migrazione procede senza copia). Qualsiasi altro
valore lascia il backup abilitato.

Ripristino manuale
------------------
1. Fermare il daemon (``myagentd stop`` oppure
   ``systemctl --user stop myagentd.service``): nessun processo deve avere il
   DB o i sidecar WAL aperti.
2. Sostituire il DB con il file di backup, ad esempio::

       cp ~/.local/share/myagentd/backups/pre-migrations/<backup>.sqlite3 \\
          ~/.local/share/myagentd/myagentd.sqlite3
       chmod 600 ~/.local/share/myagentd/myagentd.sqlite3
       rm -f ~/.local/share/myagentd/myagentd.sqlite3-wal \\
             ~/.local/share/myagentd/myagentd.sqlite3-shm

   I file `-wal`/`-shm` del DB corrente vanno rimossi: appartengono allo stato
   successivo al backup e SQLite li rigenera al prossimo avvio.
3. Riavviare il daemon: il DB ripristinato è alla revisione precedente e
   viene migrato di nuovo (con un nuovo backup pre-migrazione).

In alternativa, a daemon fermo, `restore_pre_migration_backup(backup_path,
db_path)` verifica il manifest (`sha256`) e `PRAGMA integrity_check` del backup,
poi copia il file in modo atomico su `db_path` (`0600`) e rimuove `-wal`/`-shm`.
Il ripristino non cancella i backup pre-migrazione già presenti.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import shutil
import sqlite3
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine

from myagentd.backup.archive import BackupError, snapshot_sqlite
from myagentd.core.paths import ensure_private_file
from myagentd.core.version import VERSION
from myagentd.db.engine import sqlite_url

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"

MIGRATION_BACKUP_ENV = "MYAGENTD_MIGRATION_BACKUP"
MIGRATION_BACKUP_KEEP = 5
PRE_MIGRATION_BACKUP_DIRNAME = "pre-migrations"
MANIFEST_SUFFIX = ".manifest.json"
BACKUP_SUFFIX = ".sqlite3"

# `_` non è ammesso nelle revisioni Alembic (esadecimali/identificatori), quindi
# il separatore rende il nome non ambiguo: `<from>_to_<to>_<timestamp>.sqlite3`.
_BACKUP_NAME_RE = re.compile(
    r"^(?P<from>[A-Za-z0-9]+)_to_(?P<to>[A-Za-z0-9]+)_(?P<timestamp>\d{8}T\d{12}Z)\.sqlite3$"
)
_DISABLED_VALUES = frozenset({"0", "false", "no", "off"})
_CHUNK = 1024 * 1024


class MigrationBackupError(RuntimeError):
    """Backup/ripristino pre-migrazione fallito: la migrazione non è stata eseguita."""

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


def _prepare_db_path(db_path: Path) -> Path:
    """Crea la directory del DB (0700) prima che Alembic apra SQLite."""

    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(OSError):
        path.parent.chmod(0o700)
    return path


def build_alembic_config(db_path: Path) -> Config:
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    config.set_main_option("sqlalchemy.url", sqlite_url(Path(db_path)))
    config.set_main_option("prepend_sys_path", ".")
    config.set_main_option("path_separator", "os")
    return config


def pre_migration_backup_dir(db_path: Path) -> Path:
    """Directory `<data_dir>/backups/pre-migrations` (data_dir = directory del DB)."""

    return Path(db_path).parent / "backups" / PRE_MIGRATION_BACKUP_DIRNAME


def _migration_backup_enabled() -> bool:
    raw = os.environ.get(MIGRATION_BACKUP_ENV)
    if raw is None:
        return True
    return raw.strip().lower() not in _DISABLED_VALUES


def _safe_revision(revision: str) -> str:
    """Rende una revisione sicura per il nome file (solo `[A-Za-z0-9_]`)."""

    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", revision).strip("_")
    return cleaned or "unknown"


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(_CHUNK)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _manifest_path_for(backup_path: Path) -> Path:
    name = backup_path.name
    if name.endswith(BACKUP_SUFFIX):
        name = name[: -len(BACKUP_SUFFIX)]
    return backup_path.with_name(name + MANIFEST_SUFFIX)


def _write_private_json(path: Path, payload: dict[str, Any]) -> None:
    """Scrive un JSON `0600` in modo atomico (temp nella stessa directory)."""

    data = (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8")
    tmp_path = path.with_name(f".{path.name}.tmp")
    fd = os.open(tmp_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.chmod(tmp_path, 0o600)
        os.replace(tmp_path, path)
    except BaseException:
        with contextlib.suppress(OSError):
            tmp_path.unlink()
        raise


def _next_backup_path(backup_dir: Path, from_revision: str, to_revision: str) -> tuple[Path, str, datetime]:
    """Sceglie un nome `<from>_to_<head>_<UTC>` non ancora esistente."""

    prefix = f"{_safe_revision(from_revision)}_to_{_safe_revision(to_revision)}_"
    for _ in range(100):
        now = datetime.now(UTC)
        timestamp = now.strftime("%Y%m%dT%H%M%S%fZ")
        candidate = backup_dir / f"{prefix}{timestamp}{BACKUP_SUFFIX}"
        if not candidate.exists() and not _manifest_path_for(candidate).exists():
            return candidate, timestamp, now
        time.sleep(0.001)
    raise MigrationBackupError(
        f"backup pre-migrazione non creato: impossibile generare un nome univoco in {backup_dir}"
    )


def _prune_pre_migration_backups(backup_dir: Path, keep: int = MIGRATION_BACKUP_KEEP) -> list[Path]:
    """Rimuove i backup pre-migrazione oltre i più recenti `keep` (solo formato noto)."""

    try:
        entries = list(backup_dir.iterdir())
    except OSError:
        return []
    matched: list[tuple[str, Path]] = []
    for entry in entries:
        name_match = _BACKUP_NAME_RE.match(entry.name)
        if name_match is None:
            continue
        # Mai seguire symlink o toccare file non regolari.
        if entry.is_symlink() or not entry.is_file():
            continue
        matched.append((name_match.group("timestamp"), entry))
    matched.sort(key=lambda item: (item[0], item[1].name))
    if keep < 0:
        keep = 0
    old = matched[: max(len(matched) - keep, 0)]
    removed: list[Path] = []
    for _, backup_path in old:
        manifest_path = _manifest_path_for(backup_path)
        for candidate in (backup_path, manifest_path):
            if candidate.is_symlink() or not candidate.is_file():
                continue
            try:
                candidate.unlink()
            except OSError:
                continue
            removed.append(candidate)
    return removed


def _create_pre_migration_backup(db_path: Path, from_revision: str, to_revision: str) -> Path:
    """Crea snapshot + manifest in `<data_dir>/backups/pre-migrations`; fail-safe."""

    source = Path(db_path)
    backup_dir = pre_migration_backup_dir(source)
    try:
        backup_dir.mkdir(parents=True, exist_ok=True)
        if backup_dir.is_symlink() or not backup_dir.is_dir():
            raise NotADirectoryError(f"non e una directory: {backup_dir}")
        # Una directory esistente ma non scrivibile (es. 0500) è un errore
        # esplicito: non va "aggiustata" silenziosamente con chmod.
        if not os.access(backup_dir, os.W_OK | os.X_OK):
            raise PermissionError(f"directory non scrivibile: {backup_dir}")
        backup_dir.chmod(0o700)
    except OSError as exc:
        raise MigrationBackupError(
            f"backup pre-migrazione non creato: directory {backup_dir} non utilizzabile ({exc}). "
            "Migrazione interrotta prima di modificare lo schema; verificare permessi/spazio "
            f"oppure impostare {MIGRATION_BACKUP_ENV}=0 per procedere consapevolmente senza backup."
        ) from exc

    backup_path, timestamp, now = _next_backup_path(backup_dir, from_revision, to_revision)
    tmp_backup = backup_dir / f".{backup_path.name}.tmp"
    try:
        # API di backup SQLite (WAL-safe); il file temporaneo evita che un
        # backup parziale compaia con il nome finale.
        snapshot_sqlite(source, tmp_backup, include_secrets=True)
        sha256 = _sha256_file(tmp_backup)
        size_bytes = tmp_backup.stat().st_size
        os.chmod(tmp_backup, 0o600)
        os.replace(tmp_backup, backup_path)
        manifest = {
            "schema_version": 1,
            "kind": "pre-migration",
            "from_revision": from_revision,
            "to_revision": to_revision,
            "timestamp": timestamp,
            "created_at": now.isoformat(),
            "sha256": sha256,
            "size_bytes": size_bytes,
            "db_file": backup_path.name,
            "source_db": source.name,
            "tool_version": VERSION,
        }
        _write_private_json(_manifest_path_for(backup_path), manifest)
    except MigrationBackupError:
        with contextlib.suppress(OSError):
            tmp_backup.unlink()
        raise
    except (BackupError, OSError, sqlite3.Error) as exc:
        with contextlib.suppress(OSError):
            tmp_backup.unlink()
        with contextlib.suppress(OSError):
            backup_path.unlink()
        with contextlib.suppress(OSError):
            _manifest_path_for(backup_path).unlink()
        raise MigrationBackupError(
            f"backup pre-migrazione non creato per {source.name}: {exc}. "
            "Migrazione interrotta prima di modificare lo schema; verificare permessi/spazio "
            f"oppure impostare {MIGRATION_BACKUP_ENV}=0 per procedere consapevolmente senza backup."
        ) from exc

    # La retention non deve mai impedire la migrazione: errori qui sono ignorati.
    with contextlib.suppress(OSError):
        _prune_pre_migration_backups(backup_dir)
    return backup_path


def backup_before_migration(db_path: Path) -> Path | None:
    """Crea il backup pre-migrazione se il DB esiste ed è a una revisione precedente.

    Ritorna il path del backup creato, oppure `None` se il backup è stato
    saltato (DB nuovo, già a head, o `MYAGENTD_MIGRATION_BACKUP` disabilitato).
    Solleva `MigrationBackupError` se il backup è dovuto ma non riesce.
    """

    if not _migration_backup_enabled():
        return None
    path = Path(db_path)
    try:
        if not path.exists():
            return None
    except OSError as exc:
        raise MigrationBackupError(
            f"backup pre-migrazione non creato: database {path} non accessibile ({exc}). "
            "Migrazione interrotta prima di modificare lo schema."
        ) from exc
    try:
        from_revision = current_revision(path)
    except Exception as exc:
        raise MigrationBackupError(
            f"backup pre-migrazione non creato: impossibile leggere la revisione di {path.name} "
            f"({type(exc).__name__}). Migrazione interrotta prima di modificare lo schema."
        ) from exc
    if from_revision is None:
        # DB nuovo/vuoto o senza alembic_version: nessuno schema da proteggere.
        return None
    to_revision = head_revision()
    if to_revision is None or from_revision == to_revision:
        return None
    return _create_pre_migration_backup(path, from_revision, to_revision)


def upgrade_to_head(db_path: Path, revision: str = "head") -> None:
    """Applica tutte le migrazioni fino a `revision` (default head).

    Con DB esistente a revisione diversa da head crea prima il backup
    pre-migrazione (SVC-06); se il backup fallisce la migrazione non parte.
    """

    path = _prepare_db_path(db_path)
    backup_before_migration(path)
    command.upgrade(build_alembic_config(path), revision)
    ensure_private_file(path)


def downgrade_to(db_path: Path, revision: str) -> None:
    path = _prepare_db_path(db_path)
    command.downgrade(build_alembic_config(path), revision)
    ensure_private_file(path)


def current_revision(db_path: Path) -> str | None:
    path = Path(db_path)
    if not path.exists():
        return None
    engine = create_engine(sqlite_url(path))
    try:
        with engine.connect() as connection:
            return MigrationContext.configure(connection).get_current_revision()
    finally:
        engine.dispose()


def head_revision() -> str | None:
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    config.set_main_option("path_separator", "os")
    return ScriptDirectory.from_config(config).get_current_head()


def _read_manifest(manifest_path: Path) -> dict[str, Any]:
    try:
        raw = manifest_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise MigrationBackupError(
            f"manifest del backup pre-migrazione non leggibile: {manifest_path.name}"
        ) from exc
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise MigrationBackupError(
            f"manifest del backup pre-migrazione non valido: {manifest_path.name}"
        ) from exc
    if not isinstance(payload, dict):
        raise MigrationBackupError(f"manifest del backup pre-migrazione non valido: {manifest_path.name}")
    return payload


def _verify_sqlite_integrity(path: Path) -> None:
    connection: sqlite3.Connection | None = None
    try:
        connection = sqlite3.connect(str(path), timeout=5.0)
        result = connection.execute("PRAGMA integrity_check").fetchone()
    except sqlite3.Error as exc:
        raise MigrationBackupError(f"backup pre-migrazione non leggibile come SQLite: {path.name}") from exc
    finally:
        if connection is not None:
            connection.close()
    if not result or result[0] != "ok":
        raise MigrationBackupError(f"backup pre-migrazione corrotto (integrity_check fallito): {path.name}")


def restore_pre_migration_backup(path: Path, target_db: Path) -> Path:
    """Ripristina un backup pre-migrazione su `target_db` (daemon fermo).

    Verifica il manifest affiancato (`sha256`, se presente) e
    `PRAGMA integrity_check` sul backup, poi sostituisce atomicamente
    `target_db` (copia temporanea + `os.replace`, `0600`) e rimuove i sidecar
    `-wal`/`-shm` del target. Solleva `MigrationBackupError` senza modificare il
    target se il backup non è valido. Ritorna il path del DB ripristinato.
    """

    source = Path(path)
    target = Path(target_db)
    if source.is_symlink() or not source.is_file():
        raise MigrationBackupError(f"backup pre-migrazione non trovato: {source.name}")
    if target.exists() and source.resolve() == target.resolve():
        raise MigrationBackupError("il backup di origine e il database di destinazione coincidono")

    manifest_path = _manifest_path_for(source)
    if manifest_path.exists():
        manifest = _read_manifest(manifest_path)
        expected_sha = manifest.get("sha256")
        if not isinstance(expected_sha, str) or not expected_sha:
            raise MigrationBackupError(
                f"manifest del backup pre-migrazione senza sha256: {manifest_path.name}"
            )
        try:
            actual_sha = _sha256_file(source)
        except OSError as exc:
            raise MigrationBackupError(f"backup pre-migrazione non leggibile: {source.name}") from exc
        if actual_sha != expected_sha:
            raise MigrationBackupError(
                f"backup pre-migrazione non integro: sha256 diverso dal manifest ({source.name})"
            )
    _verify_sqlite_integrity(source)

    created_parent = not target.parent.exists()
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        if created_parent:
            target.parent.chmod(0o700)
    except OSError as exc:
        raise MigrationBackupError(
            f"ripristino non possibile: directory {target.parent} non utilizzabile ({exc})"
        ) from exc

    tmp_name: str | None = None
    try:
        fd, tmp_name = tempfile.mkstemp(
            prefix=f".{target.name}.", suffix=".restore.tmp", dir=str(target.parent)
        )
        with os.fdopen(fd, "wb") as handle:
            with source.open("rb") as src:
                shutil.copyfileobj(src, handle, _CHUNK)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(tmp_name, 0o600)
        os.replace(tmp_name, target)
        tmp_name = None
    except OSError as exc:
        raise MigrationBackupError(
            f"ripristino non riuscito: copia di {source.name} su {target.name} fallita ({exc})"
        ) from exc
    finally:
        if tmp_name is not None:
            with contextlib.suppress(OSError):
                os.unlink(tmp_name)
    for sidecar in (Path(f"{target}-wal"), Path(f"{target}-shm")):
        with contextlib.suppress(OSError):
            sidecar.unlink()
    ensure_private_file(target)
    return target


__all__ = [
    "MANIFEST_SUFFIX",
    "MIGRATIONS_DIR",
    "MIGRATION_BACKUP_ENV",
    "MIGRATION_BACKUP_KEEP",
    "MigrationBackupError",
    "backup_before_migration",
    "build_alembic_config",
    "current_revision",
    "downgrade_to",
    "head_revision",
    "pre_migration_backup_dir",
    "restore_pre_migration_backup",
    "upgrade_to_head",
]
