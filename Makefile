# mYagent — comandi di sviluppo (Fase 1–3)
#
#   make install     installa le dipendenze del workspace pnpm
#   make dev         avvia l'anteprima Vite su http://127.0.0.1:5173
#   make test        typecheck + test frontend
#   make build       build di produzione dell'anteprima
#   make screenshot  avvia la preview, cattura le schermate e la ferma
#   make verify      test + build + screenshot
#
# Backend, desktop Tauri e Android avranno target dedicati in Fase 4+.

SHELL := /bin/bash
CHROMIUM ?= /usr/bin/chromium-browser
PREVIEW_URL ?= http://127.0.0.1:4173/

.DEFAULT_GOAL := help
.PHONY: help install dev test build screenshot verify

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
