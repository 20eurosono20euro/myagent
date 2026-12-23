#!/usr/bin/env bash
# Audit delle dipendenze Python con pip-audit (supply chain CI).
#
# Uso:
#   PYTHON=services/myagentd/.venv/bin/python scripts/audit-python.sh
#   PYTHON=python scripts/audit-python.sh   # CI (vedi .github/workflows/ci.yml)
#
# Policy (ADR-0011 / Q-01):
#   - si fallisce su QUALSIASI vulnerabilita' nota riportata da pip-audit
#     sull'ambiente installato (runtime + dev);
#   - pip-audit legge gli advisory PyPI/OSV, che non espongono in modo
#     affidabile una severita' CVSS uniforme: filtrare solo HIGH/CRITICAL
#     rischierebbe di far passare in silenzio vulnerabilita' medie;
#   - il pacchetto editabile myagentd (codice del repository) e' escluso con
#     --skip-editable, ma tutte le sue dipendenze installate sono analizzate;
#   - eventuali eccezioni vanno aggiunte SOLO qui in IGNORES, una per riga,
#     con ID advisory e motivazione in commento, e rivalidate a ogni review.
#
# Nota su pip: in CI il job backend pinna `pip==26.3.1` prima di installare le
# dipendenze (vedi .github/workflows/ci.yml). Serve perche' pip-audit analizza
# anche il pip dell'ambiente: il pip bundled di setup-python puo' essere piu'
# vecchio e avere advisory note (es. pip 26.0.1: PYSEC-2026-196/2875/2876/3721,
# corretti in 26.1.2/26.2). Se in futuro pip risulta vulnerabile, si aggiorna
# il pin in CI, non si aggiunge un ignore.
#
# Exit code: 0 se non ci sono vulnerabilita' note (o solo quelle in IGNORES),
# 1 altrimenti; l'output e' in formato colonne leggibile nei log CI.

set -euo pipefail

cd "$(dirname "$0")/.."
PY="${PYTHON:-python3}"

# Lista di ignore motivati (vuota: nessuna eccezione attiva).
# Esempio: "GHSA-xxxx-yyyy-zzzz  # motivazione + data di scadenza review"
IGNORES=()

args=(--skip-editable --progress-spinner off --format columns)
for id in "${IGNORES[@]}"; do
  args+=(--ignore-vuln "$id")
done

"$PY" -m pip_audit "${args[@]}" "$@"
