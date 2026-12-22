# AGENT_COORDINATION — mYagent (lead ↔ Muse)

> Ultimo aggiornamento: **2026-12-22 14:00 Europe/San_Marino** (lead, branch `infra/backend-mvp`)
>
> Repository GitHub: **https://github.com/20eurosono20euro/myagent**
> Branch principale verificato: **`main`**

Questo file coordina gli agenti che lavorano sullo stesso repository:

- **lead** (questo agente): backend `services/myagentd`, contratto API/OpenAPI,
  guscio Tauri, packaging, CI/CD, sicurezza, documentazione di architettura/stato.
- **Muse** (agente UI su GitHub): UI `apps/desktop/src` (grafica, componenti,
  stili, schermate), docs/04-design-system, screenshot, revisione bug UI.

## Regole di coordinamento

1. **Niente modifiche UI da parte del lead** finché Muse non ha finito la
   revisione UI. Il lead può leggere `apps/desktop/src` ma non modificarlo.
2. Il **contratto API** (`docs/api/openapi.yaml`, `docs/api/contract.md`) è di
   proprietà del lead. Quando cambia, il lead rigenera
   `apps/desktop/src/api/schema.d.ts` con `pnpm api:generate` e committa entrambi.
   Nessun agente modifica `schema.d.ts` a mano.
3. `apps/desktop/src/api/**` (client generato + wrapper B1) è congelato: la UI lo
   usa soltanto. Se Muse serve un campo/endpoint, lo chiede scrivendo qui sotto.
4. File di build root (`package.json`, `pnpm-lock.yaml`, `.github/workflows/**`):
   li tocca solo il lead (Muse può chiedere script; nessuna nuova dipendenza
   senza passare dal lead).
5. Ognuno lavora sul proprio branch e apre PR verso `main`; commit conventional,
   path espliciti, test verdi prima del merge.

## Branch

| Branch | Contenuto | Stato |
|---|---|---|
| `main` | Base verificata: A1 (contratto+gate), A2/A3 (POC Tauri + ADR-0022/0023), A4 (UI onesta), B1 (client TS generato), `PROMPT.md` | stabile, pushata |
| `infra/backend-mvp` | **Branch del lead**: C3 verifier indipendente + docs/OpenAPI + questo file; poi B-11 backup/restore, C5 sicurezza/CI, C4 Tauri reale | attivo |
| `wip/b2-live-conversation` | **B2 parcheggiato** (vedi sotto): chat/SSE/stop live + `e2e-live.mjs` | congelato, non in `main` |
| `ui/*` (Muse) | Revisione UI grafica, bug UI, rifiniture | da Muse |

## Cosa è già fatto (in `main`)

- **A1 — Conformità API + gate**: 381 pytest (incluso
  `services/myagentd/tests/test_openapi_conformance.py`: route/audience/status +
  JSON Schema runtime + 404 runtime di tutte le route admin-only sull'operatore);
  status/header/idempotenza (`Idempotency-Key` obbligatoria su `POST /runs` e
  decisioni, opzionale dove dichiarata), `Location`/`ETag`, filtro `since`, schema
  Run/eventi, usage `series`/`requests`/display name, blocchi `tool_call`/
  `tool_result` nei messaggi, tag `admin` su `/models/refresh`.
- **A2 — POC Tauri 2 + packaging**: `apps/desktop/src-tauri/` (Tauri 2.13.1,
  single-instance, capability `core:default`), build verificata in container
  `fedora:42`, binario 4,26 MiB, RPM POC 1,47 MB, smoke headless 208 ms/304 MB;
  ADR-0023: gate T-03/T-06 superato, servizio locale `systemd --user`, sidecar
  PyInstaller rinviato a non-Linux.
- **A3 — Auth desktop locale**: ADR-0022 (due base URL 8765/8766, bootstrap letto
  nativamente dal guscio, pairing con conferma, step-up con
  `admin-token.json` 0600 letto dal guscio, token in memoria, keyring in C4),
  contratto §3.1, `docs/03-security.md`.
- **A4 — UI onesta**: default vuoto + `Non collegato`; switch «Mostra esempi»
  (`sessionStorage` `myagent.esempio`) con marker unico
  `Modalità esempio: dati inventati.`; stati vuoti con causa+azione e
  `ViewState` (`loading/error/offline/permission`); fixture generiche; un solo
  verbo «Invia»; target ≥40px; bozze persistenti; 26 test UI; screenshot
  rigenerati; `docs/04-design-system.md` + `apps/desktop/README.md` aggiornati.
- **B1 — Client TS generato**: `apps/desktop/src/api/` con `schema.d.ts`
  rigenerabile (`pnpm api:generate`), `ApiClient` (operator 8765 / admin 8766,
  `Idempotency-Key` auto su POST, 401→refresh single-flight→retry, timeout),
  `TokenStore` in memoria, `AuthService`, `ConnectionMonitor`, `ApiProblemError`
  con `trace_id`; `pnpm api:check` in CI; 38 test API. Totale Vitest: **64/64**.
- **PROMPT.md**: brief originale dell'utente (estratto da `Untitled 1.odt`) per
  Muse e per chiunque lavori al progetto.

## Cosa stiamo facendo ora

### Lead — branch `infra/backend-mvp` (in corso)

- **C3 — Verifier indipendente (FATTO, in commit su questo branch)**:
  `MYAGENTD_VERIFIER_PROVIDER_ID` / `MYAGENTD_VERIFIER_MODEL` /
  `MYAGENTD_VERIFIER_REQUIRE_INDEPENDENT` + override per run
  `input.verifier = {provider_id?, model?, require_independent?}` (solo con
  `auto_prompt=true`); etichetta veritiera `model_self_review` | `independent` |
  `independent_unavailable` calcolata dal target reale; fail-closed senza
  fallback silenzioso; regole su evidenze reali invariate; usage/budget del
  revisore contati; 14 test nuovi in `services/myagentd/tests/test_independent_verifier.py`
  (totale backend **395**). File: `core/settings.py`, `pool/manager.py`,
  `runtime/autoprompt.py`, `runtime/engine.py`, `runtime/service.py`,
  `docs/api/openapi.yaml`, `docs/api/contract.md`, `docs/adr/0016-...`,
  `docs/planning/01-backend-runtime.md`.
- Prossimi blocchi del lead (dopo C3, in quest'ordine):
  1. **B-11 backup/restore** (criterio MVP 6): API admin `/backup`, `/backups`,
     `/backups/{id}/restore`, `/restores/{id}` + CLI + test in directory pulita.
  2. **C5 QA/sicurezza/CI**: redazione centralizzata (note/approval/audit),
     F-14 budget/token al provider, F-12 limiti, F-13 SSE/ticket, TOCTOU rewind;
     CI job aggiuntivi (Tauri, Android, screenshot, secret scan, SBOM), docs.
  3. **C4 guscio Tauri reale**: tray, notifiche, keyring OS, comando nativo di
     step-up/bootstrap, autostart, single-instance, packaging Fedora con daemon
     + unità `systemd --user` + firma, docs utente.

### Muse — branch `ui/*` (in corso, da Muse)

- Revisione UI grafica (leggere `PROMPT.md`, `docs/04-design-system.md`,
  `docs/planning/04-ui.md`, `apps/desktop/README.md`), verifica bug, rifiniture.
- Candidati UI da completare dopo la revisione grafica (vedi "Cosa resta"):
  **B3** Provider e chiavi reali (admin listener + step-up, chiavi mascherate,
  `If-Match`), **C1** run/approvazioni/Plan Review/waiting_input/costo nel thread,
  **C2** Utilizzo reale con serie 7/30/90 giorni, pulizia residua del debito UI.

## File modificati in questo momento (lock leggero)

| Area | File | Chi |
|---|---|---|
| Backend | `services/myagentd/myagentd/{core,pool,runtime,api,cli,db,backup}/**`, `services/myagentd/tests/**` | **lead** (C3 ora; B-11 e C5 dopo) |
| Contratto/ADR | `docs/api/openapi.yaml`, `docs/api/contract.md`, `docs/adr/**`, `docs/02-architecture.md`, `docs/03-security.md`, `docs/planning/{01,02,06,09}*.md` | **lead** |
| Guscio/packaging | `apps/desktop/src-tauri/**`, `.github/workflows/**`, `package.json` root, `pnpm-lock.yaml`, `Makefile` | **lead** |
| Handoff | `README.md`, `RIPRESA-PROGETTO.txt`, `COSA-CE-DA-FARE.txt`, `docs/00-decision-brief.md`, `docs/05-roadmap.md`, `AGENT_COORDINATION.md`, `PROMPT.md` | **lead** |
| UI | `apps/desktop/src/{App.tsx,components/**,styles/**,config/**,state/**,preview/**,live/**,test/**}`, `apps/desktop/scripts/screenshot.mjs`, `apps/desktop/README.md`, `docs/04-design-system.md`, `docs/screenshots/**` | **Muse** (non toccare dal lead finché la revisione non è finita) |
| Client API | `apps/desktop/src/api/**` (+ `schema.d.ts`), `apps/desktop/scripts/api-check.mjs`, `apps/desktop/package.json` (script api) | **lead** (schema generato; la UI lo usa soltanto) |

## Lavoro parcheggiato: B2 su `wip/b2-live-conversation`

Commit `7f968ac wip(ui): live conversation pilot — chat/SSE/stop with real daemon (B2, parked)`.
Cosa c'è (verificato al momento del fermo): `apps/desktop/src/live/`
(`session.ts` singleton `createDesktopApi`, token solo in memoria con hook
`window.__MYAGENT_LIVE__`, `LiveProvider.tsx`, `sse.ts` fetch-streaming con
parser id/event/data, resume/abort, `409 event_cursor_expired` tipizzato,
`conversations.ts` API conversazioni/messaggi/cancel/run, `LiveConversation.tsx`),
`App.tsx`/`StartView`/`ConversationView`/`Sidebar` collegati in modalità live,
`apps/desktop/scripts/e2e-live.mjs` (`pnpm e2e:live` contro `myagentd` vero e
provider fake); `pnpm verify` verde, E2E live passato.

Cosa manca su B2 (prima di portarlo in `main`):
- test Vitest per `sse.ts`, `conversations.ts` e flusso live
  (`apps/desktop/src/live/*.test.ts(x)`) — oggi la copertura è solo E2E;
- `apps/desktop/src/live/README.md` (contratto hook live, token policy, CORS);
- documentazione (README/design system) e CORS del daemon per l'origine Vite
  (`MYAGENTD_CORS_ALLOW_ORIGINS=http://127.0.0.1:5173`) da documentare;
- niente di tutto questo va unito in `main` durante la revisione UI di Muse:
  è materiale pronto da riprendere/riusare dopo.

## Cosa resta da fare (dopo la revisione UI di Muse)

- **B2** Conversazione live: portare a termine il branch `wip/b2-live-conversation`
  (test, README, docs) e unirlo quando la UI torna libera.
- **B3** Provider e chiavi reali da UI: CRUD admin + step-up (comando nativo in
  C4 o provider di token in test), chiavi mascherate, `If-Match`, nessun segreto
  al client, E2E.
- **C1** Run agentici, approvazioni, Plan Review, `waiting_input`, costo nel
  thread; blocchi tool già persistiti lato backend (A1).
- **C2** Utilizzo reale con serie temporale 7/30/90 giorni (backend già espone
  `series`/`requests`/display name da A1).
- **B-11** Backup/ripristino (API admin + CLI, test in directory pulita; lead).
- **C4** Guscio Tauri reale: tray, notifiche, keyring OS, step-up/bootstrap
  nativi, autostart, packaging Fedora con daemon + unità `systemd --user`,
  firma, docs utente; Android reale resta post-MVP.
- **C5** QA/sicurezza/CI: redazione centralizzata, F-14, F-12, F-13, TOCTOU
  rewind, job CI Tauri/Android/screenshot/secret scan/SBOM, docs allineati.
- **Dopo l'MVP desktop**: motore workflow F1, runtime team F1, Android
  pairing/chat/notifiche reali, MCP/skill/plugin/memoria/RAG, ricerca web,
  scheduler, export/import, token API, push, multi-OS (Ubuntu/Debian/Windows/
  macOS), DeskDive (Fase 11), release 0.1 firmata.

## Comandi utili

```bash
# Backend (ruff + format + mypy + pytest)
cd services/myagentd && ./scripts/check.sh          # 395 test attesi su infra/backend-mvp
# Frontend
pnpm verify                                         # typecheck + Vitest + audit:css + build
pnpm api:check                                      # schema.d.ts allineato a OpenAPI
pnpm api:generate                                   # rigenera schema.d.ts dopo modifiche OpenAPI
# E2E live (branch wip/b2-live-conversation)
pnpm e2e:live
# OpenAPI
npx --yes @redocly/cli@2.97.0 lint docs/api/openapi.yaml --skip-rule no-unused-components
# Preview UI (se serve a Muse)
pnpm --filter @myagent/desktop preview --host 127.0.0.1 --port 4173
```

## Ultime modifiche a questo file

- 2026-12-22 14:00 — repository GitHub creata e pushata (`main`,
  `infra/backend-mvp`, `wip/b2-live-conversation`); CI su `main` verde
  (backend 3.12/3.13, frontend con `api:check`, docs/Redocly); CI su
  `infra/backend-mvp` avviata a mano (`workflow_dispatch`). `PROMPT.md` presente
  in `main`. C3 committato su `infra/backend-mvp` (`d9cf918`).
- 2026-12-22 13:45 — creato: stato A1/A2/A3/A4/B1 in `main`, C3 in corso su
  `infra/backend-mvp`, B2 parcheggiato su `wip/b2-live-conversation`, regole di
  coordinamento e confine file lead/Muse.
