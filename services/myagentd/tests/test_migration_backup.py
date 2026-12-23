"""Backup automatico pre-migrazione (SVC-06).

Copre: snapshot consistente prima di un upgrade (DB a revisione precedente)
con file `.sqlite3` 0600 + manifest JSON 0600 (sha256, da/to, timestamp,
versione tool), directory 0700, dati pre-upgrade conservati nel backup e DB
migrato a head; skip per DB nuovo/vuoto/senza alembic_version e per DB già a
head; escape hatch `MYAGENTD_MIGRATION_BACKUP`; fail-safe se il backup non è
creabile (migrazione rifiutata, revisione invariata, errore chiaro, anche via
`build_container`); retention ultimi 5 senza toccare file estranei; snapshot
WAL-safe con connessione aperta; ripristino del backup su un target pulito con
verifica manifest/integrità e rifiuto di backup manomessi/corrotti.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sqlite3
import stat
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from alembic import command as alembic_command
from alembic.script import ScriptDirectory
from myagentd.core.container import build_container
from myagentd.core.version import VERSION
from myagentd.db.migrate import (
    MANIFEST_SUFFIX,
    MIGRATION_BACKUP_ENV,
    MIGRATION_BACKUP_KEEP,
    MigrationBackupError,
    build_alembic_config,
    current_revision,
    head_revision,
    pre_migration_backup_dir,
    restore_pre_migration_backup,
    upgrade_to_head,
)

from conftest import make_settings

BACKUP_NAME_RE = re.compile(r"^([0-9a-f]+)_to_([0-9a-f]+)_(\d{8}T\d{12}Z)\.sqlite3$")
EXPECTED_MANIFEST_KEYS = {
    "schema_version",
    "kind",
    "from_revision",
    "to_revision",
    "timestamp",
    "created_at",
    "sha256",
    "size_bytes",
    "db_file",
    "source_db",
    "tool_version",
}


# --------------------------------------------------------------------- helper
def _previous_revision() -> str:
    head = head_revision()
    assert head is not None
    script = ScriptDirectory.from_config(build_alembic_config(Path("unused.sqlite3")))
    down = script.get_revision(head).down_revision
    assert isinstance(down, str), "la catena delle migrazioni deve essere lineare per i test"
    return down


def _insert_workspace(db_path: Path, name: str) -> None:
    con = sqlite3.connect(db_path)
    try:
        con.execute(
            "INSERT INTO workspaces (id, name, created_at, updated_at) VALUES (?, ?, ?, ?)",
            (f"ws_{name}", name, "2026-01-01 00:00:00", "2026-01-01 00:00:00"),
        )
        con.commit()
    finally:
        con.close()


def _make_db_at_previous_revision(db_path: Path, workspace: str = "pre-upgrade") -> str:
    """Crea il DB con Alembic alla revisione immediatamente precedente a head."""

    prev = _previous_revision()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    alembic_command.upgrade(build_alembic_config(db_path), prev)
    _insert_workspace(db_path, workspace)
    return prev


def _backups(db_path: Path) -> list[Path]:
    directory = pre_migration_backup_dir(db_path)
    if not directory.exists():
        return []
    return sorted(p for p in directory.iterdir() if p.is_file() and BACKUP_NAME_RE.match(p.name) is not None)


def _manifest_for(backup: Path) -> Path:
    return backup.with_name(backup.name.removesuffix(".sqlite3") + MANIFEST_SUFFIX)


def _read_manifest(backup: Path) -> dict[str, object]:
    payload: dict[str, object] = json.loads(_manifest_for(backup).read_text(encoding="utf-8"))
    return payload


def _rows(db_path: Path, query: str) -> list[tuple[object, ...]]:
    con = sqlite3.connect(db_path)
    try:
        return con.execute(query).fetchall()
    finally:
        con.close()


def _integrity(db_path: Path) -> str:
    con = sqlite3.connect(db_path)
    try:
        result = con.execute("PRAGMA integrity_check").fetchone()
        return str(result[0]) if result else ""
    finally:
        con.close()


def _workspace_names(db_path: Path) -> list[str]:
    return [str(row[0]) for row in _rows(db_path, "SELECT name FROM workspaces ORDER BY name")]


# ------------------------------------------------------- upgrade con backup
def test_older_revision_creates_backup_and_migrates(tmp_path: Path) -> None:
    db_path = tmp_path / "data" / "myagentd.sqlite3"
    prev = _make_db_at_previous_revision(db_path, "pre-upgrade")
    head = head_revision()
    assert head is not None

    before = datetime.now(UTC)
    upgrade_to_head(db_path)
    after = datetime.now(UTC)

    # Migrazione completata e dati conservati.
    assert current_revision(db_path) == head
    assert _workspace_names(db_path) == ["pre-upgrade"]
    assert _integrity(db_path) == "ok"

    backup_dir = pre_migration_backup_dir(db_path)
    assert backup_dir.is_dir()
    assert stat.S_IMODE(backup_dir.stat().st_mode) == 0o700

    backups = _backups(db_path)
    assert len(backups) == 1
    backup = backups[0]
    assert stat.S_IMODE(backup.stat().st_mode) == 0o600
    manifest_path = _manifest_for(backup)
    assert manifest_path.is_file()
    assert stat.S_IMODE(manifest_path.stat().st_mode) == 0o600

    # Nome `<from>_to_<head>_<UTC>.sqlite3` e manifest completo, senza segreti.
    match = BACKUP_NAME_RE.match(backup.name)
    assert match is not None
    assert (match.group(1), match.group(2)) == (prev, head)
    manifest = _read_manifest(backup)
    assert set(manifest) == EXPECTED_MANIFEST_KEYS
    assert manifest["schema_version"] == 1
    assert manifest["kind"] == "pre-migration"
    assert manifest["from_revision"] == prev
    assert manifest["to_revision"] == head
    assert manifest["db_file"] == backup.name
    assert manifest["source_db"] == db_path.name
    assert manifest["tool_version"] == VERSION
    assert manifest["size_bytes"] == backup.stat().st_size
    assert manifest["sha256"] == hashlib.sha256(backup.read_bytes()).hexdigest()
    assert backup.name == f"{prev}_to_{head}_{manifest['timestamp']}.sqlite3"

    stamp = datetime.strptime(str(manifest["timestamp"]), "%Y%m%dT%H%M%S%fZ").replace(tzinfo=UTC)
    assert before - timedelta(seconds=1) <= stamp <= after + timedelta(seconds=1)
    created_at = datetime.fromisoformat(str(manifest["created_at"]))
    assert abs((created_at - stamp).total_seconds()) < 1

    # Il backup è un DB SQLite valido alla revisione precedente con i dati vecchi.
    assert _integrity(backup) == "ok"
    assert _rows(backup, "SELECT version_num FROM alembic_version") == [(prev,)]
    assert _workspace_names(backup) == ["pre-upgrade"]
    # Nessun file temporaneo residuo.
    leftovers = [p.name for p in backup_dir.iterdir() if p.name.endswith(".tmp")]
    assert leftovers == []


def test_already_at_head_skips_backup(tmp_path: Path) -> None:
    db_path = tmp_path / "data" / "myagentd.sqlite3"
    upgrade_to_head(db_path)  # DB nuovo: nessun backup
    assert _backups(db_path) == []
    assert current_revision(db_path) == head_revision()

    _insert_workspace(db_path, "at-head")
    upgrade_to_head(db_path)  # già a head: nessun backup
    assert _backups(db_path) == []
    assert _workspace_names(db_path) == ["at-head"]


def test_fresh_missing_db_skips_backup(tmp_path: Path) -> None:
    db_path = tmp_path / "data" / "myagentd.sqlite3"
    assert not db_path.exists()
    upgrade_to_head(db_path)
    assert current_revision(db_path) == head_revision()
    assert not pre_migration_backup_dir(db_path).exists()


def test_empty_db_file_skips_backup(tmp_path: Path) -> None:
    db_path = tmp_path / "data" / "myagentd.sqlite3"
    db_path.parent.mkdir(parents=True)
    db_path.touch()
    upgrade_to_head(db_path)
    assert current_revision(db_path) == head_revision()
    assert _backups(db_path) == []


def test_db_without_alembic_version_skips_backup(tmp_path: Path) -> None:
    db_path = tmp_path / "data" / "myagentd.sqlite3"
    db_path.parent.mkdir(parents=True)
    con = sqlite3.connect(db_path)
    try:
        con.execute("CREATE TABLE legacy_notes (id INTEGER PRIMARY KEY, body TEXT)")
        con.execute("INSERT INTO legacy_notes (body) VALUES ('nota precedente')")
        con.commit()
    finally:
        con.close()
    assert current_revision(db_path) is None

    upgrade_to_head(db_path)
    assert current_revision(db_path) == head_revision()
    assert _backups(db_path) == []
    assert _rows(db_path, "SELECT body FROM legacy_notes") == [("nota precedente",)]


@pytest.mark.parametrize("value", ["0", "false", "FALSE", "no", "off"])
def test_disabled_env_skips_backup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    db_path = tmp_path / "data" / "myagentd.sqlite3"
    prev = _make_db_at_previous_revision(db_path, "pre-upgrade")
    monkeypatch.setenv(MIGRATION_BACKUP_ENV, value)

    upgrade_to_head(db_path)
    assert current_revision(db_path) == head_revision()
    assert _workspace_names(db_path) == ["pre-upgrade"]
    assert _rows(db_path, "SELECT version_num FROM alembic_version") == [(head_revision(),)]
    assert _backups(db_path) == []
    assert prev != head_revision()


def test_non_disabling_env_keeps_backup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_path = tmp_path / "data" / "myagentd.sqlite3"
    _make_db_at_previous_revision(db_path)
    monkeypatch.setenv(MIGRATION_BACKUP_ENV, "maybe")

    upgrade_to_head(db_path)
    assert len(_backups(db_path)) == 1


# --------------------------------------------------------------- fail-safe
def test_backup_failure_aborts_migration(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_path = tmp_path / "data" / "myagentd.sqlite3"
    prev = _make_db_at_previous_revision(db_path, "pre-upgrade")
    # `backups` è un file: la directory pre-migrations non può essere creata.
    (db_path.parent / "backups").write_text("blocco", encoding="utf-8")

    with pytest.raises(MigrationBackupError) as excinfo:
        upgrade_to_head(db_path)

    message = str(excinfo.value)
    assert "backup pre-migrazione" in message
    assert MIGRATION_BACKUP_ENV in message
    # La migrazione non è partita: revisione e schema restano quelli vecchi.
    assert current_revision(db_path) == prev
    assert _rows(db_path, "SELECT version_num FROM alembic_version") == [(prev,)]
    assert _workspace_names(db_path) == ["pre-upgrade"]
    assert _backups(db_path) == []

    # Escape hatch: con il backup disabilitato la migrazione procede.
    monkeypatch.setenv(MIGRATION_BACKUP_ENV, "0")
    upgrade_to_head(db_path)
    assert current_revision(db_path) == head_revision()
    assert _backups(db_path) == []


def test_unwritable_backup_dir_aborts_migration(tmp_path: Path) -> None:
    if os.geteuid() == 0:
        pytest.skip("root ignora i permessi della directory")
    db_path = tmp_path / "data" / "myagentd.sqlite3"
    prev = _make_db_at_previous_revision(db_path, "pre-upgrade")
    backup_dir = pre_migration_backup_dir(db_path)
    backup_dir.mkdir(parents=True)
    backup_dir.chmod(0o500)
    try:
        with pytest.raises(MigrationBackupError, match="backup pre-migrazione"):
            upgrade_to_head(db_path)
        assert current_revision(db_path) == prev
        assert _backups(db_path) == []
    finally:
        backup_dir.chmod(0o700)


def test_container_startup_aborts_when_backup_fails(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    db_path = settings.resolve_paths().db_path
    prev = _make_db_at_previous_revision(db_path, "pre-upgrade")
    (db_path.parent / "backups").write_text("blocco", encoding="utf-8")

    with pytest.raises(MigrationBackupError, match="backup pre-migrazione"):
        build_container(settings, configure_logs=False)

    assert current_revision(db_path) == prev
    assert _workspace_names(db_path) == ["pre-upgrade"]


def test_container_startup_creates_backup_and_migrates(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    db_path = settings.resolve_paths().db_path
    prev = _make_db_at_previous_revision(db_path, "pre-upgrade")

    container = build_container(settings, configure_logs=False)
    try:
        assert current_revision(db_path) == head_revision()
        backups = _backups(db_path)
        assert len(backups) == 1
        assert _read_manifest(backups[0])["from_revision"] == prev
        assert _workspace_names(backups[0]) == ["pre-upgrade"]
        assert "pre-upgrade" in _workspace_names(db_path)
    finally:
        container.close()


# ---------------------------------------------------------------- retention
def test_pruning_keeps_last_five_and_preserves_other_files(tmp_path: Path) -> None:
    db_path = tmp_path / "data" / "myagentd.sqlite3"
    backup_dir = pre_migration_backup_dir(db_path)
    backup_dir.mkdir(parents=True)
    other_dir = backup_dir.parent

    keep_file = backup_dir / "note.txt"
    keep_file.write_text("da non cancellare", encoding="utf-8")
    foreign_artifact = backup_dir / "manual.myagentbackup"
    foreign_artifact.write_bytes(b"artefatto")
    foreign_sqlite = backup_dir / "custom.sqlite3"
    foreign_sqlite.write_bytes(b"sqlite estraneo")
    foreign_manifest = backup_dir / "manual.manifest.json"
    foreign_manifest.write_text("{}", encoding="utf-8")
    nested = backup_dir / "nested"
    nested.mkdir()
    (nested / "file.txt").write_text("nested", encoding="utf-8")
    other_file = other_dir / "other.myagentbackup"
    other_file.write_bytes(b"altro")

    total = MIGRATION_BACKUP_KEEP + 2
    for index in range(total):
        for suffix in ("", "-wal", "-shm"):
            Path(f"{db_path}{suffix}").unlink(missing_ok=True)
        _make_db_at_previous_revision(db_path, f"old-{index}")
        upgrade_to_head(db_path)

    assert stat.S_IMODE(backup_dir.stat().st_mode) == 0o700
    backups = _backups(db_path)
    assert len(backups) == MIGRATION_BACKUP_KEEP
    manifests = sorted(p for p in backup_dir.iterdir() if p.name.endswith(MANIFEST_SUFFIX))
    # I 5 manifest dei backup pre-migrazione + il manifest estraneo.
    assert len(manifests) == MIGRATION_BACKUP_KEEP + 1
    assert foreign_manifest in manifests

    # I più vecchi (old-0, old-1) sono stati rimossi; restano old-2..old-6.
    retained_workspaces: list[str] = []
    for backup in backups:
        names = _workspace_names(backup)
        assert len(names) == 1
        retained_workspaces.append(names[0])
    assert sorted(retained_workspaces) == [f"old-{index}" for index in range(2, total)]

    # Ogni backup residuo ha manifest coerente e DB integro.
    for backup in backups:
        manifest = _read_manifest(backup)
        assert manifest["sha256"] == hashlib.sha256(backup.read_bytes()).hexdigest()
        assert manifest["db_file"] == backup.name
        assert _integrity(backup) == "ok"
        assert _manifest_for(backup).is_file()

    # I file estranei non vengono mai toccati.
    assert keep_file.read_text(encoding="utf-8") == "da non cancellare"
    assert foreign_artifact.read_bytes() == b"artefatto"
    assert foreign_sqlite.read_bytes() == b"sqlite estraneo"
    assert foreign_manifest.read_text(encoding="utf-8") == "{}"
    assert (nested / "file.txt").read_text(encoding="utf-8") == "nested"
    assert other_file.read_bytes() == b"altro"


# ------------------------------------------------------------------- WAL
def test_backup_includes_committed_wal_data_with_open_connection(tmp_path: Path) -> None:
    db_path = tmp_path / "data" / "myagentd.sqlite3"
    _make_db_at_previous_revision(db_path, "base")

    con = sqlite3.connect(db_path)
    try:
        assert str(con.execute("PRAGMA journal_mode=WAL").fetchone()[0]).lower() == "wal"
        con.execute(
            "INSERT INTO workspaces (id, name, created_at, updated_at) VALUES (?, ?, ?, ?)",
            ("ws_wal", "wal-row", "2026-01-01 00:00:00", "2026-01-01 00:00:00"),
        )
        con.commit()
        # La riga committata vive nel -wal finché la connessione resta aperta.
        assert Path(f"{db_path}-wal").exists()

        upgrade_to_head(db_path)

        backup = _backups(db_path)[0]
        assert sorted(_workspace_names(backup)) == ["base", "wal-row"]
        assert _integrity(backup) == "ok"
        assert current_revision(db_path) == head_revision()
        assert sorted(_workspace_names(db_path)) == ["base", "wal-row"]
    finally:
        con.close()


# --------------------------------------------------------------- ripristino
def test_restore_backup_to_clean_target(tmp_path: Path) -> None:
    db_path = tmp_path / "data" / "myagentd.sqlite3"
    prev = _make_db_at_previous_revision(db_path, "pre-upgrade")
    upgrade_to_head(db_path)
    backup = _backups(db_path)[0]

    target = tmp_path / "restored" / "myagentd.sqlite3"
    target.parent.mkdir(parents=True)
    # Sidecar del target precedente: devono sparire dopo il ripristino.
    Path(f"{target}-wal").write_bytes(b"wal-vecchio")
    Path(f"{target}-shm").write_bytes(b"shm-vecchio")

    restored = restore_pre_migration_backup(backup, target)
    assert restored == target
    assert stat.S_IMODE(target.stat().st_mode) == 0o600
    assert current_revision(target) == prev
    assert _workspace_names(target) == ["pre-upgrade"]
    assert _integrity(target) == "ok"
    assert not Path(f"{target}-wal").exists()
    assert not Path(f"{target}-shm").exists()
    # Il DB vivo e il backup originale non vengono modificati.
    assert current_revision(db_path) == head_revision()
    assert backup.is_file()
    assert _manifest_for(backup).is_file()


def test_restore_creates_private_target_directory(tmp_path: Path) -> None:
    db_path = tmp_path / "data" / "myagentd.sqlite3"
    _make_db_at_previous_revision(db_path, "pre-upgrade")
    upgrade_to_head(db_path)
    backup = _backups(db_path)[0]

    target = tmp_path / "nuovo" / "nested" / "myagentd.sqlite3"
    restore_pre_migration_backup(backup, target)
    assert target.is_file()
    assert stat.S_IMODE(target.parent.stat().st_mode) == 0o700


def test_restore_rejects_tampered_backup_and_leaves_target_untouched(tmp_path: Path) -> None:
    db_path = tmp_path / "data" / "myagentd.sqlite3"
    _make_db_at_previous_revision(db_path, "pre-upgrade")
    upgrade_to_head(db_path)
    backup = _backups(db_path)[0]

    copies = tmp_path / "copies"
    copies.mkdir()
    tampered = copies / backup.name
    shutil.copy2(backup, tampered)
    shutil.copy2(_manifest_for(backup), _manifest_for(tampered))
    raw = bytearray(tampered.read_bytes())
    raw[-1] ^= 0xFF
    tampered.write_bytes(raw)

    target = tmp_path / "target.sqlite3"
    target.write_bytes(b"contenuto-precedente")
    with pytest.raises(MigrationBackupError, match="sha256"):
        restore_pre_migration_backup(tampered, target)
    assert target.read_bytes() == b"contenuto-precedente"
    assert not Path(f"{target}-wal").exists()


def test_restore_rejects_corrupt_or_missing_backup(tmp_path: Path) -> None:
    target = tmp_path / "target.sqlite3"
    target.write_bytes(b"contenuto-precedente")

    corrupt = tmp_path / "corrupt.sqlite3"
    corrupt.write_bytes(b"non e un database sqlite")
    with pytest.raises(MigrationBackupError, match=r"SQLite|corrotto"):
        restore_pre_migration_backup(corrupt, target)
    assert target.read_bytes() == b"contenuto-precedente"

    with pytest.raises(MigrationBackupError, match="non trovato"):
        restore_pre_migration_backup(tmp_path / "assente.sqlite3", target)
    assert target.read_bytes() == b"contenuto-precedente"


def test_restore_rejects_same_source_and_target(tmp_path: Path) -> None:
    db_path = tmp_path / "data" / "myagentd.sqlite3"
    _make_db_at_previous_revision(db_path, "pre-upgrade")
    upgrade_to_head(db_path)
    backup = _backups(db_path)[0]
    original = backup.read_bytes()

    with pytest.raises(MigrationBackupError, match="coincidono"):
        restore_pre_migration_backup(backup, backup)
    assert backup.read_bytes() == original
