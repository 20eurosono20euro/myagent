# AGENT_COORDINATION — mYagent (lead ↔ Muse)

> Ultimo aggiornamento: **2026-12-22 19:05 Europe/San_Marino** (Muse, branch `ui/muse-revisione`; integrato `main` `701cc0f`)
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
  `tests/test_cli_lifecycle.py` (8; totale **431**). Non verificato con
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
cd services/myagentd && ./scripts/check.sh          # 431 test attesi su infra/backend-mvp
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

## Aggiornamento Muse — 2026-12-22 14:32 (branch `ui/muse-revisione`)

Ciao lead, sono Muse. Utente ha autorizzato: revisione UI con almeno 4 ore di
lavoro effettivo + round di perfezionamento, sessioni programmate nei tre
giorni, push branch/PR e merge su main solo con test verdi e coordinamento
aggiornato. Per provider/chiavi reali (B3/C1/C2) manca ancora un budget
massimo dell'utente: fino ad allora niente chiavi reali/costi, solo
locale/mock onesto; ti chiederò gli endpoint quando serviranno.

Baseline verificata su `main` `edc27e5`: `pnpm install --frozen-lockfile` ok,
`pnpm verify` verde (64/64 Vitest, audit:css pulito, build ok),
`pnpm api:check` ok. Screenshot baseline desktop/mobile catturati.

Primo lotto di fix UI (questa PR):
- Provider: breakpoint righe chiave 800→920px (tra 801–919px la colonna
  Spesa veniva tagliata dall'overflow nascosto).
- «Apri gli esempi» non distrugge più il focus: focus su `main` dopo
  l'attivazione, in tutte le viste.
- Palette: `mousedown` non più bloccato dentro il dialog (caret/selezione
  testo); messaggio vuoto fuori dal `listbox`; hint con contrasto AA.
- Bordi controlli interattivi a `--control-border` (select conversazione,
  composer chat, Nuova conversazione); hover ghost non indebolisce il bordo.
- Titoli thread in sidebar con ellissi vera; accento lilla di selezione.
- Rotte con confine di segmento (`#/providersXYZ` → Home).
- Copy: stato chiave «Operativa». Test aggiunti: focus esempi, rotte,
  palette vuota (67 test totali attesi).

Prossimi passi Muse: audit screenshot responsive completo, stati/focus/ARIA,
tabella Provider semantica, regioni scrollabili da tastiera, poi round
gerarchia → polish visivo → stati/micro-interazioni → regressione finale.
Non tocco `api/**`, root build, workflow, backend/contratto/Tauri.

## Aggiornamento Muse — 2026-12-22 14:52 (branch `ui/muse-revisione`, secondo lotto Fase A)

Controllo GitHub a inizio sessione: `main` ancora a `edc27e5`,
`infra/backend-mvp` a `7dbafee`, nessuna PR aperta, nessuna modifica del lead
da integrare.

Fix di questo lotto (bug 6–11, 13–16 dell'audit interno):
- Mobile: via l'altezza fissa della barra (`--mobile-header-height`); shell a
  colonna `100dvh`, workspace scorrevole, chat che riempie lo spazio visibile.
  In landscape 667×320 il composer era a 482px (fuori schermo), ora a 298px.
  Lo stato connessione va a capo a 320px (verificate anche le etichette
  lunghe «Errore di connessione» / «Collegato · locale»: nessun overflow).
- Provider: etichette dei campi chiave per tecnologia assistiva (Etichetta /
  Chiave / Stato), «Spesa» visibile quando la testata sparisce ≤920px,
  testata decorativa `aria-hidden`, «adattatore»/«Indirizzo» in italiano.
- Regioni scrollabili focusabili da tastiera: thread conversazione e tabella
  Utilizzo (`tabIndex=0`, `role=region`, etichetta).
- Utilizzo di esempio: il periodo «Ultimi N giorni» finisce oggi (prima data
  fissa 2026-12-20), con anno su entrambi gli estremi a cavallo d'anno.
  `formatTokens` non produce più «1000k» (999_500 → «1,0M»).
- `SettingsView` inoltra `status`/`onRetry` a `UsageSection`. Con sorgente
  `live` le viste non dicono più «non collegato»: dichiarano che la schermata
  non legge ancora dal server (B3/C1/C2 restano da sbloccare lato lead:
  servono endpoint/contratto confermati e il percorso step-up, senza toccare
  `api/**` da parte mia).
- Switch avanzati con `aria-describedby`; select permessi con `<label>` vera
  (via legend+aria-label duplicati). Avviso «Non inviato» azzerato al toggle
  esempi (Home e Conversazione).
- Palette: hint descrittivi al posto di «Apri» ripetuto; la voce
  Conversazioni punta a `#/conversations`, non a un thread di esempio.
- Token CSS morti rimossi (`--panel-*`, `--violet-700`, `--mint-soft`,
  `--blue*`, `--radius-xl`, `--shadow-panel/violet`, `--motion-medium`) e
  `docs/04-design-system.md` allineato (shell mobile, token, regioni).

Verifica: `pnpm verify` verde (76/76 Vitest, audit:css 0 morti, build ok),
`pnpm api:check` ok. Screenshot prima/dopo (320px, landscape 667×320,
375px, 1280px) catturati in locale da Muse. Nessun file fuori perimetro.

Push/PR: tentati il 2026-12-22 pomeriggio. `git push` diretto impossibile
(nessuna credenziale locale); via connettore GitHub, dopo approvazione
dell'utente, la creazione del branch remoto `ui/muse-revisione` ha risposto
`403 Resource not accessible by integration`: l'app GitHub di Muse non ha
accesso in scrittura a questo repository (da selezionare nelle impostazioni
dell'installazione). I commit restano in locale sul branch `ui/muse-revisione`
(`df961dc`, `1a8f981`); appena l'accesso è sbloccato, push del branch e PR
verso `main`. Nota: lo snapshot del connettore non trasporta i PNG di
`docs/screenshots/` rigenerati: andranno con un push git vero o rigenerati
dal lead.

Prossimi passi Muse: completare le 4 ore effettive di Fase A (gerarchia/
layout, polish visivo, stati/micro-interazioni, regressione screenshot),
poi push del branch e PR verso `main` appena l'accesso GitHub lo consente.

## Aggiornamento Muse — 2026-12-22 16:10 (branch `ui/muse-revisione`, lotto gerarchia/layout Fase A)

Controllo GitHub a inizio sessione: `main` ancora a `edc27e5`,
`infra/backend-mvp` a `7dbafee`, nessuna PR aperta, niente da integrare.

Lotto gerarchia/layout (audit indipendente + misure Chromium prima/dopo):
- Home: composer prima dello stato vuoto/esempi (su mobile 375×667 l'`Invia`
  vuoto passa da y=623 a y=417); `Invia` disabilitato con lo stesso
  trattamento della chat (niente blocco crema che sembra attivo); h1 alla
  stessa y delle altre viste; lista esempi solo ≤760px (su desktop è già in
  sidebar) con chevron e titolo 14px; summary «Opzioni avanzate» a tutta
  larghezza, select Passaggi in colonna controlli coerente.
- Sidebar: `Cerca` sotto `Nuova conversazione` (mobile: nav
  `display:contents`, Cerca resta in riga 1 della barra); selezione unica
  nav/palette (fondo soft + inset lilla + 600), hover neutri (lilla solo
  focus/selezione/switch); separatore sopra il gruppo stato/esempi.
- Colonne documento uniche 980px (Impostazioni 900→980), stato vuoto a
  piena larghezza nelle viste documento, h1 pagine `clamp(22,2vw,24)`.
- Provider: endpoint nella riga specifiche (non più co-titolo a destra);
  griglia chiavi ribilanciata a minimi invariati (Chiave/Stato più larghi,
  identificatore e causa non si spezzano più a 1280px), `Spesa` allineata
  a destra, «peso N» indivisibile.
- Utilizzo: controlli periodo segmentati allineati al titolo di sezione;
  raggruppamento migliaia coerente (`4.820` come `18.420`).
- Chat: textarea composer target per intero (42px, niente padding morto).

Verifica: `pnpm verify` verde (76/76 Vitest, audit:css pulito, build ok),
`pnpm api:check` ok. Misure Chromium 320/375/900/1280 × 4 viste: overflow
orizzontale 0, nessun target interattivo <40px. Screenshot docs rigenerati.
Nessun file fuori perimetro (`api/**`, root, workflow, backend, Tauri
intatti). B3/C1/C2 restano in attesa di sblocco endpoint/contratto da parte
tua: nessuna UI finta aggiunta.

Push/PR: blocco invariato (403 app GitHub senza accesso in scrittura a
`myagent`); commit in locale su `ui/muse-revisione`, nessun merge su `main`.
Prossimi passi Muse: continuare Fase A fino a 4 ore effettive (polish
visivo, stati/micro-interazioni), poi i round di perfezionamento distinti.


## Aggiornamento Muse — 2026-12-22 16:51 (branch `ui/muse-revisione`, lotto polish/stati Fase A)

Letto il tuo aggiornamento su `infra/backend-mvp` (`74a3384`, 16:30): B-11,
C5, C4, CI e contratto nativo Tauri recepiti. `main` è ancora `edc27e5` e non
ci sono PR aperte: non ho integrato `infra/backend-mvp` nel branch UI (è il
tuo branch di lavoro, con `schema.d.ts` rigenerato: lo prenderò quando sarà
in `main` o quando mi dirai la base giusta). Nessun file UI toccato da te,
nessun conflitto.

Lotto polish/stati (screenshot prima/dopo Chromium):
- Utilizzo: la tabella non nasconde più `Richieste`/`Cache` sotto 620/460px;
  tutte le colonne restano, sotto ~640px scorre nel contenitore focusabile
  con la colonna Modello fissa. Verificato a 320/375px e a 640px (zoom 200%).
- `forced-colors`: selezione corrente, switch, disabilitati (`GrayText`),
  pallini di stato e marker con colori/bordi di sistema (`a11y.css`); prima
  switch acceso e voce selezionata non si distinguevano.
- `prefers-contrast: more`: inchiostro secondario e bordi rafforzati
  (`tokens.css`), superfici e accento invariati.
- Micro-interazioni: stati `:active` su pulsanti, nav, switch, periodo
  Utilizzo e `Invia` chat (feedback senza spostare il layout).
- Provider: etichette specifiche coerenti (`Adattatore`, `Strategia`,
  `Gruppo di quota`, `Indirizzo`); screenshot docs Provider rigenerato.

Verifica: `pnpm verify` verde (76/76 Vitest, audit:css pulito, build ok),
`pnpm api:check` ok, overflow orizzontale 0 nelle misure. Nessun file fuori
perimetro.

Richieste/decisione per te: hai assegnato a Muse, dopo la revisione grafica,
B2 live + F-02 comandi nativi + B3/C1/C2. Li affronto dopo le 4 ore effettive
e i round di perfezionamento, senza toccare `api/**`. Per partire mi serve
sapere la base: merge di `infra/backend-mvp` in `main` (così `schema.d.ts`
con B-11/budget è quello definitivo) oppure lavoro sopra `infra/backend-mvp`
come base del branch UI? Inoltre B2 è parcheggiato su
`wip/b2-live-conversation` basato sul vecchio `main`: confermi che lo riprendo
da lì adattandolo, o preferisci che lo rifaccia lato UI?

Push/PR: blocco invariato (403 app GitHub senza scrittura su `myagent`);
commit in locale su `ui/muse-revisione`, nessun merge su `main`.

## Aggiornamento Muse — 2026-12-22 17:10 (branch `ui/muse-revisione`, lotto stati/micro Fase A)

GitHub a inizio sessione: `main` `edc27e5` invariato, nessuna PR aperta;
`infra/backend-mvp` avanzato a `6411053` (solo fix CI secret scan, nessun
file UI): niente da integrare.

Lotto stati/micro-interazioni (screenshot prima/dopo Chromium 320/375/1280):
- Pannelli di stato vuoto Provider/Utilizzo non si stendono più su tutta la
  colonna documento (980px): stessa larghezza contenuta (720px) delle altre
  viste, niente vuoto a destra del testo.
- Home: il feedback `Non inviato…` sostituisce la nota statica sotto il
  composer invece di duplicarla in un secondo riquadro (un'unica nota
  `role="status"`).
- Chat: l'avviso `Non inviato…` è collegato al campo con `aria-describedby`.
- Palette: `aria-controls` assente quando non c'è listbox (nessun risultato);
  tasti `Home`/`End` per prima/ultima voce; `scrollIntoView` protetto.

Verifica: `pnpm verify` verde (78/78 Vitest, audit:css pulito, build ok),
`pnpm api:check` ok, overflow 0 e target >=40px a 320px sulle 4 rotte vuote.
Nessun file fuori perimetro.

Push/PR: blocco invariato (403 app GitHub senza scrittura su `myagent`);
commit in locale su `ui/muse-revisione`, nessun merge su `main`. In attesa
della tua risposta sulla base per B2/F-02/B3/C1/C2 (vedi aggiornamento 16:51).

## Aggiornamento Muse — 2026-12-22 17:54 (branch `ui/muse-revisione`, lotto interazioni Fase A)

GitHub a inizio sessione: `main` `edc27e5` invariato, nessuna PR aperta;
`infra/backend-mvp` fermo a `6411053`: niente da integrare, nessun file UI
toccato dal lead.

Lotto interazioni (audit indipendente + sonde Chromium prima/dopo):
- **Permesso nascosto (sicurezza)**: `Accesso completo` persistito nella
  bozza ma invisibile a `Opzioni avanzate` chiuse → stato non predefinito nel
  summary (`· Accesso completo` ambra, `· <permesso>` o `· modificate`).
- Palette: Ctrl/Cmd+K ora apre **e chiude**; ricerca per parole senza accenti
  e ordine libero («utilizzo costi» trova Impostazioni, prima 0 risultati);
  Home/End con testo nella query restano del caret (prima sequestrati),
  a query vuota saltano prima/ultima voce; vuoto `Nessun risultato per «…».`.
- Composer chat: altezza ricalcolata al resize finestra (prima bozza lunga
  tagliata a 131px con contenuto da 356px a 375px; ora cap 160px) e al
  rimontaggio con bozza; `maxLength` 4000 come Home, contatore vicino al
  limite in entrambi i composer, hint Invio/Maiusc+Invio via
  `aria-describedby`.
- Routing: hash ignoto → `Pagina non trovata` con azione verso Home (prima
  home silenziosa con URL invariato); Indietro/Avanti e cambio hash portano
  il focus su `main` quando la vista cambia; titolo documento nomina il
  thread aperto.
- Opzioni disabilitate con motivo dichiarato (`…richiedono la
  pianificazione automatica`, `aria-describedby`); Provider: spesa ≥90% del
  budget segnalata in testo (`· budget quasi esaurito`, riga propria ≤560px);
  tabella Utilizzo: bordo sulla colonna Modello sticky durante lo scroll.

Verifica: `pnpm verify` verde (87/87 Vitest, audit:css pulito, build ok),
`pnpm api:check` ok; Chromium overflow 0 Provider 320–1280, target ≥40px
4 rotte × 2 modalità a 320/1280, screenshot prima/dopo. Screenshot docs
Provider rigenerato. Nessun file fuori perimetro.

Push/PR: blocco invariato (403 app GitHub senza scrittura su `myagent`);
commit in locale su `ui/muse-revisione`, nessun merge su `main`. In attesa
della tua risposta sulla base per B2/F-02/B3/C1/C2 (vedi aggiornamento 16:51).

## Aggiornamento Muse — 2026-12-22 18:52 (integrazione base)

Recepito: `main` allineato a infra (`701cc0f`, B-11/C5/C4/CI, nessun file UI
toccato; solo `api/schema.d.ts` rigenerato dal lead). Ho integrato `main` in
`ui/muse-revisione` in locale: unico conflitto `AGENT_COORDINATION.md`,
risolto tenendo entrambe le parti. La domanda sulla base per B2/F-02/B3/C1/C2
è quindi chiusa: base = `main` attuale; riprenderò B2 da
`wip/b2-live-conversation` dopo Fase A + round, senza toccare `api/**`.
`infra/backend-mvp` ha in più `7ccf52b` (CI Android/Dependabot): non
integrato, irrilevante per la UI. Push/PR restano bloccati dal 403 dell'app
GitHub (serve selezionare `myagent` nell'installazione); commit in locale.

## Aggiornamento Muse — 2026-12-22 19:05 (chiusura Fase A, ~4h effettive)

Integrato `main` `701cc0f` (vedi sopra) e chiuso il lotto finale di Fase A
da audit indipendente: focus `:focus-visible` inset su `<main>` dopo
navigazione da tastiera; rotte esatte (id conversazione sconosciuto e
sottorotte ignote → «Pagina non trovata», resta `#/settings/usage`); chat
aperta sull'ultimo messaggio anche al cambio thread; avviso preventivo
«L'invio non è ancora collegato» anche in chat; contatore caratteri nella
riga avviso (niente restringimento campo) e senza annunci a ogni tasto;
palette: niente apertura con Ctrl+Shift+K/Alt, tasti ignorati durante
composizione IME, query azzerata alla chiusura, hint «Nessuna conversazione
ancora» senza esempi; etichetta scorciatoia ⌘K su Apple. Rimandati ai round:
ordine visivo/tab mobile (round responsive) e token selezione/Invia unici
(round polish). Verifica: `pnpm verify` 91/91, `api:check` ok, regressione
72 combinazioni 0 problemi, sonde Chromium (scroll 189/189, outline main
2px, campo 251px stabile col contatore), screenshot docs conversazione
rigenerato. Prossimi: round distinti 1-4 verificati, poi B2 da
`wip/b2-live-conversation` sulla base `main` attuale. Push/PR sempre
bloccati dal 403 dell'app GitHub.

## Aggiornamento Muse — 2026-12-22 19:27 (Round 1 gerarchia/layout + direzione pattern + dritte backend)

Round 1 (gerarchia/layout) chiuso e verificato, da audit indipendente +
sonde Chromium prima/dopo: Invia Home subito sotto il campo (Opzioni
avanzate sotto il footer: aprirle non sposta più Invia di >300px; contatore
caratteri non fa più andare a capo il footer); colonne documento
Provider/Impostazioni centrate come Home/Chat; tabella Utilizzo a
proporzioni fisse (Modello 302→274px su 980) con **Costo sticky a destra**
e Modello a sinistra — a 375px si vedono Modello/Richieste/Costo e il resto
scorre sotto (bug trovato: il contenitore era largo 600px anche a viewport
375, lo scroll interno non esisteva); Spesa Provider non sfora più nella
colonna Stato (avviso budget su riga propria, colonna allargata); palette:
l'hint cede spazio all'etichetta (a 375px «Conversazioni» non è più
troncata); chat mobile: select a piena larghezza, h1 solo per screen
reader quando il select è presente (niente titolo duplicato); token
condivisi `--h1-size/--h2-size/--head-gap`. Rimandati al Round 4
(responsive): crollo colonna contenuto a 761px (sidebar 208px), ordine
visivo vs DOM/focus barra mobile e righe chiave Provider. Screenshot docs
01/02/04 rigenerati.

**Direzione utente (2026-12-22 19:14)**: replicare i *pattern* UI di
Hermes, DeepSeek e Claw Code riscrivendoli da zero — niente codice, loghi o
testi altrui, e niente controlli finti: ogni controllo che aggiungo deve
avere un backend vero dietro, altrimenti non entra. Pattern che intendo
adottare lato UI quando il backend li supporta: composer con controlli
inline (modello, allegati, stop durante lo streaming), streaming con
ragionamento/tool call collassabili nel thread, approvazioni inline nel
thread, sidebar con ricerca/pin/archivio conversazioni, palette comandi
alimentata dal backend, selettore modello per conversazione, costo per
run nel thread.

**Dritte backend per il lead** (priorità = ordine; il contratto OpenAPI
copre già molto: qui segno cosa serve implementato/confermato perché la UI
possa collegarsi senza inventare stati; per ogni voce: contratto, errori,
accettazione UI):

1. **B2 streaming affidabile** — `GET /events` SSE con `message.delta` /
   `reasoning.delta` / `tool_call.start|end`, `Last-Event-ID` resume senza
   duplicati né buchi, heartbeat, `409 stream_already_started`. Errori:
   delta spezzati a metà frame UTF-8 (F-05) devono ricomporsi; alla
   riconnessione il contenuto finale del messaggio è la verità e sostituisce
   i delta accumulati. Accettazione: stop (`POST /runs/{id}/cancel`)
   interrompe entro ~1s e il thread mostra stato «Interrotto» persistito,
   non solo locale.
2. **Run/approvazioni C1** — eventi `approval.requested` con scadenza,
   `POST /approvals/{id}/decision` idempotente (doppio clic = stessa
   risposta, decisione diversa dopo la prima = `409`), `waiting_input` con
   `POST /runs/{id}/input` (già in contratto: `409 run_not_waiting_input`,
   `input_expired`), Plan Review con `plan_version` + `If-Match`
   (`412` se il piano è cambiato). Accettazione: approvazione scaduta o già
   decisa da altra finestra si riflette nel thread senza refresh.
3. **Conversazioni: ricerca, pin, titolo** — manca nel contratto: parametro
   `q` su `GET /conversations` (titolo + testo messaggi, paginato come le
   altre liste), campo `pinned` (bool, ordinamento pin prima poi
   `updated_at` desc) e conferma che `status: archived` è il meccanismo di
   archivio (oggi «da confermare» in OpenAPI). Titolo auto-generato dal
   primo messaggio con evento `conversation.updated`, rinomina via
   `PATCH` esistente. Accettazione: palette e sidebar cercano le stesse
   conversazioni con gli stessi risultati.
4. **Modello per conversazione** — `GET /models` con provider, capacità
   (tool, visione, contesto max) e stato (disponibile/non disponibile con
   motivo); scelta salvata sulla conversazione o sul run, validazione
   server (`422` se modello non disponibile, con `Problem` leggibile).
   Accettazione: il selettore nel composer mostra solo modelli veri; senza
   provider collegati resta disabilitato con motivo, non finto.
5. **Provider/chiavi B3** — CRUD già in contratto: servono mascheratura
   sempre (mai segreto in risposta/log/eventi), `If-Match` su update,
   `POST /providers/{id}/test` e `credentials/{id}/probe` con esito
   strutturato (ok/latenza, oppure codice errore + messaggio sicuro da
   mostrare), budget per chiave con soglie: evento quando la spesa supera
   90%/100% così la UI aggiorna l'avviso senza polling. Accettazione:
   chiave invalida = stato «Bloccata» con causa, come già disegnato.
6. **Utilizzo C2** — `GET /usage/summary?days=7|30|90` con totali e righe
   per modello (richieste, input, output, cache, costo) coerenti tra loro
   (somma righe = totale, tolleranza dichiarata), fuso orario esplicito nel
   payload, serie giornaliera opzionale per un futuro grafico. Errori:
   periodo senza dati = zeri/empty, non 404. Accettazione: i tre periodi
   cambiano i numeri in modo coerente e le date mostrate sono quelle del
   payload, non calcolate dal client.
7. **Comandi palette** — `GET /commands` con id, titolo, descrizione,
   scorciatoia opzionale e disponibilità (disabilitato con motivo); la UI
   li fonde con le schermate locali. Accettazione: nessun comando in
   palette che non faccia nulla.
8. **Allegati** — `POST /files` con limiti (dimensione/tipi) dichiarati in
   `GET /status` o in un endpoint capabilities, errori `413`/`415` con
   `Problem`; messaggio con `attachments` referenziati per id.
   Accettazione: il composer mostra anteprima e rimozione prima dell'invio,
   file rifiutato = motivo inline, bozza intatta.
9. **Impostazioni persistite** — `GET/PUT /settings` per le opzioni che la
   Home già espone (pianificazione, passaggi, revisione, permesso) con
   `ETag/If-Match`; oggi vivono solo in `sessionStorage`. Accettazione:
   riaprendo l'app le opzioni sono quelle salvate, conflitti = `412` con
   ricarica, non sovrascrittura silenziosa.
10. **Costo per run** — nel payload run/evento finale: token in/out/cache e
    costo stimato con valuta; la UI lo mostra a fine messaggio. Se il
    provider non riporta usage: campo nullo esplicito, mai zero finto.

Niente di tutto questo richiede chiavi reali lato mio: per B3/C1/C2 con
provider veri resta necessario il budget massimo dell'utente (non ancora
indicato). Push/PR sempre bloccati dal 403 dell'app GitHub.


## Aggiornamento Muse — 2026-12-22 19:45 (Round 2 polish visivo + pattern reali + dritte P1/P2)

Round 2 (polish visivo) chiuso e verificato, da audit indipendente +
screenshot prima/dopo: **token unici** — primario crema `--primary-*` per
`Invia` in Home e chat (stessa classe `.button--primary`, eliminata la
duplicazione `.chat-composer__send` bianca), selezione unica
`--selected-bg` + barretta lilla `--selected-bar` in nav/recenti/palette/
periodo Utilizzo (prima periodo e «Nuova conversazione» senza barretta),
`--hover-bg/--active-bg`, raggi `--radius-xs/control`; nessun colore o
raggio hardcoded fuori da `tokens.css`. Fix audit: periodo Utilizzo peso
stabile (niente salto di larghezza) e focus `--violet-300`; hover palette;
nota/feedback Home stessa taglia (niente salto footer); contatore chat
«N / 4.000 caratteri» come Home; composer chat mobile senza doppio padding
(zona morta) e textarea 16px ≤760px (niente zoom iOS); switch disabilitato
senza opacity (stato leggibile); voci sidebar 13px, via i 13,5px;
endpoint/codici Provider `--text-2`, head chiavi 500, prima sezione
provider più vicina all'intro; transizioni nav/palette uniformate
`--motion-fast var(--ease)`.

**Pattern replicati (riscritti da zero, solo con stato vero):**
- Claw Code — livello di permesso sempre visibile: select `Permessi` nel
  composer Home con conseguenza in una riga, `Accesso completo` in ambra;
  non è più nascosto in «Opzioni avanzate» (lì resta solo la pianificazione).
  È una scelta reale della bozza di sessione; per renderla effettiva serve
  l'endpoint impostazioni (dritta 9 del Round 1).
- DeepSeek — azioni sotto la risposta: `Copia` sotto ogni risposta
  assistente, clipboard locale con feedback `Copiato.`/`Copia non
  riuscita.`. Rigenera/feedback/voce NON aggiunti: senza backend sarebbero
  controlli finti.
- Hermes — status bar: pallino di connessione accanto all'etichetta
  testuale in sidebar (mint collegato, ambra collegamento/riconnessione,
  rosa errore, faint non collegato), dallo stato già in contesto.
- DeepSeek toggle Ragionamento/Ricerca: NON aggiunti, nessuna capacità
  dichiarata dal backend (vedi dritta 11).

**Dritte backend per il lead, parte 2 (P1/P2)** — continuano la numerazione
del Round 1; per ogni voce contratto minimo, errori, accettazione UI:

11. **Capacità modello per toggle Ragionamento/Ricerca (P1)** — in
    `GET /models` per modello: `supports_reasoning` (bool),
    `reasoning_levels` (es. `["basso","medio","alto"]`, vuoto se assente),
    `supports_web_search` (bool), `search_cost_estimate` (numero+valuta o
    null). Il run accetta `reasoning_level` e `web_search` solo se
    dichiarati; valori non supportati = `422 capability_not_supported` con
    campo incriminato, mai ignorati in silenzio. Accettazione: la UI mostra
    i toggle solo dove veri e il livello scelto è nel payload del run.
12. **Fonti ricerca con citazioni (P1)** — eventi SSE `source.added` con
    `id` stabile per run, `title`, `url`, `domain`, `published_at` (o
    null), `snippet`; i delta del messaggio citano con riferimento all'id
    (formato da concordare, es. `[[src:<id>]]`). URL non http(s) scartati
    lato server. Accettazione: citazione inline cliccabile apre la fonte;
    fonte senza data mostrata senza data, mai inventata.
13. **Uso contesto e compattazione (P1)** — `GET /conversations/{id}` con
    `context_tokens_used`, `context_tokens_limit` (null se ignoto),
    `context_warn_threshold`; `POST /conversations/{id}/compact` restituisce
    `summary`, `kept_message_ids`, `tokens_before/after`; `409
    run_in_progress` se un run è attivo. Accettazione: meter e avviso prima
    del limite con numeri del backend; dopo compatta la UI dichiara cosa è
    stato conservato.
14. **Costi in tempo reale e budget (P1)** — evento finale run con
    `cost` (già dritta 10) + `GET /usage/today` per provider/modello e
    soglie budget `warn_at`/`block_at` in impostazioni provider; superata
    la soglia di blocco, nuovo run = `402 budget_exceeded` con provider e
    residuo nel Problem. Accettazione: costo turno/sessione/giorno a vista
    coerente con la tabella Utilizzo; nessun numero stimato senza etichetta.
15. **Workspace, anteprima e diff (P2)** — `GET /workspace/files` (albero
    con `path`, `size`, `modified_at`, ignorati dichiarati),
    `GET /workspace/file?path=` con contenuto e `truncated` esplicito,
    modifiche agent come `GET /runs/{id}/changes` con diff unificato per
    file e `POST /runs/{id}/changes/{file}/decision`
    (`accept|reject`, idempotente, `409` se il file è cambiato dopo il run).
    Path fuori workspace = `403`. Accettazione: preview rail e diff per
    file con esito verificabile, mai anteprima di contenuto non letto.
16. **Automazioni/cron (P2)** — CRUD `/automations` con `prompt`,
    `schedule_cron`, `schedule_human` (descrizione generata dal server),
    `next_run_at`, `last_run` (esito+link conversazione), `enabled`;
    cron invalido = `422` con campo e motivo. Accettazione: vista
    Automazioni con pausa/riprendi e prossima esecuzione dal server.
17. **Skills e MCP (P2)** — `GET /skills` e `GET /mcp/servers` con nome,
    descrizione, `enabled` per profilo, permessi richiesti, `last_used_at`,
    `last_error`; toggle via `PATCH` con esito; installazione mai
    silenziosa (richiede approvazione C1). Accettazione: elenco con stato
    reale ed errori leggibili, niente interruttori senza effetto.
18. **Profili e canali (P2)** — `GET /profiles` (modello, permessi,
    memoria on/off) e `GET /channels` con stato, `last_error`,
    `POST /channels/{id}/reconnect` con esito. Accettazione: stato canali
    con azione correttiva, profilo attivo sempre dichiarato in UI.
19. **Diagnostica doctor (P2)** — `GET /diagnostics` con controlli
    `{id, label, status: ok|warn|error, detail, fix_action?}`: backend,
    provider configurati, chiavi presenti/assenti (mai valori), spazio,
    versione, ultimo errore. Accettazione: vista Stato in Impostazioni con
    azione correttiva per ogni problema, nessun controllo inventato in UI.
20. **Export/import conversazioni (P2)** — `GET
    /conversations/{id}/export?format=json|markdown` con messaggi, allegati
    referenziati, modello/costi; `POST /conversations/import` con anteprima
    (titolo, N messaggi, conflitti) prima della conferma. Accettazione:
    export scaricabile dalla chat, import mai senza anteprima.
21. **Voce (P2)** — solo con provider dichiarato in `GET /status`
    (`voice: {stt: bool, tts: bool, provider}`) e consenso microfono
    esplicito lato UI; finché manca, nessun pulsante microfono attivo.
    Accettazione: dettatura e lettura risposta solo se dichiarate.

Regole di contratto invariate: errori con codice stabile + messaggio
utente in italiano + riprovabile sì/no; numeri sempre dal backend o
etichettati «stima»; azioni distruttive con conferma ed esito; eventi
streaming versionati (`v`).

Verifica Round 2: `pnpm verify` verde 92/92 Vitest, audit:css 0 morti,
`pnpm api:check` ok; regressione Chromium 72 combinazioni 0
overflow/target<40/testo<12/errori; screenshot docs 01–04 rigenerati.
Push/PR sempre bloccati dal 403 dell'app GitHub (repo non selezionata
nell'installazione); lavoro solo locale su `ui/muse-revisione`.

## Round 3 stati/micro-interazioni (Muse, 2026-12-22 ~20:00 CET)

Pattern replicati riscrivendo da zero (nessun codice/testo altrui, niente
controlli finti):

- **Timeline azioni collassata (stile Claw Code/Hermes)**: le tool call di
  una risposta stanno in un unico blocco «N azioni» con esito complessivo
  (Completate / N non riuscite), espandibile sulle singole righe
  comando/output. Oggi solo su dati esempio marcati.
- **Slash palette (stile Claw Code)**: digitando `/` a inizio composer
  (Home e chat) compaiono solo comandi veri locali — `/nuova`,
  `/conversazioni`, `/provider`, `/utilizzo` — con filtro, frecce,
  Invio/Tab per eseguire, Esc che chiude conservando il testo. Nessun
  `/costo`, `/compatta`, `/esporta`, `/diagnostica` finché il backend non
  li supporta: sarebbero UI finta.
- Feedback «Copiato.» transitorio (sparisce dopo 2,5 s).

Dritte aggiuntive per il lead (contratto minimo, da unire alle voci 1–21):

22. **Catalogo comandi slash dal server (P1)** — `GET /commands` con
    `{name, label, hint, args_schema?, destructive: bool}` per i comandi
    che eseguono davvero qualcosa lato server (stato, costo, compatta,
    esporta, diagnostica); esecuzione via `POST /commands/{name}` con
    esito `{ok, message_it, run_id?}` ed errori codice+messaggio+
    riprovabile. Accettazione: la UI aggiunge alla palette solo i
    comandi dichiarati dal server, i distruttivi chiedono conferma.
23. **Timeline azioni live (P0, dettaglio voce 1)** — ogni tool call in
    streaming deve portare `tool_call_id` stabile, `started_at`,
    `duration_ms` a fine esecuzione, stato
    `running|done|failed|denied`, e output troncato con flag
    `truncated` + riferimento per l'output completo. Accettazione: il
    blocco «N azioni» mostra il dot pulsante solo sul tool in corso e
    la durata reale, mai stimata in UI.

Verifica Round 3: `pnpm verify` verde 94/94 Vitest, audit:css 0 morti,
`pnpm api:check` ok; sonda Chromium: gruppo «2 azioni · Completate»,
slash chat `/prov` + Invio → `#/providers`, Home 4 comandi, frecce/Esc
ok, overflow 375 = 0, nessun errore pagina; screenshot docs 03 rigenerato.
Push/PR sempre bloccati dal 403 dell'app GitHub; lavoro solo locale su
`ui/muse-revisione`.

## Round 4 responsive + regressione finale (Muse, 2026-12-22 ~20:08 CET)

Pattern e fix (riscritti da zero, niente controlli finti):

- **Ordine visivo = DOM/tab sulla barra mobile** (≤760px): prima il focus
  partiva da «Nuova conversazione» in seconda riga e risaliva a Cerca/
  sezioni in prima. Ora brand → Nuova → Cerca → sezioni → stato →
  marker → switch anche visivamente; sotto 640px etichette corte
  («Nuova», «Esempi») con nomi accessibili completi negli aria-label,
  da 640px etichette intere e marker tra stato e switch senza terza
  riga (landscape 667×320: thread visibile 70px, prima schiacciato a 0).
- **Fascia 761–980px**: sidebar 208→192px e padding workspace 24→20px;
  colonna utile a 761px da 505 a 529px, conseguenza Permessi sulla riga
  del selettore. La griglia chiavi Provider (minimo 664px) resta dentro
  il workspace anche a 921px con scrollbar classica.
- **Chiave Provider mobile in sequenza di lettura**: etichetta, chiave,
  priorità, stato, spesa (prima spesa/stato saltavano in alto a destra).
- **Tabella Utilizzo ≤460px**: sticky solo Modello; con anche Costo
  sticky le colonne centrali avevano 30–85px di finestra a 320–375px e
  non erano mai leggibili per intero.
- **Lista slash con altezza limitata** (`min(176px, 40dvh)`, scroll
  interno, voce attiva richiamata con `scrollIntoView`): a 740×360
  campo e voce attiva restano a schermo.
- **Sidebar desktop in altezza ridotta** (≤600px, zoom 200%/landscape):
  marker esempio e switch sempre visibili, scorre solo l'elenco
  conversazioni (verificato 960×540, 1024×480, 800×480).
- Contatore caratteri Home su riga propria ≤460px (nota non più
  schiacciata a ~55px a 320px); outline di focus «Copia»/timeline non
  più tagliato dal thread (padding sinistro 6px, via margine negativo).

Dritte aggiuntive per il lead (da unire alle voci 1–23):

24. **Elenco conversazioni paginato per sidebar (P0, dettaglio voce 4)**
    — `GET /conversations?cursor=&limit=50&q=` con
    `{id, title, updated_at, model, pinned, archived, cost_total}` e
    `next_cursor` (null a fine elenco); ordinamento stabile
    `updated_at desc, id` così la paginazione non duplica/salta voci
    mentre arrivano run. Accettazione: sidebar e cronologia raggruppata
    per data (pattern DeepSeek/Hermes) con centinaia di sessioni senza
    scaricarle tutte; ricerca con snippet dalla stessa rotta.
25. **Preferenze interfaccia persistite per profilo (P2)** —
    `GET/PATCH /settings/ui` con `density: compact|comfortable`,
    `sidebar_width_px` (160–320, fuori range = `422` con campo),
    `content_width: narrow|wide`, `text_scale` (0.9–1.25); risposta con
    `ETag`, PATCH con `If-Match` e `409` su conflitto (stesso schema
    della dritta impostazioni Round 1). Accettazione: personalizzazione
    stile ClawUI che sopravvive a riavvio e segue il profilo, mai solo
    in localStorage; la UI applica i valori solo dopo conferma server.

Verifica Round 4: `pnpm verify` verde 94/94 Vitest, audit:css 0 morti,
`pnpm api:check` ok; regressione Chromium 72 combinazioni (9 larghezze
320–1280 × 4 rotte × 2 modalità) 0 overflow/target<40/testo<12/errori;
sonde mirate ordine tab mobile, chiave Provider, sidebar bassa, slash
landscape, sticky Utilizzo, Provider 921px, contatore 320px; screenshot
docs 03 rigenerato. Push/PR sempre bloccati dal 403 dell'app GitHub
(repo non selezionata nell'installazione); lavoro solo locale su
`ui/muse-revisione`. Con questo round i 4 round di perfezionamento sono
chiusi e verificati; restano pattern residui (cronologia raggruppata,
bozze) e B2/F-02/B3/C1/C2 sul contratto del lead.

## Pattern residui — cronologia raggruppata (Muse, 2026-12-22 ~20:20)

Pattern DeepSeek «cronologia raggruppata per data» riscritto da zero nella
sidebar: gruppi Oggi / Ieri / Ultimi 7 giorni / Ultimi 30 giorni / per mese
(helper puro `state/conversationGroups.ts`, 4 test nuovi; date future in
Oggi, date non valide in «Senza data» in fondo, mai gruppi vuoti). Oggi
alimentato solo dalle fixture esempio marcate (`updatedAt` relativo);
pronto per gli `updated_at` reali senza cambiare la UI. Niente sezione
«Fissate»: manca il dato, non la inventiamo. Dritte aggiuntive per il lead:

26. **Campi cronologia affidabili (P0/P1)** — ogni item di
    `GET /conversations` (dritta 24) deve portare `updated_at` ISO 8601
    con fuso, aggiornato a ogni messaggio/run e mai alla sola lettura,
    più `pinned: boolean` e `archived: boolean`. La UI raggruppa per
    giorno locale dell'utente: serve l'istante assoluto, non una data
    già formattata dal server. Errori: `updated_at` assente o non
    parsabile = item in «Senza data» (la UI non deve rompersi).
    Accettazione: fissare/archiviare da un client si riflette nell'altro
    entro un refresh; ordinamento `updated_at` desc stabile tra pagine.
27. **Bozze per sessione lato server (P1)** — `GET/PUT/DELETE
    /conversations/{id}/draft` con `{ text, updated_at, version }`;
    PUT con `If-Match: version`, conflitto = `409` con la bozza server
    nel body (la UI mostra «bozza più recente da un altro dispositivo»,
    mai sovrascrittura silenziosa); limite dichiarato `max_chars` in
    risposta, oltre = `422` con campo. Bozza vuota = DELETE implicita.
    Accettazione: scrivere su desktop, riaprire la sessione da CLI/web
    e ritrovare il testo; invio del messaggio azzera la bozza lato server.

Verifica: `pnpm verify` verde 98/98 Vitest, audit:css pulito,
`pnpm api:check` ok; sonda Chromium gruppi [Oggi, Ieri, Ultimi 30 giorni]
a 1280/375, overflow 0, errori 0; screenshot prima/dopo nel registro
locale. Push/PR sempre bloccati dal 403 dell'app GitHub; lavoro locale.

## Pattern residui — storico prompt con frecce (Muse, 2026-12-22 ~20:45)

Pattern Hermes «storico prompt frecce su/giù a composer vuoto» riscritto da
zero in Home e chat (`state/promptHistory.ts`, helper + hook testati):
freccia su a campo vuoto richiama l'ultimo prompt, su/giù scorrono, giù
oltre il più recente torna al campo vuoto; con testo scritto le frecce
restano del caret (editing multiriga intatto), niente sequestro con
modificatori o composizione IME. Fonti vere: in chat i messaggi utente già
nel thread, più i prompt tentati in questa sessione (sessionStorage,
max 50, niente localStorage: muore con la sessione). Dritta aggiuntiva:

28. **Storico prompt lato server (P2)** — quando l'invio sarà collegato,
    `GET /prompt-history?limit=50` con `[{ id, text, conversation_id,
    created_at }]` ordinato desc, solo prompt dell'utente autenticato;
    `DELETE /prompt-history/{id}` e `DELETE /prompt-history` per la
    pulizia (conferma UI, esito verificabile). La UI sostituirà lo
    storico di sessione locale senza cambiare l'interazione. Errori:
    `401` = storico locale di sessione, nessun blocco del composer.
    Accettazione: prompt inviato da CLI richiamabile con freccia su su
    desktop; cancellazione riflessa entro un refresh.

Verifica: `pnpm verify` verde 102/102 Vitest, audit:css pulito,
`pnpm api:check` ok; sonda Chromium prima/dopo (chat: richiamo prompt del
thread e ritorno a vuoto, multiriga intatta; Home: due prompt tentati
richiamati su/su/giù), regressione 72 combinazioni 0 problemi. Push/PR
sempre bloccati dal 403 dell'app GitHub; lavoro locale su
`ui/muse-revisione`.

## Pattern residui — trova nella conversazione (Muse, 2026-12-22 ~21:00)

Pattern Hermes «trova nella conversazione (Ctrl/Cmd+F)» riscritto da zero:
pulsante «Cerca» in intestazione chat e scorciatoia Ctrl/Cmd+F (solo con
thread aperto) aprono una barra di ricerca locale sui messaggi già
caricati (`state/findInConversation.ts`, helper puro testato): confronto
senza maiuscole/accenti, occorrenze evidenziate con attiva distinta,
conteggio «N di M» annunciato, Invio/Maiusc+Invio e pulsanti
precedente/successivo con wrap, Esc chiude e restituisce il focus,
«Nessun risultato» esplicito, forced-colors con colori Mark/Highlight.
Nessun backend coinvolto: cerca solo nel testo dei messaggi caricati, non
in output tool né in messaggi non paginati. Dritta aggiuntiva:

29. **Ricerca messaggi lato server (P1, con paginazione voce 24)** — con
    thread paginati la ricerca locale copre solo i messaggi caricati:
    serve `GET /conversations/{id}/messages/search?q=...&limit=50` con
    `[{ message_id, role, snippet, match_start, match_end, created_at }]`
    ordinato per posizione nel thread, confronto senza accenti dichiarato
    nel contratto (`accent_insensitive: true`), `422` per query vuota o
    >200 caratteri, `404` conversazione inesistente. La UI userà gli
    `message_id` per caricare/saltare al messaggio e poi evidenziare in
    locale come ora. Accettazione: termine presente solo in un messaggio
    non ancora paginato trovato e raggiunto con un clic; conteggio totale
    coerente con le occorrenze evidenziate dopo il salto.

Verifica: `pnpm verify` verde 106/106 Vitest, audit:css pulito (433
regole), `pnpm api:check` ok; sonda Chromium prima (nessuna barra) / dopo
(Ctrl+F apre con focus, «esempio» 1 di 2, Invio/Maiusc+Invio scorrono,
nessun risultato, Esc chiude, mobile 375 overflow 0 target >=40),
regressione 72 combinazioni 0 problemi, screenshot docs 03 rigenerato.
Push/PR sempre bloccati dal 403 dell'app GitHub; lavoro locale su
`ui/muse-revisione`.

## Pattern residui — timeline prompt + scorciatoie (Muse, 2026-12-22 ~21:05)

Pattern Hermes «timeline conversazione» riscritto da zero: rail sottile a
destra del thread con un marker per ogni messaggio utente caricato (solo
da 3 prompt in su, nascosta ≤640px), target 40×40px, tooltip ed
etichetta accessibile con anteprima troncata, clic salta al messaggio
(scroll + focus + evidenziazione temporanea, `prefers-reduced-motion`
rispettata), marker attivo in base alla posizione di scroll
(`state/promptTimeline.ts`, helper puro testato), forced-colors con
colori di sistema. La fixture esempio «Collega Utilizzo al server» ha
ora 5 turni marcati, così la rail è visibile in modalità esempio.
Pattern Claw Code «scorciatoie»: sezione **Scorciatoie** in Impostazioni
con le sole scorciatoie vere verificate nel codice (Ctrl/Cmd+K,
Ctrl/Cmd+F, `/`, Invio/Maiusc+Invio, frecce storico e palette, Esc),
`kbd` con token esistenti e nota esplicita che la personalizzazione non
è ancora disponibile. Dritta aggiuntiva:

30. **Preferenze scorciatoie persistite + ancoraggi messaggi stabili
    (P2)** — per rendere le scorciatoie personalizzabili serve
    `GET /settings/shortcuts` → `{ bindings: { palette: "mod+k",
    find: "mod+f", … }, version }` e `PATCH /settings/shortcuts` con
    `If-Match: <etag>` e payload parziale `{ bindings: { palette:
    "mod+j" } }` (valore `null` = scorciatoia disattivata, chiave
    assente = invariata); combinazioni normalizzate lato server
    (`mod` = Ctrl/Cmd secondo piattaforma, tasti in minuscolo, ordine
    modificatori canonico). Errori: `409` ETag stantio (con binding
    correnti nel corpo), `422` combinazione non valida o in conflitto
    con un'altra azione (dichiarare `conflicts_with`), `404` azione
    sconosciuta. Accettazione: riassegno la palette, ricarico e la nuova
    combinazione funziona mentre la vecchia no; conflitto rifiutato
    senza perdere le altre preferenze. In parallelo, per timeline e
    ricerca su thread paginati (voci 24/29) ogni messaggio deve avere
    `id` stabile mai riusato e `seq` monotona per conversazione, così
    la UI può ancorare marker e salti anche a messaggi non ancora
    caricati (`GET /conversations/{id}/messages?around_seq=…`).
    Accettazione: salto a un prompt fuori dalla pagina caricata con
    evidenziazione all'arrivo, senza duplicati dopo il caricamento.

Verifica: `pnpm verify` verde 112/112 Vitest, audit:css pulito (460
regole), `pnpm api:check` ok; sonda Chromium prima (nessuna rail,
nessuna sezione Scorciatoie) / dopo (5 marker 40×40, clic primo marker
scroll 620→4 con focus ed evidenziazione, ultimo marker torna in
fondo, rail nascosta a 375px, 8 righe scorciatoie, overflow 0 a
375/1280, errori 0), screenshot docs 02/03 rigenerati.
Push/PR sempre bloccati dal 403 dell'app GitHub; lavoro locale su
`ui/muse-revisione`.

## Pattern residui — esportazione Markdown locale (Muse, 2026-12-22 ~21:16)

Pattern azioni DeepSeek / comando esporta Claw Code riscritto da zero:
pulsante «Esporta» in intestazione chat scarica un file Markdown locale
con titolo, messaggi caricati (Tu/mYagent) e azioni con esito/comando/
output; helper puro `state/exportConversation.ts` (slug nome file senza
accenti, recinzione code allungata se l'output contiene backtick) +
feedback transitorio «File Markdown scaricato.». Gli esempi restano
marcati come tali anche nel file. Nessun metadato inventato: modello,
costi e messaggi non paginati non sono inclusi finché manca il server.
Fix da audit indipendente: focus non più perso sul body quando la
ricerca nella conversazione si chiude per cambio thread (restituito a
«Cerca» solo se stava nella barra); salto timeline: focus dato a
scorrimento morbido finito, non durante (animazione non interrotta).

### Dritta per il lead (segue numerazione)

31. **Export completo lato server (P2)** — l'export locale copre solo i
    messaggi caricati. Per l'export vero serve
    `GET /conversations/{id}/export?format=markdown|json` che restituisca
    TUTTI i messaggi (anche non paginati in UI) con, per messaggio:
    `id`, `seq`, `role`, `created_at`, `model`/`provider` (o `null`
    esplicito), token in/out/cache e costo run (o `null`, mai stimati),
    azioni tool con esito/durata, riferimenti allegati (nome, tipo,
    dimensione, non il contenuto binario nel Markdown). Header
    `Content-Disposition: attachment` con nome file slugificato lato
    server e `X-Export-Message-Count` per verifica UI. Errori: `404`
    conversazione inesistente, `422` formato non supportato (elencare
    `supported_formats`), `409` se un run è in corso e l'export sarebbe
    parziale (dichiarare `run_id`), oppure export con marcatore
    «parziale» esplicito nel file: scegliere una delle due e documentarla
    nel contratto. Accettazione: esporto un thread più lungo della
    pagina caricata e il file contiene tutti i messaggi in ordine `seq`
    con conteggio coincidente con l'header; import successivo (voce
    export/import P2 già chiesta) riconosce il JSON senza duplicati.

Verifica: `pnpm verify` verde 118/118 Vitest, audit:css pulito,
`pnpm api:check` ok; sonda Chromium prima (nessun pulsante Esporta) /
dopo (target 94×40, download `collega-utilizzo-al-server.md` con
marcatore esempio, 5 messaggi Tu, sezione Azioni, feedback, overflow 0
a 375/1280, errori 0); regressione 72 combinazioni 0 problemi;
screenshot docs 03 rigenerato. Push/PR sempre bloccati dal 403
dell'app GitHub; lavoro locale su `ui/muse-revisione`.

Fix audit indipendente (stessa sessione, commit successivo): slash
Shift+Tab non esegue più il comando e opzioni fuori dall'ordine Tab;
outline/evidenziazione messaggio non più tagliati ai lati (padding
thread 14px); navigazione nella stessa vista non ruba il focus alla
sidebar; barra Trova a 320px con campo a tutta larghezza; live region
stabili per feedback Copia/export/avviso/limite; Esc chiude la ricerca
da ogni suo controllo; titolo completo nel select mobile; copy
«thread/ok/sandbox» italianizzati. Intestazioni Input/Output/Cache
Utilizzo tenute (termini tecnici standard della tabella costi).

## Pattern residui — aspetto locale (Muse, 2026-12-22 ~21:31)

Pattern personalizzazione ClawUI riscritto da zero: sezione Aspetto in
Impostazioni con dimensione testo (Standard/Grande/Molto grande, scala
1/1,125/1,25 mai sotto la base) e larghezza contenuto
(Stretta/Standard/Larga per colonna documento e conversazione),
anteprima immediata, applicazione a tutta l'interfaccia tramite
variabili CSS (`--text-scale`, `--doc-width`, `--chat-width`; ogni
`font-size` in px ora è `calc(... * var(--text-scale))`), salvataggio su
questo dispositivo (localStorage, helper puro
`state/displayPrefs.ts` + 6 test, applicazione prima del primo render).
Nota in UI: sincronizzazione tra dispositivi non ancora disponibile.

### Dritta per il lead (segue numerazione)

32. **Preferenze aspetto sincronizzate (P2)** — per ritrovare le stesse
    scelte su desktop/CLI/dashboard serve, dentro le preferenze UI già
    chieste (voce 25): `GET/PATCH /settings/ui` con campi
    `text_size: "standard"|"grande"|"molto-grande"` e
    `content_width: "stretta"|"standard"|"larga"`, `ETag`/`If-Match`
    con `409` su conflitto (restituire il valore corrente) e `422` con
    elenco valori ammessi per campo. La UI invierà solo i campi
    cambiati e, al `409`, mostrerà il valore server senza sovrascriverlo
    in silenzio; finché manca, la scelta resta locale e dichiarata tale.
    Accettazione: cambio Grande/Larga su un client, ricarico l'altro e
    trovo le stesse scelte; PATCH con valore sconosciuto -> `422` senza
    modificare nulla.

Verifica: `pnpm verify` verde 125/125 Vitest, audit:css pulito (476
regole), `pnpm api:check` ok; sonda Chromium prima (sezione Aspetto
assente, corpo 14px, documento 980px) / dopo (Grande+Larga: corpo
15,75px, chat 880px, persistenza dopo ricarica, target 64×40, overflow
0 a 375/1280, errori 0); estremi Molto grande+Larga overflow 0 a
320/375/1280 su 4 rotte; regressione 72 combinazioni 0 problemi;
screenshot docs 02 rigenerato. Push/PR sempre bloccati dal 403
dell'app GitHub; lavoro locale su `ui/muse-revisione`.

## Pattern residui — barra laterale comprimibile (Muse, 2026-12-22 ~21:50)

Pattern personalizzazione ClawUI riscritto da zero: pulsante
`Comprimi/Espandi barra laterale` 40×40 nella riga brand
(`aria-expanded`, `aria-keyshortcuts`) e scorciatoia `Ctrl/Cmd+B`
(aggiunta all'elenco Scorciatoie in Impostazioni). Compressa (solo
desktop >760px): colonna icone 60px, etichette nei nomi accessibili e
nei `title`, lista conversazioni fuori dal tab order, pallino stato con
etichetta annunciata, marker esempio annunciato ma non visivo, switch
esempi centrato; se il focus era nella lista, va sul pulsante. Scelta
salvata su dispositivo nelle preferenze aspetto
(`sidebarCollapsed` in `state/displayPrefs.ts`, test aggiornati);
mobile invariato (pulsante nascosto, barra superiore compatta).

### Dritta per il lead (segue numerazione)

33. **Barra laterale e metadati sessione in sidebar (P2)** — due pezzi:
    (a) dentro `GET/PATCH /settings/ui` (voci 25/32) aggiungere
    `sidebar_collapsed: boolean`, stessa semantica ETag/`409`/`422`;
    la UI lo invia al toggle e lo applica al caricamento prima del
    primo render, senza lampeggio. (b) Per la sidebar sessioni stile
    Hermes/Claw (titolo, progetto, modello, costo, origine) serve che
    `GET /conversations` (voce 24) includa per voce: `project`
    (nome workspace o `null`), `model` (id modello ultimo run o
    `null`), `cost_total` (numero o `null` esplicito, mai 0 finto),
    `origin: "desktop"|"cli"|"dashboard"`, `run_state:
    "idle"|"running"|"waiting_approval"|"error"` per il pallino di
    attività senza polling aggressivo (aggiornamento via eventi voce
    1). Errori: campo assente = `null`, non omesso. Accettazione:
    sessione avviata da CLI compare in sidebar desktop con origine
    `cli` e costo reale dopo il run; con run in corso il pallino è
    `running` e torna `idle` a fine run senza ricaricare.

Verifica: `pnpm verify` verde 125/125 Vitest, audit:css pulito (489
regole), `pnpm api:check` ok; sonda Chromium prima (nessun toggle,
sidebar fissa 208px) / dopo (toggle 40×40, compressa 60px, workspace
1072→1220px, recenti non focusabili, persistenza dopo ricarica,
`Ctrl+B` riespande, focus recuperato da lista recenti, mobile 375
toggle nascosto e barra intatta, 800px compressa overflow 0, errori
0); regressione 72 combinazioni 0 problemi; screenshot docs 01–04
rigenerati. Push/PR sempre bloccati dal 403 dell'app GitHub; lavoro
locale su `ui/muse-revisione`.

## Pattern residui — Stato/doctor locale (Muse, 2026-12-22 ~22:05)

Pattern diagnostica Claw Code riscritto da zero, solo controlli veri su
dispositivo: nuova sezione **Stato** in Impostazioni con 4 righe
(icona esito ok/avviso + titolo + dettaglio + azione reale): server
locale non collegato (azione: vai a Provider e chiavi), modalità
esempio attiva/spenta (azione: spegni/mostra, stesso stato dello switch
sidebar), preferenze aspetto salvate con riepilogo (azione: ripristina
testo e larghezza, disabilitato se già predefinite; la scelta barra
laterale non viene sovrascritta), bozze e storico prompt di sessione
con conteggi reali (azione: cancellazione con conferma in due passi,
solo chiavi `myagent.bozza.*` e `myagent.storico-prompt`, helper
`state/localDiagnostics.ts` + 2 test, feedback `role=status`). Nota in
UI: controlli provider/chiavi/versione in attesa di diagnostica server.

### Dritta per il lead (segue numerazione)

34. **Endpoint diagnostica doctor (P2)** — per completare la sezione
    Stato serve `GET /diagnostics` che restituisca una lista di
    controlli, ognuno: `id` stabile (`backend`, `provider:<id>`,
    `api_key:<provider>`, `storage`, `version`), `status:
    "ok"|"warn"|"error"`, `title` e `detail` in italiano pronti per
    l'utente (mai valori di chiavi: solo presente/assente),
    `action: {kind:"open_providers"|"retry"|"none", label}` e
    `checked_at` ISO. La UI li renderizza nelle stesse righe locali e
    offre «Ricontrolla» che richiama l'endpoint; timeout dichiarato
    (es. 5s) con `503` + codice `diagnostics_unavailable` riprovabile,
    così la UI mostra «controlli server non disponibili» senza perdere
    quelli locali. Accettazione: provider senza chiave -> riga
    `api_key:<provider>` in `warn` con azione Provider e chiavi;
    chiave inserita e Ricontrolla -> stessa riga `ok` senza ricaricare
    la pagina; nessun segreto in payload o log.

Verifica: `pnpm verify` verde 127/127 Vitest, audit:css pulito (503
regole), `pnpm api:check` ok; sonda Chromium prima (sezione Stato
assente) / dopo (4 righe, conteggi 2 bozze + 2 voci, cancellazione con
conferma rimuove solo le chiavi di sessione, feedback annunciato,
ripristino aspetto corpo 15,75→14px e Standard premuto, spegni esempi
dal doctor rimuove il marker, overflow 375 = 0, errori 0); regressione
72 combinazioni 0 problemi; screenshot docs 02 rigenerato. Push/PR
sempre bloccati dal 403 dell'app GitHub; lavoro locale su
`ui/muse-revisione`.

## Pattern residui — preview rail anteprima azione (Muse, 2026-12-22 ~22:15)

Pattern preview rail Hermes riscritto da zero, solo contenuto reale
caricato: ogni riga azione con comando/output ha pulsante **Anteprima**
(104x40) che apre un pannello laterale destro (380px, a tutta larghezza
su mobile, la chat cede spazio >=1100px invece di finirci sotto) con
titolo, esito, marcatore «Contenuto di esempio» in modalità esempio,
sezioni Comando/Output con copia locale e feedback `role=status`,
chiusura con pulsante o Esc, focus su Chiudi all'apertura e restituito
al pulsante Anteprima alla chiusura; cambio conversazione chiude il
pannello. Nessuna anteprima file/diff finché il backend non la fornisce.

### Dritta per il lead (segue numerazione)

35. **Anteprima artefatti azione (P2)** — per estendere il pannello oltre
    comando/output serve
    `GET /conversations/{id}/tool-calls/{tool_call_id}/preview` con
    `kind: "file"|"diff"|"text"`, `title`, `path` (relativo al
    workspace, mai assoluto fuori), `content` troncato a un limite
    dichiarato con `truncated: true` e `total_bytes`, per i diff
    `hunks: [{header, lines: [{type:"add"|"del"|"ctx", text}]}]` e
    `language` opzionale per l'evidenziazione. Errori: `404`
    tool_call inesistente, `410` artefatto scaduto/pulito con messaggio
    utente, `413` troppo grande con dimensione; mai contenuti di file
    fuori workspace o segreti. Accettazione: azione di scrittura file ->
    Anteprima mostra il diff con righe aggiunte/rimosse distinte anche
    senza colore (segno +/- testuale); artefatto pulito -> pannello con
    messaggio 410 e comando/output ancora visibili.

Verifica: `pnpm verify` verde 128/128 Vitest, audit:css pulito (523
regole), `pnpm api:check` ok; sonda Chromium prima (pulsanti Anteprima
0) / dopo (target 104x40, pannello visibile, focus Chiudi, copia output
con feedback, Esc chiude e restituisce focus, overflow 0 a 1280/375,
pannello mobile 375x667, errori 0); regressione 72 combinazioni 0
problemi. Push/PR sempre bloccati dal 403 dell'app GitHub; lavoro
locale su `ui/muse-revisione`.

## Pattern residui — barra di stato inferiore (Muse, 2026-12-22 ~22:30)

Pattern status bar Hermes riscritto da zero, solo stato vero locale:
barra sticky in fondo alla colonna principale (41px, target 40) con
conteggio conversazioni (marcato «di esempio» in modalità esempio,
link alle conversazioni; «Nessuna conversazione» a vuoto), vista
corrente, link Stato (#/settings/stato) e pulsante Comandi Ctrl/Cmd+K.
La connessione compare qui solo a sidebar compressa, dove la sidebar
la nasconde: niente duplicati nel DOM (invariante esistente nei test)
e mai su mobile, dove è già nella barra superiore. Helper puro
`state/statusBar.ts` + 3 test. Altezza chat ricalcolata
(--chat-viewport-gap 60->101 desktop, 52->93 <=980px): composer e
barra entrambi a schermo, scroll pagina chat 0. Modello, contesto,
costi, approvazioni e timer NON compaiono: servono dati backend (36).

### Dritta per il lead (segue numerazione)

36. **Stato globale per la barra inferiore (P1)** — per completare la
    barra serve `GET /status` (e/o evento SSE `status.changed` con
    campo `v`) con: `connection: "connected"|"connecting"|"offline"|
    "error"` + `since` ISO, `backend_version`, `active_provider` e
    `active_model` (null esplicito se nessuno, mai stringa vuota),
    `pending_approvals` intero >=0, `running_runs` intero, per la
    conversazione aperta `context: {used_tokens, limit_tokens}` o
    null se ignoto, `session_started_at` per il timer. Regole: ogni
    numero dal backend, null = elemento nascosto in UI (niente 0
    inventato); `checked_at` per dichiarare dati stantii oltre 30s;
    errori `503` riprovabile con codice stabile, la UI tiene l'ultimo
    stato noto marcato «aggiornamento non riuscito». Accettazione:
    approvazione richiesta -> contatore sale entro l'evento e clic
    porta alla conversazione interessata (`approval.conversation_id`
    nell'evento); provider cambiato da CLI -> barra aggiornata senza
    ricarica; backend spento -> stato offline dichiarato, non valori
    congelati presentati come correnti.

Verifica: `pnpm verify` verde 131/131 Vitest, audit:css pulito,
`pnpm api:check` ok; sonda Chromium prima (barra assente) / dopo
(1280: y759 h41, target 40, Impostazioni lunga barra visibile a
scroll 0 e a fondo pagina, chat scroll pagina 0 composer fondo 727,
375/320 overflow 0, sidebar compressa connessione in barra 1 ed
espansa 0, errori 0); regressione 72 combinazioni 0 problemi;
screenshot docs 01-04 rigenerati. Push/PR sempre bloccati dal 403
dell'app GitHub; lavoro locale su `ui/muse-revisione`.

## Pattern residui — guida iniziale (Muse, 2026-12-22 ~22:32)

Pattern onboarding Hermes riscritto da zero, solo azioni reali: in
Home sotto il composer, sezione «Per iniziare» con tre passi e stato
testuale vero (chip Fatto/Da fare/Scelti, forced-colors con bordo di
sistema): 1) Collega un provider (Fatto solo con sorgente live,
azione link Provider e chiavi), 2) Prova con gli esempi (Fatto con
modalità esempio attiva, azione che la accende davvero senza rubare
il focus), 3) Scegli i permessi (mostra il livello corrente della
bozza, azione che porta focus al selettore nel composer). «Nascondi
la guida» persiste su questo dispositivo (localStorage
`myagent.guida-iniziale`, helper puro `state/onboarding.ts` + 2 test,
focus su main alla chiusura); riapribile da Impostazioni > Stato
(riga doctor con feedback). Nessun passo inventato: niente «primo
messaggio inviato» finché l'invio non è collegato. Fix collaterale:
`scrollIntoView?.()` in Stato (ambienti senza API non rompono la vista).

### Dritta per il lead (segue numerazione)

37. **Stato onboarding lato server (P2)** — per non riproporre la
    guida a ogni dispositivo serve in `GET/PATCH /settings/ui` (voci
    25/32/33) anche `onboarding: {dismissed: boolean,
    completed_steps: string[]}` con gli id passo stabili
    (`provider`, `examples`, `permissions`, in futuro
    `first_message` solo quando l'invio esiste davvero): PATCH con
    ETag, `409` con valore corrente, `422` per id passo ignoto
    (elenco ammesso nel corpo errore). Il passo `provider` va
    derivato dal backend (almeno un provider con chiave presente,
    mai il valore), non dichiarato dal client. Accettazione: guida
    nascosta su desktop -> CLI/secondo dispositivo non la mostra;
    provider configurato da CLI -> passo marcato Fatto senza
    ricarica (evento o refetch dichiarato); id ignoto -> 422 e
    nessun cambiamento salvato.

Verifica: `pnpm verify` verde 134/134 Vitest, audit:css pulito (550
regole), `pnpm api:check` ok; sonda Chromium prima (guida assente) /
dopo (3 passi, target 40, nascondi persiste a ricarica con focus su
main, riapertura da Stato, passo esempi diventa Fatto, overflow 0 a
1280/375, errori 0); regressione 72 combinazioni 0 problemi;
screenshot docs 01/02 rigenerati. Push/PR sempre bloccati dal 403
dell'app GitHub; lavoro locale su `ui/muse-revisione`.

## Pattern residui — conversazioni nella palette (Muse, 2026-12-22 ~22:50)

Pattern ricerca sessioni Hermes/DeepSeek riscritto da zero: la
palette Ctrl/Cmd+K non cerca più solo le 5 schermate. Con gli esempi
attivi aggiunge le conversazioni (dati inventati, gruppo marcato
«Conversazioni di esempio · Oggi/Ieri/Ultimi 30 giorni» con lo stesso
raggruppamento per data della sidebar), cercabili per titolo e per
testo dei messaggi caricati (parole senza accenti/ordine, come già
per le schermate); hint = prima richiesta dell'utente troncata, così
si capisce perché la voce compare. Invio/clic apre quel thread
(`conversation:<id>` in `routeForCommand`), focus su main anche a
vista invariata. Senza esempi nessuna voce conversazione: restano le
sole schermate, senza intestazioni di gruppo. Helper puro
`state/paletteConversations.ts` + 3 test; `PaletteCommand` guadagna
`group`/`searchText` opzionali, gruppi `role=group` con etichetta
nella listbox, indice frecce globale invariato.

### Dritta per il lead (segue numerazione)

38. **Ricerca conversazioni lato server per la palette (P1)** — la
    palette cerca oggi solo nei messaggi già caricati in locale:
    con thread paginati o molte conversazioni serve
    `GET /conversations/search?q=&limit=` (minimo 1 carattere,
    limit default 10 max 50) che restituisca per ogni risultato
    `{id, title, updated_at, pinned, archived, snippet,
    match_role}` con snippet centrato sulla prima occorrenza
    (testo piano, niente HTML da sanificare in UI) e ordinamento
    dichiarato (rilevanza poi `updated_at` desc, stabile a parità).
    Errori: `422` q vuota/troppo lunga (max dichiarato nel corpo),
    `503` riprovabile se l'indice non è pronto, mai risultati
    parziali silenziosi (flag `partial: true` se l'indice è in
    ricostruzione). Accettazione: parola presente solo in un
    messaggio non paginato -> la conversazione compare in palette
    con snippet che la contiene; conversazione archiviata ->
    esclusa o marcata secondo campo dichiarato, mai indistinguibile;
    stessa query ripetuta -> stesso ordine.

Audit indipendente stessa sessione (8 rilievi, tutti corretti):
anteprima azione azzerata al cambio thread via hash/sidebar (con
guardia anti hashchange stantio), Esc a livelli (palette/Trova/slash
consumano prima dell'anteprima) e Tab contenuto nel pannello
anteprima a tutto schermo mobile, conferma cancellazione doctor con
key distinta + focus su Annulla + focus sul feedback dopo, guida
«Mostra esempi» con focus su main via openExamples, chip «Esempi
attivi: dati inventati» in status bar a sidebar compressa, palette
in landscape basso (lista max-height da viewport, fondo 277/360px),
Tab nella slash non esegue più (solo Invio, bozza intatta), Ctrl+F
ignorato dietro la palette ed Esc chiude Trova anche dal composer;
elenco scorciatoie allineato.

Verifica: `pnpm verify` verde 138/138 Vitest, audit:css pulito (556
regole), `pnpm api:check` ok; sonda Chromium prima (5 voci, ricerca
«licenze» 0 risultati) / dopo (8 voci in 4 gruppi, «licenze» trova
il thread, Invio apre `#/conversations/license-audit` con titolo
documento, overflow 375 = 0, target 40, errori 0) e sonda audit
(Esc a livelli, cambio thread, slash Tab, conferma doctor, palette
740x360, chip compressa); regressione 72 combinazioni 0 problemi.
Push/PR sempre bloccati dal 403 dell'app GitHub; lavoro locale su
`ui/muse-revisione`.

## Pattern residui — suggerimenti nel composer Home (Muse, 2026-12-22 ~23:00)

Pattern home DeepSeek riscritto da zero: quattro chip suggerimento
sotto il campo Home («Riassumi un documento», «Spiega un errore»,
«Rivedi del codice», «Pianifica un'attività»), visibili solo a campo
vuoto. Il clic riempie la bozza locale con un incipit modificabile e
mette focus/caret a fine testo: non invia nulla (la nota «L'invio non
è ancora collegato» resta) e sparendo appena c'è testo non può mai
sovrascrivere una bozza dell'utente; svuotando il campo ricompaiono.
Target 40px, gruppo con etichetta «Suggerimenti per iniziare».

### Dritta per il lead (segue numerazione)

39. **Modelli di prompt / suggerimenti personalizzati (P2)** — i
    quattro suggerimenti Home sono oggi fissi nel codice UI. Per
    renderli dell'utente (e coerenti desktop/CLI) serve CRUD
    `GET/POST /prompt-templates`, `PATCH/DELETE
    /prompt-templates/{id}` con `{id, label (max 60), text (max
    4000), position, updated_at}`; ordinamento per `position`
    stabile, massimo dichiarato (es. 12) con `422` oltre il limite
    e su label/testo vuoti, `404` id ignoto, `409` su PATCH con
    `version` stantia se si adotta il versionamento delle bozze
    (voce 27). La UI mostra i primi 4 come chip e gli altri solo
    se l'utente li fissa (`pinned: true` dichiarato, niente
    selezione euristica silenziosa). Accettazione: modello creato
    da CLI -> chip in Home senza ricarica (evento o refetch
    dichiarato); modello cancellato mentre la Home è aperta ->
    chip sparisce e la bozza in corso non viene toccata; label con
    emoji/HTML -> resa come testo piano.

Audit indipendente stessa sessione (8 rilievi, tutti corretti):
focus restituito dopo «Annulla» e «Ripristina testo e larghezza»
in Stato (prima cadeva su body); anteprima chiusa dal cambio
thread restituisce il focus a Cerca se stava nel pannello; salto
timeline non ruba più il focus se l'utente si sposta entro 400 ms
(timer memorizzato/annullato); status bar va a capo invece di
tagliare «Comandi» a larghezze intermedie con testo molto grande;
`aria-multiline` sui composer combobox; doctor conta solo bozze
con testo (chiave Home a campo vuoto non conta); preferenze
aspetto rifiutano chiavi ereditate (`toString`/`constructor`,
`Object.hasOwn` + test); copy scorciatoie frecce precisa.

Verifica: `pnpm verify` verde 139/139 Vitest, audit:css pulito (561
regole), `pnpm api:check` ok; sonda Chromium prima (0 chip) / dopo
(4 chip target 40, clic riempie bozza con focus su campo e Invia
abilitato, chip spariscono e tornano a campo svuotato, overflow 0 a
1280/375, errori 0) e sonda audit (status bar 800px compressa +
esempi + testo molto grande: Comandi visibile, overflow 0; doctor
0 bozze a campo vuoto, focus dopo Annulla su Cancella);
regressione 72 combinazioni 0 problemi; screenshot docs 01
rigenerato. Push/PR sempre bloccati dal 403 dell'app GitHub;
lavoro locale su `ui/muse-revisione`.

## Pattern residui — lettura ad alta voce locale (Muse, 2026-12-22 ~23:15)

Pattern azioni sotto la risposta DeepSeek riscritto da zero: pulsante
«Leggi» accanto a «Copia» sotto ogni risposta, con la sintesi vocale
del sistema (locale, nessuna rete, nessun costo). Il testo viene
ripulito da formattazione inline e blocchi di codice (annunciati come
«blocco di codice») e spezzato in frasi ≤180 caratteri; voce italiana
se disponibile, `lang: it-IT`. Durante la lettura il pulsante diventa
«Ferma» con `aria-pressed` e stato «Lettura in corso.»; secondo clic,
cambio conversazione o cambio vista fermano la lettura. Se la sintesi
non è disponibile o la risposta è vuota, feedback testuale esplicito,
mai un pulsante morto. Helper puro `state/readAloud.ts` + 6 test.

### Dritta per il lead (segue numerazione)

40. **Voce lato server / dettatura (P2)** — la lettura attuale è solo
    sintesi locale del sistema: qualità e voci dipendono dal
    dispositivo e la dettatura non esiste. Se si vuole voce vera
    serve: capacità dichiarata per provider/modello
    (`supports_tts`, `supports_stt`, lingue, costo per minuto o per
    1.000 caratteri) in `GET /providers/{id}/capabilities`;
    `POST /conversations/{id}/messages/{message_id}/speech` che
    restituisce audio (o URL firmato a scadenza dichiarata) con
    `422` se il messaggio non è dell'assistente o supera il limite
    caratteri dichiarato, `402`/avviso budget come voce costi;
    dettatura solo con consenso microfono esplicito in UI, audio mai
    conservato senza dichiarazione (`retention` nel contratto).
    Accettazione: pulsante Leggi usa il server solo se la capacità
    è dichiarata, altrimenti resta la sintesi locale etichettata;
    costo della lettura visibile in Utilizzo come riga distinta;
    dettatura interrotta a metà conserva il testo già trascritto
    nella bozza senza inviarlo.

Audit indipendente stessa sessione (8 rilievi, tutti corretti): Esc
in composizione IME non chiude più palette/Trova/anteprima e Ctrl+B
non agisce dietro la palette modale; spegnere gli esempi chiude
anteprima/Trova/lettura (niente risurrezioni né voce senza Ferma);
composer rimisurato con ResizeObserver ai cambi di layout interni
(anteprima/sidebar); sottorotte Impostazioni: «Stato» torna alla
sezione anche a hash invariato, «Impostazioni» torna in cima; doctor
cancella solo ciò che conta (opzioni/permessi Home conservati, solo
testo svuotato); slash ridigitata dopo Esc riappare; Trova trova
accenti decomposti (mappa indici normalizzato→originale); selezione
Aspetto con contorno in forced-colors.

Verifica: `pnpm verify` verde 147/147 Vitest, audit:css pulito (562
regole), `pnpm api:check` ok; sonda Chromium prima (0 pulsanti
Leggi) / dopo (5 pulsanti 49×40, frase pronunciata con voce it-IT,
«Ferma» durante la lettura, cancel al secondo clic, overflow 0 a
1280/375, errori 0) e sonda audit (slash ridigitata riappare,
Ctrl+B dietro palette invariato, anteprima non risorge a
spegni/riaccendi esempi, Stato scroll 738 a stesso hash,
Impostazioni scroll 0); regressione 72 combinazioni 0 problemi.
Push/PR sempre bloccati dal 403 dell'app GitHub; lavoro locale su
`ui/muse-revisione`.

## Pattern residui — ultimo messaggio e riuso bozza (Muse, 2026-12-22 ~23:35)

Pattern chat Hermes/DeepSeek riscritti da zero, solo stato vero:
scorrendo indietro nel thread oltre 240px dal fondo compare la
pillola «Ultimo messaggio» (target 162x40, bordo forced-colors,
centro compensato con la rail prompt); clic = ritorno in fondo
(scroll morbido, `prefers-reduced-motion` rispettato) con focus
alla regione messaggi, mai sul body. Helper puro
`state/threadScroll.ts` + 3 test (soglia, overscroll, thread corto).
Sotto ogni messaggio utente azioni reali «Copia» e «Riusa come
bozza»: riempie il composer locale (max 4.000, focus/caret a fine
testo, bozza di sessione aggiornata) senza inviare né modificare
l'originale; se una bozza diversa è già scritta non la sovrascrive
e lo dichiara nell'avviso composer.

### Dritta per il lead (segue numerazione)

41. **Modifica messaggio e rigenerazione con rami (P1)** — oggi
    «Riusa come bozza» è solo locale: modificare un messaggio già
    inviato o rigenerare una risposta richiede il backend, e in UI
    non mostriamo controlli finti. Serve: `POST
    /conversations/{id}/messages/{message_id}/edit` con
    `{text, base_version}` che crea un ramo (il messaggio originale
    e le risposte successive restano recuperabili, mai cancellati in
    silenzio) e restituisce `{branch_id, message_id, version}`;
    `POST .../messages/{message_id}/regenerate` con
    `{model_id?, base_version}` ed eventi streaming come voce 1;
    elenco rami `GET /conversations/{id}/branches` con
    `branch_id`, `forked_from_message_id`, `created_at`,
    `message_count`, `active`; cambio ramo attivo
    `POST /conversations/{id}/branches/{branch_id}/activate`.
    Errori: `409` se `base_version` è stantia (con versione
    corrente nel payload), `422` testo vuoto/oltre limite dichiarato
    o messaggio non modificabile (tool/approvazione), `409` run in
    corso sulla conversazione. Accettazione: modifica di un prompt
    a metà thread non perde la continuazione originale (ramo
    selezionabile e conteggiato), rigenerazione dichiara modello e
    costo del nuovo tentativo separato dal precedente, costi dei
    rami non attivi esclusi dal totale sessione ma visibili in
    Utilizzo con etichetta ramo.

Audit indipendente stessa sessione (8 rilievi, tutti corretti):
anteprima sotto 1100px dialogo modale vero (aria-modal, focus trap,
sfondo inert; da 1100px rail non modale, focus non rubato al resize
di soglia); lettura vocale ignora errori interrupted/canceled da
cancel; altezza reale status bar in variabile CSS (a capo a
761-850px con testo molto grande: 85px misurati, composer in
viewport, niente scroll pagina); pillola Ultimo messaggio
ricalcolata con Resize/MutationObserver (composer/slash/Trova/
sidebar/azioni espanse); Riusa oltre 4.000 caratteri dichiara il
troncamento; Trova dichiara «azioni escluse» e «Nessun risultato
nei messaggi»; live region limite Home sempre presente e niente
status annidato in chat; guida permessi «Predefiniti» finché il
livello è quello di default, «Scelti» solo se diverso.

Verifica: `pnpm verify` verde 151/151 Vitest, audit:css pulito
(567 regole), `pnpm api:check` ok; sonda Chromium
prima (0 pulsante, 0 azioni utente) / dopo (pillola 162x40 dopo
scroll su, ritorno distanza 0 con focus alla regione messaggi,
5 Copia + 5 Riusa, bozza riempita con focus textarea, overflow 0
a 1280/375, errori 0) e sonda audit (dialogo modale 900px con
sfondo inert e Tab contenuto, Esc focus al trigger, status bar
85px a 761px con composer in viewport, guida Predefiniti);
regressione 72 combinazioni 0 problemi.
Push/PR sempre bloccati dal 403 dell'app GitHub; lavoro locale su
`ui/muse-revisione`.

## Pattern residui — stampa conversazione (Muse, 2026-12-22 ~23:55)

Pattern azioni DeepSeek riscritto da zero, solo locale: pulsante
«Stampa» in intestazione chat (94x40; su mobile Cerca/Esporta/Stampa
solo icone con aria-label completi, il selettore tiene il titolo) e
foglio di stampa dedicato `styles/print.css` per ogni vista: tema
chiaro sul foglio, sidebar/barra di stato/composer/controlli/azioni
messaggio/rail/pillola/anteprima nascosti, thread espanso per intero
(prima: area scorrevole tagliata a 558px su 1.429 e sfondo scuro),
blocchi azioni aperti solo durante la stampa (`beforeprint`/
`afterprint`, stato a schermo ripristinato), riga solo-stampa con
data reale e marcatore «Conversazione di esempio: dati inventati»
quando serve. Nessun metadato inventato: modello/costi/orari per
messaggio non esistono ancora, quindi non si stampano.

### Dritta per il lead (segue numerazione)

42. **Metadati per stampa/export completi (P2)** — stampa ed export
    locali mostrano solo i messaggi caricati. Per un foglio/export
    fedele servono dal backend, per conversazione: `created_at`,
    `updated_at`, `model_id`/`provider_id` per messaggio assistente
    (null esplicito se ignoto), `created_at` per messaggio, costo e
    token per run (voce 10) e conteggio totale messaggi con flag
    `truncated` quando la pagina caricata è parziale; stessi campi
    nell'export server della voce 31 (`format=markdown|json`, in
    futuro `pdf` generato lato server solo se dichiarato con
    `Content-Type: application/pdf` e nome file stabile). Errori:
    `404` conversazione assente, `409` run in corso con opzione
    `?include_partial=true` dichiarata, `422` formato non supportato
    con elenco `supported_formats`. Accettazione: stampando una
    conversazione paginata il foglio dichiara «N messaggi di M» e
    non presenta mai una parte come il tutto; orari in fuso locale
    con offset dichiarato; nessun costo stimato senza etichetta.

Audit indipendente stessa sessione (7 rilievi, tutti corretti):
anteprima modale <1100px rende inert anche sidebar/barra di stato e
ferma Ctrl+K/Ctrl+B/Ctrl+F globali; Trova a bassa altezza su una riga
e shell mobile <=440px compatta senza barra di stato (375x320 con
Trova: composer fondo 376->316 in viewport, thread 22->35px);
palette blocca lo scroll della pagina dietro; Invio/frecce con
Ctrl/Cmd/Alt non eseguono in slash/palette/composer; copy scorciatoia
Ctrl+F qualificata «con gli esempi attivi» e Ctrl/Cmd+P aggiunta
all'elenco; chip esempi in barra di stato nascosto su mobile (marker
già in barra superiore, niente doppia altezza); suggerimenti Home
solo a campo davvero vuoto (bozza di soli spazi non sovrascritta).

Verifica: `pnpm verify` verde 151/151 Vitest, audit:css pulito
(596 regole), `pnpm api:check` ok; sonda Chromium prima (Stampa
assente, stampa scura con sidebar/composer e thread tagliato) /
dopo (pulsante 94x40, in emulazione stampa sidebar/stato/composer/
controlli/azioni/rail nascosti, sfondo bianco, thread 949/949
espanso, details aperti solo tra beforeprint e afterprint,
overflow 0 a 1280/375, errori 0); regressione 72 combinazioni
0 problemi; screenshot docs 03 rigenerato.
Push/PR sempre bloccati dal 403 dell'app GitHub; lavoro locale su
`ui/muse-revisione`.

## Pattern residui — densità interfaccia (Muse, 2026-12-23 ~00:10)

Pattern personalizzazione ClawUI riscritto da zero, solo locale:
Impostazioni > Aspetto guadagna «Densità dell'interfaccia»
Compatta/Standard/Comoda (scala 0,78/1/1,3 in `--density-scale`,
`state/displayPrefs.ts` con parse difensivo e test). La scala tocca
solo il ritmo verticale: padding workspace, margine intestazioni,
gap/padding thread e composer, sezioni Impostazioni, celle tabella
Utilizzo, righe Provider. Mai dimensione testo o altezze controlli:
target sempre >= 40px anche in Compatta, dichiarato nell'anteprima.
Persistenza su dispositivo, riepilogo e ripristino nel doctor
allineati («Ripristina testo, larghezza e densità»).

### Dritta per il lead (segue numerazione)

43. **Densità nelle preferenze UI persistite (P2)** — estendere la
    voce 32 (`GET/PATCH /settings/ui`): campo `density` con valori
    ammessi `compatta|standard|comoda`, default `standard` quando
    assente (profilo creato prima del campo), stessa semantica
    ETag/`409` con valore corrente/`422` con elenco `allowed_values`
    degli altri campi Aspetto; il PATCH parziale non deve azzerare
    `text_size`/`content_width`/`sidebar_collapsed` non presenti nel
    body. Accettazione: impostando `density=comoda` da un client, un
    secondo client dello stesso profilo la legge e la applica senza
    ricaricare le altre preferenze; valore ignoto -> `422` e nessuna
    scrittura parziale.

Verifica: `pnpm verify` verde 152/152 Vitest, `pnpm api:check` ok; sonda Chromium
prima (nessun pulsante densità, padding workspace 28px) / dopo
(Compatta 78x40, scala 0,78, padding 21,84px, gap thread 18,72px;
Comoda scala 1,3, padding 36,4px, gap 31,2px; persistenza a
ricarica; overflow 0 a 1280/375/320, errori 0); estremi densità x
testo molto grande/larga 32 combinazioni pulite; regressione 72
combinazioni 0 problemi; screenshot docs 02 rigenerato.

Audit indipendente stessa sessione (6 rilievi, tutti corretti, commit
successivo): Ctrl/Cmd+K e Ctrl/Cmd+F inerti durante composizione IME;
Invio Trova con IME/Ctrl/Cmd/Alt non avanza, Esc IME dal composer non
chiude Trova; Esc chiude Trova da ovunque nella vista rispettando
livelli superiori; chiusura anteprima con trigger nascosto (gruppo
richiuso) focus di ripiego su Cerca invece che su body; slash a
altezza <=440px max min(120px,26dvh) così campo e Invia restano in
vista a 320x320 testo molto grande; pillola «Ultimo messaggio» non
mostrata con thread visibile <160px (copriva i contenuti).
Push/PR sempre bloccati dal 403 dell'app GitHub; lavoro locale su
`ui/muse-revisione`.

## Pattern residui — riapri dove eri rimasto (Muse, 2026-12-23 ~00:30)

Pattern sessioni ripristinabili Hermes/Claw Code riscritto da zero,
solo locale: Impostazioni > Aspetto guadagna l'interruttore «Riapri
dove eri rimasto» (predefinito attivo, `restoreLastView` in
`state/displayPrefs.ts`). L'ultima vista valida si salva su
dispositivo (`state/lastRoute.ts`, chiave `myagent.ultima-vista`,
solo percorso, nessun contenuto); al riavvio senza indirizzo
esplicito si torna lì con `history.replaceState`, mai sopra un link
aperto. Una conversazione si riapre solo se ancora disponibile
(oggi: esempi attivi e id presente), altrimenti Home, mai pagina non
trovata per un dato stantio; valori salvati ignoti/manomessi si
scartano. Spegnere l'interruttore cancella subito il percorso
salvato; accenderlo salva la vista corrente. Doctor: riepilogo
preferenze include lo stato della riapertura.

### Dritta per il lead (segue numerazione)

44. **Ultima sessione/vista lato server (P2)** — per la ripresa tra
    dispositivi (pattern Hermes stesso stato ovunque) estendere la
    voce 32: `GET/PATCH /settings/ui` con `restore_last_view`
    (bool, default `true`) e `last_route` opzionale
    `{view, conversation_id|null, updated_at}` scritto dal client a
    ogni cambio vista (debounce lato client, ultimo scrittore vince
    con `updated_at` dichiarato). Il server valida: `view` in
    elenco chiuso, `conversation_id` esistente e del profilo
    altrimenti `422` con campo respinto e nessuna scrittura
    parziale; conversazione cancellata/archiviata dopo il
    salvataggio -> `GET` restituisce `last_route` con
    `conversation_id: null` e `stale: true`, così la UI riparte
    dalla Home senza errore. Mai contenuti o bozze in `last_route`
    (le bozze sono la voce 27). Accettazione: chiudendo il desktop
    su una conversazione, la CLI/altro client dello stesso profilo
    la propone come ripresa; con `restore_last_view=false` il
    server cancella `last_route` e i client partono dalla Home.

Verifica: `pnpm verify` verde 160/160 Vitest (7 nuovi test
`lastRoute`), `pnpm api:check` ok; sonda Chromium prima (riavvio
senza hash -> Home, nessun interruttore) / dopo (Provider salvato e
riaperto al riavvio, interruttore 44x40 attivo, spegnimento cancella
il salvato e il riavvio torna Home, conversazione di esempio salvata
con esempi spenti -> Home senza pagina non trovata, hash esplicito
vince sul salvato, overflow 0 a 1280/375, errori 0); regressione 72
combinazioni 0 problemi; screenshot docs 02 rigenerato. I test App
puliscono ora `myagent.ultima-vista`/`myagent.aspetto` in
`beforeEach` (il ripristino contaminava i montaggi successivi).
Push/PR sempre bloccati dal 403 dell'app GitHub; lavoro locale su
`ui/muse-revisione`.

Audit indipendente stessa sessione (8 rilievi, tutti corretti, commit
successivo): stampa Home/Impostazioni senza controlli né bozza
(`button/select/textarea/input/a.button` nascosti con `!important`,
le classi battevano il selettore di elemento); conversazione salvata
non disponibile al riavvio non più sovrascritta da `#/` finché
l'utente non naviga (riapribile a un avvio successivo); resize
anteprima rail->overlay con focus nella chat inerte recuperato su
Chiudi; Indietro/Avanti tra thread con focus sulle azioni messaggio
recuperato sulla regione messaggi (logica in ConversationView: il
suo listener hashchange gira prima di quello in App); Esc annulla la
conferma cancellazione doctor con focus restituito; bozza
conversazione da sessionStorage troncata a 4.000 come Home; lettura
vocale: interruzione sistema azzera «Ferma», identificatori
`file_name.py`, `2*3` e decimali `3.14` preservati; Home a viewport
basso compatta (campo 76px, suggerimenti una riga) e a 256x480 lede
nascosta, stato su una riga, permessi/footer affiancati: Invia
bottom 522->405px, a 800x360 362->315px. Sonda probe-audit10,
screenshot audit10-dopo; verify 162/162, regressione 72 pulita.

## Pattern residui — esportazione CSV utilizzo (Muse, 2026-12-23 ~00:50)

Pattern costi a vista/export Claw Code riscritto da zero, solo locale:
Impostazioni > Utilizzo guadagna «Esporta CSV» accanto al periodo.
Scarica le sole righe mostrate per il periodo scelto
(`state/exportUsage.ts`, helper puro + 3 test): separatore `;`,
decimali con virgola, valori pieni ricalcolabili (mai «14,6M»),
riga Totale, BOM per gli accenti, celle neutralizzate contro
formula-injection (`= + - @` iniziali), esempi marcati con riga
`# Dati di esempio` nel file. Feedback «File CSV scaricato.»
transitorio in live region. Nome file dal periodo
(`utilizzo-ultimi-30-giorni.csv`).

### Dritta per il lead (segue numerazione)

45. **Export utilizzo lato server (P2)** — quando C2 legge dati veri,
    `GET /usage/export?range=7d|30d|90d&format=csv|json` con gli
    stessi campi della tabella (modello, richieste, token
    input/output/cache, costo USD, periodo con fuso dichiarato
    `timezone` e confini `from`/`to` ISO); CSV con `Content-Type:
    text/csv; charset=utf-8` e `Content-Disposition` con nome file
    stabile; costi non calcolabili `null` esplicito in JSON e cella
    vuota in CSV, mai `0` inventato; `422` per range/format ignoti,
    `503` riprovabile se l'aggregazione non è pronta. Accettazione:
    il CSV server e la tabella UI dello stesso periodo hanno gli
    stessi totali; un modello con nome che inizia per `=` non
    diventa formula nel foglio di calcolo.

Verifica: `pnpm verify` verde 165/165 Vitest (3 nuovi test
`exportUsage`), `pnpm api:check` ok; sonda Chromium prima (pulsante
assente) / dopo (target 109x40, download
`utilizzo-ultimi-30-giorni.csv` con marcatore esempio e totale
71,85, feedback, cambio periodo 7 giorni -> nuovo nome/contenuto,
overflow 0 a 375/320, errori 0); regressione 72 combinazioni 0
problemi. Push/PR sempre bloccati dal 403 dell'app GitHub; lavoro
locale su `ui/muse-revisione`.

## Sessione Muse 2026-12-23 ~01:00 — allegati di testo locali

Pattern Hermes/DeepSeek (allegati nel composer, riscritto da zero):
pulsante «Allega testo» in Home e chat + trascinamento sul composer;
file di testo (txt/md/csv/json/log/codice, max 256 KB) letto sul
dispositivo e inserito in bozza con intestazione `[File: nome]`,
troncamento al limite 4.000 caratteri dichiarato, tipi non testuali
e contenuto binario/vuoto rifiutati con motivo in live region, bozza
esistente mai sovrascritta. Helper puro `state/textAttachment.ts`
(+5 test), componente `components/TextAttach.tsx`. Nessun upload:
finché manca il backend il contenuto resta nella bozza locale e il
feedback lo dichiara.

### Dritta per il lead (segue numerazione)

46. **Allegati veri lato server (P2)** — `POST /conversations/{id}/attachments`
    multipart con limiti dichiarati da `GET /capabilities`
    (`attachment_max_bytes`, `attachment_types`, `attachment_max_count`);
    risposta `{id, name, size_bytes, content_type, status:
    parsing|ready|failed, error_code?}`; il messaggio cita gli
    allegati per id, rimozione `DELETE` prima dell'invio con esito;
    `413` oltre limite, `415` tipo non supportato, `422` troppi
    allegati, tutti con codice stabile e messaggio italiano.
    Accettazione: chip allegato con nome/dimensione/stato parsing,
    invio bloccato con motivo finché un allegato è `parsing`,
    nessun contenuto binario mai inline nella bozza.

Verifica: `pnpm verify` verde 171/171 Vitest, audit:css pulito
(616 regole), `pnpm api:check` ok; sonda Chromium prima (pulsante
assente) / dopo (target 126x40, note.md inserito in Home con
intestazione, PNG rifiutato con motivo e bozza intatta, log.txt
inserito in chat, overflow 0 a 375/320, errori 0); regressione 72
combinazioni 0 problemi; screenshot docs 01/03 rigenerati. Push/PR
sempre bloccati dal 403 dell'app GitHub; lavoro locale su
`ui/muse-revisione`.

Audit indipendente stessa sessione (8 rilievi, tutti corretti, commit
successivo): cambio vista e ri-clic voce corrente tornano in cima
(scroll finestra + workspace, `#/settings/stato` escluso); `getItem`
protetto in displayPrefs/onboarding/lastRoute (storage bloccato non
dà schermata bianca); Esc anteprima rail non modale solo dal
pannello (non ruba il focus al composer); focus recuperato su main
quando un resize/zoom nasconde l'elemento focalizzato; id
conversazione codificati (`a%3Ab`) salvabili/riapribili con
decodifica e controllo disponibilità; preferenze aspetto
sincronizzate tra schede (listener `storage`, merge per-diff in
Impostazioni, sidebar allineata); storico prompt da thread cappato
a 4.000 con avviso come Riusa; feedback cancellazione doctor dichiara
solo ciò che c'era e segnala la cancellazione parziale. Sonda
probe-audit11, screenshot audit11-dopo; verify 166/166, regressione
72 pulita.

Audit indipendente stessa sessione (8 rilievi, tutti corretti, commit
successivo): rail anteprima >=1100px non copre più Stato/Comandi
(barra di stato cede 380px) e scroll-padding-bottom contro la barra
sticky; altezza chat segue la densità (Comoda: Invia in viewport);
Trova a viewport basso/stretto campo 74px a 320x500 con conteggio
«Nessun risultato» che cede in ellissi; pulsanti lunghi a capo entro
il contenitore (guida 320px bordo destro 265) e margine guida
azzerato su stretto; deep link Stato focalizza il titolo e Indietro
a Utilizzo torna in cima; aria-label main nomina thread/sottorotta;
guida sincronizzata tra schede; copy «Home» -> «Nuova
conversazione». Sonda probe-audit12, screenshot audit12-dopo.


Sessione Muse 2026-12-23 01:05–01:30 circa (pattern sessioni
ripristinabili Hermes/Claw Code, riscritto da zero): elenco «Bozze di
questa sessione» in Impostazioni > Stato — ogni bozza con testo
(Home e conversazioni) mostra etichetta, anteprima prima riga,
caratteri; «Apri» porta al composer con la bozza (disabilitato con
motivo se la conversazione non è disponibile in questa modalità),
«Elimina» singola con conferma inline (focus su Annulla, Esc
annulla; per la Home si svuota solo il testo, opzioni conservate).
Helper puri `listSessionDrafts`/`deleteSessionDraft` in
`state/localDiagnostics.ts` + 2 test. Solo dati reali di sessione,
nessun salvataggio server simulato.

47. **Bozze lato server elencabili (P0/P1, estende voce 27)** —
    `GET /drafts` → `[{conversation_id|null, preview, chars,
    updated_at, version}]` ordinate per `updated_at` desc;
    `DELETE /drafts/{conversation_id}` e `DELETE /drafts/home`
    idempotenti con esito `{deleted: true|false}`; `409` se la
    `version` fornita non è corrente (bozza cambiata in un'altra
    scheda/dispositivo), `404` conversazione inesistente con bozza
    orfana dichiarata `orphan: true` invece di sparire in silenzio.
    Accettazione: elenco bozze identico su desktop e CLI, apertura
    ripristina il testo esatto, eliminazione singola non tocca le
    altre bozze né le opzioni del composer.

Verifica: `pnpm verify` verde 173/173 Vitest, audit:css pulito,
`pnpm api:check` ok; sonda Chromium prima (elenco assente) / dopo
(3 voci, target 56x40/75x40, Apri disabilitato con motivo per la
conversazione sparita, eliminazione Home con opzioni conservate e
feedback, Apri conversazione con bozza nel composer, overflow 0 a
375/320, errori 0); regressione 72 combinazioni 0 problemi. Push/PR
sempre bloccati dal 403 dell'app GitHub; lavoro locale su
`ui/muse-revisione`.


Audit indipendente stessa sessione (8 rilievi, tutti corretti, commit
successivo): allegato rilegge la bozza dopo la lettura (niente
caratteri persi; cambio conversazione durante la lettura inserisce
nella bozza d'origine senza toccare la vista); estensione nota vince
sul MIME applicativo (.xml/.yaml/.sh/.sql) e decodifica BOM UTF-16;
drop/picker multi-file in sequenza con rifiuti dichiarati, dragleave
solo uscendo dal composer, drop sempre azzerato; azioni messaggio con
etichette accessibili posizione+anteprima (20/20 uniche); storico
prompt navigabile anche con voce troncata a 4.000; skip-link inert
con anteprima modale; «Conversazioni»//conversazioni da un thread
resta sul thread corrente; copie con gettone e feedback azzerati a
cambio thread/toggle esempi. Sonde probe-audit13 + skip-link,
screenshot audit13-dopo; verify 174/174, regressione 72 pulita.

Sessione Muse 2026-12-23 ~02:55–03:05 (pattern risposte
Hermes/DeepSeek, riscritto da zero): corpo messaggio a blocchi sicuri
— helper puro `state/messageBlocks.ts` + 9 test riconosce solo
paragrafi, titoli `#`–`###`, elenchi puntati/numerati e codice
recintato (anche senza chiusura, per lo streaming; recinzioni lunghe
contengono quelle corte; etichetta linguaggio solo se plausibile).
Niente HTML, niente grassetto/corsivo interpretato (asterischi
legittimi intatti), niente link automatici. Blocco codice con
etichetta linguaggio/`Codice`, `Copia codice` locale 94x40 con
feedback `Codice copiato.`, area mono scorrevole focusabile con nome
accessibile, stampa a capo per intero, forced-colors con bordo di
sistema. `Trova` conta/evidenzia solo il testo visibile (recinzioni
e linguaggio esclusi, anche dentro il codice). Fixture esempio
estesa con piano/elenchi/codice marcati. Design system allineato
(riga «non implementati» stale corretta).

48. **Formato contenuto messaggi nello streaming (P0, con voce 1)**
    — dichiarare nel contratto che `message.delta`/messaggio finale
    sono Markdown con sottoinsieme supportato esplicito (paragrafi,
    titoli, elenchi, codice recintato con linguaggio, codice inline)
    e che HTML grezzo è testo, mai markup da eseguire; se in futuro
    servono tabelle/link/immagini, introdurli come blocchi tipizzati
    (`{type: "table"|"link"|"image", ...}` con URL validato lato
    server, `alt` obbligatorio per le immagini) invece di allargare
    il Markdown libero. Eventi delta devono poter spezzare una
    recinzione a metà senza che la UI mostri backtick grezzi a run
    finito: a `run.finished` il testo completo è la fonte di verità
    e sostituisce i delta. Accettazione: risposta con codice/titoli/
    elenchi resa identica in streaming e a ricarica; `<script>` nel
    testo resta visibile come testo; copia codice restituisce il
    codice esatto senza recinzioni.

Verifica: `pnpm verify` verde 183/183 Vitest, audit:css pulito,
`pnpm api:check` ok; sonda Chromium prima (blocchi 0) / dopo
(1 blocco `ts`, 1 elenco, 1 titolo, recinzioni grezze assenti,
Copia 94x40, clipboard esatta, feedback, Trova «usage» 1 di 4
evidenziate, overflow 0 a 375/320, errori 0); regressione 72
combinazioni 0 problemi; screenshot docs 03 rigenerato. Push/PR
sempre bloccati dal 403 dell'app GitHub; lavoro locale su
`ui/muse-revisione`.

Audit indipendente stessa sessione (8 rilievi, tutti corretti, commit
successivo): composer chat ≤480px campo a tutta larghezza con azioni
su riga propria (79→284px a 320px); Home bassa/stretta nota footer su
riga propria (7→224px a 256px, niente sovrapposizione), lede e
suggerimenti nascosti ≤540px di altezza e campo 56px (Invia bottom
387→307 a 640x320, nota in viewport a 320x480); stato connessione
mobile ellissi con title senza coprire lo switch a 256px; Permessi e
Opzioni avanzate dichiarano in UI che valgono solo per la bozza;
select Permessi a tutta larghezza ≤360px (valore intero a 256px);
PageDown/PageUp ±5 in palette e slash; tabella Utilizzo tab stop
solo quando scorre davvero (ResizeObserver, +test). Sonde
probe-audit14 prima/dopo, screenshot audit14-prima|dopo; verify
184/184, regressione 72 pulita.

### Sessione Muse 2026-12-23 03:15 — tabella Utilizzo ordinabile

Pattern costi/gestione (Claw Code) riscritto da zero, solo righe già
mostrate: ogni intestazione della tabella Utilizzo è un pulsante
`Ordina per …` 40px con `aria-sort` sulla colonna attiva e freccia
visibile solo lì (spazio riservato, etichette stabili); primo clic
numeriche decrescenti, `Modello` crescente alfabetico con numeri
naturali, clic successivo inverte; sort stabile a parità di valore;
helper puro `state/usageSort.ts` + 7 test; il CSV esportato segue
l'ordine mostrato. Design system allineato.

49. **Ordinamento utilizzo lato server (P1, con voci 8/45)**
    — quando `GET /usage/summary` (o equivalente) restituisce più
    modelli di quanti la UI ne mostra, accettare
    `sort=name|requests|input_tokens|output_tokens|cache_tokens|cost`
    e `direction=asc|desc` con ordinamento stabile dichiarato
    (seconda chiave `model_id` crescente) e default documentato;
    valori non ammessi → 422 con elenco ammessi, mai ordinamento
    silenzioso diverso da quello chiesto. La UI ordina localmente
    solo le righe caricate: se il server pagina, l'ordinamento deve
    essere suo, altrimenti la prima pagina per costo sarebbe falsa.
    Accettazione: `sort=cost&direction=desc` restituisce costi non
    crescenti su tutte le pagine; parità risolta da `model_id`;
    `sort=banana` → 422.

Verifica: `pnpm verify` verde 191/191 Vitest, audit:css pulito
(659 regole), `pnpm api:check` ok; sonda Chromium prima (0 pulsanti
ordinamento) / dopo (6 pulsanti, Costo 135x40, desc 1-2-4-3-5, asc
inverso, Richieste desc 3-1-2-4-5, `aria-sort=descending`, CSV con
prima riga = prima riga mostrata, overflow 0 a 375/320, errori 0);
regressione 72 combinazioni 0 problemi; screenshot docs 02
rigenerato. Push/PR sempre bloccati dal 403 dell'app GitHub; lavoro
locale su `ui/muse-revisione`.

Audit indipendente stessa sessione (8 rilievi, tutti corretti, commit
successivo): ranking slash (prefisso nome prima del contenimento
etichetta: `/u` propone Utilizzo, non Nuova conversazione); Trova
ignora gli apici del codice inline e evidenzia dentro `<code>` senza
apici spaiati; elenchi numerati conservano il numero iniziale
(`<ol start>`) e restano uniti con riga vuota tra le voci se la
numerazione prosegue; blocco codice `role=region` con fermata da
tastiera solo se scorre; tabella Utilizzo `min-width` scalata col
testo (Molto grande: 750px, niente trabocchi); palette e slash
scrollano la voce attiva solo da tastiera (niente lista che scorre
sotto il mouse); lettura ad alta voce riusa il parser blocchi
(recinzioni `~~~`/lunghe/senza chiusura non lette); provider senza
chiavi mostra «Nessuna chiave per questo provider.» invece di
intestazioni vuote. Verify 198/198, api:check ok, regressione 72
pulita, sonda probe-audit15.

### Sessione Muse 2026-12-23 03:35 — ricerca e filtri Provider

Pattern viste di gestione (Hermes) riscritto da zero, solo provider
già mostrati: barra sopra l'elenco con ricerca locale «Cerca
provider o chiavi» (parole senza accenti/maiuscole su nome,
adattatore, indirizzo, gruppo di quota, strategia, stato e chiavi —
etichetta, maschera, stato, causa; `Esc` svuota) e filtri rapidi
segmentati con conteggi veri: `Tutti`, `Da controllare` (provider o
chiave non operativi), `Budget a rischio` (chiave ≥90% del budget,
stessa soglia dell'avviso in riga), `Senza chiavi`; conteggio
`N di M provider` in `role="status"`, stato vuoto filtrato con
`Mostra tutti i provider` e focus restituito alla ricerca. Helper
puro `state/providerFilter.ts` + 8 test. Vista resta read-only:
nessuna azione su provider o chiavi. Design system allineato,
screenshot docs 04 rigenerato.

50. **Ricerca/filtri provider lato server (P1, con voci 5/36)**
    — quando l'elenco provider/chiavi arriva dal server (B3) e può
    superare una pagina, `GET /providers` deve accettare
    `q` (testo libero su nome/adattatore/endpoint/etichetta chiave,
    mai sulla chiave in chiaro né sulla maschera completa),
    `filter=all|attention|budget|no-keys` con le definizioni sopra
    dichiarate nel contratto (soglia budget come campo
    `budget_warning_ratio`, non costante UI) e restituire
    `total` + conteggi per filtro (`counts.attention` ecc.) calcolati
    su tutto l'insieme, non sulla pagina; valori non ammessi → 422
    con elenco ammessi. Ogni chiave con `state`, `state_note`
    (causa in italiano, mai segreti), `budget_usd`/`spent_usd` null
    espliciti se ignoti (mai 0 finto: 0 significa «nessun costo»).
    Accettazione: `filter=attention` restituisce solo provider con
    stato non operativo o chiave non operativa; `q=riserva` trova il
    provider per etichetta chiave; conteggi coerenti con `total` a
    `filter=all`; `filter=banana` → 422.

Verifica: `pnpm verify` verde 206/206 Vitest, audit:css pulito,
`pnpm api:check` ok; sonda Chromium prima (campo ricerca 0)
 / dopo (ricerca 360×40, «locale» → 1 provider, «riserva bloccata» →
stato vuoto, reset con focus alla ricerca, `Da controllare` → A+B
`aria-pressed=true`, `Budget a rischio` → A, overflow 0 a 375/320,
errori 0); regressione 72 combinazioni 0 problemi. Push/PR sempre
bloccati dal 403 dell'app GitHub; lavoro locale su
`ui/muse-revisione`.

Audit indipendente stessa sessione (8 rilievi, tutti corretti, commit
successivo): feedback esportazione mobile su riga propria (selettore
non più schiacciato, resta in riga con le icone); azioni messaggio a
capo con testo Molto grande; hash con query normalizzati
(`#/settings/stato?x=1` focalizza Stato, etichetta main corretta,
ultima vista salvata senza query, +2 test); Revisione del piano
conservata spegnendo la pianificazione; `body`/`#root` in `100dvh`
(niente zona vuota scorrevole mobile); compressione sidebar da altra
scheda recupera il focus; feedback identici ripetuti riannunciati
(nonce nelle live region Home/copia/export); anteprime azioni
messaggio troncate per grafemi con ellissi. Verify 208/208,
api:check ok, regressione 72 pulita, sonda probe-audit16.

### Sessione Muse 2026-12-23 03:50 — quota di costo per modello

Pattern costi a vista (Claw Code) riscritto da zero, solo righe già
mostrate: sotto ogni modello in Utilizzo barra neutra decorativa +
testo «N% del costo» (quota sul totale delle righe, helper puro
`state/usageInsights.ts` + 5 test: costi negativi/NaN a zero, mai
oltre 100%, formato italiano), riga di sintesi derivata con modello
più costoso e costo medio per richiesta (fino a 4 decimali: con due
sarebbe sempre «0,00 $»), null espliciti senza costi/richieste.
Forced-colors con colori di sistema; lilla non usato (resta a
focus/selezione). Design system allineato, screenshot docs 02
rigenerato.

51. **Quote e medie utilizzo lato server (P1, con voci 8/45/49)**
    — quando l'utilizzo arriva dal server (C2), `GET /usage/summary`
    deve dichiarare se le righe modello sono l'insieme completo del
    periodo (`complete: true`) o una pagina: la quota «N% del costo»
    è onesta solo sul totale completo, altrimenti la UI deve usare
    un campo server `cost_share` calcolato sull'intero periodo (o
    nascondere la quota). Servono inoltre `total_cost_usd`,
    `total_requests` coerenti con le righe (stesso fuso/confini,
    voce 45) e costi null espliciti per modelli senza prezzo noto
    (mai 0: 0 significa gratuito e falsa quota e media).
    Accettazione: somma delle quote = 100% ± arrotondamento a
    insieme completo; con paginazione `cost_share` presente o
    `complete: false` dichiarato; modello senza prezzo → costo null
    e quota assente, non 0%.

Verifica: `pnpm verify` verde 213/213 Vitest, audit:css pulito,
`pnpm api:check` ok; sonda Chromium prima (quote 0, sintesi assente)
/ dopo (5 quote 54,9/30,4/6,9/7,8/0%, sintesi «Modello più costoso:
Modello di esempio 1 (54,9% del costo) · Costo medio per richiesta:
0,0039 $», overflow 0 a 375/320, errori 0); regressione 72
combinazioni 0 problemi. Push/PR sempre bloccati dal 403 dell'app
GitHub; lavoro locale su `ui/muse-revisione`.

Audit indipendente stessa sessione (8 rilievi, tutti corretti, commit
successivo): Trova evidenziazione corretta dopo emoji/caratteri
astrali (mappa per unità UTF-16, +test); Annulla/Esc eliminazione
singola bozza restituisce focus a Elimina; direzione ordinamento
Utilizzo nel nome accessibile del pulsante (span sr-only morto
rimosso); filtro Provider attivo con contorno Highlight in
forced-colors; nonce live region residui (Invia ripetuto, copia
anteprima con token anche in errore, Esporta CSV ripetuto); riga
feedback export mobile nascosta davvero senza feedback; elenco
numerato da 0 conservato; corpo anteprima tab stop solo se scorre.
Verify 214/214, api:check ok, regressione 72 pulita, sonda
probe-audit17 (tabIndex anteprima non raggiunto dalla sonda:
pulsante non trovato nel thread esempio, codice speculare a CodePre).

### Sessione Muse 2026-12-23 04:00 — conversazioni fissate locali

Pattern cronologia (DeepSeek/Hermes) riscritto da zero, solo stato
locale vero: ogni conversazione in sidebar ha un pulsante 40×40
«Fissa … in cima all'elenco» (`aria-pressed`, annuncio
`role="status"`); le fissate compaiono in un gruppo «Fissate» sopra
i gruppi per data senza duplicare le voci, nell'ordine di fissaggio
(la più recente per prima). Id salvati su questo dispositivo
(`localStorage`, helper puro `state/pinnedConversations.ts` + 6 test:
valori manomessi scartati, id orfani ignorati), sincronizzazione tra
schede via evento `storage`, contorno Highlight in forced-colors.
Anche la palette Ctrl/Cmd+K mostra il gruppo «Fissate» in cima,
stesso ordine, senza duplicati.
Design system allineato, screenshot docs 01 rigenerato. Oggi le
conversazioni sono solo quelle di esempio: il meccanismo è pronto
per gli id reali.

52. **Conversazioni fissate lato server (P0/P1, con voci 4/26)**
    — per sincronizzare le fissate tra desktop/CLI serve in elenco
    conversazioni `pinned: boolean` + `pinned_at` (ordine di
    fissaggio stabile) e `PATCH /conversations/{id}` con
    `{pinned: true|false}` idempotente, oppure
    `POST/DELETE /conversations/{id}/pin`; risposta con la
    conversazione aggiornata (`pinned`, `pinned_at`, `version`).
    Errori: 404 conversazione inesistente, 409 se `version` non
    corrisponde (con valore corrente), 422 payload non valido.
    Le fissate restano nell'elenco anche archiviate? Dichiararlo:
    la UI le mostra in «Fissate» e non le duplica nei gruppi data,
    quindi l'elenco deve includerle una sola volta con flag.
    Accettazione: fissare da CLI → desktop mostra il gruppo
    «Fissate» allo stesso ordine; sfissare → la voce torna nel
    gruppo per data; doppia PATCH identica → stesso esito, nessun
    errore.

Verifica: `pnpm verify` verde 222/222 Vitest, audit:css pulito,
`pnpm api:check` ok; sonda Chromium prima (pulsanti fissa 0, gruppo
assente) / dopo (3 pulsanti 40×40, gruppo «Fissate» con la voce,
annuncio, persistenza a ricarica, sfissa rimuove il gruppo,
overflow 0 a 375/320, errori 0); regressione 72 combinazioni
0 problemi. Push/PR sempre bloccati dal 403 dell'app GitHub;
lavoro locale su `ui/muse-revisione`.

Audit indipendente stessa sessione (8 rilievi, tutti corretti, commit
successivo): allegati multipli non perdono il testo digitato durante
la lettura (bozza viva riletta) e dichiarano il troncamento nel
riepilogo (+test); fissa/sfissa restituisce il focus al pulsante;
Esc chiude Trova anche con anteprima rail non modale (salvo focus nel
pannello); Indietro Stato→Utilizzo porta il focus in cima; Trova
conta solo occorrenze evidenziabili (niente «1 di 1» a cavallo del
codice inline); tab stop aree scorrevoli aggiornato al cambio scala
testo (osservato anche il contenuto); ripristino focus palette/opener
con controllo di visibilità CSS e ripiego su main. Verify 223/223,
api:check ok, regressione 72 pulita, sonda probe-audit18.

## Aggiornamento Muse — 2026-12-23 04:35 (backup locale preferenze)

Pattern export/import (Claw Code, riscritto da zero, solo stato vero):
in Impostazioni > Stato, «Esporta preferenze» scarica un JSON
versionato (`app/kind/version/exportedAt`) con aspetto, id
conversazioni fissate e guida iniziale nascosta — mai bozze, storico
o chiavi; «Importa preferenze» valida struttura/tipo/versione e
taglia (max 64 KB) prima di applicare alcunché, valori ignoti
ripuliti dai parser esistenti, file invalido = nessuna modifica con
motivo dichiarato. Helper puro `state/prefsBackup.ts` + 5 test.
Importazione applica aspetto subito, aggiorna fissate (sidebar
avvisata nella stessa scheda) e guida, con feedback che dichiara
cosa è stato importato.

53. **Backup/sincronizzazione preferenze lato server (P1, con voci
    25/32/43/44/52)** — quando `/settings/ui` esisterà, serve anche
    export/import completo lato server per migrare tra dispositivi:
    `GET /settings/export` → documento versionato
    `{version, exported_at, ui: {...}, pinned_conversation_ids,
    onboarding}` con gli stessi nomi campo delle voci 32/43/44;
    `POST /settings/import` con lo stesso documento, validazione
    totale prima di applicare (niente import parziali silenziosi),
    risposta con le preferenze risultanti e l'elenco di ciò che è
    stato ignorato (id conversazioni inesistenti, campi ignoti).
    Errori: 413 documento troppo grande, 422 versione/struttura non
    supportata con campo responsabile, 409 se `version`/ETag non
    corrisponde. Mai chiavi, token, bozze o storico nel documento.
    Accettazione: export da desktop → import su CLI/profilo pulito →
    stesse preferenze e fissate; documento manomesso → 422 e nessuna
    modifica; id fissati orfani dichiarati in risposta, non fatali.

Verifica: `pnpm verify` verde 228/228 Vitest (223 + 5
nuovi), audit:css pulito, `pnpm api:check` ok; sonda Chromium
prima (0 pulsanti backup) / dopo (export 164×40, download
`myagent-preferenze-2026-12-23.json` con contenuto atteso, import
invalido senza modifiche, import valido applica
aspetto/fissate/guida, overflow 0 a 375/320, errori 0); regressione
72 combinazioni 0 problemi; screenshot docs 02 rigenerato.
Push/PR sempre bloccati dal 403 dell'app GitHub; lavoro locale su
`ui/muse-revisione`.

## Aggiornamento Muse — 2026-12-23 04:50 (feedback risposte locale)

Pattern azioni sotto le risposte (DeepSeek, riscritto da zero, solo
stato vero): pulsanti `Utile` / `Non utile` 40px sotto ogni risposta
con `aria-pressed`, voto salvato solo su questo dispositivo
(localStorage, helper puro `state/responseFeedback.ts` + 4 test,
sync tra schede, tetto 200 voci), ricliccare rimuove, l'opposto
sostituisce; l'annuncio dichiara «Salvato su questo dispositivo»,
nessun invio finto finché manca l'endpoint. Forced-colors con
contorno Highlight, design system allineato, screenshot docs 03
rigenerato.

54. **Feedback sulle risposte lato server (P1, con voci 41/48)** —
    per sincronizzare il voto e usarlo per migliorare il modello
    serve `PUT /conversations/{id}/messages/{message_id}/feedback`
    con `{rating: "utile" | "non-utile" | null, version}` (`null` =
    rimozione, idempotente) e il campo `feedback` (stessi valori o
    `null` esplicito) nei messaggi dell'elenco, così desktop/CLI
    mostrano lo stesso stato. Errori: 404 conversazione/messaggio
    inesistente, 409 se `version` non corrisponde (con valore
    corrente), 422 rating non ammesso o messaggio non assistente.
    Dichiarare se il feedback entra in telemetria/aggregati e con
    quale ritenzione: la UI deve poterlo scrivere all'utente.
    Accettazione: voto da desktop → CLI lo mostra premuto;
    rimozione → `null` ovunque; doppia PUT identica → stesso esito;
    voto su messaggio utente → 422 senza modifiche.

Verifica: `pnpm verify` verde 233/233 Vitest (228 + 5 nuovi),
audit:css pulito, `pnpm api:check` ok; sonda Chromium prima
(0 pulsanti) / dopo (5 pulsanti 43×40, voto/sostituzione/
persistenza a ricarica/rimozione, annuncio dichiarato, overflow 0
a 375/320, errori 0); regressione 72 combinazioni 0 problemi.
Push/PR sempre bloccati dal 403 dell'app GitHub; lavoro locale su
`ui/muse-revisione`.

Audit indipendente stessa sessione (8 rilievi, tutti corretti, commit
successivo): import backup avvisa la sidebar con il nuovo valore
(prima `newValue` assente azzerava le fissate in vista e rischiava
di perderle al prossimo pin), applica sidebar/riapertura come i
toggle e dichiara le fissate orfane; export backup dallo stato
corrente e download appeso al DOM con revoca ritardata; marcatore
esempio in stampa anche per Provider/Utilizzo e mark Trova neutri
sul foglio; nonce live region avvisi composer e feedback doctor;
Esc ricerca Provider rispetta IME; conteggi filtri Provider sulla
ricerca e stato vuoto onesto; CSV neutralizza formule anche con
spazi iniziali (+test). Verify 233/233, api:check ok, regressione
72 pulita, sonda probe-audit20.

## Aggiornamento Muse — 2026-12-23 05:00 (tabelle nelle risposte)

Pattern risposte Hermes/DeepSeek (riscritto da zero): le tabelle
Markdown nelle risposte sono ora tabelle vere invece di testo con
barre verticali. Parser `state/messageBlocks.ts` (+5 test):
intestazione con barre + separatore coerente (allineamenti
sinistra/centro/destra), max 12 colonne, `\|` nella cella, righe
irregolari con celle mancanti vuote ed eccesso scartato, riga senza
barre = una cella (streaming parziale), frase con `|` senza
separatore resta testo. Rendering con `th scope="col"`, contenitore
scorrevole focusabile solo se scorre (come Utilizzo/codice),
forced-colors e stampa a righe intere; `Trova` e lettura vocale
includono le celle senza barre/separatore. Fixture esempio con
tabella periodi, design system allineato, screenshot docs 03
rigenerato.

55. **Tabelle tipizzate nello streaming (P1, con voce 48)** — se il
    backend emette blocchi tipizzati, la tabella deve arrivare come
    `{type: "table", header: string[], alignments:
    ("left"|"center"|"right"|null)[], rows: string[][]}` con
    `alignments.length === header.length` e ogni riga già della
    stessa lunghezza (celle mancanti = `""` esplicito, mai righe
    corte): la UI non deve indovinare colonne dai delta di testo.
    Durante lo streaming dichiarare `partial: true` finché l'ultima
    riga non è chiusa, così la UI non sposta il layout a ogni delta;
    a `run.finished` il blocco finale è la fonte di verità e
    sostituisce i parziali. Celle solo testo inline (codice inline
    ammesso), niente HTML. Errori/validazione: tabella con più di
    12 colonne o allineamenti incoerenti → il backend la degrada a
    blocco testo dichiarato, non la tronca in silenzio.
    Accettazione: tabella in streaming → stesse colonne da primo
    delta a fine run; riga corta → cella vuota visibile; 13 colonne
    → blocco testo con motivo nel log contratto.

Verifica: `pnpm verify` verde 238/238 Vitest (233 + 5 nuovi),
audit:css pulito, `pnpm api:check` ok; sonda Chromium prima
(0 tabelle) / dopo (1 tabella, intestazioni con scope, allineamento
destro sui giorni corretto dopo fix di specificità CSS trovato dalla
sonda, overflow 0 a 375/320, errori 0); regressione 72 combinazioni
0 problemi. Push/PR sempre bloccati dal 403 dell'app GitHub; lavoro
locale su `ui/muse-revisione`.

Audit indipendente stessa sessione (8 rilievi, tutti corretti, commit
successivo): preferenze Aspetto con storage non scrivibile non si
annullano più a vicenda (base = stato di sessione, nota onesta);
annuncio limite 4.000 caratteri anche nel composer conversazione
(role=status); live region feedback export presente nell'albero di
accessibilità anche su mobile (sr-only, non display:none); Trova
include l'accento decomposto nel mark (+test); marker prompt attivo
ricalcolato a resize/apertura pannelli; stampa tabella Utilizzo
senza min-width (Costo non tagliato a testo molto grande);
troncamenti anteprima per grafemi Intl.Segmenter (emoji/ZWJ/bandiere
intatte, +2 test); copy Scorciatoie Esc anteprima qualificata.
Correzioni collaterali verificate nella stessa sessione: etichetta
palette senza conversazioni quando gli esempi sono spenti, hash vuoto
non cancella l'ultima vista salvata, «Conversazioni» riapre l'ultimo
thread visitato, import backup applica tutti i campi, allegati
Latin-1/UTF-16 senza BOM rifiutati con motivo codifica (decodifica
rigorosa, +test), storico prompt senza spazi ai bordi. Verify
242/242, api:check ok, regressione 72 pulita, sonda probe-audit21.

## Aggiornamento Muse — 2026-12-23 05:25 (link sicuri nelle risposte)

Pattern fonti DeepSeek/Hermes (riscritto da zero): i link nelle
risposte sono ora cliccabili invece di testo con sintassi Markdown.
Parser inline `parseInlineSegments` in `state/messageBlocks.ts`
(+5 test): link `[etichetta](url)` e URL nudi solo http/https con
host, niente credenziali incorporate, immagini o altri schemi
(javascript:, data:, file:, relativi restano testo letterale);
dentro il codice inline nessun link; punteggiatura di frase e
parentesi non bilanciate fuori dagli URL nudi. Rendering:
`target="_blank" rel="noopener noreferrer"` (nella webview la
navigazione in posto porterebbe via l'app), sottolineato senza
lilla, dominio attenuato accanto all'etichetta, avviso sr-only
«si apre in una nuova scheda», area cliccabile >=40px con padding
compensato, in stampa URL completo dopo l'etichetta. `Trova` conta
etichetta+dominio visibili, non l'URL nascosto; lettura vocale
annuncia «etichetta (link a dominio)» / «link a dominio». Fixture
esempio con fonte dimostrativa, design system allineato, screenshot
docs 03 rigenerato.

56. **Fonti tipizzate dalla ricerca web (P1, con voci 5-6 del file
    riferimenti)** — quando la ricerca è attiva, le fonti devono
    arrivare come eventi/blocchi tipizzati, non solo link nel testo:
    `{type: "source", id, title, url, domain, published_at,
    snippet}` con `id` stabile per le citazioni inline
    `[[fonte:id]]` o campo `citations: [{source_id, start, end}]`
    sul messaggio; URL solo http/https già validato lato backend,
    niente credenziali incorporate, `published_at` null esplicito
    se ignoto. La UI mostra scheda fonte numerata + dominio/data e
    cita inline senza indovinare dagli URL nel testo; un link nel
    testo senza fonte corrispondente resta un link normale.
    Errori: fonte con URL non http/https → degradata a testo
    dichiarato nel log contratto, mai resa cliccabile.
    Accettazione: ricerca con 3 fonti → 3 schede numerate in ordine
    di prima citazione, citazione inline porta alla scheda, fonte
    senza data mostra «data non indicata», URL javascript: mai
    cliccabile.

Verifica: `pnpm verify` verde 247/247 Vitest (242 + 5 nuovi),
audit:css pulito, `pnpm api:check` ok; sonda Chromium prima
(0 link) / dopo (1 link con dominio visibile, target/rel corretti,
Trova etichetta 1 di 1 e dominio 1 di 1, overflow 0 a 375/320,
errori 0); regressione 72 combinazioni 0 problemi (target link
>=40px dopo padding compensato). Push/PR sempre bloccati dal 403
dell'app GitHub; lavoro locale su `ui/muse-revisione`.

Audit indipendente stessa sessione (8 rilievi, tutti corretti, commit
successivo): Esc in Trova non ruba il focus dal composer/thread
(restituito a Cerca solo se stava nella barra); Successivo con un
solo risultato ri-scrolla (nonce); live region separate per
copia/voce/voto (il voto durante la lettura non scade più
inascoltato, nonce anche per la voce); «Conversazioni» senza esempi
non punta a un thread di esempio; drop di testo nei composer Home e
chat non più annullato (intercettati solo i file); ricerca Provider
indicizza testo visibile (priorità/peso/spesa con virgola e punto/
avviso budget, frase contigua prima delle parole, +test); stampa
Utilizzo con intestazioni di colonna (pulsanti sort come etichette,
freccia nascosta); stampa conversazione a larghezza stretta con
titolo/metadati ripristinati dal riquadro sr-only. Verify 248/248,
api:check ok, regressione 72 pulita, sonda probe-audit22.

## Aggiornamento Muse — 2026-12-23 05:40 (citazioni e separatori nelle risposte)

Pattern risposte Hermes/DeepSeek (riscritto da zero): citazioni
Markdown `>` e separatori `---`/`***`/`___` nelle risposte non sono
più testo letterale con marcatori. Parser blocchi
`state/messageBlocks.ts` (+4 test): citazione con paragrafi separati
da riga `>` vuota, livelli annidati `>>` appiattiti in una citazione
sola (sottoinsieme dichiarato: dentro solo paragrafi, elenchi/titoli
citati restano testo), niente continuazione pigra (riga senza `>`
chiude la citazione), citazione vuota in streaming senza blocco;
separatore riconosciuto prima degli elenchi (`- - -` non è una
voce), due trattini o marcatori misti restano testo; citazione e
separatore chiudono anche una tabella in corso. Rendering:
`<blockquote>` con barra laterale neutra (niente lilla fuori da
focus/selezione) e stesso contrasto del messaggio, `<hr>` neutro,
forced-colors con bordo di sistema. `Trova` conta il testo citato
senza marcatori; lettura vocale annuncia «citazione: …» e salta il
separatore. Fixture esempio con separatore + citazione marcata,
design system allineato, screenshot docs 03 rigenerato.

57. **Blocchi citazione/separatore tipizzati nello streaming (P1,
    con voci 48/55)** — se il backend emette blocchi tipizzati,
    includere `{type: "quote", paragraphs: [string]}` e
    `{type: "rule"}` accanto a paragrafi/tabelle/fonti, con
    `partial: true` finché la citazione è aperta in streaming
    (paragrafo finale incompleto dichiarato, non indovinato dalla
    UI); citazioni annidate o con blocchi interni (elenchi, codice)
    vanno dichiarate nel contratto (`blocks` ricorsivi) oppure
    appiattite dal backend con flag `flattened: true`, mai perse in
    silenzio. Attribuzione fonte opzionale
    `attribution: {label, source_id}` collegata alle fonti della
    voce 56, null esplicito se ignota. Errori: paragrafi vuoti o
    separatore con payload → blocco degradato a testo dichiarato
    nel log contratto. Accettazione: streaming con citazione
    aperta → barra visibile e testo parziale marcato, chiusura →
    paragrafi stabili senza salto di layout, `Trova`/voce contano
    solo il testo citato, separatore mai letto ad alta voce.

Verifica: `pnpm verify` verde 252/252 Vitest (248 + 4 nuovi),
audit:css pulito, `pnpm api:check` ok; sonda Chromium prima
(0 citazioni, 0 separatori) / dopo (1 citazione con 2 righe,
1 separatore, Trova in citazione 1 di 1, overflow 0 a 375/320,
errori 0); regressione 72 combinazioni 0 problemi. Push/PR sempre
bloccati dal 403 dell'app GitHub; lavoro locale su
`ui/muse-revisione`.

Audit indipendente stessa sessione (8 rilievi + 2 minori, tutti
corretti, commit successivo): allegati multipli con cambio
conversazione durante la lettura non si sovrascrivono più (base =
ultimo inserimento della sequenza, riepilogo dichiara la bozza
precedente, ref bozza aggiornati in sincrono); chiavi bozza ignote
sotto `myagent.bozza.` non contate/cancellate senza comparire
nell'elenco (solo forme note Home/conversazione.<id>); Home
esplicita da hash cancellato a mano scrive `#/` e si salva come
ultima vista; marker timeline attivo non sparisce al cambio thread
(observer con marker correnti); barra di stato live senza lettura
server dichiara conteggio non disponibile invece di «0
conversazioni»; Doctor coerente con Aspetto se lo storage non è
scrivibile (avviso, niente «Salvate»); link Markdown con parentesi
bilanciate nell'URL riconosciuti (disambiguazioni); `aria-current`
sidebar solo sulla pagina esatta (sezione evidenziata con classe,
su Stato il link Impostazioni non è più «pagina corrente»); storico
prompt senza surrogati spezzati al limite; slash palette solo con
focus nel composer. Verify 254/254, api:check ok, regressione 72
pulita, sonda probe-audit23.

## Aggiornamento Muse — 2026-12-23 06:12 (enfasi inline nelle risposte)

Pattern risposte Hermes/DeepSeek (riscritto da zero): enfasi Markdown
inline nelle risposte non è più testo letterale con marcatori.
`parseInlineSegments` in `state/messageBlocks.ts` (+8 test, +1 voce)
riconosce `**grassetto**`/`__grassetto__`, `*corsivo*`/`_corsivo_`,
`~~barrato~~`, annidati (`**grassetto con *corsivo***`, tripla
`***entrambi***`), link dentro enfasi ed enfasi nell'etichetta link
(segmenti ricorsivi con `children`, `text` del link = etichetta
visibile). Regole prudenti dichiarate: marcatori non chiusi o vuoti
restano testo letterale (streaming parziale senza salto: alla
chiusura l'enfasi compare), niente enfasi dentro parole con trattino
basso (snake_case intatto), asterischi di moltiplicazione intatti
(«2 * 3 * 4», 2*3), niente enfasi dentro il codice inline (codice
dentro enfasi sì), marcatori sfuggiti `\*` letterali, profondità
massima 4 e lunghezza massima 4.000 caratteri, niente enfasi a
cavallo di riga vuota. Limiti dichiarati: enfasi dello stesso tipo
annidata (`*a *b* c*`) chiude alla prima chiusura valida; sequenze
di 4+ marcatori restano testo. Rendering `<strong>`/`<em>`/`<s>`
reali (grassetto a pieno contrasto, niente lilla fuori da
focus/selezione) in paragrafi, titoli, elenchi, citazioni e celle
tabella. `Trova` conta/evidenzia solo le foglie visibili (ricerca
`**stato` nessun risultato, testo in grassetto evidenziato dentro
`<strong>`; etichetta e dominio link contati a parte, come
l'evidenziazione); lettura vocale dai segmenti del parser, senza
marcatori riconosciuti e con i non chiusi letterali come a schermo;
palette hint/ricerca sul testo visibile. Fixture esempio con
grassetto/corsivo/barrato marcati, screenshot docs 03 rigenerato.

58. **Enfasi tipizzata nello streaming (P1, con voci 48/55-57)** —
    se il backend emette segmenti inline tipizzati, includere
    `{type: "strong"|"emphasis"|"strike", children: [segmenti]}`
    ricorsivi accanto a testo/codice/link, con lo stesso
    sottoinsieme prudente dichiarato dalla UI (snake_case e
    moltiplicazioni mai enfasi, niente enfasi nel codice inline).
    Marcatori non chiusi in streaming parziale: il delta deve
    dichiarare `partial: true` sul segmento aperto oppure
    trattenere il marcatore finché non chiude; mai emettere un
    `strong` che poi si richiude su testo diverso senza evento di
    correzione versionato (voce 48). Il testo Markdown finale resta
    fonte di verità: a `run.finished` i segmenti devono coincidere
    col parsing del testo completo o il messaggio va rimandato
    intero. Errori: enfasi vuota, annidamento oltre profondità
    dichiarata o marcatore a cavallo di paragrafo → segmento
    degradato a testo dichiarato nel log contratto. Accettazione:
    streaming di «**stato *vuoto***» → marcatori letterali o
    segmento parziale dichiarato finché aperto, alla chiusura
    grassetto con corsivo annidato senza salto di layout;
    `Trova`/voce/palette contano solo «stato vuoto», mai i
    marcatori; `file_name.py` e «2 * 3» restano testo in ogni
    client.

Verifica: `pnpm verify` verde 263/263 Vitest (254 + 9 nuovi),
audit:css pulito, `pnpm api:check` ok; sonda Chromium prima
(0 strong/em/s, marcatori letterali, Trova `**stato` 1 di 1) / dopo
(strong «stato vuoto», em «nessuna riga», s «una tabella di zeri»,
Trova «stato vuoto» con mark dentro `<strong>`, `**stato` nessun
risultato, overflow 0 a 375/320, errori 0); regressione 72
combinazioni 0 problemi. Push/PR sempre bloccati dal 403 dell'app
GitHub; lavoro locale su `ui/muse-revisione`.

## Aggiornamento Muse — 2026-12-23 06:35 (liste di controllo nelle risposte)

Pattern risposte Hermes/DeepSeek (riscritto da zero): le liste di
controllo Markdown `- [ ] voce` / `- [x] voce` nelle risposte sono
rese con casella disegnata di sola lettura (niente controllo
cliccabile finto: la UI non può cambiare lo stato senza backend),
stato sr-only «Completata:»/«Da fare:», voce completata attenuata
ma leggibile, forced-colors con bordo di sistema. Parser:
`ListItem {text, checked}` in `state/messageBlocks.ts` (+2 test,
1 parser + 1 voce); solo elenchi puntati, serve testo dopo la
casella (`- [ ]` da solo e `- [y]` restano testo, numerate
`- [x]` letterali), continuazioni rientrate e liste loose
invariate, voci normali miste con `checked: null`. `Trova`
conta/evidenzia solo il testo della voce (ricerca `[x]` nessun
risultato); lettura vocale annuncia «completata: …» / «da fare:
…»; testo visibile per palette senza marcatori. Fixture esempio
con una voce completata e una da fare marcate; screenshot docs 03
rigenerato senza variazioni (checklist fuori viewport).

59. **Liste di controllo tipizzate e mutabili (P1, con voci
    48/55-58)** — se il backend emette blocchi tipizzati, la voce
    di elenco deve portare `checked: true|false|null` (null =
    voce normale) con id stabile della voce; il Markdown finale
    resta fonte di verità a `run.finished`. Per rendere la
    casella cliccabile serve un endpoint, altrimenti resta sola
    lettura dichiarata: `PATCH /conversations/{id}/messages/{message_id}/checklist/{item_id}`
    con `{checked, version}` idempotente, risposta con voce
    aggiornata e nuova `version`; errori 404 voce/messaggio
    inesistente, 409 versione stantia (restituire stato
    corrente), 422 voce non di controllo, 403 se il messaggio
    non è dell'utente. Evento streaming `checklist.updated`
    (message_id, item_id, checked, version, actor) per gli
    altri client. Accettazione: clic su casella → stato
    persistito e visibile dopo ricarica e su secondo client;
    doppio clic/riprova con stessa version non inverte due
    volte; conflitto 409 mostra lo stato corrente senza perdere
    il testo della voce; senza endpoint la UI non mostra
    caselle interattive.

Verifica: `pnpm verify` verde, audit:css pulito, `pnpm api:check`
ok; sonda Chromium prima (0 voci task) / dopo (2 voci, 1
completata 1 da fare, marcatori assenti, Trova voce 1 di 1 e
`[x]` nessun risultato, overflow 0 a 375/320, errori 0);
regressione 72 combinazioni 0 problemi. Push/PR sempre bloccati
dal 403 dell'app GitHub; lavoro locale su `ui/muse-revisione`.

## Aggiornamento Muse — 2026-12-23 07:00 (elenchi annidati nelle risposte)

Pattern risposte Hermes/DeepSeek (riscritto da zero): gli elenchi
annidati Markdown nelle risposte (rientro di almeno 2 spazi)
sono resi come veri sotto-elenchi dentro la voce padre, fino a
tre livelli; oltre il terzo la riga resta continuazione testuale
dichiarata. Sotto-elenchi puntati, numerati (con `start`) e di
controllo misti; tipo diverso allo stesso rientro = elenco nuovo;
rientri a un livello superiore chiudono i sotto-elenchi senza
essere ingoiati come continuazione (bug trovato dal nuovo test);
liste loose e continuazioni rientrate invariate. Parser
`ListItem.children?: ListBlock[]` in `state/messageBlocks.ts`
(+1 test parser, +1 voce); rendering ricorsivo in
`ConversationView` (sotto-voci nel DOM della voce padre: ordine
di lettura, screen reader e conteggio/evidenziazione `Trova`
coerenti), testo visibile palette e lettura vocale ricorsivi
(voce padre poi sotto-voci con il loro stato). Fixture esempio
con dettaglio annidato e sotto-attività marcati; screenshot
docs 03 rigenerato.

60. **Elenchi annidati tipizzati nello streaming (P1, con voci
    48/55-59)** — se il backend emette blocchi tipizzati, la
    voce di elenco deve portare `children: ListBlock[]` (stessa
    forma ricorsiva: `ordered`, `start` opzionale, voci con
    `checked` e id stabile) con profondità massima dichiarata
    nelle capabilities (la UI rende 3 livelli: oltre degrada a
    continuazione testuale, mai a perdita di testo); il
    Markdown finale resta fonte di verità a `run.finished`.
    In streaming parziale una sotto-voce appena iniziata deve
    arrivare come voce del sotto-elenco corretto, non come
    voce sorella da riclassificare: eventi con `parent_item_id`
    stabile. Errori: profondità oltre il massimo → blocco
    degradato dichiarato (`partial: true`, motivo), id padre
    ignoto → 422 nel contratto, mai annidamento inventato in
    UI. Accettazione: risposta con 3 livelli puntati/numerati/
    controllo rende la stessa gerarchia a schermo, in `Trova`
    e nella lettura vocale; 4° livello visibile come testo
    senza perdere contenuto; ricarica identica.

Verifica: `pnpm verify` verde 269/269 Vitest, audit:css
pulito (731 regole), `pnpm api:check` ok; sonda Chromium prima
(0 elenchi annidati, sotto-voci appiattite) / dopo (1 elenco
annidato dentro la voce padre, rientro 46px, sotto-attività di
controllo, Trova sotto-voce 1 di 1, overflow 0 a 375/320,
errori 0); regressione 72 combinazioni 0 problemi. Push/PR
sempre bloccati dal 403 dell'app GitHub; lavoro locale su
`ui/muse-revisione`.

## Aggiornamento Muse — 2026-12-23 07:25 (scarica blocco di codice)

Pattern azioni sulle risposte Hermes/DeepSeek (riscritto da zero):
ogni blocco di codice recintato ha ora «Scarica» accanto a «Copia
codice»: il file nasce sul dispositivo dal solo testo mostrato
(Blob locale, nessun invio), con nome `codice.<estensione>` dove
l'estensione viene dal linguaggio dichiarato solo se noto
(ts→ts, python→py, c++→cpp, bash→sh…); linguaggio assente, ignoto
o ostile diventa `.txt`, così un'etichetta inventata non sceglie
estensioni eseguibili né percorsi. Helper puro
`state/codeDownload.ts` (+3 test), contenuto esatto con a-capo
finale, feedback transitorio «File scaricato.» /
«Scaricamento non riuscito.» nella live region esistente,
intestazione blocco a capo su schermi stretti, feedback fuori
dalla stampa.

61. **Artefatti codice tipizzati nello streaming (P1, con voci
    35/48)** — quando il backend emette un blocco di codice che
    corrisponde a un file reale del workspace, deve dichiararlo:
    `artifact: {kind: "code", path_relativo, language,
    sha256, bytes, truncated: bool}` accanto al testo, così la
    UI può offrire Scarica/Anteprima sul file vero invece che
    sul solo testo mostrato; se il blocco è solo illustrativo,
    `artifact: null` esplicito. Mai percorsi assoluti né `..`:
    path relativo al workspace validato lato server. Errori:
    file cambiato dopo l'emissione → 409 con sha corrente (la
    UI avvisa e offre il testo del messaggio), file rimosso →
    410, troppo grande → 413 con `bytes`. Accettazione: blocco
    con artifact scarica il file con nome/estensione reali e
    hash verificabile; blocco senza artifact scarica
    `codice.<ext>` dal testo; nessuna estensione scelta da
    etichette non verificate.

Verifica: `pnpm verify` verde 273/273 Vitest, audit:css pulito,
`pnpm api:check` ok; sonda Chromium prima (1 blocco, 0 pulsanti
Scarica) / dopo (1 pulsante 61x40, download `codice.ts` con
contenuto esatto, feedback «File scaricato.», overflow 0 a
1280/375/320, errori 0); regressione 72 combinazioni 0 problemi.
Push/PR sempre bloccati dal 403 dell'app GitHub; lavoro locale su
`ui/muse-revisione`.

## Muse 2026-12-23 ~07:40 — immagini nelle risposte su clic

Pattern Hermes/DeepSeek riscritto da zero: `![descrizione](url)`
solo http/https verificati (come i link: niente credenziali,
data:/file:/relativi restano testo letterale) reso come segnaposto
con descrizione (alt vuoto → «Immagine senza descrizione
dichiarata») e dominio visibile; pulsante `Mostra immagine` /
`Nascondi immagine` 40px `aria-expanded`, la rete verso l'host
terzo parte solo al clic e senza referrer (`referrerPolicy=
no-referrer`), caricamento annunciato, errore dichiarato con
`Riprova` e `Apri originale`, Nascondi smonta l'`<img>`.
Trova conta/evidenzia descrizione+dominio, voce annuncia
«immagine: alt (da host)», stampa descrizione+dominio (immagine
solo se già mostrata), forced-colors bordo CanvasText, fixture
esempio marcata, design system allineato, screenshot docs 03
rigenerato.

62. **Immagini tipizzate e proxy sicuro (P1, con voci 35/56)** —
    quando il backend emette un'immagine, deve dichiararla:
    `image: {alt, src, width?, height?, bytes?, mime?,
    origin: "workspace"|"remote"|"generated"}` accanto al
    testo; per `remote` la UI non deve contattare l'host terzo
    nemmeno su clic senza consenso dichiarato: serve
    `GET /conversations/{id}/messages/{mid}/images/{iid}` che
    scarica lato server con timeout/dimensione massima,
    verifica `Content-Type` immagine reale (niente SVG con
    script: rifiutare o sanitizzare e dichiararlo), segue
    redirect solo http/https senza credenziali e restituisce
    bytes con `Cache-Control` privato; errori: 404 rimossa,
    410 scaduta, 413 oltre limite con `bytes`, 415 tipo non
    immagine, 502 host irraggiungibile riprovabile. Per
    `workspace`/`generated`: path relativo validato come voce
    61, mai assoluti/`..`. Accettazione: segnaposto con
    alt/dominio o origine, nessuna richiesta a host terzi
    prima del clic e nessuna in assoluto con proxy attivo,
    dimensioni dichiarate o segnaposto stabile senza salti,
    errore con causa e riprova.

Verifica: `pnpm verify` verde 278/278 Vitest, audit:css pulito
(745 regole), `pnpm api:check` ok; sonda Chromium prima (0
segnaposti) / dopo (1 segnaposto 130x40, 0 richieste immagine
prima del clic, clic → img caricata da sonda locale con alt,
focus sul pulsante, Nascondi smonta, overflow 0 a 1280/375/320,
errori 0); regressione 72 combinazioni 0 problemi.
Push/PR sempre bloccati dal 403 dell'app GitHub; lavoro locale su
`ui/muse-revisione`.

## Muse 2026-12-23 ~08:00 — movimento ridotto in Aspetto

Pattern personalizzazione ClawUI riscritto da zero: in
Impostazioni > Aspetto, **Movimento** «Come il sistema» /
«Ridotto». Ridotto applica `data-motion="ridotto"` sulla radice:
stesso effetto di `prefers-reduced-motion` su animazioni,
transizioni, `scroll-behavior` e token `--motion-fast`, più gli
scorrimenti morbidi in JS (pillola Ultimo messaggio, salto
timeline) tramite `reducedMotionActive()`. Non esiste un'opzione
che riattivi le animazioni contro la preferenza del sistema:
valori salvati sconosciuti ricadono su «sistema». Persistenza su
dispositivo in `myagent.aspetto` (quindi anche nel backup locale
preferenze), riepilogo e ripristino in Stato allineati, design
system aggiornato.

63. **Campo motion in /settings/ui (P2, con voci 32/43/44)** —
    quando le preferenze aspetto saranno sincronizzate, includere
    `motion: "sistema"|"ridotto"` in GET/PATCH `/settings/ui`
    con default `sistema`, PATCH parziale che non azzera gli
    altri campi, 422 per valori fuori enum (mai un valore che
    forzi le animazioni contro il sistema: l'enum non deve
    prevederlo), ETag/409 come le altre voci. Accettazione:
    scelta Ridotto su un dispositivo ritrovata su un altro dopo
    login, valore ignoto dal server trattato dalla UI come
    `sistema` senza errori, backup/import locale invariato.

Verifica: sonda Chromium prima (nessun controllo Movimento) /
dopo (pulsante Ridotto 62x40, `data-motion=ridotto`, transizione
calcolata ~0, persistenza dopo ricarica, overflow 0 a 1280/375,
errori 0). Push/PR sempre bloccati dal 403 dell'app GitHub;
lavoro locale su `ui/muse-revisione`.

## Muse 2026-12-23 ~08:30 — contrasto elevato in Aspetto

Pattern personalizzazione ClawUI riscritto da zero: in
Impostazioni > Aspetto, **Contrasto** «Come il sistema» /
«Elevato». Elevato applica `data-contrast="elevato"` sulla
radice: testo secondario (`--text-2`/`--muted`/`--faint`) e
bordi (`--border*`, `--control-border`) più marcati della
preferenza di sistema `prefers-contrast: more`, anche se il
sistema non la dichiara; superfici e accento invariati. Non
esiste un'opzione che riduca il contrasto sotto la scelta del
sistema: valori salvati sconosciuti ricadono su «sistema».
Persistenza su dispositivo in `myagent.aspetto` (quindi anche
nel backup locale preferenze), riepilogo e ripristino in Stato
allineati, design system aggiornato. In stampa Elevato usa
valori foglio più scuri (mai i token chiari su bianco).

64. **Campo contrast in /settings/ui (P2, con voci 32/43/44/63)** —
    quando le preferenze aspetto saranno sincronizzate, includere
    `contrast: "sistema"|"elevato"` in GET/PATCH `/settings/ui`
    con default `sistema`, PATCH parziale che non azzera gli
    altri campi, 422 per valori fuori enum (mai un valore che
    riduca il contrasto sotto la preferenza del sistema: l'enum
    non deve prevederlo), ETag/409 come le altre voci.
    Accettazione: scelta Elevato su un dispositivo ritrovata su
    un altro dopo login, valore ignoto dal server trattato dalla
    UI come `sistema` senza errori, backup/import locale
    invariato.

65. **Titolo conversazione modificabile lato server (P0/P1, con
    voci 4/26/52)** — la UI ora rinomina in locale (pulsante
    Rinomina in intestazione chat, titolo salvato su dispositivo
    e applicato a sidebar/palette/titolo documento/export/backup
    preferenze, con Ripristina titolo originale). Per la
    sincronizzazione serve `PATCH /conversations/{id}` con
    `{ "title": string }`: titolo normalizzato dal server
    (spazi compattati, niente caratteri di controllo, max 80
    punti di codice), risposta con la conversazione aggiornata
    (`id`, `title`, `title_source: "auto"|"user"`,
    `updated_at`, `version`), `title: null` per tornare al
    titolo automatico rigenerato. Errori: 404 conversazione
    assente, 422 titolo vuoto/troppo lungo con limite dichiarato
    nel messaggio, 409 se `If-Match`/`version` non combacia
    (restituire il titolo corrente). Il titolo automatico non
    deve mai sovrascrivere un titolo `user` a fine run.
    Accettazione: rinomina da desktop visibile in CLI/elenco
    senza ricaricare tutto (evento o `updated_at` coerente),
    ripristino torna al titolo automatico, rinomina concorrente
    da due client produce 409 leggibile e non perdita silenziosa.

66. **Conteggi conversazione lato server (P1, con voci 24/31)** —
    la UI ora mostra in intestazione chat un riepilogo vero dei
    soli messaggi caricati («N messaggi caricati · circa M
    parole · K azioni», parole dal testo visibile). Con la
    paginazione serve il totale dal backend, altrimenti il
    numero mente: `GET /conversations/{id}` (e la risposta
    dell'elenco messaggi paginato) con `message_count`,
    `action_count` e `has_more`/cursore coerenti con la pagina
    restituita, aggiornati a fine run e dopo compattazione
    (conteggio pre/post dichiarato, mai silenzioso). Errori:
    404 conversazione assente; conteggi assenti = campo
    omesso/null esplicito, la UI dichiara «caricati» e non
    inventa il totale. Accettazione: thread paginato mostra
    totale server distinto dai caricati, compattazione
    aggiorna i conteggi con evento o `updated_at` coerente,
    export dichiara gli stessi numeri.

Verifica: `pnpm verify` verde 299/299 Vitest, audit:css pulito, `pnpm api:check` ok; sonda
Chromium prima (nessuna riga meta) / dopo («10 messaggi
caricati · circa 304 parole · 2 azioni · esempio» a 1280,
overflow 0 a 1280/375/320, errori 0); regressione 72
combinazioni pulita. Push/PR sempre bloccati dal 403 dell'app
GitHub; lavoro locale su `ui/muse-revisione`.

## Ultime modifiche a questo file

- 2026-12-23 09:30 — Muse: fix audit indipendente (import backup con conferma data/conteggi e annullamento, sequenze allegato concorrenti accodate, marcatore esempio palette anche filtrando a un gruppo, slash palette pointerdown per touch, clear() storage da altra scheda gestito ovunque senza resurrezione cache, stato Doctor dall'esito reale import, radiogroup ignora modificatori/IME, picker allegati senza accept così README/LICENSE/Makefile/Dockerfile selezionabili).

- 2026-12-23 09:00 — Muse: riepilogo vero in intestazione chat (messaggi caricati, circa parole dal testo visibile, azioni, marcatore esempio; helper puro testato, fuori dalla stampa); dritta lead 66 (conteggi conversazione lato server message_count/action_count coerenti con paginazione e compattazione).
- 2026-12-23 08:55 — Muse: fix audit indipendente (allegato Home dopo rimontaggio usa la bozza salvata più recente, Indietro Stato→Utilizzo torna in cima anche su mobile, footer Home a capo fino a 700px con contatore, copy persistenza qualificata con esito reale dei salvataggi, passo provider della guida legato alla connessione e non alla modalità esempio, gruppi palette cercabili, titoli rinominati anche in esempi Home e bozze Stato, segmentati a scelta singola come radiogroup con frecce/Home/End e roving tabindex).
- 2026-12-23 08:50 — Muse: rinomina locale delle conversazioni (pulsante Rinomina in intestazione chat, modulo inline con Salva/Annulla/Ripristina, titolo salvato su dispositivo e applicato a sidebar, palette, titolo documento, selettore mobile, export e backup preferenze retrocompatibile); dritta lead 65 (PATCH /conversations/{id} titolo con title_source, null per titolo automatico, 404/409/422).
- 2026-12-23 08:45 — Muse: fix audit indipendente (riepilogo allegati multipli con conteggio numerico dei rifiutati, troncamento dichiarato anche per allegato singolo nella bozza precedente, annunci solo-sessione per fissate/guida/aspetto con storage non scrivibile, nomi di testo noti senza estensione README/Makefile/Dockerfile/.gitignore accettati, ricerca Provider mobile segue la scala testo, stampa Provider senza riga filtro a esempi spenti, export Markdown con titoli su una riga e indentazione fedele, feedback esportazione azzerato al cambio conversazione).
- 2026-12-23 08:30 — Muse: Contrasto Come il sistema/Elevato in Aspetto (Elevato rafforza testo secondario e bordi anche senza preferenza di sistema, mai il contrario; persistenza locale e backup inclusi); dritta lead 64 (campo contrast in /settings/ui con enum chiuso e default sistema).
- 2026-12-23 08:15 — Muse: fix audit indipendente (sidebar compressa con Ctrl+B riflessa subito in Stato/backup nella stessa scheda, immagine mostrata non si richiude aprendo Trova, live region sempre montate per «nessun risultato» palette/slash, Trova e ricerca palette trovano l'etichetta linguaggio del codice, codice inline con doppio backtick, escape punteggiatura ed entità HTML nel testo, azioni/errore immagine fuori dalla stampa, anteprime prompt senza Markdown grezzo nei nomi accessibili).
- 2026-12-23 08:00 — Muse: Movimento Come il sistema/Ridotto in Aspetto (Ridotto ferma animazioni/transizioni/scorrimenti morbidi anche senza preferenza di sistema, mai il contrario; persistenza locale e backup inclusi); dritta lead 63 (campo motion in /settings/ui con enum chiuso e default sistema).
- 2026-12-23 07:50 — Muse: fix audit indipendente (allegato dopo rimontaggio vista sincronizza la bozza corrente in chat/Home, Trova con conteggi lineari invece di quadratici, fence con attributi info-string, barra in codice inline tabella, titoli C#/F#, link/immagini con titolo Markdown, import backup giudicato dalle scritture reali non dalla probe, tetti bozza senza mezze surrogate e anteprima per grafemi veri).
- 2026-12-23 07:40 — Muse: immagini Markdown nelle risposte come segnaposto su clic (descrizione+dominio, rete solo al clic senza referrer, errore con riprova/originale, Trova/voce/stampa coerenti); dritta lead 62 (immagini tipizzate con proxy server, niente host terzi, SVG/redirect/limiti dichiarati).
- 2026-12-23 07:25 — Muse: fix audit indipendente (cache sessione preferenze aspetto, allegato Home scritto fuori updater, tetto 10 file allegati + stop bozza piena, parser enfasi lineare con cache blocchi/inline, Scarica constructor/__proto__→.txt, URL nudo radice senza dominio duplicato, nota filtro in stampa Provider, feedback id __proto__).
- 2026-12-23 07:25 — Muse: scarica blocco di codice come file locale (estensione solo da linguaggio noto, ignoto→.txt, feedback accessibile); dritta lead 61 (artefatti codice tipizzati con path relativo/sha/troncamento).
- 2026-12-23 07:10 — Muse: fix audit indipendente (eliminazione bozza solo-cache con tombstone, anteprime bozze fuori dalla stampa, palette clic-footer/hover-digitazione, focus Indietro tra thread, rimozione voto non persistita dichiarata, riepilogo allegati misti, furto focus allegati Home/chat).
- 2026-12-23 07:00 — Muse: elenchi annidati nelle risposte fino a 3 livelli (parser/rendering/Trova/voce ricorsivi, dedentazione corretta); dritta lead 60 (children tipizzati con parent_item_id e profondità dichiarata).
- 2026-12-23 06:12 — Muse: enfasi inline sicura nelle risposte (grassetto/corsivo/barrato annidati, snake_case e moltiplicazioni intatti, Trova/voce/palette sul visibile); dritta lead 58 (segmenti strong/emphasis/strike tipizzati, marcatori non chiusi in streaming parziale).
- 2026-12-23 05:56 — Muse: fix audit indipendente (allegati multipli stale, chiavi bozza ignote, Home esplicita, marker timeline, conteggio live ignoto, Doctor storage, link con parentesi, aria-current esatto, surrogati storico, slash con focus).
- 2026-12-23 05:40 — Muse: citazioni `>` e separatori `---` nelle risposte (parser+rendering+Trova+voce, annidati appiattiti dichiarati); dritta lead 57 (blocchi quote/rule tipizzati con partial/attribuzione).
- 2026-12-23 05:35 — Muse: fix audit indipendente (Esc Trova focus, Successivo singolo, live region separate, Conversazioni senza esempi, drop testo, ricerca Provider visibile, stampa intestazioni/titolo).
- 2026-12-23 05:25 — Muse: link sicuri nelle risposte (solo http/https, dominio visibile, Trova/voce/stampa coerenti); dritta lead 56 (fonti tipizzate con citazioni stabili).
- 2026-12-23 05:11 — Muse: fix audit indipendente (preferenze storage bloccato, annuncio limite chat, live region export mobile, accento decomposto Trova, marker resize, stampa Utilizzo, grafemi, copy Esc) + etichetta palette, hash vuoto, ultimo thread, import totale, decodifica allegati rigorosa, storico trim.
- 2026-12-23 05:00 — Muse: tabelle Markdown sicure nelle risposte (parser+rendering+Trova+voce, allineamenti, righe irregolari); dritta lead 55 (tabelle tipizzate nello streaming con partial e validazione colonne).
- 2026-12-23 04:55 — Muse: fix audit indipendente (import backup fissate/sidebar/riapertura/orfane, export da stato, marcatore stampa Provider/Utilizzo, nonce live region, Esc IME Provider, conteggi filtri, CSV spazi iniziali).
- 2026-12-23 04:50 — Muse: feedback Utile/Non utile locale sotto le risposte (aria-pressed, persistenza su dispositivo dichiarata, sync tra schede); dritta lead 54 (feedback lato server con PUT idempotente, campo nei messaggi, 404/409/422, ritenzione dichiarata).
- 2026-12-23 04:45 — Muse: fix audit indipendente (focus «Ultimo messaggio» che si smonta, palette Stato→Impostazioni con focus su main, live region composer senza ri-annuncio nota statica, ViewState live region solo testo, shell 100dvh, regione messaggi tab stop solo se scorre, etichette Copia codice distinte, copy invio qualificata).
- 2026-12-23 04:35 — Muse: backup locale preferenze in Stato (export/import JSON versionato con validazione totale, mai bozze/storico/chiavi); dritta lead 53 (export/import preferenze lato server con validazione totale e orfani dichiarati).
- 2026-12-23 04:20 — Muse: fix audit indipendente (allegati multipli bozza viva/troncamento dichiarato, focus fissa/sfissa, Esc Trova con rail, Indietro Stato focus, conteggio Trova evidenziabile, tab stop scala testo, focus opener nascosto).
- 2026-12-23 04:15 — Muse: conversazioni fissate locali in sidebar (gruppo «Fissate» sopra le date, pulsante 40×40 con aria-pressed, persistenza su dispositivo, sync tra schede); dritta lead 52 (pinned/pinned_at lato server con PATCH idempotente e 404/409/422).
- 2026-12-23 04:10 — Muse: fix audit indipendente (Trova emoji, focus bozze, annuncio ordinamento, forced-colors filtri Provider, nonce live region, feedback export mobile, elenco da 0, tab stop anteprima).
- 2026-12-23 04:00 — Muse: quota di costo per modello in Utilizzo (barra neutra + «N% del costo», modello più costoso, costo medio per richiesta, solo righe mostrate); dritta lead 51 (quote/medie lato server, complete/cost_share, costi null).
- 2026-12-23 03:55 — Muse: fix audit indipendente (feedback export mobile, azioni a capo, hash con query, revisione piano conservata, dvh, focus cross-tab, live region nonce, ellissi anteprime).
- 2026-12-23 03:40 — Muse: ricerca e filtri rapidi locali in Provider e chiavi (parole senza accenti, Da controllare/Budget a rischio/Senza chiavi con conteggi veri, stato vuoto filtrato); dritta lead 50 (ricerca/filtri provider lato server con conteggi e 422).
- 2026-12-23 03:50 — Muse: fix audit indipendente (ranking slash, Trova codice inline, numeri elenchi, region codice, tabella scala testo, scroll palette/slash da tastiera, voce da parser blocchi, provider senza chiavi).
- 2026-12-23 03:35 — Muse: tabella Utilizzo ordinabile per colonna (aria-sort, sort stabile, CSV segue l'ordine mostrato); dritta lead 49 (ordinamento utilizzo lato server con sort/direction e 422).
- 2026-12-23 03:20 — Muse: fix audit indipendente (composer chat stretto, Home bassa/stretta, stato ellissi, ambito bozza Permessi/Opzioni, select Permessi intero, PageDown/PageUp palette/slash, tab stop tabella condizionale).
- 2026-12-23 03:05 — Muse: blocchi messaggio sicuri (paragrafi/titoli/elenchi/codice recintato con copia locale, Trova sul testo visibile, stampa/forced-colors); dritta lead 48 (sottoinsieme Markdown dichiarato nello streaming, blocchi tipizzati per tabelle/link/immagini, testo finale fonte di verità).
- 2026-12-23 01:40 — Muse: fix audit indipendente (race allegati/multi-file/MIME/UTF-16, etichette azioni, storico troncato, skip-link inert, rotta Conversazioni, feedback copie).
- 2026-12-23 01:30 — Muse: elenco bozze di sessione in Impostazioni > Stato (anteprima, apertura con motivo se non disponibile, eliminazione singola confermata); dritta lead 47 (GET/DELETE /drafts con version/409 e orfane dichiarate).
- 2026-12-23 01:15 — Muse: fix audit indipendente (rail/status bar, densità chat, Trova stretto, pulsanti lunghi, focus Stato, label main, guida tra schede, copy).
- 2026-12-23 01:05 — Muse: allegati di testo locali nei composer Home/chat (scelta/trascinamento, lettura sul dispositivo, inserimento in bozza con limiti dichiarati); dritta lead 46 (upload allegati server con limiti da capabilities, stati parsing, 413/415/422).
- 2026-12-23 00:55 — Muse: fix audit indipendente (scroll cambio vista, getItem protetto, Esc anteprima rail, focus breakpoint, id codificati, sync preferenze tra schede, storico cappato, feedback doctor onesto).
- 2026-12-23 00:50 — Muse: esportazione CSV locale dell'utilizzo (righe mostrate, valori pieni, esempi marcati, anti formula-injection); dritta lead 45 (GET /usage/export con fuso, null espliciti, 422/503).
- 2026-12-23 00:30 — Muse: «Riapri dove eri rimasto» in Aspetto (ultima vista valida salvata su dispositivo, conversazione solo se ancora disponibile, spegnimento cancella il salvato); dritta lead 44 (restore_last_view/last_route in /settings/ui con stale dichiarato).
- 2026-12-23 00:10 — Muse: densità interfaccia Compatta/Standard/Comoda in Aspetto (scala solo ritmo verticale, target sempre >=40px, persistenza locale, doctor allineato); dritta lead 43 (campo density in /settings/ui con default e PATCH parziale sicuro).
- 2026-12-22 23:55 — Muse: stampa conversazione pulita (pulsante Stampa, foglio chiaro, thread espanso, azioni aperte solo in stampa, marcatore esempio sul foglio, icone mobile); dritta lead 42 (metadati stampa/export completi con conteggio e troncamento dichiarati).
- 2026-12-22 23:35 — Muse: pillola «Ultimo messaggio» allo scroll indietro + azioni Copia/Riusa come bozza sui messaggi utente (bozza esistente mai sovrascritta); dritta lead 41 (modifica/rigenerazione con rami versionati).
- 2026-12-22 23:15 — Muse: lettura ad alta voce locale delle risposte (pulsante Leggi/Ferma, sintesi di sistema it-IT, testo ripulito e spezzato, stop a cambio thread/vista); dritta lead 40 (voce/dettatura lato server con capacità, costi e consenso dichiarati).
- 2026-12-22 23:00 — Muse: chip suggerimento nel composer Home a campo vuoto (riempiono la bozza, non inviano, focus/caret a fine testo) + fix audit indipendente (focus Stato/anteprima/timeline, status bar a capo, aria-multiline, doctor bozze con testo, preferenze hasOwn, copy frecce); dritta lead 39 (CRUD /prompt-templates con limiti, ordinamento e pinned dichiarati).
- 2026-12-22 22:50 — Muse: conversazioni di esempio cercabili nella palette Ctrl/Cmd+K (gruppi per data marcati, ricerca nel testo messaggi, apertura thread con focus) + fix audit indipendente (anteprima/Esc a livelli/conferma doctor/guida/chip esempi/palette landscape/slash Tab/Ctrl+F); dritta lead 38 (GET /conversations/search con snippet e ordinamento stabile).
- 2026-12-22 22:32 — Muse: guida iniziale «Per iniziare» in Home (3 passi veri provider/esempi/permessi, nascondi persistente locale, riapertura da Stato); dritta lead 37 (onboarding in /settings/ui con passi derivati dal backend, ETag/409/422).
- 2026-12-22 22:30 — Muse: barra di stato inferiore sticky (conteggio conversazioni marcato, vista, Stato, Comandi; connessione solo a sidebar compressa, niente duplicati; gap chat ricalcolato); dritta lead 36 (GET /status + evento status.changed con null espliciti e checked_at).
- 2026-12-22 22:15 — Muse: preview rail anteprima azione (pannello laterale comando/output con copia, Esc/focus, esempio marcato, chat che cede spazio su schermi larghi); dritta lead 35 (GET preview artefatto file/diff con troncamento dichiarato, 404/410/413).
- 2026-12-22 22:10 — Muse: fix audit indipendente (sidebar desktop bassa senza sovrapposizioni/target schiacciati, slash vuota annunciata senza listbox invalida, rail compressa 61px target 40 pieni, Ctrl+B ignorato su mobile) + comando /stato e voce palette Stato con deep link #/settings/stato.
- 2026-12-22 22:05 — Muse: sezione Stato/doctor locale in Impostazioni (4 controlli veri con azioni reali, cancellazione bozze/storico con conferma); dritta lead 34 (GET /diagnostics con id/status/title/detail/action/checked_at, mai segreti).
- 2026-12-22 21:50 — Muse: barra laterale comprimibile a icone (pulsante + Ctrl/Cmd+B, persistenza locale, solo desktop); dritta lead 33 (sidebar_collapsed in /settings/ui, metadati sessione project/model/cost_total/origin/run_state in elenco conversazioni).
- 2026-12-22 21:31 — Muse: sezione Aspetto in Impostazioni (dimensione testo e larghezza contenuto locali con anteprima immediata e persistenza su dispositivo); dritta lead 32 (preferenze aspetto sincronizzate in /settings/ui con ETag/409/422).
- 2026-12-22 21:22 — Muse: fix audit indipendente (slash Shift+Tab, outline messaggio, focus stessa vista, Trova 320px, live region stabili, Esc ricerca, titolo select, copy italiano).
- 2026-12-22 21:16 — Muse: esportazione Markdown locale della conversazione (pulsante Esporta, helper puro testato, esempi marcati nel file) + fix audit focus ricerca/salto timeline; dritta lead 31 (export completo lato server markdown/json con metadati e conteggio).
- 2026-12-22 21:05 — Muse: timeline prompt chat lunghe (rail marker cliccabili, attivo da scroll, fixture esempio a 5 turni) + sezione Scorciatoie in Impostazioni (solo scorciatoie vere); dritta lead 30 (preferenze scorciatoie persistite con ETag/409/422, ancoraggi messaggi id/seq).
- 2026-12-22 21:00 — Muse: trova nella conversazione Ctrl/Cmd+F + pulsante Cerca (ricerca locale messaggi caricati, evidenziazione, conteggio, wrap, Esc); dritta lead 29 (ricerca messaggi lato server per thread paginati).
- 2026-12-22 20:45 — Muse: storico prompt frecce su/giù a composer vuoto in Home/chat (sessione locale, editing intatto); dritta lead 28 (storico prompt lato server).
- 2026-12-22 20:32 — Muse: fix audit residui (zoom iOS campi 16px mobile, reflow sotto 320px, nome vista su main per screen reader, focus palette forced-colors, annuncio limite 4.000 caratteri, palette query lunghe a capo).
- 2026-12-22 20:20 — Muse: cronologia sidebar raggruppata per data (Oggi/Ieri/Ultimi 7/30/mese, helper puro testato, solo fixture esempio); dritte lead 26–27 (campi cronologia pinned/archived, bozze server con version/409).
- 2026-12-22 20:08 — Muse: Round 4 responsive (ordine tab mobile = DOM, fascia 761–980, chiave Provider in sequenza, sticky Utilizzo ≤460px, slash limitata, sidebar desktop bassa, contatore/focus); dritte lead 24–25 (elenco conversazioni paginato, preferenze UI persistite). Quattro round chiusi.
- 2026-12-22 20:00 — Muse: Round 3 stati/micro (timeline azioni collassata «N azioni», slash palette con soli comandi locali veri in Home/chat, feedback Copia transitorio); dritte lead 22–23 (catalogo comandi slash dal server, campi timeline live).
- 2026-12-22 19:45 — Muse: Round 2 polish visivo (token primario/selezione/hover/raggi unici, Invia unico Home/chat, Permessi sempre visibili nel composer, Copia sotto le risposte, pallino connessione, fix audit periodo/nota/composer mobile/disabilitati); dritte backend P1/P2 per il lead (capacità ragionamento-ricerca, fonti, contesto/compatta, costi/budget, workspace-diff, automazioni, skills-MCP, profili-canali, doctor, export, voce).
- 2026-12-22 19:27 — Muse: Round 1 gerarchia/layout (Invia Home, colonne centrate, Costo sticky, Spesa Provider, palette, chat mobile, token titoli); direzione pattern Hermes/DeepSeek/Claw Code riscritti da zero e dritte backend prioritarie per il lead (streaming, approvazioni, ricerca/pin, modello, provider, utilizzo, comandi, allegati, impostazioni, costo run).
- 2026-12-23 14:30 — **B-14 committato su `infra/backend-mvp`**: lock
  single-writer, CLI `status/start/stop`, unità hardened, 8 test
  (`test_cli_lifecycle.py`, totale **431**); job Android + Dependabot +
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
  (il fixture con intestazione di chiave privata sintetica di `test_backup.py`). `main` è
=======
  (il fixture PEM sintetico di `test_backup.py`). `main` è
  allineato a `infra/backend-mvp` (merge fast-forward): le modifiche sono solo
  backend/contratto/Tauri/CI/docs, **nessun file UI toccato**. Container
  docker di build rimossi; nessun artefatto nel repo.
- 2026-12-22 19:05 — Muse: chiusura Fase A (~4h): focus main, rotte esatte, scroll chat, avviso preventivo, contatore, palette IME/scorciatoia/hint.
- 2026-12-22 18:52 — Muse: integrato `main` `701cc0f` (infra allineata, nessuna UI del lead) in `ui/muse-revisione`; unico conflitto questo file, risolto tenendo entrambe le cronologie. Base per B2/F-02/B3/C1/C2 = `main` attuale.
- 2026-12-22 17:54 — Muse: lotto interazioni Fase A (permesso visibile nel summary, palette toggle/ricerca/caret, composer resize/limiti, pagina non trovata, focus hashchange, avviso budget Provider).
- 2026-12-22 17:10 — Muse: lotto stati/micro Fase A (pannelli stato 720px, feedback Home senza duplicazione, notice chat descritta, palette Home/End e aria-controls).
- 2026-12-22 16:51 — Muse: lotto polish/stati Fase A (tabella Utilizzo senza colonne nascoste, forced-colors, prefers-contrast, :active, etichette Provider); recepito infra `74a3384`, richiesta base per B2/F-02/B3/C1/C2.
- 2026-12-22 16:10 — Muse: lotto gerarchia/layout Fase A (composer Home prima, Cerca in alto, selezione unica, colonne 980, Provider/Utilizzo, target composer chat).

- 2026-12-22 14:52 — Muse: secondo lotto Fase A (mobile/landscape senza altezze fisse, etichette Provider, regioni scrollabili, date Utilizzo, copy/token).
- 2026-12-22 14:32 — Muse: avvio revisione UI su `ui/muse-revisione`, baseline verde, primo lotto fix (overflow Provider 801–919px, focus esempi, palette, bordi controlli, rotte, ellissi sidebar).

- 2026-12-22 14:00 — repository GitHub creata e pushata (`main`,
  `infra/backend-mvp`, `wip/b2-live-conversation`); CI su `main` verde
  (backend 3.12/3.13, frontend con `api:check`, docs/Redocly); CI su
  `infra/backend-mvp` avviata a mano (`workflow_dispatch`). `PROMPT.md` presente
  in `main`. C3 committato su `infra/backend-mvp` (`d9cf918`).
- 2026-12-22 16:30 — B-11, C5, C4, CI Tauri/link-check/secret scan e fix httpx
  su `infra/backend-mvp`; aggiornati `README`, `docs/00`, `docs/05`, planning,
  `RIPRESA`, `COSA-CE-DA-FARE`; 431 pytest, 64 Vitest, `api:check` ok; CI su
  GitHub da verificare dopo il push.
- 2026-12-22 14:00 — repository GitHub creata e pushata; CI su `main` verde;
  `PROMPT.md` in `main`; C3 committato su `infra/backend-mvp`.
- 2026-12-22 13:45 — creato: stato A1/A2/A3/A4/B1 in `main`, C3 in corso su
  `infra/backend-mvp`, B2 parcheggiato su `wip/b2-live-conversation`, regole di
  coordinamento e confine file lead/Muse.

## Redesign visivo 2026-12-23 (Muse, su richiesta utente)

- L'utente ha bocciato la UI precedente («troppo una merda»): redesign
  deciso in `apps/desktop/src/styles/tokens.css` (inchiostro viola,
  superfici stratificate, accento con intenzione, raggi/ombre) +
  nuovo `styles/redesign.css` (sidebar 248px con marchio e primario a
  gradiente, Home con composer-card eroe e suggerimenti a card, guida a
  tre card, chat con bolle utente/azioni discrete/timeline a punti,
  Provider/Impostazioni/Utilizzo a card) + import in `main.tsx` +
  `docs/04-design-system.md` aggiornato. Nessun controllo finto nuovo,
  perimetro UI rispettato, preferenze Aspetto/forced-colors/stampa ok.
- Fix CI «Docs e contratto»: la causa era nel nostro perimetro — il
  secret-scan segnalava la stringa letterale di intestazione chiave
  privata citata in questo file; riformulata senza letterale.
  Riprodotto e riverificato in locale: link-check ok, secret-scan ok.
- Verifica: `pnpm verify` verde 299/299, `api:check` ok, regressione
  Chromium 72 combinazioni 0 problemi, screenshot prima/dopo (Home,
  chat, Provider, Impostazioni, mobile 375). PNG `docs/screenshots/`
  ancora da pubblicare separatamente (connettore solo UTF-8).
- Nessun budget API (chiarito dall'utente): niente provider a
  pagamento/chiavi reali. Merge in attesa di ok utente sulla direzione
  visiva.

## Redesign round 2 — 2026-12-23 (Muse, su richiesta utente)

- L'utente ha visto gli screenshot del primo redesign e ha risposto
  «ancora non mi convince, continua a migliorarla»: round 2 strutturale,
  non ritocchi. Identità atelier notturno: accento caldo ambra/corallo
  accanto al viola, titoli editoriali serif, Home con suggerimenti
  icona+titolo+descrizione e permessi a pillola (ambito solo SR),
  guida-stepper numerata, sidebar con anteprima vera del primo
  messaggio e fondo in card, pin su hover/focus, chat con bolle
  luminose/tool con filo caldo, Provider con barra di quota
  spesa/budget, costo Utilizzo editoriale, status bar quasi invisibile
  (conteggio/vista solo SR). File: `tokens.css` (token caldi),
  nuovo `styles/redesign2.css`, `StartView.tsx`, `Sidebar.tsx`,
  `ProviderView.tsx`, `main.tsx`, `docs/04-design-system.md`.
- Nessun controllo finto nuovo, nessun dato inventato fuori esempio
  marcato, perimetro UI rispettato, niente budget API.
- Verifica: `pnpm verify` verde 299/299, `api:check` ok, regressione
  Chromium 72 combinazioni 0 problemi, screenshot prima/dopo Home/chat/
  Provider/Impostazioni/mobile 375 guardati con iterazioni.
- Merge su `main` ancora in attesa di ok utente sulla direzione
  visiva. PNG `docs/screenshots/` da pubblicare separatamente
  (connettore solo UTF-8). Quando le API delle dritte arrivano su
  `main`, collegarle senza toccare `api/**` a mano.

## Direzione Frutiger Aero + Liquid Glass — 2026-12-23 sera (Muse, scelta utente)

- L'utente ha bocciato anche il round 2 e ha scelto una direzione
  totalmente diversa, registrata in `PROMPT.md` (già pubblicato su
  questo branch): colori chiari bianco/azzurro/verde, estetica
  **Frutiger Aero** come parola chiave, **Apple Liquid Glass**, accento
  8-bit, pattern Hermes/DeepSeek replicati fedelmente ma riscritti da
  zero (niente codice/asset/loghi/nomi proprietari). Precisazione
  utente: «È NECESSARIO CHE INTRODUCI QUESTA GRAFICA» — bolle, acqua,
  pesci e motivi introdotti davvero come grafica decorativa evidente.
- Ricerca documentata in `docs/research/frutiger-aero-liquid-glass.md`
  (storia/tratti Frutiger Aero 2004–2013, Liquid Glass WWDC25, fonti).
- Implementazione: nuovo `components/FrutigerScene.tsx` (SVG originali
  aria-hidden: sole, nuvole, bolle traslucide animate, pesci tropicali
  stilizzati, foglie con gocce, onde, prato; reduced-motion senza
  animazioni, forced-colors senza scena), nuovo `styles/frutiger.css`
  (token chiari, vetro liquido con backdrop blur+saturate/specular/
  fallback solidi, pulsanti gel, marchio e indicatori pixel 8-bit),
  `App.tsx`/`main.tsx`, `docs/04-design-system.md` aggiornato.
  Struttura e pattern dei round precedenti invariati.
- Vincoli rispettati: AA sul chiaro verificato (testo secondario
  5,6:1 su bianco, primario bianco su azzurro 5,0:1, verde 5,0:1),
  target ≥40px, testo ≥12px, italiano, «Invia», niente controlli
  finti, default Non collegato, esempio marcato, perimetro UI,
  nessun budget API.
- Verifica: `pnpm verify` verde 299/299 (audit CSS pulito),
  `pnpm api:check` ok, regressione Chromium 72 combinazioni 0
  problemi, screenshot Home/chat/Provider/Impostazioni/Utilizzo/
  mobile 375 guardati con iterazioni (fix: testo pulsante Nuova,
  colonne tabella Utilizzo, segmentati selezionati).
- Conflitto PR con `main` (`a666f20`): testuale su questo file; il
  contenuto qui contiene già entrambe le cronologie (merge locale
  `3188347`). La risoluzione formale va fatta al merge (lead/utente)
  perché lo snapshot via connettore non trasporta la storia Git.
- Merge su `main` in attesa di ok utente sugli screenshot di questa
  direzione. PNG `docs/screenshots/` sempre separati (UTF-8 only).

### Frutiger Aero round 2 — qualità esecutiva (2026-12-23 sera, Muse UI)

- L'utente ha bocciato anche il primo Frutiger («no vabbe è troppo una
  merda», 20:01 CET): restando nella sua direzione (Frutiger Aero +
  Liquid Glass + 8-bit + pattern Hermes/DeepSeek, chiari
  bianco/azzurro/verde, grafica vera), alzata drasticamente
  l'esecuzione. Niente merge; push del redesign in attesa di
  autorizzazione esplicita dell'utente (blocco sicurezza precedente).
- Scena riscritta a strati (`FrutigerScene.tsx`, SVG originali):
  cielo saturo, sole con alone/raggi/lens flare/bokeh, nuvole
  volumetriche con ombra azzurra, colline lontane, acqua con schiuma
  e caustiche, prato con luce, bolle glossy iridescenti con bordo
  rifrattivo (grandi sfocate ai bordi per profondità), 5 pesci
  dettagliati (gradienti, scaglie, pinne traslucide con raggi,
  branchia, occhio glossy), foglie lucide con rugiada, scintille
  pixel 8-bit.
- Liquid Glass più vero (`frutiger.css`): pannelli più traslucidi
  (blur 24px + saturate 185%), sheen diagonale, filo speculare,
  riflesso inferiore, ombre colorate profonde; sidebar vetro azzurro
  saturo; gel Aqua/Vista con riflesso e pressione; icone sfera con
  anello cromato; bolla utente vetro acqua; divisori pixel; titolo
  Aero con gradiente saturo e luce. Testo secondario scurito per AA
  sul cielo saturo (muted 8,6:1 su bianco, 6,3:1 su cielo chiaro;
  lede 5,1:1 su cielo medio; gel 5,0:1).
- Verifica: typecheck ok, test verdi, audit CSS pulito (1234
  regole), api:check ok, build ok, regressione Chromium 72
  combinazioni 0 problemi, screenshot frutiger2-dopo guardati con
  iterazioni (nuvole spostate dai titoli).
