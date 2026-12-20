"""Errori del vault (nessun segreto nei messaggi)."""

from __future__ import annotations


class VaultError(Exception):
    """Errore base del vault."""


class VaultLockedError(VaultError):
    """Vault non sbloccato: chiave KEK assente o passphrase non fornita."""


class VaultAuthError(VaultError):
    """Passphrase errata o chiave KEK non valida per il materiale cifrato."""


class VaultDecryptError(VaultError):
    """Ciphertext/AAD non validi (dato manomesso o spostato di contesto)."""


class VaultCorruptError(VaultError):
    """Metadati del vault mancanti di campi o non leggibili."""


class VaultUnavailableError(VaultError):
    """Vault disabilitato o non configurato in modo utilizzabile."""
