"""Hardening di backup/ripristino per upgrade/rollback e casi di fallimento.

Copre, oltre a `test_backup.py`:
- ripristino atomico: un errore simulato non lascia target parziali né directory
  temporanee (`.myagentd-restore-*`, `.myagentd-previous-*`, `.open-*`) e il job
  resta in stato `failed` con errore chiaro;
- `restore --force`: swap atomico dello staging, file extra preservati, nessun
  symlink del target seguito, sidecar WAL/SHM del vecchio DB non propagati;
- upgrade/rollback: backup da DB a revisione Alembic precedente ripristinato in
  directory pulita e migrato a head da `build_container`, dati intatti; rollback
  con `--force` su una directory dati già a head;
- CLI `--no-verify`: salta solo i checksum, struttura/manifest/SQLite restano
  verificati; artefatti con membri traversal/extra/symlink rifiutati;
- concorrenza: un secondo ripristino sullo stesso target mentre il primo è vivo
  è rifiutato con `409 restore_failed`; replay idempotente e conflitto; job
  `running`/`queued` rimasti orfani riconciliati a `failed` e non bloccanti;
- sicurezza dei target: symlink, directory dei backup raggiunta via symlink,
  traversal rifiutati.
"""

from __future__ import annotations

import hashlib
import io
import json
import sqlite3
import stat
import struct
import tarfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any

import myagentd.backup.archive as archive_module
import myagentd.backup.service as service_module
import pytest
from myagentd.backup.archive import MAGIC, snapshot_sqlite
from myagentd.cli.main import EXIT_ERROR, EXIT_OK, main
from myagentd.core.container import build_container
from myagentd.db.migrate import current_revision, downgrade_to, head_revision

from conftest import make_settings
from test_harness import _env, _make_project

TERMINAL = {"completed", "failed"}
POLL_TIMEOUT = 15.0
# Revisione immediatamente precedente a `d9e3f4a5b6c7` (permission modes):
# contiene già projects/conversations ma non colonne/tabelle delle migrazioni
# successive, così l'apertura del backup esercita un upgrade reale.
OLD_REVISION = "c8d2b3e4f5a6"


# --------------------------------------------------------------------- helper API
def _wait_backup(admin: Any, headers: dict[str, str], backup_id: str) -> dict[str, Any]:
    deadline = time.time() + POLL_TIMEOUT
    last: dict[str, Any] | None = None
    while time.time() < deadline:
        response = admin.get("/api/v1/backups", headers=headers, params={"limit": 200})
        assert response.status_code == 200, response.text
        last = next((item for item in response.json()["items"] if item["id"] == backup_id), None)
        if last is not None and last["status"] in TERMINAL:
            return last
        time.sleep(0.02)
    raise AssertionError(f"backup {backup_id} non terminato: {last}")


def _wait_restore(admin: Any, headers: dict[str, str], restore_id: str) -> dict[str, Any]:
    deadline = time.time() + POLL_TIMEOUT
    last: dict[str, Any] | None = None
    while time.time() < deadline:
        response = admin.get(f"/api/v1/restores/{restore_id}", headers=headers)
        assert response.status_code == 200, response.text
        last = response.json()
        if last["status"] in TERMINAL:
            return last
        time.sleep(0.02)
    raise AssertionError(f"ripristino {restore_id} non terminato: {last}")


def _api_backup(admin: Any, headers: dict[str, str], *, label: str | None = None) -> str:
    body: dict[str, Any] = {"include_secrets": False}
    if label is not None:
        body["label"] = label
    response = admin.post("/api/v1/backup", json=body, headers=headers)
    assert response.status_code == 202, response.text
    backup_id = str(response.json()["id"])
    assert _wait_backup(admin, headers, backup_id)["status"] == "completed"
    return backup_id


def _api_restore(
    admin: Any,
    headers: dict[str, str],
    backup_id: str,
    *,
    target: Path,
    key: str | None = None,
) -> Any:
    request_headers = dict(headers)
    if key is not None:
        request_headers["Idempotency-Key"] = key
    return admin.post(
        f"/api/v1/backups/{backup_id}/restore",
        json={"confirm": True, "target": str(target)},
        headers=request_headers,
    )


def _make_conversation(operator: Any, headers: dict[str, str], project_id: str, title: str) -> str:
    response = operator.post(
        "/api/v1/conversations",
        json={"title": title, "project_id": project_id},
        headers={**headers, "Idempotency-Key": str(uuid.uuid4())},
    )
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def _db_counts(clean: Path) -> dict[str, Any]:
    db_path = clean / "myagentd.sqlite3"
    assert db_path.is_file(), "DB ripristinato mancante"
    con = sqlite3.connect(db_path)
    try:
        return {
            "integrity": con.execute("PRAGMA integrity_check").fetchone()[0] == "ok",
            "projects": con.execute("SELECT count(*) FROM projects").fetchone()[0],
            "conversations": con.execute("SELECT count(*) FROM conversations").fetchone()[0],
        }
    finally:
        con.close()


def _artifact(container: Any, backup_id: str) -> Path:
    return Path(container.paths.data_dir) / "backups" / f"{backup_id}.myagentbackup"


def _backup_store(container: Any) -> Path:
    return Path(container.paths.data_dir) / "backups"


def _restores_dir(container: Any) -> Path:
    return _backup_store(container) / "restores"


def _hidden_restore_entries(*roots: Path) -> list[str]:
    found: list[str] = []
    for root in roots:
        if not root.is_dir():
            continue
        for path in root.iterdir():
            # Qualsiasi file nascosto in queste directory è temporaneo (stato
            # `.json.tmp-*`, staging, apertura artefatto, backup in corso).
            if path.name.startswith("."):
                found.append(str(path))
            if path.is_dir():
                for child in path.rglob("*"):
                    if child.name.startswith((".myagentd-", ".open-")):
                        found.append(str(child))
    return found


# --------------------------------------------------------------------- artefatti craftati
def _craft_artifact(
    path: Path,
    *,
    entries: list[dict[str, Any]],
    backup_id: str = "bkp_crafted",
    db_name: str = "myagentd.sqlite3",
    payload_sha256: str | None = None,
) -> None:
    """Scrive un artefatto non cifrato con membri/manifest arbitrari (per test fail-closed)."""

    manifest_members: list[dict[str, Any]] = []
    for entry in entries:
        if not entry.get("in_manifest", True):
            continue
        kind = entry.get("kind", "file")
        data = entry.get("data", b"") if kind == "file" else b""
        manifest_members.append(
            {
                "name": entry.get("manifest_name", entry["name"]),
                "size": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
            }
        )
    manifest = {
        "format": 1,
        "id": backup_id,
        "include_secrets": False,
        "encrypted": False,
        "app_version": "0.1.0",
        "db_name": db_name,
        "members": manifest_members,
    }
    manifest_bytes = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("utf-8")
    tar_buffer = io.BytesIO()
    with tarfile.open(fileobj=tar_buffer, mode="w", format=tarfile.PAX_FORMAT) as tar:
        info = tarfile.TarInfo("manifest.json")
        info.size = len(manifest_bytes)
        info.mode = 0o600
        tar.addfile(info, io.BytesIO(manifest_bytes))
        for entry in entries:
            info = tarfile.TarInfo(entry["name"])
            if entry.get("kind", "file") == "symlink":
                info.type = tarfile.SYMTYPE
                info.linkname = str(entry.get("linkname", "/etc/passwd"))
                info.mode = 0o777
                tar.addfile(info)
            else:
                data = entry.get("data", b"")
                info.size = len(data)
                info.mode = 0o600
                tar.addfile(info, io.BytesIO(data))
    payload = tar_buffer.getvalue()
    header = {
        "format": 1,
        "id": backup_id,
        "encrypted": False,
        "include_secrets": False,
        "algorithm": None,
        "kdf": None,
        "nonce": None,
        "tag": None,
        "payload_sha256": payload_sha256 or hashlib.sha256(payload).hexdigest(),
        "payload_format": "tar",
    }
    header_bytes = json.dumps(header, sort_keys=True, separators=(",", ":")).encode("utf-8")
    path.write_bytes(MAGIC + struct.pack(">I", len(header_bytes)) + header_bytes + payload)


def _rewrite_header_payload_hash(source: Path, dest: Path, *, payload_sha256: str) -> None:
    """Riscrive solo `payload_sha256` nell'header (stessa lunghezza, payload intatto)."""

    raw = source.read_bytes()
    prefix_len = len(MAGIC) + 4
    header_len = struct.unpack(">I", raw[len(MAGIC) : prefix_len])[0]
    header = json.loads(raw[prefix_len : prefix_len + header_len].decode("utf-8"))
    assert len(payload_sha256) == len(header["payload_sha256"])
    header["payload_sha256"] = payload_sha256
    new_header = json.dumps(header, sort_keys=True, separators=(",", ":")).encode("utf-8")
    assert len(new_header) == header_len
    dest.write_bytes(
        raw[: len(MAGIC)] + struct.pack(">I", header_len) + new_header + raw[prefix_len + header_len :]
    )


# --------------------------------------------------------------------- atomico / fallimenti
def test_restore_failure_is_atomic_and_cleans_job_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Un errore simulato non lascia il target parziale né residui; il job fallisce chiaramente."""

    with _env(tmp_path) as (container, admin, operator, headers, ws):
        _make_project(operator, headers, ws, name="Progetto atomico")
        backup_id = _api_backup(admin, headers)
        original_replace = archive_module.os.replace
        failed_targets: list[Path] = []

        def failing_replace(src: Any, dst: Any, *args: Any, **kwargs: Any) -> None:
            src_path = Path(src)
            dst_path = Path(dst)
            if src_path.name.startswith(".myagentd-restore-") and dst_path in failed_targets:
                raise OSError("errore di scrittura simulato")
            original_replace(src, dst, *args, **kwargs)

        new_target = tmp_path / "target-nuovo"
        empty_target = tmp_path / "target-vuoto"
        empty_target.mkdir()
        failed_targets.extend([new_target.resolve(), empty_target.resolve()])
        monkeypatch.setattr(archive_module.os, "replace", failing_replace)

        for target in (new_target, empty_target):
            queued = _api_restore(admin, headers, backup_id, target=target)
            assert queued.status_code == 202, queued.text
            restore_id = str(queued.json()["id"])
            failed = _wait_restore(admin, headers, restore_id)
            assert failed["status"] == "failed", failed
            assert failed["error"]["code"] == "restore_failed"
            assert failed["error"]["message"]
            assert str(tmp_path) not in failed["error"]["message"]
            assert failed["finished_at"] is not None
            # Stato durabile coerente: nessun job rimasto `running`/`queued`.
            meta = json.loads((_restores_dir(container) / f"{restore_id}.json").read_text("utf-8"))
            assert meta["status"] == "failed"

        # Target nuovo: non creato. Target vuoto: resta vuoto (nessun file parziale).
        assert not new_target.exists()
        assert empty_target.is_dir()
        assert list(empty_target.iterdir()) == []
        # Nessuna directory temporanea di staging/estrazione rimasta.
        assert _hidden_restore_entries(tmp_path, _backup_store(container), _restores_dir(container)) == []

        # Rimosso l'errore simulato il servizio torna operativo.
        monkeypatch.setattr(archive_module.os, "replace", original_replace)
        ok_target = tmp_path / "target-ok"
        restored = _api_restore(admin, headers, backup_id, target=ok_target)
        assert restored.status_code == 202, restored.text
        assert _wait_restore(admin, headers, str(restored.json()["id"]))["status"] == "completed"
        assert _db_counts(ok_target)["projects"] >= 1


def test_force_restore_failure_keeps_existing_target_intact(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Con `--force`, un errore nello swap lascia il target originale e nessun residuo."""

    with _env(tmp_path) as (container, admin, operator, headers, ws):
        _make_project(operator, headers, ws, name="Progetto force")
        backup_id = _api_backup(admin, headers)
        artifact = _artifact(container, backup_id)
        target = tmp_path / "target-esistente"
        target.mkdir()
        marker = target / "keep.txt"
        marker.write_text("contenuto originale", encoding="utf-8")
        old_db = target / "myagentd.sqlite3"
        old_db.write_bytes(b"vecchio-db-sentinella")
        original_replace = archive_module.os.replace

        def failing_swap(src: Any, dst: Any, *args: Any, **kwargs: Any) -> None:
            src_path = Path(src)
            dst_path = Path(dst)
            if src_path.name.startswith(".myagentd-restore-") and dst_path == target.resolve():
                raise OSError("swap simulato fallito")
            original_replace(src, dst, *args, **kwargs)

        monkeypatch.setattr(archive_module.os, "replace", failing_swap)
        code = main(
            [
                "restore",
                str(artifact),
                "--target",
                str(target),
                "--data-dir",
                str(container.settings.data_dir),
                "--force",
            ]
        )
        assert code == EXIT_ERROR
        assert "ripristino" in capsys.readouterr().err
        # Il target originale è intatto e non ci sono directory temporanee.
        assert target.is_dir()
        assert marker.read_text("utf-8") == "contenuto originale"
        assert old_db.read_bytes() == b"vecchio-db-sentinella"
        assert not (target / "config").exists()
        assert _hidden_restore_entries(tmp_path) == []

        monkeypatch.setattr(archive_module.os, "replace", original_replace)
        code = main(
            [
                "restore",
                str(artifact),
                "--target",
                str(target),
                "--data-dir",
                str(container.settings.data_dir),
                "--force",
            ]
        )
        assert code == EXIT_OK, capsys.readouterr().err
        report = json.loads(capsys.readouterr().out)
        assert report["status"] == "completed"
        # I file extra del target restano; il DB viene sostituito con quello del backup.
        assert marker.read_text("utf-8") == "contenuto originale"
        assert _db_counts(target)["integrity"] is True
        assert _hidden_restore_entries(tmp_path) == []


def test_force_restore_does_not_follow_symlinks_in_target(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`--force` non scrive attraverso symlink del target e non tocca i file collegati."""

    with _env(tmp_path) as (container, admin, operator, headers, ws):
        _make_project(operator, headers, ws, name="Progetto symlink")
        config_dir = Path(container.paths.config_dir)
        config_dir.mkdir(parents=True, exist_ok=True)
        (config_dir / "settings.json").write_text('{"tema": "chiaro"}', encoding="utf-8")
        backup_id = _api_backup(admin, headers, label="symlink")
        artifact = _artifact(container, backup_id)

        outside = tmp_path / "fuori"
        outside.mkdir()
        victim = outside / "vittima.sqlite3"
        victim.write_bytes(b"non-deve-cambiare")
        target = tmp_path / "target-symlink"
        target.mkdir()
        # Symlink a directory: il backup ha `config/settings.json` reale.
        (target / "config").symlink_to(outside, target_is_directory=True)
        # Symlink a file: il backup ha il DB reale.
        (target / "myagentd.sqlite3").symlink_to(victim)
        marker = target / "keep.txt"
        marker.write_text("resta", encoding="utf-8")

        code = main(
            [
                "restore",
                str(artifact),
                "--target",
                str(target),
                "--data-dir",
                str(container.settings.data_dir),
                "--force",
            ]
        )
        assert code == EXIT_OK, capsys.readouterr().err
        capsys.readouterr()
        # Nessuna scrittura attraverso i symlink del target.
        assert victim.read_bytes() == b"non-deve-cambiare"
        assert not (outside / "settings.json").exists()
        assert target.joinpath("config").is_dir()
        assert not target.joinpath("config").is_symlink()
        assert target.joinpath("config", "settings.json").read_text("utf-8") == '{"tema": "chiaro"}'
        assert not target.joinpath("myagentd.sqlite3").is_symlink()
        assert _db_counts(target)["integrity"] is True
        assert marker.read_text("utf-8") == "resta"
        assert _hidden_restore_entries(tmp_path) == []


def test_restore_target_with_special_characters_works(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Un target con spazi/`?`/`#` viene ripristinato correttamente (URI SQLite codificata)."""

    with _env(tmp_path) as (container, admin, operator, headers, ws):
        _make_project(operator, headers, ws, name="Progetto path")
        backup_id = _api_backup(admin, headers)
        artifact = _artifact(container, backup_id)
        target = tmp_path / "spazi ?# dir" / "clean"
        code = main(
            [
                "restore",
                str(artifact),
                "--target",
                str(target),
                "--data-dir",
                str(container.settings.data_dir),
            ]
        )
        assert code == EXIT_OK, capsys.readouterr().err
        report = json.loads(capsys.readouterr().out)
        assert report["status"] == "completed"
        counts = _db_counts(target)
        assert counts["integrity"] is True and counts["projects"] >= 1
        assert _hidden_restore_entries(tmp_path, _backup_store(container)) == []


# --------------------------------------------------------------------- upgrade / rollback
def test_restore_current_backup_into_clean_dir_opens_with_container(tmp_path: Path) -> None:
    """Backup del DB corrente ripristinato in directory pulita: container e dati intatti."""

    project_name = "Progetto upgrade corrente"
    conversation_title = "Conversazione upgrade corrente"
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws, name=project_name)
        conv_id = _make_conversation(operator, headers, str(project["id"]), conversation_title)
        source_db = container.paths.db_path
        backup_id = _api_backup(admin, headers, label="corrente")
        clean = tmp_path / "clean-current"
        restored = _api_restore(admin, headers, backup_id, target=clean)
        assert restored.status_code == 202, restored.text
        assert _wait_restore(admin, headers, str(restored.json()["id"]))["status"] == "completed"

    assert current_revision(source_db) == head_revision()
    assert current_revision(clean / "myagentd.sqlite3") == head_revision()
    restored_container = build_container(
        make_settings(
            tmp_path,
            data_dir=clean,
            config_dir=tmp_path / "config-current",
        ),
        configure_logs=False,
    )
    try:
        assert current_revision(clean / "myagentd.sqlite3") == head_revision()
        con = sqlite3.connect(clean / "myagentd.sqlite3")
        try:
            assert con.execute("SELECT name FROM projects WHERE id = ?", (project["id"],)).fetchone() == (
                project_name,
            )
            assert con.execute("SELECT title FROM conversations WHERE id = ?", (conv_id,)).fetchone() == (
                conversation_title,
            )
            assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        finally:
            con.close()
        assert stat.S_IMODE((clean / "myagentd.sqlite3").stat().st_mode) == 0o600
        assert stat.S_IMODE(clean.stat().st_mode) == 0o700
    finally:
        restored_container.close()


def test_restore_old_revision_backup_migrates_forward_and_rolls_back(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Backup con revisione Alembic precedente: restore, upgrade a head e rollback `--force`."""

    project_name = "Progetto pre-upgrade"
    conversation_title = "Conversazione pre-upgrade"
    with _env(tmp_path) as (container, _admin, operator, headers, ws):
        project = _make_project(operator, headers, ws, name=project_name)
        conv_id = _make_conversation(operator, headers, str(project["id"]), conversation_title)
        source_db = container.paths.db_path
        source_db_path = Path(source_db)

    head = head_revision()
    assert head is not None and head != OLD_REVISION

    # Backup "pre-upgrade": snapshot del DB corrente portato a una revisione più vecchia.
    old_data = tmp_path / "old-data"
    old_data.mkdir(mode=0o700)
    old_db = old_data / "myagentd.sqlite3"
    snapshot_sqlite(source_db_path, old_db, include_secrets=False)
    downgrade_to(old_db, OLD_REVISION)
    assert current_revision(old_db) == OLD_REVISION
    old_settings = make_settings(
        tmp_path,
        data_dir=old_data,
        config_dir=tmp_path / "old-config",
        runtime_dir=tmp_path / "old-run",
        log_dir=tmp_path / "old-logs",
    )
    old_service = service_module.BackupService(
        settings=old_settings, paths=old_settings.resolve_paths(), db=None
    )
    report = old_service.run_backup_sync(include_secrets=False, passphrase=None, label="pre-upgrade")
    assert report["status"] == "completed"
    old_artifact = Path(report["artifact_path"])
    assert old_artifact.is_file()

    # Restore CLI del backup (per file) in directory pulita: il DB resta alla
    # revisione vecchia finché un backend non lo apre/migra.
    clean = tmp_path / "clean-old"
    code = main(
        [
            "restore",
            str(old_artifact),
            "--target",
            str(clean),
            "--data-dir",
            str(old_data),
        ]
    )
    assert code == EXIT_OK, capsys.readouterr().err
    restored_report = json.loads(capsys.readouterr().out)
    assert restored_report["status"] == "completed"
    restored_db = clean / "myagentd.sqlite3"
    assert current_revision(restored_db) == OLD_REVISION
    con = sqlite3.connect(restored_db)
    try:
        assert con.execute("SELECT name FROM projects WHERE id = ?", (project["id"],)).fetchone() == (
            project_name,
        )
        assert con.execute("SELECT title FROM conversations WHERE id = ?", (conv_id,)).fetchone() == (
            conversation_title,
        )
    finally:
        con.close()

    # Apertura con il backend: migrazione automatica a head e dati intatti.
    restored_settings = make_settings(
        tmp_path,
        data_dir=clean,
        config_dir=tmp_path / "clean-config",
        runtime_dir=tmp_path / "clean-run",
        log_dir=tmp_path / "clean-logs",
    )
    restored_container = build_container(restored_settings, configure_logs=False)
    try:
        assert current_revision(restored_db) == head
        con = sqlite3.connect(restored_db)
        try:
            assert con.execute("SELECT name FROM projects WHERE id = ?", (project["id"],)).fetchone() == (
                project_name,
            )
            assert con.execute("SELECT title FROM conversations WHERE id = ?", (conv_id,)).fetchone() == (
                conversation_title,
            )
            columns = {row[1] for row in con.execute("PRAGMA table_info(runs)")}
            assert "permission_mode" in columns
        finally:
            con.close()
    finally:
        restored_container.close()

    # Rollback: si ripristina il backup pre-upgrade con `--force` sulla directory
    # dati già migrata a head, con sidecar WAL/SHM stale presenti.
    for suffix in ("-wal", "-shm"):
        stale = clean / f"myagentd.sqlite3{suffix}"
        stale.write_bytes(b"stale-sidecar")
    code = main(
        [
            "restore",
            str(old_artifact),
            "--target",
            str(clean),
            "--data-dir",
            str(old_data),
            "--force",
        ]
    )
    assert code == EXIT_OK, capsys.readouterr().err
    capsys.readouterr()
    assert current_revision(restored_db) == OLD_REVISION
    assert not (clean / "myagentd.sqlite3-wal").exists()
    assert not (clean / "myagentd.sqlite3-shm").exists()
    con = sqlite3.connect(restored_db)
    try:
        assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert con.execute("SELECT name FROM projects WHERE id = ?", (project["id"],)).fetchone() == (
            project_name,
        )
    finally:
        con.close()
    # Riapertura dopo il rollback: si torna a head senza perdere i dati.
    rolled_back_container = build_container(restored_settings, configure_logs=False)
    try:
        assert current_revision(restored_db) == head
        con = sqlite3.connect(restored_db)
        try:
            assert con.execute("SELECT title FROM conversations WHERE id = ?", (conv_id,)).fetchone() == (
                conversation_title,
            )
        finally:
            con.close()
    finally:
        rolled_back_container.close()
    assert _hidden_restore_entries(tmp_path) == []


# --------------------------------------------------------------------- CLI --no-verify / corruzione
def test_cli_no_verify_still_fails_structural_and_sqlite_checks(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`--no-verify` salta i checksum ma non struttura, manifest o integrità SQLite."""

    with _env(tmp_path) as (container, admin, operator, headers, ws):
        _make_project(operator, headers, ws, name="Progetto no-verify")
        backup_id = _api_backup(admin, headers)
        valid_artifact = _artifact(container, backup_id).read_bytes()
        data_dir = str(container.settings.data_dir)

    # 1) Payload che non è un tar: struttura non valida anche con --no-verify.
    broken_tar = tmp_path / "broken-tar.myagentbackup"
    header = {
        "format": 1,
        "id": "bkp_broken",
        "encrypted": False,
        "include_secrets": False,
        "algorithm": None,
        "kdf": None,
        "nonce": None,
        "tag": None,
        "payload_sha256": hashlib.sha256(b"non-un-tar").hexdigest(),
        "payload_format": "tar",
    }
    header_bytes = json.dumps(header, sort_keys=True, separators=(",", ":")).encode("utf-8")
    broken_tar.write_bytes(MAGIC + struct.pack(">I", len(header_bytes)) + header_bytes + b"non-un-tar" * 100)
    target = tmp_path / "target-broken-tar"
    code = main(["restore", str(broken_tar), "--target", str(target), "--data-dir", data_dir, "--no-verify"])
    assert code == EXIT_ERROR
    assert not target.exists()
    capsys.readouterr()

    # 2) Tar/manifest strutturalmente validi ma DB non SQLite: fallisce il check SQLite.
    corrupt_db = tmp_path / "corrupt-db.myagentbackup"
    _craft_artifact(
        corrupt_db,
        entries=[
            {
                "name": "db/myagentd.sqlite3",
                "data": b"questo-non-e-un-database-sqlite" * 200,
            }
        ],
    )
    target = tmp_path / "target-corrupt-db"
    code = main(["restore", str(corrupt_db), "--target", str(target), "--data-dir", data_dir, "--no-verify"])
    assert code == EXIT_ERROR
    assert not target.exists()
    assert _hidden_restore_entries(tmp_path, _backup_store(container), _restores_dir(container)) == []
    capsys.readouterr()

    # 3) Header con checksum del payload sbagliato: senza --no-verify fallisce,
    #    con --no-verify (solo checksum saltati) il ripristino riesce.
    checksum_broken = tmp_path / "checksum-broken.myagentbackup"
    valid_artifact_path = tmp_path / "valid.myagentbackup"
    valid_artifact_path.write_bytes(valid_artifact)
    _rewrite_header_payload_hash(valid_artifact_path, checksum_broken, payload_sha256="0" * 64)
    target_checked = tmp_path / "target-checked"
    code = main(["restore", str(checksum_broken), "--target", str(target_checked), "--data-dir", data_dir])
    assert code == EXIT_ERROR
    assert not target_checked.exists()
    capsys.readouterr()
    target_noverify = tmp_path / "target-noverify"
    code = main(
        [
            "restore",
            str(checksum_broken),
            "--target",
            str(target_noverify),
            "--data-dir",
            data_dir,
            "--no-verify",
        ]
    )
    assert code == EXIT_OK, capsys.readouterr().err
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "completed"
    assert report["integrity_verified"] is False
    assert _db_counts(target_noverify)["integrity"] is True
    # Controlli strutturali/SQLite eseguiti anche con --no-verify: target pulito.
    assert _hidden_restore_entries(tmp_path, _backup_store(container)) == []


def test_artifact_traversal_extra_member_and_symlink_rejected_without_verify(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Membri traversal/assoluti, extra e symlink sono rifiutati anche con `--no-verify`."""

    settings = make_settings(tmp_path)
    data_dir = str(settings.resolve_paths().data_dir)
    db_bytes = b"x"
    db_entry = {"name": "db/myagentd.sqlite3", "data": db_bytes}
    cases: dict[str, list[dict[str, Any]]] = {
        "traversal-manifest": [
            db_entry,
            {
                "name": "config/../../evil.conf",
                "data": b"evil",
            },
        ],
        "absolute-member": [
            db_entry,
            {
                "name": "/tmp/evil.conf",
                "data": b"evil",
            },
        ],
        "extra-tar-member": [
            db_entry,
            {
                "name": "config/extra.txt",
                "data": b"extra",
                "in_manifest": False,
            },
        ],
        "symlink-member": [
            db_entry,
            {
                "name": "config/link",
                "kind": "symlink",
                "linkname": "/etc/passwd",
            },
        ],
        "duplicate-manifest-member": [
            {"name": "db/myagentd.sqlite3", "data": db_bytes},
            {"name": "db/myagentd.sqlite3", "data": b"y", "manifest_name": "db/other.sqlite3"},
        ],
    }
    for name, entries in cases.items():
        artifact = tmp_path / f"{name}.myagentbackup"
        _craft_artifact(artifact, entries=entries)
        target = tmp_path / f"target-{name}"
        code = main(
            [
                "restore",
                str(artifact),
                "--target",
                str(target),
                "--data-dir",
                data_dir,
                "--no-verify",
            ]
        )
        assert code == EXIT_ERROR, f"{name} avrebbe dovuto fallire"
        assert not target.exists(), name
        assert not (tmp_path / "evil.conf").exists()
        capsys.readouterr()
    assert _hidden_restore_entries(tmp_path) == []


# --------------------------------------------------------------------- concorrenza / job stale
def test_live_restore_conflict_and_idempotency(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Un secondo restore sullo stesso target mentre il primo è vivo -> 409; replay idempotente."""

    with _env(tmp_path) as (container, admin, operator, headers, ws):
        _make_project(operator, headers, ws, name="Progetto concorrenza")
        backup_id = _api_backup(admin, headers)
        target = (tmp_path / "target-concorrenza").resolve()
        other_target = (tmp_path / "target-altro").resolve()
        started = threading.Event()
        release = threading.Event()
        original_restore = service_module.restore_from_artifact

        def slow_restore(*args: Any, **kwargs: Any) -> dict[str, Any]:
            if Path(kwargs["target"]) == target:
                started.set()
                if not release.wait(10):
                    raise AssertionError("release non ricevuto")
            return original_restore(*args, **kwargs)

        monkeypatch.setattr(service_module, "restore_from_artifact", slow_restore)
        key = str(uuid.uuid4())
        try:
            first = _api_restore(admin, headers, backup_id, target=target, key=key)
            assert first.status_code == 202, first.text
            job_id = str(first.json()["id"])
            assert started.wait(POLL_TIMEOUT), "il job non è partito"
            running = admin.get(f"/api/v1/restores/{job_id}", headers=headers)
            assert running.status_code == 200 and running.json()["status"] == "running"

            # Replay idempotente: stesso job, un solo file di stato.
            replay = _api_restore(admin, headers, backup_id, target=target, key=key)
            assert replay.status_code == 202, replay.text
            assert replay.json()["id"] == job_id
            assert len(list(_restores_dir(container).glob("*.json"))) == 1

            # Stessa chiave ma body diverso -> idempotency_conflict.
            idem_conflict = _api_restore(admin, headers, backup_id, target=other_target, key=key)
            assert idem_conflict.status_code == 409
            assert idem_conflict.json()["code"] == "idempotency_conflict"

            # Stesso target con un'altra richiesta mentre il job è vivo -> conflitto.
            concurrent = _api_restore(admin, headers, backup_id, target=target)
            assert concurrent.status_code == 409, concurrent.text
            assert concurrent.json()["code"] == "restore_failed"
            assert "già in corso" in concurrent.json()["detail"]
            assert len(list(_restores_dir(container).glob("*.json"))) == 1

            # Un target diverso non è bloccato dal job in corso.
            other = _api_restore(admin, headers, backup_id, target=other_target)
            assert other.status_code == 202, other.text
            other_done = _wait_restore(admin, headers, str(other.json()["id"]))
            assert other_done["status"] == "completed", other_done
            assert _db_counts(other_target)["projects"] >= 1
        finally:
            release.set()
            monkeypatch.setattr(service_module, "restore_from_artifact", original_restore)

        final = _wait_restore(admin, headers, job_id)
        assert final["status"] == "completed", final
        assert _db_counts(target)["projects"] >= 1
        assert _hidden_restore_entries(tmp_path, _backup_store(container)) == []


def test_stale_restore_jobs_reconciled_to_failed_and_do_not_block(tmp_path: Path) -> None:
    """Job `running`/`queued` orfani (nessun worker vivo) -> `failed`, senza bloccare il target."""

    with _env(tmp_path) as (container, admin, operator, headers, ws):
        _make_project(operator, headers, ws, name="Progetto stale")
        backup_id = _api_backup(admin, headers)
        restores = _restores_dir(container)
        restores.mkdir(parents=True, exist_ok=True)
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        target = tmp_path / "target-stale"
        stale_running = {
            "id": "rst_stale_running",
            "backup_id": backup_id,
            "status": "running",
            "created_at": now,
            "started_at": now,
            "finished_at": None,
            "target": str(target),
            "integrity_verified": True,
            "error": None,
        }
        (restores / "rst_stale_running.json").write_text(json.dumps(stale_running), encoding="utf-8")
        response = admin.get("/api/v1/restores/rst_stale_running", headers=headers)
        assert response.status_code == 200, response.text
        reconciled = response.json()
        assert reconciled["status"] == "failed"
        assert reconciled["error"]["code"] == "restore_failed"
        assert "interrotto" in reconciled["error"]["message"].lower()
        assert reconciled["finished_at"] is not None
        on_disk = json.loads((restores / "rst_stale_running.json").read_text("utf-8"))
        assert on_disk["status"] == "failed"

        # Un job stale non blocca un nuovo ripristino sullo stesso target.
        queued = _api_restore(admin, headers, backup_id, target=target)
        assert queued.status_code == 202, queued.text
        assert _wait_restore(admin, headers, str(queued.json()["id"]))["status"] == "completed"
        assert _db_counts(target)["projects"] >= 1

        # Job `queued` orfano e vecchio: viene riconciliato e non blocca il target.
        other_target = tmp_path / "target-stale-queued"
        stale_queued = {
            **stale_running,
            "id": "rst_stale_queued",
            "status": "queued",
            "created_at": "2020-01-01T00:00:00Z",
            "started_at": None,
            "target": str(other_target),
        }
        (restores / "rst_stale_queued.json").write_text(json.dumps(stale_queued), encoding="utf-8")
        response = _api_restore(admin, headers, backup_id, target=other_target)
        assert response.status_code == 202, response.text
        assert _wait_restore(admin, headers, str(response.json()["id"]))["status"] == "completed"
        on_disk = json.loads((restores / "rst_stale_queued.json").read_text("utf-8"))
        assert on_disk["status"] == "failed"
        assert _db_counts(other_target)["projects"] >= 1
        # Solo i due job nuovi + i due stale, nessun file temporaneo.
        assert _hidden_restore_entries(tmp_path, _backup_store(container)) == []


# --------------------------------------------------------------------- sicurezza target
def test_restore_target_symlink_and_store_paths_rejected(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Symlink come target, store backup via symlink e traversal sono rifiutati."""

    with _env(tmp_path) as (container, admin, operator, headers, ws):
        _make_project(operator, headers, ws, name="Progetto target")
        backup_id = _api_backup(admin, headers)
        artifact = _artifact(container, backup_id)

        outside = tmp_path / "outside"
        outside.mkdir()
        keep = outside / "keep.txt"
        keep.write_text("intatto", encoding="utf-8")
        link_target = tmp_path / "link-target"
        link_target.symlink_to(outside, target_is_directory=True)
        response = _api_restore(admin, headers, backup_id, target=link_target)
        assert response.status_code == 409, response.text
        assert response.json()["code"] == "restore_failed"
        assert keep.read_text("utf-8") == "intatto"
        assert sorted(p.name for p in outside.iterdir()) == ["keep.txt"]

        # Symlink a directory dati attiva -> rifiutato (symlink e directory attiva).
        data_link = tmp_path / "data-link"
        data_link.symlink_to(container.paths.data_dir, target_is_directory=True)
        response = _api_restore(admin, headers, backup_id, target=data_link)
        assert response.status_code == 409
        assert response.json()["code"] == "restore_failed"

        # Symlink verso lo store backup: `store/link/sub` risolve dentro lo store.
        store_link = tmp_path / "store-link"
        store_link.symlink_to(_backup_store(container), target_is_directory=True)
        response = _api_restore(admin, headers, backup_id, target=store_link / "sub")
        assert response.status_code == 409, response.text
        assert response.json()["code"] == "restore_failed"
        assert not (_backup_store(container) / "sub").exists()

        # CLI: symlink come target -> errore, nessuna scrittura; traversal -> errore.
        code = main(
            [
                "restore",
                str(artifact),
                "--target",
                str(link_target),
                "--data-dir",
                str(container.settings.data_dir),
            ]
        )
        assert code == EXIT_ERROR
        assert "symlink" in capsys.readouterr().err
        assert keep.read_text("utf-8") == "intatto"

        escape = tmp_path / "a" / ".." / "escape"
        code = main(
            [
                "restore",
                str(artifact),
                "--target",
                str(escape),
                "--data-dir",
                str(container.settings.data_dir),
            ]
        )
        assert code == EXIT_ERROR
        traversal_err = capsys.readouterr().err
        assert ".." in traversal_err or "non può" in traversal_err
        assert not (tmp_path / "escape").exists()
        assert _hidden_restore_entries(tmp_path, _backup_store(container)) == []


def test_restore_into_backup_store_rejected_via_api_and_cli(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Il target non può essere (o stare dentro) la directory dei backup."""

    with _env(tmp_path) as (container, admin, operator, headers, ws):
        _make_project(operator, headers, ws, name="Progetto store")
        backup_id = _api_backup(admin, headers)
        artifact = _artifact(container, backup_id)
        store = _backup_store(container)
        before = sorted(p.name for p in store.iterdir())
        response = _api_restore(admin, headers, backup_id, target=store)
        assert response.status_code == 409
        assert response.json()["code"] == "restore_failed"
        code = main(
            [
                "restore",
                str(artifact),
                "--target",
                str(store),
                "--data-dir",
                str(container.settings.data_dir),
            ]
        )
        assert code == EXIT_ERROR
        assert "backup" in capsys.readouterr().err
        assert sorted(p.name for p in store.iterdir()) == before
