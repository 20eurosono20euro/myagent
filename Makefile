# mYagent — comandi di sviluppo (Fase 1–3)
#
#   make install        installa le dipendenze del workspace pnpm
#   make dev            avvia l'anteprima Vite su http://127.0.0.1:5173
#   make test           typecheck + test frontend
#   make build          build di produzione dell'anteprima
#   make screenshot     avvia la preview, cattura le schermate e la ferma
#   make verify         test + build + screenshot
#   make backend-check  ruff + format + mypy + pytest di services/myagentd
#   make api-check      verifica che il client generato da OpenAPI sia allineato
#   make docs-check     link Markdown, secret scan e version sync
#   make workflows-check actionlint sui workflow e collisioni di case
#   make check-all      gate locale completo (scripts/check-all.sh)
#   make e2e-desktop    smoke E2E desktop: daemon reale + preview + browser
#   make hooks          installa gli hook Git locali (.githooks/pre-commit)
#   make clean          rimuove artefatti locali di build e cache
#
# `make check-all` è il gate locale completo; `make hooks` installa il
# pre-commit rapido. Dettagli e comandi per parte in CONTRIBUTING.md.
# Tauri e Android avranno target dedicati in Fase 4+; il backend si verifica
# con `make backend-check`.

SHELL := /bin/bash
CHROMIUM ?= /usr/bin/chromium-browser
PREVIEW_URL ?= http://127.0.0.1:4173/
ARGS ?=

.DEFAULT_GOAL := help
.PHONY: help install dev test build screenshot verify backend-check api-check \
        docs-check workflows-check check-all hooks clean e2e-desktop

help:
	@echo "mYagent — target disponibili:"
	@grep -E '^## ' Makefile | sed 's/^## /  /'

## install    installa le dipendenze pnpm
install:
	pnpm install --frozen-lockfile

## dev        avvia Vite in sviluppo
dev:
	pnpm dev

## test       typecheck + test
test:
	pnpm typecheck
	pnpm test

## build      build di produzione
build:
	pnpm build

## screenshot avvia la preview e cattura dashboard, Usage e Conversazione
screenshot:
	@set -eu; \
	LOG="$$(mktemp /tmp/myagent-preview.XXXXXX.log)"; \
	pnpm --filter @myagent/desktop preview >"$$LOG" 2>&1 & PID=$$!; \
	cleanup() { kill "$$PID" 2>/dev/null || true; rm -f "$$LOG"; }; \
	trap cleanup EXIT INT TERM; \
	for attempt in $$(seq 1 60); do \
	  if curl -fsS "$(PREVIEW_URL)" >/dev/null 2>&1; then break; fi; \
	  if ! kill -0 "$$PID" 2>/dev/null; then echo "preview terminata durante l'avvio"; cat "$$LOG"; exit 1; fi; \
	  sleep 0.25; \
	done; \
	curl -fsS "$(PREVIEW_URL)" >/dev/null || { echo "preview non pronta"; cat "$$LOG"; exit 1; }; \
	MYAGENT_PREVIEW_URL="$(PREVIEW_URL)" CHROMIUM_PATH="$(CHROMIUM)" pnpm screenshot; \
	MYAGENT_PREVIEW_URL="$(PREVIEW_URL)#/settings/usage" CHROMIUM_PATH="$(CHROMIUM)" pnpm screenshot:usage; \
	MYAGENT_PREVIEW_URL="$(PREVIEW_URL)#/conversations/usage-client" CHROMIUM_PATH="$(CHROMIUM)" pnpm screenshot:conversation

## verify     test, build e screenshot
verify: test build screenshot

## backend-check ruff, format, mypy e pytest di services/myagentd
backend-check:
	@if [ ! -x services/myagentd/.venv/bin/python ]; then \
	  echo "backend-check: virtualenv backend mancante in services/myagentd/.venv" >&2; \
	  echo "  crea l'ambiente: cd services/myagentd && python3 -m venv .venv" >&2; \
	  echo "  poi: .venv/bin/python -m pip install -e '.[dev]'" >&2; \
	  exit 1; \
	fi
	cd services/myagentd && ./scripts/check.sh

## api-check  verifica che il client generato da OpenAPI sia allineato
api-check:
	pnpm api:check

## docs-check link Markdown, secret scan e version sync
docs-check:
	node scripts/docs-link-check.mjs
	node scripts/secret-scan.mjs
	node scripts/version-sync.mjs

## workflows-check actionlint sui workflow e collisioni di case
workflows-check:
	@set -eu; \
	if command -v actionlint >/dev/null 2>&1; then ACTIONLINT=actionlint; \
	elif [ -x /tmp/actionlint ]; then ACTIONLINT=/tmp/actionlint; \
	else ACTIONLINT=""; fi; \
	if [ -n "$$ACTIONLINT" ]; then \
	  echo "workflows-check: actionlint ($$ACTIONLINT) su .github/workflows/*.yml"; \
	  "$$ACTIONLINT" .github/workflows/*.yml; \
	else \
	  echo "workflows-check: actionlint non trovato (installa actionlint o mettilo in /tmp/actionlint): salto il lint dei workflow"; \
	fi
	@if [ -f scripts/check-case-collisions.mjs ]; then \
	  node scripts/check-case-collisions.mjs; \
	else \
	  echo "workflows-check: scripts/check-case-collisions.mjs non presente: salto il controllo collisioni"; \
	fi

## check-all  gate locale completo; ARGS=--skip-backend salta il backend
check-all:
	./scripts/check-all.sh $(ARGS)

## e2e-desktop smoke E2E desktop contro daemon reale (richiede dist: pnpm build)
e2e-desktop:
	node scripts/e2e-desktop.mjs

## hooks      installa gli hook Git locali (.githooks/pre-commit)
hooks:
	./scripts/install-git-hooks.sh

## clean      rimuove artefatti locali di build e cache
clean:
	rm -rf apps/desktop/dist apps/desktop/coverage node_modules/.vite
	rm -rf services/myagentd/.pytest_cache services/myagentd/.mypy_cache services/myagentd/.ruff_cache
	rm -rf reports
	find services/myagentd -path services/myagentd/.venv -prune -o -type d -name __pycache__ -prune -exec rm -rf {} +
