"""Costanti di versione del daemon.

`VERSION` va tenuta allineata a `pyproject.toml` (test in `tests/test_version.py`).
`API_VERSION` è la major version del contratto `/api/v1` (docs/api/contract.md §1).
"""

from __future__ import annotations

APP_NAME = "mYagent"
DAEMON_NAME = "myagentd"
VERSION = "0.1.0.dev0"
API_VERSION = "v1"
API_PREFIX = f"/api/{API_VERSION}"
SCHEMA_VERSION = 1
