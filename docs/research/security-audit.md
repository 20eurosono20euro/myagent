# Audit di sicurezza — backend `myagentd`

> **Stato:** HEAD `45a8b61`; backend `myagentd` include il commit `9fa2d68`
> (workflow CRUD).
> Nessun WIP non committato in `services/myagentd` al momento del controllo.
> **Ambito:** `services/myagentd/myagentd` (auth, vault, api, policy, tools, sandbox,
> pool, checkpoints, runtime, streaming, subagents, netguard, http_fetch, redaction,
> logging) e confronto con `docs/03-security.md` e `docs/api/contract.md`.
> **Metodo:** revisione read-only del codice e test mirati in directory temporanee
> (fake/tmp, nessuna rete verso provider reali, nessun segreto reale, nessun
> apicluster). Le prove marcate "test" sono state eseguite con il venv del servizio;
> le altre sono dedotte dal codice con i riferimenti indicati.

## Findings

### F-01 — Alto — La root di progetto è scelta da qualsiasi dispositivo operatore: confine del filesystem e della sandbox annullato

- **File:** `services/myagentd/myagentd/api/routers/runs.py:61-68` (`POST /projects` con
  `require_auth`), `services/myagentd/myagentd/api/app.py:66-78` (router montato su
  entrambi i listener), `services/myagentd/myagentd/runtime/service.py:135-179`
  (accetta qualsiasi path assoluto esistente e directory, senza allowlist, admin o
  step-up), `services/myagentd/myagentd/sandbox/bwrap.py:104-142` (`--bind root root`
  rw; con root `/` emette `--bind / /` dopo i `--ro-bind` di sistema),
  `services/myagentd/myagentd/core/container.py:103-104` e
  `services/myagentd/myagentd/core/settings.py:173` (passphrase vault possibile in
  ambiente `MYAGENTD_VAULT_PASSPHRASE`).
- **Impatto:** un dispositivo operatore, anche remoto via Tailscale Serve o con
  permessi "sola lettura" in futuro (gli scope non sono applicati, F-11), può
  autorizzare `/`, `/proc` o `$HOME` come root di progetto. Da lì:
  `fs.read` (R0, nessuna approvazione) legge i file dell'utente e
  `/proc/<pid-daemon>/environ`; `fs.write`/`fs.patch` (R1, automatici in
  Assistita/Autonoma) scrivono ovunque l'utente possa scrivere; lo snapshot
  iniziale del checkpoint scansiona l'intera root e ne copia i file fino ai
  limiti; `shell.exec` in sandbox monta la
  root rw (con root `/` l'intero host diventa rw nel namespace). Nessuna azione
  passa dal listener admin né richiede freschezza admin.
- **Prova:** test: `_tool_fs_read({"path": "self/environ"}, ToolContext(root=Path("/proc")))`
  → `ok=True`, 3906 byte restituiti (contenuto non stampato). Test:
  `BubblewrapSandbox.build_command(["id"], Path("/"))` include, in quest'ordine,
  `--ro-bind /usr /usr ... --bind / /`; la bind rw di `/` copre i montaggi
  read-only precedenti. Il controllo in `create_project` è solo
  `is_absolute()` + `resolve(strict=True)` + `is_dir()`.
- **Raccomandazione:** autorizzare la root solo da listener admin con sessione
  fresca/step-up (o conferma locale esplicita); introdurre root consentite
  configurabili e rifiutare `/`, `/proc`, `/sys`, `/etc`, `$HOME` e directory di
  sistema; ripetere il controllo all'avvio del run e al checkpoint; far rifiutare
  a `bwrap` root `/` o directory di sistema e ordinare i mount in modo che la root
  rw non possa coprire i `--ro-bind`; non passare la passphrase del vault via
  ambiente (usare file 0600/systemd credential).

### F-02 — Medio — I tool filesystem non hanno denylist: `.env`, `.git`, chiavi e file di configurazione sono leggibili/scrivibili

- **File:** `services/myagentd/myagentd/tools/registry.py:100-114` (`safe_path`
  verifica solo la containment nella root), `:161-174` (`fs.read`),
  `:177-196` (`fs.write`), `:236-267` (`fs.patch`); requisito in
  `docs/03-security.md:318-328` ("Regole allow/deny per path; file di
  configurazione e `.git` protetti").
- **Impatto:** dentro un progetto normale, `fs.read` R0 restituisce al modello e
  agli eventi il contenuto di `.env`, `.git/config`, `.ssh/*`, `id_rsa`,
  credenziali e configurazioni; `fs.write`/`fs.patch` R1 possono modificare
  `.git/config`, `.git/hooks/*`, `.gitattributes`, `.gitconfig` e `AGENTS.md`.
  Alimenta F-03 (esecuzione comandi), F-04 (istruzioni) e F-05 (fuga di segreti).
  Il checkpoint esclude `.env*`/`*.pem`/`*.key` ma il percorso di lettura dei tool
  non ha alcuna esclusione.
- **Prova:** ragionamento sul codice: l'unico controllo è
  `resolved.relative_to(base)`; non esistono pattern negati né controllo su
  `.git`/dotfile. I test esistenti coprono solo path fuori root
  (`tests/test_harness.py:617-618`).
- **Raccomandazione:** definire una denylist condivisa a livello di registry
  (`**/.git/**`, `.env*`, `.ssh/**`, `id_*`, `*.pem`, `*.key`, `.netrc`,
  `.npmrc`, `credentials*`) con override R4/ask; applicarla a lettura, scrittura,
  patch e a `_load_instructions`; impedire la scrittura di `.git/**` e dei file
  istruzioni del progetto.

### F-03 — Alto — I tool R0 `git.status`/`git.diff` eseguono helper scelti dal repository, fuori sandbox e senza approvazione

- **File:** `services/myagentd/myagentd/tools/registry.py:314-346` (`git.status` /
  `git.diff` lanciano `git` senza `--no-ext-diff`, `--no-textconv`, senza
  `-c core.fsmonitor=false`), `:199-207` (`_minimal_env` imposta `HOME=root` del
  progetto, quindi viene letto `<progetto>/.gitconfig`), `:210-233`
  (`_run_argv` con `subprocess.run` diretto e `shell=False`), `:236-267` (R0);
  `services/myagentd/myagentd/runtime/engine.py:1062-1071` (i R0 sono ammessi
  anche nei subagenti); `services/myagentd/myagentd/policy/engine.py:95-96`
  (R0 sempre `allow`).
- **Impatto:** un repository non fidato (clonato o creato dall'agente, oppure
  istruzioni in `AGENTS.md`/contenuto web) può far eseguire comandi arbitrari
  all'utente del daemon senza passare da R2, approvazione o sandbox. Con F-02
  l'agente può anche scrivere `.gitconfig`/`.git/config` e poi invocare il tool
  git, ottenendo code execution a partire da R1 automatico. Anche i subagenti
  read-only possono invocare `git` (R0).
- **Prova:** test: repo temporaneo con `.gitconfig` contenente
  `[diff] external = <script>`; `_tool_git_diff({}, ToolContext(root=repo))` ha
  creato il marker scritto dallo script, con `ok=True`. Vettori aggiuntivi noti:
  `diff.<driver>.textconv` via `.gitattributes` e `core.fsmonitor` in
  `.git/config`.
- **Raccomandazione:** eseguire git dentro la sandbox (o come R2 con
  approvazione); invocarlo con `GIT_CONFIG_NOSYSTEM=1`, `HOME` a directory vuota
  temporanea, `-c core.fsmonitor=false -c core.hooksPath=/dev/null`, e per il diff
  `--no-ext-diff --no-textconv`; impedire le scritture su `.git` (F-02);
  aggiungere test di regressione con repo malevolo.

### F-04 — Medio — Le istruzioni del progetto (file scrivibili dall'agente) entrano nel system prompt come istruzioni prioritarie

- **File:** `services/myagentd/myagentd/runtime/engine.py:348-373`
  (`_load_instructions` legge `AGENTS.md`, `CLAUDE.md` dalla root e
  `project.instructions`), `:375-414` (in particolare `:411-413`: "Istruzioni del
  progetto (priorità: progetto/AGENTS.md/CLAUDE.md)"); stessi file nei subagenti
  in `services/myagentd/myagentd/runtime/subagents.py:54-57`;
  `services/myagentd/myagentd/policy/engine.py:97-98` e
  `services/myagentd/myagentd/tools/registry.py:177-196` (scrittura R1 automatica
  in Assistita/Autonoma).
- **Impatto:** un repo/fornitura di terzi può includere `AGENTS.md` con
  istruzioni ostili che vengono elevate a istruzioni di sistema (non marcate come
  non fidate, con "priorità"); l'agente stesso, con una scrittura R1, può
  modificare il proprio system prompt per i run successivi o per i subagenti.
  Prompt injection persistente; può orientare l'agente verso F-03 o verso host in
  allowlist. `project.instructions` è impostabile da qualsiasi dispositivo in
  `POST /projects` (`runtime/service.py:153-165`).
- **Prova:** ragionamento sul codice; la provenienza è solo un'etichetta
  `[AGENTS.md]` nel testo, senza distinzione di fiducia né conferma/digest.
- **Raccomandazione:** trattare `AGENTS.md`/`CLAUDE.md` del repo come dato non
  fidato e delimitato, oppure richiedere conferma/digest dell'utente al primo
  caricamento e su ogni modifica; non caricare file scrivibili dall'agente nel
  ruolo system; includere questi file tra le scritture protette (F-02).

### F-05 — Medio — La redazione non copre i tool result inviati al modello né i messaggi/verifiche persistiti

- **File:** `services/myagentd/myagentd/runtime/engine.py:1409`
  (`_execute_tool_call` ritorna `result.as_model_content()` non redatto),
  `:1869-1879` (`_append_tool_message` copia il contenuto grezzo nei messaggi),
  `:546` e `:644` (contenuto del messaggio assistente salvato grezzo),
  `services/myagentd/myagentd/runtime/conversations.py:108-123` (`GET
  /conversations/{id}/messages` restituisce `content` grezzo),
  `services/myagentd/myagentd/runtime/engine.py:194` (gli eventi passano da
  `self.redactor.redact`; i messaggi no); `services/myagentd/myagentd/secrets/vault.py:493,520`
  (i segreti del vault sono registrati nel Redactor);
  `services/myagentd/myagentd/runtime/service.py:264-267,293` (`run.verification`
  restituito non redatto); `engine.py:2299-2308` (evidenze comando con argv grezzo).
- **Impatto:** con F-02 (o un file di progetto che contiene la chiave provider,
  oppure un segreto incollato dall'utente) il contenuto letto da `fs.read` arriva
  grezzo nel prompt inviato al provider LLM e nei messaggi persistiti; gli eventi
  SSE sono redatti ma `GET /messages` restituisce il segreto. Contraddice
  `docs/03-security.md:15-16,216-218` ("le API key non devono mai raggiungere
  client/prompt/log"). Anche `verification.feedback` e le evidenze `command`
  possono contenere argomenti sensibili.
- **Prova:** catena di codice: `_tool_fs_read` non usa il Redactor →
  `_execute_tool_call` appende il risultato grezzo → `messages` finiscono in
  `_complete_with_failover` → il provider riceve il segreto; `finalize` e
  `_stream_delta` salvano il testo grezzo; `_message_view` lo restituisce.
- **Raccomandazione:** applicare il Redactor a ogni tool result prima di
  aggiungerlo ai messaggi e prima di persistere messaggi, delta, verifiche ed
  evidenze; oppure impedire a `fs.read` di leggere file di segreti (F-02) e
  redigere in uscita gli endpoint che restituiscono contenuti. Aggiungere test
  con un segreto registrato in un file letto dal tool.

### F-06 — Medio — Audit e payload delle approvazioni non passano dal Redactor

- **File:** `services/myagentd/myagentd/db/repositories.py:185-228`
  (`AuditRepository.append` salva `details` senza redazione, e l'hash copre il
  valore grezzo); `services/myagentd/myagentd/runtime/engine.py:204-224`
  (`self.audit` non redige), `:1373-1392` (`tool.executed.args_preview`), `:104-117`
  (`_tool_args_preview`), `:2185-2189` (approvazione con `args_canonical` ed
  `effect` grezzi); `services/myagentd/myagentd/runtime/service.py:798`
  (`run.plan.updated` con `note`), `:1013-1044` (`approval_view` restituisce
  argomenti/effetto/nota non redatti).
- **Impatto:** argomenti di tool R2+ (es. argv di `shell.exec` o path/URL di
  `http.fetch`), note di piano e note di decisione possono contenere segreti e
  vengono salvati nell'audit e restituiti da `/approvals`; la redazione è
  applicata agli eventi ma non a questi payload. Per `http.fetch` l'anteprima
  omette la query (bene) ma il payload completo dell'approvazione e `step.input`
  la conservano.
- **Prova:** ragionamento sul codice: nessun `redactor.redact*` in
  `AuditRepository.append` né in `approval_view`/creazione `Approval`; il Redactor
  è iniettato solo in engine/conversations/checkpoints e usato per eventi/preview.
- **Raccomandazione:** redigere `details` e i campi approvazione prima di
  salvarli (con hash calcolato sul valore redatto) o almeno filtrare i segreti
  registrati/pattern in un unico punto; non salvare `args_preview` completi in
  audit; aggiungere test di audit con segreto.

### F-07 — Medio — Cancel/pausa durante una chiamata LLM non viene rispettato: tool eseguiti e run marcato completed

- **File:** `services/myagentd/myagentd/runtime/engine.py:3043-3044` (controllo
  `cancelled`/`paused` solo all'inizio del ciclo), `:3053` (`_llm_call` può
  bloccarsi a lungo in `complete()`), `:3071-3105` (se non ci sono tool call il run
  prosegue e `run.status = "completed"` senza un nuovo refresh),
  `:3151` (`_advance_pending` invocato senza controllo di stato), `:1939-2180`
  (`_advance_pending` non verifica mai `run.status` e per R0/R1 decide `ALLOW` →
  esegue); percorso auto-prompt: `:2582`, `:2683-2696`.
- **Impatto:** se l'API imposta `cancelled` o `paused` mentre il worker è dentro
  la chiamata LLM (non-streaming, o dopo l'ultimo delta di uno stream), al ritorno
  il worker non se ne accorge: esegue le tool call R0/R1 appena proposte e, in
  assenza di tool call, sovrascrive lo stato con `completed` (e finalizza il
  messaggio). Lo stop/pausa dell'utente non ferma gli effetti collaterali; run
  cancellato risulta completato.
- **Prova:** ragionamento sul codice; il percorso streaming controlla lo stato a
  ogni delta (`engine.py:679-681`), ma non c'è un controllo equivalente dopo il
  ritorno della chiamata né in `_advance_pending`. Il test di cancel esistente
  copre lo stream, non la finestra post-LLM.
- **Raccomandazione:** `session.refresh(run)` + controllo di stato subito dopo
  ogni chiamata LLM (stream e non) e all'inizio di `_advance_pending` e prima di
  ogni tool; se `cancelled`/`paused` terminare senza eseguire; impostare
  `completed` solo se lo stato è ancora `running`; test con fake adapter bloccante
  e cancel/pause concorrenti.

### F-08 — Medio — Esclusione dei segreti dai checkpoint incompleta; con root ampia lo store copia segreti in chiaro

- **File:** `services/myagentd/myagentd/checkpoints/store.py:29-45`
  (`DEFAULT_EXCLUDED_PATTERNS` solo `.env`, `.env.*`, `*.pem`, `*.key`; dirs solo
  VCS/dipendenze), `:92-161` (scansione), `:74-89` (lettura file);
  `services/myagentd/myagentd/checkpoints/service.py:56` (store sotto
  `data_dir/workspace_checkpoints`), `:232-255` (manifest e blob).
- **Impatto:** file sensibili comuni non esclusi (`.ssh/id_rsa`,
  `id_ed25519`, `.npmrc`, `.netrc`, `credentials.json`, `.gitconfig`,
  `*.p12`/`*.pfx`, `.git-credentials`, file di vault/DB se la root è `/` o
  `$HOME`) vengono copiati nello store ombra, non cifrato (solo permessi
  0600/0700, come dichiarato) e il manifest ne espone i percorsi. Con F-01 la
  root ampia rende il problema concreto su tutta la home. `rewind` può
  riscriverli.
- **Prova:** test esistente `tests/test_checkpoints.py:398-432` verifica solo
  `.env`/`.pem`/`.git`; nessun test per chiavi SSH/credenziali. Il codice esclude
  per basename con `fnmatch`.
- **Raccomandazione:** ampliare le esclusioni (dotfile di credenziali, `id_*`,
  `*.p12`, `*.pfx`, `credentials*`, `*.token`, `.netrc`, `.npmrc`,
  `.git-credentials`), escludere sempre `data_dir`/DB/vault, richiedere opt-in per
  root fuori da un repository; valutare cifratura dello store; test con chiavi
  finte.

### F-09 — Basso — Rewind: TOCTOU su symlink e nessun blocco di altri run attivi nello stesso progetto

- **File:** `services/myagentd/myagentd/checkpoints/store.py:164-187`
  (`safe_restore_path` controlla i componenti), `services/myagentd/myagentd/checkpoints/service.py:582-603`
  (dopo il controllo: `mkdir(parents=True)`, `mkstemp`, `os.replace`);
  `:448-454` (verifica solo lo stato del run target, non di altri run del
  progetto).
- **Impatto:** un processo/run concorrente può sostituire una directory padre con
  un symlink tra la validazione e `os.replace`, scrivendo fuori dalla root; il
  rewind di un run terminale è consentito mentre un altro run sta modificando lo
  stesso progetto, con race sui file e sui checkpoint. Richiede concorrenza
  locale/altro run, quindi severità limitata.
- **Prova:** ragionamento sul codice; `safe_restore_path` usa
  `Path.is_symlink`/`resolve` in modo non atomico rispetto alla scrittura
  successiva.
- **Raccomandazione:** usare `openat2`/`O_NOFOLLOW` con directory fd e
  validazione al momento della sostituzione, oppure un lock di progetto; rifiutare
  il rewind se esiste un run attivo nello stesso progetto; test con symlink creato
  tra check e restore.

### F-10 — Basso — Rate limit auth/pairing collassano su un unico bucket dietro reverse proxy

- **File:** `services/myagentd/myagentd/api/deps.py:23-29` (`client_key` =
  `request.client.host`), `services/myagentd/myagentd/api/serve.py:39`
  (`proxy_headers=False`), `services/myagentd/myagentd/auth/service.py:563,755,946`
  (refresh/complete/claim usano `client_key`), `services/myagentd/myagentd/auth/rate_limit.py:37-66`
  (finestra in memoria, per bucket/key); il percorso raccomandato
  (`docs/03-security.md:144-165`) è Tailscale Serve/reverse proxy su loopback.
- **Impatto:** con il proxy raccomandato tutte le richieste remote arrivano da
  `127.0.0.1`: il bucket `auth` (60/min, usato da refresh/complete/claim/bootstrap)
  diventa condiviso tra tutti i dispositivi. Un client può esaurire il bucket e
  causare 429 a refresh/claim/pairing altrui; non c'è rate limit per
  dispositivo/IP reale. Il limiter è in memoria e si azzera al riavvio
  (dichiarato).
- **Prova:** ragionamento sul codice; `client_key` non considera header di proxy
  (coerente con `proxy_headers=False`), quindi il peer resta loopback.
- **Raccomandazione:** chiave rate limit per dispositivo autenticato/token quando
  disponibile, e IP reale solo da proxy fidato configurato; bucket separati per
  endpoint; limite/audit persistente per pairing falliti; test dietro proxy.

### F-11 — Basso — Gli scope `read`/`write`/`approve` non sono applicati: ogni dispositivo operatore può scrivere, approvare e fare rewind

- **File:** `services/myagentd/myagentd/auth/tokens.py:11-13` (scope definiti e
  assegnati), `services/myagentd/myagentd/auth/service.py:842,905` (ogni pairing
  riceve `read,write,approve`), `services/myagentd/myagentd/api/deps.py:63-80`
  (solo `admin` viene controllato), es. `services/myagentd/myagentd/api/routers/runs.py:163-189,349-368`
  e `chat.py:80-104` usano solo `require_auth`.
- **Impatto:** il modello di capability per dispositivo non è applicato; oggi
  tutti i dispositivi operatore hanno già i tre scope, quindi non c'è escalation
  oltre il dispositivo autorizzato, ma un futuro token "read-only"/API con scope
  limitati potrebbe scrivere/approvare/fare rewind. Il contratto parla di scope
  espliciti e capacità limitate dal pairing (`docs/03-security.md:92-103`).
- **Prova:** ricerca: `has_scope` compare solo in `deps.py:75` (`admin`);
  nessun controllo di `read`/`write`/`approve` nelle route.
- **Raccomandazione:** dipendenze per scope (`require_scope("write")`,
  `require_scope("approve")`) su mutazioni/decisioni/input/plan/rewind e
  `read` sulle GET; assegnare scope limitati al pairing quando previsto; test di
  autorizzazione.

### F-12 — Basso — Limiti di risorse e timeout non complessivi (DoS autenticato)

- **File:** `services/myagentd/myagentd/api/schemas.py:191-203` (`input:
  dict[str, Any]` senza limite), `services/myagentd/myagentd/runtime/service.py:354-360`
  (`input.task` senza lunghezza massima), `services/myagentd/myagentd/api/middleware.py:99-157`
  (nessun limite di body), `services/myagentd/myagentd/tools/registry.py:165-168`
  (`fs.read` legge l'intero file prima di troncare), `services/myagentd/myagentd/tools/http_fetch.py:72-100`
  (`httpx.Timeout` per operazione, nessuna deadline totale) e
  `services/myagentd/myagentd/core/netguard.py:195-197` (`getaddrinfo` senza
  timeout), `services/myagentd/myagentd/runtime/service.py:1065-1073`
  (`list_approvals` carica tutte le righe prima di paginare),
  `services/myagentd/myagentd/runtime/conversations.py:703-711`
  (`usage_summary` carica tutti gli eventi della finestra).
- **Impatto:** un client autenticato può inviare JSON enormi o `input.task` molto
  grandi (memoria/DB), far leggere a `fs.read` un file enorme, tenere occupato
  l'unico worker con un server HTTP a goccia lenta/DNS lento, o gonfiare
  approvazioni/usage. Non è remoto senza auth, ma è un DoS/costo evitabile.
- **Prova:** ragionamento sul codice; non esiste un middleware di body limit né un
  cap su `input`/`task`; `fs.read` non fa `stat` prima di `read_bytes`.
- **Raccomandazione:** middleware con limite di body, cap su `input`/`task` e
  campi dict, `stat` + lettura limitata in `fs.read`, deadline totale e timeout
  DNS per `http.fetch`, paginazione SQL con `limit` anche per approvals/usage,
  stream di aggregazione.

### F-13 — Basso — SSE senza rate limit; ticket in query string; cursore e `seq` globali

- **File:** `services/myagentd/myagentd/api/routers/chat.py:206-209` (creazione
  ticket senza rate limit), `:236-317` (nessun limite di stream concorrenti; ogni
  stream esegue `_fetch` ogni `event_poll_seconds`), `:243,250-256` (ticket in
  query `?ticket=`), `services/myagentd/myagentd/core/settings.py:110`
  (`event_poll_seconds=0.2`), `chat.py:267-269` (`MAX(seq)` globale, senza filtro
  workspace; `event_cursor_expired` basato su un contatore globale).
- **Impatto:** un dispositivo autenticato può aprire molti stream e caricare
  threadpool/DB; il ticket in URL può finire in log di proxy/storia (TTL 60 s,
  monouso, ma dà lettura eventi del workspace); in futuro multi-workspace il
  cursore/`seq` globale espone il conteggio eventi totali e applica la scadenza
  del cursore in modo errato. Il contratto prevede rate limit su SSE.
- **Prova:** ragionamento sul codice; nessun contatore di connessioni né rate
  limit in `stream_events`/`create_events_ticket`; `latest` è calcolato senza
  `workspace_id`.
- **Raccomandazione:** limite di stream per dispositivo/workspace e rate limit
  ticket; passare il ticket in header o scambiarlo; calcolare `latest`/cursore per
  workspace (o per filtro) e allineare il contratto.

### F-14 — Basso — Budget/usage: limiti solo tra una chiamata e l'altra; stream interrotti non contabilizzati; `max_tokens_per_step`/`max_concurrency` ignorati

- **File:** `services/myagentd/myagentd/runtime/engine.py:1161-1206`
  (`_guard_budget` prima delle chiamate), `:818-823` (`CompletionRequest` senza
  `max_tokens`), `:860-908` (percorso interrotto senza `_record_usage`),
  `:1012-1020` (`_record_usage` solo su successo), `services/myagentd/myagentd/runtime/service.py:54-63`
  (accetta `max_tokens_per_step` e `max_concurrency`), `docs/03-security.md:265-268`.
- **Impatto:** una singola risposta/stream può superare `max_tokens` o
  `max_cost_usd` (nessun cap inviato al provider e controllo solo a fine
  chiamata); annullare uno stream non registra usage/costo (il provider ha già
  fatturato) e consente di aggirare il budget ripetendo cancel/restart;
  `max_tokens_per_step`/`max_concurrency` sono accettati ma non applicati.
- **Prova:** ragionamento sul codice; il contratto dichiara "nessun UsageEvent per
  stream interrotti/falliti", ma la sicurezza economica dichiara il budget come
  controllo; la stima/previsione del pool (`estimate_cost`/`reserve_pending`) non
  copre i provider che non la espongono.
- **Raccomandazione:** inviare `max_tokens = residuo` (o cap per step) al
  provider, controllare usage/token a fine stream e abortire, registrare usage
  stimato sugli stream interrotti, rifiutare o implementare i budget key non
  supportati; test.

### F-15 — Basso — Autorizzazioni minori su pairing e messaggio di step-up fuorviante

- **File:** `services/myagentd/myagentd/api/routers/auth.py:114-130`
  (`cancel` accetta `optional_auth`), `services/myagentd/myagentd/auth/service.py:1038-1042`
  (qualsiasi sessione autenticata dello stesso workspace può annullare un pairing
  dato l'ID; il contratto `docs/api/contract.md:131` dice admin o richiedente);
  `auth/service.py:721-738` (`list_pairings` seleziona tutti i `PairingRequest`
  senza filtro workspace); `auth/service.py:528-533` (l'errore di freschezza
  suggerisce "Rinnova la sessione con POST /auth/refresh", ma `refresh` a
  `:601-603` eredita `authenticated_at` e non rinnova la freschezza; serve
  step-up).
- **Impatto:** un dispositivo operatore può cancellare un pairing in corso se ne
  conosce l'ID (interruzione/DoS del pairing; servirebbe admin o requester con
  code+nonce); `list_pairings` è un IDOR latente multi-workspace; l'hint errato
  fa fallire l'utente in un loop di 403.
- **Prova:** ragionamento sul codice; `cancel_pairing` non controlla `admin` né
  applica `_check_pairing_attempts`; `list_pairings` non ha
  `workspace_id == actor.workspace_id`; `assert_admin` rimanda al refresh mentre
  `refresh` conserva `authenticated_at`.
- **Raccomandazione:** consentire cancel solo ad admin o al richiedente con
  code+nonce; filtrare i pairing per workspace; correggere l'azione in
  `myagentd admin-token` + `POST /auth/step-up`; test.

### F-16 — Info — Discrepanze doc/comportamento (fail-closed) e rischi residui ammessi

- **File:** `services/myagentd/myagentd/core/netguard.py:125-139` (nessun IP
  letterale in allowlist) e `:187-193` (IP letterale sempre rifiutato senza
  allowlist): un URL `http://127.0.0.1/...` approvato manualmente non è eseguibile,
  contrariamente a `docs/api/contract.md:572-589` e `docs/03-security.md:358-367`
  ("loopback/privati ammessi ... se quell'URL è stato approvato manualmente").
  `netguard.py:56-122` (`validate_provider_base_url`) non risolve il DNS: un
  provider con `base_url` hostname che risolve a IP privato/metadata non viene
  rifiutato (configurazione solo admin, quindi rischio contenuto).
  `auth/service.py:338-355` (token di step-up monouso host-wide, consumabile da
  qualsiasi sessione admin valida).
- **Impatto:** nessuna vulnerabilità sfruttabile dai percorsi verificati;
  documentazione e comportamento differiscono (fail-closed); il rebinding DNS per
  `http.fetch` è un limite dichiarato (`docs/03-security.md:369-377`).
- **Raccomandazione:** allineare docs e codice (consentire IP approvati con hash
  esplicito e porta, o aggiornare il contratto); per i provider valutare la
  risoluzione/pinning o dichiarare il rischio; legare il token di step-up alla
  sessione se in futuro esistono più sessioni admin.

## Aree verificate senza finding

- **Sessioni/dispositivi:** token opachi ad alta entropia, solo hash SHA-256 a
  riposo; refresh monouso con rotazione e revoca persistita della famiglia al
  riuso (`auth/service.py:560-615`); revoca dispositivo che invalida tutte le
  sessioni (`:1146-1181`); protezione dell'ultimo admin attivo (`:1136-1162`);
  bootstrap solo loopback, solo senza dispositivi, segreto monouso 0600
  (`:235-258,378-441`); pairing con codice Argon2id, conferma admin di default,
  claim con code+nonce, niente token senza conferma (`:740-1020`); step-up
  monouso, TTL, audit, token non in argv (`:298-376`, `api/routers/auth.py:225-236`);
  access/refresh/complete/claim/refresh con rate limit (`:390,563,755,946`).
- **Listener/admin:** validazione loopback di `operator_host`/`admin_host` e
  porte distinte (`core/settings.py:72-77,188-217`); `proxy_headers=False`
  (`api/serve.py:39`); route admin (auth, provider, workflow) montate solo
  sull'app admin, 404 sull'operatore (`api/app.py:60-78`); `admin_router` usa
  `require_admin`/`require_admin_actor` (scope admin + freschezza, step-up non
  rinnova da solo).
- **Vault:** envelope AES-256-GCM, DEK casuale per segreto, AAD legata a
  workspace/provider/credenziale/versione, KEK da keyring o Argon2id; fail-closed
  se keyring assente/passphrase mancante; nessun endpoint che restituisce il
  segreto grezzo; metadati 0600 e scrittura atomica (`secrets/crypto.py:39-140`,
  `secrets/vault.py:124-470`, `api/routers/providers.py:212-380`).
- **Log/errori:** access log uvicorn disattivato (`api/serve.py:37`), middleware
  logga solo metodo/path (nessuna query/header) (`api/middleware.py:183-188`);
  formatter JSON/testo redigono messaggio, extra ed eccezioni
  (`core/logging.py:101-154`); Problem Details redatti e senza stack trace
  (`api/problem.py:62-103`); validazione Pydantic esposta solo con field/message
  (`api/problem.py:146-166`).
- **SSRF `http.fetch`:** GET/HEAD, nessun header/cookie/credenziale, `trust_env=False`,
  redirect non seguiti, limite di byte sul corpo decompresso, DNS con verifica di
  tutti gli indirizzi (`tools/http_fetch.py:45-131`, `core/netguard.py:159-217`).
  Test di validazione: `2130706433`, `0x7f000001`, `0177.0.0.1`, `127.1`,
  `[::ffff:127.0.0.1]`, `localhost`, `127.0.0.1`, `169.254.169.254`,
  `metadata.google.internal`, `user:pass@...`, porta 99999 → tutti rifiutati.
  Il rebinding tra `getaddrinfo` e connessione resta il limite dichiarato.
- **Policy/approvazioni:** hash SHA-256 su argomenti canonicalizzati
  (`policy/engine.py:56-65`); `decide_approval` verifica `expected_hash`, TTL e
  stato (`runtime/service.py:1099-1221`); la richiesta di approvazione e il
  `pending.current` vengono creati insieme e non esiste API per mutare il pending;
  l'esecuzione usa la call approvata (`engine.py:1970-1982`) — il binding
  all'hash regge. R0 sempre allow; R1 allow solo in Assistita/Autonoma; R2
  auto-allow solo in Autonoma con sandbox disponibile e `basename(argv[0])` in
  allowlist; R3 auto-allow solo in Assistita/Autonoma e host in allowlist;
  R4–R6 ask (`policy/engine.py:95-128`). Nessun modo per il modello di cambiare
  autonomia; `plan_review` non aggirabile via `/resume` (`runtime/service.py:695-726`).
  `ask`/`waiting_input` non concede permessi, risposta non in eventi/audit;
  subagenti esclusi da `ask` e `subagent` (`engine.py:1062-1071,2114-2160`).
- **Subagenti:** toolset R0-only, profondità 1, nessuna delega, max 3 per parent,
  budget residuo del parent e usage aggregated; niente contesto del parent;
  report `provenance=untrusted`; nessun contenuto task/report in audit/eventi
  (`engine.py:1062-1130,1600-1867`; `runtime/subagents.py`). Restano validi i
  vettori F-02/F-03/F-04 perché il subagente può usare gli stessi tool R0.
- **Sandbox:** `--unshare-all`, `--die-with-parent`, `--new-session`,
  `--clearenv`, PATH/HOME/LANG minimali, sistema in sola lettura, `/tmp` tmpfs,
  root rw, argv dopo `--`, niente shell; fail-closed se `bwrap` non è
  disponibile (R2 non auto-concesso) (`sandbox/bwrap.py:85-142`,
  `tools/registry.py:270-311`, `policy/engine.py:99-113`). Resta F-01 per root
  di sistema.
- **Checkpoint/rewind:** path traversal, `..`, assoluti, backslash, symlink e
  directory target rifiutati/saltati (`checkpoints/store.py:164-187`); file
  speciali/symlink non seguiti in scansione (`:92-161`); solo run terminali,
  `confirm=true` obbligatorio, `force` separato, conflitti 409 con elenco file,
  partial/failed non ripristinabili, retention/GC, nessun contenuto file via API,
  audit con soli ID/conteggi/percorsi relativi (`checkpoints/service.py:433-680`).
- **Streaming:** failover solo prima del primo delta di testo
  (`engine.py:915,940-964`), dopo errore terminale con parziale conservato; usage
  registrato una sola volta a successo; `message.delta` con commit per delta;
  cancel/pausa controllati a ogni delta (`:678-681`); Anthropic SSE reale, altri
  adapter fallback dichiarato (`providers/adapters.py`). Resta F-07 per la
  finestra post-risposta.
- **API/IDOR:** run/progetti/conversazioni/messaggi/approvazioni/checkpoint
  filtrano per workspace (`runtime/service.py:435-439,1046-1093`,
  `runtime/conversations.py:90-98,335-360`, `checkpoints/service.py:384-408`);
  cursor di paginazione validato, `limit` con cap 200; `extra="forbid"` sugli
  schemi; FTS sanificato (`core/fts.py:54-77`); errori Problem Details senza
  dettagli interni. Unica eccezione: `list_pairings` (F-15).
- **Workflow (WIP/committed):** CRUD e validazione solo sul listener admin
  (`api/app.py:75-78`, `api/routers/workflows.py`), YAML con `yaml.safe_load`,
  limiti 64 KB/100 nodi/300 archi, chiavi sconosciute rifiutate, DAG, nessuna
  esecuzione (`workflows/validation.py:102-372`). Nessun finding; N.B. PyYAML
  con alias può espandere oggetti: input admin, limite di dimensione presente.

## Limiti dell'audit

- Revisione statica read-only e test locali in tmp/fake; nessun exploit
  distruttivo, nessuna chiamata a provider reali, nessun accesso ad apicluster o
  segreti reali. Le catene F-05/F-07 non sono state eseguite end-to-end con un
  segreto reale o un adapter bloccante; sono dedotte dal flusso di codice.
- Non eseguiti: test di concorrenza su refresh/bootstrap, fuzzing di URL/YAML,
  scansione dipendenze/CVE, pen test, verifica dei client desktop/Android, plugin,
  MCP e hook (fuori ambito); `providers/adapters.py`, `pool/manager.py`,
  `runtime/autoprompt.py` e `runtime/engine.py` sono stati letti solo nelle parti
  rilevanti ai punti elencati, non riga per riga.
- Modello a workspace singolo: `list_pairings`, chiavi di idempotenza
  `(scope, key)` globali (`auth/idempotency.py`), `MAX(seq)` e conteggi globali
  non sono sfruttabili in v1 ma vanno corretti prima del multi-workspace.
- Rischi residui già dichiarati: rebinding DNS tra validazione e connessione,
  nessun pinning TLS, sandbox non VM, rate limiter in memoria, riuso refresh
  concorrente che può dare 500 invece di revoca, passphrase in ambiente,
  checkpoint/DB non cifrati, usage perso su stream interrotti. Non sono trattati
  come finding separati salvo dove indicano un controllo mancante.
- Non verificati in esecuzione reale: `bwrap` (namespace non disponibili in
  questo ambiente); `build_command(root=/)` è stato solo generato e ispezionato.
