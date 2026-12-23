#!/usr/bin/env bash
# Genera l'SBOM CycloneDX dell'ambiente Python in cui e' installato il backend.
#
# Uso:
#   PYTHON=services/myagentd/.venv/bin/python scripts/sbom-python.sh [out]
#   PYTHON=python scripts/sbom-python.sh reports/sbom-python.cdx.json   # CI
#
# Richiede `cyclonedx-bom` (comando `cyclonedx-py`, vedi .github/workflows/ci.yml
# per la versione pinnata). Lo script parte dalla radice del repository.

set -euo pipefail

cd "$(dirname "$0")/.."
PY="${PYTHON:-python3}"
OUT="${1:-reports/sbom-python.cdx.json}"

mkdir -p "$(dirname "$OUT")"

"$PY" -m cyclonedx_py environment \
  --sv 1.5 \
  --of JSON \
  -o "$OUT" \
  --validate

echo "SBOM Python: $OUT ($(wc -c < "$OUT" | tr -d ' ') byte)"
