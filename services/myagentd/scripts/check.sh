#!/usr/bin/env bash
# Verifiche locali del modulo backend: ruff + mypy + pytest.
set -euo pipefail

cd "$(dirname "$0")/.."
PY="${PYTHON:-.venv/bin/python}"

"$PY" -m ruff check myagentd tests
"$PY" -m ruff format --check myagentd tests
"$PY" -m mypy myagentd
"$PY" -m pytest "$@"
