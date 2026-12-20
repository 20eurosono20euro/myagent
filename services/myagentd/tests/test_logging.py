"""Logging strutturato: JSON Lines, trace_id, redazione, rotazione, permessi."""

from __future__ import annotations

import io
import json
import logging
import stat
from pathlib import Path

from myagentd.core.logging import configure_logging, get_logger, reset_trace_id, set_trace_id
from myagentd.core.redaction import REDACTED, Redactor
from myagentd.core.settings import Settings

SECRET = "sk-log-segreto-9876543210"


def _read_lines(path: Path) -> list[dict[str, object]]:
    text = path.read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def _cleanup_root() -> None:
    root = logging.getLogger()
    for handler in list(root.handlers):
        root.removeHandler(handler)
        handler.close()


def test_json_log_has_fields_and_redacts(tmp_path: Path) -> None:
    settings = Settings(
        data_dir=tmp_path / "data",
        config_dir=tmp_path / "config",
        runtime_dir=tmp_path / "run",
        log_dir=tmp_path / "logs",
        log_json=True,
    )
    redactor = Redactor()
    stream = io.StringIO()
    configure_logging(settings, redactor=redactor, stream=stream, force=True)
    try:
        log_path = settings.resolve_paths().log_dir / "myagentd.log"
        assert log_path.exists()
        assert stat.S_IMODE(log_path.stat().st_mode) == 0o600
        log = get_logger("myagentd.test", redactor=redactor)
        token = set_trace_id("tr_test_123")
        try:
            log.info("chiave %s", SECRET, user="mario", api_key="valore-api-key")
            log.warning("operazione sensibile", target="provider", password="pw")
        finally:
            reset_trace_id(token)
        for handler in logging.getLogger().handlers:
            handler.flush()
        lines = _read_lines(log_path)
        assert len(lines) == 2
        first, second = lines
        assert first["level"] == "INFO"
        assert first["component"] == "myagentd.test"
        assert first["trace_id"] == "tr_test_123"
        assert first["user"] == "mario"
        assert first["api_key"] == REDACTED
        assert SECRET not in json.dumps(first)
        assert REDACTED in str(first["msg"])
        assert second["level"] == "WARNING"
        assert second["password"] == REDACTED
        # Anche lo stream di console è JSON e redatto
        console = stream.getvalue()
        assert SECRET not in console
        assert "tr_test_123" in console
    finally:
        _cleanup_root()


def test_exception_log_redacts_secret(tmp_path: Path) -> None:
    settings = Settings(
        data_dir=tmp_path / "data",
        config_dir=tmp_path / "config",
        runtime_dir=tmp_path / "run",
        log_dir=tmp_path / "logs",
        log_json=True,
    )
    redactor = Redactor()
    configure_logging(settings, redactor=redactor, stream=io.StringIO(), force=True)
    try:
        log = get_logger("myagentd.test", redactor=redactor)
        try:
            raise RuntimeError(f"busta con segreto {SECRET}")
        except RuntimeError:
            log.exception("errore durante il test")
        for handler in logging.getLogger().handlers:
            handler.flush()
        lines = _read_lines(settings.resolve_paths().log_dir / "myagentd.log")
        assert len(lines) == 1
        record = lines[0]
        assert record["level"] == "ERROR"
        assert "exception" in record
        assert SECRET not in json.dumps(record)
        assert REDACTED in str(record["exception"])
    finally:
        _cleanup_root()


def test_text_log_mode_redacts(tmp_path: Path) -> None:
    settings = Settings(
        data_dir=tmp_path / "data",
        config_dir=tmp_path / "config",
        runtime_dir=tmp_path / "run",
        log_dir=tmp_path / "logs",
        log_json=False,
    )
    redactor = Redactor()
    stream = io.StringIO()
    configure_logging(settings, redactor=redactor, stream=stream, force=True)
    try:
        log = get_logger("myagentd.test", redactor=redactor)
        token = set_trace_id("tr_text_1")
        try:
            log.info("chiave %s", SECRET, user="mario")
        finally:
            reset_trace_id(token)
        for handler in logging.getLogger().handlers:
            handler.flush()
        text = (settings.resolve_paths().log_dir / "myagentd.log").read_text(encoding="utf-8")
        assert SECRET not in text
        assert "tr_text_1" in text
        assert "myagentd.test" in text
        assert "user=mario" in text
        console = stream.getvalue()
        assert SECRET not in console
        # Il file in modalità testo non è JSON
        assert not text.lstrip().startswith("{")
    finally:
        _cleanup_root()


def test_log_file_rotation(tmp_path: Path) -> None:
    settings = Settings(
        data_dir=tmp_path / "data",
        config_dir=tmp_path / "config",
        runtime_dir=tmp_path / "run",
        log_dir=tmp_path / "logs",
        log_json=True,
        log_rotate_bytes=1024,
        log_backup_count=1,
    )
    configure_logging(settings, redactor=Redactor(), stream=io.StringIO(), force=True)
    try:
        log = get_logger("myagentd.rotate")
        for index in range(80):
            log.info("evento numero %d con un po' di testo per riempire il file", index, n=index)
        for handler in logging.getLogger().handlers:
            handler.flush()
        log_dir = settings.resolve_paths().log_dir
        assert (log_dir / "myagentd.log").exists()
        assert (log_dir / "myagentd.log.1").exists()
    finally:
        _cleanup_root()
