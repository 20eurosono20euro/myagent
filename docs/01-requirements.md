# Requisiti di prodotto e funzionali

> **Stato:** specifica proposta, non implementata. Le priorità seguono MoSCoW
> (`M` = must, `S` = should, `C` = could). La fase indica il primo momento in cui
> il requisito deve essere disponibile; non è una promessa di data. Riferimenti:
> [architettura](02-architecture.md), [sicurezza](03-security.md),
> [roadmap](05-roadmap.md), [valutazione funzionalità](features-evaluation.md).

## 1. Visione, utenti e principi

mYagent è un **agent harness local-first** che esegue agenti autonomi sotto il
controllo dell'utente, con un backend persistente e client desktop e Android
collegati allo stesso workspace. L'harness possiede loop, contesto, provider,
tool, policy, sessioni, memoria, subagenti, workflow, budget, audit ed eventi;
modelli, MCP, skill, plugin, agenti esterni e motori di computer use sono
capacità sostituibili sotto il suo controllo (ADR-0015). L'utente non deve
scegliere tra potenza e controllo: potenza (tool, workflow, team, provider
multipli) e controllo (permessi, budget, audit, approvazioni) sono lo stesso
prodotto.

**Utenti primari**

- **Sviluppatore/ricercatore power user** su Fedora: vuole un agente che legga
  codice, esegua test, navighi la documentazione e coordini più agenti, senza
  consegnare chiavi e dati a un servizio cloud.
- **Utente mobile**: deve controllare lo stesso agente da Android, ricevere
  notifiche, approvare operazioni e interrompere un run, senza riscrivere la
  conversazione né configurare un secondo agente.
- **Self-hoster / team piccolo (futuro)**: vuole più account o più dispositivi
  con isolamento, backup e policy; non è un requisito di v1.

**Principi non negoziabili**

1. **Un solo backend.** Desktop e Android sono client; il backend è l'unica
   sorgente di verità per conversazioni, segreti, run e memoria.
2. **Local-first e privacy by default.** Nessun dato lascia il dispositivo se non
   verso i provider scelti o i servizi esplicitamente autorizzati. Nessuna
   telemetria obbligatoria.
3. **Sicurezza strutturale.** Permessi, approvazioni, audit e cifratura sono nel
   percorso di esecuzione, non un'aggiunta UI.
4. **Portabilità reale.** Le integrazioni OS sono dietro astrazioni; il core non
   importa systemd, XDG, Win32 o API macOS.
5. **Onestà.** Una funzione pianificata o non collegata è dichiarata tale; nessun
   pulsante decorativo e nessun risultato simulato.

## 2. Requisiti funzionali

### 2.1 Servizio e backend (`SVC`)

| ID | Requisito | Pri | Fase | Criterio di accettazione |
|---|---|---|---|---|
| SVC-01 | `myagentd` è un servizio avviabile e arrestabile con stato e versione | M | 4 | `myagentd status` e `GET /api/v1/health` rispondono con stato/versione; shutdown pulito |
| SVC-02 | Il servizio può restare attivo dopo la chiusura della finestra desktop | M | 4 | Chiudere la finestra non termina il processo; i run continuano |
| SVC-03 | Avvio automatico configurabile all'accesso (o al boot) | M | 4 | Su Fedora unità `systemd --user` abilitabile/disabilitabile da UI e CLI |
| SVC-04 | Un solo processo scrittore per database/workspace | M | 4 | Un secondo `myagentd` sulla stessa directory viene rifiutato con errore chiaro |
| SVC-05 | Configurazione e dati in directory XDG/OS corrette e sovrascrivibili | M | 4 | Percorsi documentati per Fedora; test di override |
| SVC-06 | Migrazioni database versionate e backup automatico pre-migrazione | M | 4 | **Implementato (23/12/2026):** `db/migrate.py` crea uno snapshot SQLite WAL-safe in `<data_dir>/backups/pre-migrations/` (manifest+sha256, ultimi 5, fail-safe, `MYAGENTD_MIGRATION_BACKUP=0`), `restore_pre_migration_backup(...)`; 22 test in `tests/test_migration_backup.py`; resta il blocco esplicito su schema più nuovo del software |
| SVC-07 | Log strutturati con rotazione e redazione | M | 4 | Nessun segreto in log; file ruotati e dimensione limitata |
| SVC-08 | API versionata e documentata (OpenAPI 3.1) | M | 4 | `openapi.json` valido; client TS/Kotlin generati in CI |
| SVC-09 | Comunicazione in tempo reale con riconnessione | M | 4 | SSE con `Last-Event-ID` e heartbeat; eventi non persi dopo riconnessione breve |
| SVC-10 | Modalità server: ascolto su loopback/tailnet, mai su `0.0.0.0` di default | M | 4 | Rifiuto all'avvio se bind pubblico senza opt-in esplicito e TLS |
| SVC-11 | Protezione da richieste cross-origin/CSRF e Host non validi | M | 4 | Test di origine ostile e DNS rebinding |
| SVC-12 | Esportazione/importazione completa senza segreti | S | 6 | Backup ripristinato in una installazione pulita |
| SVC-13 | Metriche locali e diagnostica esportabile | S | 5 | Report con versioni, errori, uso DB, senza segreti |

### 2.2 Identità, dispositivi e sessioni (`AUTH`)

| ID | Requisito | Pri | Fase | Criterio di accettazione |
|---|---|---|---|---|
| AUTH-01 | Bootstrap locale sicuro del primo dispositivo | M | 4 | Pairing solo su canale locale/autenticato; token in keyring OS |
| AUTH-02 | Pairing remoto con codice monouso e scadenza, anche via QR | M | 8 | Codice valido una volta, scade, rate-limited; un dispositivo admin conferma il nuovo dispositivo prima dell'emissione dei token; dispositivo revocabile |
| AUTH-03 | Token di dispositivo e sessioni a breve scadenza con refresh rotante | M | 4 | Access token breve, refresh monouso; revoca immediata |
| AUTH-04 | Nessun accesso senza autenticazione, anche sulla tailnet | M | 4 | Tutte le API tranne health/pairing iniziale richiedono auth; test |
| AUTH-05 | Ogni dispositivo ha identità, nome, piattaforma, ultimo accesso | M | 4 | UI dispositivi mostra e revoca; audit |
| AUTH-06 | RBAC multi-utente futuro (owner/admin/operator/viewer) | C | post-v1 | Modello dati e controlli predisposti, non esposti in v1 |
| AUTH-07 | Blocco brute force/rate limit su pairing e login | M | 4 | Test di tentativi ripetuti con blocco temporaneo |
| AUTH-08 | Token API dedicate per automazioni, con scope e scadenza | S | 4–6 | Token non riutilizzabile come sessione utente; audit; creati/revocati solo da admin |
| AUTH-09 | Admin API su listener locale separato, mai esposta sulla tailnet | M | 4 | Endpoint admin rispondono solo su loopback admin; il listener operatore li rifiuta; test di rete |

### 2.3 Provider, modelli e credenziali (`PROV`)

| ID | Requisito | Pri | Fase | Criterio di accettazione |
|---|---|---|---|---|
| PROV-01 | Provider configurabili da adapter (`openai_chat`, `openai_responses`, `anthropic_messages`, `gemini`, `openai_compatible`, locali) | M | 4 | OpenAI (Responses+Chat), Anthropic, Gemini, DeepSeek e un OpenAI-compatible generico (che copre OpenRouter/Groq/Mistral), Ollama/LM Studio con mock e test live opzionali |
| PROV-02 | Più API key nello stesso provider, con etichette e metadati indipendenti | M | 4 | 5 chiavi OpenAI in un solo provider; UI le mostra mascherate |
| PROV-03 | Strategie di selezione: priorità, round-robin pesato, least-used, sticky/affinity | M | 4 | Test deterministici per ogni strategia |
| PROV-04 | `quota_group`: limiti condivisi tra chiavi dello stesso progetto/account | M | 4 | Il pool non supera il tetto di gruppo; test con limite aggregato |
| PROV-05 | Gestione errori 401/402/403/429/5xx, `Retry-After`, cooldown e circuit breaker | M | 4 | Tabella di classificazione testata; nessun retry su 400/402 non recuperabile |
| PROV-06 | Failover trasparente solo prima del primo contenuto utile | M | 4 | Test: errore prima del primo delta → si cambia chiave; dopo → nessun replay, stato esplicito |
| PROV-07 | Rate limit per chiave/gruppo (RPM, TPM dove disponibile) e budget giornaliero/mensile | M | 4 | Token bucket e ledger; test di saturazione e reset |
| PROV-08 | Aggiunta, rotazione, disattivazione, eliminazione chiave | M | 4 | La chiave completa non è mai restituita dopo la creazione |
| PROV-09 | Chiavi cifrate a riposo; keyring OS con fallback esplicito | M | 4 | Test: DB rubato senza KEK non contiene segreti; nessun fallback silenzioso in chiaro |
| PROV-10 | Catalogo modelli con capability e prezzi versionati | M | 4 | Modello senza capability verificata è fail-closed; prezzi con data fonte |
| PROV-11 | Test provider/chiave (modelli elencati, prova minima a consumo controllato) | S | 4 | Azione esplicita; costo stimato mostrato; nessun test automatico a sorpresa |
| PROV-12 | Provider locali (Ollama, LM Studio) senza chiave e con endpoint configurabile | M | 4 | Rifiuto di URL non loopback senza consenso; nessuna chiave richiesta |
| PROV-13 | Fallback cross-provider opzionale solo con capability equivalenti | S | 6 | Richiede consenso; non cambia modello silenziosamente |
| PROV-14 | Le chiavi non sono mai inviate a client, plugin o prompt | M | 4 | Test di log/API/eventi/plugin; audit d'accesso |
| PROV-15 | Import/export configurazione provider senza segreti | S | 8 | Export con fingerprint, non con chiave |
| PROV-16 | Adapter futuri caricabili tramite plugin firmati (con limiti) | C | 9 | API interna stabile e documentata; nessun plugin non firmato in core |

### 2.4 Conversazioni, chat e comandi (`CHAT`, `CMD`)

| ID | Requisito | Pri | Fase | Criterio di accettazione |
|---|---|---|---|---|
| CHAT-01 | Nuova conversazione, titolo, progetto, modello/provider | M | 4 | Persistita; riaperta dopo restart |
| CHAT-02 | Streaming token per token, testo e chiamate tool | M | 4 | UI mostra delta e stato; nessun blocco del composer |
| CHAT-03 | Stop cooperativo di una risposta o di un run | M | 4 | Annulla HTTP/subprocess; stato e messaggio parziale conservati |
| CHAT-04 | Cronologia, ricerca full-text e cancellazione | M | 5 | FTS5; cancellazione con conferma e audit |
| CHAT-05 | Allegati (file, immagini) con limiti e autorizzazione | S | 5 | Upload via backend, MIME/size check, path non arbitrario |
| CHAT-06 | Selezione provider/modello con indicazione capability e costo | M | 4 | Modelli filtrati per capability; costo mostrato come stima fornita dal backend (`cost_hint`), mai hardcoded nel client; nessun modello non disponibile |
| CHAT-07 | Comandi slash con autocompletamento e documentazione | M | 4 / 6 | Comandi builtin in Fase 4; registro centralizzato via `GET /commands`, `/help` generato; comandi di plugin solo in Fase 6 (EXT-13) |
| CHAT-08 | `/compact` con riepilogo controllabile dall'utente | S | 5 | Riassunto mostra cosa è stato omesso; originale conservato |
| CHAT-09 | Export conversazione in Markdown/JSON e import | S | 6 | Segreti/artefatti esclusi o referenziati |
| CHAT-10 | Branching della conversazione (futuro) | C | 8 | Modello dati a messaggi con parent; non necessario in v1 |
| CMD-01 | Set iniziale: help, new, clear, model, provider, plan, run, stop, resume, status, agents, team, plugins, skills, tools, memory, compact, cost, logs, export, settings | M/S | 4–6 | Ogni comando esiste, è documentato e non è un alias finto; quelli non disponibili dichiarano il motivo |
| CMD-02 | Comandi di sviluppo: `/diff`, `/review`, `/test`, `/git status`, `/commit`, `/explain`, `/search`, `/attach` | S | 5–6 | Integrati con tool reali e permessi |
| CMD-03 | Comandi contribuiti da plugin solo con namespace e permessi dichiarati | S | 6 | Nessuna collisione; audit dell'origine |

### 2.5 Runtime agente e autonomia (`AGENT`)

| ID | Requisito | Pri | Fase | Criterio di accettazione |
|---|---|---|---|---|
| AGENT-01 | Ciclo obiettivo → piano → esecuzione → verifica → risultato | M | 5 | Run con step tracciati; piano visibile e modificabile |
| AGENT-02 | Chiamate tool con input/output JSON Schema validati | M | 5 | Tool non conforme rifiutato; output non fidato marcato |
| AGENT-03 | Modalità Manuale / Assistita / Autonoma applicate dalla policy, non dal prompt | M | 5 | Test: in Manuale ogni azione sensibile richiede approvazione; in Autonoma restano i divieti |
| AGENT-04 | Approvazioni con scope, hash degli argomenti e scadenza | M | 5 | L'approvazione di A non autorizza B; modifica argomenti invalida |
| AGENT-05 | Pausa, ripresa, stop e nuova assegnazione | M | 5 | Run riparte dal checkpoint; nessuna riesecuzione di side effect già confermati |
| AGENT-06 | Retry controllati e recupero errori | M | 5 | Solo errori transitori; backoff con jitter; budget rispettato |
| AGENT-07 | Limiti configurabili: iterazioni, round di loop, tempo, token, costo, concorrenza | M | 5 | Al limite il run si ferma con stato esplicito e report |
| AGENT-08 | Auto Prompting: piano strutturato con task e criteri di verifica, prompt interni mirati per attività, verifica e replan | S | 5 | Flusso dimostrato su task reale; domande solo se ambiguità bloccante; assunzioni e criteri visibili |
| AGENT-09 | Verifica dei risultati con prove (test, lint, schema, reviewer); il verifier modello è etichettato e non è una verifica indipendente | M | 5 | "verified" solo con almeno un'evidenza passed; parse/evidenza mancante ⇒ unverified/failed; il risultato finale distingue i casi |
| AGENT-10 | Salvataggio e ripristino dopo crash/riavvio | M | 5 | Run interrotto risulta `interrupted` e riprendibile senza duplicare tool |
| AGENT-11 | Budget e costo propagati a step, agente, team e run | M | 5 | Nessuno step parte se il budget residuo è insufficiente; ledger coerente |
| AGENT-12 | Risposta "chat" diretta senza tool e run agentico sono distinguibili | M | 4–5 | UI e API mostrano modalità; nessun tool eseguito in chat pura |
| AGENT-13 | Loop annidati: round esterno (plan/verify/replan) → task loop → tool loop | S | 5 | `max_loop_rounds`; eventi per round/task; ogni round e task sono nel checkpoint; resume dopo approvazione continua lo stesso task |
| AGENT-14 | Replan con feedback del verifier entro budget | S | 5 | Il feedback guida il piano successivo; `plan_version` incrementa; a fine round il run non dichiara "verified" senza evidenza; nessun loop oltre i limiti |
| AGENT-15 | Plan Review (Plan & Act): il piano viene approvato prima di eseguire | S | 5 | `plan_review=true` richiede `auto_prompt=true`; run in `paused`/`plan_review` prima di task/tool; piano modificabile con `If-Match`; approvazione legata a `plan_version`; le approvazioni dei tool restano distinte |
| AGENT-16 | Subagenti con contesto isolato | S | 7 | Run figlio con `parent_run_id`, permessi sottoinsieme del padre, budget e limite di profondità; report sintetico al padre; nessun accesso implicito al contesto; niente auto-approvazione ereditata |
| AGENT-17 | Chiarimenti bloccanti con tool `ask` e stato `waiting_input` | S | 5 | Domanda circoscritta, `pending_input` con TTL, risposta via `POST /runs/{id}/input` (202), nessun timeout automatico, annullamento esplicito; nessun testo della risposta in eventi/audit/log |

### 2.6 Strumenti (`TOOL`)

| ID | Strumento | Pri | Fase | Condizioni |
|---|---|---|---|---|
| TOOL-01 | Filesystem: list/read/search nel workspace e directory autorizzate | M | 5 | Path canonici, symlink, allowlist, no escape |
| TOOL-02 | Filesystem write/patch | M | 5 | Sempre approvazione in Manuale; scope e diff visibili; lock per file |
| TOOL-03 | Shell/processi | M | 5 | Approvazione, argv senza shell di default, cwd, timeout, env sanitizzato; sandbox dove disponibile |
| TOOL-04 | Git (status/diff/log/branch/commit) | M | 5 | Letture nel workspace; commit/branch con approvazione; operazioni distruttive (reset/push) con approvazione rafforzata |
| TOOL-05 | HTTP fetch con allowlist di domini e redazione | M | 5 | Contenuto marcato non fidato; egress loggato; niente accesso a metadata/cloud |
| TOOL-06 | Ricerca web (API provider dedicato) | S | 6 | Risultati come contenuto non fidato; citazione fonti |
| TOOL-07 | Lettura documenti (PDF, DOCX, XLSX, HTML, CSV) | S | 5 | Estrazione locale dove possibile; limiti dimensione; nessuna macro eseguita |
| TOOL-08 | Esecuzione codice isolata | S | 6 | Sandbox/container/bubblewrap; rete negata di default; timeouts e quote |
| TOOL-09 | Browser automation | C | 6–7 | Profilo isolato, allowlist, screenshot, approvazione per azioni esterne |
| TOOL-10 | Memoria (search/add) | M | 5 | Scrittura con provenienza; niente memoria automatica da contenuti non fidati |
| TOOL-11 | Delegazione ad agente/team e workflow | S | 6–7 | Permessi e budget ereditati o ridotti, mai ampliati |
| TOOL-12 | Notifiche e richieste all'utente | M | 5 | Canale desktop/mobile; rate limit; nessuna attesa indefinita senza stato visibile |
| TOOL-13 | Editor file integrato | S | 6 | Preview/edit con conferma, niente salvataggio implicito |
| TOOL-14 | Terminale integrato | S | 6 | Sessione backend, output streaming, stessi permessi della shell |

### 2.7 Progetti, memoria e knowledge base (`MEM`)

| ID | Requisito | Pri | Fase | Criterio di accettazione |
|---|---|---|---|---|
| MEM-01 | Progetti separati con root, istruzioni, cronologia e permessi | M | 5 | Nessun leak tra progetti nei test |
| MEM-02 | Istruzioni persistenti da `AGENTS.md`/`CLAUDE.md`/file nativo | M | 5 | Precedenza e limiti documentati; contenuto marcato come non fidato ai fini policy |
| MEM-03 | Memoria di conversazione e riepiloghi compattati | M | 4–5 | Originale conservato; `/compact` mostra omissioni |
| MEM-04 | Fatti/preferenze persistenti con provenienza e scope | S | 5 | L'utente vede, modifica, elimina; nessuna scrittura silenziosa da web/file |
| MEM-05 | Ricerca semantica opzionale (embedding) | S | 6 | Consenso per embedding remoti; locale se possibile; indice eliminabile |
| MEM-06 | Ricerca keyword FTS5 sempre disponibile | M | 5 | Funziona offline |
| MEM-07 | Controllo utente: ispeziona, esporta, dimentica | M | 5 | Azione di cancellazione propaga a indice e backup pianificato |
| MEM-08 | Knowledge base per progetto con RAG e citazioni | S | 6 | Risposte con fonti; nessun risultato fuori scope |
| MEM-09 | Protezione da memory poisoning | M | 5 | Scritture da fonti esterne non fidate richiedono verifica/approvazione |

### 2.8 Multi-agente e team (`TEAM`)

| ID | Requisito | Pri | Fase | Criterio di accettazione |
|---|---|---|---|---|
| TEAM-01 | Profili agente (ruolo, istruzioni, modello, tool, permessi, budget) | S | 7 | CRUD e template; versione applicata ai nuovi run |
| TEAM-02 | Team con coordinatore e ruoli (Planner, Researcher, Developer, Reviewer, Tester, Security, Writer) | S | 7 | Team personalizzabili; niente ruoli hardcoded obbligatori |
| TEAM-03 | Task DAG con dipendenze e esecuzione parallela controllata | S | 7 | Concorrenza limitata; ordine rispettato |
| TEAM-04 | Messaggi tipizzati (request/result/question/artifact) con mailbox persistente | S | 7 | Nessun canale libero non tracciato; audit |
| TEAM-05 | Contesti separati e condivisione esplicita di artefatti/risultati | S | 7 | Un agente non vede il contesto di un altro senza grant |
| TEAM-06 | Budget e costi per agente e per team; stop e riassegnazione | S | 7 | Superamento budget ferma il ramo, non l'intero sistema senza avviso |
| TEAM-07 | Sintesi finale del coordinatore con attribuzione e conflitti | S | 7 | Il risultato elenca agenti, contributi e disaccordi |
| TEAM-08 | Strategie: supervisore, pipeline, fan-out/fan-in, review indipendente | S | 7 | Configurabili via YAML/UI; niente comunicazione libera illimitata |
| TEAM-09 | Agenti secondari creati dal coordinatore entro limiti espliciti | S | 7 | Numero, profondità, tool e budget limati; approvazione se superano soglia |
| TEAM-10 | A2A come integrazione agent-to-agent futura | C | 9 | Isolata, firmata, autenticata; non richiesta per l'MVP |

### 2.9 Workflow (`WF`)

| ID | Requisito | Pri | Fase | Criterio di accettazione |
|---|---|---|---|---|
| WF-01 | Definizione YAML versionata, validata con JSON Schema | S | 6 | Errore di schema localizzato; diff e import/export |
| WF-02 | Nodi: start, agent, team, tool, condition, parallel, loop limitato, approval, subworkflow, end | S | 6 | Ogni nodo ha test e semantica documentata |
| WF-03 | Esecuzione durevole con checkpoint, retry, timeout, idempotency | S | 6 | Ripresa dopo crash; nessun side effect duplicato |
| WF-04 | Trigger manuale, API e schedulato | S | 6–8 | Scheduler con fuso orario e audit; nessuna esecuzione non autorizzata |
| WF-05 | Variabili, output mapping, espressioni sicure (no eval arbitrario) | S | 6 | Express parser limitato; test di injection |
| WF-06 | Log, input/output e stato per nodo | S | 6 | UI e API mostrano il trace completo; segreti redatti |
| WF-07 | Libreria di workflow riutilizzabili e template | S | 6 | Import/export; versionamento; nessun auto-update |
| WF-08 | Editor visuale a nodi che genera YAML | C | post-v1 | Round-trip senza perdita; accessibilità da tastiera |
| WF-09 | Esecuzione parallela di workflow e code di priorità | S | 6 | Limiti globali; fairness; cancellazione |
| WF-10 | Webhook in ingresso/uscita con firma e allowlist | C | post-v1 | HMAC, replay window, nessuna esposizione pubblica di default |

### 2.10 Estensioni: MCP, skill, plugin (`EXT`)

| ID | Requisito | Pri | Fase | Criterio di accettazione |
|---|---|---|---|---|
| EXT-01 | Client MCP dual-era: stdio e Streamable HTTP; legacy `initialize` e moderno | S | 6 | Test con server moderno e legacy; timeout, kill, reconnect |
| EXT-02 | Governance tool MCP: definizioni pinnate, ri-consenso al cambio, allow/ask/deny | S | 6 | Tool poisoning/rug pull simulati bloccati; output validato |
| EXT-03 | Segreti MCP per server nel vault, OAuth nel backend | S | 6 | Nessun token al modello o al client; scope minimi |
| EXT-04 | Skill Agent Skills: `SKILL.md`, frontmatter standard, progressive disclosure | S | 6 | Skill conforme caricata da directory progetto/utente; report |
| EXT-05 | Import Claude Code con dry-run e report (supportato/adattato/non supportato) | S | 6 | Nessuna esecuzione all'import; hook/bin/mod esclusi di default |
| EXT-06 | Formato nativo `myagent-plugin.yaml` con permessi default-deny | S | 6 | Manifest validato; permesso non dichiarato negato |
| EXT-07 | Install/activate/deactivate/uninstall con versioni e lockfile | S | 6 | Dipendenze/versioni verificate; revoca |
| EXT-08 | Digest SHA-256 e firma Ed25519/Sigstore per pacchetti | S | 6 | Pacchetto alterato rifiutato; firma verificata |
| EXT-09 | Plugin in processo separato, sandbox e JSON-RPC; nessun codice in-process | S | 6 | Plugin non può leggere filesystem/rete senza permesso |
| EXT-10 | Hook bus nativo opt-in, sandboxato, niente auto-approvazione | S | 6 | Hook malicious isolato; timeout; audit |
| EXT-11 | Catalogo locale/remoto con livelli di fiducia e nessun auto-update silenzioso | C | 8 | Installazione firmata; revoca efficace |
| EXT-12 | A2A/ACP | C | 9 | Non richiesti in v1; interfacce predisposte |
| EXT-13 | Comandi slash e UI contribute da plugin | S | 6 | Namespace, permessi, audit |
| EXT-14 | Skill MCP e MCP Tasks/Apps dopo stabilizzazione | C | 8 | Opt-in; non necessari all'MVP |

### 2.11 Desktop (`DESK`)

| ID | Requisito | Pri | Fase | Criterio di accettazione |
|---|---|---|---|---|
| DESK-01 | Applicazione desktop standalone (non una pagina web nel browser) | M | 4 | Finestra Tauri, icona nel menu applicazioni, single-instance |
| DESK-02 | Tray con stato server, apri finestra, avvia/arresta servizio, esci | M | 4 | Stato leggibile; chiusura finestra secondo preferenza |
| DESK-03 | Notifiche native per completamento, errore, approvazione | M | 4 | Click apre il contesto; permesso richiesto correttamente |
| DESK-04 | Connessione a backend locale o remoto con wizard e diagnosi | M | 4 | URL, stato, versione, pairing; errori distinguono rete/auth/TLS |
| DESK-05 | File dialog e drag-and-drop nativi | S | 5 | Allegati inviati via backend; nessun path remoto arbitrario |
| DESK-06 | Aggiornamenti firmati senza perdere dati | M | 4 (RPM/upgrade) / 9 (altri canali) | In Fase 4 RPM/upgrade con migrazioni; updater firmato Tauri per AppImage/Windows/macOS in Fase 9; RPM/DEB via repo |
| DESK-07 | Avvio automatico configurabile | M | 4 | Preferenza salvata; unità/autostart OS coerente |
| DESK-08 | Tema viola/scuro, accessibilità, reduced motion, i18n | M | 3–4 | WCAG 2.2 AA per flussi principali; test tastiera |
| DESK-09 | Finestre impostazioni, agente, provider, team, workflow, log | M | 4–7 | Ogni schermata è collegata a funzioni reali o marcata pianificata |
| DESK-10 | Supporto Linux Fedora RPM, AppImage; Flatpak thin client | M | 4 (RPM) / 9 (AppImage, Flatpak thin) | RPM installabile in Fase 4; AppImage e Flatpak thin client in Fase 9, con note sul sandbox |
| DESK-11 | Porting Ubuntu, Debian, Windows, macOS | S | 9 | Stesso core, packaging e integrazioni native testate |
| DESK-12 | Deep link (`myagent://`) per aprire conversazioni/approvazioni | S | 6 | Validazione input; niente esecuzione automatica |
| DESK-13 | Amministrazione locale (provider/chiavi, plugin, policy) solo tramite admin listener; il client remoto mostra lo stato e indica come amministrare | M | 4 | Nessuna route admin raggiungibile da remoto; test di rete e messaggio UI |

### 2.12 Android (`AND`)

| ID | Requisito | Pri | Fase | Criterio di accettazione |
|---|---|---|---|---|
| AND-01 | APK installabile, firmato, con onboarding al server | M | 8 | Installazione pulita; pairing via QR/codice; verifica connessione |
| AND-02 | Chat mobile: prompt, streaming, allegati, stop, stato | M | 8 | Flussi principali testati; composer raggiungibile con una mano |
| AND-03 | Elenco attività/run con dettaglio, stop, resume | M | 8 | Aggiornamento in tempo reale da SSE/push |
| AND-04 | Approvazioni con contesto e decisione | M | 8 | Approvazione legata a hash; funziona anche da notifica |
| AND-05 | Notifiche di completamento/errore/approvazione | M | 8 | UnifiedPush/ntfy per build F-Droid; FCM opzionale Play |
| AND-06 | Selezione modello/provider dove disponibile | S | 8 | Modelli filtrati dal backend; chiavi mai sul telefono |
| AND-07 | Token di sessione in Android Keystore; nessuna chiave provider | M | 8 | Test di ispezione storage; revoca remota |
| AND-08 | Cache conversazioni e comportamento offline chiaro | S | 8 | Dati letti offline con indicazione "non aggiornato" |
| AND-09 | Notifiche push per wake, foreground service solo se necessario | M | 8 | Test Doze/OEM; batteria documentata |
| AND-10 | UI Compose adattiva, tema scuro/viola, accessibilità | M | 8 | Test TalkBack e font scale; target API corrente |

### 2.13 Accesso remoto (`REM`)

| ID | Requisito | Pri | Fase | Criterio di accettazione |
|---|---|---|---|---|
| REM-01 | Nessuna esposizione pubblica del backend di default | M | 4 | Bind loopback; UI avvisa se si tenta bind pubblico |
| REM-02 | Percorso raccomandato Tailscale + Serve (tailnet, no Funnel) | M | 8 | Istruzioni e test con Android su rete mobile |
| REM-03 | Alternative Headscale o WireGuard self-hosted documentate | S | 8 | Guida operativa; stessi requisiti di auth app |
| REM-04 | TLS end-to-end sul percorso remoto o tailnet cifrata | M | 8 | Certificato valido; nessun downgrade silenzioso |
| REM-05 | Auth applicativa indipendente dalla VPN | M | 4–8 | Anche un dispositivo nella tailnet senza pairing viene rifiutato |
| REM-06 | Pairing QR/codice con scadenza e revoca | M | 8 | Test furto/riuso codice |
| REM-07 | Diagnostica connessione da desktop e mobile | S | 8 | Test DNS/TLS/auth/versione con messaggi azionabili |
| REM-08 | Multi-utente e più server futuri dietro `workspace_id`/tenant | C | post-v1 | Modello dati predisposto, nessuna complicazione in v1 |

### 2.14 Osservabilità, costi e amministrazione (`OBS`, `ADM`)

| ID | Requisito | Pri | Fase | Criterio di accettazione |
|---|---|---|---|---|
| OBS-01 | Log strutturati, console UI con filtro e livelli | M | 4 | Nessun segreto; retention configurabile |
| OBS-02 | Audit immutabile a catena di hash per azioni sensibili | M | 4–5 | Manomissione rilevata; export |
| OBS-03 | Token e costo per richiesta, provider, chiave, modello, run | M | 4–5 | Ledger coerente; stima distinta dal dato misurato |
| OBS-04 | Trace gerarchico run → step → chiamata LLM/tool/agente | M | 5 | UI timeline; export JSON |
| OBS-05 | Metriche locali: latenza, errori, cache hit, quota | S | 5 | Nessuna telemetria remota di default |
| OBS-06 | Errori con causa, azione consigliata, ID correlazione | M | 4 | Messaggio utente + dettaglio tecnico copiabile |
| ADM-01 | Impostazioni generali: tema, lingua, autonomia default, data dir, update, telemetria opt-in | M | 4 | Persistite e versionate |
| ADM-02 | Profili di permesso per progetto/tool, grant puntuali e anteprima dell'effetto | M | 5 | CRUD profili e grant, `/policy/preview` senza esecuzione; test revoca e non-riuso |
| ADM-03 | Backup/ripristino con verifica integrità | M | 4–8 | **Implementato (B-11, 22/12/2026)**: API admin + CLI, integrità/checksum, segreti solo in backup cifrato; test in directory pulita (`tests/test_backup.py`, 9) |
| ADM-04 | Controllo versione/configurazione con rollback | S | 6 | Diff e rollback testati |
| ADM-05 | Gestione utenti/dispositivi (anche futura) | S | 8–9 | Revoca immediata; audit |

### 2.15 Computer use desktop (`CUSE`) — obiettivo post-1.0

Funzionalità di controllo del desktop fisico (cattura schermo, mouse, tastiera,
HUD, stop) ispirata a DeskDive v0.2.0. È un **obiettivo esplicito ma ultimo**:
non entra nell'MVP desktop, nella 0.1 o nella 1.0; richiede policy, approvazioni
e una base multipiattaforma già stabili. Vedi
[`docs/research/deskdive-v0.2.0.md`](research/deskdive-v0.2.0.md) e [ADR-0014](adr/0014-computer-use-late.md).

| ID | Requisito | Pri | Fase | Criterio di accettazione |
|---|---|---|---|---|
| CUSE-01 | Cattura schermo multi-monitor, con HUD esclusa dai frame | S | 11 | Solo opt-in; R4 sensibile; screenshot cifrati/con retention, mai nei log; HUD pixel-identica esclusa dove supportata |
| CUSE-02 | Controllo mouse/tastiera con envelope anti-stale, takeover fisico e stop immediato | S | 11 | Muovere mouse/tastiera riprende il controllo; Stop/double-Escape termina; input rilasciati; comandi obsoleti rifiutati |
| CUSE-03 | Gate distruttivo locale non aggirabile da agente, MCP o client remoto | S | 11 | Un'azione distruttiva resta in attesa finché l'utente conferma fisicamente sul desktop; timeout annulla |
| CUSE-04 | Esecuzione solo in sessione interattiva locale; nessun accesso da Android/remoto | S | 11 | Listener operatore e client remoti non possono invocare i tool; test di bypass |
| CUSE-05 | Integrazione tramite bridge MCP opzionale a DeskDive con versione/commit pinnati | S | 11 | Processo separato, niente provider key condivise, nessuna dipendenza obbligatoria del core; bridge disattivabile |
| CUSE-06 | Matrice piattaforma esplicita e testata | S | 11 | Linux X11/XWayland prima; limiti Wayland documentati; Windows/macOS solo dopo test reali; nessun claim non verificato |
| CUSE-07 | Policy, audit, rate limit, allowlist applicazioni e scadenza sessione | S | 11 | Azioni registrate senza screenshot nei log; sessione non infinita; app non consentite rifiutate |
| CUSE-08 | Voce bidirezionale opzionale | C | 11+ | Solo dopo testo/visione; microfono opt-in, nessun audio persistente senza consenso |
| CUSE-09 | Licenza e attribuzione dell'eventuale componente esterno | S | 11 | Licenze MIT/Apache-2.0 verificate e NOTICE aggiornato; nessun codice copiato senza attribuzione |

**Fuori dall'MVP:** CUSE-01..09 non bloccano 0.1/1.0. Un eventuale POC può essere
eseguito dopo la Fase 10 con un ADR dedicato e un threat model aggiornato.

### 2.16 Checkpoint del workspace e rewind (`CKPT`)

Ispirati ai checkpoint di Claude Code/Cline e agli snapshot di OpenCode. Sono
distinti dal checkpoint di run (resume/approvazioni) e non sostituiscono Git né i
backup. Dettagli in [`research/agent-feature-adoption.md`](research/agent-feature-adoption.md).

| ID | Requisito | Pri | Fase | Criterio di accettazione |
|---|---|---|---|---|
| CKPT-01 | Snapshot del workspace all'avvio e dopo i tool che modificano file, in uno store ombra separato dal Git dell'utente | S | 5 | File modificati recuperabili; Git del progetto non riceve commit; dimensione/retention limitate |
| CKPT-02 | Confronto e ripristino espliciti con anteprima, avviso su modifiche esterne e audit | S | 5 | Il ripristino richiede conferma; mostra i file coinvolti; non avviene in automatico; azione tracciata |
| CKPT-03 | Limiti dichiarati e storage locale sensibile | S | 5 | Shell, rete, processi, DB e Git non sono annullati; file ignorati/oversize esclusi; directory 0600/0700; pulizia |
| CKPT-04 | Rewind della conversazione separato dal ripristino codice | C | 5+ | Possibile scegliere codice, conversazione o entrambi; originale conservato; nessuna cancellazione definitiva silenziosa |

## 3. Requisiti non funzionali

| Area | Requisito | Verifica |
|---|---|---|
| NFR-SEC-1 | Nessun segreto in chiaro in DB, config, log, crash dump, prompt o client | Test di scansione e threat model; review |
| NFR-SEC-2 | Superficie di rete minima: loopback/tailnet, auth obbligatoria, TLS | Test di rete e auth |
| NFR-SEC-3 | Azioni sensibili sotto policy e approvazione; audit | Test di bypass e prompt injection |
| NFR-SEC-4 | Dipendenze note, lockfile, SBOM, scan CVE in CI | CI gate |
| NFR-PRIV-1 | Dati e memoria restano locali; provider esterni solo se configurati | Test di rete; documentazione |
| NFR-PRIV-2 | Telemetria opt-in, disattivata di default | Test di avvio senza rete |
| NFR-PORT-1 | Core senza import di API OS specifiche | Architettura a porte/adapter; test multi-OS |
| NFR-PORT-2 | Build riproducibili e pacchetti per ogni OS nella pipeline | CI matrix |
| NFR-PERF-1 | Avvio a freddo del daemon ≤ 3 s su hardware di riferimento; UI interattiva entro 2 s | Benchmark POC |
| NFR-PERF-2 | Memoria a riposo del daemon target ≤ 150 MB; desktop target ≤ 200 MB (WebView incluso) | Benchmark POC |
| NFR-PERF-3 | Primo delta di risposta visualizzato appena arriva dal provider; input locale < 100 ms | Trace UI |
| NFR-REL-1 | Crash/riavvio non corrompe DB; run riprendibili o marcati interrotti | Test chaos |
| NFR-REL-2 | Backup e migrazioni atomici; nessuna perdita di conversazioni | Test upgrade/rollback |
| NFR-ACC-1 | WCAG 2.2 AA per flussi principali; tastiera, focus, contrasto, reduced motion | Audit e test automatici |
| NFR-ACC-2 | Testi localizzabili; nessuna stringa critica hardcoded | Review i18n |
| NFR-MAINT-1 | Moduli piccoli, tipizzati, con test; API pubbliche documentate | Coverage e review |
| NFR-MAINT-2 | Licenze dipendenze compatibili con Apache-2.0; GPL/AGPL solo dopo review | License scan |
| NFR-TEST-1 | Test unitari per logica critica (pool, policy, budget, workflow); integrazione API; E2E desktop/mobile | CI e report |
| NFR-TEST-2 | Suite provider con mock deterministici; test live opt-in con chiavi di test | CI notturna opzionale |
| NFR-UPD-1 | Aggiornamenti firmati, canali stabili/beta, rollback possibile | Test firma e downgrade policy |
| NFR-UPD-2 | Updating non perde configurazioni, conversazioni o dati | Test di upgrade E2E |

## 4. Fuori ambito per la prima versione

- SaaS multi-tenant pubblico, login social, fatturazione.
- Esposizione diretta su Internet, Funnel, port forwarding come configurazione predefinita.
- Provider key su desktop o Android.
- Esecuzione di codice di plugin/hook in-process.
- "Compatibilità Claude Code totale" senza report di compatibilità.
- Marketplace pubblico con auto-update silenzioso.
- iOS, App Store/Mac App Store, AppImage come canale primario.
- Garanzia di sandbox VM per codice arbitrario: la sandbox è un obiettivo di
  sicurezza per Fase 6, non una promessa della v1.
- Agenti che comunicano liberamente senza coordinamento e limiti di costo.
- **Computer use desktop** (cattura schermo, input fisico, HUD): obiettivo
  post-1.0, Fase 11, non parte di MVP/0.1/1.0. Vedi CUSE-01..09.

## 5. Criteri di accettazione

### 5.1 MVP desktop (Fase 4–5)

Un utente su Fedora deve poter:

1. Installare `myagentd` e l'app desktop, avviare il servizio e vederne lo stato
   in tray e nella UI senza aprire un browser.
2. Configurare un provider con **almeno due chiavi**, cifrate a riposo, e
   selezionare un modello; la UI mostra solo chiavi mascherate.
3. Avviare una chat in streaming, interromperla, riaprirla dopo il riavvio
   dell'app e dopo il riavvio del servizio.
4. Avviare un task agentico reale (es. "analizza questo repository e proponi una
   patch"), vedere piano, tool call, approvazioni e costo, e fermarlo/riprenderlo.
5. Verificare che un comando non autorizzato venga rifiutato dalla policy anche
   in modalità Autonoma.
6. Esportare un backup e ripristinarlo in una directory pulita senza perdere
   configurazioni, conversazioni e memoria.
7. Eseguire i test: unitari, integrazione API, mock provider, E2E desktop;
   nessun segreto nei log o negli artefatti di build.

**Fuori dal gate MVP desktop:** Android, accesso remoto da rete mobile e
porting desktop. Sono requisiti della release 0.1 completa, non della prima
versione utilizzabile del backend+desktop.

### 5.2 Release 0.1 completa (fino a Fase 8)

In aggiunta ai criteri 5.1:

1. Aprire lo stesso workspace da Android via tailnet, autenticato con pairing
   confermato, inviare un prompt, fermare un run e approvare/rifiutare un'azione.
2. Gestire provider/chiavi, plugin e policy solo dal desktop locale (admin
   listener); un client remoto non può eseguire azioni admin.
3. Ricevere notifiche di completamento/approvazione senza contenuti sensibili
   di default; revocare un dispositivo dal desktop locale.
4. Passare i test di sicurezza e di contratto specifici per pairing, SSE,
   approvazioni, policy e amministrazione locale.

La release **1.0** richiede inoltre il porting desktop (Fase 9) e la
stabilizzazione (Fase 10).

## 6. Tracciabilità

- Requisiti → architettura: [`02-architecture.md`](02-architecture.md)
- Requisiti → sicurezza: [`03-security.md`](03-security.md)
- Requisiti → fasi e stime: [`05-roadmap.md`](05-roadmap.md)
- Requisiti → backlog iniziale: [`06-initial-tasks.md`](06-initial-tasks.md)
