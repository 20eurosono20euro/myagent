# 09 — Cosa c'è da svolgere: priorità e piano

> Data: 21 dicembre 2026 · Analisi READ-ONLY (scritto solo questo file).
> Fonti: `RIPRESA-PROGETTO.txt`, `docs/00`, `01`, `04`, `05`, `06`, `docs/research/*`, `README.md`, `.github/`, codice `services/myagentd`, `apps/desktop`, `apps/android`.
> Verificato nel codice: 321 test pytest raccolti; 17 test Vitest verdi (rieseguiti); 0 riferimenti a `fetch`/`EventSource`/`axios`/`/api/v1` in `apps/desktop/src`; `SUPPORTED_RUN_KINDS = ("agent",)` (`runtime/service.py:55`); nessun `src-tauri` né `Cargo.toml`; `webkit2gtk-4.1`/`-devel` assenti; verifier `model_self_review` (`runtime/autoprompt.py`); nessuna route `/workflows/{id}/runs`; CLI senza `status/start/stop`. Il resto è da audit documentali (`api-conformance.md`, `security-audit.md`, `ui-round2-final.md`, RIPRESA).
>
> **Aggiornamento 23/12/2026 (dopo il batch infra 2):** chiusi in più rispetto
> a sotto: **B-14** (CLI `status/start/stop`, lock single-writer, unità
> hardened), **SVC-06** (backup pre-migrazione), backup hardening/upgrade test,
> API spec'd (`GET /commands`, `/workspace`, `/projects/{id}/instructions`,
> `GET/PATCH /settings`), sicurezza batch 2 (F-05/F-10/F-15/F-16), CI
> supply-chain (azioni a SHA, pip-audit, SBOM, license policy, Android job,
> Dependabot), release workflow + runbook + CHANGELOG, `VERSION` unico.
> Backend a **483 pytest**. Restano: UI live lato Muse (B2/B3/C1/C2 + F-02),
> firma RPM/COPR, screenshot/visual CI, pinning DNS/TLS provider, blocco
> schema più nuovo, `usage_summary` in Python, test con `systemd --user` vivo,
> Android/desktop E2E reali. Dettagli in `AGENT_COORDINATION.md`.
>
> **Aggiornamento A1–C4 (22/12/2026):** oltre a A1–B1 sotto, chiusi anche
> **C3** (verifier indipendente), **B-11** (backup/ripristino), **C5** (residui
> di sicurezza: redazione centralizzata, F-14, F-12, F-13, F-09, F-04) e **C4**
> (guscio Tauri 2 reale con tray/notifiche/keyring/autostart/comandi nativi +
> RPM Fedora con daemon e unità, ADR-0024, `docs/user/fedora-install.md`); CI
> con job Tauri Linux, link-check Markdown e secret scan; backend a **483
> pytest**. Restano: B2 (collegare la UI al client/daemon; prototipo in
> `wip/b2-live-conversation`), B3/C1/C2 lato UI, B-14 (CLI status/start/stop,
> lock), firma RPM/repo, Android CI, screenshot CI, SBOM. Dettagli in
> `AGENT_COORDINATION.md`.
>
> **Aggiornamento A1–B1 (22/12/2026, dopo l'analisi):** chiusi **A1** (gate
> automatico OpenAPI↔route/JSON Schema in
> `services/myagentd/tests/test_openapi_conformance.py`, status/header/
> idempotenza/ETag/Location, schema Run/eventi, filtro `since`, usage series +
> display name, blocchi `tool_call`/`tool_result` nei messaggi, tag admin su
> `/models/refresh`; backend a **381 pytest**), **A2** (POC Tauri 2 compilato in
> container Fedora 42, RPM POC, gate T-03/T-06 e scelta `systemd --user` in
> ADR-0023), **A3** (flusso auth desktop locale in ADR-0022, contratto §3.1,
> verifica runtime 404 di tutte le route admin sull'operatore), **A4** (UI
> onesta: default vuoto/`Non collegato`, «Mostra esempi» + marker unico, stati
> vuoti/preparati, fixture generiche, target ≥40px; 26 test UI) e **B1** (client
> TS generato da OpenAPI, ApiClient due listener, TokenStore in memoria,
> AuthService, ConnectionMonitor, `pnpm api:check` in CI; 38 test API; totale
> UI 64 test). Dettaglio in `02-api-contract.md` §"Aggiornamento A1",
> ADR-0022/0023 e `docs/04-design-system.md`. Il prossimo blocco è **B2**
> (Conversazione reale: chat+SSE+stop), poi B3, C1–C5. I numeri qui sotto
> restano la fotografia dell'analisi originale.

## 1. Dove siamo

Oggi **il prodotto non esiste ancora per un utente**: esiste un backend solido e un'anteprima. `myagentd` fa chat, run agentici con tool/policy/approvazioni/budget, SSE, usage, subagenti e sandbox, con test verdi, ma si usa solo via API/CLI. La UI desktop (4 viste, 17 test) è credibile ma usa fixture dichiarate e non chiama il backend: l'invio non parte, nessun dato reale arriva. Android ha onboarding e layer Ktor per health/pairing provato solo con mock: niente pairing reale, chat o notifiche. Tauri, RPM e avvio del daemon dal desktop non esistono; `myagentd` non ha `status/start/stop`. Workflow e team sono solo definizioni CRUD (nessun motore, `POST /runs` accetta solo `kind=agent`); il verifier è `model_self_review`, non indipendente; backup/ripristino (criterio MVP 6) non ha endpoint né CLI. Il collo di bottiglia non è il backend: è il percorso **installo → configuro una chiave → chat → approvo un'azione**, oggi interrotto in tre punti (contratto, client/auth, guscio/packaging).

## 2. Cosa manca per un MVP desktop usabile in locale (dal basso verso l'alto)

1. **Ambiente e gate Tauri** (sblocca il packaging): installare `webkit2gtk4.1-devel` e le altre `-devel` (serve root, oggi mancano), POC guscio + spec RPM in container, decidere **sidecar PyInstaller o unità `systemd --user`** per `myagentd`. Senza questa decisione il packaging è doppio.
2. **Contratto/API che la UI consuma**: drift di status/header/idempotenza/schema `Run`; `GET /commands`; serie temporale usage + display name; blocchi `tool_call`/`tool_result` nei messaggi (o decisione che `trace` è l'unica fonte); dati provider (spesa/budget, ultimo test, `cost_hint`); tag `admin` su `/models/refresh`; risposta esplicita per `kind=team|workflow`; **gate automatico di conformità** OpenAPI↔route. Le operazioni implementate sono 78 su 158: la UI usa quelle esistenti, non le 80 mancanti.
3. **Flusso auth locale del desktop** (blocco invisibile): il desktop è un dispositivo; serve bootstrap admin (solo loopback, solo senza dispositivi) → `pairing/start` → `complete` → `confirm` admin → `claim` operatore, più **step-up** con token monouso scritto da `myagentd admin-token` in `$XDG_RUNTIME_DIR/myagentd/admin-token.json`. Oggi la UI non può farlo senza terminale: va progettato (helper Tauri/CLI locale) e testato; l'admin resta solo su 127.0.0.1:8766, mai in tailnet.
4. **Client TS generato + ApiClient**: due base URL (operatore 8765, admin 8766), token in memoria, refresh, stato connesso/non collegato, errori `Problem` con `trace_id`.
5. **Collegamento UI** in ordine: pilota → chat con streaming SSE e stop → Provider e chiavi (admin + step-up) → run/approvazioni/plan review/costo nel thread → Utilizzo; stati loading/errore/offline/permesso negato/vuoti; fixture rimosse solo a E2E verificato.
6. **Verifier indipendente**: provider/modello diverso o almeno chiamata senza contesto del generatore, evidenze reali invariate; non blocca la UI ma senza questo `verified` non è credibile.
7. **Tauri + packaging Fedora**: shell, tray, notifiche, single-instance, keyring, avvio/stop daemon, unità systemd, RPM/desktop file/icona. Senza questo non c'è "MVP desktop".
8. **Backup/ripristino** (criterio 5.1 n.6, oggi assente): API/CLI minima + test in directory pulita; non serve al primo uso quotidiano ma va chiuso prima di dichiarare l'MVP completo.
9. **Android pairing reale + chat**: post-MVP, fuori dal gate 5.1; riprendere a API congelate.
10. **QA/sicurezza/doc**: redazione centralizzata, segreti nei delta SSE, TOCTOU rewind, scope dei ticket SSE; CI con Android/Tauri/screenshot/secret scan/SBOM; aggiornare contract/OpenAPI/README/00/05/03.

**Workflow F1 e team F1: rimandati dopo l'MVP desktop.** Non sono nei criteri di uscita §5.1 e non hanno un consumatore nell'app; oggi `POST /runs` rifiuta `kind=team|workflow` con `validation_error` (400) mentre OpenAPI e contratto li ammettono. Prima si chiude la promessa (codice d'errore stabile o rimozione dal contratto + OpenAPI), poi si costruisce il motore quando c'è una UI che lo usa.

## 3. Piano in 3 orizzonti

Assunzione: **2 sviluppatori full-stack in parallelo** (come `docs/05-roadmap.md` §1); con 1 persona allungare ~1,7×. S/M/L = fetta piccola (entro 1 giorno), media (2–4 giorni), grande (oltre 4 giorni, da scomporre): sono relative, non impegni. Orizzonti cumulativi; dettagli packaging in `06-platform-release.md`, estensioni in `07-extensibility.md`.

### Oggi/domani (1–3 giorni)

In parallelo: A1 su un fronte, A2→A3 sull'altro, A4 nel mezzo (è indipendente).

- **A1 — Gate di conformità + allineamento API.** Obiettivo: la UI può fidarsi di status/header/schema. Aree: `myagentd/api/deps.py`, `routers/{chat,runs,providers,workflows}.py`, `runtime/service.py`, `api/schemas.py`, `tests/`, `docs/api/openapi.yaml` + `contract.md`. Dip.: —. DoD: test automatico che valida le risposte contro OpenAPI (rosso sui drift attuali, verde dopo); `Idempotency-Key` obbligatoria su `POST /runs` e decisione approvazione; pause/resume/cancel `202`; `Location` su `/runs` e retry; `ETag` su `GET /runs/{id}` e `PATCH plan`; `plan_version`/`checked_at`/`previous_status` coerenti; tag `admin` su `/models/refresh`; test che fissavano il vecchio comportamento aggiornati. Effort M. Rischio: test agganciati al drift (`test_chat.py:583`, `test_providers.py:939`).
- **A2 — POC Tauri + packaging + decisione sidecar/systemd.** Obiettivo: sapere se lo stack regge e come parte il daemon. Aree: nuovo `apps/desktop/src-tauri/`, `docs/adr/` (esito gate T-06), `Makefile`; prerequisito: installare `-devel` come root. DoD: finestra che carica la build Vite, tray/notifica/single-instance, `cargo build`; build RPM in container; numeri avvio/memoria; decisione scritta Tauri/Electron e sidecar/systemd. Effort S/M. Rischio: alto (dipendenze di sistema fuori dal repo, glibc della base).
- **A3 — Decisione bootstrap/pairing/step-up per il desktop.** Obiettivo: flusso locale unico, senza terminale per l'utente e senza admin in tailnet. Aree: `docs/api/contract.md` §3, `docs/03-security.md`, `auth/service.py`, `cli/main.py`, helper Tauri. Dip.: A2. DoD: ADR/contratto con la sequenza completa; token step-up su file 0600 letto solo dal guscio locale; test di non-esposizione admin (operatore→404). Effort S. Rischio: sicurezza/UX.
- **A4 — Onestà UI (P0 di `ui-round2-final.md`).** Obiettivo: nessun dato finto non etichettato mentre si costruisce sopra. Aree: `preview/*`, `ConversationView.tsx`, `StartView.tsx`, `App.test.tsx`, `docs/04-design-system.md`. Dip.: —. DoD: niente «Fatto/I test passano/12 test superati» o modelli inventati senza marker; «Esempio» visibile anche ≤760px; un solo stato esempio; test e doc aggiornati nello stesso commit. Effort S. Rischio: basso (test agganciati alla copy).

### Questa settimana (5–8 giorni)

In parallelo: B1→B2 su un fronte, B3 sull'altro appena B1 è pronto; il provider del pilot si semina via CLI.

- **B1 — Client TS generato + ApiClient/auth.** Obiettivo: primo strato di rete reale. Aree: nuovo `apps/desktop/src/api/` (client da `openapi.yaml` + wrapper), `package.json`, job CI di drift. Dip.: A1, A3. DoD: bootstrap→pairing→claim→refresh contro daemon vero; token solo in memoria; switch 8765/8766; stato connesso/non collegato; 401/403/refresh gestiti; generazione riproducibile in CI. Effort M. Rischio: drift se il client è scritto a mano; refresh concorrente.
- **B2 — Schermata pilota: Conversazione reale.** Obiettivo: chat con persistenza e streaming dal backend. **Scelta di pilota: Conversazione** (valore utente massimo, listener operatore già maturo; per il pilot il provider si semina via CLI). Aree: `ConversationView.tsx`, `App.tsx`, `Sidebar.tsx`, hook SSE/ticket; `GET/POST /conversations`, `messages`, `/events`; provider fake nei test. Dip.: B1. DoD: creo conversazione, invio, delta SSE, stop, ricarico e la cronologia persiste; riavvio daemon e riapertura ok; stati loading/errore/vuoto; nessuna fixture quando connesso. Effort L. Rischio: riconnessione SSE/Last-Event-ID, drift envelope, doppio conteggio messaggi.
- **B3 — Provider e chiavi reali (admin + step-up).** Obiettivo: prima configurazione fatta dalla UI. Aree: `ProviderView.tsx`, `providers/admin_service.py`, `routers/providers.py`, helper step-up; gap §3.3 di `api-conformance.md` (spesa/budget, ultimo test, `cost_hint`) o loro omissione esplicita. Dip.: A3, B1. DoD: aggiungo provider + 2 chiavi, chiavi mascherate, nessun segreto al client, `If-Match`, step-up che scade e si rinnova, E2E. Effort L. Rischio: doppio listener, flusso step-up, idempotenza delle create.

### Prossime 2–4 settimane

- **C1 — Run agentici, approvazioni, plan review e costo nel thread.** Obiettivo: primo task reale dall'interfaccia. Aree: `StartView.tsx`/`ConversationView.tsx`, `runs.py`, `/events`, `approvals`; blocchi tool in `Message.content` o decisione `trace`; `GET /commands`. Dip.: B2, B3. DoD: avvio run agent, piano visibile, approvazione con hash/rischio/scadenza, stop/riprendi, `waiting_input`, costo; E2E con fake e un run reale a budget basso. Effort L. Rischio: stato run/stream complesso; idempotenza decisioni.
- **C2 — Utilizzo reale (serie temporale).** Obiettivo: 7/30/90 giorni da backend. Aree: `GET /usage/summary` o endpoint dedicato, `UsageSection.tsx`, OpenAPI/client. Dip.: A1, B1. DoD: bucket giornalieri per modello/provider, display name, totale richieste; UI alimentata; test. Effort M. Rischio: decisione di contratto da congelare.
- **C3 — Verifier indipendente.** Obiettivo: verdetto non auto-prodotto. Aree: `runtime/autoprompt.py`, `runtime/engine.py`, config provider/verifier, test. Dip.: —. DoD: reviewer configurabile (provider/modello diverso o contesto separato), evidenze reali invariate, `verified` solo con evidenza `passed`, test casi `unverified`. Effort M. Rischio: costo/latenza extra, falsi unverified.
- **C4 — Tauri shell + RPM Fedora + ciclo di vita servizio.** Obiettivo: MVP installabile. Aree: `src-tauri/`, tray, notifiche, keyring, `myagentd status/start/stop` (B-14), unità `systemd --user`, RPM/desktop file/icona (Q-03). Dip.: A2, B1–B3, C1. DoD: installazione pulita Fedora; tray avvia/ferma il servizio; bootstrap/pairing senza terminale; chat + run; rimozione senza segreti orfani; procedura documentata. Effort L. Rischio: packaging/WebKitGTK, doppia vita guscio-servizio.
- **C5 — QA, sicurezza e documenti di fase.** Obiettivo: chiudere i debiti che il collegamento rende reali. Aree: redazione centralizzata (`runtime/service.py`, `AuditRepository`), delta SSE con segreti spezzati, TOCTOU rewind, scope ticket SSE; `.github/workflows/ci.yml` (Android, screenshot, secret scan, SBOM); `README`, `docs/00`, `05`, `03`. Dip.: B2, C1. DoD: test di regressione per ogni fix; CI verde con i nuovi job; documenti di stato allineati; backup/ripristino (B-11) incluso o dichiarato residuo esplicito. Effort M. Rischio: regressioni di streaming/redazione.

## 4. Cosa tagliare/rimandare (criterio: serve al percorso installo→configuro→chat→run→costo?)

- **Workflow engine F1 (E-06): dopo l'MVP desktop.** Non è nei criteri 5.1, non ha UI né uso quotidiano; oggi si chiude solo la promessa del contratto (`400` esplicito o rimozione di `kind=workflow`/`/workflows/{id}/runs` da OpenAPI). Design pronto in `workflow-engine-design.md`.
- **Runtime team F1 (M-01): dopo l'MVP desktop** (Fase 7). Definisce già CRUD/validazione; il runtime ha costo alto e nessun consumatore nell'app. Niente schermata Agenti & team.
- **Android pairing reale/chat:** fuori gate 5.1; riprendere a API congelate (Fase 8). L'onboarding + mock attuale resta.
- **MCP, skill, plugin/hook, memoria/RAG, ricerca web, schedulazioni, push, webhook, export/import conversazioni, API token, editor/terminale, allegati/file (`/files`), i18n:** Fase 6+; nessuna serve al primo uso quotidiano. Niente UI "in arrivo".
- **Computer use (DeskDive, Fase 11):** post-1.0, per decisione già presa.
- **Multi-OS (Ubuntu/Debian/Windows/macOS):** Fedora first; ogni OS aggiunge firme, servizi e test che oggi non esistono.
- **Non tagliare:** conformità API, client/auth, verifier indipendente, redazione/segreti, backup (criterio 5.1), E2E, test.

## 5. Rischi principali e cose da non fare

- **R1 — Packaging Tauri/WebKitGTK/sidecar su Fedora (alto).** La `-devel` non c'è e richiede root; il daemon non ha `status/start/stop`; sidecar vs systemd non deciso. Riduzione: A2 in "oggi/domani" con gate esplicito e fallback Electron solo su numeri; decidere il modello di avvio prima del packaging.
- **R2 — Contratto e UI che divergono (medio-alto).** 80 operazioni mancanti e drift reale su status/header/schema: la UI può "funzionare" con dati finti. Riduzione: A1 + client generato + E2E contro daemon vero + CI drift; rimuovere le fixture solo dopo E2E.
- **R3 — Auth/admin/step-up (medio-alto).** Due listener, step-up da CLI, token locale: la UI si rompe dopo pochi minuti o, peggio, si allarga l'admin per comodità. Riduzione: A3, helper solo locale, test operatore→404 sulle route admin, nessun admin in tailnet, token in memoria/keyring.
- **R4 — Scope che rientra (alto).** Workflow/team/Android/MCP sembrano "quasi pronti" e rubano i giorni del collegamento. Riduzione: questo documento come unica lista; le voci §4 non si riaprono senza un motivo legato al percorso MVP.
- **R5 — Sicurezza del runtime quando diventa visibile (medio).** Segreti nei delta SSE, redazione non centralizzata, TOCTOU rewind, ticket SSE per workspace. Riduzione: C5 prima di esporre run reali in UI; test di regressione; aggiornare `03-security.md`.
- **Non fare:** UI finte o dati inventati per feature backend mancanti (run/approvazioni/budget/workflow/team); esporre l'admin in tailnet; chiavi o token nel client o in `localStorage`; saltare gate di conformità o test per "arrivare prima"; dichiarare fatto senza E2E contro `myagentd` reale; auto-approvazioni o `verified` senza evidenza; iniziare Android/multi-OS/workflow/team prima dell'MVP.

## 6. Due scenari

**Se avessi 1 sola settimana.** Consegnerei: A1 (API conformi + gate), A2/A3 (POC Tauri e decisione auth locale), B1 (client TS + auth/bootstrap/pairing/refresh), B2 (pilota Conversazione con streaming e cronologia reale) e, se resta tempo, B3. Risultato: uno sviluppatore avvia `myagentd` a mano, apre la build web (o una finestra Tauri grezza) e fa chat vera con un provider configurato da CLI/UI. **Restano:** Tauri/RPM installabile, run e approvazioni in UI, Utilizzo, verifier indipendente, backup, workflow/team, Android, fix di sicurezza e CI. Non è ancora installabile da un utente normale.

**Se avessi 4 settimane.** Consegnerei l'MVP desktop locale su Fedora: RPM con app Tauri + daemon avviato/spento da tray, bootstrap/pairing/step-up senza terminale, Provider e chiavi reali, chat in streaming persistente, run agentico con piano/approvazioni/costo/stop-ripresa nel thread, Utilizzo reale, verifier indipendente, gate di conformità, redazione/SSE sistemati, CI e docs aggiornati. **Restano:** workflow F1, team F1, Android reale, MCP/skill/plugin, memoria/RAG, push, multi-OS, firme/SBOM, release 0.1. Con 1 persona e 4 settimane il perimetro realistico si ferma a chat + provider + Tauri di sviluppo: run/approvazioni in UI e packaging completo slittano.

## Prossimi 5 task concreti (in ordine)

1. **Gate di conformità + allineamento API** — parti da `docs/research/api-conformance.md` §4 e `docs/api/openapi.yaml`; tocca `services/myagentd/myagentd/api/` e i test; aggiorna `docs/api/contract.md`.
2. **POC Tauri + packaging + decisione bootstrap/step-up** — parti da `docs/api/contract.md` §3, `docs/06-initial-tasks.md` (T-03/T-04/T-06), `docs/planning/06-platform-release.md` §3–4; esito in `docs/adr/`.
3. **Client TS generato + auth/bootstrap/pairing/refresh** — parti da `docs/research/api-conformance.md` §3.3 e `services/myagentd/myagentd/auth/`; nuovo `apps/desktop/src/api/`.
4. **Pilota Conversazione (chat + SSE + stop)** — parti da `docs/04-design-system.md` §7.5, `apps/desktop/src/components/ConversationView.tsx`, `docs/api/contract.md` §6 e `docs/research/api-conformance.md` §3.1.
5. **Provider e chiavi reale (admin listener + step-up)** — parti da `docs/research/api-conformance.md` §3.3, `docs/04-design-system.md` §7.6, `apps/desktop/src/components/ProviderView.tsx`.
