"""Logging strutturato e redatto (B-01, docs/03-security.md §5.2, §10).

- JSON Lines su file (`<log_dir>/myagentd.log`, permessi 0600, rotazione) e su
  stderr, oppure formato testuale se `log_json=False` (sviluppo/test);
- ogni record ha `trace_id` (dal contextvar della richiesta) e `component`;
- i campi extra vengono redatti con `Redactor` prima della serializzazione;
- `logger.exception` conserva il traceback solo nei log redatti, mai nelle
  risposte HTTP.
"""

from __future__ import annotations

import contextlib
import json
import logging
import logging.handlers
import sys
from collections.abc import Mapping
from contextvars import ContextVar, Token
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TextIO

from myagentd.core.paths import ensure_private_file
from myagentd.core.redaction import Redactor, default_redactor
from myagentd.core.settings import Settings

_trace_id_var: ContextVar[str | None] = ContextVar("myagentd_trace_id", default=None)

_STANDARD_RECORD_ATTRS = frozenset(
    {
        "name",
        "msg",
        "args",
        "levelname",
        "levelno",
        "pathname",
        "filename",
        "module",
        "exc_info",
        "exc_text",
        "stack_info",
        "lineno",
        "funcName",
        "created",
        "msecs",
        "relativeCreated",
        "thread",
        "threadName",
        "processName",
        "process",
        "message",
        "asctime",
        "taskName",
    }
)

_HANDLER_MARKER = "_myagentd_handler"


def set_trace_id(trace_id: str | None) -> Token[str | None]:
    """Imposta il trace_id corrente per il contesto asincrono."""

    return _trace_id_var.set(trace_id)


def reset_trace_id(token: Token[str | None]) -> None:
    _trace_id_var.reset(token)


def get_trace_id() -> str | None:
    return _trace_id_var.get()


def utc_now() -> datetime:
    return datetime.now(UTC)


def iso_z(value: datetime) -> str:
    """ISO 8601 UTC con `Z` (docs/api/contract.md §1)."""

    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class _TraceFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "trace_id"):
            record.trace_id = get_trace_id()
        return True


class JsonFormatter(logging.Formatter):
    """Formatta un record come singola riga JSON redatta."""

    def __init__(self, redactor: Redactor | None = None) -> None:
        super().__init__()
        self._redactor = redactor or default_redactor

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": iso_z(datetime.fromtimestamp(record.created, tz=UTC)),
            "level": record.levelname,
            "logger": record.name,
            "component": str(getattr(record, "component", record.name)),
            "msg": self._redactor.redact_text(record.getMessage()),
        }
        trace_id = getattr(record, "trace_id", None) or get_trace_id()
        if trace_id:
            payload["trace_id"] = trace_id
        extras: dict[str, Any] = {}
        for key, value in record.__dict__.items():
            if key in _STANDARD_RECORD_ATTRS or key.startswith("_") or key in {"component", "trace_id"}:
                continue
            extras[key] = value
        if extras:
            payload.update({str(k): v for k, v in dict(self._redactor.redact(extras)).items()})
        if record.exc_info and record.exc_info[0] is not None:
            payload["exception"] = self._redactor.redact_text(self.formatException(record.exc_info))
        if record.stack_info:
            payload["stack"] = self._redactor.redact_text(self.formatStack(record.stack_info))
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


class TextFormatter(logging.Formatter):
    """Formato leggibile per sviluppo/test; redatto anch'esso."""

    def __init__(self, redactor: Redactor | None = None) -> None:
        super().__init__()
        self._redactor = redactor or default_redactor

    def format(self, record: logging.LogRecord) -> str:
        ts = iso_z(datetime.fromtimestamp(record.created, tz=UTC))
        trace_id = getattr(record, "trace_id", None) or get_trace_id()
        component = str(getattr(record, "component", record.name))
        suffix = f" trace_id={trace_id}" if trace_id else ""
        extras = {
            key: value
            for key, value in record.__dict__.items()
            if key not in _STANDARD_RECORD_ATTRS
            and not key.startswith("_")
            and key not in {"component", "trace_id"}
        }
        extra_text = ""
        if extras:
            safe = self._redactor.redact(extras)
            extra_text = " " + " ".join(f"{key}={safe[key]}" for key in sorted(safe))
        text = f"{ts} {record.levelname} [{component}]{suffix} {record.getMessage()}{extra_text}"
        if record.exc_info and record.exc_info[0] is not None:
            text += "\n" + self.formatException(record.exc_info)
        if record.stack_info:
            text += "\n" + self.formatStack(record.stack_info)
        return self._redactor.redact_text(text)


class ComponentLogger:
    """Logger con componente fisso e `extra` sicuri via keyword."""

    def __init__(self, component: str, redactor: Redactor | None = None) -> None:
        self.component = component
        self._logger = logging.getLogger(component)
        self._redactor = redactor or default_redactor

    def _extra(self, extra: Mapping[str, Any] | None) -> dict[str, Any]:
        merged: dict[str, Any] = {"component": self.component}
        if extra:
            merged.update(extra)
        return dict(self._redactor.redact(merged))

    def debug(self, message: object, *args: object, **extra: Any) -> None:
        self._logger.debug(str(message), *args, extra=self._extra(extra))

    def info(self, message: object, *args: object, **extra: Any) -> None:
        self._logger.info(str(message), *args, extra=self._extra(extra))

    def warning(self, message: object, *args: object, **extra: Any) -> None:
        self._logger.warning(str(message), *args, extra=self._extra(extra))

    def error(self, message: object, *args: object, exc_info: bool = False, **extra: Any) -> None:
        self._logger.error(str(message), *args, exc_info=exc_info, extra=self._extra(extra))

    def exception(self, message: object, *args: object, **extra: Any) -> None:
        self._logger.exception(str(message), *args, extra=self._extra(extra))


def get_logger(component: str, redactor: Redactor | None = None) -> ComponentLogger:
    """Componente di log, es. `get_logger("myagentd.api")`."""

    return ComponentLogger(component, redactor=redactor)


def _build_formatter(settings: Settings, redactor: Redactor) -> logging.Formatter:
    return JsonFormatter(redactor) if settings.log_json else TextFormatter(redactor)


def _remove_owned_handlers(root: logging.Logger) -> None:
    for handler in list(root.handlers):
        if getattr(handler, _HANDLER_MARKER, False):
            root.removeHandler(handler)
            with contextlib.suppress(Exception):
                handler.close()


def configure_logging(
    settings: Settings,
    *,
    redactor: Redactor | None = None,
    stream: TextIO | None = None,
    log_file: Path | None = None,
    force: bool = False,
) -> None:
    """Configura il logger root (idempotente: sostituisce solo i propri handler)."""

    active_redactor = redactor or default_redactor
    root = logging.getLogger()
    if force:
        for handler in list(root.handlers):
            root.removeHandler(handler)
            with contextlib.suppress(Exception):
                handler.close()
    else:
        _remove_owned_handlers(root)
    root.setLevel(settings.log_level)
    trace_filter = _TraceFilter()
    formatter = _build_formatter(settings, active_redactor)

    console = logging.StreamHandler(stream or sys.stderr)
    console.setFormatter(formatter)
    console.addFilter(trace_filter)
    setattr(console, _HANDLER_MARKER, True)
    root.addHandler(console)

    target = log_file if log_file is not None else settings.resolve_paths().log_dir / "myagentd.log"
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.handlers.RotatingFileHandler(
            target,
            maxBytes=settings.log_rotate_bytes,
            backupCount=settings.log_backup_count,
            encoding="utf-8",
        )
        ensure_private_file(target)
        file_handler.setFormatter(formatter)
        file_handler.addFilter(trace_filter)
        setattr(file_handler, _HANDLER_MARKER, True)
        root.addHandler(file_handler)
    except OSError:
        # Se la directory dei log non è scrivibile, il servizio continua a
        # loggare su stderr; l'errore emergerà da `doctor`/diagnostica.
        root.warning("file di log non scrivibile: %s", target)

    # Librerie rumorose: nessun body/header nei log di terzi.
    for noisy in ("httpx", "httpcore", "urllib3", "uvicorn.access"):
        logging.getLogger(noisy).setLevel(max(logging.WARNING, logging.getLogger().level))


__all__ = [
    "ComponentLogger",
    "JsonFormatter",
    "TextFormatter",
    "configure_logging",
    "get_logger",
    "get_trace_id",
    "iso_z",
    "reset_trace_id",
    "set_trace_id",
    "utc_now",
]
