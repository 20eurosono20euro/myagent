"""Integrazione vault + DB: ciphertext su disco, AAD, rotazione, fail-closed."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from myagentd.core.container import AppContainer, build_container
from myagentd.core.redaction import REDACTED, fingerprint_secret
from myagentd.db.models import Credential, CredentialSecret
from myagentd.db.repositories import (
    CredentialRepository,
    ProviderRepository,
    WorkspaceRepository,
)
from myagentd.secrets.crypto import SealedSecret
from myagentd.secrets.errors import VaultDecryptError, VaultLockedError
from myagentd.secrets.repository import CredentialSecretRepository
from sqlalchemy import func, select

from conftest import make_settings

SECRET_1 = "sk-live-AAA-0123456789abcdef"
SECRET_2 = "sk-live-BBB-fedcba9876543210"
SECRET_3 = "sk-live-CCC-1122334455667788"


def _iso_credential(container: AppContainer, *, label: str = "chiave 1", secret: str = SECRET_1) -> str:
    with container.db.session() as session:
        ws = WorkspaceRepository(session).get_or_create_local()
        provider = ProviderRepository(session).create(
            workspace_id=ws.id, name=f"OpenAI {label}", kind="openai"
        )
        credential = CredentialRepository(session).create(
            workspace_id=ws.id,
            provider_id=provider.id,
            label=label,
            masked="sk-…cdef",
            fingerprint=fingerprint_secret(secret),
        )
        return credential.id


def _store(container: AppContainer, credential_id: str, secret: str = SECRET_1) -> None:
    with container.db.session() as session:
        credential = session.get(Credential, credential_id)
        assert credential is not None
        CredentialSecretRepository(session, container.vault).store(
            workspace_id=credential.workspace_id,
            provider_id=credential.provider_id,
            credential_id=credential.id,
            plaintext=secret,
        )


def _reveal(container: AppContainer, credential_id: str, version: int | None = None) -> str:
    with container.db.session() as session:
        credential = session.get(Credential, credential_id)
        assert credential is not None
        return CredentialSecretRepository(session, container.vault).reveal(
            workspace_id=credential.workspace_id,
            provider_id=credential.provider_id,
            credential_id=credential.id,
            version=version,
        )


def test_store_reveal_no_plaintext_on_disk(container: AppContainer) -> None:
    credential_id = _iso_credential(container)
    _store(container, credential_id)
    assert _reveal(container, credential_id) == SECRET_1

    with container.db.session() as session:
        row = session.scalars(select(CredentialSecret)).one()
        assert row.ciphertext != SECRET_1.encode()
        assert SECRET_1.encode() not in row.ciphertext
        assert len(row.nonce) == 12
        assert len(row.wrapped_dek) >= 32 + 16
        assert row.kek_id == container.vault.active_kek_id
        assert session.get(Credential, credential_id).secret_version == 1  # type: ignore[union-attr]

    # Il segreto è registrato nel redactor del container
    assert container.redactor.redact_text(f"chiave: {SECRET_1}") == f"chiave: {REDACTED}"

    # Dopo checkpoint WAL il file DB non contiene il plaintext
    con = sqlite3.connect(container.db.db_path)
    try:
        con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally:
        con.close()
    for candidate in (
        container.db.db_path,
        Path(f"{container.db.db_path}-wal"),
        container.paths.vault_file,
    ):
        if candidate.exists():
            assert SECRET_1.encode() not in candidate.read_bytes()
            assert b"AAA-0123456789" not in candidate.read_bytes()


def test_wrong_context_and_forged_row_are_rejected(container: AppContainer) -> None:
    credential_1 = _iso_credential(container, label="chiave 1")
    _store(container, credential_1)

    with container.db.session() as session:
        ws = WorkspaceRepository(session).get_or_create_local()
        cred_1 = session.get(Credential, credential_1)
        assert cred_1 is not None
        row = session.scalars(select(CredentialSecret)).one()
        cred_2 = CredentialRepository(session).create(
            workspace_id=ws.id,
            provider_id=cred_1.provider_id,
            label="chiave 2",
            masked="sk-…aaaa",
            fingerprint="sha256:aaaaaaaaaaaaaaaa",
        )
        # Copia il ciphertext su un'altra credenziale: l'AAD non corrisponde.
        session.add(
            CredentialSecret(
                workspace_id=row.workspace_id,
                provider_id=row.provider_id,
                credential_id=cred_2.id,
                version=1,
                kek_id=row.kek_id,
                dek_wrap_nonce=row.dek_wrap_nonce,
                wrapped_dek=row.wrapped_dek,
                nonce=row.nonce,
                ciphertext=row.ciphertext,
            )
        )
        session.flush()
        repo = CredentialSecretRepository(session, container.vault)
        with pytest.raises(VaultDecryptError):
            repo.reveal(
                workspace_id=ws.id,
                provider_id=cred_1.provider_id,
                credential_id=cred_2.id,
            )
        # Workspace o provider sbagliati nella richiesta vengono rifiutati
        with pytest.raises(VaultDecryptError):
            repo.reveal(
                workspace_id="ws_altro",
                provider_id=cred_1.provider_id,
                credential_id=cred_1.id,
            )
        with pytest.raises(VaultDecryptError):
            repo.reveal(
                workspace_id=ws.id,
                provider_id="prov_altro",
                credential_id=cred_1.id,
            )
        with pytest.raises(LookupError):
            repo.reveal(
                workspace_id=ws.id,
                provider_id=cred_1.provider_id,
                credential_id="cred_inesistente",
            )


def test_rotate_secret_versions(container: AppContainer) -> None:
    credential_id = _iso_credential(container)
    _store(container, credential_id, SECRET_1)
    with container.db.session() as session:
        cred = session.get(Credential, credential_id)
        assert cred is not None
        repo = CredentialSecretRepository(session, container.vault)
        new_version = repo.rotate_secret(
            workspace_id=cred.workspace_id,
            provider_id=cred.provider_id,
            credential_id=credential_id,
            new_plaintext=SECRET_2,
        )
        assert new_version == 2
        assert cred.secret_version == 2
        with pytest.raises(ValueError):
            repo.store(
                workspace_id=cred.workspace_id,
                provider_id=cred.provider_id,
                credential_id=credential_id,
                plaintext=SECRET_3,
                version=2,
            )

    assert _reveal(container, credential_id) == SECRET_2
    assert _reveal(container, credential_id, version=2) == SECRET_2
    assert _reveal(container, credential_id, version=1) == SECRET_1
    with pytest.raises(LookupError):
        _reveal(container, credential_id, version=99)

    # Entrambe le versioni restano cifrate nel DB
    with container.db.session() as session:
        rows = list(session.scalars(select(CredentialSecret)))
        assert sorted(row.version for row in rows) == [1, 2]
        assert all(SECRET_1.encode() not in row.ciphertext for row in rows)
        assert all(SECRET_2.encode() not in row.ciphertext for row in rows)


def test_delete_secret(container: AppContainer) -> None:
    credential_id = _iso_credential(container)
    _store(container, credential_id)
    with container.db.session() as session:
        cred = session.get(Credential, credential_id)
        assert cred is not None
        repo = CredentialSecretRepository(session, container.vault)
        assert repo.delete(credential_id) == 1
        assert repo.delete(credential_id) == 0
    with pytest.raises(LookupError):
        _reveal(container, credential_id)


def test_rotate_kek_rewraps_all_rows(container: AppContainer) -> None:
    cred_1 = _iso_credential(container, label="chiave 1", secret=SECRET_1)
    cred_2 = _iso_credential(container, label="chiave 2", secret=SECRET_2)
    _store(container, cred_1, SECRET_1)
    _store(container, cred_2, SECRET_2)

    with container.db.session() as session:
        old_rows = {row.credential_id: row for row in session.scalars(select(CredentialSecret))}
        old_kek_id = container.vault.active_kek_id
        old_sealed = SealedSecret(
            kek_id=old_rows[cred_1].kek_id,
            dek_wrap_nonce=bytes(old_rows[cred_1].dek_wrap_nonce),
            wrapped_dek=bytes(old_rows[cred_1].wrapped_dek),
            nonce=bytes(old_rows[cred_1].nonce),
            ciphertext=bytes(old_rows[cred_1].ciphertext),
        )
        old_ciphertexts = {key: bytes(row.ciphertext) for key, row in old_rows.items()}
        new_kek_id = CredentialSecretRepository(session, container.vault).rotate_kek()

        assert old_kek_id is not None and new_kek_id != old_kek_id
        assert container.vault.metadata_keys() == [new_kek_id]
        rows = {row.credential_id: row for row in session.scalars(select(CredentialSecret))}
        for key, row in rows.items():
            assert row.kek_id == new_kek_id
            assert bytes(row.ciphertext) == old_ciphertexts[key]  # DEK riusata, ciphertext intatto
        # La vecchia KEK è stata ritirata: i vecchi sealed non sono più decifrabili
        with pytest.raises(VaultLockedError):
            container.vault.unseal(
                old_sealed,
                workspace_id="ws_local",
                provider_id="prov_x",
                credential_id=cred_1,
                version=1,
            )

    assert _reveal(container, cred_1) == SECRET_1
    assert _reveal(container, cred_2) == SECRET_2


def test_locked_vault_cannot_store_and_leaves_no_row(tmp_path: Path) -> None:
    unlocked_settings = make_settings(tmp_path)
    first = build_container(unlocked_settings, configure_logs=False)
    credential_id = _iso_credential(first, secret=SECRET_1)
    first.close()

    locked_settings = make_settings(tmp_path, vault_passphrase=None, vault_mode="passphrase")
    locked = build_container(locked_settings, configure_logs=False)
    try:
        assert not locked.vault.is_unlocked
        with locked.db.session() as session:
            cred = session.get(Credential, credential_id)
            assert cred is not None
            repo = CredentialSecretRepository(session, locked.vault)
            with pytest.raises(VaultLockedError):
                repo.store(
                    workspace_id=cred.workspace_id,
                    provider_id=cred.provider_id,
                    credential_id=cred.id,
                    plaintext=SECRET_1,
                )
        with locked.db.session() as session:
            assert session.scalar(select(func.count()).select_from(CredentialSecret)) == 0
    finally:
        locked.close()


def test_missing_secret_raises_lookup(container: AppContainer) -> None:
    credential_id = _iso_credential(container)
    with pytest.raises(LookupError):
        _reveal(container, credential_id)
