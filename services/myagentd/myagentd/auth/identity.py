"""Identità locale del server (`server_identity.key`) e cifratura delle risposte idempotenti.

- `fingerprint()`: `sha256:<hex>` della chiave identità, inserito nel QR di
  pairing come riferimento per il client (provvisorio finché non ci sarà il
  certificato TLS da pinnare; vedi contratto §12).
- `seal_json`/`open_json`: cifra AES-256-GCM (chiave derivata dalla chiave
  identità, AAD legata a `scope`+`key`) le risposte idempotenti che contengono
  token/codici, così `idempotency_keys.response_body` non conserva segreti in
  chiaro nel DB/backup.

La chiave vive in `data_dir/server_identity.key` con permessi 0600 (stessa
directory privata del DB); non è una provider key e non va in backup non
cifrati. Perdita della chiave = replay idempotente non più possibile e
fingerprint nuovo al prossimo pairing (i pairing attivi vanno rifatti).
"""

from __future__ import annotations

import base64
import contextlib
import hashlib
import json
import os
import secrets
from pathlib import Path
from typing import Any

from myagentd.secrets.crypto import decrypt, encrypt
from myagentd.secrets.errors import VaultDecryptError

IDENTITY_FILENAME = "server_identity.key"
_KEY_BYTES = 32
_IDEMPOTENCY_KEY_CONTEXT = b"myagentd:idempotency-key:v1|"


class ServerIdentity:
    def __init__(self, data_dir: Path) -> None:
        self.data_dir = Path(data_dir)
        self.path = self.data_dir / IDENTITY_FILENAME
        self._cached: bytes | None = None

    def _load_or_create(self) -> bytes:
        if self._cached is not None:
            return self._cached
        if self.path.exists():
            try:
                raw = bytes.fromhex(self.path.read_text(encoding="ascii").strip())
            except (OSError, ValueError) as exc:
                raise RuntimeError("file di identità del server non leggibile") from exc
            if len(raw) != _KEY_BYTES:
                raise RuntimeError("file di identità del server non valido")
            self._cached = raw
            return raw
        self.data_dir.mkdir(parents=True, exist_ok=True)
        with contextlib.suppress(OSError):
            self.data_dir.chmod(0o700)
        key = secrets.token_bytes(_KEY_BYTES)
        tmp = self.path.with_name(f".{self.path.name}.tmp-{os.getpid()}")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="ascii") as handle:
                handle.write(key.hex())
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, self.path)
            with contextlib.suppress(OSError):
                self.path.chmod(0o600)
        finally:
            if tmp.exists():
                with contextlib.suppress(OSError):
                    tmp.unlink()
        self._cached = key
        return key

    def fingerprint(self) -> str:
        key = self._load_or_create()
        return "sha256:" + hashlib.sha256(key).hexdigest()

    def _encryption_key(self) -> bytes:
        key = self._load_or_create()
        return hashlib.sha256(_IDEMPOTENCY_KEY_CONTEXT + key).digest()

    def _aad(self, scope: str, key: str) -> bytes:
        return f"myagentd:idempotency:v1|scope={scope}|key={key}".encode()

    def seal_json(self, payload: Any, *, scope: str, key: str) -> dict[str, Any]:
        plaintext = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        nonce, ciphertext = encrypt(self._encryption_key(), plaintext, self._aad(scope, key))
        return {
            "__enc__": 1,
            "nonce": base64.b64encode(nonce).decode("ascii"),
            "ciphertext": base64.b64encode(ciphertext).decode("ascii"),
        }

    def open_json(self, sealed: dict[str, Any], *, scope: str, key: str) -> Any:
        try:
            nonce = base64.b64decode(str(sealed["nonce"]).encode("ascii"), validate=True)
            ciphertext = base64.b64decode(str(sealed["ciphertext"]).encode("ascii"), validate=True)
        except (KeyError, ValueError) as exc:
            raise VaultDecryptError("risposta idempotente non valida") from exc
        plaintext = decrypt(self._encryption_key(), nonce, ciphertext, self._aad(scope, key))
        return json.loads(plaintext.decode("utf-8"))


__all__ = ["IDENTITY_FILENAME", "ServerIdentity"]
