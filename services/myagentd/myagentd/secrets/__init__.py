"""Vault dei segreti: crittografia envelope AES-256-GCM + KEK in keyring/passphrase."""

from __future__ import annotations

from myagentd.secrets.errors import (
    VaultAuthError,
    VaultCorruptError,
    VaultDecryptError,
    VaultError,
    VaultLockedError,
    VaultUnavailableError,
)
from myagentd.secrets.vault import Argon2Params, Vault, VaultState, VaultStatus

__all__ = [
    "Argon2Params",
    "Vault",
    "VaultAuthError",
    "VaultCorruptError",
    "VaultDecryptError",
    "VaultError",
    "VaultLockedError",
    "VaultState",
    "VaultStatus",
    "VaultUnavailableError",
]
