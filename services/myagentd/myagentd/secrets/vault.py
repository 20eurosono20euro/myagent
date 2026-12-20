"""Vault dei segreti con envelope encryption e KEK fuori dal disco.

Ispirato a docs/03-security.md §5.1:

- la **KEK** (32 byte) vive nel keyring del sistema operativo, oppure è derivata
  da una passphrase con Argon2id (modalità headless). Il file `vault.json`
  contiene solo metadati: id delle chiavi, salt/parametri KDF e un valore di
  verifica cifrato — mai la KEK o la passphrase;
- ogni segreto ha una **DEK** casuale, incapsulata (AES-256-GCM) dalla KEK
  attiva; il segreto è cifrato con la DEK e AAD legata a
  `(workspace, provider, credenziale, versione)`;
- rotazione della KEK: si aggiunge una nuova chiave ai metadati, si
  ri-incapsulano le DEK (il ciphertext del segreto resta invariato), poi si
  ritira la vecchia chiave. Il JSON dei metadati è scritto in modo atomico
  (`os.replace`, permessi 0600) e la vecchia chiave resta valida finché la
  rotazione non è conclusa;
- se il keyring non è disponibile e non c'è passphrase il vault resta in stato
  `locked` e nessuna operazione restituisce segreti (fail-closed): non esiste un
  fallback in chiaro;
- i segreti decifrati (e cifrati in ingresso) sono registrati nel `Redactor` per
  non finire nei log.
"""

from __future__ import annotations

import base64
import contextlib
import json
import os
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any, Protocol

from myagentd.core.redaction import Redactor, default_redactor
from myagentd.core.settings import VaultMode
from myagentd.secrets import crypto
from myagentd.secrets.errors import (
    VaultAuthError,
    VaultCorruptError,
    VaultDecryptError,
    VaultError,
    VaultLockedError,
    VaultUnavailableError,
)

KEYRING_SERVICE = "myagentd"
_KEYRING_ACCOUNT_PREFIX = "vault-kek-"
_META_VERSION = 1
_PROBE_ACCOUNT = "vault-kek-probe"


class KeyringBackend(Protocol):
    """Sottoinsieme dell'API `keyring` usato dal vault (testabile con fake)."""

    def get_password(self, service: str, username: str) -> str | None: ...

    def set_password(self, service: str, username: str, password: str) -> None: ...

    def delete_password(self, service: str, username: str) -> None: ...


def _load_default_keyring() -> KeyringBackend | None:
    try:
        import keyring as keyring_module

        return keyring_module
    except Exception:
        return None


@dataclass(frozen=True)
class Argon2Params:
    """Parametri Argon2id usati per creare nuove KEK da passphrase."""

    time_cost: int = 3
    memory_cost_kib: int = 65536
    parallelism: int = 4

    def to_dict(self) -> dict[str, Any]:
        return {
            "algo": "argon2id",
            "time_cost": self.time_cost,
            "memory_cost_kib": self.memory_cost_kib,
            "parallelism": self.parallelism,
        }


class VaultState(StrEnum):
    LOCKED = "locked"
    UNLOCKED = "unlocked"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True)
class VaultStatus:
    state: VaultState
    provider: str | None
    reason: str | None = None
    active_kek_id: str | None = None

    @property
    def unlocked(self) -> bool:
        return self.state is VaultState.UNLOCKED


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _unb64(text: str) -> bytes:
    try:
        return base64.b64decode(text.encode("ascii"), validate=True)
    except Exception as exc:
        raise VaultCorruptError("metadati del vault: base64 non valido") from exc


def _iso_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


class Vault:
    """Vault cifrato fail-closed; vedi docstring del modulo."""

    def __init__(
        self,
        *,
        vault_file: Path,
        mode: VaultMode = "auto",
        passphrase: str | None = None,
        argon2: Argon2Params | None = None,
        keyring_backend: KeyringBackend | None = None,
        redactor: Redactor | None = None,
        service: str = KEYRING_SERVICE,
    ) -> None:
        self._vault_file = Path(vault_file)
        self._mode: VaultMode = mode
        self._argon2 = argon2 or Argon2Params()
        self._redactor = redactor or default_redactor
        self._keyring: KeyringBackend | None = (
            keyring_backend if keyring_backend is not None else _load_default_keyring()
        )
        self._service = service
        self._meta: dict[str, Any] | None = None
        self._keks: dict[str, bytes] = {}
        self._state = VaultState.LOCKED
        self._reason: str | None = None
        self._active_kek_id: str | None = None
        # La passphrase resta in memoria solo in modalità passphrase: serve per
        # derivare la nuova KEK durante una rotazione (la KEK è comunque in RAM).
        self._passphrase: str | None = None
        self._open(passphrase)

    # ------------------------------------------------------------------ stato
    @property
    def status(self) -> VaultStatus:
        return VaultStatus(
            state=self._state,
            provider=str(self._meta.get("provider")) if self._meta else None,
            reason=self._reason,
            active_kek_id=self._active_kek_id,
        )

    @property
    def is_unlocked(self) -> bool:
        return self._state is VaultState.UNLOCKED

    @property
    def active_kek_id(self) -> str | None:
        return self._active_kek_id

    def require_unlocked(self) -> None:
        if self._state is VaultState.UNAVAILABLE:
            raise VaultUnavailableError(self._reason or "vault non disponibile")
        if self._state is VaultState.LOCKED:
            raise VaultLockedError(
                self._reason or "vault bloccato: fornisci la passphrase o rendi disponibile il keyring"
            )

    def close(self) -> None:
        """Dimentica KEK e passphrase dalla memoria del processo."""

        self._keks.clear()
        self._passphrase = None
        if self._state is VaultState.UNLOCKED:
            self._state = VaultState.LOCKED
            self._reason = "vault chiuso"

    # ------------------------------------------------------------- inizializza
    def _open(self, passphrase: str | None) -> None:
        if self._mode == "disabled":
            self._state = VaultState.UNAVAILABLE
            self._reason = "vault disabilitato per configurazione"
            return
        meta = self._read_metadata()
        if meta is not None:
            self._meta = meta
            provider = meta.get("provider")
            self._active_kek_id = str(meta.get("active_kek_id"))
            if provider == "keyring":
                self._unlock_keyring()
            elif provider == "passphrase":
                self._unlock_passphrase(passphrase)
            else:
                self._state = VaultState.LOCKED
                self._reason = f"provider del vault sconosciuto: {provider!r}"
            return

        # Nessun metadato: il vault non è ancora inizializzato.
        if self._mode == "keyring":
            self._initialize_keyring()
        elif self._mode == "passphrase":
            if passphrase:
                self._initialize_passphrase(passphrase)
            else:
                self._state = VaultState.LOCKED
                self._reason = "vault non inizializzato: passphrase non fornita"
        else:  # auto: preferisci il keyring, altrimenti passphrase
            if self._keyring_available():
                self._initialize_keyring()
            elif passphrase:
                self._initialize_passphrase(passphrase)
            else:
                self._state = VaultState.LOCKED
                self._reason = "vault non inizializzato: keyring non disponibile e passphrase non fornita"

    # ------------------------------------------------------------------ keyring
    def _account(self, kek_id: str) -> str:
        return f"{_KEYRING_ACCOUNT_PREFIX}{kek_id}"

    def _keyring_available(self) -> bool:
        if self._keyring is None:
            return False
        try:
            self._keyring.get_password(self._service, _PROBE_ACCOUNT)
        except Exception:
            return False
        return True

    def _keyring_get(self, kek_id: str) -> bytes | None:
        if self._keyring is None:
            return None
        try:
            raw = self._keyring.get_password(self._service, self._account(kek_id))
        except Exception:
            return None
        if not raw:
            return None
        return _unb64(raw)

    def _keyring_set(self, kek_id: str, kek: bytes) -> None:
        if self._keyring is None:
            raise VaultLockedError("keyring non disponibile")
        self._keyring.set_password(self._service, self._account(kek_id), _b64(kek))

    def _keyring_delete(self, kek_id: str) -> None:
        if self._keyring is None:
            return
        with contextlib.suppress(Exception):
            self._keyring.delete_password(self._service, self._account(kek_id))

    def _initialize_keyring(self) -> None:
        if not self._keyring_available():
            self._state = VaultState.LOCKED
            self._reason = "vault non inizializzato: keyring non disponibile"
            return
        kek_id = f"kek_{secrets.token_hex(8)}"
        kek = crypto.random_key()
        try:
            self._keyring_set(kek_id, kek)
        except Exception:
            self._state = VaultState.LOCKED
            self._reason = "keyring non scrivibile: impossibile creare la KEK"
            return
        nonce, check = crypto.make_check(kek)
        self._meta = {
            "version": _META_VERSION,
            "provider": "keyring",
            "active_kek_id": kek_id,
            "keys": {kek_id: {"created_at": _iso_now(), "kdf": None}},
            "check": {"kek_id": kek_id, "nonce": _b64(nonce), "ciphertext": _b64(check)},
        }
        self._keks = {kek_id: kek}
        self._active_kek_id = kek_id
        self._state = VaultState.UNLOCKED
        self._reason = None
        self._save_metadata()

    def _unlock_keyring(self) -> None:
        assert self._meta is not None
        if not self._keyring_available():
            self._state = VaultState.LOCKED
            self._reason = "vault bloccato: keyring non disponibile"
            return
        keys = self._meta.get("keys", {})
        active = self._active_kek_id
        if active is None or active not in keys:
            raise VaultCorruptError("metadati del vault: chiave attiva mancante")
        active_kek = self._keyring_get(active)
        if active_kek is None:
            self._state = VaultState.LOCKED
            self._reason = "vault bloccato: KEK attiva assente dal keyring"
            return
        self._keks[active] = active_kek
        if not self._check_active():
            self._state = VaultState.LOCKED
            self._reason = "vault bloccato: verifica della KEK fallita"
            return
        # Le altre chiavi (es. rotazione in corso) si caricano al bisogno.
        self._state = VaultState.UNLOCKED
        self._reason = None

    # ---------------------------------------------------------------- passphrase
    def _initialize_passphrase(self, passphrase: str) -> None:
        salt = crypto.random_bytes(16)
        params = self._argon2
        kek = crypto.derive_kek_argon2id(
            passphrase,
            salt,
            time_cost=params.time_cost,
            memory_cost_kib=params.memory_cost_kib,
            parallelism=params.parallelism,
        )
        kek_id = f"kek_{secrets.token_hex(8)}"
        nonce, check = crypto.make_check(kek)
        kdf = params.to_dict()
        kdf["salt"] = _b64(salt)
        self._meta = {
            "version": _META_VERSION,
            "provider": "passphrase",
            "active_kek_id": kek_id,
            "keys": {kek_id: {"created_at": _iso_now(), "kdf": kdf}},
            "check": {"kek_id": kek_id, "nonce": _b64(nonce), "ciphertext": _b64(check)},
        }
        self._keks = {kek_id: kek}
        self._active_kek_id = kek_id
        self._passphrase = passphrase
        self._state = VaultState.UNLOCKED
        self._reason = None
        self._save_metadata()

    def _derive_from_meta(self, kek_id: str, passphrase: str) -> bytes:
        assert self._meta is not None
        entry = self._meta.get("keys", {}).get(kek_id)
        if not isinstance(entry, dict):
            raise VaultCorruptError(f"metadati del vault: chiave {kek_id} mancante")
        kdf = entry.get("kdf")
        if not isinstance(kdf, dict):
            raise VaultCorruptError(f"metadati del vault: kdf mancante per {kek_id}")
        try:
            salt = _unb64(str(kdf["salt"]))
            return crypto.derive_kek_argon2id(
                passphrase,
                salt,
                time_cost=int(kdf["time_cost"]),
                memory_cost_kib=int(kdf["memory_cost_kib"]),
                parallelism=int(kdf["parallelism"]),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise VaultCorruptError(f"metadati del vault: kdf non valido per {kek_id}") from exc

    def _unlock_passphrase(self, passphrase: str | None) -> None:
        assert self._meta is not None
        if not passphrase:
            self._state = VaultState.LOCKED
            self._reason = "vault bloccato: passphrase non fornita"
            return
        keys = self._meta.get("keys", {})
        active = self._active_kek_id
        if active is None or active not in keys:
            raise VaultCorruptError("metadati del vault: chiave attiva mancante")
        derived: dict[str, bytes] = {}
        for kek_id in keys:
            derived[kek_id] = self._derive_from_meta(kek_id, passphrase)
        self._keks = derived
        if not self._check_active():
            self._keks.clear()
            raise VaultAuthError("passphrase errata")
        self._passphrase = passphrase
        self._state = VaultState.UNLOCKED
        self._reason = None

    def _check_active(self) -> bool:
        assert self._meta is not None
        active = self._active_kek_id
        check = self._meta.get("check")
        if not isinstance(check, dict) or active is None:
            raise VaultCorruptError("metadati del vault: valore di verifica mancante")
        if check.get("kek_id") != active:
            raise VaultCorruptError("metadati del vault: verifica non coerente con la chiave attiva")
        kek = self._keks.get(active)
        if kek is None:
            return False
        try:
            nonce = _unb64(str(check["nonce"]))
            ciphertext = _unb64(str(check["ciphertext"]))
        except KeyError as exc:
            raise VaultCorruptError("metadati del vault: valore di verifica incompleto") from exc
        return crypto.verify_check(kek, nonce, ciphertext)

    # ---------------------------------------------------------------- metadati
    def _read_metadata(self) -> dict[str, Any] | None:
        if not self._vault_file.exists():
            return None
        try:
            raw = self._vault_file.read_text(encoding="utf-8")
        except OSError as exc:
            raise VaultCorruptError("metadati del vault non leggibili") from exc
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise VaultCorruptError("metadati del vault: JSON non valido") from exc
        if not isinstance(data, dict) or data.get("version") != _META_VERSION:
            raise VaultCorruptError("metadati del vault: versione non supportata")
        if not isinstance(data.get("keys"), dict) or not data["keys"]:
            raise VaultCorruptError("metadati del vault: nessuna chiave")
        if data.get("provider") not in ("keyring", "passphrase"):
            raise VaultCorruptError("metadati del vault: provider non valido")
        if data.get("active_kek_id") not in data["keys"]:
            raise VaultCorruptError("metadati del vault: chiave attiva non presente")
        return data

    def _save_metadata(self) -> None:
        if self._meta is None:
            return
        parent = self._vault_file.parent
        parent.mkdir(parents=True, exist_ok=True)
        with contextlib.suppress(OSError):
            parent.chmod(0o700)
        tmp = parent / f".{self._vault_file.name}.tmp-{os.getpid()}"
        payload = json.dumps(self._meta, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, self._vault_file)
            with contextlib.suppress(OSError):
                self._vault_file.chmod(0o600)
        finally:
            if tmp.exists():
                with contextlib.suppress(OSError):
                    tmp.unlink()

    # -------------------------------------------------------------- operazioni
    def _kek_for(self, kek_id: str) -> bytes:
        kek = self._keks.get(kek_id)
        if kek is not None:
            return kek
        if self._meta is None:
            raise VaultLockedError("vault non inizializzato")
        if kek_id not in self._meta.get("keys", {}):
            raise VaultLockedError(f"KEK {kek_id} non presente nei metadati (ritirata?)")
        provider = self._meta.get("provider")
        if provider == "keyring":
            loaded = self._keyring_get(kek_id)
            if loaded is None:
                raise VaultLockedError(f"KEK {kek_id} non disponibile nel keyring")
            self._keks[kek_id] = loaded
            return loaded
        if provider == "passphrase":
            if self._passphrase is None:
                raise VaultLockedError("passphrase non disponibile per derivare la KEK")
            derived = self._derive_from_meta(kek_id, self._passphrase)
            self._keks[kek_id] = derived
            return derived
        raise VaultLockedError("provider del vault non valido")

    def seal(
        self,
        plaintext: str,
        *,
        workspace_id: str,
        provider_id: str,
        credential_id: str,
        version: int = 1,
    ) -> crypto.SealedSecret:
        """Cifra un segreto di credenziale con la KEK attiva."""

        self.require_unlocked()
        assert self._active_kek_id is not None
        kek = self._kek_for(self._active_kek_id)
        aad = crypto.credential_aad(
            workspace_id=workspace_id,
            provider_id=provider_id,
            credential_id=credential_id,
            version=version,
        )
        sealed = crypto.seal_with_kek(kek, self._active_kek_id, plaintext.encode("utf-8"), aad)
        self._redactor.register(plaintext)
        return sealed

    def unseal(
        self,
        sealed: crypto.SealedSecret,
        *,
        workspace_id: str,
        provider_id: str,
        credential_id: str,
        version: int = 1,
    ) -> str:
        """Decifra un segreto di credenziale; AAD ricostruita dallo stato DB."""

        self.require_unlocked()
        kek = self._kek_for(sealed.kek_id)
        aad = crypto.credential_aad(
            workspace_id=workspace_id,
            provider_id=provider_id,
            credential_id=credential_id,
            version=version,
        )
        raw = crypto.unseal_with_kek(kek, sealed, aad)
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise VaultDecryptError("segreto decifrato non è UTF-8 valido") from exc
        self._redactor.register(text)
        return text

    def rewrap(
        self,
        sealed: crypto.SealedSecret,
        *,
        workspace_id: str,
        provider_id: str,
        credential_id: str,
        version: int,
    ) -> crypto.SealedSecret:
        """Ri-incapsula la DEK di un segreto con la KEK attiva (rotazione)."""

        self.require_unlocked()
        assert self._active_kek_id is not None
        old_kek = self._kek_for(sealed.kek_id)
        new_kek = self._kek_for(self._active_kek_id)
        aad = crypto.credential_aad(
            workspace_id=workspace_id,
            provider_id=provider_id,
            credential_id=credential_id,
            version=version,
        )
        return crypto.rewrap_dek(old_kek, new_kek, self._active_kek_id, sealed, aad)

    # ------------------------------------------------------------------ rotazione
    def prepare_kek_rotation(self) -> str:
        """Aggiunge una nuova KEK come attiva; ritorna l'id della precedente.

        Dopo `prepare_kek_rotation()` va rieseguito `rewrap` su tutti i segreti
        prima di `finish_kek_rotation(old_id)`. La vecchia KEK resta valida nel
        frattempo, così un riavvio a metà rotazione non perde dati.
        """

        self.require_unlocked()
        if self._meta is None:
            raise VaultLockedError("vault non inizializzato")
        old_kek_id = self._active_kek_id
        assert old_kek_id is not None
        new_kek_id = f"kek_{secrets.token_hex(8)}"
        provider = self._meta["provider"]
        if provider == "keyring":
            new_kek = crypto.random_key()
            self._keyring_set(new_kek_id, new_kek)
            entry: dict[str, Any] = {"created_at": _iso_now(), "kdf": None}
        else:
            if self._passphrase is None:
                raise VaultLockedError("passphrase non disponibile per ruotare la KEK")
            params = self._argon2
            salt = crypto.random_bytes(16)
            new_kek = crypto.derive_kek_argon2id(
                self._passphrase,
                salt,
                time_cost=params.time_cost,
                memory_cost_kib=params.memory_cost_kib,
                parallelism=params.parallelism,
            )
            kdf = params.to_dict()
            kdf["salt"] = _b64(salt)
            entry = {"created_at": _iso_now(), "kdf": kdf}
        nonce, check = crypto.make_check(new_kek)
        keys = dict(self._meta.get("keys", {}))
        keys[new_kek_id] = entry
        new_meta = dict(self._meta)
        new_meta.update(
            {
                "active_kek_id": new_kek_id,
                "keys": keys,
                "check": {"kek_id": new_kek_id, "nonce": _b64(nonce), "ciphertext": _b64(check)},
            }
        )
        old_meta = self._meta
        self._meta = new_meta
        self._active_kek_id = new_kek_id
        self._keks[new_kek_id] = new_kek
        try:
            self._save_metadata()
        except Exception:
            self._meta = old_meta
            self._active_kek_id = old_kek_id
            self._keks.pop(new_kek_id, None)
            if provider == "keyring":
                self._keyring_delete(new_kek_id)
            raise
        return old_kek_id

    def finish_kek_rotation(self, old_kek_id: str) -> None:
        """Ritira la vecchia KEK dopo che tutti i segreti sono stati ri-incapsulati."""

        self.require_unlocked()
        if self._meta is None:
            raise VaultLockedError("vault non inizializzato")
        if old_kek_id == self._active_kek_id:
            raise VaultError("impossibile ritirare la KEK attiva")
        keys = dict(self._meta.get("keys", {}))
        if old_kek_id not in keys:
            return
        keys.pop(old_kek_id)
        new_meta = dict(self._meta)
        new_meta["keys"] = keys
        self._meta = new_meta
        self._keks.pop(old_kek_id, None)
        if new_meta.get("provider") == "keyring":
            self._keyring_delete(old_kek_id)
        self._save_metadata()

    # ------------------------------------------------------------------- diagnostica
    def metadata_keys(self) -> list[str]:
        """Id delle chiavi KEK registrate nei metadati (nessun materiale)."""

        if self._meta is None:
            return []
        return sorted(self._meta.get("keys", {}).keys())


__all__ = [
    "KEYRING_SERVICE",
    "Argon2Params",
    "KeyringBackend",
    "Vault",
    "VaultState",
    "VaultStatus",
]
