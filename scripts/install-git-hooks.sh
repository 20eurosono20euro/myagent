#!/usr/bin/env bash
# Installa gli hook Git locali di mYagent: core.hooksPath = .githooks.
#
# Uso: scripts/install-git-hooks.sh (oppure `make hooks`).
# Idempotente: se core.hooksPath è già .githooks non riscrive nulla e lo dice.
# Non modifica la configurazione globale di Git: vale solo per questo clone.
set -euo pipefail

ROOT="$(git rev-parse --show-toplevel 2>/dev/null)" || {
  echo "install-git-hooks: non sono in un repository Git" >&2
  exit 1
}
cd "$ROOT"

HOOKS_DIR=".githooks"
PRE_COMMIT="$HOOKS_DIR/pre-commit"

if [ ! -f "$PRE_COMMIT" ]; then
  echo "install-git-hooks: $PRE_COMMIT non trovato" >&2
  exit 1
fi
if [ ! -x "$PRE_COMMIT" ]; then
  chmod +x "$PRE_COMMIT"
  echo "install-git-hooks: reso eseguibile $PRE_COMMIT"
fi

CURRENT="$(git config --local --get core.hooksPath || true)"
if [ "$CURRENT" = "$HOOKS_DIR" ]; then
  echo "install-git-hooks: hook Git già installati (core.hooksPath = $HOOKS_DIR)"
else
  if [ -n "$CURRENT" ]; then
    echo "install-git-hooks: sostituisco core.hooksPath esistente ($CURRENT) con $HOOKS_DIR"
  fi
  git config --local core.hooksPath "$HOOKS_DIR"
  echo "install-git-hooks: hook Git installati (core.hooksPath = $HOOKS_DIR)"
fi

echo "install-git-hooks: il pre-commit esegue controlli rapidi su spazi bianchi, segreti, ruff e versioni"
echo "install-git-hooks: il gate completo resta 'make check-all'; per saltare una volta: git commit --no-verify"
