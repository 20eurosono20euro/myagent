# 08 — QA, test, documentazione e tracciabilità

> Data: 21 dicembre 2026 · Analisi READ-ONLY su `c4d9742` (dopo `1740c69`). Fonti: `services/myagentd/tests/**`, `apps/desktop/src/test/**`, `apps/android/app/src/test/**`, `.github/workflows/ci.yml`, `docs/01-requirements.md`, `docs/05-roadmap.md`, `docs/06-initial-tasks.md`, `docs/api/*`, `README.md`, `docs/README.md`, `docs/research/*`, `RIPRESA-PROGETTO.txt`, ADR 0001–0021, `CONTRIBUTING.md`. Nessuna suite lunga eseguita: conteggi con `pytest --collect-only` e ispezione statica. Complementare a `04-ui.md` e `09-priorities.md`.

## 1. Inventario test reale

**Backend — 321 test raccolti** (`pytest --collect-only`, 31 file in `services/myagentd/tests/`):

| Area | File (n.) | N |
|---|---|---:|
| Auth/sessione | `test_auth` (23) | 23 |
| Vault/segreti | `test_vault` (16), `test_secret_repository` (7) | 23 |
| API/HTTP middleware | `test_api` (20) | 20 |
| API security (body limit, rate limit, SSE ticket) | `test_api_security` (10) | 10 |
| Provider adapter | `test_providers` (15) | 15 |
| Pool multi-chiave | `test_pool` (12) | 12 |
| Tool + sicurezza (root progetto 16, redaction 10, http.fetch 9, git 6, sandbox 6, runtime security 5, checkpoint security 4) | 7 file | 56 |
| Runtime (harness 12, streaming 12, auto-prompt 11, plan review 7, chat 12, evidenze 6, ask 3) | 7 file | 63 |
| Serve E2E (processo reale, due listener) | `test_serve_e2e` (4) | 4 |
| Workflow definizioni/CRUD | `test_workflows` (17) | 17 |
| Agenti/team definizioni/CRUD | `test_agents_teams` (9) | 9 |
| Checkpoint/rewind | `test_checkpoints` (9) | 9 |
| Subagenti | `test_subagents` (7) | 7 |
| Infra (settings 19, cli 16, db 12, logging 4, version 2) | 5 file | 53 |

Totale 321 = somma delle righe. **Coverage non misurata**: nessun `pytest-cov`, soglia o report; nessun test per `workflows` engine, runtime team, MCP/skill/plugin, memoria/RAG, backup/restore, export/import, `/commands`, `/files`.

**UI desktop — 17 test Vitest** in un solo file (`src/test/App.test.tsx`, jsdom + Testing Library): rendering delle 4 viste, link/sidebar, command palette (4 comandi, Ctrl+K, focus), composer non collegato, opzioni avanzate, range Usage, deep-link conversazione, ritorno alla Home, skip link. **Non coprono**: chiamate reali/API, streaming SSE, errori/loading/offline, mobile/responsive, i18n, a11y automatica, visual regression, persistenza bozza/opzioni.

**Android — 84 test JVM** (5 file): `ApiConfigTest` 8, `HttpMyagentApiTest` 16, `OnboardingValidationTest` 24, `OnboardingViewModelApiTest` 20, `OnboardingViewModelTest` 16. Solo MockEngine/fake: **nessun** test strumentato (`androidTest` assente), Compose UI, TalkBack, QR/fotocamera, Keystore, chat/SSE, né backend vivo.

**CI** (`.github/workflows/ci.yml`): backend Python 3.12/3.13 (`scripts/check.sh`: ruff, format, mypy, pytest); frontend (`typecheck`, `test`, `audit:css`, `build`); docs (file chiave, YAML OpenAPI, Redocly). **Fuori CI**: Android (84 test, lint, build), Tauri, Playwright/screenshot, secret scan, SBOM/license/CVE, drift client generati, packaging, Windows/macOS, coverage. Nessuna CI notturna provider live.

## 2. Gap di test

- **E2E con provider finti**: coperto a livello API/worker (`test_harness`, `test_streaming`, `test_serve_e2e` con `FakeAdapter`); **manca** E2E client→backend (desktop/Android) con fake server, e nessun E2E desktop/Tauri.
- **Contract test OpenAPI↔route**: assente. L'unico confronto è l'audit manuale `docs/research/api-conformance.md` (78/158 operazioni, 80 mancanti, status/header/idempotenza/schema `Run` divergenti). Nessun test che fallisca al drift; nessun client generato TS/Kotlin (quindi nessun test di drift).
- **SSE/streaming**: backend ben coperto (delta, failover pre-delta, cancel/pausa, heartbeat, cursore scaduto, ticket/rate limit). Mancano: timeout client/rete, riconnessione reale end-to-end, `Last-Event-ID` da browser, test sotto carico/connessioni lente.
- **Android↔backend**: zero integrazione reale; gli endpoint sono verificati solo su route FastAPI e con MockEngine. Nessun test con daemon su loopback/emulatore.
- **Browser versionati**: `apps/desktop/scripts/screenshot.mjs` è uno script manuale (Chromium path hardcoded, preview avviata a mano), non Playwright test; nessun test versionato, nessuna visual regression (baseline PNG non confrontate), nessun axe/Pa11y.
- **Performance/carico**: nessun benchmark di NFR-PERF-1/2/3 (avvio freddo, memoria, primo delta), nessuno stress SSE/pool, nessun budget di test LLM.
- **Fuzzing**: assente su parser YAML workflow, Problem/schemi API, argomenti tool, redaction.
- **Caos/ripresa**: `recover_interrupted()` esiste ma non c'è test crash/riavvio worker né "nessun side effect duplicato"; testata solo la crash-window del vault.
- **Migrazioni**: upgrade/downgrade coperti (`test_db::test_migration_upgrade_downgrade`); manca backup pre-migrazione e restore su directory pulita (SVC-06, ADM-03).
- **Backup/restore**: nessun test e nessuna implementazione/endpoint.
- **Concorrenza/SQLite**: test con worker thread, ma nessun test multi-processo, lock writer unico (SVC-04), WAL contention, due daemon sulla stessa dir.
- **Sicurezza**: mancano secret scan CI, dependency/CVE/license scan, SBOM, corpus prompt-injection (A-08), test di bypass con API token (non implementati), pen test; bene SSRF/http.fetch, root progetto, git hardening, redazione, admin listener.
- **Piattaforme**: CI solo Ubuntu; bubblewrap solo Linux; nessun test Windows/macOS/router; niente firma/notarizzazione.

## 3. Documentazione

- **Aggiornati**: `README.md`, `docs/04-design-system.md` (dichiara storici gli audit pre-round 2), `docs/05-roadmap.md` (321/17/84 coerenti), ADR 0001–0021 in indice, `docs/research/README.md` (20 report), `docs/security-audit.md` e `api-conformance.md` (21/12).
- **Storici non marcati come tali / drift**:
  - `docs/README.md:4` «Il runtime non è implementato»; `:35` «adr/0001…0020» (manca 0021).
  - `docs/api/contract.md:4` «Non esiste ancora un server» (falso: 78 operazioni implementate).
  - `services/myagentd/README.md`: riga ~80 «Mancano: streaming token-per-token (oggi `message.delta` porta il testo finale)» e `verification` unverified; righe 162/164 «da fare» per pool/chat/SSE/sandbox/tool rete già fatti; `:494` dichiara 11 test streaming (reali 12).
  - `CONTRIBUTING.md:107-110`: «Il backend non è ancora implementato», «La CI, quando sarà configurata».
  - `RIPRESA-PROGETTO.txt:28` «pnpm verify # … 22 test» contro 17 reali.
  - `docs/06-initial-tasks.md` non riconciliato (lo dichiara): task B-01…B-15, A-01…A-06, E-06 parziale, N-01 senza stato.
- **Mancanti**: docs utente/installazione Fedora-RPM, primo avvio/pairing, backup/restore, troubleshooting, runbook operator (Q-03); setup contributore runtime-specific (venv Python, JDK/Android SDK, Node/pnpm, test e CI) aggiornato (Q-04); changelog/release notes; indice `docs/planning/`; report coverage; descrizione soglie di test/CI; `docs/design/android.md` da aggiornare al layer Ktor.
- **ADR**: coprono workflow v1 (0020) e agenti/team (0021); **mancano** decisioni recenti su layer Ktor/network Android (ADR-0004 è del 2025 e non lo menziona), perimetro gate CI (cosa è dentro/fuori), hardening sicurezza F-01..F-16 (`docs/research/security-audit.md` non sostituisce un ADR), direzione UI «strumento, non vetrina» (documentata nel design system, va resa decisione o rimando esplicito).
- **Link/TODO**: **0 link markdown rotti** su 353 link in 62 file (docs, README, CONTRIBUTING, README di modulo); `apicluster/*.md` (non versionato, escluso) ha 26 link esterni/relativi non risolvibili. **0 TODO/FIXME** in codice first-party (unico match `XXXX-XXXX` in auth/Android, falso positivo). Asset coerenti: 4 screenshot presenti e nominati in README/design.

## 4. Tracciabilità requisiti

`docs/01-requirements.md` ha 180 ID: **91 M, 75 S, 13 C, 1 M/S**. Manca una colonna stato/evidenza e una matrice requisito→test; §6 e `docs/06-initial-tasks.md` §12 danno solo rimandi aggregati. Campione di 65 ID (sbilanciato su aree backend implementate; in tabella i principali):

| ID | Pri | Stato | Evidenza sintetica |
|---|---|---|---|
| SVC-02 | M | non fatto | nessun Tauri/tray |
| SVC-06 | M | parziale | migrazioni testate; backup pre-migrazione assente |
| SVC-08 | M | parziale | OpenAPI sì; client generati/CI no |
| AUTH-02 | M | parziale | pairing+conferma; QR assente |
| AUTH-05 | M | parziale | backend dispositivi; UI no |
| AUTH-08 | S | non fatto | route/token API assenti |
| PROV-01 | M | fatto | adapter + test provider |
| PROV-07 | M | parziale | quota RPM/budget; TPM e rate per chiave incompleti |
| PROV-10 | M | parziale | catalogo sì; `cost_hint`/pricing mancanti (conformance) |
| CHAT-02 | M | fatto | streaming v1 + test |
| CHAT-06 | M | parziale | `cost_hint` non esposto |
| CHAT-07 | M | non fatto | `/commands` assente |
| AGENT-08 | S | fatto (mock) | Auto Prompting v2; task reale non dimostrato |
| AGENT-10 | M | parziale | recovery implementata, nessun test crash |
| AGENT-16 | S | fatto (v1) | subagenti read-only sincroni |
| TOOL-04 | M | parziale | git status/diff; commit/branch assenti |
| TOOL-08 | S | parziale | sandbox shell Linux; tool codice isolato assente |
| MEM-02 | M | parziale | AGENTS.md caricato/protetto; test no-leak da completare |
| MEM-03 | M | non fatto | `/compact` assente |
| TEAM-01 | S | parziale | CRUD definizioni; runtime assente |
| WF-01 | S | fatto (v1) | CRUD+validazione (17 test) |
| WF-03 | S | non fatto/design | motore assente |
| EXT-04 | S | design-only | skill/MCP/plugin non implementati |
| DESK-01 | M | non fatto | Tauri assente |
| AND-01 | M | parziale | onboarding; APK firmato/QR no |
| ADM-03 | M | non fatto | backup/restore assente |
| CUSE-01 | S | design-only | post-1.0 (ADR-0014) |
| NFR-TEST-1 | M | parziale | unit/API sì; E2E desktop/mobile no |
| NFR-ACC-1 | M | parziale | solo audit manuali, nessun test automatico |
| T-05 / A-10 / Q-01 / Q-02 / Q-03 | task | non fatto | client generati, chaos, SBOM, CI multi-OS, docs utente |

**Stime dal campione (65 ID)**: M 46 → 21 fatto (46%), 18 parziale (39%), 7 non fatto (15%); S 18 → 6 fatto (33%), 3 parziale (17%), 9 non fatto (50%); C 1 → 0. Il campione sovrarappresenta il backend: per l'intero backlog il completamento Must è plausibilmente ~30–40% «fatto» e ~70–80% «fatto o parziale». Nessuna delle percentuali è misurata da CI.

## 5. Azioni QA/docs (ordinate, max 12)

| # | Azione | Pri | Effort | Criterio di accettazione |
|---|---|---|---|---|
| 1 | Riconciliare doc: `docs/README`, header `contract.md`, `services/myagentd/README`, `CONTRIBUTING`, `RIPRESA` | P0 | S (0,5 g) | Nessun «non implementato/non esiste server/da fare» su feature esistenti; ADR 0001–0021; conteggi 321/17/84 coerenti |
| 2 | Matrice tracciabilità 180 requisiti → stato → test/task | P0 | M (1 g) | `docs/planning/11-requirements-traceability.md` (o colonna in 01) con tutti gli ID; check CI sui Must senza evidenza |
| 3 | Contract test OpenAPI↔route FastAPI | P0 | M (1–2 g) | `pytest tests/test_contract.py` confronta path/metodi/status/required/Idempotency-Key; fallisce su drift; 80 op. mancanti dichiarate o rimosse dallo spec |
| 4 | CI Android: test JVM + lint + assembleDebug | P0 | M (1 g) | job `android` verde su PR e esegue gli 84 test |
| 5 | Playwright versionati + axe + smoke 4 viste | P0 | M (1 g) | `apps/desktop/e2e/*.spec.ts` in CI (server gestito dallo script); 0 violazioni axe serie; screenshot confrontati o artefatti |
| 6 | E2E UI/desktop ↔ backend con provider fake | P0 | L (2–3 g) | flusso chat streaming→stop→riapertura contro `myagentd` reale (fake adapter), test automatico |
| 7 | Integrazione Android↔backend (loopback/emulatore) | P1 | M (1–2 g) | `androidTest` o test JVM con daemon live: health→pairing→claim; non solo MockEngine |
| 8 | Test backup/restore, crash/restart worker, migrazione N-1 | P1 | M (1 g) | backup→restore dir pulita; kill worker e resume senza tool duplicati; gate in CI |
| 9 | Gate sicurezza CI: secret scan, CVE/license, SBOM | P1 | S (0,5–1 g) | workflow fallisce su segreto/licenza/CVE; SBOM pubblicato |
| 10 | Benchmark performance/carico + baseline | P2 | S (1 g) | startup/memoria/primo delta/SSE load misurati e registrati in doc; soglie NFR |
| 11 | Docs utente Q-03: install Fedora/RPM, pairing, provider, backup, troubleshooting, Android/tailnet | P1 | M (2 g) | guida eseguibile in VM pulita; link check 0 |
| 12 | ADR 0022 Android Ktor/network, 0023 perimetro CI, 0024 hardening sicurezza; CHANGELOG | P2 | S (0,5 g) | decisioni registrate e collegate da roadmap/06 |

**Top 5**: (1) matrice di tracciabilità, (2) contract test OpenAPI↔route, (3) E2E desktop↔backend con provider fake, (4) CI Android + Playwright/axe, (5) riconciliazione doc.

**3 documenti più urgenti**: aggiornare `docs/README.md` (stato e indice ADR), `services/myagentd/README.md` (righe superate + conteggi test + sezioni storiche marcate), creare la matrice di tracciabilità dei requisiti (in `docs/01-requirements.md` o `docs/planning/`); subito dopo l'header di `docs/api/contract.md` e `CONTRIBUTING.md`.

## Aggiornamento 23/12/2026 — CI/QA e test

Stato corrente (il resto del documento è la fotografia del 21/12):
- **Backend**: 483 pytest (ruff/format/mypy puliti), inclusi gate OpenAPI
  (`test_openapi_conformance.py`), backup (`test_backup.py` 9 +
  `test_backup_upgrade.py` 12), pre-migrazione SVC-06
  (`test_migration_backup.py` 22), sicurezza C5 (`test_security_residuals.py`
  19) e batch 2 (`test_security_residuals_2.py` 11), verifier indipendente
  (`test_independent_verifier.py` 14), lifecycle/lock
  (`test_cli_lifecycle.py` 8), endpoint spec'd (`test_spec_endpoints.py` 7).
- **CI** (`.github/workflows/ci.yml`): backend Python 3.12/3.13, frontend
  (`api:check` + typecheck/test/audit:css/build), **Tauri Linux**
  (fmt/clippy/test/build release), **Android** (Gradle JDK17: unit+lint+debug
  APK), docs (OpenAPI/Redocly, link-check Markdown, secret scan, version-sync),
  **supply-chain** (pip-audit, SBOM CycloneDX Python/Node/Rust, license policy
  ADR-0011). Azioni GitHub **pinnate a SHA**, **Dependabot** settimanale.
- **Release**: `.github/workflows/release.yml` su tag `v*`/dispatch (RPM non
  firmato + SHA256SUMS + note da CHANGELOG); `docs/release.md` runbook.
- **Non ancora in CI**: screenshot Playwright/visual regression, test su
  dispositivo/emulatore Android, harness E2E desktop (browser/Tauri reale),
  coverage, secret scan gitleaks/trufflehog (solo scansione leggera a pattern).
