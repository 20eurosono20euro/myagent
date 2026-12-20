"""Versione del pacchetto e coerenza con pyproject.toml."""

from __future__ import annotations

import tomllib
from pathlib import Path

import myagentd
from myagentd.core import version


def test_version_constants() -> None:
    assert myagentd.__version__ == version.VERSION
    assert version.API_VERSION == "v1"
    assert version.API_PREFIX == "/api/v1"


def test_version_matches_pyproject() -> None:
    pyproject = Path(__file__).resolve().parents[1] / "pyproject.toml"
    data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    assert data["project"]["version"] == version.VERSION
    assert data["project"]["name"] == version.DAEMON_NAME
