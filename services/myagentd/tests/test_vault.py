"""Vault: crittografia envelope, AAD, passphrase Argon2id, keyring, rotazione.

Nessun segreto reale: passphrase e "provider key" sono stringhe di test.
"""

from __future__ import annotations

import json
import stat
from pathlib import Path
from typing import Any

import pytest
from myagentd.core.redaction import REDACTED, Redactor
from myagentd.secrets.crypto import SealedSecret, credential_aad
from myagentd.secrets.errors import (
    VaultAuthError,
    VaultCorruptError,
    VaultDecryptError,
    VaultError,
    VaultLockedError,
    VaultUnavailableError,
)
from myagentd.secrets.vault import Argon2Params, Vault, VaultState

FAST = Argon2Params(time_cost=1, memory_cost_kib=8192, parallelism=1)
PASS = "passphrase-di-prova-abbastanza-lunga"
SECRET_A = "provider-key-AAA-1234567890"
SECRET_B = "provider-key-BBB-0987654321"
CTX: dict[str, Any] = {
    "workspace_id": "ws_local",
    "provider_id": "prov_1",
    "credential_id": "cred_1",
    "version": 1,
}


class FakeKeyring:
    def __init__(self, *, available: bool = True) -> None:
        self.available = available
        self.store: dict[tuple[str, str], str] = {}

    def get_password(self, service: str, username: str) -> str | None:
        if not self.available:
            raise RuntimeError("keyring non disponibile")
        return self.store.get((service, username))

    def set_password(self, service: str, username: str, password: str) -> None:
        if not self.available:
            raise RuntimeError("keyring non disponibile")
        self.store[(service, username)] = password

    def delete_password(self, service: str, username: str) -> None:
        if not self.available:
            raise RuntimeError("keyring non disponibile")
        self.store.pop((service, username), None)


def _vault(path: Path, **kwargs: Any) -> Vault:
    params: dict[str, Any] = {"vault_file": path, "argon2": FAST}
    params.update(kwargs)
    return Vault(**params)  # type: ignore[arg-type]


# ---------------------------------------------------------------- passphrase
def test_passphrase_roundtrip_and_metadata(tmp_path: Path) -> None:
    redactor = Redactor()
    vault_path = tmp_path / "data" / "vault.json"
    vault = _vault(vault_path, mode="passphrase", passphrase=PASS, redactor=redactor)
    assert vault.status.state is VaultState.UNLOCKED
    assert vault.status.provider == "passphrase"
    assert vault.is_unlocked

    sealed = vault.seal(SECRET_A, **CTX)
    assert vault.unseal(sealed, **CTX) == SECRET_A
    assert isinstance(sealed, SealedSecret)
    assert SECRET_A not in repr(sealed)
    assert SECRET_A not in str(vault.status)

    # Il plaintext è stato registrato nel redactor
    assert redactor.redact_text(f"valore {SECRET_A} fine") == f"valore {REDACTED} fine"

    # Metadati: solo struttura, nessun segreto né KEK; permessi 0600
    raw = vault_path.read_text(encoding="utf-8")
    meta = json.loads(raw)
    assert meta["version"] == 1
    assert meta["provider"] == "passphrase"
    assert SECRET_A not in raw
    assert PASS not in raw
    assert set(meta["keys"]) == {meta["active_kek_id"]}
    assert meta["keys"][meta["active_kek_id"]]["kdf"]["algo"] == "argon2id"
    assert stat.S_IMODE(vault_path.stat().st_mode) == 0o600
    assert stat.S_IMODE(vault_path.parent.stat().st_mode) == 0o700

    # Un secondo Vault con la stessa passphrase decifra il segreto
    reopened = _vault(vault_path, mode="passphrase", passphrase=PASS, redactor=redactor)
    assert reopened.unseal(sealed, **CTX) == SECRET_A

    # Lo stesso plaintext due volte produce ciphertext/nonce diversi
    sealed_2 = vault.seal(SECRET_A, **CTX)
    assert sealed_2.nonce != sealed.nonce
    assert sealed_2.ciphertext != sealed.ciphertext
    assert sealed_2.wrapped_dek != sealed.wrapped_dek


def test_wrong_passphrase_raises_auth_error(tmp_path: Path) -> None:
    vault_path = tmp_path / "vault.json"
    _vault(vault_path, mode="passphrase", passphrase=PASS)
    with pytest.raises(VaultAuthError):
        _vault(vault_path, mode="passphrase", passphrase="passphrase-sbagliata-123456")


def test_missing_passphrase_is_locked(tmp_path: Path) -> None:
    vault_path = tmp_path / "vault.json"
    vault = _vault(vault_path, mode="passphrase", passphrase=PASS)
    sealed = vault.seal(SECRET_A, **CTX)

    locked = _vault(vault_path, mode="passphrase", passphrase=None)
    assert locked.status.state is VaultState.LOCKED
    assert locked.status.provider == "passphrase"
    assert locked.status.reason
    with pytest.raises(VaultLockedError):
        locked.seal(SECRET_B, **CTX)
    with pytest.raises(VaultLockedError):
        locked.unseal(sealed, **CTX)


def test_aad_binding_prevents_context_swap(tmp_path: Path) -> None:
    vault = _vault(tmp_path / "vault.json", mode="passphrase", passphrase=PASS)
    sealed = vault.seal(SECRET_A, **CTX)

    for wrong in (
        {**CTX, "workspace_id": "ws_other"},
        {**CTX, "provider_id": "prov_other"},
        {**CTX, "credential_id": "cred_other"},
        {**CTX, "version": 2},
    ):
        with pytest.raises(VaultDecryptError):
            vault.unseal(sealed, **wrong)
    # La AAD canonica è deterministica
    assert credential_aad(**CTX) == credential_aad(**CTX)
    assert credential_aad(**CTX) != credential_aad(**{**CTX, "credential_id": "cred_2"})


def test_tampered_ciphertext_is_rejected(tmp_path: Path) -> None:
    vault = _vault(tmp_path / "vault.json", mode="passphrase", passphrase=PASS)
    sealed = vault.seal(SECRET_A, **CTX)
    tampered = SealedSecret(
        kek_id=sealed.kek_id,
        dek_wrap_nonce=sealed.dek_wrap_nonce,
        wrapped_dek=sealed.wrapped_dek,
        nonce=sealed.nonce,
        ciphertext=bytes([sealed.ciphertext[0] ^ 0xFF]) + sealed.ciphertext[1:],
    )
    with pytest.raises(VaultDecryptError):
        vault.unseal(tampered, **CTX)


def test_disabled_mode_is_unavailable(tmp_path: Path) -> None:
    vault = _vault(tmp_path / "vault.json", mode="disabled")
    assert vault.status.state is VaultState.UNAVAILABLE
    with pytest.raises(VaultUnavailableError):
        vault.require_unlocked()
    with pytest.raises(VaultUnavailableError):
        vault.seal(SECRET_A, **CTX)


# ------------------------------------------------------------------ keyring
def test_keyring_mode_auto_unlock_across_restarts(tmp_path: Path) -> None:
    fake = FakeKeyring()
    vault_path = tmp_path / "vault.json"
    vault = _vault(vault_path, mode="auto", keyring_backend=fake)
    assert vault.status.state is VaultState.UNLOCKED
    assert vault.status.provider == "keyring"
    assert len(fake.store) == 1
    sealed = vault.seal(SECRET_A, **CTX)
    assert vault.unseal(sealed, **CTX) == SECRET_A

    meta = json.loads(vault_path.read_text(encoding="utf-8"))
    assert meta["provider"] == "keyring"
    assert meta["keys"][meta["active_kek_id"]]["kdf"] is None
    assert SECRET_A not in vault_path.read_text(encoding="utf-8")

    # Riavvio con lo stesso keyring: sblocco automatico
    restarted = _vault(vault_path, mode="auto", keyring_backend=fake)
    assert restarted.status.state is VaultState.UNLOCKED
    assert restarted.unseal(sealed, **CTX) == SECRET_A

    # Keyring vuoto (chiave persa): resta bloccato, nessun fallback in chiaro
    empty = FakeKeyring()
    lost = _vault(vault_path, mode="auto", keyring_backend=empty)
    assert lost.status.state is VaultState.LOCKED
    with pytest.raises(VaultLockedError):
        lost.unseal(sealed, **CTX)


def test_auto_prefers_keyring_over_passphrase_when_no_metadata(tmp_path: Path) -> None:
    fake = FakeKeyring()
    vault = _vault(tmp_path / "vault.json", mode="auto", passphrase=PASS, keyring_backend=fake)
    assert vault.status.provider == "keyring"


def test_keyring_unavailable_falls_back_to_passphrase_in_auto(tmp_path: Path) -> None:
    unavailable = FakeKeyring(available=False)
    vault = _vault(tmp_path / "vault.json", mode="auto", passphrase=PASS, keyring_backend=unavailable)
    assert vault.status.state is VaultState.UNLOCKED
    assert vault.status.provider == "passphrase"
    sealed = vault.seal(SECRET_A, **CTX)
    assert vault.unseal(sealed, **CTX) == SECRET_A


def test_keyring_unavailable_leaves_vault_locked(tmp_path: Path) -> None:
    unavailable = FakeKeyring(available=False)
    vault = _vault(tmp_path / "vault.json", mode="auto", keyring_backend=unavailable)
    assert vault.status.state is VaultState.LOCKED
    assert vault.status.provider is None
    assert "keyring" in (vault.status.reason or "")

    explicit = _vault(tmp_path / "vault2.json", mode="keyring", keyring_backend=unavailable)
    assert explicit.status.state is VaultState.LOCKED


def test_keyring_metadata_does_not_fall_back_to_passphrase(tmp_path: Path) -> None:
    fake = FakeKeyring()
    vault_path = tmp_path / "vault.json"
    vault = _vault(vault_path, mode="keyring", keyring_backend=fake)
    sealed = vault.seal(SECRET_A, **CTX)

    # Metadati legati al keyring + keyring non disponibile + passphrase fornita:
    # niente fallback, il vault resta bloccato.
    locked = _vault(vault_path, mode="auto", passphrase=PASS, keyring_backend=FakeKeyring(available=False))
    assert locked.status.state is VaultState.LOCKED
    with pytest.raises(VaultLockedError):
        locked.unseal(sealed, **CTX)


# ------------------------------------------------------------------ rotazione
def test_rotate_kek_passphrase_with_crash_window(tmp_path: Path) -> None:
    vault_path = tmp_path / "vault.json"
    vault = _vault(vault_path, mode="passphrase", passphrase=PASS)
    old_sealed_a = vault.seal(SECRET_A, **CTX)
    old_sealed_b = vault.seal(SECRET_B, **{**CTX, "credential_id": "cred_2"})
    old_kek_id = vault.active_kek_id
    assert old_kek_id is not None

    old_id = vault.prepare_kek_rotation()
    assert old_id == old_kek_id
    new_kek_id = vault.active_kek_id
    assert new_kek_id is not None and new_kek_id != old_kek_id
    assert set(vault.metadata_keys()) == {old_kek_id, new_kek_id}

    # Simula un crash dopo il rewrap del primo segreto: la vecchia KEK è ancora
    # nei metadati, quindi un riavvio riesce a decifrare sia il vecchio sia il nuovo.
    rewrapped_a = vault.rewrap(old_sealed_a, **CTX)
    assert rewrapped_a.kek_id == new_kek_id
    assert rewrapped_a.ciphertext == old_sealed_a.ciphertext  # DEK riusata: ciphertext intatto
    restarted = _vault(vault_path, mode="passphrase", passphrase=PASS)
    assert restarted.status.state is VaultState.UNLOCKED
    assert restarted.unseal(old_sealed_b, **{**CTX, "credential_id": "cred_2"}) == SECRET_B
    assert restarted.unseal(rewrapped_a, **CTX) == SECRET_A

    # Completa la rotazione
    rewrapped_b = vault.rewrap(old_sealed_b, **{**CTX, "credential_id": "cred_2"})
    vault.finish_kek_rotation(old_kek_id)
    assert vault.metadata_keys() == [new_kek_id]
    assert vault.unseal(rewrapped_a, **CTX) == SECRET_A
    assert vault.unseal(rewrapped_b, **{**CTX, "credential_id": "cred_2"}) == SECRET_B
    with pytest.raises(VaultLockedError):
        vault.unseal(old_sealed_a, **CTX)
    # Il nuovo Vault riparte dalla nuova KEK
    reopened = _vault(vault_path, mode="passphrase", passphrase=PASS)
    assert reopened.unseal(rewrapped_a, **CTX) == SECRET_A


def test_rotate_kek_keyring(tmp_path: Path) -> None:
    fake = FakeKeyring()
    vault_path = tmp_path / "vault.json"
    vault = _vault(vault_path, mode="keyring", keyring_backend=fake)
    sealed = vault.seal(SECRET_A, **CTX)
    old_kek_id = vault.active_kek_id
    assert old_kek_id is not None and len(fake.store) == 1

    old_id = vault.prepare_kek_rotation()
    assert len(fake.store) == 2
    new_sealed = vault.rewrap(sealed, **CTX)
    assert new_sealed.kek_id != old_id
    vault.finish_kek_rotation(old_id)
    assert len(fake.store) == 1
    assert vault.metadata_keys() == [vault.active_kek_id]
    assert vault.unseal(new_sealed, **CTX) == SECRET_A

    reopened = _vault(vault_path, mode="keyring", keyring_backend=fake)
    assert reopened.unseal(new_sealed, **CTX) == SECRET_A
    with pytest.raises(VaultLockedError):
        reopened.unseal(sealed, **CTX)


def test_rotation_edge_cases(tmp_path: Path) -> None:
    vault = _vault(tmp_path / "vault.json", mode="passphrase", passphrase=PASS)
    vault.seal(SECRET_A, **CTX)
    old = vault.prepare_kek_rotation()
    # Non si può ritirare la KEK attiva
    with pytest.raises(VaultError):
        vault.finish_kek_rotation(vault.active_kek_id or "")
    vault.finish_kek_rotation(old)
    vault.finish_kek_rotation(old)  # idempotente
    assert vault.metadata_keys() == [vault.active_kek_id]


# ------------------------------------------------------------------ corruzione
def test_corrupt_metadata_raises(tmp_path: Path) -> None:
    vault_path = tmp_path / "vault.json"
    vault_path.write_text("non-json", encoding="utf-8")
    with pytest.raises(VaultCorruptError):
        _vault(vault_path, mode="passphrase", passphrase=PASS)

    vault_path.write_text(json.dumps({"version": 99}), encoding="utf-8")
    with pytest.raises(VaultCorruptError):
        _vault(vault_path, mode="passphrase", passphrase=PASS)

    vault_path.write_text(
        json.dumps({"version": 1, "provider": "passphrase", "active_kek_id": "kek_x", "keys": {}}),
        encoding="utf-8",
    )
    with pytest.raises(VaultCorruptError):
        _vault(vault_path, mode="passphrase", passphrase=PASS)


def test_close_clears_secrets_from_memory(tmp_path: Path) -> None:
    vault = _vault(tmp_path / "vault.json", mode="passphrase", passphrase=PASS)
    sealed = vault.seal(SECRET_A, **CTX)
    vault.close()
    assert not vault.is_unlocked
    with pytest.raises(VaultLockedError):
        vault.unseal(sealed, **CTX)
