#!/usr/bin/env bash
# Gate locale completo di mYagent (equivalente a `make check-all`).
#
# Uso:
#   scripts/check-all.sh [--skip-backend]
#
# Esegue, in ordine e con etichette:
#   - backend: services/myagentd/scripts/check.sh (ruff, format, mypy, pytest);
#   - frontend: pnpm verify (typecheck, test, audit:css, build);
#   - contratto API: pnpm api:check (drift del client generato da OpenAPI);
#   - documentazione: docs-link-check, secret-scan, version-sync;
#   - git diff --check (spazi bianchi e marker di conflitto);
#   - workflow: actionlint (se presente) e check-case-collisions.mjs (se presente).
#
# Ogni passo è etichettato; un fallimento non ferma gli altri passi e a fine
# corsa viene stampato un riepilogo. Il codice di uscita è 1 se almeno un passo
# è fallito, 2 per errori d'uso o strumenti di base mancanti. Con
# --skip-backend il solo backend viene saltato (es. virtualenv non pronto).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

SKIP_BACKEND=0

usage() {
  cat <<'EOF'
Uso: scripts/check-all.sh [--skip-backend]

  --skip-backend  salta la verifica del backend (ruff, format, mypy, pytest)
  -h, --help      mostra questo aiuto

Il gate locale completo si esegue anche con `make check-all`.
EOF
}

for arg in "$@"; do
  case "$arg" in
    --skip-backend) SKIP_BACKEND=1 ;;
    -h|--help) usage; exit 0 ;;
    *)
      echo "check-all: opzione sconosciuta: $arg" >&2
      usage >&2
      exit 2
      ;;
  esac
done

for tool in git node pnpm; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    echo "check-all: '$tool' non trovato nel PATH" >&2
    exit 2
  fi
done

# actionlint: prima nel PATH, poi come binario singolo in /tmp/actionlint.
ACTIONLINT=""
if command -v actionlint >/dev/null 2>&1; then
  ACTIONLINT="$(command -v actionlint)"
elif [ -x /tmp/actionlint ]; then
  ACTIONLINT=/tmp/actionlint
fi

LABELS=()
STATUSES=()
failures=0
skipped=0

run_step() {
  local label="$1"
  shift
  printf '\n==> %s\n' "$label"
  if "$@"; then
    LABELS+=("$label")
    STATUSES+=("OK")
  else
    local rc=$?
    LABELS+=("$label")
    STATUSES+=("KO")
    failures=$((failures + 1))
    printf 'check-all: passo fallito (exit %s): %s\n' "$rc" "$label" >&2
  fi
}

skip_step() {
  local label="$1"
  local reason="$2"
  printf '\n==> %s\n' "$label"
  printf 'check-all: saltato: %s\n' "$reason"
  LABELS+=("$label")
  STATUSES+=("skip")
  skipped=$((skipped + 1))
}

step_backend() {
  if [ ! -x services/myagentd/.venv/bin/python ]; then
    echo "check-all: virtualenv backend mancante in services/myagentd/.venv" >&2
    echo "  crea l'ambiente: cd services/myagentd && python3 -m venv .venv" >&2
    echo "  poi: .venv/bin/python -m pip install -e '.[dev]'" >&2
    echo "  oppure salta il backend con: scripts/check-all.sh --skip-backend" >&2
    return 1
  fi
  services/myagentd/scripts/check.sh
}

# --- Backend -------------------------------------------------------------
if [ "$SKIP_BACKEND" -eq 1 ]; then
  skip_step "backend: ruff + format + mypy + pytest (services/myagentd/scripts/check.sh)" \
    "--skip-backend"
else
  run_step "backend: ruff + format + mypy + pytest (services/myagentd/scripts/check.sh)" \
    step_backend
fi

# --- Frontend ------------------------------------------------------------
run_step "frontend: pnpm verify (typecheck, test, audit:css, build)" pnpm verify

# --- Contratto API -------------------------------------------------------
run_step "api: pnpm api:check (client TypeScript generato da OpenAPI)" pnpm api:check

# --- Documentazione, segreti e versioni ----------------------------------
run_step "docs: node scripts/docs-link-check.mjs" node scripts/docs-link-check.mjs
run_step "segreti: node scripts/secret-scan.mjs" node scripts/secret-scan.mjs
run_step "versioni: node scripts/version-sync.mjs" node scripts/version-sync.mjs

# --- Igiene del diff ------------------------------------------------------
run_step "git: git diff --check" git diff --check

# --- Workflow GitHub e collisioni di case ---------------------------------
if [ -n "$ACTIONLINT" ]; then
  run_step "workflow: actionlint ($ACTIONLINT) su .github/workflows/*.yml" \
    "$ACTIONLINT" .github/workflows/*.yml
else
  skip_step "workflow: actionlint su .github/workflows/*.yml" \
    "actionlint non trovato (installa actionlint o mettilo in /tmp/actionlint)"
fi

if [ -f scripts/check-case-collisions.mjs ]; then
  run_step "workflow: node scripts/check-case-collisions.mjs" \
    node scripts/check-case-collisions.mjs
else
  skip_step "workflow: node scripts/check-case-collisions.mjs" \
    "scripts/check-case-collisions.mjs non presente"
fi

# --- Riepilogo -------------------------------------------------------------
total=${#LABELS[@]}
executed=$((total - skipped))
printf '\n===== Riepilogo check-all =====\n'
for i in "${!LABELS[@]}"; do
  printf '[%-4s] %s\n' "${STATUSES[$i]}" "${LABELS[$i]}"
done

if [ "$failures" -gt 0 ]; then
  printf '\ncheck-all: %d passo/i fallito/i su %d eseguiti (%d saltati)\n' \
    "$failures" "$executed" "$skipped" >&2
  exit 1
fi
if [ "$skipped" -gt 0 ]; then
  printf '\ncheck-all: %d passi eseguiti superati, %d saltati\n' "$executed" "$skipped"
else
  printf '\ncheck-all: tutti i %d passi superati\n' "$total"
fi
