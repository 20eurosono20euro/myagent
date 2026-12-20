"""Primitivi crittografici del vault (docs/03-security.md §5.1).

- KEK a 256 bit nel keyring OS oppure derivata da passphrase con Argon2id;
- DEK casuale a 256 bit per ogni segreto, cifrata (wrapped) con la KEK;
- segreto cifrato con AES-256-GCM usando la DEK; nonce univoco casuale a 96 bit;
- AAD legata al contesto: workspace, provider, credenziale, versione (per il
  segreto) e la stessa AAD + `|dek-wrap` (per la DEK); spostare il ciphertext su
  un'altra credenziale lo rende indecifrabile.

Nessun segreto è mai serializzato in chiaro: qui si maneggiano solo byte.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from argon2.low_level import Type, hash_secret_raw
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from myagentd.secrets.errors import VaultDecryptError

NONCE_BYTES = 12
KEY_BYTES = 32
DEK_WRAP_SUFFIX = b"|dek-wrap"
VAULT_CHECK_AAD = b"myagentd:vault:check:v1"
VAULT_CHECK_VALUE = b"myagentd-vault-check-v1"


def random_bytes(count: int) -> bytes:
    return os.urandom(count)


def random_key() -> bytes:
    return random_bytes(KEY_BYTES)


def encrypt(key: bytes, plaintext: bytes, aad: bytes) -> tuple[bytes, bytes]:
    """Cifra `plaintext` con AES-256-GCM; ritorna `(nonce, ciphertext)`."""

    nonce = random_bytes(NONCE_BYTES)
    ciphertext = AESGCM(key).encrypt(nonce, plaintext, aad)
    return nonce, ciphertext


def decrypt(key: bytes, nonce: bytes, ciphertext: bytes, aad: bytes) -> bytes:
    """Decifra AES-256-GCM; solleva `VaultDecryptError` su tag/AAD non validi."""

    try:
        return AESGCM(key).decrypt(nonce, ciphertext, aad)
    except InvalidTag as exc:
        raise VaultDecryptError("ciphertext o AAD non validi") from exc


def derive_kek_argon2id(
    passphrase: str,
    salt: bytes,
    *,
    time_cost: int,
    memory_cost_kib: int,
    parallelism: int,
    hash_len: int = KEY_BYTES,
) -> bytes:
    """Deriva una KEK a 256 bit dalla passphrase (Argon2id)."""

    return hash_secret_raw(
        secret=passphrase.encode("utf-8"),
        salt=salt,
        time_cost=time_cost,
        memory_cost=memory_cost_kib,
        parallelism=parallelism,
        hash_len=hash_len,
        type=Type.ID,
    )


def credential_aad(*, workspace_id: str, provider_id: str, credential_id: str, version: int) -> bytes:
    """AAD canonica di un segreto di credenziale (ricostruita dallo stato DB)."""

    return (
        f"myagentd:credential-secret:v1|ws={workspace_id}|provider={provider_id}"
        f"|cred={credential_id}|version={version}"
    ).encode()


def dek_wrap_aad(base_aad: bytes) -> bytes:
    return base_aad + DEK_WRAP_SUFFIX


@dataclass(frozen=True, slots=True)
class SealedSecret:
    """Segreto sigillato: DEK incapsulata dalla KEK + ciphertext del segreto."""

    kek_id: str
    dek_wrap_nonce: bytes
    wrapped_dek: bytes
    nonce: bytes
    ciphertext: bytes

    def __repr__(self) -> str:  # mai stampare materiale cifrato in log/eccezioni
        return f"SealedSecret(kek_id={self.kek_id!r}, wrapped={len(self.wrapped_dek)}B, ct={len(self.ciphertext)}B)"


def seal_with_kek(kek: bytes, kek_id: str, plaintext: bytes, base_aad: bytes) -> SealedSecret:
    """Genera DEK, la incapsula con la KEK e cifra il segreto con la DEK."""

    dek = random_key()
    dek_wrap_nonce, wrapped_dek = encrypt(kek, dek, dek_wrap_aad(base_aad))
    nonce, ciphertext = encrypt(dek, plaintext, base_aad)
    return SealedSecret(
        kek_id=kek_id,
        dek_wrap_nonce=dek_wrap_nonce,
        wrapped_dek=wrapped_dek,
        nonce=nonce,
        ciphertext=ciphertext,
    )


def unseal_with_kek(kek: bytes, sealed: SealedSecret, base_aad: bytes) -> bytes:
    """Recupera la DEK dalla KEK e decifra il segreto."""

    dek = decrypt(kek, sealed.dek_wrap_nonce, sealed.wrapped_dek, dek_wrap_aad(base_aad))
    return decrypt(dek, sealed.nonce, sealed.ciphertext, base_aad)


def rewrap_dek(
    old_kek: bytes, new_kek: bytes, new_kek_id: str, sealed: SealedSecret, base_aad: bytes
) -> SealedSecret:
    """Ri-incapsula la DEK con una nuova KEK senza toccare il ciphertext."""

    dek = decrypt(old_kek, sealed.dek_wrap_nonce, sealed.wrapped_dek, dek_wrap_aad(base_aad))
    dek_wrap_nonce, wrapped_dek = encrypt(new_kek, dek, dek_wrap_aad(base_aad))
    return SealedSecret(
        kek_id=new_kek_id,
        dek_wrap_nonce=dek_wrap_nonce,
        wrapped_dek=wrapped_dek,
        nonce=sealed.nonce,
        ciphertext=sealed.ciphertext,
    )


def make_check(kek: bytes) -> tuple[bytes, bytes]:
    return encrypt(kek, VAULT_CHECK_VALUE, VAULT_CHECK_AAD)


def verify_check(kek: bytes, nonce: bytes, ciphertext: bytes) -> bool:
    try:
        value = AESGCM(kek).decrypt(nonce, ciphertext, VAULT_CHECK_AAD)
    except InvalidTag:
        return False
    return value == VAULT_CHECK_VALUE


__all__ = [
    "DEK_WRAP_SUFFIX",
    "KEY_BYTES",
    "NONCE_BYTES",
    "SealedSecret",
    "credential_aad",
    "decrypt",
    "dek_wrap_aad",
    "derive_kek_argon2id",
    "encrypt",
    "make_check",
    "random_bytes",
    "random_key",
    "rewrap_dek",
    "seal_with_kek",
    "unseal_with_kek",
    "verify_check",
]
