"""Redazione di segreti per log, errori ed eventi.

Regole (docs/03-security.md §5.2, §10):

- i segreti noti (provider key, passphrase, token) vengono registrati nel
  `Redactor` e sostituiti ovunque compaiano in testo libero;
- le strutture JSON vengono redatte per **nome di campo** (allowlist di campi
  noti: nessun campo sconosciuto che sembri un segreto viene stampato);
- pattern di chiavi comuni (Bearer, `sk-...`) sono una difesa in profondità,
  non l'unico meccanismo;
- `mask_secret` e `fingerprint_secret` producono i metadati mostrati in UI.

Nessun valore segreto è mai loggato da questo modulo.
"""

from __future__ import annotations

import hashlib
import re
import threading
from collections.abc import Mapping
from typing import Any

REDACTED = "[REDACTED]"

# Parti di nome di campo considerate sensibili (confronto per sottostringa,
# case-insensitive, su chiavi normalizzate con `-` → `_`).
# Nota: "token" NON è una parte generica, altrimenti `tokens` (contatori di
# usage: tokens_in/out/cache) verrebbe redatto; sono sensibili le chiavi che
# finiscono con `_token` e i nomi esatti `token`/`authorization`/`cookie`.
_SENSITIVE_KEY_PARTS: tuple[str, ...] = (
    "secret",
    "password",
    "passphrase",
    "api_key",
    "apikey",
    "authorization",
    "cookie",
    "private_key",
    "wrapped_dek",
    "dek",
    "kek",
    "client_nonce",
)
_SENSITIVE_KEY_SUFFIXES: tuple[str, ...] = ("_token",)
_SENSITIVE_KEYS_EXACT: frozenset[str] = frozenset({"token", "authorization", "cookie"})

# Pattern noti, applicati dopo la sostituzione dei segreti registrati.
_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?i)\b(Bearer)\s+[A-Za-z0-9._~+/=-]{8,}"), r"\1 " + REDACTED),
    (re.compile(r"(?i)\b(Basic)\s+[A-Za-z0-9+/=]{8,}"), r"\1 " + REDACTED),
    (re.compile(r"\b(?:sk|pk|rk|ak)-[A-Za-z0-9_-]{8,}\b"), REDACTED),
    (
        re.compile(
            r"(?i)\b(api[_-]?key|token|secret|password|passphrase|authorization)"
            r"(\s*[=:]\s*)([\"']?)([^\s\"',;]+)\3"
        ),
        r"\1\2\3" + REDACTED + r"\3",
    ),
)

_MIN_REGISTERED_SECRET_LEN = 8


def _is_sensitive_key(key: str) -> bool:
    normalized = key.strip().lower().replace("-", "_")
    if normalized in _SENSITIVE_KEYS_EXACT:
        return True
    if any(part in normalized for part in _SENSITIVE_KEY_PARTS):
        return True
    return any(normalized.endswith(suffix) for suffix in _SENSITIVE_KEY_SUFFIXES)


class Redactor:
    """Registro thread-safe di segreti noti e redazione di testo/strutture."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._secrets: set[str] = set()

    def register(self, value: str | None) -> None:
        """Registra un valore segreto da redigere ovunque (min 8 caratteri)."""

        if value is None:
            return
        if len(value) < _MIN_REGISTERED_SECRET_LEN:
            # Un valore corto non è un segreto credibile; registrarlo
            # redigerebbe stringhe comuni. Non lo memorizziamo.
            return
        with self._lock:
            self._secrets.add(value)

    def register_bytes(self, value: bytes | None) -> None:
        if not value:
            return
        try:
            text = value.decode("utf-8")
        except UnicodeDecodeError:
            return
        self.register(text)

    def clear(self) -> None:
        with self._lock:
            self._secrets.clear()

    def _known_secrets(self) -> list[str]:
        with self._lock:
            return sorted(self._secrets, key=len, reverse=True)

    def redact_text(self, text: str) -> str:
        """Sostituisce segreti registrati e pattern noti in un testo."""

        if not text:
            return text
        result = text
        for secret in self._known_secrets():
            result = result.replace(secret, REDACTED)
        for pattern, replacement in _PATTERNS:
            result = pattern.sub(replacement, result)
        return result

    def redact(self, value: Any) -> Any:
        """Redazione ricorsiva di strutture JSON-like."""

        if value is None or isinstance(value, (bool, int, float)):
            return value
        if isinstance(value, str):
            return self.redact_text(value)
        if isinstance(value, (bytes, bytearray, memoryview)):
            return f"<{len(value)} bytes>"
        if isinstance(value, Mapping):
            return {
                str(key): REDACTED if _is_sensitive_key(str(key)) else self.redact(item)
                for key, item in value.items()
            }
        if isinstance(value, (list, tuple, set, frozenset)):
            return [self.redact(item) for item in value]
        return self.redact_text(str(value))


def mask_secret(secret: str) -> str:
    """Maschera per UI: prefisso (3) + suffisso (4) se il segreto è lungo."""

    if len(secret) >= 12:
        return f"{secret[:3]}…{secret[-4:]}"
    if len(secret) >= 8:
        return f"{secret[:2]}…{secret[-2:]}"
    return "…"


def fingerprint_secret(secret: str) -> str:
    """Impronta non reversibile per chiavi ad alta entropia (`sha256:<16 hex>`)."""

    digest = hashlib.sha256(secret.encode("utf-8")).hexdigest()
    return f"sha256:{digest[:16]}"


# Redactor di default del processo: logging e vault lo usano salvo override.
default_redactor = Redactor()

# Redactor "attivo" del processo: `build_container` inietta lo stesso Redactor in
# vault, auth, runtime e servizi; i repository lo usano come fallback quando un
# chiamante non lo passa esplicitamente, così nessun audit può saltare la
# redazione (F-06/N-01). Resta `default_redactor` finché nessuno lo imposta.
_process_redactor: Redactor | None = None
_process_redactor_lock = threading.Lock()


def set_process_redactor(redactor: Redactor | None) -> None:
    """Imposta il Redactor attivo del processo (usato dai repository come default)."""

    global _process_redactor
    with _process_redactor_lock:
        _process_redactor = redactor


def get_process_redactor() -> Redactor:
    """Redactor attivo del processo, oppure `default_redactor`."""

    with _process_redactor_lock:
        return _process_redactor or default_redactor


def redact_mapping(value: Any, redactor: Redactor | None = None) -> Any:
    """Comodità: redazione ricorsiva con il redactor indicato o quello di default."""

    return (redactor or default_redactor).redact(value)


__all__ = [
    "REDACTED",
    "Redactor",
    "default_redactor",
    "fingerprint_secret",
    "get_process_redactor",
    "mask_secret",
    "redact_mapping",
    "set_process_redactor",
]
