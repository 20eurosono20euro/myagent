"""Identificatori opachi del contratto (docs/api/contract.md §1).

Gli ID hanno la forma `<prefisso>_<uuid7 hex>` (es. `run_01a2...`) e non sono
segreti. `uuid7` è disponibile in Python 3.14; per 3.12/3.13 usiamo un
generatore locale compatibile (timestamp ms + contatore + casuale) così il
modulo resta utilizzabile su tutte le versioni supportate (`>=3.12`).
"""

from __future__ import annotations

import re
import secrets
import threading
import time
import uuid

_PREFIX_RE = re.compile(r"^[a-z][a-z0-9]*$")
_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._:-]{8,64}$")

_counter_lock = threading.Lock()
_last_ms = 0
_counter = 0


def _uuid7_hex() -> str:
    """UUIDv7 come hex a 32 caratteri (usa uuid.uuid7 se disponibile)."""

    native = getattr(uuid, "uuid7", None)
    if native is not None:
        return native().hex

    global _last_ms, _counter
    with _counter_lock:
        now_ms = int(time.time() * 1000)
        if now_ms == _last_ms:
            _counter = (_counter + 1) & 0x0FFF
            if _counter == 0:
                now_ms += 1
                _last_ms = now_ms
        else:
            if now_ms < _last_ms:
                now_ms = _last_ms
            _last_ms = now_ms
            _counter = 0
        ms = now_ms
        counter = _counter
    rand = secrets.token_bytes(8)
    value = (
        ((ms & 0xFFFFFFFFFFFF) << 80)
        | (0x7 << 76)
        | ((counter & 0x0FFF) << 64)
        | (0x2 << 62)
        | (int.from_bytes(rand, "big") & ((1 << 62) - 1))
    )
    return f"{value:032x}"


def new_id(prefix: str) -> str:
    """Genera un ID opaco con prefisso (validato: minuscole e cifre)."""

    if not _PREFIX_RE.match(prefix):
        raise ValueError(f"prefisso ID non valido: {prefix!r}")
    return f"{prefix}_{_uuid7_hex()}"


def new_trace_id() -> str:
    """Identificatore di trace per richieste/errori (`tr_...`)."""

    return new_id("tr")


def is_valid_request_id(value: str | None) -> bool:
    """`X-Request-Id` accettato dal client solo se ha forma sicura e breve."""

    return bool(value) and bool(_REQUEST_ID_RE.match(value or ""))


def new_request_id() -> str:
    """Request ID generato dal server (`req_...`)."""

    return new_id("req")


__all__ = [
    "is_valid_request_id",
    "new_id",
    "new_request_id",
    "new_trace_id",
]
