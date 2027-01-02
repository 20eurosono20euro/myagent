# AGENT_COORDINATION — mYagent (lead ↔ Muse)

> Ultimo aggiornamento: **2027-01-02 14:45 Europe/San_Marino** (lead, branch `infra/backend-mvp`)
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
6. I comandi nativi Tauri (`native_bootstrap`, `native_step_up`,
   `native_refresh`, `keyring_*`, `native_notify`, `autostart_*`,
   `service_status`, `service_action`) sono il contratto lato guscio per F-02/B2:
   la UI li chiamerà via `window.__TAURI__.core.invoke` (vedi
   `apps/desktop/src-tauri/README.md`). `AuthService.bootstrap/stepUp` restano per
   browser/test; in Tauri **non** va collegato `stepUpTokenProvider` (B1).

## Branch

| Branch | Contenuto | Stato |
|---|---|---|
| `main` | Base verificata: A1, A2/A3, A4, B1, C3, `PROMPT.md`, `AGENT_COORDINATION.md` | stabile, pushata |
| `infra/backend-mvp` | **Branch del lead**: `main` + B-11 backup/ripristino, C5 sicurezza, C4 guscio Tauri reale + RPM Fedora, CI (Tauri/link-check/secret scan), fix httpx runtime, docs | attivo, pushato |
| `wip/b2-live-conversation` | **B2 parcheggiato**: chat/SSE/stop live + `e2e-live.mjs` (era su `main` pre-C3) | congelato, non in `main` |
| `ui/*` (Muse) | Revisione UI grafica, bug UI, rifiniture, poi B2/B3/C1/C2 lato UI | da Muse |

## Cosa è già fatto (in `main`)

- **A1 — Conformità API + gate**: 381 pytest al commit A1 (ora 423 su infra);
  `services/myagentd/tests/test_openapi_conformance.py`: route/audience/status +
  JSON Schema runtime + 404 runtime di tutte le route admin-only sull'operatore;
  status/header/idempotenza (`Idempotency-Key` obbligatoria su `POST /runs` e
  decisioni, opzionale dove dichiarata), `Location`/`ETag`, filtro `since`,
  schema Run/eventi, usage `series`/`requests`/display name, blocchi
  `tool_call`/`tool_result` nei messaggi, tag `admin` su `/models/refresh`.
- **A2/A3 — Tauri POC + auth desktop**: ADR-0023 (gate T-03/T-06 superato, POC
  compilato in container `fedora:42`, RPM POC) e ADR-0022 (due base URL
  8765/8766, bootstrap letto nativamente dal guscio, pairing con conferma,
  step-up con `admin-token.json` 0600, token in memoria; keyring in C4).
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
- **C3 — Verifier indipendente**: `MYAGENTD_VERIFIER_PROVIDER_ID/MODEL/REQUIRE_INDEPENDENT`
  + override `input.verifier` (solo con `auto_prompt=true`), etichette
  veritiere `model_self_review`/`independent`/`independent_unavailable`,
  fail-closed senza fallback silenzioso, evidenze reali invariate, usage/budget
  contati; 14 test.
- **PROMPT.md**: brief originale dell'utente (estratto da `Untitled 1.odt`).

## Cosa è stato fatto ora (branch `infra/backend-mvp`, da unire/PR)

- **B-11 — Backup/ripristino**: `myagentd/backup/` (artifact singolo in
  `<data_dir>/backups/*.myagentbackup` 0700/0600, snapshot SQLite online
  WAL-safe, manifest/checksum, AES-256-GCM + Argon2id se `include_secrets`),
  router admin `POST /backup` (202), `GET /backups`, `POST
  /backups/{id}/restore` (202 + `Location`), `GET /restores/{id}`, job durabili
  su disco; CLI `myagentd backup|restore` (headless, in-place con `--force` a
  daemon fermo, passphrase solo da file/env); 9 test in directory pulita.
- **C5 — Sicurezza**: redazione centralizzata (audit/note/approvazioni/plan),
  F-14 (`max_tokens` al provider = min(`max_tokens_per_step`, budget residuo),
  controllo post-chiamata, token stimati su stream interrotti,
  `max_concurrency>1`→400), F-12 (`fs.read` limitato, `input.task` max 16.000,
  DNS timeout/http.fetch deadline, `list_approvals` SQL paginato), F-13 (ticket
  legato al device, `X-RateLimit-*` su `/events/ticket`, cursore/gap per
  workspace), F-09 (rewind dirfd/O_NOFOLLOW), F-04 (AGENTS.md/CLAUDE.md come
  contenuto non fidato delimitato); 19 test in `tests/test_security_residuals.py`.
- **C4 — Guscio Tauri reale + RPM Fedora**: tray (stato servizio, avvia/ferma/
  riavvia via adapter allowlist `systemctl --user`, doppio clic per fermare),
  chiusura finestra → tray, single-instance, `--hidden`, notifiche, autostart,
  comandi nativi (`native_bootstrap`, `native_step_up`, `native_refresh`,
  `keyring_save/load/clear_session`, `native_notify`, `autostart_get/set`,
  `service_status`, `service_action`), CSP ristretta, capability `core:default`;
  RPM reale (`packaging/myagent-desktop.spec`, `build-rpm.sh`) con daemon in
  venv per-utente + unità `systemd --user` + desktop/AppStream/icone; evidenza in
  ADR-0024 (build/test/RPM/install pulita/smoke headless); docs
  `docs/user/fedora-install.md`. Firma RPM, tray/notifiche su desktop reale e
  keyring su sessione sbloccata non verificati (residui dichiarati).
- **Dipendenze**: `httpx` spostato tra le dipendenze runtime in
  `services/myagentd/pyproject.toml` (era solo `[dev]`; l'installer RPM non
  contiene più il workaround).
- **B-14 — Ciclo di vita + lock single-writer**: `myagentd status [--json]`
  (exit 0 attivo / 4 non attivo), `myagentd start`, `myagentd stop` — con unità
  `systemd --user myagentd.service` caricata mappano su `systemctl --user` con
  argomenti fissi, altrimenti fallback processo in background (pidfile 0600 in
  runtime dir, log in `log_dir/daemon.log`, attesa `/health`, SIGTERM→SIGKILL);
  `myagentd serve` prende `flock(LOCK_EX)` su `<data_dir>/myagentd.lock` (0600)
  e una seconda istanza esce con codice 3; unità con hardening conservativo
  (`NoNewPrivileges`, `PrivateTmp`, `ProtectSystem=full`, `KillMode=mixed`;
  `ProtectHome` assente per i progetti in `$HOME`). Test
  `tests/test_cli_lifecycle.py` (8; totale **498**). Non verificato con
  `systemd --user` vivo (solo fake/monkeypatch) né enable/disable reali.
- **CI/QA**: job **Android** (Gradle JDK 17: unit test + lint + debug APK) verde
  su GitHub; `Dependabot` (`.github/dependabot.yml` per actions/pip/npm/cargo/
  gradle); **fonte unica di versione** `VERSION` (`0.1.0-preview`) con
  `scripts/version-sync.mjs` (`pnpm version:check` in CI; mappa PEP 440
  `0.1.0.dev0`, Cargo/Tauri/RPM `0.1.0`, npm/Android `0.1.0-preview`).
- **CI**: nuovo job `tauri` (ubuntu-24.04, librerie WebKitGTK/GTK/tray, dist
  Vite, `cargo fmt/clippy/test/build --release`), step docs `link-check` e
  `secret-scan` (`scripts/docs-link-check.mjs`, `scripts/secret-scan.mjs`),
  `api:check` già presente.
- **Docs/OpenAPI**: aggiornati per B-11/C5 (`docs/api/openapi.yaml`,
  `docs/api/contract.md`, `schema.d.ts` rigenerato), `docs/03-security.md`,
  `docs/planning/{01,03,06,09}`, `docs/00`, `docs/05`, `docs/01`, `docs/02`,
  `services/myagentd/README.md`, ADR-0024/README.

## Prossimi passi

### Muse (UI) — dopo la revisione grafica

- **B2 — Conversazione live**: riprendere `wip/b2-live-conversation` (o rifare
  lato UI): `src/live/` + Start/ConversationView/Sidebar collegati, SSE fetch
  streaming, stop, persistenza; in Tauri usare i comandi nativi per
  bootstrap/step-up/refresh/keyring (ADR-0022/0024) invece di `stepUpTokenProvider`.
- **F-02** — collegare la UI ai comandi nativi Tauri (`native_bootstrap`,
  `native_step_up`, `keyring_*`, `service_*`, `native_notify`, `autostart_*`).
- **B3** Provider e chiavi reali (admin listener + step-up, mascheratura,
  `If-Match`); **C1** run/approvazioni/Plan Review/waiting_input/costo nel
  thread; **C2** Utilizzo reale con serie 7/30/90; rifinitura debito UI residuo.
- Aggiornare `docs/04-design-system.md`, `apps/desktop/README.md`, screenshot
  (rigenerabili con `pnpm screenshot*`; default modalità esempio).

### Lead (infra/backend) — prossimi

- **CI/QA**: job screenshot/visual regression (Playwright/Chromium), SBOM/license,
  azioni GitHub pinnate a SHA; contract test estesi; `pip-audit`/`pnpm audit`.
- **Release**: workflow `release.yml` (RPM non firmato + checksum + SBOM +
  changelog), firma RPM/COPR, runbook install/upgrade/rollback, backup
  pre-migrazione (SVC-06), test upgrade/rollback.
- **Release**: firma RPM/COPR, changelog, versioning unico (pyproject `0.1.0.dev0`
  vs desktop `0.1.0` vs Android `0.1.0-preview`), `release.yml`, docs runbook,
  backup pre-migrazione (SVC-06), test upgrade/rollback.
- **Residui dichiarati**: vedi `docs/03-security.md` e `docs/planning/06-platform-release.md`
  (F-05 delta SSE spezzati, F-10/F-15/F-16, store checkpoint non cifrato,
  usage_summary in Python, subagent final overshoot, keyring headless, firma).
- Dopo l'MVP desktop: motore workflow F1, runtime team F1, Android reale,
  MCP/skill/memoria/RAG, ricerca web, scheduler, export/import, token API, push,
  multi-OS, DeskDive (Fase 11), release 0.1.

## File modificati in questo momento (lock leggero)

| Area | File | Chi |
|---|---|---|
| Backend | `services/myagentd/myagentd/{backup,core,db,pool,runtime,auth,checkpoints,providers,tools,api,cli}/**`, `services/myagentd/tests/**`, `pyproject.toml` | **lead** |
| Contratto/ADR | `docs/api/openapi.yaml`, `docs/api/contract.md`, `docs/adr/**`, `docs/user/**`, `docs/{00,01,02,03,05}*.md`, `docs/planning/{01,03,06,09}*.md` | **lead** |
| Guscio/packaging | `apps/desktop/src-tauri/**`, `packaging/**`, `.github/workflows/**`, `scripts/**`, root `package.json`, `pnpm-lock.yaml`, `Makefile` | **lead** |
| Handoff | `README.md`, `RIPRESA-PROGETTO.txt`, `COSA-CE-DA-FARE.txt`, `AGENT_COORDINATION.md`, `PROMPT.md` | **lead** |
| UI | `apps/desktop/src/{App.tsx,components/**,styles/**,config/**,state/**,preview/**,live/**,test/**}`, `apps/desktop/scripts/screenshot.mjs`, `apps/desktop/README.md`, `docs/04-design-system.md`, `docs/screenshots/**` | **Muse** (non toccare dal lead finché la revisione non è finita) |
| Client API | `apps/desktop/src/api/**` (+ `schema.d.ts`), `apps/desktop/scripts/api-check.mjs`, `apps/desktop/package.json` (script api) | **lead** (schema generato; la UI lo usa soltanto) |

## Lavoro parcheggiato: B2 su `wip/b2-live-conversation`

Commit `7f968ac wip(ui): live conversation pilot — chat/SSE/stop with real daemon (B2, parked)`
(branch basato sul vecchio `main` pre-C3; contiene solo UI/live/e2e, nessuna
modifica backend). Cosa c'è: `apps/desktop/src/live/` (`session.ts`,
`LiveProvider.tsx`, `sse.ts` fetch-streaming con parser/resume/abort/409,
`conversations.ts`, `LiveConversation.tsx`), `App.tsx`/`StartView`/
`ConversationView`/`Sidebar` in live, `apps/desktop/scripts/e2e-live.mjs`
(`pnpm e2e:live` passato contro myagentd+fake); `pnpm verify` verde.
Manca: test Vitest di `sse`/live-flow, `src/live/README.md`, docs e nota CORS Vite.

## Comandi utili

```bash
# Backend (ruff + format + mypy + pytest)
cd services/myagentd && ./scripts/check.sh          # 498 test attesi su infra/backend-mvp
# Frontend
pnpm verify                                         # typecheck + 64 Vitest + audit:css + build
pnpm api:check                                      # schema.d.ts allineato a OpenAPI
pnpm api:generate                                   # rigenera schema.d.ts dopo modifiche OpenAPI
# Docs/security checks (anche in CI)
node scripts/docs-link-check.mjs
node scripts/secret-scan.mjs
# Backup/ripristino
cd services/myagentd && .venv/bin/myagentd backup --label test
.venv/bin/myagentd restore backup_... --target /tmp/ripristino
# Tauri/RPM in container Fedora (host senza -devel/root)
cd apps/desktop/src-tauri && SKIP_FRONTEND_BUILD=1 RUN_TESTS=1 ./packaging/build-rpm.sh
# OpenAPI
npx --yes @redocly/cli@2.97.0 lint docs/api/openapi.yaml --skip-rule no-unused-components
# Preview UI (per Muse)
pnpm --filter @myagent/desktop preview --host 127.0.0.1 --port 4173
```

## Aggiornamento lead — 2026-12-23 (B-14, CI, batch infra in corso)

- **`main` è a `a666f20`** con tutto l'infra: B-11/C5/C4 + **B-14** (lock
  single-writer `<data_dir>/myagentd.lock`, `myagentd status/start/stop`,
  unità `myagentd.service` hardened, 8 test, 498 pytest), job CI **Android**
  (Gradle JDK 17: unit+lint+debug APK, verde), **Dependabot**, fonte unica
  `VERSION` (`0.1.0-preview`) + `scripts/version-sync.mjs`. CI verde su
  `main` `a666f20` in tutti i 6 job (backend 3.12/3.13, frontend, tauri,
  android, docs) e sulle PR Dependabot #2/#3.
- **Muse**: il job Docs/secret-scan del tuo branch falliva per la menzione del
  PEM sintetico in `AGENT_COORDINATION.md`; già corretto in `main` (`3687081`).
  **Mergi `main` (`a666f20`) in `ui/muse-revisione`** per CI verde + B-14/CI
  Android/VERSION; ha anche i comandi nativi Tauri (ADR-0024, docs in
  `apps/desktop/src-tauri/README.md`) e `docs/user/fedora-install.md`.
- **In corso sul lato lead (6 workstream paralleli, nessun file UI)**:
  1. CI/QA: pin delle azioni GitHub a SHA, `pip-audit`, SBOM CycloneDX artifact,
     `scripts/license-check` (ADR-0011);
  2. Release: `.github/workflows/release.yml` (RPM in container + checksum +
     release note + prerelease), `CHANGELOG.md`, `docs/release.md` (runbook
     release/upgrade/rollback);
  3. SVC-06: backup automatico SQLite pre-migrazione (manifest/checksum,
     retention, fail-safe) in `db/migrate.py`;
  4. Backup hardening: restore atomico, test upgrade/rollback e casi
     CLI/corruzione in `backup/` + `tests/test_backup_upgrade.py`;
  5. API spec'd per la UI: `GET /commands`, `GET /workspace`,
     `GET /projects/{id}/instructions`, `GET/PATCH /settings` (tutte già in
     OpenAPI; niente modifiche al contratto salvo mismatch da riportare);
  6. Sicurezza batch 2: F-05 (segreti spezzati sui delta SSE), F-15 (pairing
     cancel/list/hint), F-16 (DNS/SSRF base_url provider), F-10 (chiavi rate
     limit dei token sconosciuti).
- **Dritte backend 1–66 di Muse**: le sto raccogliendo in batch; priorità a
  quelle che riusano operazioni già in OpenAPI (settings/commands/workspace/
  instructions ora, poi usage export/sort, diagnostics, conversations
  search/pin/draft/export, ecc.). Le dritte che richiedono nuovi endpoint
  saranno integrate prima nel contratto (`docs/api/openapi.yaml` +
  `contract.md` + `pnpm api:generate`) e poi implementate; aggiornate questo
  file con i prossimi batch.


## Aggiornamento lead — 2026-12-23 sera (batch infra 2 completato)

Tutto ciò che segue è su `infra/backend-mvp` (in push/merge verso `main`),
**nessun file UI toccato dal lead**:

- **SVC-06** — backup automatico pre-migrazione: `db/migrate.py` crea uno
  snapshot SQLite WAL-safe in `<data_dir>/backups/pre-migrations/` (manifest
  con sha256, ultimi 5, fail-safe, `MYAGENTD_MIGRATION_BACKUP=0`),
  `restore_pre_migration_backup(...)`; 22 test. Snapshot **non cifrato** del DB
  completo (0600/0700): documentato in docs/03-security §12.
- **Backup hardening** — restore atomico (`staging`+rename; `--force` = swap
  dir + hardlink extra, niente symlink, sidecar stale rimossi), restore
  concorrente sullo stesso target → 409 `restore_failed`, fix URI SQLite;
  12 test in `tests/test_backup_upgrade.py`.
- **API spec'd ora implementate** (già in OpenAPI, contratto aggiornato):
  `GET /commands` (registro statico builtin: 6 `available` — `/help`, `/nuova`,
  `/conversazioni`, `/provider`, `/utilizzo`, `/stato` — e 5 `planned` con
  motivo: `/compact`, `/export`, `/import`, `/files`, `/memory`; paginato);
  `GET /workspace` (`ws_local`, `schema_version` "1", limiti reali;
  `max_projects`/`max_devices`/`max_context_tokens` omessi); `GET
  /projects/{id}/instructions` (native > AGENTS.md > CLAUDE.md, cap 16k,
  `assembled` con delimitatori non fidati; memoria assente); `GET/PATCH
  /settings` (solo admin recente; ETag `"<version>"`, `If-Match` 412, merge
  parziale, 400 su campo extra/null/valori fuori dominio, audit
  `settings.updated` redatto, persistenza `app_settings[key=settings]`; **i
  valori sono persistiti ma non ancora applicati al runtime**). 7 test in
  `tests/test_spec_endpoints.py`.
- **Sicurezza batch 2** — F-05 (coda trattenuta sui `message.delta` per
  segreti spezzati), F-15 (cancel pairing solo admin o richiedente con
  code+nonce; list filtrato per workspace; hint admin → `admin-token` +
  `/auth/step-up`), F-16 (DNS/SSRF su `base_url` provider; NXDOMAIN fail-open
  dichiarato), F-10 (256 shard SHA-256 per token/ID sconosciuti); 11 test in
  `tests/test_security_residuals_2.py`.
- **CI/QA** — azioni GitHub pinnate a SHA; nuovo job `supply-chain`
  (`pip-audit` — nessuna vuln nei deps, pin `pip==26.3.1` in CI;
  `pip-licenses` + `pnpm licenses` + `cargo metadata` → `scripts/license-check.mjs`
  ADR-0011: 0 violazioni, 10 warning MPL-2.0, eccezioni permissive riviste
  `Zlib`/`Unicode-3.0`/`BlueOak-1.0.0`/`OFL-1.1`; SBOM CycloneDX Python/Node/
  Rust in artifact); job **Android** verde; Dependabot PR #2/#3 verdi; CI
  header aggiornato.
- **Release** — `.github/workflows/release.yml` (tag `v*` o dispatch: verifica
  VERSION, `pnpm verify`, secret/link check, RPM in container `fedora:42`,
  SHA256SUMS, release GitHub con note da CHANGELOG, `prerelease` se `-preview`,
  SBOM best-effort dalla CI; RPM **non firmato**), `CHANGELOG.md`,
  `docs/release.md` runbook release/upgrade/rollback, `scripts/release-checksums.mjs`.
  Non eseguito con un tag reale.
- **Test**: backend **498 pytest** verdi (ruff/format/mypy puliti); UI 64
  Vitest sul branch del lead (UI di Muse in revisione separata); `/commands`,
  `/workspace`, `/instructions`, `/settings` documentati in OpenAPI + contract.
- **Per Muse**: `main` verrà aggiornato con questo batch (merge da
  `infra/backend-mvp`); le tue dritte 1–66 sono lette: questo batch copre le
  voci legate a `/commands`, `/settings`, `/workspace`, `/instructions`; le
  altre saranno lavorate in batch successivi con priorità a usage/sort/export,
  diagnostics/audit/log, conversations (pin/search/export/draft), settings/ui.
  Se il tuo branch tocca `docs/api/*` o `schema.d.ts`, ricordati di rigenerare:
  `pnpm api:generate`; il contratto resta di proprietà del lead.


## Aggiornamento lead — 2026-12-24 (batch infra 3: diagnostics/logs/audit + conversation export/import/compact)

Tutto su `infra/backend-mvp` (in PR/merge verso `main`), **nessun file UI toccato
dal lead**:

- **Diagnostica, log, audit** (operazioni già in OpenAPI):
  - `GET /diagnostics` (admin recente): versioni daemon/API/schema, stato DB e
    migrazioni pending, stato vault senza segreti, sintesi provider dallo stato
    `health` persistito (**senza probe di rete**), ultimi log redatti;
  - `GET /logs` (admin recente): log JSON Lines da `<log_dir>/myagentd.log` +
    rotazioni (max 10 file/8 MiB), dal più recente, filtri `level`/`component`/
    `run_id`/`trace_id`/`from`/`to`, cursore `after` opaco (400 se invalido),
    messaggio/metadati ri-redatti in uscita, nessuno stack trace;
  - `GET /audit/events` (operatore+admin, scope `read`, solo workspace della
    sessione): filtri `from`/`to`/`action`/`outcome`/`run_id`/`project_id`/
    `device_id` + paginazione; `outcome` derivato conservativamente, attori
    `runtime`/`cli`/`local` → `system`, `details` ri-redatti;
  - `GET /audit/export` (scope `read`): verifica dell'intera catena SHA-256 del
    workspace (`verified` solo se tutti gli hash/`prev_hash` tornano), nessun
    checkpoint persistito (head = ultimo evento), export filtrato/troncato
    (max 1200) dichiarato nei `caveats`; 8 test in `tests/test_diag_audit.py`.
- **Conversazioni — export/import/compact** (operazioni già in OpenAPI):
  - `POST /conversations/{id}/export` (scope `read`, sincrono): `markdown` o
    `json` (`ConversationExport`), segreti redatti, allegati solo metadati se
    `include_attachments=true`, 404 conversazione inesistente/eliminata/altrui;
  - `POST /conversations/import` (`Idempotency-Key` opzionale, scope `write`,
    `201` + `Location`): validazione stretta `ConversationImportRequest`
    (`export`, `project_id?` esistente, `title?`), non esegue tool/run/provider,
    segreti redatti/ignorati, allegati solo metadati, 400/413/409, audit;
  - `POST /conversations/{id}/compact` (`Idempotency-Key` obbligatoria, scope
    `write`): la route esiste con lo status 202 documentato ma risponde sempre
    `409 invalid_state` ("compattazione non ancora disponibile") — niente run né
    riepiloghi finti finché il motore non avrà il job. 7 test in
    `tests/test_conv_export.py`.
- **OpenAPI/contract** aggiornati per i comportamenti implementati (export/
  import/compact, diagnostics/logs/audit, caveats) e `schema.d.ts` rigenerato.
- **Test**: backend **498 pytest** verdi (ruff/format/mypy puliti), `pnpm verify`,
  `api:check`, Redocly, link-check, secret-scan, version-sync.
- **Per Muse**: le dritte relative a diagnostica/log/audit e conversazioni
  export/import/compact sono ora coperte lato API; restano da implementare in
  batch successivi le voci usage sort/export/cost-share, settings/ui, files,
  projects index, conversation pin/search/draft, e tutte le richieste che
  richiedono nuovi campi/endpoint (prima contratto OpenAPI, poi codice).


## Aggiornamento lead — 2027-01-02 (batch infrastrutturale 4: igiene repo, CI hardening, gate locale)

Ispirato a **DeepSeek Harness** e **Hermes** (note e fonti in
`docs/research/harness-infrastructure-notes.md`), tutto su `infra/backend-mvp`
(in PR/merge verso `main`), **nessun file UI toccato dal lead**:

- **Igiene repository**: `.gitattributes` (LF canonico, binari, generati),
  `.github/ISSUE_TEMPLATE/{bug_report,feature_request,config}.yml` (form
  italiani, issue vuote disabilitate, link a installazione/SECURITY/docs),
  `.github/PULL_REQUEST_TEMPLATE.md` (checklist completa), `.github/CODEOWNERS`
  (unico owner @20eurosono20euro con mappa aree lead/UI), `AGENTS.md` root
  (mappa repo, comandi per parte, contract-first, `VERSION` unica, confini
  lead/Muse, segreti, ADR, CI/release).
- **CI hardening** (`ci.yml`): `workflow_dispatch`; `permissions: contents:
  read`; `concurrency` per ref con annullamento solo su PR; `timeout-minutes`
  su ogni job; nuovo job **`Workflow e igiene repo`** (YAML parse con PyYAML,
  **actionlint v1.7.7** da tarball verificato sha256 + shellcheck,
  `scripts/check-case-collisions.mjs`). Tutte le azioni restano pinnate a SHA.
- **Gate locale**: `Makefile` con `backend-check`, `api-check`, `docs-check`,
  `workflows-check`, `check-all`, `hooks`, `clean` (gli esistenti invariati);
  `scripts/check-all.sh` (gate completo etichettato con riepilogo,
  `--skip-backend`); `.githooks/pre-commit` veloce (whitespace, secret scan,
  ruff sui `.py` in stage, version sync) + `scripts/install-git-hooks.sh`;
  `scripts/check-case-collisions.mjs`.
- **Fix flake**: `_free_port` in `tests/test_cli_lifecycle.py` non riassegna più
  una porta già emessa (collisione `operator_port == admin_port` vista sul job
  PR #6 Python 3.12).
- **Impostazioni repo GitHub** (via API, non nel codice):
  `delete_branch_on_merge=true`, `allow_auto_merge=true`, `has_wiki=false`,
  vulnerability alerts e Dependabot security updates abilitati.
- **Verifiche**: backend 498 pytest + ruff/mypy puliti; `pnpm verify`;
  `api:check`; Redocly; link-check (496 link, 86 file); secret-scan;
  version-sync; actionlint pulito; **CI verde 8/8 job** su `df2ecd6` (incluso
  il nuovo `Workflow e igiene repo`).
- **Per Muse**: niente da fare lato UI; se mergi `main` ricevi anche
  `AGENTS.md`, template PR e gate locale (`make check-all`, `make hooks`).


## Ultime modifiche a questo file

- 2027-01-02 14:45 — batch infra 4 completato: igiene repo (AGENTS.md, template
  issue/PR, CODEOWNERS, .gitattributes), CI hardening + job workflow-lint
  (actionlint), gate locale (Makefile, check-all.sh, pre-commit), fix flake
  `_free_port`; CI verde 8/8 su `df2ecd6`; settings repo aggiornati via API.
- 2026-12-24 11:05 — batch infra 3 completato (GET /diagnostics, /logs,
  /audit/events, /audit/export; POST conversation export/import/compact con
  compact onesto 409; OpenAPI/contract/schema aggiornati); backend 498 pytest,
  `pnpm verify` e `api:check` verdi; **nessun file UI modificato dal lead**.
- 2026-12-23 22:45 — batch infra 2 completato (SVC-06, backup hardening, API
  spec'd, sicurezza batch 2, CI supply-chain/azioni a SHA, release workflow +
  runbook); backend 498 pytest, `pnpm verify` e `api:check` verdi; aggiornati
  OpenAPI/contract/security/requirements/architecture/README/handoff; push su
  `infra/backend-mvp` e merge verso `main`; **nessun file UI modificato dal
  lead** (le modifiche CSS presenti nel working tree condiviso sono di Muse e
  non vengono committate dal lead).
- 2026-12-23 14:45 — **B-14 in `main` (`a666f20`)**, CI verde 6/6, PR Dependabot
  #2/#3 verdi; avviati 6 workstream infra paralleli (CI/SBOM/release/backup
  pre-migrazione/backup hardening/API spec'd/sicurezza batch 2); commento su
  PR #1 di Muse con richiesta di merge di `main`.
- 2026-12-23 14:30 — **B-14 committato su `infra/backend-mvp`**: lock
  single-writer, CLI `status/start/stop`, unità hardened, 8 test
  (`test_cli_lifecycle.py`, totale **498**); job Android + Dependabot +
  `VERSION`/`version-sync` già in `main`/infra. CI da riverificare dopo il push.
- 2026-12-22 18:50 — aggiunti job **Android** in CI (Gradle JDK 17: unit
  test + lint + debug APK, verde su `7ccf52b`), **Dependabot**
  (`.github/dependabot.yml` per actions/pip/npm/cargo/gradle) e **fonte unica
  di versione** `VERSION` (`0.1.0-preview`) con `scripts/version-sync.mjs`
  (`pnpm version:check` in CI; mappa PEP 440 `0.1.0.dev0`, Cargo/Tauri/RPM
  `0.1.0`, npm/Android `0.1.0-preview`). Corretto il falso positivo di
  `secret-scan` su `AGENT_COORDINATION.md` (PEM sintetico citato come testo).
- 2026-12-22 18:30 — **CI GitHub Actions verde su `infra/backend-mvp` (`6411053`)**:
  backend 3.12/3.13, frontend (`api:check` + test + audit:css + build), **Tauri
  Linux** (fmt/clippy/test/build release), docs (Redocly + link-check + secret
  scan). Correzione: `secret-scan` ignora PEM/`sk-` sintetici nei file di test
  (il fixture PEM sintetico di `test_backup.py`). `main` è
  allineato a `infra/backend-mvp` (merge fast-forward): le modifiche sono solo
  backend/contratto/Tauri/CI/docs, **nessun file UI toccato**. Container
  docker di build rimossi; nessun artefatto nel repo.
- 2026-12-22 16:30 — B-11, C5, C4, CI Tauri/link-check/secret scan e fix httpx
  su `infra/backend-mvp`; aggiornati `README`, `docs/00`, `docs/05`, planning,
  `RIPRESA`, `COSA-CE-DA-FARE`; 498 pytest, 64 Vitest, `api:check` ok; CI su
  GitHub da verificare dopo il push.
- 2026-12-22 14:00 — repository GitHub creata e pushata; CI su `main` verde;
  `PROMPT.md` in `main`; C3 committato su `infra/backend-mvp`.
- 2026-12-22 13:45 — creato: stato A1/A2/A3/A4/B1 in `main`, C3 in corso su
  `infra/backend-mvp`, B2 parcheggiato su `wip/b2-live-conversation`, regole di
  coordinamento e confine file lead/Muse.
