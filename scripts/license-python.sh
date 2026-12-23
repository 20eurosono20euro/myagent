#!/usr/bin/env bash
# Genera l'inventario licenze Python (JSON) da passare a scripts/license-check.mjs.
#
# Uso:
#   PYTHON=services/myagentd/.venv/bin/python scripts/license-python.sh [out]
#   PYTHON=python scripts/license-python.sh reports/pip-licenses.json   # CI
#
# Richiede `pip-licenses` (vedi .github/workflows/ci.yml per la versione
# pinnata). Si usa `--from all`: il JSON contiene License-Expression,
# License-Classifier e License-Metadata separati, cosi' license-check.mjs puo'
# scegliere il dato piu' preciso (espressione SPDX prima, poi metadati,
# classificatore come fallback). Lo script parte dalla radice del repository.

set -euo pipefail

cd "$(dirname "$0")/.."
PY="${PYTHON:-python3}"
OUT="${1:-reports/pip-licenses.json}"

mkdir -p "$(dirname "$OUT")"

"$PY" -m piplicenses --format=json --from all --output-file "$OUT" >/dev/null

echo "Inventario licenze Python: $OUT ($(wc -c < "$OUT" | tr -d ' ') byte)"
