# mYagent — Decision brief

> **Data:** 22 dicembre 2026 · **Fase:** 4 in corso · **Stato:** documenti, UI "strumento, non vetrina" **onesta** (default vuoto + `Non collegato`, esempi solo con «Mostra esempi» + marker, 26 test UI) e backend `myagentd` integrato e testato (483 test); Auto Prompting v2/loop annidati con **verifier indipendente configurabile** (C3), Plan Review, checkpoint/rewind (rewind dirfd/O_NOFOLLOW, C5), subagenti read-only v1, chiarimenti `ask`, streaming token v1, sandbox R2, `http.fetch`, workflow e agenti/team CRUD/validazione, modalità di permesso stile DeepSeek Harness, hardening sicurezza + chiusura residui C5 (redazione centralizzata, budget/token al provider, limiti, ticket/cursore SSE), **backup/ripristino** (B-11), gate di conformità API (A1), client TS generato con ApiClient/auth/stato connessione (B1, 38 test), decisione auth desktop locale (ADR-0022), **guscio Tauri 2 reale + RPM Fedora** con daemon/unità `systemd --user` (A2/C4, ADR-0023/0024); Android con onboarding e layer Ktor per health/pairing (mock); ciclo di vita `myagentd status/start/stop` + lock single-writer + unità systemd hardened (B-14), backup automatico pre-migrazione (SVC-06), API spec'd (`/commands`, `/workspace`, `/projects/{id}/instructions`, `/settings`), sicurezza batch 2 (F-05/F-10/F-15/F-16), CI supply-chain (azioni a SHA, pip-audit, SBOM, license policy, Android/Tauri job, Dependabot), workflow di release + runbook, fonte unica `VERSION`; collegamento UI↔backend live e revisione UI (Muse), firma RPM/COPR, screenshot/visual CI, motore workflow e runtime team non ancora.

## 1. Tesi di prodotto

mYagent è un **agent harness local-first**, non un chatbot e non un wrapper attorno
a un agente di terzi. L'harness possiede il ciclo plan → act → observe → verify,
il contesto, i provider, i tool, le policy, le sessioni, la memoria, i subagenti,
i workflow, i costi e l'audit. Un backend autonomo (`myagentd`) possiede dati,
credenziali, memoria, strumenti e l'esecuzione degli agenti; desktop e Android
sono client sottili che si collegano allo stesso workspace. I modelli, MCP,
skill, plugin, agenti esterni e motori di computer use sono capacità sostituibili
sotto il controllo dell'harness (ADR-0015). Il backend nasce su Fedora come
servizio utente, ma il core è indipendente dal sistema operativo e il contratto
API è unico per tutti i client.

Il vantaggio non sta nel numero di funzionalità. Sta nella **combinazione
governata** di quattro capacità che oggi sono spesso separate:

1. **Pool multi-chiave e multi-provider** nativo, con priorità, failover, budget,
   rate limit e affinità di conversazione — non una chiave per provider.
2. **Team di agenti** con contesti separati, budget ereditati, messaggi tipizzati e
   un coordinatore che controlla il lavoro; non una chat libera tra agenti.
3. **Autonomia sotto policy**: ogni azione passa da un motore di permessi che
   distingue lettura, scrittura, esecuzione, rete, segreti e effetti esterni, e
   che tratta contenuti web, file, plugin e output di altri agenti come non fidati.
4. **Un server, molti dispositivi**: il telefono non conserva chiavi API e non
   crea una seconda istanza dell'agente; si collega al backend via tailnet,
   autenticato e autorizzato.

## 2. Evidenze dalla ricerca

La ricerca completa è in [`docs/research/`](research/README.md). I punti che
cambiano le decisioni di progetto:

- **"OpenAI-compatible" non è un contratto.** Chat Completions è il minimo comune
  denominatore; Responses, strict tool calling, structured output, streaming
  usage ed embedding variano. Servono adapter per dialetto, non un unico client
  generico. Le chiavi dello stesso progetto/organizzazione **condividono** i
  limiti: cinque chiavi non sono cinque volte la capacità. Il modello dati deve
  avere un `quota_group`.
- **Il failover trasparente è sicuro solo prima del primo contenuto utile.** Dopo
  un delta di testo o un tool eseguito non si può rigiocare la richiesta senza
  rischiare duplicazioni; si espone l'errore e si riprende dal checkpoint.
- **MCP è lo standard di fatto, ma è in movimento.** La revisione corrente
  (`2026-07-28`) è stateless e rompe con il modello a sessioni; serve un client
  dual-era. Tool poisoning, tool shadowing e rug pull sono rischi documentati:
  definizioni pinnate, consenso, sandbox e audit sono requisiti.
- **Agent Skills (`SKILL.md`) è il formato portabile**; Claude Code aggiunge campi,
  hook e comandi che richiedono un adattatore. Gli hook eseguono codice fuori
  sandbox: in mYagent saranno opt-in, isolati e senza auto-approvazione.
- **Tauri 2** è il guscio desktop migliore per Fedora-first; Electron resta il
  piano B se WebKitGTK non raggiunge qualità o performance. **Kotlin + Compose**
  è la scelta per Android; **FastAPI + SQLite WAL** per il backend iniziale.
- **Flatpak non è adatto al servizio agente completo** per via del sandbox:
  RPM/AppImage sono i canali "local full mode"; Flatpak è un thin client (o
  richiede permessi espliciti e testati).
- **Accesso remoto:** Tailscale + Serve (niente Funnel, niente port forwarding)
  con pairing applicativo obbligatorio; Headscale/WireGuard come alternative.

## 3. Decisioni architetturali principali

| Area | Decisione | Motivo sintetico | ADR |
|---|---|---|---|
| Core | `myagentd`, servizio autonomo Python 3.12+ / FastAPI | Ecosistema agenti, OpenAPI, tipizzazione Pydantic; indipendente dal client | [ADR-0002](adr/0002-backend-service.md) |
| Desktop | Tauri 2 + React 19 + TypeScript | WebView di sistema, plugin nativi, pacchetti leggeri; UI condivisa | [ADR-0001](adr/0001-desktop-tauri.md) |
| Dati | SQLite WAL + SQLAlchemy 2 + Alembic; PostgreSQL futuro | Zero amministrazione per il single-user; percorso multi-utente | [ADR-0002](adr/0002-backend-service.md) |
| API | REST/JSON + SSE; OpenAPI 3.1; client TS/Kotlin generati | SSE riconnette e attraversa proxy; REST è un contratto stabile | [ADR-0009](adr/0009-api-contract.md) |
| Provider | Adapter per dialetto + pool multi-chiave con `quota_group` | Le API non sono equivalenti e le chiavi non moltiplicano la quota | [ADR-0003](adr/0003-provider-pool.md) |
| Segreti | Vault backend, KEK nel keyring OS, AES-256-GCM; client senza chiavi | I provider key non devono mai lasciare il server | [ADR-0003](adr/0003-provider-pool.md) |
| Agenti | Runtime durevole a step con checkpoint, policy engine e budget | Stop/ripresa, audit, costi controllabili | [ADR-0006](adr/0006-agent-runtime.md) |
| Multi-agente | Coordinatore + task DAG + mailbox tipizzata | Collaborazione controllabile e osservabile | [ADR-0007](adr/0007-multi-agent.md) |
| Workflow | YAML versionato come sorgente, editor visuale dopo | Testabile, diffabile, riusabile via API | [ADR-0008](adr/0008-workflow-yaml.md) |
| Estensioni | MCP dual-era + Agent Skills + manifest nativo `myagent-plugin.yaml` | Standard aperti, permessi espliciti, nessuna compatibilità dichiarata per sentito dire | [ADR-0005](adr/0005-extensibility.md) |
| Android | Kotlin + Jetpack Compose | Integrazione Keystore/notifiche/background e UX nativa | [ADR-0004](adr/0004-android-native.md) |
| Remoto | Tailscale + Serve + pairing; nessuna esposizione pubblica | Zero port forwarding; auth applicativa indipendente dalla rete | [ADR-0010](adr/0010-remote-access.md) |
| Licenza | Apache-2.0 (con notice MIT per parti apicluster) | Garanzia brevettuale e adozione ampia; compatibile con l'ecosistema | [ADR-0011](adr/0011-license.md) |

## 4. Cosa è stato verificato nel repository

- Repository Git mYagent su `main`, con `apicluster/` escluso dalla storia e
  dalle dipendenze.
- `services/myagentd/` (commit `491b65e`): backend con settings, SQLite/Alembic,
  Problem Details, logging redatto, vault envelope, auth/pairing a due listener,
  step-up locale, provider adapter e CRUD credenziali, tool registry, policy,
  approvazioni, budget, worker, run agentici minimali, conversazioni/messaggi,
  SSE `/events`, usage summary/events, pool multi-chiave/quota group/lease,
  Auto Prompting v2 con loop round → task → tool, verifier `model_self_review`,
  replan, Plan Review con piano modificabile e approvazione legata alla
  versione, store ombra dei checkpoint e rewind esplicito con conflitto,
  subagenti read-only sincroni con budget aggregato, tool `ask` con
  `waiting_input`/`pending_input`, risposta via `/runs/{id}/input`, streaming
  token-per-token per chat/agent senza auto-prompt (OpenAI Chat, Anthropic,
  fake; fallback per Gemini/OpenAI Responses), verifier con evidenze
  reali `file`/`command`, sandbox R2 con bubblewrap/allowlist e tool di rete
  `http.fetch` (R3) con allowlist e protezione SSRF, workflow YAML con CRUD e
  validazione statica (DAG v1), profili agente e team con CRUD/validazione
  (M-01 parte 1), hardening sicurezza (root di progetto, tool fs/git, redazione,
  cancel/pausa, checkpoint, limiti API/scope).
  `./scripts/check.sh`: ruff, format, mypy e **483 pytest** verdi (incluso il gate di conformità OpenAPI `test_openapi_conformance.py`, con verifica runtime che tutte le route admin-only rispondono 404 sull'operatore, `test_backup.py` e `test_security_residuals.py`); fake provider deterministico, test isolati senza rete.
- `apicluster` è un proxy multi-router OpenAI/Anthropic maturo, MIT, con 1.414
  test raccolti, console web e un modello di pool di chiavi molto curato. È un
  **riferimento e una sorgente di idee**, non va copiato in blocco: gestisce
  router upstream, non provider nativi, e conserva le chiavi in `.env` in chiaro.
  `.env` e `apikeys.txt` sono ignorati; non sono stati letti né riportati.
- UI React/Vite: Home (nuova conversazione con composer inline), Conversazioni
  (chat a colonna singola), Provider e chiavi (lista read-only) e Impostazioni >
  Utilizzo (documento). Quarta ondata (**A4 — onestà UI**): stato predefinito
  vuoto e `Non collegato`, fixture solo con il switch «Mostra esempi»
  (`sessionStorage` `myagent.esempio`) e marker unico `Modalità esempio: dati
  inventati.` nella sidebar sticky; stati vuoti con causa+azione in tutte le
  viste e stati `loading/error/offline/permission` preparati (`ViewState`);
  fixture generiche senza id modello inventati; un solo verbo «Invia»; target
  interattivi ≥40px; **64 test Vitest** (26 UI + 38 client API), typecheck,
  build, `audit:css` e `api:check`. CSS build 39,8 kB / JS 261 kB. Le schermate
  non sono ancora collegate al backend (B2/B3). Audit in `docs/research/ui-*.md`
  e `docs/04-design-system.md`.
- Client desktop (B1): `apps/desktop/src/api/` con `schema.d.ts` generato da
  OpenAPI (`pnpm api:generate` / `api:check` in CI), `ApiClient` due base URL
  (operatore 8765, admin 8766), `TokenStore` solo in memoria, `AuthService`
  (bootstrap/pairing/refresh/logout/step-up), `ConnectionMonitor`
  (`/health`→`/status`), errori `ApiProblemError` con `trace_id`. 38 test con
  fetch mock. Persistenza keyring, comando nativo di step-up e refresh
  all'avvio sono di C4.
- App Android: onboarding Kotlin/Compose + layer Ktor (health, pairing
  complete/claim/cancel, refresh) con `network_security_config` (cleartext solo
  loopback), 84 test JVM, lint pulito, APK debug; flusso testato con mock/fake,
  non con backend vivo né su dispositivo; token solo in memoria.
- CI: `.github/workflows/ci.yml` esegue backend (Python 3.12 e 3.13), frontend
  (api:check/typecheck/test/audit:css/build), Tauri Linux
  (fmt/clippy/test/build release) e docs (OpenAPI/Redocly, link-check Markdown,
  secret scan).
- Tauri: POC in `apps/desktop/src-tauri/` (Tauri 2, single-instance,
  capability `core:default`), compilato in container `fedora:42` con le
  `-devel` (binario 4,26 MiB, RPM POC 1,47 MB, smoke headless 208 ms/304 MB);
  gate T-03/T-06 superato e scelta `systemd --user` + sidecar rinviato in
  ADR-0023. Sul host mancano ancora le `-devel`, quindi build/RPM reali con
  daemon, tray, notifiche e keyring restano C4/Q-03.

Dettagli: [`docs/research/apicluster-analysis.md`](research/apicluster-analysis.md).

## 5. Funzionalità: priorità

**Must per l'MVP desktop (Fase 4–5)**

- Backend servizio, SQLite, auth locale/dispositivi, pairing con conferma,
  admin API su listener locale separato.
- Provider adapter per OpenAI (Responses/Chat), Anthropic, Google Gemini,
  DeepSeek e OpenAI-compatible (che copre OpenRouter/Groq/Mistral), Ollama,
  LM Studio; modello con più chiavi e `quota_group`.
- Chat streaming, conversazioni, storico, modello/provider selector, slash
  commands di base, costi e token.
- Runtime agente: piano strutturato, tool, checkpoint, stop/riavvio, budget,
  modalità manuale/assistita/autonoma, approvazioni; Auto Prompting v2 con loop
  annidati (round → task → tool), verifier etichettato e replan.
- Tool iniziali Must: filesystem nel workspace, shell con approvazione, git,
  HTTP allowlist, memoria locale, richieste all'utente.
- Desktop Tauri Fedora RPM con tray, notifiche, collegamento al daemon.
- Sicurezza di base: vault, redazione log, API auth, audit, CSP, backup.

**Release 0.1 completa (fino a Fase 8)**

- Android APK con pairing confermato, chat, attività, stop, approvazioni,
  notifiche e accesso remoto via tailnet.
- Porting e stabilizzazione secondo Fase 9–10 (release 1.0).

**Should (Fase 6–7)**

- MCP dual-era, skill native/import Claude, manifest plugin, hook sandboxati.
- Workflow YAML, team multi-agente, memoria semantica per progetto, azioni
  programmate, ricerca web/RAG, lettura documenti, delega ad agente, editor e
  terminale, export/import, token API per automazioni.

**Could / dopo MVP**

- Editor visuale dei workflow, webhook, marketplace firmato, A2A/ACP, sandbox VM
  per codice non fidato, multi-utente, provider extra, sincronizzazione tra più
  server.
- **Computer use desktop (Fase 11, post-1.0)**: cattura schermo e controllo
  mouse/tastiera con HUD, takeover umano, stop e conferma locale delle azioni
  distruttive. Prima opzione: bridge MCP opzionale a
  [DeskDive v0.2.0](https://github.com/lymvista/DeskDive/tree/v0.2.0), mai
  esposto a client remoti. Analisi in
  [`research/deskdive-v0.2.0.md`](research/deskdive-v0.2.0.md).

Non obiettivi di v1: SaaS multi-tenant, esposizione pubblica, iOS, provider key
sui client, "compatibilità Claude Code totale". Vedi
[`docs/01-requirements.md`](01-requirements.md) per i requisiti numerati.

## 6. Stato dei deliverable

| Deliverable | Stato | Evidenza |
|---|---|---|
| Ispezione repository e apicluster | Completata | [`docs/research/apicluster-analysis.md`](research/apicluster-analysis.md) |
| Ricerca panorama agenti, protocolli, piattaforme, provider | Completata | [`docs/research/`](research/README.md) |
| Requisiti, architettura, sicurezza, API, design system, roadmap | Completata | [`docs/`](README.md) |
| Logo e design token | Completati | [`apps/desktop/public/brand/mark.svg`](../apps/desktop/public/brand/mark.svg), [`docs/04-design-system.md`](04-design-system.md) |
| Home, Conversazioni, Provider e chiavi, Impostazioni > Utilizzo (anteprima) | Completate, compilate, "strumento, non vetrina" e oneste (A4: default vuoto, esempi opzionali) | [`apps/desktop`](../apps/desktop), screenshot [`01-dashboard-preview.png`](screenshots/01-dashboard-preview.png), [`02-settings-usage-preview.png`](screenshots/02-settings-usage-preview.png), [`03-conversation-preview.png`](screenshots/03-conversation-preview.png), [`04-providers-preview.png`](screenshots/04-providers-preview.png) |
| Backend `myagentd` — primo nucleo | In corso, integrato e testato | [`services/myagentd`](../services/myagentd); 483 test |
| Verifier indipendente (C3) | Implementato: `MYAGENTD_VERIFIER_*` + `input.verifier`, etichette veritiere, fail-closed | `runtime/engine.py`, `runtime/autoprompt.py`, `pool/manager.py`; 14 test |
| Backup/ripristino (B-11) | Implementati: API admin + CLI, checksum, cifratura segreti, restore atomico, upgrade/rollback testati | `myagentd/backup/`, `api/routers/backup.py`, `cli/main.py`; 9 + 12 test |
| Backup pre-migrazione (SVC-06) | Implementato: snapshot SQLite WAL-safe, manifest/sha256, ultimi 5, fail-safe | `db/migrate.py`; 22 test in `tests/test_migration_backup.py` |
| Ciclo di vita (B-14) | Implementato: `status/start/stop`, lock single-writer, unità hardened | `cli/lifecycle.py`, `core/daemon_lock.py`, `packaging/myagentd.service`; 8 test |
| Release + CI supply-chain | Workflow `release.yml`, runbook, CHANGELOG, `VERSION` unico; CI con SBOM/license/pip-audit/azioni a SHA/Dependabot/Android | `.github/workflows/{ci,release}.yml`, `scripts/*`, `docs/release.md` |
| Sicurezza C5 | Chiusi/ridotti: redazione centralizzata, F-14, F-12, F-13, F-09, F-04 | `tests/test_security_residuals.py` (19); `docs/03-security.md` aggiornato |
| Auto Prompting v2 + loop annidati | Implementati nel runtime (verifier modello) | `runtime/autoprompt.py`, test dedicati; task sequenziali, verifier non indipendente |
| Plan Review | Implementato (senza esplorazione read-only) | `plan_review`, `PATCH /runs/{id}/plan`, `POST /runs/{id}/plan/approve`; 7 test dedicati |
| Workspace checkpoint + rewind | Implementati (non annullano shell/rete/DB) | Store ombra, `GET /runs/{id}/checkpoints`, `POST /runs/{id}/rewind`; 9 test dedicati; esclusi `.env`/chiavi/oversize |
| Subagenti read-only v1 | Implementati (sincroni, R0-only, profondità 1) | Tool `subagent`, run figlio con `parent_run_id`, budget aggregato; 7 test dedicati |
| Chiarimenti `ask` / `waiting_input` | Implementati (TTL 600s, nessun timeout automatico) | Tool `ask`, `pending_input`, `POST /runs/{id}/input`, step `wait`; 3 test dedicati |
| Streaming token-per-token v1 | Implementato per chat e agent senza auto-prompt | Delta SSE reali; OpenAI Chat/Anthropic/fake stream veri, Gemini/Responses fallback; 12 test dedicati |
| Verifier con evidenze reali | Implementato per Auto Prompting | Evidenze `file`/`command` + `reviewer`; `verified` richiede evidenza reale passed; regole deterministiche |
| Sandbox R2 | Implementata (Linux/bubblewrap, allowlist) | `sandbox/bwrap.py`; sistema ro, root progetto rw, niente rete; 6 test dedicati; no Windows/macOS |
| Tool di rete `http.fetch` | Implementato (R3, allowlist, SSRF) | Solo GET/HEAD, redirect non seguiti, contenuto untrusted, query omessa da log/audit; 9 test dedicati |
| Workflow YAML (CRUD + validazione) | Implementati (motore non ancora) | `GET/POST/PATCH/DELETE /workflows`, `POST /workflows/{id}/validate`, DAG v1; 17 test dedicati; ADR-0020 |
| Sicurezza backend (hardening) | Implementata (F-01..F-16 selezionati) | Root progetto, git/fs denylist, redazione tool/messaggi, cancel/pausa, checkpoint, scope/limiti/SSE; 41 test di sicurezza dedicati |
| Agenti e team (definizioni) | Implementati (CRUD/validazione; runtime non ancora) | `GET/POST/PATCH/DELETE /agents`, `/teams`, ETag/If-Match, limiti, `409 agent_in_use`; 9 test; ADR-0021 |
| Modalità di permesso + auto-review | Implementate (backend, API; UI selettore in anteprima) | `permission_mode` in `POST /runs`, 4 modalità, revisore fail-closed, 37 test dedicati; [design](research/myagent-permission-modes-design.md) |
| App Android | Onboarding + layer Ktor health/pairing (mock) | [`apps/android`](../apps/android); 84 test JVM, APK debug, INTERNET, cleartext solo loopback; non verificato su dispositivo |
| Motore workflow / runtime team | Progettati, non implementati | [`workflow-engine-design.md`](research/workflow-engine-design.md), [`team-design.md`](research/team-design.md) |
| Guscio Tauri 2 + RPM Fedora | **Guscio reale + RPM** (A2/A3 → C4) | `apps/desktop/src-tauri/` (tray, notifiche, keyring, autostart, comandi nativi bootstrap/step-up/refresh), `packaging/` (RPM con daemon in venv per-utente + unità `systemd --user`), ADR-0022/0023/0024, `docs/user/fedora-install.md`; build/RPM verificati in container `fedora:42`, firma assente; linking UI ai comandi nativi ancora da fare |
| Client API TS + drift gate | **Implementato** (B1) | `apps/desktop/src/api/` (schema generato, ApiClient, auth, connessione), `pnpm api:check` in CI; 38 test |
| Collegamento UI↔backend live (B2/B3) | **Non ancora**: prototipo B2 parcheggiato su `wip/b2-live-conversation`; da riprendere lato UI/Muse | nessuna funzionalità finta; B1 pronto in `apps/desktop/src/api/` |
| Repository Git mYagent (main) | Fatto | `apicluster` escluso; storia e licenza separate |

**Regola di verità:** le schermate partono con **stato vuoto** e `Non collegato`;
i dati di esempio compaiono solo attivando «Mostra esempi» e sono dichiarati dal
marker `Modalità esempio: dati inventati.`.
Le azioni che richiedono il backend spiegano di non essere collegate. Nessun
risultato di agente, provider o connessione è simulato. Il backend è testato in
modo isolato con provider finto e test e2e; il client TS esiste e ha i suoi
test, ma le schermate non lo chiamano ancora (B2/B3).

## 7. Prossimi passi immediati

1. Completare il backend: motore workflow (progetto in
   `docs/research/workflow-engine-design.md`) e runtime team (progetto in
   `docs/research/team-design.md`); poi reviewer indipendente. Pool multi-chiave,
   Auto Prompting v2/loop annidati, Plan Review, checkpoint/rewind, subagenti
   read-only v1, chiarimenti `ask`, streaming token v1, verifier con evidenze
   reali, sandbox R2, `http.fetch`, workflow CRUD/validazione, agenti/team
   CRUD/validazione e hardening di sicurezza sono già nel runtime.
2. Collegare Home, Conversazioni, Utilizzo e Provider e chiavi agli endpoint
   reali con il client TS generato (B2/B3: chat + SSE + stop, poi provider e
   chiavi via admin+step-up), rimuovendo le fixture solo quando il flusso è
   verificato; generare il client Kotlin e completare Android.
3. Guscio Tauri reale (tray, notifiche, keyring, step-up nativo) e RPM Fedora
   di sviluppo con daemon e unità `systemd --user`; verificare su dispositivo
   Android (rete, pairing, chat, approvazioni, notifiche).
4. CI multipiattaforma (Tauri, Android, screenshot), firme, SBOM, pen test
   residui e release 0.1.

La sequenza dettagliata è in [`docs/05-roadmap.md`](05-roadmap.md) e
[`docs/06-initial-tasks.md`](06-initial-tasks.md).

## 8. Rischi principali

| Rischio | Impatto | Mitigazione |
|---|---|---|
| Scope troppo ampio (agenti + team + workflow + mobile + 5 OS) | Alto | MVP a fette verticali; gate per ogni fase; niente feature "per figura" |
| Packaging Python/sidecar e WebKitGTK su Fedora | Medio-alto | POC misurabile prima di bloccare lo stack; Electron come piano B |
| Prompt injection / esfiltrazione dati | Alto | Policy engine, provenienza, egress, approvazioni, sandbox, nessun segreto nei client |
| Provider API in rapida evoluzione | Medio | Adapter per dialetto, capability fail-closed, test di contratto, cataloghi versionati |
| Chiavi multiple non aumentano la quota | Medio | `quota_group`, budget ledger, errori per progetto/organizzazione |
| Flatpak non compatibile con l'agente locale completo | Medio | RPM/AppImage primari; Flatpak thin client |
| Churn di standard (MCP, A2A, ACP) | Medio | Versioni pinnate, dual-era, interfacce isolate |
| Sovraccarico cognitivo della UI | Medio | Gerarchia, modalità progressive, design system e test utente per schermata |

Le stime relative e i criteri di uscita sono in [`docs/05-roadmap.md`](05-roadmap.md).
