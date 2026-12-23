# Architettura di mYagent

> **Stato:** proposta di Fase 2, non implementata salvo la UI di anteprima.
> Decisioni collegate: [`docs/adr/`](adr/), ricerca:
> [`technology-and-platforms.md`](research/technology-and-platforms.md),
> [`providers-and-credentials.md`](research/providers-and-credentials.md),
> [`extensibility-and-protocols.md`](research/extensibility-and-protocols.md),
> [`apicluster-analysis.md`](research/apicluster-analysis.md),
> [`deskdive-v0.2.0.md`](research/deskdive-v0.2.0.md).

## 1. Principi architetturali

- **Harness-first (ADR-0015).** mYagent è l'**agent harness**: possiede loop,
  contesto, provider, tool, policy, sessioni, memoria, subagenti, workflow,
  budget, audit ed eventi. Modelli, MCP, skill, plugin, agenti/framework esterni
  e motori di computer use sono capacità sostituibili sotto il controllo
  dell'harness, non il nuovo cervello del prodotto.
1. **Backend-first, client sottili.** `myagentd` è l'unico proprietario di dati,
   segreti, run, memoria e strumenti. Desktop e Android non eseguono il runtime
   agentico e non conservano API key dei provider.
2. **Local-first, non cloud-first.** L'installazione tipica è un servizio utente
   sul computer dell'utente. Il cloud esiste solo come provider LLM scelto
   esplicitamente o come futuro deployment multi-utente.
3. **Un contratto, molti client.** REST/JSON + SSE, OpenAPI 3.1 come sorgente, client
   TypeScript e Kotlin generati. Nessuna API "desktop-only" se Android può averne
   bisogno.
4. **Porte e adapter.** Il core definisce interfacce (`ProviderAdapter`,
   `SecretStore`, `ProcessService`, `NotificationSink`, `FilesystemPolicy`,
   `PluginRuntime`); le implementazioni OS vivono in adapter separati.
5. **Durevolezza prima dell'autonomia.** Ogni step ha un checkpoint; ogni azione
   sensibile ha un audit; ogni run ha un budget. Un agente che non può essere
   fermato, ripreso o spiegato non è un prodotto ma una demo.
6. **Sicurezza nel percorso di esecuzione.** La policy engine decide prima del
   tool, non dopo; l'assenza di un permesso è un diniego, non un avviso.
7. **Standard aperti, versioni pinnate.** MCP, Agent Skills, `AGENTS.md`, OpenAPI,
   JSON Schema. Nessuna dipendenza da un formato proprietario per il core.

## 2. Contesto del sistema

```mermaid
flowchart LR
  subgraph Client["Dispositivi dell'utente"]
    D["Desktop Tauri\nFedora → Windows/macOS"] -->|"HTTPS locale / Tailscale Serve"| B
    A["Android\nKotlin + Compose"] -->|"Tailscale / WireGuard"| B
  end

  subgraph Host["Host principale (Fedora, poi altri OS)"]
    B["myagentd\nFastAPI · API · runtime · scheduler"]
    DB[("SQLite WAL\nconversazioni, run, memoria, audit")]
    V["Vault credenziali\nKEK nel keyring OS + AES-256-GCM"]
    T["Tool host\nfilesystem · shell · git · browser"]
    P["Plugin / MCP host\nprocessi separati"]
    B <--> DB
    B <--> V
    B --> T
    B --> P
  end

  B -->|"REST/HTTPS"| L["Provider LLM\nOpenAI · Anthropic · Google · DeepSeek\nOpenRouter · Mistral · Groq"]
  B -->|"REST locale"| O["Ollama · LM Studio"]
  B -.->|"allowlist, solo se configurato"| W["Web / fonti esterne"]

  M["Android: UnifiedPush/ntfy\nFCM opzionale"] -.-> A
  B -.->|"notifiche push"| M
```

**Attori e confini**

- **Utente**: possiede il workspace e autorizza i dispositivi.
- **Dispositivi fidati**: hanno una credenziale distinta, revocabile, con scope.
- **Provider**: sono terze parti; tutto ciò che inviamo loro è esplicito e
  tracciato (token, contenuto, eventuale memoria/embedding).
- **Contenuti esterni**: file, web, output di plugin/MCP, risultati di altri
  agenti. Sono **dati**, non istruzioni; la policy engine li tratta come non
  fidati.
- **Host**: sistema operativo e utente locale. Il backend non si fida
  ciecamente di file, environment o processi che non ha creato.

### 2.1 Topologie di deployment

| Topologia | Come funziona | Uso |
|---|---|---|
| **Locale (v1)** | `myagentd` come servizio utente su Fedora; desktop su loopback; Android via Tailscale Serve | Ambientazione principale |
| **Server personale** | `myagentd` su un host sempre acceso; desktop e Android da altri dispositivi | Casa/lab, multi-dispositivo |
| **Portable/thin** | Flatpak/AppImage senza daemon locale; connessione a un backend già esistente | Fedora con sandbox / viaggio |
| **Multi-utente futuro** | `workspace_id`/`user_id` nel modello dati, PostgreSQL, RBAC, OIDC | Post-v1, non v1 |

La modalità locale non è un caso speciale: è la stessa architettura con il
backend su loopback e un solo workspace. Questo evita di riscrivere il core per
il server remoto.

In tutte le topologie v1 l'**amministrazione** (provider/chiavi, policy, plugin,
dispositivi, backup) avviene sul listener admin locale, mai attraverso la
tailnet; i client remoti usano il listener operatore. Vedi
[`03-security.md`](03-security.md#321-due-listener-due-audience).

## 3. Processi e lifecycle

### 3.1 Processi

| Processo | Responsabilità | Non fa |
|---|---|---|
| `myagentd` | API, auth, scheduling, agent runtime, workflow, provider pool, tool policy, persistenza | Non è la UI; non esegue codice di plugin in-process |
| Desktop Tauri | UI, tray, notifiche, finestre, dialoghi file, deep link, controllo del servizio locale | Non esegue tool arbitrati, non detiene provider key, non parla direttamente con i provider |
| Android | UI mobile, cache, notifiche, pairing, streaming | Non esegue agenti o tool, non conserva provider key |
| Worker di tool | Sottoprocessi per shell, git, plugin, MCP, sandbox | Ereditano un ambiente ristretto e un budget |
| Scheduler | Trigger programmati e code di workflow | Nessuna esecuzione senza autenticazione/policy |

### 3.2 Controllo del servizio

- Su Fedora: unità `systemd --user` `myagentd.service`, con `Restart=on-failure`,
  `ProtectHome`/`NoNewPrivileges` dove compatibile con i tool, e directory dati
  esplicite. L'installazione RPM registra l'unità; l'utente decide se abilitarla.
- Il desktop verifica salute e versione; per avviare/arrestare il servizio usa
  un **adapter OS ristretto** (systemd D-Bus su Linux, SCM su Windows, launchd su
  macOS), non una shell generica. In assenza di permessi mostra istruzioni
  precise.
- **Chiusura finestra ≠ arresto**: la preferenza "mantieni il server attivo" è
  separata da "chiudi l'applicazione". In tray restano stato, apri, avvia/arresta,
  esci. L'arresto del servizio richiede conferma esplicita.
- Un lock file con PID + `flock`/lock OS impedisce due istanze sullo stesso data
  directory (B-14: `<data_dir>/myagentd.lock` 0600, `flock(LOCK_EX)` in `serve`, il
  secondo avvio esce con codice 3; `myagentd status/start/stop` gestiscono il
  servizio con `systemctl --user` o fallback processo con pidfile). SQLite in
  WAL ha un solo writer: il servizio è l'unico writer.
- Segnali: `SIGTERM`/`SIGINT` → stop accettazione richieste, checkpoint dei run,
  flush DB, chiusura worker; timeout oltre il quale i run restano `interrupted`.

### 3.3 Avvio, first-run e aggiornamento

1. Installazione pacchetto → unità servizio registrata, directory create con
   permessi utente.
2. Primo avvio del desktop/servizio → wizard: nome workspace, provider (opzionale),
   autonomia default, eventuale autostart. Nessuna telemetria e nessuna provider
   key obbligatoria: si può partire con un provider locale.
   Il collegamento del desktop locale segue ADR-0022: al primo avvio (nessun
   dispositivo) il guscio legge il segreto di bootstrap 0600 dalla runtime dir
   e chiama l'admin listener in loopback; con dispositivi già esistenti si usa
   il pairing con conferma admin. Lo step-up admin passa dallo stesso guscio
   nativo; nessun segreto entra nella WebView.
3. Migrazioni Alembic all'avvio: con SVC-06 (implementato il 23/12/2026) il
   backend crea automaticamente uno snapshot SQLite WAL-safe in
   `<data_dir>/backups/pre-migrations/` (`<from>_to_<head>_<UTC>.sqlite3` +
   manifest con sha256, dir 0700/file 0600, ultimi 5, fail-safe: se il backup
   fallisce la migrazione non parte, `MYAGENTD_MIGRATION_BACKUP=0` disabilita;
   ripristino manuale o `restore_pre_migration_backup`). Lo snapshot è il DB
   completo non cifrato (incluse le tabelle dei segreti). Resta da aggiungere
   il blocco esplicito su versione schema più nuova del software.
4. Aggiornamento pacchetto:
   - RPM/DEB/Flatpak: gestore pacchetti, versioni compatibili;
   - AppImage/Windows/macOS: updater Tauri firmato, con verifica e rollback;
   - il backend rifiuta un client con major API diversa e spiega l'azione.
5. I dati non vivono nella directory dell'app: aggiornare l'app non cancella
   configurazioni, conversazioni, segreti (se il keyring è disponibile) o memoria.

## 4. Moduli di `myagentd`

```
services/myagentd/myagentd/
├── api/            routers, schemas, SSE, auth dependency, problem details
├── core/           settings, paths, logging, redaction, version, errors
├── db/             engine, models, migrations, repositories
├── auth/           pairing, device credentials, sessions, rate limits, RBAC
├── secrets/        SecretStore, keyring, passphrase fallback, envelope crypto
├── providers/      adapter registry, dialects, capabilities, catalogs, pricing
├── pool/           credentials, leases, strategies, quota groups, cooldown, ledger
├── conversations/  messages, attachments, compaction, export
├── runtime/        runs, steps, checkpoints, orchestrator loop, verifier
├── policy/         risk classes, grants, approvals, provenance, egress
├── tools/          registry + builtin tools (fs, shell, git, http, docs, ...)
├── memory/         project instructions, facts, FTS, optional embeddings
├── teams/          profiles, teams, task DAG, mailbox, budgets
├── workflows/      YAML schema, compiler, engine, scheduler
├── extensions/     MCP client, skills loader, plugin registry, importer
├── sandbox/        process isolation adapters per OS
├── observability/  usage ledger, traces, audit, diagnostics
└── cli/            myagentd setup/status/doctor, myagent CLI
```

Regole di dipendenza:

- `api` dipende dai servizi applicativi, mai il contrario.
- `runtime` orchestra `providers`, `tools`, `policy`, `memory`; non importa FastAPI.
- `providers` non conosce `runtime`; `pool` non conosce HTTP route.
- `db` è l'unico punto che parla con SQLAlchemy; i servizi usano repository.
- Gli adapter OS implementano porte definite in `core`/`sandbox`/`secrets`.
- I test possono sostituire provider, tool, clock e sandbox con fake deterministici.

## 5. Modello di dominio e dati

### 5.1 Entità principali

| Entità | Ruolo | Relazioni |
|---|---|---|
| `Workspace` | Unità di isolamento (v1: locale) | contiene progetti, provider, dispositivi, conversazioni |
| `Project` | Root, istruzioni, file e permessi | ha conversazioni, workflow, memoria, task |
| `Device` | Dispositivo autorizzato | ha credenziali di sessione, audit |
| `Provider` | Configurazione logica di un servizio AI | ha credenziali, modelli, strategia |
| `Credential` | Una key di un provider | appartiene a un `quota_group`, ha stato runtime |
| `QuotaGroup` | Tetto condiviso tra chiavi | limita RPM/TPM/budget aggregati |
| `Model` | Catalogo di capability/prezzi | appartiene a un provider/adapter |
| `Conversation` / `Message` | Storia e input utente | può generare run |
| `Run` | Un'esecuzione agentica durevole | ha step, eventi, approvazioni, artefatti, budget |
| `Step` | Un'unità (LLM, tool, sotto-agente, nodo workflow, attesa) | appartiene a un run |
| `ApprovalRequest` | Richiesta di consenso legata a un'azione | hash argomenti, scope, scadenza, decisione |
| `Artifact` | File/risultato prodotto | collegato a run/step, con checksum |
| `AgentProfile` / `Team` | Configurazione di agenti e ruoli | può avviare run di team |
| `WorkflowDefinition` / `WorkflowRun` | Definizione YAML e istanza | nodi, stato, trigger |
| `Plugin` / `Skill` / `Tool` / `McpServer` | Estensioni e capability | permessi, versioni, digest |
| `MemoryItem` / `MemorySource` | Conoscenza persistente con provenienza | scope progetto/conversazione |
| `UsageEvent` | Token/costo misurato o stimato | provider, chiave, modello, run |
| `AuditEvent` | Azione sensibile immutabile | hash chain, attore, dispositivo |
| `Approval` | Decisione dell'utente | audit, legame con hash azione |

Tutte le entità principali includono `workspace_id`; le entità di progetto
includono `project_id`. In v1 il workspace è locale e l'utente è implicito;
l'aggiunta di `user_id`/RBAC non richiede di riscrivere le tabelle.

### 5.2 Persistenza

- **SQLite in WAL** con `foreign_keys=ON`, `busy_timeout`, transazioni brevi,
  `synchronous=NORMAL` in dev / `FULL` per scritture critiche dove necessario.
  Backup online con API di backup SQLite o snapshot consistente.
- **SQLAlchemy 2.x + Alembic**. Repository tipizzati; niente query SQL sparse nei
  router. Migrazioni testate su schema precedente.
- Dati strutturati in JSON validati (JSON Schema/Pydantic) per configurazioni
  variabili; colonne esplicite per ciò che si interroga (stato, costi, date).
- **FTS5** per conversazioni/memoria; embedding opzionali in tabella separata
  (`sqlite-vec` o tabella BLOB con indice applicativo) per non legare il core a
  un'estensione non disponibile su tutti i target.
- **PostgreSQL** futuro: i repository sono l'astrazione; niente `lastrowid` o
  funzioni SQLite-only fuori dall'adapter.
- Segreti **mai** in colonne JSON di configurazione: solo `secret_ref` in tabelle
  separate cifrate (vedi [sicurezza](03-security.md)).
- Cancellazione a livello di conversazione/progetto con tombstone/audit; backup
  retention configurabile; nessun "delete" incompleto che lasci embedding orfani.

### 5.3 Indici e concorrenza

- Indici su `workspace_id`, `project_id`, `created_at`, `status`, `run_id`,
  `conversation_id`.
- `runs` e `workflow_runs` hanno stato e lease; un job scheduler preleva solo
  run `queued` con lock transazionale.
- Checkpoint per step; una scrittura di checkpoint e il relativo evento sono nella
  stessa transazione logica (evento + stato) per evitare trace incoerenti.
- Idempotenza: `idempotency_key` univoco per richieste di avvio run/workflow e
  per side effect dei tool dove il tool dichiara `idempotent`.

## 6. Provider manager e pool multi-chiave

### 6.1 Adapter per dialetto

L'adapter traduce il modello canonico interno nei dialetti reali e ritorna eventi
normalizzati. Non si assume che "OpenAI-compatible" significhi identico.

| Adapter | API | Note |
|---|---|---|
| `openai_responses` | Responses API | Quando disponibile; tool/structured/streaming moderni |
| `openai_chat` | Chat Completions | Minimo comune denominatore; capability verificate per modello |
| `anthropic_messages` | Messages API | Blocchi `thinking`/tool preservati; header versione |
| `gemini` | Gemini API nativa/Interactions | Multimodalità, function calling, stato server opzionale |
| `openai_compatible` | Base configurabile | DeepSeek/Mistral/Groq/OpenRouter/vLLM/LM Studio/Ollama dove esposto; capability fail-closed |
| `ollama` | API locale + compat | Nessuna auth locale; endpoint loopback o esplicitamente autorizzato |
| `lmstudio` | API locale OpenAI | Token opzionale se configurato |

Ogni adapter dichiara: endpoint supportati, auth, schema di streaming, tool
calling, structured output, multimodalità, embedding, usage, header di rate
limit, errori noti, modalità di reset quota. Un modello senza capability
verificata **non** viene pubblicato come capace.

**Modello canonico**: messaggi, blocchi di contenuto (testo, immagine, tool call,
tool result, ragionamento opaco), usage, errori. I blocchi nativi opachi vengono
conservati verso lo stesso provider e non riprodotti su un altro.

### 6.2 Modello `Provider` + `Credential`

```mermaid
flowchart TB
  P["Provider logico\nOpenAI · Anthropic · ..."] --> C1["Credential A\npriorità 1 · peso 3"]
  P --> C2["Credential B\npriorità 1 · peso 1"]
  P --> C3["Credential C\npriorità 2 · backup"]
  C1 --> G["QuotaGroup\norg/progetto · RPM/TPM/budget"]
  C2 --> G
  C3 --> G
  P --> S["Strategy\npriority + weighted RR / stickiness"]
  S --> R["RequestRouter"]
  R --> Pool["Pool state\nlease · cooldown · circuit breaker"]
```

- Cinque chiavi OpenAI sono **cinque `Credential` di un solo `Provider`**. Non si
  creano cinque provider.
- Ogni credenziale ha: etichetta, priorità, peso, abilitata, scadenza, limiti
  RPM/TPM, budget, modelli ammessi (opzionale), proxy di egress (opzionale),
  `quota_group`.
- La selezione filtra per: abilitata, non in cooldown, modello/capability,
  budget residuo, RPM/TPM disponibili, lease disponibile. Ordina per priorità;
  dentro la stessa priorità applica `round_robin` pesato, `least_used` o
  `sticky`. La sticky affinity lega conversazione+provider a una credenziale
  finché è eleggibile, per massimizzare la cache del prompt.
- **Lease** con TTL per richieste in volo; nessun contatore "inflight" usato per
  forzare la distribuzione se la strategia è sticky.
- **Cooldown** per credenziale: 401/403 → verifica/refresh e cooldown con
  allarme; 402/quota → quarantine fino a reset noto o backoff; 429 → cooldown
  secondo `Retry-After`/header o backoff; 5xx/timeout/rete → tentativo su
  un'altra credenziale, con circuit breaker; 400/422 → nessun retry.
- **QuotaGroup**: il pool applica il minimo tra tetto della chiave e tetto del
  gruppo. Senza questo modello, cinque chiavi dello stesso progetto sembrano
  aumentare la capacità e non lo fanno.
- **Ledger budget**: prenotazione stimata prima della chiamata, riconciliazione
  con l'usage reale dopo; un budget esaurito non viene superato da richieste
  concorrenti. I costi sono snapshot versionati con fonte e data.
- **Failover streaming**: prima del primo delta utile si può cambiare credenziale;
  dopo, no. Il run registra l'errore e può riprendere con un nuovo step,
  mostrando all'utente che la risposta precedente è parziale. I tool già eseguiti
  non vengono rieseguiti implicitamente.
- **Error classification** è per adapter (402 DeepSeek/OpenRouter, 403 budget
  OpenRouter, 529 Anthropic, codici custom, errori SSE mid-stream), non una
  tabella universale.

### 6.3 Cosa riusare da `apicluster`

`apicluster` è un riferimento utile per: macchina a stati delle credenziali,
affinità, pacing RPM, lease, gestione cooldown/retry, console e test maturi. Non
è il backbone di mYagent perché:

- è un proxy di router (un'astrazione in meno: il provider non è un router);
- configura le chiavi in `.env` in chiaro, senza vault/keyring;
- non ha multi-utente, workspace, run durevoli, workflow, team, MCP;
- il failover e la contabilità sono pensati per il wrapper OpenAI/Anthropic, non
  per capability/dialetti eterogenei.

Eventuale riuso: estrarre idee e, se conviene, una libreria di pool con
attribuzione MIT, dopo test di compatibilità; non importare l'intera app.
Dettagli e matrice: [`apicluster-analysis.md`](research/apicluster-analysis.md).

## 7. Runtime agentico

### 7.1 Stati di un run

```mermaid
stateDiagram-v2
  [*] --> queued
  queued --> planning: scheduler
  planning --> running: piano accettato
  running --> waiting_approval: azione sensibile
  waiting_approval --> running: approvata
  waiting_approval --> paused: rifiutata o scaduta
  running --> waiting_input: chiarimento richiesto
  waiting_input --> running: risposta utente
  waiting_input --> paused: utente
  running --> verifying: lavoro dichiarato completo
  verifying --> running: correzione necessaria
  verifying --> completed: evidenze sufficienti
  running --> paused: utente
  running --> interrupted: crash / arresto servizio
  paused --> running: resume
  paused --> cancelled: annulla
  interrupted --> running: resume dal checkpoint
  running --> failed: errore non recuperabile
  running --> budget_exhausted: limite raggiunto
  running --> cancelled: stop utente
  queued --> cancelled
  completed --> [*]
  failed --> [*]
  cancelled --> [*]
  budget_exhausted --> [*]
```

- Un `Run` ha `mode` (`chat` vs `agent`), `autonomy` (`manual`, `assisted`,
  `autonomous`), `agent_profile`, `team` opzionale, budget e `conversation_id`.
- Ogni passaggio è uno `Step` con input, output, tipo, costo, durata, stato,
  provenienza e (se esterno) marcatura **untrusted**.
- Il checkpoint è salvato prima di un side effect e dopo la sua conferma; una
  ripresa non deve duplicare un'azione già confermata. I tool dichiarano
  `idempotent`/`sideEffect` e il runtime usa questa informazione.
- Il trace è append-only; la UI costruisce la timeline da `run_events` e lo stato
  da `runs`/`steps`.
- **Rifiuto o scadenza di una approvazione** portano il run a `paused` con
  `pause_reason` (`approval_rejected`/`approval_expired`), non a `cancelled`:
  l'utente può riprendere con un nuovo piano o annullare. Lo stato dopo la
  decisione e il motivo sono eventi espliciti.
- **Chiarimenti** usano `waiting_input`: il run attende una risposta a una
  domanda (tool `ask`/Auto Prompting) tramite `POST /runs/{id}/input`, senza
  creare un nuovo turno di conversazione. Il TTL della domanda e la scadenza
  sono policy.
- Il **piano** è versionato (`plan_version`) e modificabile solo negli stati
  ammessi, con controllo di concorrenza e audit; non si cambia il piano mentre
  un'azione è in volo.
- La **verifica** produce un oggetto strutturato (`verified`, `unverified`,
  `failed`, evidenze collegate a test/file/tool/fonti, verifier, data) e l'evento
  `verification.updated`; una conclusione senza evidenze non viene etichettata
  come verificata.
- `POST /runs/{id}/retry` non muta un run terminale: crea un **nuovo run** con
  `retry_of_run_id`, riusando i checkpoint e senza duplicare side effect
  confermati.

### 7.2 Ciclo di pianificazione

1. **Intake**: normalizza obiettivo, progetto, vincoli, budget e autonomia.
2. **Clarify**: se l'ambiguità cambia l'esito o il rischio, formula domande
   circoscritte; altrimenti esplicita assunzioni nel piano.
3. **Plan**: piano strutturato (JSON Schema) con attività, dipendenze,
   strumenti previsti, rischi, criteri di verifica. Nessun tool viene eseguito
   durante la sola pianificazione.
4. **Execute**: per ogni attività genera un prompt interno mirato, seleziona
   modello/tool/agente, esegue e osserva. Il contesto viene ricostruito a ogni
   step (non è una chat infinita). Ogni attività ha il proprio loop tool, dentro
   il loop del round.
5. **Verify**: verifica automatica (test/lint/schema/faithfulness) e, se serve,
   reviewer indipendente. Il risultato distingue "verificato" da "non verificato".
6. **Replan**: corregge il piano entro i limiti; nessun loop infinito.
7. **Finalize**: sintesi con artefatti, prove, costi, assunzioni e rischi residui.

**Auto Prompting** è questo ciclo con l'aggiunta di: generazione di prompt
specifici per ogni attività, criteri di verifica per attività, domande solo se
bloccanti, assunzioni visibili all'utente. Non è un permesso speciale per
ignorare policy o budget.

**Auto Prompting v2 — loop annidati (ADR-0016).** Con `input.auto_prompt=true`
il runtime esegue tre livelli:

1. **Round loop (esterno)**: `plan/refine → task → verify → replan`, per
   `budget.max_loop_rounds` round (default 2 con auto-prompt, 1 altrimenti; hard
   cap di settings). Ogni replan incrementa `plan_version` e riceve il feedback
   del verifier.
2. **Task loop (medio)**: per ogni task del piano, in ordine, l'harness genera
   un prompt mirato deterministico (obiettivo, summary, assunzioni, task,
   acceptance, dipendenze, risultati precedenti, vincoli, budget) e lo esegue.
   Lo stato dei task (`pending/running/done/blocked/skipped/failed`) è visibile.
3. **Tool loop (interno)**: il ciclo LLM → tool → osservazione già descritto,
   con approvazioni e budget globali.

Il verifier è una chiamata separata **senza tool**, etichettata
`model_self_review`: `verified` richiede almeno un'evidenza `passed=true`;
parse fallito o evidenza vuota portano a `unverified`/`failed`. Non è una
verifica indipendente. Se restano round, il feedback guida il replan; altrimenti
il run può completare con verifica fallita/non verificata, mai con un falso
`verified`. Tutte le chiamate LLM (piano, task, verifier) consumano
`max_iterations`, token, costo e tool call; il checkpoint salva round,
`task_index`, fase, piano, messaggi e pending, così pausa/approvazione/ripresa
continuano esattamente dallo stesso punto.

**Plan Review (ADR-0017).** Con `input.plan_review=true` (solo run agent,
richiede `auto_prompt=true`), dopo il piano iniziale il run entra in `paused` con
`pause_reason=plan_review`, prima di ogni task o tool. Il piano si può
modificare con `PATCH /runs/{run_id}/plan` e `If-Match` su `plan_version`; si
prosegue solo con `POST /runs/{run_id}/plan/approve` e la versione corrente.
L'approvazione del piano non concede permessi ai tool: R2+ restano soggetti alle
proprie approvazioni e alla policy. I replan successivi di Auto Prompting sono
automatici. In questa fetta non c'è ancora esplorazione read-only durante la
pianificazione: è un limite dichiarato, non una capacità nascosta.

**Workspace checkpoint (CKPT-01..03).** Oltre al checkpoint di run, il runtime
salva snapshot content-addressed dei file del progetto in uno store ombra sotto
`data_dir`: uno iniziale e uno dopo ogni tool che può scrivere. Lo store non è
il Git dell'utente e non contiene file esclusi (VCS, dipendenze, `.env`, chiavi,
symlink, file oltre i limiti). Il rewind è esplicito, consentito solo su run
terminali e con conflitto rilevabile; non annulla shell/rete/DB/Git esterni.
Vedi requisiti CKPT e
[`docs/research/agent-feature-adoption.md`](research/agent-feature-adoption.md).

**Subagenti (AGENT-16, ADR-0019).** Un run agent può chiamare il tool `subagent`
per delegare un task a un run figlio (`kind=subagent`, `parent_run_id`) con
contesto e messaggi propri. In v1 il figlio è read-only (solo tool R0), non può
delegare, ha profondità 1 e massimo 3 figli per parent; il parent attende in modo
sincrono. Il budget del parent somma il consumo dei figli, lo usage resta
registrato per run e il report al parent è `untrusted`. Background/parallelo,
R2+ con approvazioni e override modello sono fasi successive.

### 7.3 Contesto, memoria e compattazione

- Budget di contesto per sezione: system/policy, istruzioni progetto, profilo
  utente, riepilogo conversazione, messaggi recenti, memoria recuperata,
  descrizioni tool, contenuti esterni.
- I contenuti esterni sono in blocchi delimitati con provenienza e livello di
  fiducia; il modello è istruito a non eseguirne le istruzioni, ma la difesa vera
  è la policy engine e l'egress control.
- Compattazione: riepilogo strutturato con decisioni, fatti, artefatti, domande
  aperte; originale conservato; l'utente può ispezionare cosa è stato omesso.
- Preferenze e fatti duraturi non vengono scritti automaticamente da pagine web o
  output di tool: richiedono provenienza e, per contenuti non fidati,
  conferma/esame.

### 7.4 Modello di autonomia e permessi

La modalità non è un prompt: è un input alla **policy engine** che valuta
`(tool, azione, argomenti, progetto, provenienza, rischio, autonomia, grant)`.
I **profili di permesso** nominativi (allow/ask/deny per classe e scope) e i
**grant** puntuali sono configurazioni admin versionate; l'anteprima
`/api/v1/policy/preview` mostra l'effetto senza eseguire nulla.

| Classe | Esempi | Manuale | Assistita | Autonoma |
|---|---|---|---|---|
| `R0 read` | list/read/search nel workspace | allow | allow | allow |
| `R1 local_write` | patch file/artefatti nel progetto | ask | allow entro scope | allow entro scope |
| `R2 execute` | shell, test, build, git locale | ask | ask | allow solo allowlist + sandbox |
| `R3 network` | HTTP fetch, ricerca web, API esterna | ask | allow solo domini allowlist | allow solo domini allowlist |
| `R4 sensitive` | segreti, file fuori progetto, PII | deny/ask | ask/deny | ask/deny (mai automatico) |
| `R5 destructive` | delete, reset, push, email, pagamenti | ask rafforzato | ask rafforzato | ask rafforzato |
| `R6 system` | plugin, policy, chiavi, provider | solo admin locale | solo admin locale | solo admin locale |

La matrice di [`03-security.md`](03-security.md) è la versione canonica: le
modifiche vanno fatte in entrambi i documenti e testate per cella.

- Le approvazioni sono legate all'**hash canonico** degli argomenti e scadono.
  Approvare "esegui test" non approva "esegui qualunque comando".
- "Allow always" è limitato a progetto/scope, revocabile, e non esiste per
  azioni distruttive o segreti.
- La policy engine è l'unica fonte di decisione; UI, prompt e agente non possono
  scavalcarla.
- Dettagli di minaccia e implementazione: [`03-security.md`](03-security.md).

## 8. Multi-agente

- **Team** = profili agente + strategia + budget + limiti di concorrenza.
- Il **coordinatore** crea un task DAG; ogni task è assegnato a un agente con
  permessi e contesto propri. Gli agenti non vedono il contesto degli altri;
  condividono solo artefatti/messaggi espliciti.
- La comunicazione passa da una **mailbox persistente** con messaggi tipizzati:
  `request`, `result`, `question`, `status`, `artifact`. Niente chat libera non
  tracciata e niente canali fuori database.
- **Controlli**: numero massimo di agenti, profondità di delega, concorrenza,
  budget per agente e per team, timeout, divieto di spawn illimitato.
- **Conflitti su file**: il coordinatore serializza le scritture o assegna lease
  esclusive per file; il merge è esplicito. Le azioni esterne restano soggette a
  policy.
- **Strategie**: supervisore (default), pipeline sequenziale, fan-out/fan-in,
  review indipendente/red team, consenso a round limitati. La strategia è
  configurabile, non un comportamento emergente incontrollato.
- **Risultato**: sintesi del coordinatore con contributi, disaccordi, evidenze e
  costo totale. Le decisioni del coordinatore sono a loro volta step tracciati.

## 9. Workflow

- **Sorgente di verità**: YAML versionato con JSON Schema; un eventuale editor
  visuale, post-v1, genera e legge lo stesso YAML. Round-trip testato.
- **Nodi v1**: start, agent, team, tool, condition, parallel, loop (bounded),
  approval, subworkflow, end. Le condizioni usano un linguaggio espressivo
  limitato e sicuro, non `eval`.
- **Esecuzione**: ogni nodo è uno step durevole; stato salvato; retry/timeout
  per nodo; error policy (`fail`, `retry`, `branch`, `continue`); idempotenza per
  side effect; checkpoint.
- **Trigger**: manuale, API, scheduler (fuso orario, due date, audit). Webhook in
  uscita/ingresso in fase avanzata, firmati e con allowlist.
- **Osservabilità**: input/output per nodo, trace, costo, log redatti.
- **Editor visuale**: post-v1, dopo che il motore e lo schema sono stabili; non
  è un requisito dell'MVP né della release 0.1.

## 10. Estensioni

- **MCP client dual-era**: stdio e Streamable HTTP; supporto al protocollo
  legacy (`initialize`) e moderno (`server/discover`, richieste stateless).
  Le definizioni dei tool sono pinnate e si richiede consenso se cambiano;
  annotazioni del server non fidate; timeout, kill e audit. OAuth è gestito dal
  backend, i token non arrivano a modello/client.
- **Tool registry interno**: nome, descrizione, JSON Schema input/output,
  `riskClass`, `sideEffect`, `idempotent`, permessi richiesti, implementazione.
  Le stesse regole valgono per tool builtin, MCP e plugin.
- **Agent Skills**: cartella `SKILL.md` con frontmatter standard (`name`,
  `description` e campi opzionali supportati), progressive disclosure e file di
  supporto. La skill fornisce istruzioni/conoscenza; non eleva i permessi.
- **Plugin nativi**: manifest `myagent-plugin.yaml` come confine di fiducia:
  versione, compatibilità, runtime, permessi (fs/net/process/secrets/mcp/hooks),
  digest/firma, lockfile. Runtime in processo separato (JSON-RPC) o MCP server;
  nessun plugin in-process nel MVP.
- **Import Claude Code**: dry-run e report esplicito
  supportato/adattato/non supportato. Skill e `.mcp.json` sono i casi migliori;
  campi Claude-specifici, hook e binari richiedono adattatore o sono esclusi.
  Nessuna dichiarazione di compatibilità totale.
- **Marketplace**: catalogo firmato, livelli di fiducia, revoca, nessun
  auto-update silenzioso. Dopo Fase 6.

## 11. API, eventi e contratti

Contratto dettagliato in [`docs/api/contract.md`](api/contract.md). Sintesi:

- Base `/api/v1`; OpenAPI 3.1 versionato in `docs/api/openapi.yaml` come
  **contratto-first**. Il server espone una verifica di conformità e i client
  sono generati dal contratto; la CI fallisce se server/client divergono.
- Due listener: **operatore** su loopback (esposto solo dalla tailnet) e
  **admin** su loopback non proxato. Gli endpoint amministrativi (provider,
  chiavi, plugin, policy, dispositivi, backup) rispondono solo sull'admin
  listener; i client remoti non li raggiungono in v1. Vedi
  [`03-security.md`](03-security.md#321-due-listener-due-audience).
- Auth: bearer token di sessione/dispositivo; pairing per nuovi dispositivi;
  niente cookie di sessione per le API. Scope e audience per token API.
- Errori: RFC 9457 Problem Details con `code`, `title`, `detail`, `instance`,
  `trace_id`; nessun segreto nel dettaglio.
- Idempotenza: `Idempotency-Key` sulle POST che avviano run/workflow o creano
  risorse; risposta replay coerente.
- Concorrenza: `ETag`/`If-Match` per configurazioni e definizioni workflow.
- Paginazione a cursore; filtri espliciti; limiti massimi.
- SSE: eventi tipizzati con `id`, `event`, `data` JSON, heartbeat, `Last-Event-ID`.
  Streaming di chat e run usa lo stesso registro eventi; il client può
  riconnettersi e ricostruire lo stato.
- WebSocket rimandato a terminale/sessioni bidirezionali interattive; non è il
  canale principale.

### 11.1 Eventi principali

Envelope unico: `{id, seq, ts, type, workspace_id, conversation_id?, run_id?,
step_id?, data, schema_version}`. `seq` è monotono per workspace e viene usato
come `Last-Event-ID`; `id` è un UUID. Il campo `provenance` vive in `data`
quando l'evento trasporta contenuto esterno. I delta di testo non contengono
segreti per costruzione (redazione sui campi sensibili).

Tipi: `run.status`, `message.delta`, `reasoning.delta`, `tool_call.start`,
`tool_call.delta`, `tool_call.end`, `tool.result`, `approval.requested`,
`approval.resolved`, `usage.updated`, `artifact.created`,
`verification.updated`, `run.error`,
`run.completed`, `workflow.node.started`, `workflow.node.finished`,
`agent.message`, `notification`, `system.error`.

Workflow e team sono run come gli altri: usano `run_id` (e `parent_run_id` per i
sotto-run); `workflow.node.*` porta `node_id` in `data`, `agent.message` porta
`agent_id`/`from_agent_id`. Non esistono `workflow_run_id`/`team_run_id`
paralleli.

## 12. Multipiattaforma

### 12.1 Matrice componenti

| Componente | Condiviso | Adattato per OS | Specifico |
|---|---|---|---|
| Core agenti/provider/policy | Sì (Python) | — | — |
| API/SSE/OpenAPI | Sì | — | — |
| UI desktop | Sì (React/TS) | breakpoint/tema, scorciatoie | integrazione finestra/tray |
| Shell desktop | — | Tauri + capability | plugin OS: notifiche, autostart, updater, single-instance |
| Servizio backend | Sì | adapter systemd/launchd/SCM | installazione e log |
| Vault | Interfaccia | keyring OS, systemd credentials, fallback | Keystore Android (solo token sessione) |
| Filesystem | Policy condivisa | path/permessi | ACL, sandbox |
| Sandbox | Interfaccia | bubblewrap, Job Objects, seatbelt | — |
| Notifiche | Contratto | desktop nativo, push Android | — |
| Android | — | — | Compose, Keystore, UnifiedPush/FCM |
| Packaging | Config condivisa | RPM/DEB/Flatpak/AppImage, MSI/NSIS, DMG, APK | firma per OS |
| Aggiornamenti | Manifest/versione | updater Tauri (AppImage/Windows/macOS), repo (RPM/DEB/Flatpak), store | — |

### 12.2 Percorsi

| Dato | Linux (XDG) | macOS | Windows | Android |
|---|---|---|---|---|
| Configurazione | `$XDG_CONFIG_HOME/myagent` (~/.config) | `~/Library/Application Support/mYagent` | `%APPDATA%\mYagent` | app storage |
| Dati/DB | `$XDG_DATA_HOME/myagent` (~/.local/share) | `~/Library/Application Support/mYagent` | `%LOCALAPPDATA%\mYagent` | cache/app data cifrata |
| Stato/log | `$XDG_STATE_HOME/myagent` | `~/Library/Logs/mYagent` | `%LOCALAPPDATA%\mYagent\logs` | logcat + file minimo |
| Segreti | keyring/Secret Service; fallback passphrase | Keychain | Credential Manager | Android Keystore (solo sessione) |
| Runtime | `$XDG_RUNTIME_DIR/myagent` | per-user launchd | utente | — |

Nessun percorso hardcoded: un modulo `paths` con override da config e test.

### 12.3 Servizio e autostart

| OS | Servizio | Autostart | Controllo da desktop |
|---|---|---|---|
| Fedora/Ubuntu/Debian | `systemd --user` | `systemctl --user enable` | adapter D-Bus/systemd con azioni allowlist |
| Windows | servizio per-utente o app in background | Task Scheduler/Startup | SCM/API Windows |
| macOS | LaunchAgent | `LaunchAgents` plist | launchd |
| Android | nessun backend locale | — | — |

Flatpak: thin client verso un backend host; non può gestire unità systemd o
legge file arbitrari senza permessi. RPM/AppImage sono i canali "local full
mode". Documentato come limite di prodotto, non nascosto.

### 12.4 Packaging e firma

- Fedora: **RPM** primario (desktop + daemon + unità + desktop file + icona),
  **AppImage** fallback, **Flatpak** thin client.
- Ubuntu/Debian: DEB + Flatpak/AppImage.
- Windows: MSI/NSIS firmato Authenticode, timestamp; sidecar/daemon firmato.
- macOS: app bundle + DMG con Developer ID, hardened runtime e notarizzazione.
- Android: APK firmato (e AAB per Play), flavor F-Droid con UnifiedPush/ntfy e
  flavor Play con FCM opzionale.
- CI: GitHub Actions matrix; build su runner nativi per firma; SBOM
  CycloneDX/SPDX, attestazioni SLSA dove disponibile, scansione licenze e CVE.
- Firme: chiavi in secret store CI, backup offline, rotazione documentata. La
  perdita della chiave updater è un incidente di prodotto.

## 13. Stack consigliato e alternative

| Livello | Scelta | Alternativa / trigger |
|---|---|---|
| Desktop shell | Tauri 2 + React + TypeScript | Electron se WebKitGTK non basta; Qt/Flutter non per v1 |
| Backend | Python 3.12+ · FastAPI · Uvicorn · Pydantic 2 | Rust/Axum se il team è Rust-first o il sidecar pesa troppo |
| Dati | SQLite WAL · SQLAlchemy 2 · Alembic | PostgreSQL per multi-utente/più writer |
| API | REST + SSE · OpenAPI 3.1 | WebSocket per terminale/sessioni live; gRPC non necessario |
| Runtime agenti | motore proprio durevole, adapter/provider, MCP SDK | LangGraph/AutoGen come librerie opzionali, non come core nascosto |
| Android | Kotlin · Jetpack Compose · Ktor/OkHttp · Keystore | Flutter/KMP solo se iOS o una sola UI diventano requisito dominante |
| Notifiche mobile | UnifiedPush/ntfy default; FCM opzionale | Solo FCM sconsigliato per build de-Googled |
| Remoto | Tailscale + Serve + auth app | Headscale/WireGuard self-hosted |
| CI/CD | GitHub Actions | Forgejo/GitLab self-hosted |
| Licenza | Apache-2.0 | MIT/AGPL valutati in ADR-0011 |

La motivazione estesa, le versioni osservate e i gate POC sono in
[`technology-and-platforms.md`](research/technology-and-platforms.md). Non
dichiariamo numeri di performance finché non li misureremo sulla POC.

## 14. Osservabilità, costi, backup

- **Log**: JSON strutturato, `trace_id`, `run_id`, `device_id`; redazione
  allowlist di header/chiavi/query; rotazione; export diagnostico.
- **Audit**: catena di hash per eventi sensibili (login/pairing, accesso vault,
  modifica provider, installazione plugin, approvazioni, esecuzione tool,
  modifica permessi); verifica di integrità e export.
- **Usage ledger**: una riga per chiamata provider con token in/out/cache,
  provider, chiave, modello, run, latenza, esito, costo misurato o stimato.
  Stime dichiarate come tali; prezzi con snapshot e fonte.
- **Trace**: `run → step → LLM/tool/child run`; UI timeline e export.
- **Backup (B-11, implementato il 22/12/2026)**: snapshot SQLite online
  (WAL-safe) + configurazioni non segrete in
  `<data_dir>/backups/<id>.myagentbackup` (0700/0600), manifest e checksum;
  con `include_secrets=true` payload AES-256-GCM con chiave Argon2id (vault,
  server identity e `credential_secrets` solo cifrati); con false i segreti
  sono esclusi. API admin `/backup`, `/backups`, `/backups/{id}/restore`,
  `/restores/{id}` + CLI `myagentd backup/restore`; test in directory pulita in
  `tests/test_backup.py` (9), `tests/test_backup_upgrade.py` (12: restore
  atomico/staging+swap, upgrade/rollback, casi CLI/corruzione) e, per il backup
  pre-migrazione SVC-06, `tests/test_migration_backup.py` (22). Restore atomico:
  rename della staging su target nuovo/vuoto, swap `target -> .previous ->
  staging` con `--force`; restore concorrente sullo stesso target → 409
  `restore_failed`. Il ripristino in-place sul daemon vivo va fatto da CLI col
  servizio fermo.
- **Metriche**: locali, opt-in per export; nessuna telemetria remota obbligatoria.

## 15. Strategia di test

| Livello | Cosa | Strumenti |
|---|---|---|
| Unit | pool, policy, budget, workflow expressions, adapter mapping, schema | pytest, Hypothesis dove utile |
| Contract | OpenAPI vs client TS/Kotlin; SSE event schema; migrazioni | schemathesis/validazione, generazione client |
| Integration | FastAPI + SQLite temporaneo + provider fake; tool fake; SSE reconnect | pytest-asyncio, httpx |
| Provider | mock deterministici per errori/streaming/usage; test live opt-in | fixture, nock-like, env secret |
| Security | path traversal, SSRF, prompt injection fixtures, auth, CSRF/Host, redazione | pytest + test adversariali |
| Desktop | componenti, flussi principali, screenshot regression | Vitest, Testing Library, Playwright |
| E2E | Fedora RPM/anterprima, pairing, chat, run, approvazioni; Android emulator | Playwright/WebDriver, ADB, Appium se necessario |
| Chaos | crash tra checkpoint, stream interrotto, DB locked, riavvio | test mirati |
| Packaging | install/upgrade/rollback su ogni OS; SBOM; firma | CI matrix |

Nessuna suite dipende da chiavi reali in CI; i test live usano segreti protetti
e sono opzionali/notturni.

## 16. Evoluzione e questioni aperte

- **Multi-utente**: `workspace_id`/`user_id` sono presenti; PostgreSQL e RBAC
  entrano solo quando c'è un requisito reale di più writer.
- **Più server**: futuro routing tra backend; non in v1. Il contratto API è
  già adatto a un client che cambia server.
- **Plugin provider**: solo dopo che l'API interna e il sistema di permessi sono
  stabili.
- **A2A/ACP**: interfacce previste, non implementate in v1.
- **MCP moderno**: il dual-era è richiesto; il supporto completo a
  `2026-07-28` e alle estensioni Beta va pianificato dopo l'MVP.
- **Sandbox cross-OS**: primitive diverse; un'interfaccia comune non garantisce
  isolamento equivalente. I test devono essere per OS.
- **Computer use desktop (Fase 11, post-1.0)**: possibile bridge MCP opzionale
  verso [DeskDive v0.2.0](https://github.com/lymvista/DeskDive/tree/v0.2.0),
  processo separato e solo sessione locale, con policy R4/R5 e doppio gate
  distruttivo. Vedi [ADR-0014](adr/0014-computer-use-late.md) e
  [`research/deskdive-v0.2.0.md`](research/deskdive-v0.2.0.md).

Queste questioni sono backlog, non scuse per rimandare la sicurezza di base.
