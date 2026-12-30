"""Lettura bounded e redatta dei log strutturati (`GET /logs`, OBS-01).

I log sono JSON Lines in ``<log_dir>/myagentd.log`` con rotazione
(``myagentd.log.1``, ``myagentd.log.2``, ...). Questo modulo:

- legge solo file regolari nella ``log_dir`` configurata, con un limite di
  bytes per file e di file (mai percorsi arbitrari);
- considera le righe dalla più recente alla più vecchia (file corrente, poi
  le rotazioni), così la paginazione a cursore è stabile anche mentre il
  processo continua a scrivere;
- ri-redige messaggio e metadati con il ``Redactor`` del processo (difesa in
  profondità: i log sono già redatti alla scrittura);
- non propaga mai ``exception``/``stack`` (nessuno stack trace in risposta);
- ignora righe non JSON (es. formato testuale di sviluppo) senza fallire.

Il cursore opaco codifica ``(ts, file_order, line_no)``: valori non validi
producono ``400 validation_error``.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from myagentd.core.errors import AppError
from myagentd.core.logging import iso_z
from myagentd.core.pagination import clamp_limit, decode_cursor, encode_cursor
from myagentd.core.redaction import Redactor

_LOG_FILE_RE = re.compile(r"^myagentd\.log(?:\.(\d+))?$")
_LEVELS: dict[str, str] = {
    "DEBUG": "debug",
    "INFO": "info",
    "WARNING": "warning",
    "WARN": "warning",
    "ERROR": "error",
    "CRITICAL": "error",
    "FATAL": "error",
}

MAX_LOG_FILES = 10
MAX_FILE_BYTES = 8 * 1024 * 1024
MAX_MESSAGE_CHARS = 4000
_MAX_PREFIX_CHUNK = 256 * 1024


@dataclass(frozen=True)
class LogPage:
    """Risultato paginato: ``items`` già redatti e cursore successivo o None."""

    items: list[dict[str, Any]]
    next_cursor: str | None

    def as_dict(self) -> dict[str, Any]:
        return {"items": self.items, "next_cursor": self.next_cursor}


LogKey = tuple[datetime, int, int]


def _aware_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def log_files(log_dir: Path, *, max_files: int = MAX_LOG_FILES) -> list[Path]:
    """File di log noti nella directory, dal più recente al più vecchio."""

    try:
        entries = list(log_dir.iterdir())
    except OSError:
        return []
    candidates: list[tuple[int, Path]] = []
    for path in entries:
        match = _LOG_FILE_RE.match(path.name)
        if match is None:
            continue
        try:
            if path.is_symlink() or not path.is_file():
                continue
        except OSError:
            continue
        candidates.append((int(match.group(1) or "0"), path))
    candidates.sort(key=lambda item: item[0])
    return [path for _, path in candidates[:max_files]]


def log_summary(log_dir: Path) -> dict[str, Any]:
    """Sintesi onesta per `/diagnostics`: nessun percorso host."""

    files = log_files(log_dir)
    return {"files": len(files), "format": "json_lines", "redacted": True}


def _read_tail(path: Path, *, max_bytes: int = MAX_FILE_BYTES) -> list[tuple[int, str]]:
    """Righe del file (numero di riga assoluto 0-based, testo), in ordine crescente.

    Se il file supera ``max_bytes`` si legge solo la coda e si conta il numero
    di righe del prefisso per mantenere stabili i numeri di riga.
    """

    try:
        size = path.stat().st_size
        if size <= 0:
            return []
        start = max(0, size - max_bytes)
        with path.open("rb") as handle:
            prefix_newlines = 0
            skip_first = False
            if start > 0:
                handle.seek(start - 1)
                skip_first = handle.read(1) != b"\n"
                handle.seek(0)
                remaining = start
                while remaining > 0:
                    chunk = handle.read(min(_MAX_PREFIX_CHUNK, remaining))
                    if not chunk:
                        break
                    prefix_newlines += chunk.count(b"\n")
                    remaining -= len(chunk)
                handle.seek(start)
            tail = handle.read()
    except OSError:
        return []
    lines = tail.decode("utf-8", errors="replace").splitlines()
    offset = prefix_newlines
    if start > 0 and skip_first and lines:
        # La prima riga della coda è un frammento di una riga iniziata prima.
        lines = lines[1:]
        offset += 1
    return [(offset + index, line) for index, line in enumerate(lines)]


def _parse_ts(raw: Any) -> datetime | None:
    if not isinstance(raw, str) or not raw:
        return None
    try:
        value = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    return _aware_utc(value)


def _optional_text(redactor: Redactor, value: Any) -> str | None:
    if value is None or value == "":
        return None
    return redactor.redact_text(str(value))


def _entry_from_line(raw: str, redactor: Redactor) -> tuple[datetime, str, dict[str, Any]] | None:
    """Estrae ``(ts, level, entry)``; None se non è una riga di log valida."""

    try:
        payload = json.loads(raw)
    except (ValueError, TypeError):
        return None
    if not isinstance(payload, dict):
        return None
    ts = _parse_ts(payload.get("ts"))
    if ts is None:
        return None
    level_raw = payload.get("level")
    if not isinstance(level_raw, str):
        return None
    level = _LEVELS.get(level_raw.upper())
    if level is None:
        return None
    message_raw = payload.get("msg")
    if message_raw is None:
        # Fallback tollerante per righe strutturate che usano il nome del campo
        # OpenAPI (`message`) invece di quello del formatter interno (`msg`).
        message_raw = payload.get("message")
    if message_raw is None:
        return None
    message = redactor.redact_text(str(message_raw))
    if len(message) > MAX_MESSAGE_CHARS:
        message = message[: MAX_MESSAGE_CHARS - 1] + "…"
    component = payload.get("component")
    if not isinstance(component, str) or not component:
        logger = payload.get("logger")
        component = logger if isinstance(logger, str) and logger else None
    entry: dict[str, Any] = {
        "ts": iso_z(ts),
        "level": level,
        "message": message,
        "trace_id": _optional_text(redactor, payload.get("trace_id")),
        "run_id": _optional_text(redactor, payload.get("run_id")),
        "component": _optional_text(redactor, component),
    }
    return ts, level, entry


def encode_log_cursor(key: LogKey) -> str:
    """Codifica ``(ts, file_order, line_no)``; ``file_order`` 0 = file corrente."""

    ts, neg_order, line_no = key
    return encode_cursor(ts, f"{-neg_order}:{line_no}")


def decode_log_cursor(cursor: str) -> LogKey:
    ts, raw = decode_cursor(cursor)
    parts = raw.split(":")
    if len(parts) != 2:
        raise AppError(
            "validation_error",
            status=400,
            detail="Cursore di paginazione non valido.",
            action="Ripeti la richiesta senza `after`.",
            errors=[{"field": "query.after", "message": "cursore non valido", "type": "value_error"}],
        )
    try:
        file_order = int(parts[0])
        line_no = int(parts[1])
    except ValueError as exc:
        raise AppError(
            "validation_error",
            status=400,
            detail="Cursore di paginazione non valido.",
            action="Ripeti la richiesta senza `after`.",
            errors=[{"field": "query.after", "message": "cursore non valido", "type": "value_error"}],
        ) from exc
    return _aware_utc(ts), -file_order, line_no


def iter_log_entries(
    log_dir: Path,
    redactor: Redactor,
    *,
    level: str | None = None,
    component: str | None = None,
    run_id: str | None = None,
    trace_id: str | None = None,
    from_ts: datetime | None = None,
    to_ts: datetime | None = None,
    before_key: LogKey | None = None,
) -> Iterator[tuple[LogKey, dict[str, Any]]]:
    """Itera le righe di log filtrate, dalla più recente alla più vecchia."""

    files = log_files(log_dir)
    lower = _aware_utc(from_ts) if from_ts is not None else None
    upper = _aware_utc(to_ts) if to_ts is not None else None
    for file_order, path in enumerate(files):
        for line_no, raw in reversed(_read_tail(path)):
            parsed = _entry_from_line(raw, redactor)
            if parsed is None:
                continue
            ts, entry_level, entry = parsed
            key: LogKey = (ts, -file_order, line_no)
            if before_key is not None and key >= before_key:
                # Già restituita in una pagina precedente (ordine decrescente).
                continue
            if level is not None and entry_level != level:
                continue
            if component is not None and entry.get("component") != component:
                continue
            if run_id is not None and entry.get("run_id") != run_id:
                continue
            if trace_id is not None and entry.get("trace_id") != trace_id:
                continue
            if lower is not None and ts < lower:
                continue
            if upper is not None and ts > upper:
                continue
            yield key, entry


def list_logs(
    log_dir: Path,
    redactor: Redactor,
    *,
    level: str | None = None,
    component: str | None = None,
    run_id: str | None = None,
    trace_id: str | None = None,
    from_ts: datetime | None = None,
    to_ts: datetime | None = None,
    limit: int | None = None,
    after: str | None = None,
) -> LogPage:
    """Pagina di log redatti; ``next_cursor`` è None quando non ci sono altri elementi."""

    page_size = clamp_limit(limit)
    cursor_key = decode_log_cursor(after) if after else None
    items: list[dict[str, Any]] = []
    keys: list[LogKey] = []
    for key, entry in iter_log_entries(
        log_dir,
        redactor,
        level=level,
        component=component,
        run_id=run_id,
        trace_id=trace_id,
        from_ts=from_ts,
        to_ts=to_ts,
        before_key=cursor_key,
    ):
        items.append(entry)
        keys.append(key)
        if len(items) > page_size:
            break
    has_more = len(items) > page_size
    visible = items[:page_size]
    next_cursor = encode_log_cursor(keys[page_size - 1]) if has_more and page_size > 0 else None
    return LogPage(items=visible, next_cursor=next_cursor)


def read_recent_logs(log_dir: Path, redactor: Redactor, *, limit: int = 200) -> list[dict[str, Any]]:
    """Ultime ``limit`` righe redatte (per il report diagnostico)."""

    return list_logs(log_dir, redactor, limit=limit).items


__all__ = [
    "MAX_FILE_BYTES",
    "MAX_LOG_FILES",
    "LogKey",
    "LogPage",
    "decode_log_cursor",
    "encode_log_cursor",
    "iter_log_entries",
    "list_logs",
    "log_files",
    "log_summary",
    "read_recent_logs",
]
