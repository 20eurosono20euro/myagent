#!/usr/bin/env bash
# Solo test pytest del modulo backend.
set -euo pipefail

cd "$(dirname "$0")/.."
exec "${PYTHON:-.venv/bin/python}" -m pytest "$@"
