# Backlog iniziale e preparazione allo sviluppo

> **Stato:** task di Fase 3–4. Il backlog non è ancora riconciliato voce per
> voce dopo il primo nucleo backend (commit `24e4dfb`): vedi
> [`services/myagentd/README.md`](../services/myagentd/README.md) per ciò che è
> realmente implementato e testato. Tauri, Android e collegamento UI↔API non sono
> completati. Le stime sono in giorni-uomo indicativi.

## 1. Definition of Done comune

Un task è done solo quando:

- il codice compila e i test rilevanti passano in CI;
- esiste un test automatico del comportamento o una motivazione esplicita;
- gli errori sono gestiti con un messaggio azionabile e un `trace_id`;
- non introduce segreti in log, config, prompt o test;
- aggiorna documentazione/contratto API se cambia un'interfaccia;
- non rompe i client generati (TypeScript/Kotlin) o le migrazioni;
- per la UI: screenshot aggiornato e stato demo/connesso dichiarato;
- per la sicurezza: impatto sul threat model valutato.

## 2. Task completati in questa consegna

| ID | Task | Evidenza | Stato |
|---|---|---|---|
| D-01 | Ispezione repository e `apicluster` senza modifiche | [`research/apicluster-analysis.md`](research/apicluster-analysis.md) | DONE |
| D-02 | Ricerca competitiva, protocolli, tecnologia, provider | [`docs/research/`](research/README.md) | DONE |
| D-03 | Requisiti, architettura, sicurezza, API, design system, roadmap | [`docs/`](README.md) | DONE |
| D-04 | Logo provvisorio e design token | [`apps/desktop/public/brand/mark.svg`](../apps/desktop/public/brand/mark.svg), [`tokens.css`](../apps/desktop/src/styles/tokens.css) | DONE |
| D-05 | Dashboard React con dati demo, stati interattivi onesti | [`apps/desktop`](../apps/desktop) | DONE |
| D-06 | Screenshot reale 1600×900 e test/build | [`01-dashboard-preview.png`](screenshots/01-dashboard-preview.png) | DONE |
| D-07 | ADR e contratto API iniziale | [`adr/`](adr/), [`api/contract.md`](api/contract.md) | DONE |

> Nota: `D-01` ha confermato che la root non è un repository Git mYagent e che
> `apicluster` è un repo annidato con 56 file modificati. La sua integrazione è
> un task esplicito (T-01), non è stata fatta di nascosto.

## 3. Preparazione — prima di scrivere il backend

**Stato al 21 dicembre 2026:** T-01 è completato (repository Git inizializzato, 
`apicluster` escluso via `.gitignore`, ADR-0013). T-02 è parzialmente coperto:
file sensibili esclusi e non letti, secret scan completo ancora da aggiungere in
CI. T-05 ha una bozza OpenAPI 3.1 validata (Redocly) ma non ancora i client
generati. T-08 copre frontend e backend: il job `backend` di
`.github/workflows/ci.yml` esegue `scripts/check.sh` su Python 3.12 e 3.13;
restano fuori Tauri, Android, firma/notarizzazione, secret scan, SBOM/license
policy, screenshot Playwright e drift dei client. T-03, T-04, T-06 e T-07
restano aperti.

| ID | Task | Deliverable / criteri | Dipendenze | Stima |
|---|---|---|---|---|
| T-01 | Decidere e attuare la strategia Git per `apicluster` | Root Git mYagent inizializzato; `apicluster` escluso o submodule con commit/tag; decisione in ADR; working tree di apicluster invariato; `.gitignore` per segreti, `.venv`, cache, dist | — | 0,5 g |
| T-02 | Proteggere i segreti locali | Verifica che `.env`, `apikeys.txt`, `data/` non entrino in Git; secret scan; nessun valore stampato | T-01 | 0,25 g |
| T-03 | POC Tauri 2 su Fedora | App minima con WebView che carica la dashboard; tray, notifica, single-instance, autostart; build RPM; misura avvio/memoria; documento esito | — | 2 g |
| T-04 | POC packaging Python | `myagentd` scheletro con FastAPI + health; PyInstaller onedir/servizio; misura dimensione/avvio; nota su antivirus/firma | — | 1,5 g |
| T-05 | OpenAPI 3.1 MVP | Tutti i path/eventi del perimetro (health, auth, pairing, projects, providers/models/quota, conversations/files, runs/events/approvals, memory, usage, audit, settings, backup, policy, admin); schemi errore/SSE; validazione; generazione client TS/Kotlin | — | 2,5 g |
| T-06 | ADR e gate di stack | Registrare esito POC; se WebKitGTK è insufficiente, decisione Electron con stima; nessuna scelta implicita | T-03, T-04 | 0,5 g |
| T-07 | Struttura repository | `services/myagentd`, `apps/desktop`, `apps/android`, `packages/`, `docs/`, `infra/`; README per modulo; tooling (ruff/mypy/uv, pnpm, gradle) | T-01 | 1 g |
| T-08 | CI minima | Lint/typecheck/test frontend e backend; secret scan; build; SBOM iniziale; verifica OpenAPI e drift dei client TS/Kotlin; nessuna chiave nei workflow | T-07, T-05 | 1,5 g |

## 4. Backend (Fase 4)

| ID | Task | Deliverable / criteri | Dipendenze | Stima |
|---|---|---|---|---|
| B-01 | Config, path, logging, errori | Settings tipizzate, percorsi XDG/OS, log JSON redatti, Problem Details, `trace_id` | T-07 | 1 g |
| B-02 | DB e migrazioni | SQLite WAL, SQLAlchemy 2, Alembic, repository per entità principali, test migrazione/backup | B-01 | 2 g |
| B-03 | Vault segreti | `SecretStore`, keyring, fallback passphrase, AES-256-GCM, AAD, rotazione, test di accesso negato; nessun plaintext | B-01 | 3 g |
| B-04 | Auth e pairing | Bootstrap locale, pairing code/QR con conferma admin, dispositivi, refresh rotation, revoca, rate limit, Host/Origin | B-02 | 5 g |
| B-05 | Provider adapter + fake | Interfaccia canonica, adapter OpenAI Responses/Chat, Anthropic, Gemini, OpenAI-compatible (DeepSeek/OpenRouter/Groq/Mistral), Ollama/LM Studio; capability; error mapping; fake server per CI | B-03, T-05 | 8–10 g |
| B-06 | Pool multi-chiave | Priorità/pesi, round-robin/least-used/sticky, lease, quota group, cooldown, circuit breaker, failover pre-stream, budget ledger | B-05 | 5 g |
| B-07 | Chat persistente + SSE | Conversazioni, messaggi, stream normalizzato, stop, riapertura, ricerca FTS, registro comandi builtin (`GET /commands`); test di riconnessione | B-04, B-05 | 5 g |
| B-08 | Catalogo modelli e costi | Cache capability/prezzi versionati, import/provider discovery, stime dichiarate | B-05 | 2 g |
| B-09 | Audit/usage | Ledger per run/chiave/modello, audit hash chain, export diagnostico | B-02, B-06 | 2 g |
| B-10 | Test di sicurezza backend | Path traversal, auth, CSRF/Host, secret scan, SSRF di base, rate limit | B-04, B-06 | 2 g |
| B-11 | Backup/ripristino | Snapshot consistente, verifica integrità, esclusione segreti, restore asincrono, test in directory pulita | B-02 | 2 g |
| B-12 | Documentazione API/operator | README backend, runbook, OpenAPI, migrazioni, limiti noti | B-01–B-11 | 1,5 g |
| B-13 | Admin listener, scope, token API | Due listener (operatore/admin), audience per route, API token con scope e scadenza, test di non esposizione | B-04 | 2 g |
| B-14 | Ciclo di vita servizio e CLI | `myagentd status/start/stop/doctor`, health/shutdown, lock file, guardia bind pubblico + TLS, istruzioni unità; test | B-01 | 2 g |
| B-15 | Impostazioni, log e diagnostica | `GET/PATCH /settings` con ETag, rotazione/retention log, `/logs` redatto, campi `cause/action` negli errori; test | B-01, B-09 | 2 g |

## 5. Desktop (Fase 4–5)

| ID | Task | Deliverable / criteri | Dipendenze | Stima |
|---|---|---|---|---|
| F-01 | Shell Tauri e capability | Finestra, CSP, capability minime, single-instance, tray con start/stop/status servizio, notifiche, preferenza chiusura finestra; nessun shell plugin alla UI | T-03, T-07 | 3,5 g |
| F-02 | Connessione e stato | Client API generato, wizard URL/pairing, health/versione, diagnosi errori, stato connesso/demo | T-05, B-04 | 3 g |
| F-03 | Chat reale | Conversazioni, streaming, stop, selezione modello, comandi slash e `/help` generati dal registro, errori | B-07 | 6 g |
| F-04 | Provider e chiavi | CRUD provider/chiavi via admin listener locale, più chiavi per provider, masking, strategia, quota group, test | B-06 | 5 g |
| F-05 | Attività e approvazioni | Lista run, planner, tool call, approvazioni, stop/resume, costi | F-03, A-01, A-04, B-09 | 5 g |
| F-06 | Impostazioni/sicurezza | Autonomia, policy profili/grant, notifiche, server, log, backup, update, autostart, lingua, tema; scritture solo da admin locale | F-01, B-04, B-15, A-04 | 4 g |
| F-07 | RPM, autostart, unità | Pacchetto RPM, desktop file, icona, unità systemd utente, installazione pulita, upgrade | F-01, T-04 | 3 g |
| F-08 | Test E2E e accessibilità | Playwright/Tauri E2E, tastiera, contrasto, reduced motion, screenshot per schermata | F-03–F-06 | 3 g |

## 6. Runtime agentico (Fase 5)

| ID | Task | Deliverable / criteri | Dipendenze | Stima |
|---|---|---|---|---|
| A-01 | Modello run/step/eventi | Tabelle, stati, repository, scheduler durevole, checkpoint, piano versionato, `waiting_input`, verifica/evidenze, retry e budget di concorrenza | B-02 | 5 g |
| A-02 | Tool registry + fs/git/http | JSON Schema, risk class, side effect/idempotenza, lettura/scrittura file, path safety, lock/ownership per file, SSRF base | B-04 | 5 g |
| A-03 | Shell e sandbox | Argv, allowlist, cwd/env/timeout, process tree, sandbox adapter (bubblewrap); fallback fail-safe | A-02 | 4 g |
| A-04 | Policy engine e approvazioni | Profili di permesso, grant, classi R0–R6, anteprima, hash argomenti, TTL, audit, modalità | A-02 | 5,5 g |
| A-05 | Loop agente e planner | Intake, clarify, plan JSON, execute, verify con evidenze, replan, retry, budget e concorrenza | A-01, B-05, A-02 | 6,5 g |
| A-06 | Auto Prompting v2 + loop annidati | Piano strutturato, prompt interni per task, loop round → task → tool, verifier self-review, replan con feedback, budget/checkpoint/eventi; test su task reale | A-05 | 6 g |
| A-07 | Memoria e isolamento progetto | Progetti separati (MEM-01), `AGENTS.md`/`CLAUDE.md` con precedenza, fatti con provenienza, FTS, compact, delete/export; test no-leak | A-01, B-02 | 4,5 g |
| A-08 | Prompt injection e provenienza | Marking contenuti, triade letale conservativa, test corpus | A-04 | 3 g |
| A-10 | Test chaos/sicurezza | Crash tra checkpoint, stream interrotto, DB lock, bypass policy | A-04–A-08 | 3 g |
| A-11 | Diagnostica e metriche locali | Report versioni/DB/errori senza segreti, metriche locali, export | B-09 | 2 g |
| A-12 | Ask user e notifiche runtime | Domanda strutturata, stato `waiting_input`, `POST /runs/{id}/input`, evento `notification`, rate limit/TTL; canale mobile in Fase 8 | A-01, A-05 | 2,5 g |

## 7. Estensioni, team, workflow (Fasi 6–7)

| ID | Task | Deliverable | Dipendenze | Stima |
|---|---|---|---|---|
| E-01 | Client MCP dual-era | stdio/Streamable HTTP, legacy/modern, timeout/kill, audit | A-02 | 6 g |
| E-02 | Governance MCP | Pinning definizioni, ri-consenso, allowlist tool, OAuth broker, sandbox | E-01 | 4 g |
| E-03 | Skill loader/import | Agent Skills, AGENTS.md, dry-run Claude, report compatibilità | B-04 | 4 g |
| E-04 | Manifest plugin e firma | `myagent-plugin.yaml`, permessi default-deny, digest/firma, lockfile | B-03 | 5 g |
| E-05 | Plugin host sandbox | JSON-RPC in processo separato, egress/fs limitati, audit | E-04 | 5 g |
| E-06 | Workflow schema/engine | YAML, JSON Schema, nodi base, retry, checkpoint, scheduler | A-01 | 7 g |
| E-07 | UI plugin/skill/workflow | Schermate collegate, non finte; screenshot | E-01–E-06 | 6 g |
| E-08 | Ricerca web e fallback cross-provider | Tool web con allowlist/fonti, fallback tra provider solo con capability equivalenti e consenso | A-02, B-06, E-01 | 4 g |
| E-09 | Knowledge base/RAG | Indicizzazione consensuale, embedding locali o remoti con consenso, citazioni, cancellazione | A-07 | 5 g |
| E-10 | Editor e terminale | Editor con salvataggio approvato, terminale via sessione backend, stessi permessi della shell | A-03, F-08 | 5 g |
| E-11 | Export/import, versioning, libreria workflow | Export/import conversazioni e configurazioni senza segreti, diff/rollback, libreria workflow | B-02, E-06 | 4 g |
| M-01 | Team/coordinatore/mailbox | Profili, DAG, budget, contesti, stop/riassegnazione | A-05 | 7 g |
| M-02 | UI team | Mappa agenti, mailbox, trace, costi | M-01 | 4 g |

## 8. Android e accesso remoto (Fase 8)

| ID | Task | Deliverable | Dipendenze | Stima |
|---|---|---|---|---|
| R-01 | Tailscale Serve + ACL | Guida, test da rete mobile, revoca, nessun Funnel | B-04 | 2 g |
| R-02 | Pairing QR e revoca | API, QR, scadenza, rate limit, test | B-04 | 2 g |
| N-01 | Onboarding Android | Compose, server URL/QR, pairing, diagnostica | R-02, T-05 | 3 g |
| N-02 | Chat/attività/approvazioni | Streaming, stop, run list, approvazioni, modello | B-07, A-01 | 7 g |
| N-03 | Keystore/cache/sicurezza | Token in Keystore, cache, niente chiavi, network config | N-01 | 3 g |
| N-04 | Notifiche | UnifiedPush/ntfy + FCM opzionale, deep link, test Doze | N-02 | 5 g |
| N-07 | Push backend e dispatch | Registrazione/revoca endpoint push per dispositivo, invio wake-only, rate limit/audit | B-13 | 3 g |
| N-05 | Firma/APK/CI | Build firmata, APK installabile, release notes | N-02 | 2 g |
| N-06 | UI/accessibilità | TalkBack, font scale, target 48dp, screenshot | N-01–N-04 | 3 g |

## 9. Documentazione, qualità e release (trasversale)

| ID | Task | Deliverable | Dipendenze | Stima |
|---|---|---|---|---|
| Q-01 | SBOM + license policy | CycloneDX/SPDX, scan licenze/CVE in CI, NOTICE | T-08 | 1,5 g |
| Q-02 | CI/CD multi-OS | Matrix, build firmate, artefatti, release draft | T-08 | 3 g |
| Q-03 | Docs utente | Installazione Fedora, provider, sicurezza, backup, troubleshooting | B-01–B-12, F-01–F-07 | 4 g |
| Q-04 | Docs contributori | Architettura, ADR, API, setup dev, test, release | T-07 | 2 g |
| Q-05 | Pen test/threat model review | Report, remediation, retest | A-04, F-04, E-04 | 3 g |
| Q-06 | Release 0.1 | Changelog, note, SBOM, firme, canali, rollback | tutte | 3 g |

## 10. Ordine consigliato dei primi cinque task

1. **T-01/T-02** — Git e protezione dei segreti (mezza giornata; sblocca tutto).
2. **T-03 + T-04 + T-06** — POC Tauri/packaging Python e gate di stack.
3. **T-05** — OpenAPI del perimetro MVP congelato; senza contratto non si generano client.
4. **B-01/B-02/B-03** — scheletro backend, DB, vault.
5. **B-04 + B-05** — auth/pairing e provider fake; poi il primo task verticale
   "chat con due chiavi".

## 11. Rischi nei task

- **T-03** può richiedere molto più di 2 giorni se WebKitGTK o le dipendenze
  Fedora non sono disponibili; è un gate, non un task "nice to have".
- **B-05** non va stimato solo come "integrazione API": gli adapter, gli errori
  e i test di stream sono la maggior parte del lavoro.
- **A-05/A-06** vanno misurati con un task reale e un budget, non con una demo
  infinita.
- **E-04/E-05** non sono sicuri finché non ci sono sandbox e firma testate: non
  attivare hook o plugin in-process nel frattempo.
- **N-02** richiede API stabili; non iniziare Android prima che chat/run/approval
  contratti siano congelati.
- **Q-05** deve essere interno prima della 0.1 e esterno prima della 1.0.

## 12. Tracciabilità sintetica requisiti → task

| Area di requisiti | Task principali | Note |
|---|---|---|
| `SVC-01..11` | T-03, T-04, T-07, B-01, B-02, B-10, B-14, B-15, F-01, F-07 | Ciclo di vita, lock, bind, log, health, migrazioni |
| `AUTH-01..05`, `AUTH-08/09` | B-03, B-04, B-13, B-10, F-02 | Pairing con conferma, sessioni, admin listener, token API |
| `PROV-01..12/14/15` | B-05, B-06, B-08, F-04, B-13 | Adapter per dialetto, quota group, vault, pool, catalogo |
| `CHAT-01..03/05..08`, `CHAT-10` | B-07, F-03, F-06 | Chat, SSE, ricerca, comandi, export; branching post-v1 |
| `AGENT-01..12` | A-01, A-04, A-05, A-06, A-08, A-10, A-12, F-05 | Run durevole, policy, verifica, budget, input, ripresa |
| `TOOL-01..05/07..12/14` | A-02, A-03, A-04, A-12, E-08, E-10 | Tool base, sandbox, ricerca web, editor/terminale; documenti/visione in Fase 5–6 |
| `MEM-01..09` | A-07, E-09 | Progetti, istruzioni, memoria, RAG; embedding con consenso |
| `TEAM-01..09` | M-01, M-02 | Team, DAG, mailbox, budget, contesti |
| `WF-01..07/09` | E-06, E-07, E-11 | YAML, engine, scheduler, UI, libreria |
| `EXT-01..14` | E-01..E-07, E-10, E-11 | MCP, skill, plugin, import, hook; estensioni successive nei rischi |
| `DESK-01..13` | F-01, F-02, F-03, F-04, F-05, F-06, F-07, F-08 | Shell, tray, notifiche, admin locale, packaging Fedora |
| `AND-01..10` | R-01, R-02, N-01..N-07 | APK, pairing, chat, attività, notifiche, Keystore |
| `REM-01..07` | R-01, R-02, N-01, B-13 | Tailnet, auth app, pairing, diagnostica |
| `OBS-01..06`, `ADM-01..05` | B-09, B-11, B-15, A-11, F-05, F-06 | Audit, usage, log, errori, settings, backup, profili |
| `NFR-*` | T-08, Q-01..Q-06, F-08, test per fase | Sicurezza, portabilità, performance, accessibilità, SBOM |
| `CUSE-01..09` | Fase 11 (roadmap), non iniziale | Computer use desktop, post-1.0; vedi ADR-0014 |

La matrice completa requisito → task → test, con verifica automatica in CI, è
un deliverable della Fase 4; questa tabella indica i proprietari primari e va
aggiornata quando si aggiungono requisiti `Must`.
