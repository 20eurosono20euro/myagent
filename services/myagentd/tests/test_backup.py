"""Backup e ripristino (B-11, MVP criterio 6): API admin, CLI, directory pulita.

Copre:
- backup consistente SQLite online (anche con transazione WAL aperta);
- artefatto in `<data_dir>/backups` 0600, manifest/checksum/integrità;
- backup non cifrato senza segreti (vault.json/server_identity/credential_secrets esclusi);
- backup cifrato con segreti + passphrase write-only (mai in risposte/log/audit/artefatti);
- ripristino in directory pulita con dati intatti e segreti decifrabili;
- errori documentati: 404 backup ignoto, 409 `restore_failed` per passphrase errata,
  artefatto corrotto o sostituito, target non valido/non vuoto/attivo;
- admin-only: 404 sul listener operatore, 403 con token operatore, 401 senza token;
- Idempotency-Key opzionale su backup/restore (replay e `idempotency_conflict`);
- job di ripristino asincrono (202 + Location + GET /restores/{id});
- CLI `myagentd backup` / `myagentd restore` headless (incluso passphrase da file/env).
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import stat
import time
import uuid
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from myagentd.backup.archive import snapshot_sqlite
from myagentd.cli.main import EXIT_ERROR, EXIT_OK, EXIT_USAGE, main
from myagentd.core.container import build_container
from myagentd.secrets.crypto import SealedSecret
from myagentd.secrets.vault import Argon2Params, Vault

from conftest import TEST_PASSPHRASE, make_settings
from test_auth import bearer, pair_device
from test_harness import _env, _make_project

SECRET = "sk-backup-segreto-1234567890"
BACKUP_PASSPHRASE = "passphrase-backup-di-prova-1234567890"
TERMINAL = {"completed", "failed"}
POLL_TIMEOUT = 15.0


# --------------------------------------------------------------------- helper
def _wait_backup(admin: TestClient, headers: dict[str, str], backup_id: str) -> dict[str, Any]:
    deadline = time.time() + POLL_TIMEOUT
    last: dict[str, Any] | None = None
    while time.time() < deadline:
        response = admin.get("/api/v1/backups", headers=headers, params={"limit": 200})
        assert response.status_code == 200, response.text
        for item in response.json()["items"]:
            if item["id"] == backup_id:
                last = item
                break
        if last is not None and last["status"] in TERMINAL:
            return last
        time.sleep(0.02)
    raise AssertionError(f"backup {backup_id} non terminato: {last}")


def _wait_restore(admin: TestClient, headers: dict[str, str], restore_id: str) -> dict[str, Any]:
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


def _make_provider(admin: TestClient, headers: dict[str, str], *, secret: str = SECRET) -> tuple[str, str]:
    response = admin.post(
        "/api/v1/providers",
        json={
            "name": "Fake backup",
            "kind": "fake",
            "default_model": "fake-chat",
            "adapter_options": {"final_text": "ok"},
        },
        headers={**headers, "Idempotency-Key": str(uuid.uuid4())},
    )
    assert response.status_code == 201, response.text
    provider_id = str(response.json()["id"])
    credential = admin.post(
        f"/api/v1/providers/{provider_id}/credentials",
        json={"label": "chiave backup", "secret": secret},
        headers={**headers, "Idempotency-Key": str(uuid.uuid4())},
    )
    assert credential.status_code == 201, credential.text
    return provider_id, str(credential.json()["id"])


def _api_backup(
    admin: TestClient,
    headers: dict[str, str],
    *,
    include_secrets: bool = False,
    passphrase: str | None = None,
    label: str | None = None,
    key: str | None = None,
) -> Any:
    body: dict[str, Any] = {"include_secrets": include_secrets}
    if passphrase is not None:
        body["passphrase"] = passphrase
    if label is not None:
        body["label"] = label
    request_headers = dict(headers)
    if key is not None:
        request_headers["Idempotency-Key"] = key
    return admin.post("/api/v1/backup", json=body, headers=request_headers)


def _api_restore(
    admin: TestClient,
    headers: dict[str, str],
    backup_id: str,
    *,
    target: Path | str | None,
    passphrase: str | None = None,
    confirm: bool = True,
    verify_integrity: bool | None = None,
    key: str | None = None,
) -> Any:
    body: dict[str, Any] = {"confirm": confirm}
    if target is not None:
        body["target"] = str(target)
    if passphrase is not None:
        body["passphrase"] = passphrase
    if verify_integrity is not None:
        body["verify_integrity"] = verify_integrity
    request_headers = dict(headers)
    if key is not None:
        request_headers["Idempotency-Key"] = key
    return admin.post(f"/api/v1/backups/{backup_id}/restore", json=body, headers=request_headers)


def _db_counts(clean: Path) -> dict[str, int]:
    db_path = clean / "myagentd.sqlite3"
    assert db_path.is_file(), "DB ripristinato mancante"
    con = sqlite3.connect(db_path)
    try:
        return {
            "integrity": con.execute("PRAGMA integrity_check").fetchone()[0] == "ok",
            "projects": con.execute("SELECT count(*) FROM projects").fetchone()[0],
            "conversations": con.execute("SELECT count(*) FROM conversations").fetchone()[0],
            "providers": con.execute("SELECT count(*) FROM providers").fetchone()[0],
            "credentials": con.execute("SELECT count(*) FROM credentials").fetchone()[0],
            "credential_secrets": con.execute("SELECT count(*) FROM credential_secrets").fetchone()[0],
        }
    finally:
        con.close()


def _backup_store(container: Any) -> Path:
    return Path(container.paths.data_dir) / "backups"


def _artifact(container: Any, backup_id: str) -> Path:
    return _backup_store(container) / f"{backup_id}.myagentbackup"


# --------------------------------------------------------------------- API: backup/restore pulito
def test_backup_api_restore_into_clean_directory(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws, name="Progetto backup")
        conv = operator.post(
            "/api/v1/conversations",
            json={"title": "Conversazione backup", "project_id": project["id"]},
            headers={**headers, "Idempotency-Key": str(uuid.uuid4())},
        )
        assert conv.status_code == 201, conv.text
        conv_id = str(conv.json()["id"])
        _make_provider(admin, headers)

        created = _api_backup(admin, headers, include_secrets=False, label="pulito")
        assert created.status_code == 202, created.text
        assert created.headers["content-type"].startswith("application/json")
        backup_id = str(created.json()["id"])
        assert created.json()["include_secrets"] is False
        assert created.json()["encrypted"] is False
        done = _wait_backup(admin, headers, backup_id)
        assert done["status"] == "completed", done
        assert done["size_bytes"] > 0
        assert len(str(done["sha256"])) == 64

        # Artefatto nello store controllato, 0600; directory 0700.
        artifact = _artifact(container, backup_id)
        assert artifact.is_file()
        assert stat.S_IMODE(artifact.stat().st_mode) == 0o600
        assert stat.S_IMODE(artifact.parent.stat().st_mode) == 0o700
        assert artifact.stat().st_size == done["size_bytes"]
        assert hashlib.sha256(artifact.read_bytes()).hexdigest() == done["sha256"]
        raw = artifact.read_bytes()
        # Backup non cifrato: nessun segreto, nessuna chiave/identità.
        assert SECRET.encode() not in raw
        assert TEST_PASSPHRASE.encode() not in raw
        assert b"server_identity" not in raw
        meta = json.loads((_backup_store(container) / f"{backup_id}.json").read_text("utf-8"))
        assert "passphrase" not in json.dumps(meta)

        clean = tmp_path / "clean-restore"
        restored = _api_restore(admin, headers, backup_id, target=clean)
        assert restored.status_code == 202, restored.text
        job = restored.json()
        restore_id = str(job["id"])
        assert restored.headers["Location"] == f"/api/v1/restores/{restore_id}"
        assert job["backup_id"] == backup_id
        assert job["status"] in ("queued", "running", "completed")
        final = _wait_restore(admin, headers, restore_id)
        assert final["status"] == "completed", final
        assert final["integrity_verified"] is True
        assert final["error"] is None
        assert final["target"] == str(clean.resolve())

        counts = _db_counts(clean)
        assert counts["integrity"] is True
        assert counts["projects"] >= 1
        assert counts["conversations"] >= 1
        assert counts["providers"] >= 1
        assert counts["credentials"] >= 1
        # Backup non cifrato: nessun segreto ripristinato e nessun vault/identità.
        assert counts["credential_secrets"] == 0
        assert not (clean / "vault.json").exists()
        assert not (clean / "server_identity.key").exists()

        # Il DB ripristinato è utilizzabile da un backend nuovo in directory pulita.
        restored_container = build_container(
            make_settings(tmp_path, data_dir=clean, config_dir=tmp_path / "config-restored"),
            configure_logs=False,
        )
        try:
            con = sqlite3.connect(clean / "myagentd.sqlite3")
            try:
                row = con.execute("SELECT name FROM projects WHERE id = ?", (project["id"],)).fetchone()
                assert row is not None and row[0] == "Progetto backup"
                conv_row = con.execute("SELECT title FROM conversations WHERE id = ?", (conv_id,)).fetchone()
                assert conv_row is not None and conv_row[0] == "Conversazione backup"
            finally:
                con.close()
        finally:
            restored_container.close()

        # Nessun segreto né passphrase nelle risposte/audit.
        with container.db.session() as session:
            from myagentd.db.models import AuditEvent

            audits = list(session.query(AuditEvent).all())
        audit_text = json.dumps([event.details for event in audits])
        assert "passphrase" not in audit_text.lower()
        assert SECRET not in audit_text
        assert any(event.action == "backup.created" for event in audits)
        assert any(event.action == "backup.completed" for event in audits)
        assert any(event.action == "backup.restore.requested" for event in audits)
        assert any(event.action == "backup.restore.completed" for event in audits)


# --------------------------------------------------------------------- cifrato + segreti
def test_encrypted_backup_secrets_and_restore(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("DEBUG")
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        _make_project(operator, headers, ws, name="Progetto segreti")
        provider_id, credential_id = _make_provider(admin, headers, secret=SECRET)

        created = _api_backup(
            admin, headers, include_secrets=True, passphrase=BACKUP_PASSPHRASE, label="segreti"
        )
        assert created.status_code == 202, created.text
        assert BACKUP_PASSPHRASE not in created.text
        backup_id = str(created.json()["id"])
        done = _wait_backup(admin, headers, backup_id)
        assert done["status"] == "completed", done
        assert done["include_secrets"] is True
        assert done["encrypted"] is True

        artifact = _artifact(container, backup_id)
        raw = artifact.read_bytes()
        assert BACKUP_PASSPHRASE.encode() not in raw
        assert SECRET.encode() not in raw
        assert TEST_PASSPHRASE.encode() not in raw
        meta_raw = (_backup_store(container) / f"{backup_id}.json").read_text("utf-8")
        assert BACKUP_PASSPHRASE not in meta_raw
        assert SECRET not in meta_raw

        # Metadati/risposte elenco non contengono segreti né passphrase.
        listing = admin.get("/api/v1/backups", headers=headers)
        assert listing.status_code == 200
        assert BACKUP_PASSPHRASE not in listing.text
        assert SECRET not in listing.text

        # Passphrase errata / mancante -> 409 restore_failed, nessun job accodato.
        wrong = _api_restore(
            admin, headers, backup_id, target=tmp_path / "wrong", passphrase="passphrase-sbagliata-999"
        )
        assert wrong.status_code == 409, wrong.text
        assert wrong.json()["code"] == "restore_failed"
        assert BACKUP_PASSPHRASE not in wrong.text
        missing = _api_restore(admin, headers, backup_id, target=tmp_path / "missing")
        assert missing.status_code == 409 and missing.json()["code"] == "restore_failed"
        assert not (tmp_path / "wrong").exists()
        assert not (tmp_path / "missing").exists()

        # Ripristino corretto in directory pulita.
        clean = tmp_path / "clean-secrets"
        restored = _api_restore(admin, headers, backup_id, target=clean, passphrase=BACKUP_PASSPHRASE)
        assert restored.status_code == 202, restored.text
        assert BACKUP_PASSPHRASE not in restored.text
        final = _wait_restore(admin, headers, str(restored.json()["id"]))
        assert final["status"] == "completed", final
        assert final["integrity_verified"] is True
        counts = _db_counts(clean)
        assert counts["credential_secrets"] == 1
        assert counts["providers"] >= 1
        assert (clean / "vault.json").is_file()
        assert (clean / "server_identity.key").is_file()
        assert stat.S_IMODE((clean / "vault.json").stat().st_mode) == 0o600
        assert stat.S_IMODE((clean / "server_identity.key").stat().st_mode) == 0o600

        # Il segreto è decifrabile con la passphrase del vault (backup completo).
        vault = Vault(
            vault_file=clean / "vault.json",
            mode="passphrase",
            passphrase=TEST_PASSPHRASE,
            argon2=Argon2Params(time_cost=1, memory_cost_kib=8192, parallelism=1),
        )
        con = sqlite3.connect(clean / "myagentd.sqlite3")
        try:
            row = con.execute(
                "SELECT workspace_id, provider_id, credential_id, version, kek_id, dek_wrap_nonce, "
                "wrapped_dek, nonce, ciphertext FROM credential_secrets WHERE credential_id = ?",
                (credential_id,),
            ).fetchone()
        finally:
            con.close()
        assert row is not None
        sealed = SealedSecret(
            kek_id=str(row[4]),
            dek_wrap_nonce=bytes(row[5]),
            wrapped_dek=bytes(row[6]),
            nonce=bytes(row[7]),
            ciphertext=bytes(row[8]),
        )
        plaintext = vault.unseal(
            sealed,
            workspace_id=str(row[0]),
            provider_id=str(row[1]),
            credential_id=str(row[2]),
            version=int(row[3]),
        )
        assert plaintext == SECRET
        assert provider_id == str(row[1])
        vault.close()

        # Log e audit non contengono né la passphrase né il segreto.
        with container.db.session() as session:
            from myagentd.db.models import AuditEvent

            audits = list(session.query(AuditEvent).all())
        audit_text = json.dumps([event.details for event in audits])
        assert BACKUP_PASSPHRASE not in caplog.text
        assert BACKUP_PASSPHRASE not in audit_text
        assert SECRET not in caplog.text
        assert SECRET not in audit_text
        assert any(event.action == "backup.restore.completed" for event in audits)


# --------------------------------------------------------------------- errori/validazione/integrità
def test_backup_restore_errors_integrity_and_path_safety(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        _make_project(operator, headers, ws, name="Progetto errori")
        # Due backup non cifrati.
        first = _api_backup(admin, headers, include_secrets=False)
        assert first.status_code == 202
        first_id = str(first.json()["id"])
        assert _wait_backup(admin, headers, first_id)["status"] == "completed"
        second = _api_backup(admin, headers, include_secrets=False)
        assert second.status_code == 202
        second_id = str(second.json()["id"])
        assert _wait_backup(admin, headers, second_id)["status"] == "completed"

        # Backup inesistente -> 404; id malformato -> 400; confirm false -> 400.
        missing = _api_restore(admin, headers, "bkp_inesistente", target=tmp_path / "x")
        assert missing.status_code == 404 and missing.json()["code"] == "not_found"
        malformed = _api_restore(admin, headers, "bkp..", target=tmp_path / "x")
        assert malformed.status_code == 400 and malformed.json()["code"] == "validation_error"
        not_confirmed = _api_restore(admin, headers, first_id, target=tmp_path / "x", confirm=False)
        assert not_confirmed.status_code == 400
        assert not_confirmed.json()["code"] == "validation_error"
        assert not (tmp_path / "x").exists()

        # Target: path traversal/relativo -> 400; directory attiva/backup/non vuota -> 409.
        traversal = _api_restore(admin, headers, first_id, target="../fuori")
        assert traversal.status_code == 400 and traversal.json()["code"] == "validation_error"
        relative = _api_restore(admin, headers, first_id, target="relativa")
        assert relative.status_code == 400 and relative.json()["code"] == "validation_error"
        active = _api_restore(admin, headers, first_id, target=container.paths.data_dir)
        assert active.status_code == 409 and active.json()["code"] == "restore_failed"
        store = _api_restore(admin, headers, first_id, target=_backup_store(container))
        assert store.status_code == 409 and store.json()["code"] == "restore_failed"
        non_empty = tmp_path / "non-vuota"
        non_empty.mkdir()
        (non_empty / "file.txt").write_text("occupato", encoding="utf-8")
        busy = _api_restore(admin, headers, first_id, target=non_empty)
        assert busy.status_code == 409 and busy.json()["code"] == "restore_failed"

        # Artefatto corrotto -> 409 restore_failed (checksum) e nessuna directory creata.
        artifact = _artifact(container, first_id)
        original = artifact.read_bytes()
        tampered = bytearray(original)
        tampered[-1] ^= 0xFF
        artifact.write_bytes(bytes(tampered))
        corrupt_target = tmp_path / "corrotto"
        corrupt = _api_restore(admin, headers, first_id, target=corrupt_target)
        assert corrupt.status_code == 409, corrupt.text
        assert corrupt.json()["code"] == "restore_failed"
        assert not corrupt_target.exists()
        artifact.write_bytes(original)

        # Artefatto di un altro backup -> 409 (identità/checksum non corrispondenti).
        other_target = tmp_path / "altro"
        swapped_artifact = _backup_store(container) / f"{second_id}.myagentbackup"
        second_artifact = swapped_artifact.read_bytes()
        swapped_artifact.write_bytes(original)
        wrong = _api_restore(admin, headers, second_id, target=other_target)
        assert wrong.status_code == 409, wrong.text
        assert wrong.json()["code"] == "restore_failed"
        assert not other_target.exists()
        swapped_artifact.write_bytes(second_artifact)

        # Il target esistente e vuoto è ammesso.
        empty = tmp_path / "vuota"
        empty.mkdir()
        ok = _api_restore(admin, headers, first_id, target=empty)
        assert ok.status_code == 202, ok.text
        assert _wait_restore(admin, headers, str(ok.json()["id"]))["status"] == "completed"
        assert _db_counts(empty)["integrity"] is True


def test_backup_captures_committed_state_with_open_wal_writer(tmp_path: Path) -> None:
    """Lo snapshot online legge lo stato committato anche con un writer WAL aperto."""

    with _env(tmp_path) as (container, _admin, operator, headers, ws):
        _make_project(operator, headers, ws, name="Progetto WAL")
        db_path = container.paths.db_path
        dest = tmp_path / "snap" / "snapshot.sqlite3"
        writer = sqlite3.connect(str(db_path), timeout=5.0)
        try:
            assert writer.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
            writer.execute("BEGIN IMMEDIATE")
            writer.execute(
                "INSERT INTO app_settings(key, value, version, updated_at) VALUES (?, ?, ?, ?)",
                ("non_committato", '"x"', 1, "2026-01-01 00:00:00"),
            )
            # Lo snapshot online non attende il writer e legge l'ultimo stato committato.
            snapshot_sqlite(db_path, dest, include_secrets=False)
        finally:
            writer.rollback()
            writer.close()
        con = sqlite3.connect(dest)
        try:
            assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            keys = {row[0] for row in con.execute("SELECT key FROM app_settings")}
            assert "non_committato" not in keys
            assert con.execute("SELECT count(*) FROM projects").fetchone()[0] >= 1
        finally:
            con.close()


# --------------------------------------------------------------------- idempotenza
def test_backup_and_restore_idempotency_optional(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        _make_project(operator, headers, ws, name="Progetto idem")
        key = str(uuid.uuid4())
        first = _api_backup(admin, headers, include_secrets=False, key=key)
        assert first.status_code == 202, first.text
        backup_id = str(first.json()["id"])
        assert _wait_backup(admin, headers, backup_id)["status"] == "completed"
        before = {item["id"] for item in admin.get("/api/v1/backups", headers=headers).json()["items"]}

        replay = _api_backup(admin, headers, include_secrets=False, key=key)
        assert replay.status_code == 202
        assert replay.json() == first.json()
        after = {item["id"] for item in admin.get("/api/v1/backups", headers=headers).json()["items"]}
        assert after == before

        conflict = _api_backup(admin, headers, include_secrets=False, label="diverso", key=key)
        assert conflict.status_code == 409
        assert conflict.json()["code"] == "idempotency_conflict"

        # Restore idempotente: stessa chiave + stesso body -> stesso job/Location, un solo job.
        restore_key = str(uuid.uuid4())
        clean = tmp_path / "clean-idem"
        first_restore = _api_restore(admin, headers, backup_id, target=clean, key=restore_key)
        assert first_restore.status_code == 202, first_restore.text
        job_id = str(first_restore.json()["id"])
        assert first_restore.headers["Location"] == f"/api/v1/restores/{job_id}"
        replay_restore = _api_restore(admin, headers, backup_id, target=clean, key=restore_key)
        assert replay_restore.status_code == 202
        assert replay_restore.json()["id"] == job_id
        assert replay_restore.headers["Location"] == first_restore.headers["Location"]
        restores_dir = _backup_store(container) / "restores"
        assert len(list(restores_dir.glob("*.json"))) == 1
        restore_conflict = _api_restore(admin, headers, backup_id, target=tmp_path / "altra", key=restore_key)
        assert restore_conflict.status_code == 409
        assert restore_conflict.json()["code"] == "idempotency_conflict"
        assert _wait_restore(admin, headers, job_id)["status"] == "completed"


# --------------------------------------------------------------------- admin-only
def test_backup_routes_admin_only_and_audience(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, _ws):
        tokens = pair_device(
            admin, operator, {"access_token": headers["Authorization"].split(" ", 1)[1]}, tag="bk"
        )
        operator_headers = bearer(tokens[1])
        assert operator_headers["Authorization"] != headers["Authorization"]

        # Listener operatore: le route admin non esistono (404, ADR-0012).
        assert (
            operator.post("/api/v1/backup", json={"include_secrets": False}, headers=headers).status_code
            == 404
        )
        assert operator.get("/api/v1/backups", headers=headers).status_code == 404
        assert (
            operator.post(
                "/api/v1/backups/bkp_x/restore", json={"confirm": True}, headers=headers
            ).status_code
            == 404
        )
        assert operator.get("/api/v1/restores/rst_x", headers=headers).status_code == 404
        for response in (
            operator.get("/api/v1/backups", headers=headers),
            operator.get("/api/v1/restores/rst_x", headers=headers),
        ):
            assert response.json()["code"] == "not_found"

        # Admin listener: senza token 401; token operatore (non admin) 403.
        assert admin.post("/api/v1/backup", json={"include_secrets": False}).status_code == 401
        denied = admin.post("/api/v1/backup", json={"include_secrets": False}, headers=operator_headers)
        assert denied.status_code == 403 and denied.json()["code"] == "forbidden"
        assert admin.get("/api/v1/backups", headers=operator_headers).status_code == 403
        assert (
            admin.post(
                "/api/v1/backups/bkp_x/restore", json={"confirm": True}, headers=operator_headers
            ).status_code
            == 403
        )
        assert admin.get("/api/v1/restores/rst_x", headers=operator_headers).status_code == 403
        # Nessun backup è stato creato dalle richieste negate.
        assert not _backup_store(container).exists() or not list(_backup_store(container).glob("*.json"))

        # Token admin sul listener operatore: 404.
        assert operator.get("/api/v1/backups", headers=headers).status_code == 404

        # Validazione richiesta (400) e idempotency opzionale non richiesta.
        no_flag = admin.post("/api/v1/backup", json={}, headers=headers)
        assert no_flag.status_code == 400 and no_flag.json()["code"] == "validation_error"
        no_pass = _api_backup(admin, headers, include_secrets=True)
        assert no_pass.status_code == 400 and no_pass.json()["code"] == "validation_error"
        bad_pass = _api_backup(admin, headers, include_secrets=False, passphrase=BACKUP_PASSPHRASE)
        assert bad_pass.status_code == 400 and bad_pass.json()["code"] == "validation_error"


# --------------------------------------------------------------------- CLI headless
def test_cli_backup_and_restore_clean_directory(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws, name="Progetto CLI")
        conv = operator.post(
            "/api/v1/conversations",
            json={"title": "Conversazione CLI", "project_id": project["id"]},
            headers={**headers, "Idempotency-Key": str(uuid.uuid4())},
        )
        assert conv.status_code == 201
        _make_provider(admin, headers)
        data_dir = str(container.settings.data_dir)
        config_dir = str(container.settings.config_dir)

        code = main(["backup", "--data-dir", data_dir, "--config-dir", config_dir, "--label", "cli"])
        assert code == EXIT_OK
        report = json.loads(capsys.readouterr().out)
        assert report["status"] == "completed"
        assert report["include_secrets"] is False and report["encrypted"] is False
        artifact = Path(report["artifact_path"])
        assert artifact.is_file()
        assert stat.S_IMODE(artifact.stat().st_mode) == 0o600
        assert len(report["sha256"]) == 64
        assert report["artifact_path"].startswith(data_dir)

        # Ripristino CLI da file in directory pulita.
        clean = tmp_path / "clean-cli"
        code = main(["restore", str(artifact), "--target", str(clean), "--data-dir", data_dir])
        assert code == EXIT_OK
        out = capsys.readouterr()
        restored = json.loads(out.out)
        assert restored["status"] == "completed" and restored["target"] == str(clean.resolve())
        assert restored["integrity_verified"] is True
        assert restored["backup_id"] == report["id"]
        counts = _db_counts(clean)
        assert counts["integrity"] is True
        assert counts["projects"] >= 1 and counts["conversations"] >= 1
        assert counts["credential_secrets"] == 0
        assert not (clean / "vault.json").exists()

        # Ripristino CLI per backup_id (dallo store) in un'altra directory pulita.
        clean2 = tmp_path / "clean-cli-id"
        code = main(["restore", report["id"], "--target", str(clean2), "--data-dir", data_dir])
        assert code == EXIT_OK
        assert json.loads(capsys.readouterr().out)["status"] == "completed"
        assert _db_counts(clean2)["projects"] >= 1

        # Target non vuoto: rifiutato senza --force, sovrascrittura esplicita con --force.
        marker = clean2 / "altro.txt"
        marker.write_text("resta", encoding="utf-8")
        code = main(["restore", report["id"], "--target", str(clean2), "--data-dir", data_dir])
        assert code == EXIT_ERROR
        assert "non vuoto" in capsys.readouterr().err
        code = main(["restore", report["id"], "--target", str(clean2), "--data-dir", data_dir, "--force"])
        assert code == EXIT_OK
        assert json.loads(capsys.readouterr().out)["status"] == "completed"
        assert marker.exists()

        # Backup cifrato via CLI: passphrase da file (mai in argv), export in --output-dir.
        pass_file = tmp_path / "backup-pass.txt"
        pass_file.write_text(BACKUP_PASSPHRASE, encoding="utf-8")
        pass_file.chmod(0o600)
        export_dir = tmp_path / "export"
        code = main(
            [
                "backup",
                "--data-dir",
                data_dir,
                "--config-dir",
                config_dir,
                "--include-secrets",
                "--passphrase-file",
                str(pass_file),
                "--output-dir",
                str(export_dir),
            ]
        )
        assert code == EXIT_OK
        captured = capsys.readouterr()
        assert BACKUP_PASSPHRASE not in captured.out and BACKUP_PASSPHRASE not in captured.err
        encrypted_report = json.loads(captured.out)
        assert encrypted_report["include_secrets"] is True and encrypted_report["encrypted"] is True
        assert SECRET not in Path(encrypted_report["artifact_path"]).read_text("latin-1", errors="ignore")
        exported = Path(encrypted_report["export_path"])
        assert exported.is_file() and stat.S_IMODE(exported.stat().st_mode) == 0o600
        assert exported.read_bytes() == Path(encrypted_report["artifact_path"]).read_bytes()

        # Restore cifrato: senza passphrase fallisce; con env/`--passphrase-file` riesce.
        clean3 = tmp_path / "clean-cli-enc"
        monkeypatch.delenv("MYAGENTD_BACKUP_PASSPHRASE", raising=False)
        code = main(["restore", str(exported), "--target", str(clean3), "--data-dir", data_dir])
        assert code == EXIT_ERROR
        assert "passphrase" in capsys.readouterr().err
        assert not clean3.exists()
        code = main(
            [
                "restore",
                str(exported),
                "--target",
                str(clean3),
                "--data-dir",
                data_dir,
                "--passphrase-file",
                str(pass_file),
            ]
        )
        assert code == EXIT_OK
        captured = capsys.readouterr()
        assert BACKUP_PASSPHRASE not in captured.out and BACKUP_PASSPHRASE not in captured.err
        assert json.loads(captured.out)["status"] == "completed"
        assert (clean3 / "vault.json").is_file()
        assert _db_counts(clean3)["credential_secrets"] == 1

        # Passphrase da env per il backup; --include-secrets senza passphrase -> usage.
        pass_file.unlink()
        monkeypatch.setenv("MYAGENTD_BACKUP_PASSPHRASE", BACKUP_PASSPHRASE)
        code = main(["backup", "--data-dir", data_dir, "--include-secrets"])
        assert code == EXIT_OK
        assert BACKUP_PASSPHRASE not in capsys.readouterr().out
        monkeypatch.delenv("MYAGENTD_BACKUP_PASSPHRASE", raising=False)
        code = main(["backup", "--data-dir", data_dir, "--include-secrets"])
        assert code == EXIT_USAGE
        assert "passphrase" in capsys.readouterr().err

        # La passphrase non è mai in argv.
        from myagentd.cli.main import build_parser

        with pytest.raises(SystemExit):
            build_parser().parse_args(["backup", "--passphrase", BACKUP_PASSPHRASE])

        # Nessun segreto/passphrase nei file di stato né nel DB.
        for path in _backup_store(container).rglob("*"):
            if path.is_file():
                content = path.read_bytes()
                assert BACKUP_PASSPHRASE.encode() not in content
                assert SECRET.encode() not in content
        db_bytes = container.paths.db_path.read_bytes()
        assert BACKUP_PASSPHRASE.encode() not in db_bytes
        assert SECRET.encode() not in db_bytes


# --------------------------------------------------------------------- config + elenco
def test_backup_config_non_segreta_e_esclusioni(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        _make_project(operator, headers, ws, name="Progetto config")
        config_dir = Path(container.paths.config_dir)
        (config_dir / "settings.json").write_text('{"tema": "scuro"}', encoding="utf-8")
        (config_dir / "sub").mkdir()
        (config_dir / "sub" / "regole.yaml").write_text("regole: 1\n", encoding="utf-8")
        (config_dir / ".env").write_text("CHIAVE=SUPERSECRETO-CONFIG", encoding="utf-8")
        (config_dir / "privata.pem").write_text("-----BEGIN PRIVATE KEY-----", encoding="utf-8")
        outside = tmp_path / "fuori.txt"
        outside.write_text("non seguire", encoding="utf-8")
        (config_dir / "link.txt").symlink_to(outside)

        created = _api_backup(admin, headers, include_secrets=False)
        assert created.status_code == 202
        backup_id = str(created.json()["id"])
        done = _wait_backup(admin, headers, backup_id)
        assert done["status"] == "completed", done
        raw = _artifact(container, backup_id).read_bytes()
        assert b"SUPERSECRETO-CONFIG" not in raw
        assert b"BEGIN PRIVATE KEY" not in raw
        assert b"non seguire" not in raw

        clean = tmp_path / "clean-config"
        restored = _api_restore(admin, headers, backup_id, target=clean)
        assert restored.status_code == 202, restored.text
        assert _wait_restore(admin, headers, str(restored.json()["id"]))["status"] == "completed"
        restored_config = clean / "config"
        assert (restored_config / "settings.json").read_text("utf-8") == '{"tema": "scuro"}'
        assert (restored_config / "sub" / "regole.yaml").read_text("utf-8") == "regole: 1\n"
        assert not (restored_config / ".env").exists()
        assert not (restored_config / "privata.pem").exists()
        assert not (restored_config / "link.txt").exists()
        assert stat.S_IMODE((restored_config / "settings.json").stat().st_mode) == 0o600
        assert stat.S_IMODE((restored_config / "sub").stat().st_mode) == 0o700


def test_list_backups_filter_and_pagination(tmp_path: Path) -> None:
    with _env(tmp_path) as (_container, admin, operator, headers, ws):
        _make_project(operator, headers, ws, name="Progetto pagine")
        ids = []
        for index in range(3):
            created = _api_backup(admin, headers, include_secrets=False, label=f"b{index}")
            assert created.status_code == 202, created.text
            backup_id = str(created.json()["id"])
            ids.append(backup_id)
            assert _wait_backup(admin, headers, backup_id)["status"] == "completed"

        bad_status = admin.get("/api/v1/backups", headers=headers, params={"status": "boh"})
        assert bad_status.status_code == 400 and bad_status.json()["code"] == "validation_error"
        bad_cursor = admin.get("/api/v1/backups", headers=headers, params={"after": "non-valido"})
        assert bad_cursor.status_code == 400 and bad_cursor.json()["code"] == "validation_error"

        seen: list[str] = []
        after: str | None = None
        for _ in range(5):
            params: dict[str, Any] = {"status": "completed", "limit": 1}
            if after:
                params["after"] = after
            page = admin.get("/api/v1/backups", headers=headers, params=params)
            assert page.status_code == 200, page.text
            body = page.json()
            assert len(body["items"]) == 1
            seen.append(str(body["items"][0]["id"]))
            after = body["next_cursor"]
            if after is None:
                break
        assert set(seen) == set(ids)
        assert seen == sorted(seen, reverse=True)  # created_at DESC, id DESC
        only_completed = admin.get("/api/v1/backups", headers=headers, params={"status": "failed"})
        assert only_completed.status_code == 200
        assert all(item["status"] == "failed" for item in only_completed.json()["items"])
