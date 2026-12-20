"""Impostazioni, percorsi XDG e controlli Host/Origin."""

from __future__ import annotations

import os
import stat
from pathlib import Path

import pytest
from myagentd.core.http import (
    format_host_header,
    host_allowed,
    is_loopback_host,
    normalize_host,
    origin_allowed,
)
from myagentd.core.paths import ensure_directories, ensure_private_file, resolve_paths
from myagentd.core.settings import Settings
from pydantic import ValidationError


def test_settings_defaults() -> None:
    settings = Settings()
    assert settings.operator_host == "127.0.0.1"
    assert settings.operator_port == 8765
    assert settings.admin_host == "127.0.0.1"
    assert settings.admin_port == 8766
    assert settings.admin_enabled is True
    assert settings.vault_mode == "auto"
    assert settings.openapi_enabled is True
    assert settings.log_json is True
    assert "127.0.0.1" in settings.trusted_hosts
    assert "tauri://localhost" in settings.cors_allow_origins
    assert settings.vault_passphrase is None


def test_settings_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MYAGENTD_OPERATOR_PORT", "9001")
    monkeypatch.setenv("MYAGENTD_ADMIN_PORT", "9002")
    monkeypatch.setenv("MYAGENTD_LOG_LEVEL", "debug")
    monkeypatch.setenv("MYAGENTD_VAULT_PASSPHRASE", "segretissima-passphrase")
    monkeypatch.setenv("MYAGENTD_TRUSTED_HOSTS", '["127.0.0.1","box.tailnet.ts.net"]')
    settings = Settings()
    assert settings.operator_port == 9001
    assert settings.admin_port == 9002
    assert settings.log_level == "DEBUG"
    assert settings.vault_passphrase is not None
    assert settings.vault_passphrase.get_secret_value() == "segretissima-passphrase"
    assert "box.tailnet.ts.net" in settings.trusted_hosts


def test_settings_rejects_non_loopback_listeners() -> None:
    with pytest.raises(ValidationError, match="loopback"):
        Settings(admin_host="0.0.0.0")
    with pytest.raises(ValidationError, match="loopback"):
        Settings(operator_host="192.168.1.10")
    with pytest.raises(ValidationError, match="loopback"):
        Settings(operator_host="example.com")


def test_settings_rejects_same_ports() -> None:
    with pytest.raises(ValidationError, match="diversi"):
        Settings(operator_port=8765, admin_port=8765)


def test_settings_rejects_invalid_ports() -> None:
    with pytest.raises(ValidationError):
        Settings(operator_port=0)
    with pytest.raises(ValidationError):
        Settings(admin_port=70000)


def test_public_summary_has_no_secret() -> None:
    settings = Settings(vault_passphrase="non-deve-comparire")
    summary = settings.public_summary()
    assert "non-deve-comparire" not in repr(summary)
    assert summary["operator_listener"] == "127.0.0.1:8765"
    assert summary["admin_listener"] == "127.0.0.1:8766"


def test_resolve_paths_xdg(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg-data"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg-config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "xdg-state"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "xdg-run"))
    paths = resolve_paths()
    assert paths.data_dir == tmp_path / "xdg-data" / "myagentd"
    assert paths.config_dir == tmp_path / "xdg-config" / "myagentd"
    assert paths.runtime_dir == tmp_path / "xdg-run" / "myagentd"
    assert paths.log_dir == tmp_path / "xdg-state" / "myagentd" / "logs"
    assert paths.db_path == paths.data_dir / "myagentd.sqlite3"
    assert paths.vault_file == paths.data_dir / "vault.json"


def test_resolve_paths_overrides() -> None:
    paths = resolve_paths(data_dir="/tmp/x/data", db_path="/tmp/x/custom.db")
    assert paths.data_dir == Path("/tmp/x/data")
    assert paths.db_path == Path("/tmp/x/custom.db")
    assert paths.vault_file == Path("/tmp/x/data/vault.json")


def test_ensure_directories_private(tmp_path: Path) -> None:
    paths = resolve_paths(
        data_dir=tmp_path / "d",
        config_dir=tmp_path / "c",
        runtime_dir=tmp_path / "r",
        log_dir=tmp_path / "l",
        db_path=tmp_path / "d" / "db.sqlite3",
    )
    ensure_directories(paths)
    for directory in (paths.data_dir, paths.config_dir, paths.runtime_dir, paths.log_dir, paths.state_dir):
        assert directory.is_dir()
        assert stat.S_IMODE(directory.stat().st_mode) == 0o700
    secret_file = paths.data_dir / "secret.txt"
    secret_file.write_text("x")
    secret_file.chmod(0o644)
    ensure_private_file(secret_file)
    assert stat.S_IMODE(secret_file.stat().st_mode) == 0o600


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("127.0.0.1:8765", "127.0.0.1"),
        ("LOCALHOST", "localhost"),
        ("[::1]:8765", "[::1]"),
        ("fedora.tailnet.ts.net", "fedora.tailnet.ts.net"),
        ("", ""),
    ],
)
def test_normalize_host(header: str, expected: str) -> None:
    assert normalize_host(header) == expected


def test_loopback_detection() -> None:
    assert is_loopback_host("127.0.0.1")
    assert is_loopback_host("localhost")
    assert is_loopback_host("::1")
    assert is_loopback_host("[::1]")
    assert not is_loopback_host("10.0.0.1")
    assert not is_loopback_host("0.0.0.0")
    assert not is_loopback_host("127.0.0.1.evil.example")


def test_host_allowlist() -> None:
    allowed = ["127.0.0.1", "localhost", "[::1]", "*.ts.net"]
    assert host_allowed("127.0.0.1:8765", allowed)
    assert host_allowed("localhost:8765", allowed)
    assert host_allowed("[::1]:8765", allowed)
    assert host_allowed("fedora.tailnet.ts.net", allowed)
    assert host_allowed("fedora.tailnet.ts.net:443", allowed)
    assert not host_allowed("evil.example", allowed)
    assert not host_allowed("ts.net.evil.example", allowed)
    assert not host_allowed("evilts.net", allowed)
    assert not host_allowed("", allowed)


def test_origin_allowlist() -> None:
    allowed = ["tauri://localhost", "http://tauri.localhost", "http://127.0.0.1:5173"]
    assert origin_allowed("tauri://localhost", allowed)
    assert origin_allowed("TAURI://LOCALHOST", allowed)
    assert origin_allowed("http://127.0.0.1:5173/", allowed)
    assert not origin_allowed("https://evil.example", allowed)
    assert not origin_allowed("null", allowed)
    assert not origin_allowed("", allowed)
    assert origin_allowed("https://anything.example", ["*"])


def test_format_host_header_ipv6() -> None:
    assert format_host_header("127.0.0.1", 8765) == "127.0.0.1:8765"
    assert format_host_header("::1", 8765) == "[::1]:8765"


def test_test_env_clean(monkeypatch: pytest.MonkeyPatch) -> None:
    """La fixture autouse rimuove MYAGENTD_*: Settings non vede residui esterni."""

    assert not any(key.startswith("MYAGENTD_") for key in os.environ)
    assert Settings().vault_passphrase is None
