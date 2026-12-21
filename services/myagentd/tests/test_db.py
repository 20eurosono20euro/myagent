"""DB: PRAGMA SQLite, migrazioni Alembic, repository, audit hash chain."""

from __future__ import annotations

import hashlib
import itertools
import json
import sqlite3
import stat
from pathlib import Path

import pytest
from alembic import command as alembic_command
from myagentd.db.engine import Database
from myagentd.db.migrate import (
    build_alembic_config,
    current_revision,
    downgrade_to,
    head_revision,
    upgrade_to_head,
)
from myagentd.db.models import (
    AuditEvent,
    Credential,
    CredentialSecret,
    EventRecord,
    Message,
    Run,
    Workspace,
)
from myagentd.db.repositories import (
    LOCAL_WORKSPACE_ID,
    AuditRepository,
    CredentialRepository,
    EventRepository,
    ProviderRepository,
    QuotaGroupRepository,
    WorkspaceRepository,
)
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

EXPECTED_TABLES = {
    "agents",
    "api_tokens",
    "app_settings",
    "approvals",
    "artifacts",
    "audit_events",
    "conversations",
    "credential_secrets",
    "credentials",
    "device_sessions",
    "devices",
    "events",
    "idempotency_keys",
    "messages",
    "models",
    "pairing_requests",
    "projects",
    "providers",
    "quota_groups",
    "workspace_checkpoints",
    "run_steps",
    "runs",
    "team_members",
    "teams",
    "usage_events",
    "workflows",
    "workspaces",
}


def _tables(db_path: Path) -> set[str]:
    con = sqlite3.connect(db_path)
    try:
        # Le tabelle shadow di FTS5 (conversation_fts*) non sono modelli SQLAlchemy.
        return {
            row[0]
            for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")
            if not row[0].startswith("conversation_fts")
        }
    finally:
        con.close()


def _pragmas(db: Database) -> dict[str, object]:
    with db.engine.connect() as connection:
        return {
            "journal_mode": connection.exec_driver_sql("PRAGMA journal_mode").scalar(),
            "foreign_keys": connection.exec_driver_sql("PRAGMA foreign_keys").scalar(),
            "busy_timeout": connection.exec_driver_sql("PRAGMA busy_timeout").scalar(),
            "synchronous": connection.exec_driver_sql("PRAGMA synchronous").scalar(),
        }


# ------------------------------------------------------------------- migrazioni
def test_migration_upgrade_downgrade(tmp_path: Path) -> None:
    db_path = tmp_path / "data" / "myagentd.sqlite3"
    assert current_revision(db_path) is None  # DB non esiste ancora

    upgrade_to_head(db_path)
    assert db_path.exists()
    assert current_revision(db_path) == head_revision()
    tables = _tables(db_path) - {"alembic_version"}
    assert tables == EXPECTED_TABLES

    # La tabella virtuale FTS5 esiste ed è utilizzabile
    con = sqlite3.connect(db_path)
    try:
        fts_tables = [
            row[0]
            for row in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'conversation_fts%'"
            )
        ]
        assert "conversation_fts" in fts_tables
        con.execute(
            "INSERT INTO conversation_fts(conversation_id, message_id, content) VALUES ('conv_x','msg_x','ciao mondo')"
        )
        found = [
            row[0]
            for row in con.execute(
                "SELECT conversation_id FROM conversation_fts WHERE conversation_fts MATCH 'mondo'"
            )
        ]
        assert found == ["conv_x"]
    finally:
        con.close()

    # Idempotente
    upgrade_to_head(db_path)
    assert current_revision(db_path) == head_revision()

    downgrade_to(db_path, "base")
    assert current_revision(db_path) is None
    assert _tables(db_path) - {"alembic_version"} == set()

    upgrade_to_head(db_path)
    assert current_revision(db_path) == head_revision()


def test_models_match_migration_without_drift(tmp_path: Path) -> None:
    db_path = tmp_path / "myagentd.sqlite3"
    upgrade_to_head(db_path)
    # `alembic check` fallisce se i modelli differiscono dallo schema migrato.
    alembic_command.check(build_alembic_config(db_path))


def test_default_values_and_timestamps(tmp_path: Path) -> None:
    db_path = tmp_path / "myagentd.sqlite3"
    upgrade_to_head(db_path)
    db = Database(db_path)
    try:
        with db.session() as session:
            workspace = WorkspaceRepository(session).get_or_create_local()
            assert workspace.id == LOCAL_WORKSPACE_ID
            provider = ProviderRepository(session).create(
                workspace_id=workspace.id, name="OpenAI", kind="openai"
            )
            provider_id = provider.id
            created_at = provider.created_at
            assert created_at.tzinfo is not None
        with db.session() as session:
            stored = ProviderRepository(session).get(provider_id)
            assert stored is not None
            assert stored.enabled is True
            assert stored.strategy == "priority"
            assert stored.health == "unknown"
            assert stored.adapter_options == {}
            assert stored.version == 1
            assert stored.updated_at.tzinfo is not None
    finally:
        db.dispose()


# ------------------------------------------------------------------- engine
def test_pragmas_and_permissions(tmp_path: Path) -> None:
    db_path = tmp_path / "data" / "test.sqlite3"
    db = Database(db_path, busy_timeout_ms=4321, synchronous="FULL")
    try:
        pragmas = _pragmas(db)
        assert pragmas["journal_mode"] == "wal"
        assert pragmas["foreign_keys"] == 1
        assert pragmas["busy_timeout"] == 4321
        assert pragmas["synchronous"] == 2
        assert stat.S_IMODE(db_path.stat().st_mode) == 0o600
        assert stat.S_IMODE(db_path.parent.stat().st_mode) == 0o700
        assert db.ping() is True
    finally:
        db.dispose()


def test_foreign_keys_are_enforced(tmp_path: Path) -> None:
    db_path = tmp_path / "myagentd.sqlite3"
    upgrade_to_head(db_path)
    db = Database(db_path)
    try:
        with pytest.raises(IntegrityError), db.session() as session:
            session.add(
                Credential(
                    workspace_id="ws_local",
                    provider_id="prov_inesistente",
                    label="x",
                    masked="sk-…",
                    fingerprint="sha256:0000",
                )
            )
        # La sessione fallita non lascia righe orfane
        with db.session() as session:
            count = session.scalar(select(func.count()).select_from(Credential))
            assert count == 0
    finally:
        db.dispose()


def test_session_rollback_on_error(tmp_path: Path) -> None:
    db_path = tmp_path / "myagentd.sqlite3"
    upgrade_to_head(db_path)
    db = Database(db_path)
    try:
        with pytest.raises(RuntimeError), db.session() as session:
            WorkspaceRepository(session).get_or_create_local()
            raise RuntimeError("operazione fallita")
        with db.session() as session:
            assert session.get(Workspace, LOCAL_WORKSPACE_ID) is None
    finally:
        db.dispose()


# ------------------------------------------------------------------- repository
def test_workspace_seed_idempotent(tmp_path: Path) -> None:
    db_path = tmp_path / "myagentd.sqlite3"
    upgrade_to_head(db_path)
    db = Database(db_path)
    try:
        with db.session() as session:
            repo = WorkspaceRepository(session)
            first = repo.get_or_create_local()
            second = repo.get_or_create_local()
            assert first.id == second.id == LOCAL_WORKSPACE_ID
            assert first.name == "Workspace locale"
    finally:
        db.dispose()


def test_provider_credential_quota_repositories(tmp_path: Path) -> None:
    db_path = tmp_path / "myagentd.sqlite3"
    upgrade_to_head(db_path)
    db = Database(db_path)
    try:
        with db.session() as session:
            ws = WorkspaceRepository(session).get_or_create_local()
            group = QuotaGroupRepository(session).create(
                workspace_id=ws.id, name="OpenAI personale", rpm_limit=60, tpm_limit=100_000
            )
            provider = ProviderRepository(session).create(
                workspace_id=ws.id,
                name="OpenAI",
                kind="openai",
                base_url="https://api.openai.com/v1",
                strategy="round_robin",
            )
            assert provider.base_url == "https://api.openai.com/v1"
            creds = CredentialRepository(session)
            cred = creds.create(
                workspace_id=ws.id,
                provider_id=provider.id,
                label="chiave ufficio",
                masked="sk-…1234",
                fingerprint="sha256:abcd",
                priority=10,
                weight=2,
                quota_group_id=group.id,
            )
            assert creds.next_secret_version(cred.id) == 2
            assert [c.id for c in creds.list_for_provider(provider.id)] == [cred.id]
            assert [p.id for p in ProviderRepository(session).list_all()] == [provider.id]
    finally:
        db.dispose()


def test_audit_hash_chain(tmp_path: Path) -> None:
    db_path = tmp_path / "myagentd.sqlite3"
    upgrade_to_head(db_path)
    db = Database(db_path)
    try:
        with db.session() as session:
            ws = WorkspaceRepository(session).get_or_create_local()
            audit = AuditRepository(session)
            events = [
                audit.append(
                    workspace_id=ws.id,
                    actor_type="device",
                    actor_id="dev_1",
                    action="provider.created",
                    target_type="provider",
                    target_id="prov_1",
                    details={"name": "OpenAI"},
                ),
                audit.append(
                    workspace_id=ws.id,
                    actor_type="device",
                    actor_id="dev_1",
                    action="credential.created",
                    target_type="credential",
                    target_id="cred_1",
                ),
                audit.append(
                    workspace_id=ws.id,
                    actor_type="admin",
                    actor_id="dev_local",
                    action="vault.rotated",
                    details={"note": "rotazione"},
                ),
            ]
            assert events[0].prev_hash == AuditRepository.GENESIS_HASH
            for previous, current in itertools.pairwise(events):
                assert current.prev_hash == previous.hash
            # Ricalcolo indipendente della catena
            prev = AuditRepository.GENESIS_HASH
            for event in events:
                payload = json.dumps(
                    {
                        "id": event.id,
                        "workspace_id": event.workspace_id,
                        "actor_type": event.actor_type,
                        "actor_id": event.actor_id,
                        "action": event.action,
                        "target_type": event.target_type,
                        "target_id": event.target_id,
                        "details": event.details,
                    },
                    sort_keys=True,
                    separators=(",", ":"),
                    ensure_ascii=False,
                )
                expected = hashlib.sha256(f"{prev}:{payload}".encode()).hexdigest()
                assert event.hash == expected
                prev = expected
            assert session.scalar(select(func.count()).select_from(AuditEvent)) == 3
    finally:
        db.dispose()


def test_event_repository_monotonic_seq(tmp_path: Path) -> None:
    db_path = tmp_path / "myagentd.sqlite3"
    upgrade_to_head(db_path)
    db = Database(db_path)
    try:
        with db.session() as session:
            ws = WorkspaceRepository(session).get_or_create_local()
            events = EventRepository(session)
            first = events.append(workspace_id=ws.id, type="run.status", data={"status": "queued"})
            second = events.append(
                workspace_id=ws.id,
                type="message.delta",
                data={"delta": "ciao"},
                run_id="run_1",
                conversation_id="conv_1",
            )
            assert second.seq > first.seq
            assert events.latest_seq() == second.seq
            assert session.scalar(select(func.count()).select_from(EventRecord)) == 2
    finally:
        db.dispose()


def test_unique_constraints(tmp_path: Path) -> None:
    db_path = tmp_path / "myagentd.sqlite3"
    upgrade_to_head(db_path)
    db = Database(db_path)
    try:
        with db.session() as session:
            ws = WorkspaceRepository(session).get_or_create_local()
            ProviderRepository(session).create(workspace_id=ws.id, name="OpenAI", kind="openai")
        with pytest.raises(IntegrityError), db.session() as session:
            ProviderRepository(session).create(workspace_id=ws.id, name="OpenAI", kind="openai")
        # Message: (conversation_id, client_message_id) univoco, ma più NULL ammessi
        with db.session() as session:
            from myagentd.db.models import Conversation

            conv = Conversation(workspace_id=LOCAL_WORKSPACE_ID, title="c")
            session.add(conv)
            session.flush()
            session.add_all(
                [
                    Message(conversation_id=conv.id, role="user", content=[], seq=1),
                    Message(conversation_id=conv.id, role="assistant", content=[], seq=2),
                ]
            )
    finally:
        db.dispose()


def test_secret_columns_never_plaintext_in_json(tmp_path: Path) -> None:
    db_path = tmp_path / "myagentd.sqlite3"
    upgrade_to_head(db_path)
    db = Database(db_path)
    try:
        with db.session() as session:
            ws = WorkspaceRepository(session).get_or_create_local()
            provider = ProviderRepository(session).create(workspace_id=ws.id, name="OpenAI", kind="openai")
            cred = CredentialRepository(session).create(
                workspace_id=ws.id, provider_id=provider.id, label="k", masked="sk-…", fingerprint="sha256:1"
            )
            session.add(
                CredentialSecret(
                    workspace_id=ws.id,
                    provider_id=provider.id,
                    credential_id=cred.id,
                    version=1,
                    kek_id="kek_1",
                    dek_wrap_nonce=b"n" * 12,
                    wrapped_dek=b"w" * 44,
                    nonce=b"n" * 12,
                    ciphertext=b"c" * 64,
                )
            )
            run = Run(workspace_id=ws.id, kind="agent", status="queued", mode="chat")
            session.add(run)
        raw = db_path.read_bytes()
        assert b"credential_secrets" in raw
        assert b"sk-" not in raw
    finally:
        db.dispose()
