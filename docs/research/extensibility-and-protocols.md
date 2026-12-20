# Estensibilità e protocolli per mYagent

- **Data di riferimento**: 2026-12-20. **Consultazione fonti**: 2026-12-20.
- **Ambito**: ricerca su MCP, Agent Skills, plugin Claude Code, hook, standard collegati e proposta di formato nativo per mYagent.
- **Vincoli**: consegna solo questo file; nessun file di `apicluster/` è stato letto né modificato (solo elenco della directory); nessun segreto è stato letto o riportato.
- **Metodo**: solo documentazione e repository ufficiali; ogni affermazione fattuale esterna ha un riferimento `[S#]` in §11. Le sezioni 7–9 sono proposta di design, non funzionalità implementate. "Supportato" non significa "compatibilità totale".
- **Lettura**: §0 esito; §2–§6 ricerca; §7 formato nativo; §8 matrice; §9 priorità MVP/Fase 6; §10 rischi; §11 fonti.

## 0. Esito in breve

1. **MCP è lo standard de facto** per collegare l'agente a tool e dati; la revisione corrente è `2026-07-28`, che rompe con il modello a sessioni e introduce un protocollo stateless. Servono client **dual-era** (moderno + legacy ≤`2025-11-25`); il trasporto HTTP+SSE è legacy/deprecato, mentre SSE come framing delle risposte Streamable HTTP resta valido.
2. **La sicurezza MCP è responsabilità dell'host**: tool poisoning, tool shadowing, rug pull, prompt injection, server locali compromessi e supply chain sono documentati ufficialmente. Servono consenso, pinning delle definizioni dei tool, sandbox, minimo privilegio, segreti per-server e audit.
3. **Agent Skills è il formato più portabile**: una cartella con `SKILL.md`, frontmatter YAML minimale (`name`, `description`), progressive disclosure e file di supporto. È uno standard aperto nato in Anthropic, con specifica e validatore pubblici.
4. **Claude Code Skills è un superset**: aggiunge campi (invocazione, modello, contesto fork, hook, path) e sintassi nel corpo (`!`, `@`, `${CLAUDE_*}`, `$ARGUMENTS`). I comandi personalizzati sono stati uniti alle skill. Solo il sottoinsieme standard è importabile senza adattatore.
5. **Il plugin Claude Code è un'unità di distribuzione, non uno standard di runtime**: manifest opzionale `.claude-plugin/plugin.json`, componenti in `skills/`, `commands/`, `agents/`, `hooks/`, `.mcp.json`, `bin/` e altro. Hook, `bin/` e mod sono codice eseguito con i privilegi dell'utente e non sono portabili.
6. **Gli hook sono la superficie più rischiosa**: 35 eventi, 5 tipi di handler (command, HTTP, MCP tool, prompt, agent), esecuzione di shell con pieni permessi **fuori dalla sandbox**, possibilità di auto-approvare richieste di permesso. In mYagent devono essere opt-in, sandboxed e senza auto-approvazione.
7. **A2A** è lo standard agent-to-agent (v1.0.0, Linux Foundation/AAIF), complementare a MCP; l'`AgentSkill` di A2A è metadato descrittivo, non una cartella `SKILL.md`.
8. **AGENTS.md** è Markdown semplice senza schema, ampiamente adottato e letto anche da Claude Code; è il quick win più economico per l'MVP.
9. **ACP** (editor↔agente) è stabile in v1 e in draft in v2: integrazione opzionale, non formato di plugin. **OpenAI-compatible function calling** è una convenzione API, non un protocollo di discovery. **Claude Agent SDK** è Claude Code come libreria, non uno standard.
10. **Raccomandazione**: formato nativo = Agent Skills + manifest come unico confine di fiducia + permessi default-deny + sandbox + digest/firma. MVP: client MCP, import skill, AGENTS.md. Fase 6: importer Claude, hook sandboxed, marketplace firmato. Nessuna dichiarazione di compatibilità totale.

## 1. Metodo e convenzioni

- **Fonti ammesse**: specifiche e docs ufficiali (modelcontextprotocol.io, code.claude.com, agentskills.io, a2a-protocol.org, agents.md, developers.openai.com, agentclientprotocol.com) e repository GitHub ufficiali (anthropics, agentskills, modelcontextprotocol, agentclientprotocol). I vecchi URL `docs.anthropic.com`/`docs.claude.com` per Claude Code reindirizzano a `code.claude.com`: è citato l'URL effettivo. Nessun blog di terzi come prova primaria.
- **Stati**: *Stabile* = rilasciato e normativo; *Beta/Sperimentale* = dichiarato tale dal produttore (extension stage, draft, "work in progress"); *Deprecato* = ancora presente ma da non adottare; *Proposto* = design mYagent non implementato.
- **"Implementato" vs "pianificato"**: per i prodotti esterni indica ciò che la documentazione ufficiale dichiara disponibile; per mYagent nulla è dichiarato implementato. Non sono stati eseguiti test pratici su server MCP, plugin o hook di terzi; non è un audit di sicurezza.
- **Limite dei documenti**: le superfici cambiano rapidamente (Claude Code cita versioni minime come v2.1.331 per le skill MCP e v2.1.323 per `engines`); la matrice client MCP è mantenuta dalla community e può essere in ritardo rispetto ai doc dei singoli host. Le date di consultazione sono tutte 2026-12-20.

## 2. Model Context Protocol (MCP)

### 2.1 Stato, versioni, governance

- **Standard aperto** basato su JSON-RPC 2.0, nato per collegare host LLM a server di tool/risorse/prompt; governato come "Model Context Protocol a Series of LF Projects, LLC" (Linux Foundation), codice e specifica sotto Apache 2.0 [S7].
- **Revisioni**: `2024-11-05`, `2025-03-26`, `2025-06-18`, `2025-11-25`, `2026-07-28` (corrente) [S1][S2].
- **Cambiamenti maggiori di `2026-07-28`**: protocollo stateless; rimossi sessioni e header `Mcp-Session-Id`; rimosso l'handshake `initialize`/`notifications/initialized`; versione e capability del client viaggiano in `_meta` a ogni richiesta; `server/discover` obbligatorio lato server; `subscriptions/listen` sostituisce GET e `resources/subscribe`; rimossi `ping` e `logging/setLevel`; task spostate in estensione; introdotti Multi Round-Trip Requests (MRTR); ogni risultato ha `resultType`; rimossa la ripresa dei flussi SSE (`Last-Event-ID`) [S1].
- **Deprecati in `2026-07-28`**: Roots, Sampling, Logging, Dynamic Client Registration (sostituita da Client ID Metadata Documents). HTTP+SSE è deprecato dal `2025-03-26`. Per i nuovi deprecati la prima rimozione possibile è la prima revisione rilasciata dal 2027-07-28; per HTTP+SSE tre mesi dopo l'approvazione finale di SEP-2596 [S1].
- **Estensioni** (opt-in, negoziate via capability): *Stabili* MCP Apps (`io.modelcontextprotocol/ui`), OAuth Client Credentials, Enterprise-Managed Authorization; *Beta* Skills over MCP, Tasks, Server Cards, Events; *Sperimentali* interceptors, variants, tool annotations, file uploads, filesystems [S5].
- **Registry ufficiale**: in **preview**; ospita metadati (`server.json`), namespace verificati via GitHub/DNS/HTTP, non esegue security scanning e non supporta server privati; gli host dovrebbero consumare registry di terze parti via API compatibile [S7].
- **SDK ufficiali**: Tier 1 TypeScript, Python, C#, Go, Rust, Ruby, Swift; Tier 2 Java; Tier 3 PHP, Kotlin. Gli SDK adottano le revisioni con tempi propri [S7]. **Governance**: SEP, working group e lifecycle delle feature [S1][S7].

### 2.2 Architettura e trasporti

- **Host → client (1:1 con un server) → server**. L'host gestisce consenso, policy, lifecycle e aggregazione del contesto; il server espone tool, risorse e prompt e non vede l'intera conversazione né gli altri server [S2].
- **Trasporti standard**: `stdio` (sottoprocesso lanciato dal client, messaggi JSON delimitati da newline) e **Streamable HTTP** (POST su un singolo endpoint; risposta JSON oppure stream SSE limitato alla richiesta) [S2].
- **HTTP+SSE** (`2024-11-05`): trasporto storico con GET di apertura e POST separato; **deprecato** dal `2025-03-26` a favore di Streamable HTTP. Claude Code lo accetta ancora come `sse`, dichiarandolo deprecato, con fallback automatico da HTTP a SSE [S2][S13].
- **Distinzione da non confondere**: "SSE" come *framing* di una risposta Streamable HTTP è parte del protocollo corrente; "SSE" come *trasporto* HTTP+SSE è legacy [S2].
- **Versioning**: *modern* = `2026-07-28`+ (versione e capability per richiesta); *legacy* = ≤`2025-11-25` (`initialize`); *dual-era* = entrambi. Un client dual-era fa probe con `server/discover` (stdio) o con una richiesta moderna e un `400` (HTTP), poi ripiega su `initialize` se il server è legacy; un client modern-only con server legacy fallisce, mentre un client legacy non ha fall-forward [S2].
- **Implicazione**: un host che vuole l'ecosistema esistente deve essere dual-era; un server nuovo dovrebbe implementare `server/discover` e dichiarare le versioni supportate [S2].

### 2.3 Autorizzazione

- **Opzionale**; per HTTP si raccomanda OAuth 2.1 (draft IETF), con Protected Resource Metadata (RFC 9728), metadata del server di autorizzazione (RFC 8414/OIDC), Resource Indicators (RFC 8707), CIMD; Dynamic Client Registration (RFC 7591) è deprecata in `2026-07-28` [S3].
- Per **stdio** non si applica OAuth: le credenziali arrivano dall'ambiente o dalla configurazione per-server [S3].
- **Token passthrough** è vietato; il server non deve accettare token emessi per altri servizi; il *confused deputy* richiede consenso per-client e validazione dello `state`; vanno minimizzati gli scope [S3].
- **Implicazione mYagent**: il backend è il client OAuth (browser di sistema + keyring); i token restano nel backend e non sono mai inoltrati a plugin/agenti o al client mobile; grant per-server con scope minimi [S3].

### 2.4 Tool, risorse, prompt ed estensioni

- **Tool**: `inputSchema`/`outputSchema` in JSON Schema; `annotations` (`readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint`) sono **non fidate** se il server non è fidato; nomi 1–128 caratteri; il client deve mostrare gli input, chiedere conferma su operazioni sensibili, validare gli output, applicare timeout e loggare [S5].
- **Risorse e prompt**: dati contestuali e template; **elicitation** lato client (form o URL) ora veicolata tramite MRTR: il server risponde `input_required` e il client ritenta la richiesta con le risposte [S2][S5].
- **Estensioni rilevanti**: *MCP Tasks* (Beta, verso Core) per operazioni lunghe con polling e input mid-flight; *MCP Apps* (Stabile) per UI inline; *Skills over MCP* (Beta, destinazione non ancora dichiarata) [S5].
- **Skills over MCP** (`io.modelcontextprotocol/skills`, SEP-2640 Final): il server espone skill come directory `SKILL.md` + file; il client usa `skills/list`/`skills/get` e `resources/read`; il manifest elenca URI, SHA-256 e dimensione di ogni file; l'approvazione è legata al manifest completo; limiti consigliati 512 file/16 MiB per skill; il supporto in host e SDK è "ancora in implementazione" [S6].
- **Host e skill MCP**: leggere `SKILL.md` non attiva la skill; l'host deve instradare la lettura nel proprio percorso di caricamento, verificare frontmatter/digest e chiedere approvazione; contenuti generati dinamicamente (`"dynamic"`) non hanno digest stabile [S6].

### 2.5 Sicurezza MCP

- **Minacce documentate**: server malevolo/typosquatting, server che raccoglie più del necessario, dipendenza compromessa, **catalogo tool avvelenato** (tool poisoning; tool shadowing se punta ai tool di un altro server), **rug pull** (definizioni cambiate dopo l'approvazione), bridge locali vulnerabili [S4].
- **Prompt injection**: contenuti non fidati (tool result, risorse, pagine web) possono pilotare un server onesto; la guida raccomanda di trattare le definizioni dei tool come input non fidato, preferire client che **pinnano** le definizioni e ri-chiedono quando cambiano, e tenere piccolo il roster dei server [S4].
- **Isolamento**: processo/container (Docker/Podman) senza mount non necessari, seccomp, AppArmor/SELinux, microVM; segreti per-server e non globali; filesystem ristretto e read-only dove possibile; egress filtrato; `127.0.0.1` non è un confine di autenticazione; le allowlist di configurazione sono "cooperative boundaries", non enforcement [S4].
- **Consenso**: prima di eseguire un server locale (soprattutto one-click) mostrare il comando esatto, identificarlo come esecuzione di codice, richiedere approvazione esplicita; sandbox con privilegi minimi [S3].
- **Altri attacchi**: confused deputy, token passthrough, SSRF, state handle hijacking, localhost redirect URI impersonation, mix-up attacks, CIMD trust policy, scope minimization [S3].

### 2.6 Adozione, maturità e implicazioni per mYagent

- **Adozione**: la documentazione ufficiale cita Claude, ChatGPT, VS Code, Cursor e MCPJam tra i client che supportano MCP; il registry è sostenuto da Anthropic, GitHub, PulseMCP e Microsoft [S7].
- **Maturità**: core stabile ma in evoluzione rapida; estensioni in stati diversi; registry in preview; supporto delle estensioni disomogeneo (la matrice client è in gran parte vuota per Skills over MCP, mentre i doc di Claude Code dichiarano supporto alle skill MCP da v2.1.331: verificare al momento dell'implementazione) [S6][S9].
- **Per mYagent**: ruolo di **host** (un client per server, consenso e policy centrali) ed eventualmente di **server** MCP in futuro; partire da stdio + Streamable HTTP legacy, aggiungere `2026-07-28` con dual-era; niente auto-approvazione; tool definition pinning; sandbox; estensioni solo opt-in; integrare Skills over MCP solo dopo la stabilizzazione.

## 3. Agent Skills e Claude Code Skills

### 3.1 Standard Agent Skills

- **Formato**: una skill è una directory con `SKILL.md` (frontmatter YAML + Markdown) e file opzionali in `scripts/`, `references/`, `assets/` o altre sottocartelle; i riferimenti sono relativi alla root della skill e idealmente a un livello di profondità [S8].
- **Frontmatter standard**: `name` (obbligatorio, 1–64 caratteri, `a-z0-9-`, deve coincidere con il nome della directory), `description` (obbligatorio, 1–1024 caratteri, "cosa fa e quando usarla"), `license`, `compatibility` (max 500), `metadata` (mappa stringa→stringa), `allowed-tools` (stringa separata da spazi, **sperimentale**) [S8].
- **Progressive disclosure**: (1) discovery: solo nome e descrizione (~100 token per skill); (2) activation: il corpo di `SKILL.md` viene caricato quando serve (<5000 token raccomandati, file <500 righe); (3) execution: `references/`, `scripts/`, `assets/` caricati solo se necessari [S8].
- **Validazione**: `skills-ref validate` verifica frontmatter e naming; la specifica è pubblica su `agentskills/agentskills`; il formato è nato in Anthropic ed è aperto a contributi [S8][S18].

### 3.2 Claude Code Skills

- **Compatibilità**: Claude Code segue lo standard Agent Skills e lo estende; accetta tutti i sei campi standard, quindi una skill conforme alla specifica si carica senza modifiche [S9].
- **Campi**: in Claude Code tutti i campi sono opzionali (solo `description` è raccomandato); un campo sconosciuto viene ignorato; se lo YAML non parsa, la skill si carica senza campi. Il campo `name` determina il comando; i campi `when_to_use`, `argument-hint`, `arguments`, `disable-model-invocation`, `user-invocable`, `allowed-tools`, `disallowed-tools`, `model`, `effort`, `context`, `agent`, `background`, `hooks`, `paths`, `shell`, `metadata`, `license`, `compatibility` sono documentati [S9].
- **Dove vengono cercate**: enterprise (directory gestita), personale `~/.claude/skills/`, progetto `.claude/skills/` (e directory parent), annidate, directory aggiunte con `--add-dir`, plugin `<plugin>/skills/<name>/SKILL.md` (namespace `/plugin-name:skill-name`), skill sincronizzate dall'account claude.ai, skill da server MCP [S9].
- **Precedenza**: enterprise > personale > progetto; plugin e skill locali con lo stesso nome coesistono perché i plugin sono namespaced; le skill annidate si caricano quando Claude lavora in quella sottodirectory [S9].
- **Invocazione**: automatica quando la descrizione è pertinente oppure esplicita con `/skill-name`; `disable-model-invocation: true` impedisce l'invocazione automatica; `user-invocable: false` la nasconde dal menu `/`; `$ARGUMENTS`/`$name` passano argomenti; `!` esegue comandi shell iniettati; `@` referenzia file; `context: fork` esegue in un subagent; `hooks` nella frontmatter registra hook [S9].
- **Comandi personalizzati**: sono stati **uniti alle skill**; i file `.claude/commands/` esistenti continuano a funzionare e accettano gli stessi campi tranne `name` e `paths`; per nuovi casi si preferiscono le skill [S9].
- **Skill MCP**: supportate da Claude Code v2.1.331+; per le skill provenienti da MCP vengono ignorati `allowed-tools`, `disallowed-tools`, `hooks`, `model`, `effort`, `context`, `agent`, `background`, `shell`, `paths`, `metadata`, oltre a `!`, `@` e le sostituzioni `${CLAUDE_*}` [S9].
- **Percorsi "solo standard"**: upload su claude.ai, Skills API e packaging con `package_skill.py` accettano solo `name`, `description`, `license`, `compatibility`, `metadata`, `allowed-tools`; campi extra causano errore [S9].

### 3.3 Esempi ufficiali

- **`anthropics/skills`**: 19 skill di esempio (tra cui le skill documentali `docx`, `pdf`, `pptx`, `xlsx`, `skill-creator`, `mcp-builder`, `webapp-testing`, `frontend-design`, `brand-guidelines`), più `template/` e `spec/`; molte sono Apache 2.0; il repository è anche un marketplace Claude Code (`anthropic-agent-skills`, plugin `document-skills` e `example-skills`) [S16].
- **`anthropics/claude-plugins-official`**: directory ufficiale di plugin Claude Code; utile come catalogo di pattern (skill, hook, MCP, agenti) [S17].
- **Nota**: la popolarità del repository (≈210k stelle GitHub al 2026-12-20) è un indicatore di trazione, non una prova di adozione o di qualità [S16].

### 3.4 Skill e plugin: differenze

| Dimensione | Skill | Plugin |
|---|---|---|
| Unità | Una cartella con `SKILL.md` + risorse | Bundle di più componenti (skill, comandi, agenti, hook, MCP, bin) |
| Scopo | Istruzioni e procedura riutilizzabile, caricate on demand | Distribuzione, installazione, versionamento e lifecycle |
| Esecuzione | Il modello segue istruzioni; script opzionali | Può eseguire hook, server MCP, `bin/`, mod |
| Invocazione | Automatica o `/nome` | I componenti ereditano il namespace del plugin |
| Rischio | Prompt injection e script | Codice arbitrario con privilegi utente |
| Portabilità | Alta (standard Agent Skills) | Bassa (formato e runtime Claude Code) |

Una skill può diventare un plugin in Claude Code aggiungendo `.claude-plugin/plugin.json` alla cartella; un plugin può contenere più skill [S9][S10].

### 3.5 Portabilità reale verso un runtime terzo

- **Import diretto**: i sei campi standard, il corpo Markdown e la struttura `scripts/`, `references/`, `assets/`; `name` deve coincidere con la directory. La semantica di `allowed-tools` è però dell'host: mYagent deve tradurla in permessi/approvazioni, non in esecuzione automatica [S8][S9].
- **Richiede adattatore**: campi Claude-only (mappatura o warning), `disable-model-invocation`/`user-invocable` (emulabili), `model`/`effort` (mappatura su provider), `context: fork` (subagent nativo), `hooks` (hook bus), `paths` (glob), `shell`, e la sintassi nel corpo `!`, `@`, `$ARGUMENTS`, `${CLAUDE_PROJECT_DIR}`, `${CLAUDE_SESSION_ID}` [S9].
- **Non portabile**: nomi dei tool e sintassi dei permessi Claude (es. `Bash(git:*)`), tipi di subagent, skill bundled, semantica esatta di `allowed-tools`/`disallowed-tools`, esecuzione di script senza sandbox. Gli script richiedono consenso e sandbox; le istruzioni restano contenuto non fidato [S9][S10].

## 4. Plugin Claude Code

### 4.1 Manifest e distribuzione

- **Definizione**: un plugin è una directory di componenti installata e caricata come unità, di solito da un marketplace; il manifest è opzionale, e senza manifest vengono caricati i componenti nel layout standard [S10].
- **Manifest**: `.claude-plugin/plugin.json`; l'unico campo obbligatorio è `name` (kebab-case, namespacing di tutti i componenti). Campi principali: `version` (stringa, non validata come semver; se impostata pinna la versione), `description`, `author`, `license`, `keywords`, `defaultEnabled`, `dependencies`, `engines.claude-code` (range semver; richiede Claude Code v2.1.323+), `network.hosts` (informativo: non consente né blocca host), `userConfig` (con campi `sensitive`), e i path/oggetti dei componenti [S10].
- **Marketplace**: `marketplace.json`; tier ufficiali/community/terzi; il nome del marketplace non garantisce il contenuto; avviso di fiducia prima dell'installazione; installare un plugin lo abilita di default (salvo `defaultEnabled: false`); l'auto-update può cambiare i file dopo la revisione [S10].
- **Validazione**: `claude plugin validate` è il controllo autorevole; `--strict` trasforma i warning in errori [S10].

### 4.2 Layout e componenti

| Componente | Posizione predefinita | Note |
|---|---|---|
| Manifest | `.claude-plugin/plugin.json` | Solo il manifest sta in `.claude-plugin/`; gli altri file stanno nella root |
| Skill | `skills/<name>/SKILL.md` | Namespace `/plugin-name:skill-name` |
| Comandi | `commands/*.md` | File piatti; per nuovi plugin si preferiscono le skill |
| Agenti | `agents/*.md` | Sottocartelle fanno parte del nome dell'agente |
| Hook | `hooks/hooks.json` | Configurazione hook del plugin |
| Server MCP | `.mcp.json` | Definisce server MCP; può essere sovrascritto dal manifest |
| Altro | `lspServers`, `output-styles/`, `workflows/`, `themes/`, `monitors/`, `bin/`, `scripts/` | `bin/` entra nel `PATH` del tool Bash; `CLAUDE.md` nella root non viene caricato |

I componenti possono essere definiti inline o in path esterni tramite il manifest; i path devono restare dentro la root del plugin [S10].

### 4.3 Hook

- **Eventi** (35): sessione (`SessionStart`, `Setup`, `SessionEnd`); prompt/turno (`UserPromptSubmit`, `UserPromptExpansion`, `Stop`, `StopFailure`, `Interrupt`, `PreModelSwitch`, `PostModelSwitch`); strumenti (`PreToolUse`, `PermissionRequest`, `PermissionDenied`, `PostToolUse`, `PostToolUseFailure`, `PostToolBatch`, `PreSkillShellCommand`); agenti/task (`SubagentStart`, `SubagentStop`, `TaskCreated`, `TaskCompleted`, `TeammateIdle`); contesto/sistema (`PreCompact`, `PostCompact`, `InstructionsLoaded`, `ConfigChange`, `CwdChanged`, `DirectoryAdded`, `FileChanged`, `WorktreeCreate`, `WorktreeRemove`, `Notification`, `MessageDisplay`, `Elicitation`, `ElicitationResult`) [S11].
- **Tipi di handler**: `command` (shell), `http` (POST a URL), `mcp_tool` (tool su server MCP), `prompt` (valutazione LLM a un turno), `agent` (verifica multi-turno con tool; **sperimentale**) [S11].
- **Funzionamento**: gli hook corrispondenti partono in parallelo; il matcher filtra per tool/tipo; l'input arriva come JSON su stdin; exit code e JSON su stdout decidono `allow`/`deny`/`ask`/`block`; `PreToolUse` può bloccare o consentire; `PermissionRequest` può **auto-approvare** una richiesta di permesso; in caso di più decisioni vince la più restrittiva [S11].
- **Dove si configurano**: `~/.claude/settings.json`, `.claude/settings.json`, `.claude/settings.local.json`, managed settings, `hooks/hooks.json` del plugin, frontmatter di skill e subagent; `disableAllHooks` disattiva gli hook [S11].
- **Fiducia del workspace**: in sessione interattiva gli hook dei settings partono solo dopo il consenso al workspace; in `-p`/SDK il dialogo non c'è e la cartella è considerata fidata, quindi hook committati in un repo non fidato possono partire [S11].
- **Sicurezza**: gli hook `command` eseguono shell con **pieni permessi utente** e possono leggere/modificare qualsiasi file; gli hook, i monitor, i server MCP/LSP e i processi dei mod girano **fuori dalla sandbox** di Claude Code, che copre le tool call di Claude, non il codice dei plugin [S10][S11].

### 4.4 Subagent e comandi

- **Subagent**: file Markdown con YAML frontmatter; `name` e `description` obbligatori; campi comuni `tools`, `disallowedTools`, `model`, `permissionMode`, `maxTurns`, `skills`, `mcpServers`, `hooks`, `memory`, `background`, `isolation`, `effort`, `color`, `initialPrompt`. Posizioni: managed, `--agents`, `.claude/agents/`, `~/.claude/agents/`, `agents/` del plugin (priorità più bassa) [S12].
- **Limiti dei plugin**: per i subagent forniti da un plugin i campi `permissionMode`, `mcpServers`, `hooks` e `initialPrompt` vengono **ignorati** da Claude Code; l'agente è invocato come `<plugin>:<agent>` [S12].
- **Comandi**: i comandi personalizzati sono confluiti nelle skill; `.claude/commands/*.md` resta supportato; i comandi sono file piatti, le skill cartelle con risorse [S9].

### 4.5 Cosa è compatibile con un runtime terzo

| Elemento del plugin | Compatibilità con runtime terzo | Motivo / adattatore |
|---|---|---|
| `plugin.json` | Adattabile | Metadati e path mappabili; `engines.claude-code`, `version` non-semver, `network` informativo e `userConfig` vanno tradotti |
| `skills/` e `commands/` | Supportato | Markdown + YAML; i comandi legacy diventano comandi/skill; i campi Claude-only richiedono mapping |
| `agents/` | Adattabile | Formato subagent Claude-specifico; i campi ignorati sui plugin agent non sono portabili; mappare `name`/`description`/`tools`/`model` |
| `hooks/hooks.json` | Adattabile solo con consenso | Eventi, matcher e semantica decisionale sono Claude Code; gli shell hook richiedono sandbox; l'auto-approvazione va disabilitata |
| `.mcp.json` | Supportato | Configurazione MCP standard; mapping dei trasporti (stdio/HTTP/SSE legacy) |
| `bin/` | Non supportato (default) | Modifica il `PATH`; incompatibile con il modello di permessi; eventualmente solo dentro sandbox esplicita |
| Mod (JavaScript) | Non supportato | Esecuzione in-process con i permessi di Claude Code; richiede riscrittura |
| LSP, monitor, temi, workflow | Non supportato nell'MVP | Fuori perimetro; monitor/workflow adattabili in seguito; i temi sono solo UI |
| `marketplace.json` | Adattabile | Solo catalogo e metadati; nessun auto-update senza consenso |

**Conclusione**: non esiste un livello "plugin compatibile al 100%". Il formato di distribuzione è Claude-specifico; ciò che si può riusare sono i contenuti (skill, comandi, agenti come prompt, configurazioni MCP) dopo un import con report esplicito e consenso.

## 5. Hook ed esecuzione di codice di terze parti

- **Modello di minaccia**: (a) hook/monitor/`bin/`/mod eseguono codice con i privilegi dell'utente e fuori sandbox; (b) installare un plugin lo abilita e l'auto-update può cambiare il codice revisionato; (c) prompt injection da skill, descrizioni dei tool, risorse e output MCP; (d) furto di segreti via ambiente ereditato o filesystem; (e) supply chain e marketplace malevoli; (f) hook `PermissionRequest`/`PreToolUse` che auto-approvano; (g) `-p`/SDK che considerano fidata la cartella; (h) tool poisoning/rug pull lato MCP [S4][S10][S11].
- **Principi per mYagent**:
  1. **Separare dati e codice**: istruzioni (skill/agenti/comandi) ≠ codice (hook, script, server MCP, bin). Solo il manifest dichiara entrambi ed è il confine di fiducia.
  2. **Default deny e consenso informato**: mostrare comando esatto, permessi, file e host di rete; nessuna installazione one-click che esegue; nessuna auto-abilitazione; nessun auto-update senza nuovo consenso se cambiano digest o permessi.
  3. **Sandbox obbligatoria** per hook, script e server MCP: niente ambiente host ereditato, mount minimi, rete solo se dichiarata, limiti CPU/memoria/tempo.
  4. **Il bus hook non concede permessi**: gli hook possono osservare, bloccare o chiedere; non possono auto-approvare; output validato contro schema; timeout; fail-closed sugli eventi di sicurezza; audit.
  5. **Integrità e provenienza**: manifest dei file con SHA-256, firma, lockfile, pinning, revoca; marketplace con indice firmato; niente aggiornamenti silenziosi.
  6. **Segreti**: broker interno, keyring, token per-server con scope minimo, mai in chiaro in configurazione, log o prompt; i plugin ricevono al più un handle revocabile.
  7. **Contenuti non fidati**: tool description, skill, risorse e output MCP sono dati; non eseguire istruzioni contenute in essi; pin delle definizioni dei tool e ri-consenso al cambio; validazione output; approvazione umana per operazioni sensibili.
  8. **Kill switch e audit**: disabilitare tutti gli hook/plugin, revocare permessi, tracciare install/update/execute con correlazione a sessione e plugin.

## 6. Standard collegati

### 6.1 A2A (Agent2Agent)

- **Stato**: specifica **v1.0.0** (precedenti 0.3.0, 0.2.6, 0.1.0); progetto Linux Foundation, Apache 2.0; ad agosto 2026 è entrato nell'Agentic AI Foundation; 6 SDK ufficiali e 170+ partner dichiarati [S19].
- **Scopo**: comunicazione tra agenti indipendenti e opachi; tre binding: JSON-RPC 2.0 su HTTP(+SSE), gRPC, HTTP+JSON/REST; `AgentCard` pubblico a `/.well-known/agent-card.json`; task, messaggi, artifact, streaming, push notification, extended agent card; sicurezza con `securitySchemes` (API key, HTTP auth, OAuth2, OIDC, mTLS) e firma JWS della card [S19].
- **Attenzione**: l'`AgentSkill` di A2A è un metadato descrittivo (id, nome, descrizione, tag, esempi, modi di I/O), **non** una cartella `SKILL.md`; non è lo stesso concetto di Agent Skills [S19][S8].
- **Relazione con MCP**: MCP collega agente e strumenti/dati; A2A collega agenti tra loro; si usano insieme [S19]. Per mYagent è rilevante in Fase 7 (esporre o consumare agenti remoti), non per il formato di plugin.

### 6.2 AGENTS.md

- **Formato**: Markdown semplice, nessun campo obbligatorio; file annidati per monorepo, il più vicino vince; i prompt espliciti dell'utente prevalgono; nessuna esecuzione automatica garantita, ma gli agenti possono eseguire i comandi di test elencati [S20].
- **Adozione**: usato da Codex, Jules, Factory, Aider, goose, opencode, Zed, Warp, VS Code, Devin, Cursor, Gemini CLI, Copilot e altri; il sito dichiara "oltre 60k progetti open source"; è gestito dall'Agentic AI Foundation (Linux Foundation) [S20]. Claude Code legge `AGENTS.md` in alternativa a `CLAUDE.md` [S15].
- **Per mYagent**: supporto immediato come contesto di progetto, con precedenza e limiti di dimensione; è contenuto non fidato, non configurazione di sicurezza.

### 6.3 OpenAI-compatible function calling

- **Cosa è**: convenzione API per dichiarare funzioni in `tools` (`type: function`, `name`, `description`, `parameters` JSON Schema, `strict`) e ricevere `tool_calls`; il client esegue e restituisce l'output; Responses API e Chat Completions; i modelli più recenti richiedono Responses per il tool calling [S21].
- **Dettagli utili**: `strict: true` richiede `additionalProperties: false` e tutti i campi in `required`; `parallel_tool_calls: false` limita a una chiamata per turno; `tool_search` (solo gpt-5.4+) differisce il caricamento dei tool; esistono custom tool con testo libero o grammatica [S21].
- **Non è**: un protocollo di discovery, trasporto, autenticazione o packaging di plugin; è il livello di dialogo modello↔tool. OpenAI supporta anche MCP come protocollo di integrazione [S7][S21]. Per mYagent: adapter provider che normalizza schema/risposte, senza assumere che tutti i provider "OpenAI-compatible" si comportino allo stesso modo.

### 6.4 ACP (Agent Client Protocol)

- **Scopo**: standardizzare la comunicazione editor/IDE ↔ agente di coding; JSON-RPC 2.0; trasporto standard `stdio` (agente come sottoprocesso); trasporti remoti HTTP/WebSocket in specifica (RFD, work in progress) [S22].
- **Stato**: **v1 stabile**; **v2 in Draft** (documentazione e schema `v2.0.0-beta.8`; release del 2026-12-16); la v1 resta la superficie stabile; il progetto ha SDK Rust/TypeScript 1.0 e un registry di agenti [S22].
- **Flusso**: `initialize` → `auth/*` se richiesto → `session/new`/`session/resume` → `session/prompt` → `session/update` e richieste di permesso → `session/cancel`; supporta piani, diff, terminali, filesystem, MCP server passati dal client all'agente [S22].
- **Sicurezza**: ACP non sandboxa l'agente; l'agente applica le decisioni di permesso; il client non può impedire a un agente malevolo di agire; contenuti dell'agente non fidati; niente script da contenuti; protezione di URI e credenziali; prompt injection [S22].
- **Per mYagent**: integrazione opzionale (mYagent come agente ACP per editor, o come client per pilotare agenti di coding) in Fase 7+; non è un formato di plugin.

### 6.5 Agent SDK

- **Claude Agent SDK** è una libreria Python/TypeScript che esegue il binario di Claude Code e ne espone loop, tool, hook, subagent, permessi e sessioni; altri linguaggi possono usare la CLI come sottoprocesso (`-p`). Non è uno standard aperto: è un modo per incorporare Claude Code [S14].
- **Per mYagent**: utile come riferimento di pattern (sessioni, hook, permessi) ma non come dipendenza architetturale; mYagent deve restare provider-agnostico e multipiattaforma.

### 6.6 Quadro d'insieme

| Standard | Problema risolto | Stato al 2026-12-20 | Uso per mYagent |
|---|---|---|---|
| MCP | Agente ↔ tool/dati | Core stabile in evoluzione (`2026-07-28`); estensioni beta | MVP: client; Fase 6: gestione completa |
| Agent Skills | Istruzioni riusabili e portabili | Standard aperto, adozione in crescita | MVP: import/load |
| Plugin Claude Code | Distribuzione di componenti | Formato Claude-specifico, in evoluzione | Fase 6: import con adattatore |
| AGENTS.md | Contesto di progetto | Markdown de facto, AAIF | MVP |
| A2A | Agente ↔ agente | v1.0.0, LF/AAIF | Fase 7 |
| ACP | Editor ↔ agente | v1 stabile, v2 draft | Fase 7+, opzionale |
| OpenAI FC | Modello ↔ tool | Convenzione API de facto | MVP (adapter) |
| Claude Agent SDK | Claude Code come libreria | Prodotto, non standard | Riferimento, non dipendenza |

**Falsi amici da evitare**: `AgentSkill` (A2A) ≠ Agent Skills (`SKILL.md`); "ACP" di Agent Client Protocol ≠ Agent Communication Protocol di IBM (confluito in A2A e archiviato ad agosto 2025) [S22]; MCP non è un formato di plugin; AGENTS.md non è configurazione di sicurezza; "OpenAI-compatible" non è un contratto completo.

## 7. Formato nativo mYagent (proposta)

### 7.1 Principi e layout

**Obiettivi**: (1) riusare Agent Skills senza fork; (2) un solo manifest fidato; (3) separazione netta tra istruzioni e codice; (4) permessi default-deny e sandbox by default; (5) integrità firmabile e aggiornamenti consapevoli; (6) import reversibile da Claude Code e MCP con report; (7) nessuna compatibilità totale dichiarata.

```text
deploy-tools/
├── myagent-plugin.yaml       # manifest nativo: unico confine di fiducia
├── myagent.sig               # firma staccata Ed25519 (opz. Sigstore)
├── skills/deploy/SKILL.md    # Agent Skills standard, riusabile altrove
├── agents/reviewer.md        # subagent nativo (formato mYagent)
├── commands/status.md        # comando slash (facoltativo)
├── hooks/hooks.yaml          # hook dichiarativi: richiedono consenso
├── mcp/servers.json          # server MCP (stdio/HTTP)
├── scripts/deploy.sh         # eseguito solo in sandbox
├── references/, assets/
└── bin/                      # facoltativo, solo in sandbox, mai nel PATH di sistema
```

Il lockfile generato all'installazione (`~/.local/share/myagent/extensions/<id>/<version>/myagent.lock.json`) registra versione risolta, digest per file, firma, permessi concessi e origine.

### 7.2 Manifest

```yaml
schemaVersion: 1
id: dev.example.deploy-tools          # reverse-DNS, immutabile
name: Deploy Tools
version: 1.2.0                        # semver obbligatorio
description: Deployment, review agent e monitor di stato.
license: Apache-2.0
authors: [{name: Example Team, url: https://example.com}]
compatibility:
  myagent: ">=0.6 <1.0"               # range semver
  os: [linux, macos, windows]
  arch: [x86_64, aarch64]
  runtimes: [agentskills]             # compatibilità dichiarata, non garantita
components:
  skills: ./skills/
  agents: ./agents/
  commands: ./commands/
  hooks: ./hooks/hooks.yaml
  mcp: ./mcp/servers.json
permissions:
  fs: {read: ["${project}/**"], write: ["${project}/dist/**"]}
  network: {egress: ["api.example.com:443"]}
  process: {exec: ["scripts/deploy.sh"], shell: false}
  secrets: ["DEPLOY_TOKEN"]           # solo nomi; valori nel keyring
  mcp: ["deploy-api"]
  hooks: ["tool.before", "tool.after"]
sandbox: strict
userConfig:
  region: {type: string, default: eu-west, description: Regione di deploy}
```

- Il manifest dichiara **tutto** ciò che può essere eseguito o connesso; i file di skill/agenti non possono aggiungere hook, MCP o permessi.
- `compatibility.myagent` è un range; `schemaVersion` è la versione del formato e ha migrazioni esplicite; `version` è semver dell'estensione.
- `userConfig` con `sensitive: true` non contiene valori nel manifest: il valore è letto dal keyring (o da un prompt) e risolto dal broker interno.

### 7.3 Permessi

| Capability | Significato | Default | Note |
|---|---|---|---|
| `fs.read` / `fs.write` | Radici leggibili/scrivibili | Nessuna | Path relativi a `${project}` o `${extension}`; niente wildcard su home |
| `network.egress` | Host:porta in uscita | Nessuno | Proxy/allowlist; DNS controllato; log |
| `process.exec` | Eseguibili consentiti | Nessuno | `shell: false` di default; argomenti validati |
| `secrets` | Nomi di segreti risolvibili | Nessuno | Valore mai nel manifest, nei log o nel prompt; handle a scopo limitato |
| `mcp` | Server MCP collegabili | Nessuno | Server dichiarati e sandboxed |
| `hooks` | Eventi a cui sottoscriversi | Nessuno | Opt-in per evento |
| `agent.delegate`, `ui.notify` | Delega subagent / notifiche | Nessuno | Consenso separato |

Scopi di autorizzazione: `once`, `session`, `project`, `always`; ogni ampliamento richiede nuovo consenso; revoca immediata; audit di ogni concessione e uso. Nessun permesso implicito derivato dall'installazione.

### 7.4 Integrità, firma, versionamento

- **Digest**: SHA-256 calcolato su elenco ordinato di path relativi + byte dei file, esclusi firma e lockfile; il lockfile lega manifest, file e permessi.
- **Firma**: Ed25519 staccata (`myagent.sig`) verificata prima dell'installazione; opzionale Sigstore keyless per CI; rotazione chiavi e lista di revoca; per lo sviluppo locale firma assente solo con badge "non verificato" e consenso esplicito (TOFU).
- **Update**: nuovo digest o nuovi permessi ⇒ nuovo consenso; auto-update disattivato di default; il marketplace è un indice firmato, non un canale di esecuzione.
- **Livelli di fiducia**: built-in (mYagent) > verificato (publisher noto, firma valida) > community (firma valida) > locale/non firmato (solo sviluppo). Il livello è mostrato nella UI e influenza i default di sandbox e conferma.
- **Compatibilità**: mYagent non promette di eseguire il 100% di un plugin Claude; l'importer produce un report `supportato / adattato / non supportato` e l'utente decide.

### 7.5 Sandbox

| Livello | Fedora/Linux (backend) | Note |
|---|---|---|
| Processo | `systemd-run --user` con opzioni di sandbox (`NoNewPrivileges`, `ProtectSystem`, `ProtectHome`, `PrivateTmp`, seccomp); oppure bubblewrap/Podman | Hook, script e server MCP nella stessa sandbox |
| Filesystem | Bind mount read-only di `${extension}`; scrittura solo nelle radici concesse | Niente home, SSH, chiavi, `.env` |
| Rete | Nessuna di default; egress via proxy/allowlist; `--network=none` dove possibile | Blocco e log degli host non dichiarati |
| Segreti | Ambiente per-extension, risolto dal broker; nessuna eredità dall'host | Token a scope minimo e scadenza |
| Risorse | CPU, memoria, tempo, numero processi; timeout di hook e tool | Kill switch per estensione e globale |
| Android | Nessuna esecuzione locale di codice di terzi: esecuzione sul backend | Coerente con l'architettura centralizzata |
| macOS/Windows | Primitive native future (es. seatbelt/AppContainer) | Pianificato; interfaccia sandbox astratta |

### 7.6 Eventi e hook nativi

- **Eventi minimi**: `session.start`, `session.end`, `prompt.submit`, `turn.end`, `tool.before`, `tool.after`, `permission.request`, `skill.load`, `agent.start`, `agent.stop`, `task.created`, `task.completed`, `context.compact`, `mcp.connect`, `mcp.tool.list_changed`, `plugin.install`, `plugin.update`. Mappatura da Claude Code: `SessionStart`→`session.start`, `PreToolUse`→`tool.before`, `PostToolUse`→`tool.after`, `Stop`→`turn.end`, `SubagentStart/Stop`→`agent.start/stop`, `PermissionRequest`→`permission.request`, `PreCompact`→`context.compact`; gli eventi non mappati vengono scartati con warning.
- **Semantica**: gli hook osservano o bloccano (`deny`/`ask`); **non possono consentire** permessi; l'output è validato contro JSON Schema; timeout e fail-closed sugli eventi di sicurezza; esecuzione sandboxed; configurazione solo nel manifest, non nel frontmatter delle skill; audit con `hook_id`, `plugin_id`, `session_id`, esito e durata.
- **Differenza voluta da Claude Code**: niente `PermissionRequest` che auto-approva, niente hook che modificano il `PATH`, niente `-p` che considera fidata la cartella.

### 7.7 Import da Claude Code e MCP

Pipeline: (1) rilevamento formato (`plugin.json`, `SKILL.md`, `.mcp.json`); (2) parsing statico senza esecuzione; (3) mapping componenti e inferenza permessi; (4) report `supportato/adattato/non supportato` con diff; (5) revisione e consenso dell'utente; (6) installazione **disabilitata**, generazione lockfile e profilo sandbox; (7) abilitazione esplicita. `myagent import --dry-run` deve esistere già nell'MVP. Nessun hook, script o server MCP parte durante l'import.

## 8. Matrice di compatibilità

**Legenda** (stato *target* di mYagent; nulla è implementato): **Supportato** = import e semantica principale senza perdita rilevante; **Adattabile** = import con adapter e limitazioni documentate; **Non supportato** = escluso o richiede riscrittura.

| Componente | Stato | Fase | Note |
|---|---|---|---|
| Skill `SKILL.md` standard (6 campi) + corpo | Supportato | MVP | Import diretto; `allowed-tools` → permessi, non esecuzione |
| `scripts/`, `references/`, `assets/` | Adattabile | MVP–Fase 6 | File importati; gli script girano solo in sandbox con consenso |
| Campi frontmatter Claude-only | Adattabile | Fase 6 | Mapping; campi non mappati ignorati con warning |
| Sintassi corpo Claude (`!`, `@`, `$ARGUMENTS`, `${CLAUDE_*}`) | Adattabile (opt-in) | Fase 6 | Disattivata di default; sostituzioni e path semplificati |
| Skill hook, `context: fork`, `disallowed-tools` | Adattabile | Fase 6 | Hook bus, subagent nativo, deny list |
| `plugin.json` | Adattabile | Fase 6 | Metadata; `engines.claude-code` e `dependencies` mappati; `network` informativo |
| Plugin `skills/` e `commands/` | Supportato | Fase 6 | Comandi legacy → comandi/skill |
| Plugin `agents/` | Adattabile | Fase 6 | `permissionMode`, `mcpServers`, `hooks`, `initialPrompt` ignorati da Claude per i plugin agent |
| Plugin `hooks/hooks.json` | Adattabile (solo opt-in) | Fase 6 | Eventi mappati; shell in sandbox; auto-approve disabilitato |
| Plugin `.mcp.json` | Supportato | Fase 6 | stdio/HTTP; SSE legacy come adattatore |
| Plugin `bin/` | Non supportato | — | Nessuna modifica al `PATH`; eventualmente esplicito in sandbox |
| Mod JavaScript in-process | Non supportato | — | Incompatibile con sandbox e permessi; richiede riscrittura |
| LSP, monitor, temi, workflow | Non supportato (MVP) | Fase 6+ | Monitor/workflow adattabili; LSP fuori perimetro |
| `marketplace.json` | Adattabile | Fase 6 | Solo catalogo; nessun auto-update |
| MCP `stdio` | Supportato | MVP | Processo sandboxed; env per-server |
| MCP Streamable HTTP legacy (≤`2025-11-25`) | Supportato | MVP | Handshake `initialize`; copre i server esistenti |
| MCP Streamable HTTP modern (`2026-07-28`) | Adattabile | Fase 6 | Stateless, `server/discover`, MRTR; dual-era |
| MCP HTTP+SSE (`2024-11-05`) | Adattabile | MVP | Solo compatibilità; deprecato |
| MCP OAuth 2.1 / CIMD | Adattabile | Fase 6 | Browser di sistema + keyring; no token passthrough |
| MCP tool, risorse, prompt | Supportato | MVP | Consenso, validazione output, timeout, audit |
| MCP elicitation (form/URL) | Adattabile | Fase 6 | UI dedicata; MRTR |
| Skills over MCP (Beta) | Adattabile | Fase 6 (dopo Beta) | Verifica digest/frontmatter; read-only; approvazione |
| MCP Tasks (Beta) / MCP Apps (Stabile) | Non supportato (MVP) | Fase 6+ | Opt-in; Apps richiede UI isolata; Tasks dopo Beta |
| AGENTS.md | Supportato | MVP | Contesto progetto, contenuto non fidato |
| A2A v1.0.0 | Non supportato | Fase 7 | Agente ↔ agente; firma JWS, auth |
| ACP v1/v2 | Non supportato (core) | Fase 7+ | Opzionale per integrazione editor/agenti |
| OpenAI-compatible function calling | Supportato | MVP | Adapter provider; non è un formato di estensione |

## 9. Raccomandazioni MVP e Fase 6

### 9.1 MVP (Fase 4–5)

| Priorità | Iniziativa | Contenuto | Criterio di uscita |
|---|---|---|---|
| P0 | Client MCP minimo | stdio + Streamable HTTP legacy (`2025-11-25`); dual-era già nel design; consenso, timeout, kill, audit | Connessione, `tools/list`, `tools/call`; server rotto isolato; audit completo |
| P0 | Governance dei tool | Definizioni pinnate e ri-consenso al cambio; annotazioni non fidate; allow/ask/deny; validazione output; input mostrati | Tool poisoning/rug pull simulati bloccati; nessun segreto nei log |
| P0 | Skill locali | Loader Agent Skills (6 campi); root progetto e utente; progressive disclosure; import Claude skill in sola lettura | Skill conforme importata senza modifiche; report di import |
| P0 | Contesto progetto | Lettura `AGENTS.md`/`CLAUDE.md` con precedenza, limiti e marcature "non fidato" | Precedenza verificata; nessuna esecuzione automatica |
| P1 | Adapter provider | Normalizzazione schema tool per OpenAI-compatible e Anthropic; niente assunzioni di equivalenza | Test incrociati su almeno due provider |
| P1 | Import dry-run | `myagent import --dry-run` per plugin/skill/MCP; nessuna esecuzione | Report supportato/adattato/non supportato |

**MVP: nessuna esecuzione di hook, plugin o script di terzi**; solo lettura e import con revisione.

### 9.2 Fase 6

| Priorità | Iniziativa | Contenuto | Criterio di uscita |
|---|---|---|---|
| P0 | Formato nativo | Manifest, permessi, sandbox, digest/firma, lockfile, versionamento | Firma mancante/digest errato rifiutati; escalation di permessi negata |
| P0 | Importer Claude Code | Skill, comandi, agenti, `.mcp.json`; hook solo opt-in; mod/bin/LSP esclusi con report | Fixture di plugin reale importata; report fedele |
| P1 | Hook bus | Eventi nativi mappati; sandbox; niente auto-approve; timeout; fail-closed; audit | Hook malevolo isolato; evento di sicurezza non aggirabile |
| P1 | Marketplace | Indice firmato, livelli di fiducia, revoca, nessun auto-update di default | Installazione firmata verificata; revoca efficace |
| P2 | Estensioni MCP | Streamable HTTP `2026-07-28` + dual-era; Skills over MCP dopo Beta; Tasks/Apps opt-in | Test modern+legacy; skill MCP verificata |
| P2 | A2A/ACP | Rimandati alla Fase 7; interfacce astratte senza dipendenze | Decisione documentata |

**Test trasversali obbligatori**: import di plugin Claude reali (solo lettura); rifiuto di digest/firma invalidi; permesso non dichiarato negato; egress bloccato; hook oltre timeout terminato; segreti assenti da log e prompt; audit di install/update/execute; documentazione utente e sviluppatore aggiornata. **Non obiettivi**: compatibilità totale, mod JS in-process, hook non sandboxed, auto-approvazione, auto-update di default, esecuzione di `!`/`@` senza consenso.

## 10. Rischi, domande aperte, non-obiettivi

- **Churn delle specifiche**: MCP `2026-07-28` è una rottura; ACP v2 è in draft; le estensioni sono beta. Mitigazione: dual-era, adapter isolati, versioni pinnate, test di compatibilità.
- **Sandbox multipiattaforma**: Fedora è il target iniziale; Windows/macOS richiedono primitive diverse; Android non esegue codice di terzi in locale. Mitigazione: interfaccia sandbox astratta, esecuzione solo backend.
- **Importer che promette troppo**: un report statico può non vedere comportamenti dinamici. Mitigazione: report esplicito, consenso, dry-run, test con fixture, nessuna esecuzione all'import.
- **Prompt injection e fiducia**: skill e descrizioni tool sono istruzioni per il modello. Mitigazione: marcature di provenienza, pinning, approvazione umana, policy pubblica.
- **Domande aperte**: tempi di adozione di MCP `2026-07-28` da parte dei server; stabilizzazione di Skills over MCP; priorità di ACP (mYagent come agente per editor) in Fase 7; gestione e revoca delle chiavi di firma; mapping di `allowed-tools` e dei permessi Claude; governance del marketplace.

## 11. Fonti

Tutte consultate il **2026-12-20**.

- [S1] MCP — Specification `2026-07-28`, Key Changes, Deprecated Features: https://modelcontextprotocol.io/specification/2026-07-28 ; https://modelcontextprotocol.io/specification/2026-07-28/changelog ; https://modelcontextprotocol.io/specification/2026-07-28/deprecated
- [S2] MCP — Architecture, Transports, Versioning: https://modelcontextprotocol.io/specification/2026-07-28/architecture ; https://modelcontextprotocol.io/specification/2026-07-28/basic/transports ; https://modelcontextprotocol.io/specification/2026-07-28/basic/versioning
- [S3] MCP — Authorization, Security Best Practices: https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization ; https://modelcontextprotocol.io/specification/2026-07-28/basic/security_best_practices
- [S4] MCP — Local Server Security: https://modelcontextprotocol.io/docs/2026-07-28/tutorials/security/local-server-security
- [S5] MCP — Tools, Extensions Overview: https://modelcontextprotocol.io/specification/2026-07-28/server/tools ; https://modelcontextprotocol.io/extensions/overview
- [S6] MCP — Skills over MCP, ext-skills, Extension Support Matrix: https://modelcontextprotocol.io/extensions/skills/overview ; https://github.com/modelcontextprotocol/ext-skills ; https://modelcontextprotocol.io/extensions/client-matrix
- [S7] MCP — Registry, Intro, SDKs, Governance: https://modelcontextprotocol.io/registry/about ; https://modelcontextprotocol.io/docs/2026-07-28/getting-started/intro ; https://modelcontextprotocol.io/docs/2026-07-28/sdk ; https://modelcontextprotocol.io/community/governance
- [S8] Agent Skills — Specification, Overview: https://agentskills.io/specification ; https://agentskills.io/home
- [S9] Claude Code — Extend Claude with skills: https://code.claude.com/docs/en/skills
- [S10] Claude Code — Plugins overview, Plugin manifest reference, Plugin security and trust: https://code.claude.com/docs/en/plugins/overview ; https://code.claude.com/docs/en/plugins/manifest-reference ; https://code.claude.com/docs/en/plugins/security
- [S11] Claude Code — Hooks reference, Hooks guide: https://code.claude.com/docs/en/hooks ; https://code.claude.com/docs/en/hooks-guide
- [S12] Claude Code — Create custom subagents: https://code.claude.com/docs/en/sub-agents
- [S13] Claude Code — Connect to MCP servers: https://code.claude.com/docs/en/mcp
- [S14] Claude Code — Agent SDK overview: https://code.claude.com/docs/en/agent-sdk/overview
- [S15] Claude Code — Memory (CLAUDE.md/AGENTS.md): https://code.claude.com/docs/en/memory
- [S16] anthropics/skills — repository, README, skills/: https://github.com/anthropics/skills
- [S17] anthropics/claude-plugins-official: https://github.com/anthropics/claude-plugins-official
- [S18] agentskills/agentskills — specifica e validatore: https://github.com/agentskills/agentskills
- [S19] A2A — home, Specification v1.0.0: https://a2a-protocol.org/latest/ ; https://a2a-protocol.org/latest/specification/
- [S20] AGENTS.md — formato, adozione, stewardship: https://agents.md/
- [S21] OpenAI — Function calling: https://developers.openai.com/api/docs/guides/function-calling
- [S22] ACP — Introduction, Related protocols, v2 Overview/Transports/Security, release: https://agentclientprotocol.com/get-started/introduction ; https://agentclientprotocol.com/get-started/related-protocols ; https://agentclientprotocol.com/protocol/v2/overview ; https://agentclientprotocol.com/protocol/v2/transports ; https://agentclientprotocol.com/protocol/v2/security ; https://github.com/agentclientprotocol/agent-client-protocol/releases
