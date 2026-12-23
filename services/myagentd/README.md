# myagentd — backend di mYagent

> **Stato: Fase 4–5 in corso (quinta fetta).** Implementati: settings, percorsi
> XDG, logging JSON redatto, Problem Details RFC 9457, schema SQLite/Alembic,
> vault envelope, i due listener con `/health`, `/status` e `/openapi.json`
> (che ora serve il **contratto versionato** `docs/api/openapi.yaml`), **auth
> B-04/B-13** con **step-up admin locale** (`myagentd admin-token` +
> `POST /auth/step-up`), **provider B-05**, **harness** (progetti, run durevoli,
> tool, policy, approvazioni hash-bound, loop agente con tool calling, Auto
> Prompting, budget, trace, worker) e **B-07**: conversazioni/messaggi chat e
> agent, ricerca FTS5, SSE `GET /events` con `id: <seq>`/`Last-Event-ID`/`after`,
> ticket monouso `POST /events/ticket`, `GET /usage/events|summary`.
> **B-06 fatto**: pool multi-chiave (priorità, round-robin, weighted, least-used,
> sticky), lease, cooldown/quarantena/circuit breaker, failover pre-stream tra
> credenziali/provider, quota group CRUD + reset, budget ledger (prenotazione
> stimata dove l'adapter sa stimarla).
> **Plan Review fatto**: con `input.plan_review=true` (solo `auto_prompt`, solo
> agent) il run si mette in pausa (`pause_reason=plan_review`) dopo il piano
> iniziale e prima di ogni task/tool; `POST /runs/{id}/plan/approve` e
> `PATCH /runs/{id}/plan` (If-Match su `plan_version`) gestiscono revisione e
> approvazione. I replan dei round successivi restano automatici.
> **Sandbox R2 (bubblewrap) + allowlist fatta**: `shell.exec` gira in
> bubblewrap quando disponibile (namespace isolati, niente rete, ambiente
> minimale, solo directory di sistema in sola lettura + root progetto in
> scrittura); in autonomia Autonoma R2 è `allow` **solo** con sandbox attiva e
> eseguibile in `MYAGENTD_SHELL_ALLOWLIST`, altrimenti `ask` (fail-safe); i
> comandi approvati girano comunque in sandbox se disponibile; step/audit
> riportano `sandboxed`.
> **Verifier con evidenze reali fatto**: al verifier di Auto Prompting vengono
> aggiunte evidenze raccolte dall'harness — `file` (diff tra snapshot iniziale
> e ultimo checkpoint del workspace: aggiunto/modificato/eliminato), `command`
> (`shell.exec` del round con esito exit 0/fallito) — più le evidenze
> `reviewer` del modello (sempre etichettate reviewer). `verified` richiede
> verdetto verified + almeno un'evidenza reale `passed=true` + almeno una
> reviewer `passed=true` e nessuna reale fallita; un comando fallito
> sovrascrive il verdetto del modello a `failed`; senza evidenze reali (es.
> solo R0, checkpoint disabilitati) non si dichiara mai `verified`.
> **Streaming token-per-token (CHAT-02 v1) fatto**: per conversazioni
> `mode="chat"` e `mode="agent"` senza `auto_prompt`, le chiamate LLM usano
> `adapter.stream()`; ogni delta di testo è un evento `message.delta`
> persistito e committato subito (visibile su `GET /events` durante il run) e il
> placeholder assistente viene aggiornato incrementalmente; tool call
> accumulati e eseguiti dopo la fine dello stream; fallback `complete()` per
> adapter senza streaming vero (tool call preservate); failover solo prima del
> primo delta; cancel/pausa fermano lo stream al boundary conservando il
> parziale. Fuori perimetro: run standalone `/runs`, subagenti, plan/verify e
> task loop Auto Prompting restano su `complete()`.
> **Ask user / waiting_input (A-12) fatto**: tool `ask` (R0) con domanda
> strutturata; il run passa in `waiting_input` con `Run.pending_input`
> (`input_id`, `step_id`, `prompt`, `created_at`, `expires_at`), eventi
> `input.requested`/`input.provided`, `POST /runs/{id}/input {input_id, text}`
> (Idempotency-Key opzionale) che lo rimette in coda e consegna la risposta al
> modello come tool result; `/resume` → 409 `input_required`, TTL
> `ask_ttl_seconds` (409 `input_expired`), ask escluso dai subagenti.
> **Subagenti isolati read-only v1 fatti**: tool `subagent` (solo run agent del
> parent) con profili `researcher`/`reviewer`/`explorer`, run figlio
> `kind="subagent"` con `parent_run_id`, contesto separato, solo tool R0,
> profondità 1, max 3 per parent, budget aggregato sul parent (iterazioni,
> tool call, token, costo), eventi/audit `subagent.started/finished`, contatore
> `subagent_calls`. Delega sincrona (niente background/parallelo/team).
> **Checkpoint del workspace e rewind (CKPT-01..03) fatti**: store ombra
> content-addressed (sha256, 0700/0600, fuori dal repo, mai commit Git), snapshot
> iniziale + dopo tool modificanti (`fs.write`/`fs.patch`/`shell.exec`),
> `GET /runs/{id}/checkpoints`, `GET /checkpoints/{id}`,
> `POST /runs/{id}/rewind` (esplicito, `confirm`, conflitto con modifiche
> esterne e `force`). Distinto dal checkpoint di run. Non è un backup e non
> annulla shell/rete/processi/DB/Git esterni. Nuovo tool `fs.patch` (R1).
> **Workflow definizioni (E-06 parte 1) fatte**: CRUD versionato delle
> definizioni YAML (`/workflows`, `/workflows/{id}`, `/workflows/{id}/validate`
> solo sul listener admin) con validazione schema/semantica, ETag forte
> `"<version>"`, If-Match su PATCH/DELETE, audit `workflow.*` senza contenuto
> YAML. **Il motore dei workflow non è ancora implementato**: nessuna
> esecuzione, run, schedulazione o evento `workflow.node.*`.
> **Agenti e team: definizioni (M-01 parte 1) fatte**: CRUD versionato di
> profili agente e team sul listener admin (`/agents*`, `/teams*`) con
> validazione (membri/coordinatore/limiti/budget/strategy), ETag forte,
> If-Match, audit `agent.*`/`team.*` senza contenuti e `409 agent_in_use` su
> DELETE di un agente referenziato da un team. **Nessun run team, task board,
> mailbox o spawn**: il runtime arriva in una fetta successiva.
> **Mancano**: streaming token-per-token
> del modello (oggi `message.delta` porta il testo finale completo), verifica
> automatica (`verification` resta `unverified`), memoria/RAG completa, runtime
> team, motore dei workflow (esecuzione), tool di rete, API token/push/logs,
/// PDF: placeholder

Modulo Python del backend descritto in [`docs/02-architecture.md`](../../docs/02-architecture.md) §4 e
[`docs/api/contract.md`](../../docs/api/contract.md). Il daemon è local-first: SQLite in WAL, segreti
cifrati nel vault, due listener separati (ADR-0012).

## Requisiti

- Python 3.12+ (verificato su 3.14.10)
- Rete disponibile al primo `pip install` (oppure usare un mirror/venv offline)

## Sviluppo rapido

```bash
cd services/myagentd
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
scripts/check.sh          # ruff + mypy + pytest
```

## Comandi

```bash
# avvio del daemon (listener operatore 127.0.0.1:8765, admin 127.0.0.1:8766)
.venv/bin/myagentd serve

# ciclo di vita (B-14): con systemd --user usa myagentd.service, altrimenti
# avvia/ferma un processo in background con pidfile e log in log_dir/daemon.log
.venv/bin/myagentd status [--json]
.venv/bin/myagentd start [--timeout 20]
.venv/bin/myagentd stop [--timeout 15]

# con passphrase del vault (headless, senza keyring):
MYAGENTD_VAULT_PASSPHRASE='una passphrase lunga' .venv/bin/myagentd serve --vault-mode passphrase

# segreto di bootstrap monouso del primo dispositivo (solo admin locale)
.venv/bin/myagentd bootstrap-token

# diagnostica senza segreti
.venv/bin/myagentd doctor
.venv/bin/myagentd version

# backup consistente (DB SQLite online + configurazione non segreta)
.venv/bin/myagentd backup --label prima-di-upgrade
# backup cifrato con segreti: la passphrase arriva da file 0600 o env, mai da argv
.venv/bin/myagentd backup --include-secrets --passphrase-file ~/.config/myagentd/backup.pass

# ripristino in una directory pulita (file .myagentbackup o backup_id)
.venv/bin/myagentd restore /tmp/backup.myagentbackup --target /tmp/ripristino
# ripristino in-place sul daemon fermo (sovrascrive col --force)
.venv/bin/myagentd restore backup_... --target ~/.local/share/myagentd --force
```

I backup vivono in `<data_dir>/backups/` (dir `0700`, file `0600`), sono
verificati con manifest/checksum e, se `include_secrets=true`, cifrati
AES-256-GCM con chiave derivata Argon2id; senza `--include-secrets` i segreti
(vault, server identity, `credential_secrets`) non sono mai inclusi. API admin:
`POST /backup`, `GET /backups`, `POST /backups/{id}/restore`, `GET
/restores/{id}`. Dettagli in `docs/api/contract.md` §8 (B-11), test in
`tests/test_backup.py`.

**Ciclo di vita e lock (B-14).** `serve` prende un lock esclusivo
(`flock(LOCK_EX)`) su `<data_dir>/myagentd.lock` (0600): una seconda istanza
sulla stessa data directory esce con codice `3` e un messaggio chiaro (SQLite
WAL ha un solo writer; il lock garantisce l'unico daemon). Il lock è tenuto dal
kernel e rilasciato alla terminazione. `status` (exit `0` se attivo, `4` se non
attivo) riporta backend (`systemd`/`process`), stato unità, salute
(`GET /api/v1/health`), lock e log, senza segreti; `MYAGENTD_CLI_BACKEND=process`
forza il fallback processo (container/test), `systemd` forza `systemctl --user`
con argomenti fissi. `start`/`stop` sono idempotenti (già attivo / già fermo).
`serve` accetta anche le opzioni di percorso/porta usate da `start`.

Al primo avvio, se non esistono dispositivi, il servizio scrive il segreto di
bootstrap in `$XDG_RUNTIME_DIR/myagentd/bootstrap.json` (0600, TTL 10 min); il
desktop locale lo legge (o l'admin usa `myagentd bootstrap-token`) e chiama
`POST /api/v1/auth/bootstrap` sul listener admin. Dopo il bootstrap il file
viene rimosso; un riavvio con dispositivi esistenti non ne crea altri.

Variabili più usate (prefisso `MYAGENTD_`): `OPERATOR_PORT`, `ADMIN_PORT`,
`DATA_DIR`, `LOG_LEVEL`, `LOG_JSON`, `VAULT_MODE`, `VAULT_PASSPHRASE`,
`TRUSTED_HOSTS` (JSON list), `CORS_ALLOW_ORIGINS` (JSON list), `DB_SYNCHRONOUS`.
Vedi [`myagentd/core/settings.py`](myagentd/core/settings.py) per l'elenco completo.

> La passphrase va preferita via file `--passphrase-file` (0600) o variabile
> d'ambiente; non è mai un argomento da riga di comando.

## Cosa fa la prima fetta

| Area | Stato | Modulo |
|---|---|---|
| Settings tipizzate, percorsi XDG 0700/0600 | fatto | `myagentd/core/settings.py`, `paths.py` |
| Logging JSON Lines redatto + trace_id | fatto | `myagentd/core/logging.py`, `redaction.py` |
| Problem Details RFC 9457 + `trace_id` | fatto | `myagentd/core/errors.py`, `api/problem.py` |
| Host/Origin allowlist, header sicurezza, CORS minimale | fatto | `myagentd/api/middleware.py` |
| Due listener (operatore/admin) + `/api/v1/health` | fatto | `myagentd/api/app.py`, `serve.py`, `health.py` |
| DB SQLite WAL + SQLAlchemy 2 + Alembic, schema iniziale | fatto | `myagentd/db/` |
| Vault: envelope AES-256-GCM, KEK keyring/passphrase Argon2id, rotazione | fatto | `myagentd/secrets/` |
| Auth B-04: bootstrap, pairing con conferma (start/complete/confirm/claim/cancel), refresh rotante con revoca famiglia su riuso, logout, `/auth/me`, dispositivi (lista/revoca) | fatto | `myagentd/auth/`, `api/routers/auth.py` |
| Step-up admin locale: `myagentd admin-token` (file runtime `admin-token.json` 0600, monouso, TTL 120s) + `POST /auth/step-up` (admin listener; 403 `reauth_token_invalid` uniforme) | fatto | `auth/service.py`, `cli/main.py`, `api/routers/auth.py` |
| B-07: conversazioni (`/conversations*`), messaggi (`/conversations/{id}/messages`, chat/agent, `client_message_id` + `Idempotency-Key`), FTS5, SSE `/events` + ticket, usage (`/usage/events|summary`) | fatto | `runtime/conversations.py`, `core/fts.py`, `api/routers/chat.py` |
| Auto Prompting v2: loop annidati round → task → tool, piano JSON strutturato, verifier `model_self_review`, replan, `max_loop_rounds`, eventi plan/loop/verification, checkpoint per round/task | fatto | `runtime/autoprompt.py`, `runtime/engine.py` |
| B-06: pool multi-chiave (strategie, lease, cooldown/circuit breaker, failover pre-stream), quota group CRUD+reset, budget ledger | fatto | `pool/manager.py`, `runtime/engine.py`, `providers/admin_service.py`, `api/routers/providers.py` |
| Plan Review: `input.plan_review`/`MessageCreateRequest.plan_review`, pausa `pause_reason=plan_review` prima dei task, `POST /runs/{id}/plan/approve`, `PATCH /runs/{id}/plan` (If-Match), eventi `plan.review.requested`/`plan.approved`, `plan.updated.reason=manual` | fatto | `runtime/engine.py`, `runtime/service.py`, `runtime/autoprompt.py`, `api/routers/runs.py` |
| Checkpoint del workspace e rewind (CKPT-01..03): modelo `WorkspaceCheckpoint` (migrazione `2c7664d42b7d`), store ombra sha256 0700/0600, cattura initial/after_tool, API lista/dettaglio/rewind con conferma+conflitto+force, retention+GC; tool `fs.patch` R1 | fatto | `checkpoints/`, `runtime/engine.py`, `api/routers/runs.py`, `tools/registry.py` |
| Subagenti isolati read-only v1: tool `subagent` (R0, profili), run figlio `kind="subagent"` sincrono con `parent_run_id`, contesto separato, toolset R0, budget aggregato sul parent, eventi `subagent.started/finished`, `RunCounters.subagent_calls` | fatto | `runtime/subagents.py`, `runtime/engine.py`, `tools/registry.py`, `runtime/service.py` |
| Ask user / waiting_input (A-12): tool `ask` (R0), `Run.pending_input` (migrazione `5dfc65f6b231`), stato `waiting_input`, `POST /runs/{id}/input`, eventi `input.requested/provided`, step `wait`, TTL `ask_ttl_seconds`, audit | fatto | `runtime/engine.py`, `runtime/service.py`, `api/routers/runs.py`, `tools/registry.py` |
| Streaming token-per-token (CHAT-02 v1): `adapter.stream()` per chat e agent da conversazione senza auto_prompt; delta `message.delta` reali committati per evento; tool call da `done`; fallback `complete()` con tool call; failover solo pre-delta; cancel/pausa con parziale; usage una volta | fatto | `providers/adapters.py`, `runtime/engine.py` |
| Verifier con evidenze reali: evidenze `file` (checkpoint diff), `command` (`shell.exec` del round), `reviewer`; regole deterministiche (`verified` richiede evidenza reale passed, comando fallito → failed); prompt arricchito; `file_changes` nei checkpoint | fatto | `runtime/autoprompt.py`, `runtime/engine.py`, `checkpoints/service.py` |
| Sandbox R2 (A-03): adapter bubblewrap (`--unshare-all`, no rete, env minimale, sistema ro + root rw), allowlist eseguibili, policy R2 autonoma allow solo con sandbox+allowlist (fail-safe ask), `sandboxed` in step/audit/metadata | fatto | `sandbox/bwrap.py`, `policy/engine.py`, `tools/registry.py`, `runtime/engine.py`, `core/container.py` |
| B-05: adapter canonici (`openai_chat`, `openai_responses`, `openai_compatible`, `anthropic_messages`, `gemini`, `ollama`, `lmstudio`, `fake`), error mapping, SSRF base; CRUD provider/credenziali (secret write-only nel vault, masked/fingerprint, ETag/If-Match, rotazione, kill switch); test/probe con consenso; catalogo modelli | fatto | `myagentd/providers/`, `api/routers/providers.py`, `core/netguard.py` |
| B-13 audience: route admin solo sul listener admin (404 sull'operatore); `/status`, `/openapi.json` autenticati | fatto | `api/app.py`, `api/deps.py`, `api/routers/system.py` |
| Rate limit auth/pairing in memoria + `Retry-After`/`X-RateLimit-*` | fatto (per-processo) | `auth/rate_limit.py` |
| Idempotenza pairing/refresh con risposta cifrata | fatto | `auth/idempotency.py`, `auth/identity.py` |
| API token (AUTH-08), push-subscription, quota group CRUD + pool B-06, chat/SSE B-07 | **da fare** | fasi successive |
| **Harness (A-01/A-02/A-04/A-05/A-06 parziali)**: progetti, run durevoli (step/eventi/checkpoint/budget), tool builtin (fs.list/fs.read/fs.write/shell.exec/git.status/git.diff), policy allow/ask/deny per clase di rischio e autonomia, approvazioni hash-bound con TTL, loop agente con tool calling, Auto Prompting (piano), cancel/pause/resume/retry, worker + recovery, trace, eventi persistiti | fatto (prima verticale) | `myagentd/tools/`, `policy/`, `runtime/`, `api/routers/runs.py` |
| Pool B-06 (round-robin/least-used/sticky, lease, quota group, ledger), chat+SSE B-07, verifica automatica, memoria/RAG, team, workflow, sandbox, tool rete, API token/push/logs | **da fare** | fasi successive |
| Agenti e team (M-01 parte 1): CRUD/validazione definizioni, ETag/If-Match, audit, migrazione `c8d2b3e4f5a6` | fatto | `myagentd/team/`, `api/routers/agents.py` |
| Runtime team (run, task board, mailbox, spawn, orchestrazione), motore workflow (E-06), API token/push/logs, memoria/RAG completa | **da fare** | fasi successive |

## B-07: conversazioni, messaggi, SSE, usage

- **Conversazioni**: `POST /conversations` (`project_id?`, `title?`, `default_model?`)
  → 201; `GET /conversations?q=&project_id=&limit=&after=` (ricerca FTS5 sui
  messaggi + titolo LIKE; cursore opaco su `last_message_at|created_at`),
  `GET/PATCH/DELETE /conversations/{id}` (soft delete, 204; 409 se esiste un run
  attivo). `project_id` deve esistere; `status` active|archived.
- **Turni**: `POST /conversations/{id}/messages` (`Idempotency-Key` obbligatoria;
  body `{client_message_id, content, mode, model?, autonomy?, ...}`) → 202
  `{run_id, user_message_id, assistant_message_id}`. Crea messaggio utente
  (`status=complete`), placeholder assistente (`status=pending`) e un `Run`
  (`kind=chat|agent`, `mode=chat|agent`, `conversation_id`) accodato al worker.
  `client_message_id` è un UUID ed è deduplicato per conversazione (retry senza
  nuova chiave → stesso turno); `mode=agent` richiede una conversazione con
  `project_id`; `attachments` e blocchi non-`text` → 400; `agent_id`/`team_id`/
  `workflow_id` → 400; `context_options` accettato e ignorato.
- **Esecuzione chat**: prompt di sistema dedicato senza tool; una chiamata LLM;
  al termine il placeholder diventa `content=[{"type":"text","text":...}]`,
  `status=complete`, `usage`, `model`, `completed_at`; evento `message.delta`
  con il testo finale (non token-per-token). Fallimenti → placeholder
  `status=failed` + `error`; annullamento → `status=cancelled`.
- **Eventi SSE**: `GET /events` (auth Bearer o `?ticket=` monouso da
  `POST /events/ticket`) con filtri `run_id`, `conversation_id`, `project_id`,
  `after` o header `Last-Event-ID` (seq intero; `after` vince). Frame:
  `id: <seq>`, `event: <type>`, `data: <EventEnvelope JSON>`; heartbeat come
  commento `: heartbeat` (default 15s); chiusura dopo `event_stream_max_seconds`
  (900s); cursore troppo vecchio (gap > `event_stream_max_gap`, default 5000)
  o > latest → 409 `event_cursor_expired`; 400 per cursore non intero/negativo.
  Ticket: TTL 60s, monouso, in memoria (perso al riavvio).
- **Usage**: `GET /usage/events` (ledger paginato, filtri `from`/`to`/
  `provider_id`/`credential_id`/`model`/`run_id`/`project_id`) e
  `GET /usage/summary` (`window`, `totals` con `measured`/`estimated`,
  `by_provider`/`by_model`/`by_credential`/`by_run`); default finestra 24h.
  `estimated` è sempre `true` (nessun adapter riporta un costo misurato: i
  prezzi sono stime); `measured.requests` è quindi 0 in questa fase; `outcome`
  sempre `success` (le chiamate fallite non scrivono UsageEvent), `latency_ms`
  null; la `conversation_id` dell'evento è derivata dal run.
- **Limiti**: niente streaming token-per-token, `compact`/`export`/`import`,
  `files`/allegati, `message.completed` (non previsto dal contratto).

## Step-up admin (ri-autenticazione locale)

`myagentd admin-token [--runtime-dir ...]` scrive `admin-token.json` (0600, TTL
`admin_reauth_ttl_seconds`=120s) e stampa il token; `POST /auth/step-up` sul
listener admin (sessione admin, anche non recente; `require_admin_actor`) con
body `{"reauth_token": "..."}`: token mancante/invalido/scaduto/riusato → 403
`reauth_token_invalid` con lo stesso messaggio (nessun oracolo); body mancante
→ 400 `validation_error`; token valido → aggiorna `authenticated_at` di tutta la
famiglia, invalida il token (monouso) e risponde
`{reauthenticated: true, authenticated_at, admin_recent_until}`. Il refresh da
solo NON rinnova la freschezza. Sul listener operatore la rotta non esiste (404).

## B-06: pool multi-chiave, quota group, lease e budget

- **Selezione** (`pool/manager.py`): provider abilitati in ordine di creazione
  (o `input.provider_id`); per ogni provider, credenziali con `enabled=true`,
  stato `active` (o `cooldown` con `cooldown_until` scaduto), non scadute
  (`expires_at`), modello ammesso (`models` vuoto/null = tutti), nessun lease
  attivo di un altro holder, limiti RPM/TPM della credenziale (finestra 60s su
  `usage_events`) e budget della credenziale (finestra `day`/`month`/`total`),
  limiti del quota group effettivo (RPM/TPM 60s, budget nella finestra del
  gruppo) con pending del ledger. Vince la priorità più bassa (numero minore);
  dentro la stessa priorità: `priority` (prima per creazione), `round_robin`,
  `weighted_round_robin` (smooth, weight ≥1; 0 trattato come 1), `least_used`
  (usi in memoria, tie per creazione), `sticky` (affinità
  conversazione+provider finché la credenziale è eleggibile; viene aggiornata
  anche quando resta un solo candidato). `model` = `input.model` →
  `provider.default_model` → primo modello fake (`fake-chat`); altrimenti
  `model_required`.
- **Lease**: acquisito dal pool alla selezione (`pool_lease_ttl_seconds`=60s,
  holder = run.id), rilasciato dopo la chiamata; un lease di altro holder
  esclude la credenziale; lease scaduti ignorati. `DELETE`/`rotate` di una
  credenziale con lease attivo → **409 `conflict`** (detail con "lease");
  `update`/`enable`/`disable` non bloccati.
- **Cooldown / quarantena / circuit breaker** (`record_failure`): `auth`/
  `quota`/`budget` → `state=quarantined` (nessun cooldown automatico);
  `rate_limit` → `state=cooldown` con `Retry-After` o
  `pool_rate_limit_cooldown_seconds` (30s); `server`/`timeout`/`network`/
  `unavailable` → `state=cooldown` con `Retry-After` o
  `pool_default_cooldown_seconds` (30s) e **circuit breaker**: dopo
  `pool_circuit_failures` (3) fallimenti consecutivi → cooldown di
  `pool_circuit_cooldown_seconds` (60s, campo `circuit_open` nell'audit);
  `invalid_request`/`unknown` → nessun cambio di stato, solo
  `last_error_class` (audit `credential.error`). `record_success` riporta
  `state=active` (se `enabled`), azzera `last_error_class`/`cooldown_until` e
  il contatore del circuit breaker. Audit: `credential.cooldown`,
  `credential.quarantined`, `credential.error`.
- **Failover pre-stream** (in `_complete_with_failover`): fino a
  `pool_max_attempts` (3) tentativi; ogni tentativo è uno step separato
  (`llm`/`plan`/`verify`) con `input.attempt`, `provider_id`, `credential_id`,
  `purpose`/`round` per Auto Prompting; su errore della chiave/provider si
  registra il fallimento, si rilascia il lease, si esclude la credenziale
  (`excluded`) e si richiama la selezione; `auth`/`quota`/`budget`/
  `rate_limit`/`server`/`timeout`/`network`/`unavailable` fanno failover;
  `invalid_request`/`unknown` **no** (errore del client/provider). Audit
  `run.failover` per ogni cambio; se non ci sono più credenziali eleggibili →
  `provider_error` con l'ultima `error_class`/`retryable`; se nessuna
  credenziale è eleggibile già al primo tentativo → `provider_unavailable`
  (senza step). Ogni tentativo incrementa `iteration` (conta su
  `max_iterations`). `model_required`/`vault_locked`/`credential_missing` →
  errori dedicati del run. Il modello/credenziale usato è salvato in
  `checkpoint.provider_id/credential_id/model` a ogni chiamata; sul resume la
  selezione è rifatta dal pool.
- **Budget ledger**: il pool espone prenotazioni in memoria
  (`reserve_pending`/`release_pending`, incluse nei controlli di budget di
  credenziale/gruppo); il motore prenota la stima di costo quando l'adapter
  espone `estimate_cost` (oggi il fake; gli adapter reali non stimano → 0) e la
  rilascia dopo la chiamata; la spesa effettiva resta su `usage_events`
  (contatori coerenti in sequenza: un solo worker per processo).
- **Quota group** (`/quota-groups`, solo listener admin, `require_admin`):
  `POST` (201 + ETag + Location; nome univoco → 409 `conflict`),
  `GET` lista (cursore opaco) e dettaglio (ETag), `PATCH` (If-Match
  obbligatorio → 412), `DELETE` (If-Match; 204; 409 se credenziali o provider
  sono collegati), `POST /{id}/reset` con body
  `{reason, reset_counters=true, clear_quarantine=true}` (reason obbligatorio;
  `reset_counters` imposta `reset_at=now` e i contatori considerano solo gli
  eventi successivi; `clear_quarantine` riporta `active`/`disabled` le
  credenziali del gruppo in `quarantined`/`cooldown`). Vista: `id, name,
  notes, rpm_limit, tpm_limit, budget {max_cost_usd, window}, window
  (minute|hour|day|month), reset_at, consumption {rpm_used, tpm_used, cost_usd,
  window_started_at, resets_at, estimated}, credential_ids (dirette + via
  provider), created_at, updated_at, etag`. `budget` è `null` se il gruppo non
  ha tetto di costo; `budget.window` è `day`/`month` se la finestra del gruppo
  è tale, altrimenti `total` (la finestra reale è `window`). Il reset aggiunge
  nel body un oggetto `reset {reason, reset_counters, clear_quarantine,
  cleared_credentials, reset_at}` e ETag aggiornato. Audit
  `quota_group.created/updated/deleted/reset`.
- **Setting** `MYAGENTD_POOL_*`: `pool_lease_ttl_seconds`, `pool_max_attempts`,
  `pool_circuit_failures`, `pool_circuit_cooldown_seconds`,
  `pool_rate_limit_cooldown_seconds`, `pool_default_cooldown_seconds`.

## Sandbox R2 e allowlist (A-03, docs/03-security.md §6)

- **Policy R2** (`policy/engine.py`): `manual`/`assisted` → `ask` sempre;
  `autonomous` → `allow` **solo** per `shell.exec` quando la sandbox è attiva
  (`sandbox_available`) e `basename(argv[0])` è in `MYAGENTD_SHELL_ALLOWLIST`;
  in ogni altro caso `ask` (fail-safe: niente auto-concessione senza sandbox o
  senza allowlist). R0/R1/R3–R6 invariate. Un comando approvato manualmente
  viene eseguito come prima, ma in sandbox se disponibile.
- **Adapter** (`myagentd/sandbox/bwrap.py`, `BubblewrapSandbox`): probe
  `bwrap --unshare-all --die-with-parent --ro-bind / / <true>` (timeout 5s) con
  cache; `available`/`reason` (`bwrap non installato`, `sandbox disabilitata`,
  `bwrap non utilizzabile …`, `probe fallita`). `build_command(argv, root)`:
  `--die-with-parent --unshare-all --new-session --clearenv`, `--ro-bind` per
  `/usr /bin /sbin /lib /lib32 /lib64 /libx32 /etc /opt` esistenti (sorgente
  `realpath`), `--proc /proc --dev /dev --tmpfs /tmp`, `--dir` per le directory
  antenate della root (dopo il tmpfs, così la bind ha il mountpoint),
  `--bind <root> <root>` in scrittura, `--chdir <root>`, env
  `PATH=/usr/local/bin:/usr/bin:/bin`, `HOME=<root>`, `LANG=C.UTF-8`, poi
  `-- <argv>`. Nessuna rete (`--unshare-all`), nessuna home utente né altri
  path del filesystem ospite.
- **Esecuzione** (`_tool_shell_exec`): se `ctx.sandbox.available` il comando
  viene avvolto da `build_command`; se la costruzione fallisce → errore tool
  fail-safe (nessuna esecuzione); `ToolResult.metadata.sandboxed` e step
  output/audit `tool.executed` riportano `sandboxed` (true/false). Timeout e
  exit code invariati. `container.sandbox` è l'adapter; `build_container(...,
  sandbox=...)` consente fake nei test.
- **Setting**: `MYAGENTD_SANDBOX_MODE` (`auto` default; `disabled` = mai
  sandbox → R2 in Autonoma resta `ask`), `MYAGENTD_SANDBOX_BWRAP_PATH`
  (`bwrap` default), `MYAGENTD_SHELL_ALLOWLIST` (nomi di eseguibili separati da
  virgola/spazio, match esatto sul basename di `argv[0]`; default vuoto = nessun
  auto-allow).
- **Limiti**: solo Linux/bubblewrap (niente adapter Windows/macOS); dentro la
  sandbox niente rete né loopback; i file di sistema sono in sola lettura e
  solo la root del progetto è scrivibile; `/tmp` è un tmpfs effimero; gli
  eseguibili fuori dalle directory di sistema (es. un venv in home) non sono
  visibili → il comando fallisce (fail-safe); niente GPU/dispositivi; la probe
  è fatta una volta e messa in cache; l'allowlist è un match esatto sul primo
  token (`argv[0]`), non un parser di comandi; l'approvazione manuale di R2
  esegue in sandbox se disponibile, altrimenti (sandbox assente/disabilitata)
  esegue senza sandbox perché l'utente ha approvato esplicitamente. Non è una
  garanzia VM né una difesa contro un kernel ostile.
- **Test**: `tests/test_sandbox.py` (6): matrice policy R2 (manuale/assistita
  sempre ask; autonoma allow solo sandbox+allowlist+shell.exec; fail-safe senza
  sandbox/allowlist/comando diverso); `build_command`/`available` di
  `BubblewrapSandbox` (disabilitata, binario assente, finto bwrap che esegue
  l'ultimo argomento, probe fallita, probe iniettata, flag/env/bind/--dir);
  sandbox reale se disponibile (scrive/legge nella root, non vede un file fuori
  root, HOME=root); e2e con fake sandbox (R2 autonoma consentita senza
  approvazione e comando passato dalla sandbox; `sandboxed` in step/audit);
  fail-safe con allowlist mancante / sandbox assente / disabilitata / manuale /
  assistita (chiede approvazione, il comando approvato gira sandboxed solo se
  disponibile); e2e con bwrap reale (comando fuori root fallisce dentro la
  sandbox, file dentro root scritto, nessuna approvazione in autonoma).

## Modalità di permesso (read-only, workspace-write, danger-full-access, auto-review) e Auto review

Le modalità di permesso legano **sandbox** e **approval policy** in un'unica
scelta per run (come i preset di DeepSeek Harness); `autonomy` resta il
percorso legacy e non viene modificata dal modello. Quattro modalità
selezionabili più `custom` derivato:

| id | etichetta | sandbox `shell.exec` | approval | R0 | R1 | R2 | R3 | R4 / R5 / R6 |
|---|---|---|---|---|---|---|---|---|
| `read-only` | Sola lettura | `bwrap` con root progetto e `/tmp` in **sola lettura** | `ask` | allow | deny | ask solo se sandbox disponibile, altrimenti deny | ask | deny / deny / deny |
| `workspace-write` (default) | Scrittura nel progetto | `bwrap` root progetto rw, rete off, se disponibile (altrimenti fallback attuale senza sandbox) | `ask` | allow | allow | ask | allow solo host in `http_allowlist`, altrimenti ask | ask / ask / ask |
| `danger-full-access` | Accesso completo | nessuna sandbox (host: env minimale, cwd root, timeout) | `never` | allow | allow | allow | allow senza allowlist (`http.fetch` mantiene l'anti-SSRF) | deny / deny / deny |
| `auto-review` | Revisione automatica | nessuna sandbox (full access) | `ask` | allow (nessuna review) | allow* | allow* | allow* | ask / ask / deny |
| `custom` (derivato) | Personalizzata | come oggi | `ask` | — | — | — | — | — |

\* In `auto-review` R1–R3 hanno decisione deterministica `allow`, ma prima
dell'esecuzione il revisore automatico valuta la tool call. `workspace-write`
ha esattamente la matrice `assisted` storica; `custom` è il percorso legacy
guidato da `autonomy` (`manual`/`autonomous`; `assisted` legacy equivale a
`workspace-write`). Invarianti in tutte le modalità: `fs.*` confinati alla
root, denylist file sensibili (`.env`, chiavi, `.git`, `.ssh`, …),
`http.fetch` GET/HEAD senza header/redirect e anti-SSRF, approvazione one-shot
legata all'hash SHA-256 degli argomenti (redatti).

- **Policy** (`policy/modes.py`, `PolicyEngine.decide(..., permission_mode=)`):
  con `permission_mode=None` o `custom` vale la tabella legacy su `autonomy`;
  con un id di modalità (alias `auto` → `auto-review`) vale la matrice della
  modalità. `read-only`: R2 `ask` solo se `sandbox_available` (fail-safe:
  senza sandbox R2 è `deny`). `danger-full-access`: R0–R3 `allow`, R4–R6
  `deny`; l'approval policy `never` trasforma un eventuale `ask` del decisore
  in deny deterministico (`policy_denied`, nessun `Approval`, audit
  `policy.denied` con `reason=approval_never`). `auto-review`: R4/R5 restano
  domande umane, R6 è `deny`.
- **Sandbox read-only** (`sandbox/bwrap.py`, `tools/registry.py`):
  `BubblewrapSandbox.build_command(argv, root, *, read_only=False)` con
  `read_only=True` usa `--ro-bind <root> <root>` (invece di `--bind`) e
  `--remount-ro /tmp` dopo `--tmpfs /tmp`; `ToolContext.sandbox_read_only`
  passa il flag a `shell.exec` (fail-safe se la sandbox non supporta
  `read_only`). In `danger-full-access` e `auto-review` il `ToolContext` ha
  `sandbox=None`: `shell.exec` gira sull'host con `_minimal_env`, cwd=root e
  timeout.
- **Auto review** (`runtime/autoreview.py` + `RunEngine._review_tool_call`):
  ogni tool call con effetti R1–R3 in `auto-review` passa dal revisore, che è
  il provider/credenziale/modello correnti del run (nessun override in questa
  fetta), con prompt di sistema fisso (`AUTO_REVIEW_SYSTEM_PROMPT`) e output
  JSON rigoroso: `{"risk":"low"|"medium"|"high","decision":"allow"|"deny","reason":"..."?}`.
  Ammessi solo `low+allow`, `medium+allow`, `medium/high+deny` (`reason`
  opzionale ≤ 500 caratteri); `low+deny`, `high+allow`, `reason` con `allow`,
  chiavi extra/duplicate, prosa o JSON malformato → output invalido. `high`
  (esfiltrazione di segreti/credenziali/dati privati) è sempre deny. Input
  minimo anti-injection: `input.task` e risposte esplicite a `ask` come
  `user-instruction`, istruzioni progetto (`AGENTS.md`/`CLAUDE.md`/
  `project.instructions`) come `constraint`, ultime ~10 tool call (nome +
  anteprima argomenti redatti, senza output) come `fact`, poi la chiamata
  pendente con argomenti canonici redatti/troncati (~8k). Esclusi: testo
  dell'assistente, output di tool, contenuti di file/web. L'output grezzo del
  revisore non viene persistito (solo l'oggetto parsato redatto nello step
  `review`); il motivo è visibile a utente/audit/approvazione ma **mai** nel
  tool result del modello principale.
- **Esiti della review**: `allow` → esegue subito (nessun evento utente, audit
  `auto_review.decided` con `outcome=allowed`). `deny` → `Approval` normale con
  `source="auto_review"`, `review={risk,decision,reason}` (reason redatto,
  max 500), `action`/`effect` includono il motivo; run `waiting_approval`;
  l'approvazione utente esegue l'azione senza una seconda review; rifiuto o
  scadenza come oggi (`paused`/`approval_rejected`/`approval_expired`).
  Errore/timeout del provider o output invalido → **fail-closed**: nessuna
  esecuzione, nessun `Approval`, tool result al modello
  `{"ok":false,"error":"auto_review_failed","output":""}` e il ciclo prosegue;
  eventi/audit `auto_review.failed` con `error_code` `invalid_output` o
  `provider_error`. Budget esaurito durante la review →
  `_RunFailure("budget_exhausted")` (controllo budget prima e dopo la review,
  usage/costo del revisore contati in `run.usage`, `max_tokens`/`max_cost_usd`
  rispettati) senza eseguire il tool. Cancel/pausa durante la review: dopo la
  risposta nessuna esecuzione e run nello stato deciso dall'API. La review non
  incrementa `iteration`; step `kind="review"`, contatore
  `counters.auto_reviews`.
- **Selezione/API** (`POST /api/v1/runs`): `permission_mode` è un campo
  top-level (`RunCreateRequest.permission_mode`, max 32); `input.permission_mode`
  è vietato con 400 `validation_error`. Alias `auto` → `auto-review`;
  `custom` e valori ignoti in richiesta → 400. Precedenza:
  1. nessun campo → modo da `MYAGENTD_PERMISSION_MODE` (default
     `workspace-write`) e `autonomy=assisted` (salvato in `runs.permission_mode`);
  2. solo `permission_mode` → policy guidata dal modo, `autonomy` derivata per
     compatibilità (`workspace-write`/`read-only`/`auto-review` → `assisted`,
     `danger-full-access` → `autonomous`);
  3. solo `autonomy` → percorso legacy invariato, `runs.permission_mode=NULL`
     (la view mostra `custom` per `manual`/`autonomous`, `workspace-write` per
     `assisted`);
  4. entrambi → 400 `validation_error`, salvo la coppia equivalente
     `permission_mode=workspace-write` + `autonomy=assisted`.
  `retry_run` copia `permission_mode` e `autonomy`; audit `run.created` e
  `run.started` includono `permission_mode` efficace. `GET /runs[/{id}]`
  espone `permission_mode` efficace e `counters.auto_reviews`; la view delle
  approvazioni espone `source` (`policy`/`auto_review`) e `review`
  (`{risk,decision,reason}` o `null`). Eventi: `auto_review.decided`
  (`tool_call_id`, `tool`, `risk`, `decision`, `outcome`, `reviewer_model`,
  `provider_id`, `args_hash`, `reason` redatto), `auto_review.failed`
  (`error_code`), `approval.requested` esteso con `source` e `review`; audit
  omonimi. `_build_system_prompt` aggiunge `Modalità di permesso:
  <etichetta> (<id>)` (e, per `auto-review`, la frase sulla revisione
  automatica) mantenendo `Autonomia`.
- **DB**: `runs.permission_mode` (Text nullable), `approvals.source` (Text
  non null, default `policy`), `approvals.review` (JSON nullable); migrazione
  additiva `d9e3f4a5b6c7_permission_modes.py`.
- **Env**: `MYAGENTD_PERMISSION_MODE` = `read-only|workspace-write|
  danger-full-access|auto-review` (alias `auto`; default `workspace-write`;
  valore ignoto/`custom` → errore di validazione all'avvio).
- **Subagenti**: non ereditano la modalità: restano `autonomy=manual`, soli
  tool R0, `permission_mode=NULL` (view `custom`), nessun revisore.
- **Limiti noti**: il revisore è lo stesso provider/modello del run (nessun
  modello separato né override `MYAGENTD_AUTO_REVIEW_*` in questa fetta) e
  resta un classificatore probabilistico; R0 è esente dalla review (risparmio
  token) e R4/R5 non sono mai auto-approvati dal revisore; nessun grant
  persistente né policy del revisore configurabile; in `read-only` anche
  `/tmp` è in sola lettura (niente file temporanei); in `workspace-write`, se
  bubblewrap non è disponibile, un comando R2 approvato esegue senza sandbox
  (fallback legacy, non fail-closed); niente `GET /permission-modes`,
  `PATCH`/comando `/permission` o default per progetto/conversazione.
- **Test**: `tests/test_permission_modes.py` (matrice R0–R6 × 4 modalità +
  legacy/custom, helper/alias, bwrap read-only reale e finto, read-only
  deny/sandbox/approvazione, workspace-write sandbox, danger-full-access senza
  sandbox/approvazioni e `never` deterministico, default da env, precedenza e
  conflitti 400, `input.permission_mode` 400, retry, subagenti legacy);
  `tests/test_auto_review.py` (parser severo, allow low/medium senza
  approvazione, deny → `waiting_approval` con source/reason e approve/rifiuto,
  output invalidi e errore provider fail-closed, R0 esente, R4/R5 umani e R6
  negato, usage/budget del revisore, cancel/pausa durante la review, input
  minimo redatto, motivo mai nel tool result).

## Verifier con evidenze reali (Auto Prompting)

Al verifier di Auto Prompting (`model_self_review`, chiamata LLM senza tool) il
runtime aggiunge **evidenze reali** raccolte dall'harness, distinte da quelle
dichiarate dal modello:

- **`file`** — diff tra il checkpoint `initial` e l'ultimo checkpoint `complete`
  del run (richiede checkpoint del workspace abilitati e `initial` completo):
  file `added`/`modified`/`deleted`, `reference` = path relativo, `summary`
  `File added: <path> (<n> byte, sha256 <12>…)` (o `File eliminato: …`),
  `passed=true`, `artifact_id=null`. Le modifiche sono cumulative sul run (non
  per round). Massimo 50 voci.
- **`command`** — step `shell.exec` eseguiti nel **round corrente** (dopo
  l'ultimo step `plan`/`verify`): `passed=true` se exit 0,
  `reference` = argv unito (≤200, dall'input step già redatto),
  `summary` `Comando riuscito (exit 0): …` oppure `Comando fallito: … — errore`.
  Massimo 50 voci. Solo `shell.exec`: non c'è (ancora) classificazione
  automatica `test`/`lint`/`schema`.
- **`reviewer`** — evidenze prodotte dal modello: vengono **sempre** normalizzate
  a `kind="reviewer"` (con `reference=null`, `artifact_id=null`), quindi il
  modello non può fingersi un'evidenza `file`/`command`.

`Run.verification.evidence` = evidenze reali (prima) + reviewer; `verifier`
resta `model_self_review`; `evidence_count` dell'evento
`verification.updated` conta tutte. Il prompt del verifier (system + user)
riceve `real_evidence` e la regola "le evidenze reali sono l'unica prova
oggettiva, non puoi modificarle; il tuo `verified` richiede almeno
un'evidenza reale passed=true e nessuna failed".

**Regole deterministiche** (`apply_evidence_rules`):
1. se esiste un'evidenza reale `passed=false` (comando fallito) → `status =
   failed` anche se il modello dice `verified`; `summary` `Evidenza reale
   fallita: …`; `feedback` = feedback del modello o "Correggere le evidenze reali
   fallite e rieseguire la verifica.";
2. `verified` richiede: verdetto del verifier `verified`, ≥1 evidenza reviewer
   `passed=true`, ≥1 evidenza reale `passed=true` e nessuna reale fallita;
   altrimenti → `unverified` con nota `nessuna evidenza reale passed=true (solo
   reviewer): non verificato` (o `nessuna evidenza reviewer passed=true`);
3. verdetto `failed` del modello resta `failed`; parse fallito/evidenze vuote
   restano `unverified` (regole già esistenti);
4. piano fallback → mai `verified` (nota "piano fallback: verifica non
   affidabile"); piano `manual` è valido;
5. se il verifier fallisce (errore provider) le evidenze reali raccolte restano
   attaccate e le regole si applicano comunque (es. comando fallito → failed).

`build_final_text` riporta `Evidenze: p/t passed (verifier: model_self_review;
reali: r/n).`; il verifier è sempre una self-review del modello (non una
verifica indipendente).

**Limiti**: le evidenze reali valgono solo per il verifier di Auto Prompting
(per i run non-auto `verification` resta `unverified`); niente classificazione
`test`/`lint`/`schema` dei comandi (tutti `command`); niente evidenze
`artifact`/`source`; il verifier non esegue tool; con checkpoint disabilitati o
`initial` non completo non ci sono evidenze `file` → `verified` impossibile
(resta `unverified`, onesto); un run che fa solo tool R0 (nessuna modifica né
comando) non può risultare `verified`. **Test**: `tests/test_verification_evidence.py`
(6: R0-only → unverified vs fs.write → verified con evidenza file; checkpoint
disabilitati senza evidenza file; comando exit 0 → verified e comando fallito
che sovrascrive il `verified` del modello a `failed`; comando scoped per round e
file cumulativi con replan; unità su `apply_evidence_rules`/`parse_verification`
reviewer-forzato; prompt con `real_evidence` e `build_final_text`).

## Streaming token-per-token (CHAT-02 v1)

- **Percorsi coperti**: solo conversazioni (`conversation_id` presente, non
  subagenti) con `mode="chat"` oppure `mode="agent"` **senza** `auto_prompt`
  (loop tool singolo): le chiamate LLM usano `adapter.stream()`. Restano su
  `complete()`: run standalone `POST /runs`, subagenti, `plan`/`verify` e task
  loop di Auto Prompting; per le conversazioni Auto Prompting il `message.delta`
  finale unico resta come prima, per run standalone/subagenti non viene emesso
  nessun `message.delta` (nessun `message_id` inventato).
- **Delta reali**: per ogni `text_delta` non vuoto del provider viene emesso
  l'evento `message.delta {message_id, delta, kind:"text"}` (envelope `run_id`,
  `seq` monotono) e la transazione viene committata **subito** (un commit per
  delta), quindi un client SSE connesso a `GET /events` vede i delta mentre il
  run è in corso (verificato con fake lento: delta osservati con run `running`).
  Il placeholder `assistant` della conversazione viene aggiornato
  incrementalmente con il testo accumulato della chiamata corrente (lo `status`
  resta `pending` durante lo stream; a fine stream `finalize` scrive il testo
  finale con `status=complete`; `failed`/`cancelled` conservano il parziale).
  Nessun delta vuoto.
- **Tool call**: il testo viene streammato e i tool call (da `done`) sono
  eseguiti dopo la fine dello stream come prima (`tool_call.start/end` di
  esecuzione; approvazioni invariate; una pausa per approvazione conserva il
  testo già streammato nel placeholder). Gli adapter con streaming vero (Fake,
  OpenAI Chat) emettono anche `tool_call_start/delta/end`, ma il motore **li
  ignora** (nessun evento ambiguo: i tool call definitivi arrivano in `done` e
  l'esecuzione emette i propri eventi con l'id del provider). `reasoning_delta`
  ignorato.
- **Interfaccia adapter**: il payload canonico di `done` è
  `{model, finish_reason, usage {tokens_in, tokens_out, tokens_cache}, cost_usd,
  tool_calls: [{id, name, arguments}]}`. Il fallback `ProviderAdapter.stream`
  (usato da Anthropic, Gemini, OpenAI Responses e altri senza streaming vero)
  chiama `complete()` ed emette un `text_delta` con il testo completo + `done`
  con tool call/usage/costo: nulla va perso (verificato su Anthropic mock con
  testo + tool_use). `FakeAdapter.stream` emette chunk da 8 caratteri
  (`stream_chunk_size`), `tool_call_start/delta/end` e `done`; opzioni di test
  `stream_delay_seconds`, `stream_error`/`stream_error_after_chunks` simulano
  stream lenti/errori a metà. `OpenAIChatAdapter.stream` supporta `tools`,
  invia `stream_options: {include_usage: true}` solo per `kind="openai_chat"`
  (compatibili/Ollama/LM Studio ereditano lo stream senza quel campo), accumula
  i delta `tool_calls` per `index` (id, name, arguments concatenati; parsing
  JSON a fine stream), legge usage dall'ultimo chunk; se il provider non
  riporta usage, il motore stima i token una volta (`len/4`, dichiarato).
- **Failover**: vale solo **prima del primo delta di testo** (errore su
  apertura/chiamata aiuto come oggi: `record_failure`, cooldown/quarantena,
  credenziale esclusa, tentativo successivo, audit `run.failover`). Dopo il
  primo delta un errore provider **non** fa failover silenzioso: run `failed`
  con `error.code="provider_error"`, `error_class`, messaggio
  `"… (stream interrotto: testo parziale conservato)"`; messaggio assistente
  `failed` con il testo parziale; step `failed` con `streamed=true`,
  `partial_text`/`output_preview`; audit `run.stream_interrupted`; nessun
  `run.completed`; la credenziale viene comunque segnata (`record_failure`).
- **Cancel/pausa**: lo stato del run è ricontrollato a ogni evento dello
  stream (dopo i commit dei delta). `cancel`/`pause` fermano lo stream al
  boundary successivo: step `failed` con `interrupted=true`, `reason`,
  `partial_text`; audit `run.stream_interrupted` (`reason`
  `cancelled`/`paused`, `text_chars`); il run resta nello stato deciso
  dall'API (`cancelled`/`paused`, niente `failed` forzato); il placeholder
  conserva il parziale (`cancelled` → `cancelled`, `paused` → resta `pending`).
  Al `/resume` la chiamata riparte da capo e sostituisce il parziale con il
  nuovo stream; il checkpoint non contiene la chiamata interrotta.
- **Usage/budget**: una chiamata LLM = una iterazione (i delta non contano);
  `UsageEvent`/`usage.updated` registrati **una sola volta** a fine stream
  (o nessuno se la chiamata fallisce/interrompe: limite dichiarato, come per le
  chiamate fallite non-stream); `iteration` +1 anche per tentativi falliti
  pre-delta e per chiamata interrotta (coerente col conteggio tentativi
  esistente). Nessun doppio conteggio: `run.usage` = somma delle chiamate
  completate; `usage.updated` una volta per chiamata; budget invariati.
- **Idempotenza**: invariata (`Idempotency-Key`/`client_message_id`): un replay
  del POST non duplica delta, messaggi o usage.
- **Limiti v1**: perimetro sopra (niente streaming per standalone, subagenti,
  Auto Prompting e plan/verify); adapter non-OpenAI senza streaming reale →
  un solo delta col testo completo; niente deltas di ragionamento; nessun usage
  per stream interrotti/falliti; un resume dopo pausa mid-stream ripete la
  chiamata (nessuna ripresa del parziale); i delta `tool_call_*` non sono
  mappati in SSE; il testo intermedio streammato prima di un tool call usa lo
  stesso `message_id` del placeholder e viene sostituito dal testo finale a
  `run.completed`/`finalize` (i client devono usare il messaggio finale come
  verità); nessun nuovo campo/status API (`Message.status` resta
  `pending`/`complete`/`failed`/`cancelled`); commit per delta = più transazioni.
- **Test**: `tests/test_streaming.py` (11): chat con 3 delta reali e messaggio
  finale + usage una volta + replay idempotente; agent da conversazione con
  tool call e delta; OpenAI Chat con MockTransport (testo + tool_calls
  accumulati + usage provider + esecuzione fs.read); fallback Anthropic con
  tool_use; eventi `tool_call_*` del fake; failover pre-delta su seconda
  credenziale; errore mid-stream senza failover con parziale conservato;
  cancel durante stream (parziale, nessun usage); pausa + resume (usage una
  volta, iterazioni 2); limiti Auto Prompting/standalone/subagente.

## Ask user e waiting_input (A-12)

- **Tool `ask`** (rischio `R0_read`: niente approvazione, niente snapshot
  workspace): disponibile solo nei run `agent` del parent (non chat, non
  subagenti: nel toolset del figlio `ask` è escluso come `subagent`). Args
  `{question: str 1–2000, options?: lista di 1–10 stringhe 1–200}` (le opzioni
  sono suggerimenti, incorporate nel `prompt` come `Opzioni: a; b`; la risposta
  resta testo libero). Argomenti invalidi → errore tool al modello, nessuna
  attesa e nessuno step `wait`.
- **Stato `waiting_input`**: quando il modello chiama `ask`, il run passa in
  `waiting_input` (nessun `pause_reason`); `run.pending_input` viene popolato
  con l'`InputRequest` (`input_id` `inp_…`, `step_id`, `prompt`, `created_at`,
  `expires_at` = `now + ask_ttl_seconds`); viene creato uno step `wait`
  (status `running`, `output` con input_id/prompt/options/created_at/expires_at
  e `output_preview`). Eventi: `tool_call.start` (tool_name `ask`,
  `risk_class=R0_read`, `step_id`), `input.requested {run_id, input_id,
  step_id, prompt, created_at, expires_at}`, `run.status` (`waiting_input`,
  previous `running`, reason `input_required`); audit `run.waiting_input`
  (`input_id`, `step_id`, `expires_at`). Il run è durevole: `pending_input` è
  una colonna JSON (`runs.pending_input`, migrazione `5dfc65f6b231`) e lo stato
  d'attesa è anche nel checkpoint (`pending` con la tool call `ask`).
- **`POST /api/v1/runs/{run_id}/input`** body `{input_id, text}` (text 1–8000,
  strip; vuoto/spazi → 400 `validation_error`), auth come pause/resume
  (`require_auth`), `Idempotency-Key` opzionale (scope `runs.input`; replay →
  stessa 202, body diverso → 409 `idempotency_conflict`). 202 → Run. Errori:
  404 run inesistente; **409 `run_not_waiting_input`** se il run non è
  `waiting_input`, se `input_id` non corrisponde o se la richiesta è già
  risolta; **409 `input_expired`** se `now >= expires_at` (audit
  `run.input.expired`; il run resta `waiting_input` e va annullato); 401 senza
  auth. All'accettazione: risposta salvata in `pending_input.answer` (`text`,
  `answered_at`, `answered_by`=device), step `wait` → `completed` (output con
  `answer` redatto ≤2000, `answered_at`, `answered_by`), eventi `input.provided
  {run_id, input_id, step_id, answered_at, answered_by}` (nessun testo della
  risposta) e `run.status` (`queued`, previous `waiting_input`, reason
  `input_provided`), audit `run.input.provided` (`input_id`, `step_id`,
  `input_chars`; nessun testo); il run torna `queued` e il worker riprende lo
  stesso checkpoint. Nel loop, la tool call `ask` riceve la risposta come tool
  result JSON `{ok: true, input_id, answer}` (incrementa `tool_calls_used`),
  emette `tool_call.end`/`tool.result` (`provenance="untrusted"`, summary
  `risposta utente ricevuta`, nessun testo), azzera `pending_input` e prosegue
  (modello successivo, task di Auto Prompting, conversazione).
- **Altri comandi**: `/resume` su `waiting_input` → 409 `input_required`
  (action indica `POST /runs/{id}/input`); `/pause` → 409 `invalid_state`;
  `/cancel` consentito → `cancelled`, `pending_input` azzerato, step `wait`
  `failed` con `error="cancelled"`; una risposta successiva → 409. `retry`
  invariato. In conversazione il placeholder assistente resta `pending` fino
  alla fine (come per approvazioni/pause) e `active_run_id` resta il run.
- **Limiti**: risposta testo libero (nessun JSON schema sulle opzioni); una
  sola richiesta pendente per run (l'agente può richiedere di nuovo dopo la
  risposta); TTL controllato al submit, **nessun timeout automatico** del run
  `waiting_input` (scaduta → l'utente annulla o rilancia); `input_id` non
  riutilizzabile dopo la risposta; dettagli della risposta visibili in
  `checkpoint.messages` (al modello) e redatti in step/audit; nessun rate limit
  dedicato su `/input` (429 non emesso oggi); `tool_calls_used` conta l'ask al
  momento della risposta, non quando la domanda è posta.
- **Eventi nuovi** (da aggiungere a enum/x-event-data del contratto):
  `input.requested`, `input.provided`. **Errore nuovo**: `input_expired` (409);
  `input_required` ora mappato a 409. **Audit nuovi**: `run.waiting_input`,
  `run.input.provided`, `run.input.expired`. **Setting**:
  `MYAGENTD_ASK_TTL_SECONDS` (default 600, 30–86400).

## Subagenti isolati read-only v1 (sincroni, profondità 1)

- **Tool `subagent`** (rischio `R0_read`, quindi senza approvazione e senza
  snapshot workspace): disponibile solo nei run `agent` **del parent** (non
  chat, non subagenti figli; il tool non è nel toolset del figlio). Args
  `{task: str 1–8000, profile?: "researcher"|"reviewer"|"explorer"}` (default
  `researcher`); nessun system prompt libero. `POST /runs` rifiuta ancora
  `kind="subagent"` (400).
- **Profili** (`runtime/subagents.py`): prompt di sistema dedicati; il contesto
  del figlio è costruito dall'harness = profilo + progetto/root + istruzioni
  progetto (`project.instructions`, `AGENTS.md`, `CLAUDE.md`) + regole
  read-only; il messaggio utente è solo il `task`. Il contesto del parent NON
  viene passato implicitamente.
- **Toolset del figlio**: solo tool con `risk_class=R0_read` tranne `subagent`
  (`fs.list`, `fs.read`, `git.status`, `git.diff`); nessun `fs.write`/
  `fs.patch`/`shell.exec`/`subagent`, nessuna approvazione (R0 è sempre allow),
  autonomia del figlio `manual` (non eredita quella del parent). Se il modello
  chiede un tool non disponibile → errore tool normale
  (`tool non disponibile in questo contesto: …`), nessuno step tool/effetto.
  Il figlio non genera checkpoint del workspace.
- **Run figlio**: creato inline dal parent con `kind="subagent"`,
  `parent_run_id`, stesso project/workspace, `mode="agent"`, autonomia
  `manual`, `input={"task","profile","subagent":true}`, budget derivato, traccia
  propria; visibile in `GET /runs` e `GET /runs/{id}` (con `parent_run_id`,
  step/usage/counter propri). Eseguito **sincrono** nello stesso worker; il
  parent resta in attesa; niente parziali/paralleli. Profondità massima 1
  (guardia nel tool + toolset); al massimo `subagent_max_per_run` (default 3)
  figli per parent → oltre, errore tool `limite subagenti raggiunto (N per run)`.
- **Target/provider**: il figlio eredita il target corrente del parent
  (`provider_id`/`credential_id`/`model` dal checkpoint del parent); se non più
  eleggibile (cooldown/quarantena/lease/disabled) ricade sulla selezione
  normale del pool. Lease acquisito/rilasciato per chiamata.
- **Budget aggregato** (parent = proprio + figli; niente bypass):
  `max_iterations` = iterazioni del parent + somma iterazioni dei figli;
  `max_tool_calls` = tool call del parent + somma tool call dei figli;
  `max_tokens`/`max_cost_usd` = usage del parent + somma usage dei figli;
  `max_seconds` sul tempo del parent. Il budget del figlio è derivato dal
  residuo del parent: `max_iterations=min(subagent_max_iterations=4, residuo)`,
  `max_seconds=max(1, residuo)`, `max_tool_calls=residuo`,
  `max_tokens`/`max_cost_usd=residuo` se il parent li imposta. Se il residuo è
  esaurito il figlio non viene avviato (errore tool
  `budget … esaurito: subagente non avviato`); se il figlio esaurisce il proprio
  cap → run figlio `budget_exhausted`, il parent riceve un risultato tool
  onesto `{ok:false, status:"budget_exhausted", …}` e prosegue/termina secondo
  il proprio budget. **Contabilità**: l'usage del figlio è registrato sul run
  figlio (step/`usage_events` con `run_id`=figlio); `run.usage` del parent resta
  il proprio; `/usage/summary` per run separa i due (nessun doppio conteggio);
  by_project/by_provider includono entrambi una volta. I `counters` del parent
  (`iterations`/`llm_calls`) restano i **suoi**; il consumo per il budget è
  quindi ≥ dei counter (dichiarato).
- **`RunCounters`**: aggiunto `subagent_calls` (numero di run figli del run; 0
  per i figli). Non cambia il significato di `iterations`/`llm_calls` del
  parent.
- **Cancel/pause**: il figlio controlla lo stato del parent (e il proprio) a
  ogni iterazione del loop (prima di ogni chiamata LLM): parent `paused` →
  figlio `cancelled` con `error.code="parent_paused"`; parent `cancelled` →
  `parent_cancelled`; evento `run.status` cancelled con reason, audit
  `run.cancelled`. Il parent riceve il risultato tool con `status="cancelled"` e
  poi il proprio loop osserva paused/cancelled e si ferma. La chiamata LLM in
  volo completa prima del boundary (limite v1 dichiarato); il figlio non viene
  ripreso automaticamente. Un figlio annullato/messo in pausa via API viene
  rispettato al boundary successivo (se in pausa resta visibile come paused).
- **Risultato al parent** (contenuto non fidato, `provenance="untrusted"`): JSON
  `{ok, child_run_id, status, summary, usage, counters, provenance, error?}`;
  `summary` = ultimo testo assistant del figlio (redatto, ≤2000 char).
  `tool.result` event con provenance untrusted; step tool del parent con
  `output.subagent=true`.
- **Eventi**: `subagent.started {parent_run_id, child_run_id, profile}` e
  `subagent.finished {parent_run_id, child_run_id, profile, status, iterations,
  tool_calls}` con envelope `run_id` = parent; il figlio ha i propri eventi
  (`run.status`, `usage.updated`, step, `run.completed`). **Audit**:
  `subagent.started`/`subagent.finished` (`target_type="subagent"`,
  `target_id=child_run_id`, details con parent/child/profile[/status/iterations/
  tool_calls]); nessun contenuto del figlio nei log/audit.
- **Setting**: `MYAGENTD_SUBAGENT_MAX_PER_RUN` (3), `MYAGENTD_SUBAGENT_MAX_ITERATIONS`
  (4). Fake (solo con `MYAGENTD_ENABLE_FAKE_PROVIDER=true`): opzioni
  `subagent_tool_plan` e `subagent_final_text` per il figlio (altrimenti usa
  `tool_plan`/`final_text`); il motore passa `options["subagent"]=true` nelle
  chiamate del figlio (gli adapter reali ignorano `options`).
- **Limiti v1**: sincrono, nessun background/parallelo/team, nessun contesto
  condiviso col parent, nessun override modello/profilo agent, nessuna
  approvazione/autonomia nel figlio, nessun checkpoint workspace per il figlio,
  niente ripresa del figlio se interrotto (rilanciare `subagent`).

## Checkpoint del workspace e rewind (CKPT-01..03)

Distinto dal **checkpoint di run** (resume/approvazioni/eventi): qui si salvano i
**file** del progetto per ripristinare lo stato di lavoro senza toccare la Git
history dell'utente. Non è un backup e non annulla effetti di shell, rete,
processi, database o Git esterni.

- **Modello**: `workspace_checkpoints` (`WorkspaceCheckpoint`: id `ckpt_…`,
  workspace/project/run, `step_id?`, `tool_call_id?`, `kind` `initial`|`after_tool`,
  `ordinal` per run, `status` `complete`|`partial`|`failed`, `manifest` JSON,
  `file_count`, `bytes`, `label?` (non esposto dalla API), `reason?`,
  `previous_checkpoint_id?`, `created_at`). Migrazione `2c7664d42b7d`.
- **Store ombra**: `data_dir/workspace_checkpoints/` (0700) con
  `objects/<2 hex>/<sha256>` (0600, dedup content-addressed) e
  `manifests/<checkpoint_id>.json` (0600, copia di riferimento; il manifest
  autorevole è in DB). Mai dentro la root del progetto, mai commit/stash git.
- **Cattura**: `initial` all'avvio del primo run `agent` con progetto (dopo
  `run.status` running, prima di LLM/tool; emette `checkpoint.created`); poi
  `after_tool` dopo ogni tool con `risk_class` diversa da `R0_read` (oggi
  `fs.write`, `fs.patch`, `shell.exec`) **anche se il tool fallisce**; i tool R0
  (`fs.read`, `fs.list`, `git.status`, `git.diff`) non generano snapshot. Se la
  cattura fallisce il run continua, ma viene registrato un checkpoint `failed`
  (`reason` `root_missing`/`snapshot_error`) + audit/evento: niente falso
  "rewind disponibile". I checkpoint parziali/falliti non sono ripristinabili.
- **Scope ed esclusioni**: root del progetto, path relativi. Sempre esclusi:
  `.git`, `.hg`, `.svn`, `node_modules`, `.venv`, `venv`, `__pycache__`,
  `.mypy_cache`, `.pytest_cache`, `.ruff_cache`, `dist`, `build`, `.env`,
  `.env.*`, `*.pem`, `*.key`, symlink, file speciali. Limiti:
  `workspace_checkpoints_max_file_bytes` (2 MiB; un file oltre soglia →
  checkpoint `partial` con `file_oversize_excluded`), `..._max_files` (5000 →
  `partial` `max_files_exceeded`), `..._max_total_bytes` (128 MiB → `partial`
  `max_total_bytes_exceeded`), file illeggibili → `partial` `unreadable_*`. Il
  dettaglio espone `files` (path, sha256, size, mode), `excluded_count`,
  `excluded_paths` (path esclusi con motivo), `omitted`, `reasons`.
- **API** (auth operatore, non admin-only; workspace-scoped):
  - `GET /api/v1/runs/{run_id}/checkpoints` → `{run_id, project_id, items:
    [meta…]}` ordinati per `ordinal`; meta: `id, run_id, project_id, kind,
    ordinal, step_id, tool_call_id, status, file_count, bytes, label, reason,
    previous_checkpoint_id, created_at`; 404 se run inesistente.
  - `GET /api/v1/checkpoints/{checkpoint_id}` → meta + `files`, `excluded_count`,
    `excluded_paths`, `omitted`, `reasons`; 404 se inesistente (nessun contenuto
    file restituito: solo metadati).
  - `POST /api/v1/runs/{run_id}/rewind` body `{checkpoint_id, confirm: true,
    force?: false}` (`StrictBool`: `confirm` mancante → 400 schema; `false` →
    400 `validation_error`; `force` non booleano → 400). Consentito solo su run
    **terminali** (`completed|failed|cancelled|budget_exhausted|interrupted`) →
    altrimenti 409 `invalid_state`; checkpoint di altro run/progetto → 404;
    checkpoint `partial`/`failed` → 409 `checkpoint_unavailable`.
    **Conflitto**: se lo stato attuale dei file differisce dall'ultimo
    checkpoint completo del run per file che il ripristino cambierebbe o
    eliminerebbe (modifiche esterne/non attribuibili) e `force` non è true →
    409 `checkpoint_conflict` con `conflicting_files` nella risposta (campo
    extra del Problem Details). Le modifiche *successive tracciate dai tool*
    sono annullate senza `force` (è lo scopo del rewind); un rewind no-op non dà
    conflitto. Con `force=true` procede e riporta i file in conflitto toccati in
    `overwritten_files`. Risposta 200: `{checkpoint_id, run_id, restored_files,
    deleted_files, skipped_files, overwritten_files, completed_at}`. Ripristino:
    scrittura atomica (tmp+replace), `mode` originale dove salvato, path safety
    (niente assoluti/`..`/escape, niente symlink o directory come target →
    `skipped_files`), elimina i file in scope non presenti nel target (creati
    dopo), ignora i file esclusi. Non cambia stato del run né conversazione e
    non crea nuovi checkpoint. Audit `checkpoint.restored` (anche `force` e
    liste path troncate a 100) / `checkpoint.restore_denied` (conflitto, con
    `conflicting_files`).
- **Eventi**: `checkpoint.created {checkpoint_id, run_id, kind, status,
  file_count, bytes}`; `checkpoint.restored {checkpoint_id, run_id,
  restored_count, deleted_count, skipped_count, overwritten_count}`. Nessun
  percorso/contenuto negli eventi; il logger `myagentd.checkpoints` emette solo
  id/conteggi/motivi (mai path o contenuti).
- **Retention**: `workspace_checkpoints_keep_per_run` (50): dopo ogni cattura i
  checkpoint più vecchi oltre il limite vengono rimossi (riga DB + manifest file)
  e i blob non più referenziati da nessun manifest vengono eliminati (GC). Lo
  snapshot `initial` non è protetto dalla retention.
- **Setting**: `MYAGENTD_WORKSPACE_CHECKPOINTS_ENABLED` (default true),
  `MYAGENTD_WORKSPACE_CHECKPOINTS_MAX_FILE_BYTES`, `..._MAX_FILES`,
  `..._MAX_TOTAL_BYTES`, `..._KEEP_PER_RUN`. Con `enabled=false` nessun
  checkpoint né store viene creato; lista vuota; rewind → 404.
- **Tool nuovo `fs.patch`** (R1): `{path, old, new, replace_all?}` sostituzione
  esatta su file esistente (errore se testo non trovato, più occorrenze senza
  `replace_all`, file non UTF-8); genera snapshot `after_tool` come `fs.write`.
- **Limiti**: nessun diff calcolato lato server (il client confronta `files`/
  sha); restore non ricrea directory vuote né file esclusi; symlink ignorati;
  non annulla effetti shell/rete/DB/Git; non è un backup; `label` non
  impostabile via API; il rewind non richiede Idempotency-Key (ripetuto su
  target già uguale allo stato attuale → 200 no-op).

## Plan Review (pianifica prima, esegui dopo approvazione)

- **Attivazione**: `input.plan_review=true` in un run `agent` con
  `input.auto_prompt=true` (via `POST /runs`) oppure
  `MessageCreateRequest.plan_review=true` in `mode="agent"` con
  `auto_prompt=true`. `plan_review=true` senza `auto_prompt` → **400
  `validation_error`**; in `mode="chat"` `plan_review=true` → 400. Il turno da
  conversazione propaga `input.plan_review`; per la chat il campo non viene
  passato al run.
- **Comportamento**: dopo il piano iniziale (round 1) e **prima di qualsiasi
  task/tool**, il run va in `paused` con `pause_reason="plan_review"`; emette
  `plan.updated` (initial), `loop.round.started`, `plan.review.requested
  {run_id, plan_version, task_count}` e `run.status` paused (reason
  `plan_review`); audit `run.paused` (details `reason=plan_review`,
  `plan_version`, `task_count`). Step eseguiti: solo `plan`; nessun
  `plan.task.started`, tool o usage di task. Checkpoint:
  `plan_review_required`, `plan_ready=false`, `phase="plan_review"`.
  `POST /runs/{id}/resume` su un run in review → **409 `invalid_state`** (serve
  approvare o annullare). `cancel` resta la via per rifiutare.
- **`POST /runs/{run_id}/plan/approve`** body `{plan_version: int ≥1, note?}`,
  auth come pause/resume (`require_auth`, scope write; non admin-only):
  richiede `paused` + `pause_reason=plan_review` → altrimenti **409
  `invalid_state`**; `plan_version` diversa da quella corrente → **409
  `plan_version_conflict`**; approva: `plan_ready=true`, `phase="task"`,
  pulisce `pause_reason`, emette `plan.approved {run_id, plan_version,
  approved_by}` (approved_by = `device_id` dell'attore) e `run.status`
  **`queued`** con reason `plan_approved`; il worker riparte dallo stesso
  task/round ed emette `run.status` running. Audit `run.plan.approved`
  (plan_version, note, approved_by). L'approvazione del piano **non** sostituisce
  le approvazioni dei tool: R2+/R1-manuale restano soggetti a policy.
  L'endpoint non è idempotente: una seconda chiamata dopo l'approvazione → 409
  `invalid_state`.
- **`PATCH /runs/{run_id}/plan`** body `RunPlanUpdate {plan, reason?}`,
  `If-Match` obbligatorio sulla `plan_version`: header mancante → **412
  `precondition_failed`**; header presente ma diverso dalla versione corrente →
  **409 `plan_version_conflict`**; formato accettato `"N"`, `N`, `W/"N"`, `*`.
  Consentito solo in stato `planning` (non prodotto oggi dal runtime) o
  `paused` + `pause_reason=plan_review`; altrimenti **409 `invalid_state`**.
  Validazione: schema Pydantic (1–20 task, `status` in
  pending|running|done|blocked|skipped|failed, acceptance/criteria/dipendenze
  liste di stringhe, risk_class ammesso) + normalizzazione (`id` unici → 400,
  `depends_on` verso task inesistenti o self → 400, titoli obbligatori, `summary`
  stringa o null). Sostituisce il piano, incrementa `plan_version` di 1,
  `plan_source="manual"` (la verifica non viene declassata), azzera
  `task_index`/`task_history`/`messages`, `plan_ready=false` (serve nuova
  approvazione), `phase="plan_review"`; non cambia lo stato del run. Emette
  `plan.updated {run_id, plan_version, reason:"manual", task_count, summary}`;
  audit `run.plan.updated` (plan_version, reason manual, note=body.reason,
  source manual). Dopo un PATCH l'approvazione deve usare la nuova versione.
- **Replan successivi**: solo il piano iniziale (round 1) richiede
  approvazione; i round di replan automatici di Auto Prompting non si fermano.
- **Eventi**: `plan.review.requested {run_id, plan_version, task_count}`,
  `plan.approved {run_id, plan_version, approved_by}`; `plan.updated.reason`
  include `manual`. Ordine tipico: `run.status` queued → `run.status` running →
  `usage.updated` → `plan.updated` → `loop.round.started` →
  `plan.review.requested` → `run.status` paused → (approve) `plan.approved` →
  `run.status` queued → `run.status` running → `plan.task.started` → …
- **Limiti**: il piano in review può essere incompleto (es. fallback senza
  acceptance/criteria): viene mostrato così com'è; un piano fallback resta
  declassato a `unverified` anche dopo l'approvazione. Nessun endpoint di
  reject dedicato (usare `/cancel`). `PATCH` non cambia lo stato; nessun
  `plan_review_every_round`. Un run paused per `plan_review` non è riprendibile
  con `/resume`; `retry` invariato.

## Auto Prompting v2 (loop annidati)

Attivato da `input.auto_prompt=true` in un run `agent`: via `POST /runs`
(`input.auto_prompt=true`) oppure da conversazione con
`POST /conversations/{id}/messages` in `mode="agent"` con `auto_prompt=true` e
`max_loop_rounds?` (in `mode="chat"` con `auto_prompt=true` o `max_loop_rounds`
valorizzato → **400 `validation_error`**, non ignorato; per i messaggi chat il
campo `auto_prompt` non viene passato nel run). Il turno da conversazione passa
`input.auto_prompt` e `budget.max_loop_rounds` al run creato; default invariato
(2 round con auto, 1 senza). Tre livelli:

1. **Round loop** (esterno): per `round = 1..max_loop_rounds` → plan (round 1) /
   refine-plan (round > 1, con feedback del verifier) → task loop → verifica →
   se non `verified` e restano round → replan; altrimenti finalizza.
2. **Task loop** (medio): per ogni task del piano, in ordine, il runtime genera
   un prompt interno **deterministico** (obiettivo, summary/assunzioni/criteri,
   task/descrizione/acceptance/dipendenze, risultati dei task precedenti,
   vincoli/budget, reminder di policy) e lo esegue con il tool loop. Il task
   termina con un assistant senza tool call.
3. **Tool loop** (interno): ciclo LLM + tool + approvazioni + checkpoint già
   esistente, con budget globale.

**Budget**: `Budget.max_loop_rounds` (int ≥ 1; default **2** con
`auto_prompt=true`, **1** altrimenti; hard cap `settings.max_loop_rounds_cap=5`,
valori oltre il cap vengono ridotti al cap). Tutte le chiamate LLM (plan, task,
verify) incrementano `max_iterations`; `max_tokens`/`max_cost_usd`/`max_tool_calls`
sono globali. Al limite: `budget_exhausted` (task corrente `blocked`,
`loop.round.finished` con `outcome="budget"`) oppure finalizzazione onesta; mai
loop oltre i limiti.

**`RunPlan`** (per run auto): `{summary, assumptions[], verification_criteria[],
tasks:[{id,title,description?,acceptance[]?,status,depends_on?,risk_class?}],
updated_at}`. Task: 1–20, id univoci (duplicati rinominati `-2`…), `depends_on`
filtrate agli id esistenti e mai self, `risk_class` solo valori `RiskClass`,
stato iniziale `pending`; stati `pending|running|done|blocked|skipped|failed`.
JSON del modello estratto robustamente (fence/preamble). Se non valido →
**fallback esplicito**: 1 task `Esegui l'obiettivo` con descrizione = obiettivo,
assunzioni che dichiarano il fallback; la verifica di un piano fallback non può
mai essere `verified` (declassata a `unverified` con nota).

**`verification`**: verifier separato `model_self_review` (stessa provider/modello,
chiamata LLM senza tool, kind step `verify`); output JSON
`{status:"verified"|"failed", summary, evidence:[{kind,summary,passed}], feedback?}`.
`verified` **solo** con ≥1 evidenza `passed=true` e `status="verified"`; parse
fallito, `status` non valido o evidenze vuote → `unverified`; `failed` se il
verifier lo dichiara. Se il verifier fallisce (errore provider) e restano round
→ il feedback apre il replan; se finiscono i round → run `completed` con
`verification` `failed`/`unverified` (mai spacciato per verificato).
Oggetto salvato: `{status, evidence[], verifier, checked_at, round, summary, feedback}`.

**`RunCounters`**: `iterations`, `steps`, `tool_calls`, `llm_calls` (llm+plan+verify),
`approvals_requested`, `approvals_pending`, `loop_rounds` (round avviati; 1 per
i run non-auto una volta avviati), `replans` (numero di refine-plan eseguiti),
`tasks_completed` (task `done` cumulativi).

**Eventi** (persistiti e visibili su `GET /events`): `plan.updated {run_id,
plan_version, reason:"initial"|"replan", task_count, summary?}`;
`loop.round.started {run_id, round, max_rounds}`; `plan.task.started {run_id,
round, task_id, title}`; `plan.task.finished {run_id, round, task_id, status,
summary?}`; `verification.updated {run_id, status, evidence_count, verifier,
round}`; `loop.round.finished {run_id, round, outcome:"verified"|"needs_work"|
"error"|"budget", plan_version}`; più gli eventi run/tool/approvazione esistenti.

**Checkpoint/resume**: il checkpoint salva `phase`, `round`, `task_index`, `plan`,
`plan_source`, `plan_version`, `task_history`, `tasks_completed`, `replans`,
`loop_rounds`, `messages` (del task corrente), `pending`; pausa/approvazione
R2 → resume riprende lo stesso task/round senza rieseguire task già `done`.
`plan.task.started` viene emesso una sola volta per task/round. `retry_of_run_id`
resta invariato (nuovo run da capo).

**Sicurezza**: piano, prompt interni e prompt del verifier sono contesto
interno, **non policy**: non concedono permessi, non aggirano approvazioni,
budget o provenienza untrusted; gli output dei tool restano non fidati; il
verifier non può eseguire tool (nessun tool nella chiamata).

**Limiti**: task eseguiti in sequenza nell'ordine del piano (niente parallelo);
`depends_on` è validata e mostrata ma non blocca l'ordine (esecuzione in ordine
di lista); `skipped` non è prodotto dal runtime; `run.mode="chat"` non supporta
`auto_prompt`; il testo finale è una sintesi deterministica (non una chiamata
LLM); nessuna persistenza dello storico completo dei task oltre
`task_history` (ultimi 20 nel prompt).

## Harness: come funziona la prima verticale

1. `POST /projects {name, root_path}` autorizza una root (directory assoluta
   esistente; `GET /projects`, `GET /projects/{id}`; PATCH/DELETE non ancora).
2. `POST /runs {kind:"agent", project_id, input:{task, model?, provider_id?,
   auto_prompt?}, autonomy?, budget?, idempotency?}` → `202`; il run è `queued`
   e il worker (thread in `myagentd serve`) lo esegue.
3. Prompt di sistema = istruzioni native del progetto + `AGENTS.md`/`CLAUDE.md`
   dalla root + elenco tool; messaggio utente = `input.task`.
4. Loop: chiamata LLM con i tool (JSON Schema) → se il modello chiede tool, la
   **policy** decide: `allow` → esegue e restituisce il risultato `role=tool`;
   `ask` → crea `ApprovalRequest` (hash `sha256:<hex>` degli argomenti
   canonicalizzati, TTL 600s) e il run va in `waiting_approval`; `deny` → errore
   `policy_denied` al modello. Dopo la decisione: `approve` → esegue l'azione
   approvata e prosegue; `deny`/`expired` → risultati d'errore per le chiamate
   pendenti, run in `paused` (`approval_rejected`/`approval_expired`). `/resume`
   riparte dal checkpoint: il modello riceve gli errori e può rielaborare.
5. `auto_prompt=true` → primo step `plan` con piano sintetico in `runs.plan`
   (`plan_version=1`), poi il loop.
6. Budget: `max_iterations`, `max_tool_calls`, `max_seconds`, `max_tokens`,
   `max_cost_usd` → `budget_exhausted` (retry = nuovo run con
   `retry_of_run_id`). `max_concurrency`/`max_tokens_per_step` accettati ma non
   ancora applicati.
7. Tool builtin: `fs.list`/`fs.read` (R0), `fs.write` (R1), `shell.exec` (R2,
   argv senza shell, cwd=root, env minimale, timeout, output troncato),
   `git.status`/`git.diff` (R0). Root confinata: path assoluti/`..`/symlink
   fuori root rifiutati. Output dei tool = contenuti non fidati
   (`provenance=untrusted`).
8. Policy per autonomia: R0 sempre allow; R1 allow in assisted/autonomous, ask
   in manual; R2/R3/R4/R5/R6 → **sempre ask** in questa fase (sandbox e
   allowlist non ancora attivi: R2 non è mai auto-concesso).
9. `GET /runs/{id}` (stato, piano, budget, usage, counters, steps, result,
   verification, error), `GET /runs/{id}/trace` (albero run → step/approval),
   `GET /approvals` + `POST /approvals/{id}/decision {decision, expected_hash,
   note?}` (hash errato → 409 `approval_hash_mismatch`; scaduta → 409
   `approval_expired` e run `paused`; decisione idempotente).
10. Eventi persistiti in `events`: `run.status`, `tool_call.start/end`,
    `tool.result`, `approval.requested/resolved`, `usage.updated`,
    `run.completed`, `run.error`. SSE `/events` non ancora esposto.

Limiti dichiarati della verticale: selettore provider/credenziale minimo (primo
provider abilitato per data di creazione, prima credenziale eleggibile per
priorità: attiva, non in cooldown/quarantena/scaduta; niente round-robin,
sticky, lease, quota group o ledger: B-06); esecuzione in un solo worker; i tool
non sono ancora in sandbox; niente verifica automatica; `verification` resta
`unverified`; `POST /runs/{id}/input`, `PATCH /runs/{id}/plan`, artifact, audit
del run ed export non ancora; `team`/`workflow`/chat da messaggio non ancora;
un run ripreso dopo crash/`interrupted` funziona via `/resume`; il worker
marca i run `running` trovati all'avvio come `interrupted`.

## Sicurezza di filesystem e root progetto (F-01..F-04, F-07, F-09)

- **Root di progetto**: `POST /api/v1/projects` e l'avvio di un run rifiutano
  `/`, le directory di primo livello di sistema (`/proc`, `/sys`, `/etc`,
  `/usr`, `/var`, `/home`, `/tmp`, ...), la home dell'utente e i suoi antenati,
  i file/inesistenti e i symlink verso quei luoghi. La root deve avere almeno
  due componenti ed essere una directory. Con `MYAGENTD_PROJECTS_BASE` (default
  nessuna) la root deve trovarsi strettamente dentro quella directory base;
  base inesistente/non directory ⇒ fail-closed.
- **Tool fs/git**: denylist per `.env*` (tranne `.env.example`), chiavi,
  certificati, credenziali, `.git/`, `.ssh/`, `.aws/`, `.gnupg/`; `AGENTS.md`
  e `CLAUDE.md` leggibili ma non scrivibili dall'agente. `git.status` e
  `git.diff` usano un ambiente ripulito e config blindata (niente
  `diff.external`, `core.fsmonitor`, hook, pager, alias o rete).
- **Redazione**: i tool result e i messaggi/verifiche/approvazioni scritti dal
  motore sono redatti prima di modello, API, eventi, audit e checkpoint
  (limiti noti in `docs/03-security.md`).
- **Cancel/pausa**: ricontrollo dello stato dopo ogni chiamata LLM e prima di
  ogni tool; niente tool né `completed` dopo un cancel concorrente.
- **Checkpoint**: escluse anche directory/chiavi/credenziali (`.ssh`, `.aws`,
  `.gnupg`, `id_rsa*`, `id_ed25519*`, `.netrc`, `credentials*`, `*.p12`,
  `*.pfx`, `*.kdbx`, `*.token`); rewind rifiutato se un altro run del progetto
  è attivo.
- **API**: limiti `MYAGENTD_MAX_BODY_BYTES` (default 1 MiB;
  `413 payload_too_large`), `MYAGENTD_EVENT_MAX_CONNECTIONS_PER_DEVICE`
  (default 4), `MYAGENTD_RATE_LIMIT_EVENT_TICKET_PER_MINUTE` (default 30);
  scope token `read < write < approve` applicati alle route operatore; refresh
  rate-limited per dispositivo e pairing per sessione.

## Workflow: definizioni e validazione (E-06 parte 1; motore non ancora)

- **Stato**: solo definizioni YAML versionate + validazione. Nessuna esecuzione:
  `POST /workflows/{id}/runs`, schedulazioni, eventi `workflow.node.*` e motore
  non sono implementati in questa fetta.
- **API (solo listener admin; 404 sull'operatore)**: `GET /workflows`
  (paginato, `limit`/`after` con cursore opaco), `POST /workflows` (201 + ETag
  forte `"<version>"` + Location; 400 `validation_error` con `errors[]` se YAML
  non valido; 409 `conflict` su nome duplicato), `GET /workflows/{id}` (ETag),
  `PATCH /workflows/{id}` (If-Match obbligatorio: 412 se manca o non
  corrisponde; rivalida YAML prima di salvare; incrementa `version`),
  `DELETE /workflows/{id}` (If-Match obbligatorio; 204), `POST
  /workflows/{id}/validate` (body opzionale `{yaml}`: valida la bozza se
  presente, altrimenti la definizione salvata; 200 sempre con
  `{valid, errors, warnings, checked_at}`, anche per bozze non valide). 404
  per id inesistente. La vista include `id, name, description, version, yaml,
  validation, created_at, updated_at, etag`.
- **Validazione** (`workflows/validation.py`): radice mappa YAML con chiavi
  `name`/`description`/`nodes`/`version`; nodi `start`, `end`, `agent`, `tool`,
  `approval`, `condition`; `team`/`parallel`/`loop`/`subworkflow` rifiutati
  con `unsupported_node_type`; tipo sconosciuto `unknown_node_type`; esattamente
  un `start` e almeno un `end`; DAG aciclico (Kahn); `id` univoci 1–64
  caratteri `[A-Za-z0-9_-]`; `next` obbligatorio sui nodi diversi da `end`,
  `on_true`/`on_false` obbligatori su `condition`; target esistenti, niente
  self-loop né archi duplicati; `end` senza `next`/branch; limiti 64 KiB YAML,
  100 nodi, 300 archi; warning `unreachable_node`/`unreachable_end` per nodi
  non raggiungibili dal `start`; `checked_at` ISO 8601 UTC nel report (anche
  salvato in `validation`).
- **Errori YAML su POST/PATCH**: 400 `validation_error` con `errors[]`
  (`field` = path JSON, `message`, `type` = codice) fino a 50 voci; il
  `validate` risponde 200 con `valid=false` e gli issue completi (`path`,
  `code`, `message`, `severity`, `line`/`column` per errori di parsing).
- **Audit**: `workflow.created/updated/deleted` con `{name, version}` /
  `{fields, version}`; mai contenuto YAML, solo nomi/versione/conteggi. La
  validazione di bozze non scrive audit né modifica la definizione.
- **Persistenza**: tabella `workflows` (migrazione `b7c1a2d3e4f5`, unique
  `workspace_id + name`, indice workspace); `version` parte da 1 e cresce a
  ogni PATCH; `validation` JSON con l'ultimo report.
- **Limiti/secche**: niente esecuzione/run/schedulazioni/import-export file
  (export = campo `yaml` della vista), niente storico versioni (solo versione
  corrente), niente 409 su DELETE per run/schedulazioni (non esistono ancora),
  niente idempotenza su POST (non gestita).
- **Test**: `tests/test_workflows.py` (17): unità su validazione (tipi, start/
  end, cicli, id, next/branch, YAML/limiti, warning) e API (CRUD, ETag/
  If-Match, 409, 400, validate bozza vs salvata, listener operatore 404/403,
  paginazione a cursore, audit senza contenuto YAML).

## Agenti e team: definizioni (M-01 parte 1; runtime non ancora)

- **Stato**: solo definizioni persistite, validate e versionate. Nessuna
  esecuzione: niente run team (`POST /runs` con `kind:"team"`), task board,
  mailbox, spawn, eventi `team.*` o orchestratore in questa fetta.
- **API (solo listener admin; 404 sull'operatore)**: `GET/POST /agents`,
  `GET/PATCH/DELETE /agents/{id}`, `GET/POST /teams`,
  `GET/PATCH/DELETE /teams/{id}`. Paginazione a cursore (`limit`/`after`),
  `201` + ETag forte `"<version>"` + `Location` su POST, `If-Match`
  obbligatorio su PATCH/DELETE (`412 precondition_failed` se manca o non
  corrisponde; weak `W/"…"` rifiutati), PATCH incrementa `version`, `404` per
  id inesistente o di altro workspace, `409 conflict` su nome duplicato nel
  workspace.
- **Modello DB** (migrazione `c8d2b3e4f5a6`, dopo `b7c1a2d3e4f5`; additiva):
  `agents` (id `agt_*`), `teams` (id `team_*`), `team_members`
  (PK `team_id+agent_id`, `role` libero, `ord`); unique
  `(workspace_id, name)` su agenti e team. `agents.provider_id` è FK a
  `providers` con `ON DELETE SET NULL` (l'eliminazione del provider azzera il
  riferimento); `team_members.agent_id` e `teams.coordinator_agent_id` sono FK
  ad `agents` con `ON DELETE RESTRICT`.
- **Campi**: agenti `{name, role, description?, instructions, model?,
  provider_id?, tools, permissions, budget, enabled}`; team `{name,
  description?, strategy, coordinator_agent_id?, members[{agent_id, role?}],
  limits, budget, enabled}`. Le viste aggiungono `id, version, created_at,
  updated_at, etag`; `tools` default `[]`, `permissions`/`budget`/`limits`
  default `{}`, `strategy` default `supervisor`, `enabled` default `true`.
- **Validazione** (`myagentd/team/validation.py`): nome 1–100 e unico per
  workspace (409); `strategy` solo tra i valori enum del contratto
  (`supervisor`, `pipeline`, `fan_out_fan_in`, `independent_review`,
  `consensus`); `members` almeno 1 (max 50), agenti esistenti nel workspace e
  abilitati, niente duplicati; `coordinator_agent_id` (se dato) deve essere tra
  i membri (`400 validation_error`, `type=coordinator_not_member`); in
  creazione, se omesso e c'è un solo membro con ruolo `coordinator`, viene
  scelto quello;
  `limits`: `max_agents` 1–100 e ≥ numero membri
  (`max_agents_below_members`), `max_concurrency` 1–16, `max_depth` **= 1** in
  v1 (`max_depth_not_supported`), `timeout_seconds` 1–86400, `max_tasks` 1–50,
  `max_messages` 1–500, `max_coordinator_turns` 1–50,
  `spawn_approval_threshold` 0–1000; `budget`: `max_iterations` 0–10000,
  `max_loop_rounds` 1–100, `max_seconds` 1–604800, `max_tokens` 0–1e12,
  `max_cost_usd` stringa decimale 0–1e9 (max 6 cifre decimali),
  `max_concurrency` 1–64, `max_tokens_per_step` 0–1e9, `max_tool_calls`
  0–1e6; `permissions`: `allowed_tools`/`denied_tools`/`egress_allowlist`
  (liste di stringhe, max 200/200/100), `max_risk_class` `R0..R6`,
  `can_delegate` bool; `provider_id` (se dato) deve esistere nel workspace
  (`provider_not_found`); `instructions` max 32000 caratteri. Ogni errore è in
  `errors[]` con `field`, `message`, `type` stabile (fino a 50 voci). Chiavi
  sconosciute rifiutate (`extra="forbid"`). **Niente segreti**: i valori
  stringa sono scansionati (Bearer/Basic, `sk-…`, chiavi private,
  `api_key=…`, credenziali in URL) e rifiutati con `secret_not_allowed`; i
  segreti restano nel vault dei provider.
- **PATCH parziale**: scalari e `tools`/`members` vengono sostituiti;
  `permissions`, `budget` e `limits` sono mappe aggiornate per chiave (una
  sottochiave `null` rimuove la chiave); `members` sostituisce l'intero elenco
  preservando l'ordine; body vuoto `400 validation_error`. La validazione
  avviene prima di ogni modifica: un errore non incrementa `version`.
- **DELETE (hard)**: nessun `deleted_at`; agenti e team vengono rimossi
  fisicamente. `DELETE /agents/{id}` risponde `409 agent_in_use` (con
  `teams: [{id, name}]` nel problem) se l'agente è membro o coordinatore di
  almeno un team; rimuoverlo dai team lo rende eliminabile. `DELETE /teams/{id}`
  elimina anche le righe `team_members` (nessun run attivo da bloccare in
  questa fetta). Quando ci saranno i run resteranno sulla versione usata: non
  c'è storico versioni, solo la versione corrente.
- **Audit**: `agent.created/updated/deleted` e `team.created/updated/deleted`
  con `{name, version}` / `{fields, version}`; mai istruzioni, descrizioni,
  tool, permessi, budget, id dei membri o segreti.
- **Limiti/secche**: niente runtime team (run, task, mailbox, spawn, SSE
  `team.*`, approvazioni figli), niente `Idempotency-Key` su POST (come i
  workflow), niente storico versioni, niente `POST /teams/{id}/validate`,
  `DELETE /teams/{id}` non controlla run attivi (non esistono ancora),
  `coordinator_agent_id` può restare `null` se non fornito e nessun membro ha
  ruolo `coordinator`.
- **Test**: `tests/test_agents_teams.py` (9): unità su validazione (campi,
  segreti, limiti, budget, coerenza) e API (CRUD agenti/team, ETag/If-Match,
  409 duplicati, 400 su membri/coordinatore/strategy/limiti/budget invalidi,
  `agent_in_use`, `ON DELETE SET NULL` del provider, paginazione a cursore,
  audit senza contenuti né segreti, listener operatore 404/403).
- **OpenAPI (`docs/api/openapi.yaml`, non modificato qui) — divergenze**:
  `TeamLimits` dichiara solo `max_agents`/`max_concurrency`/`max_depth`/
  `timeout_seconds` (additionalProperties implicito); l'implementazione
  accetta anche `max_tasks`/`max_messages`/`max_coordinator_turns`/
  `spawn_approval_threshold` (da `team-design.md` §1) e rifiuta chiavi
  sconosciute. `max_depth` ha `minimum: 0` nello schema ma in v1 è fissato a 1.
  `AgentPermissions`/`TeamLimits`/`Budget`/`TeamUpdate` ecc. non dichiarano
  `additionalProperties: false`, mentre le schede Pydantic usano
  `extra="forbid"`; i massimi di budget/limiti/campi non sono in OpenAPI
  (solo i minimi). `TeamCreate.members` non ha `minItems` (qui minimo 1, max
  50). `DELETE /agents/{id}` parla di `409 conflict`, qui il codice stabile è
  `agent_in_use`; `DELETE /teams/{id}` non ha ancora il 409 per run attivi.
  `Idempotency-Key` opzionale su POST è nello schema ma non implementato.
  `coordinator_agent_id` è descritto con default "ruolo coordinator tra i
  membri": qui la derivazione avviene solo se c'è un unico membro con quel
  ruolo, altrimenti resta `null`. `team-design.md` §5 nomina audit
  `agent_profile.created/...`, qui (come richiesto) sono `agent.created/...`.

## Scelte e scostamenti dal contratto

- **Conformità API (A1)**: `tests/test_openapi_conformance.py` è il gate
  automatico OpenAPI↔codice (route/audience/status + validazione JSON Schema
  delle risposte reali, replay e conflitti `Idempotency-Key`); dipendenza dev
  `jsonschema`. Scelte esplicite: `Run.plan_version=0` per i run senza piano
  (il primo piano è versione 1), `Verification.checked_at=null` se la verifica
  non è mai stata eseguita, `previous_status=null` solo nell'evento iniziale
  `run.status`, `EventEnvelope.project_id`/`step_id` presenti quando noti,
  `ETag` dei run = `"<plan_version>"`, `POST /providers/{id}/credentials`
  restituisce anche `Location`. `POST /events/ticket` è `201`, pause/resume/
  cancel sono `202`, `POST /runs` e `POST /approvals/{id}/decision` richiedono
  `Idempotency-Key`. `POST /models/refresh` è taggata `admin` (solo listener
  admin). `UsageSummary` include `series` giornaliera UTC, `requests` in ogni
  `UsageTotals`, `display_name`/`provider_name`; l'assistente persiste blocchi
  `tool_call`/`tool_result` (redatti) prima del testo finale. Limiti: `ask`/
  `subagent` restano in trace/eventi; `kind=team|workflow`, `attachments` e i
  campi `conversation_id`/`agent_id`/`team_id`/`workflow_id` su `POST /runs`
  sono ancora rifiutati con `400 validation_error`.
- **Listener**: entrambi su loopback per default; `operator_host`/`admin_host`
  non loopback vengono rifiutati dalla validazione (l'accesso remoto passa da
  Tailscale Serve / reverse proxy TLS davanti al listener operatore).
- **Health**: esposto su entrambi i listener (`GET /api/v1/health`), minimale e
  senza auth. `/status` e `/openapi.json` richiedono auth (contratto §2).
- **OpenAPI**: `GET /api/v1/openapi.json` autenticato e attivo di default
  (`openapi_enabled=true`); con `openapi_enabled=false` risponde 404. Lo schema
  è generato da FastAPI per l'app del listener corrente: i path includono il
  prefisso `/api/v1` e l'app admin elenca anche le route admin. Docs interattive
  (`/docs`, `/redoc`) disabilitate.
- **Route admin (B-13)**: `/auth/bootstrap`, `/auth/pairing/start`,
  `/auth/pairings` (GET), `/auth/pairings/{id}/confirm`, `/devices*` sono
  incluse solo nell'app admin: sul listener operatore rispondono `404 not_found`
  anche con un token admin valido. `complete`, `claim`, `cancel`, `refresh`,
  `me`, `logout` sono su entrambi i listener.
- **Bootstrap**: file `runtime_dir/bootstrap.json` 0600, TTL
  `bootstrap_ttl_seconds` (600s); solo peer loopback; solo se non esistono
  dispositivi (altrimenti `409 conflict`); il file è rimosso dopo il successo.
  Solo il dispositivo admin locale creato dal bootstrap ha scope
  `read, write, approve, admin`; i dispositivi in pairing hanno
  `read, write, approve`.
- **Sessione admin "recente"**: le azioni admin richiedono `admin` e
  `now - authenticated_at <= admin_recent_seconds` (1800s). `authenticated_at`
  è l'istante della **prima autenticazione interattiva** della famiglia
  (bootstrap, claim, `complete` senza conferma) ed è ereditato dalla rotazione
  del refresh: un refresh automatico **non** rinnova la freschezza. Se non è
  recente → `403 forbidden` con azione "rinnova..."; serve una nuova azione
  interattiva locale (nuovo bootstrap/pairing). `GET /auth/me` espone
  `session.interactive_recent` con la stessa semantica.
  *Nota aperta*: dopo `admin_recent_seconds` non esiste ancora un endpoint di
  ri-autenticazione locale per l'admin (bootstrap è one-shot); il lead valuterà
  un flusso di step-up/ri-auth locale.
- **Ultimo admin**: `DELETE /devices/{id}` (e alias `/revoke`) rifiuta con
  `409 conflict` la revoca dell'ultimo dispositivo admin attivo; un dispositivo
  non-admin o un admin quando ne esiste un altro resta revocabile. La CLI locale
  resta la via di recupero.
- **Pairing**: codice `XXXX-XXXX` (alfabeto senza ambiguità, 8 caratteri),
  normalizzato (maiuscolo, senza trattini) e salvato solo come hash Argon2id;
  `client_nonce` salvato come `sha256`. `complete` senza conferma →
  `pending_confirmation` e token null; `confirm` crea il dispositivo; `claim`
  emette i token solo dopo `confirmed`. `require_confirmation=false` (esplicito)
  fa emettere i token già in `complete`. Codice errato o pairing sconosciuto →
  `410 pairing_expired` (nessun oracolo); claim prima della conferma →
  `409 pairing_not_confirmed`; pairing già in `pending_confirmation` →
  `409 pairing_pending`; pairing completato/annullato → `409 conflict`.
- **Idempotenza**: `Idempotency-Key` obbligatorio su `pairing/start`,
  `pairing/complete`, `claim` (400 `validation_error` se manca; 1–200 caratteri
  ASCII visibili); opzionale su `bootstrap`, `confirm`, `cancel`, `refresh`,
  revoca dispositivo. Stessa chiave + stesso body → stessa risposta (status
  inclusi); body diverso → `409 idempotency_conflict`. La risposta memorizzata
  in `idempotency_keys.response_body` è **cifrata AES-256-GCM** con chiave
  derivata da `data_dir/server_identity.key` (0600, AAD = scope+key): token e
  codici non sono in chiaro nel DB. TTL `idempotency_ttl_seconds` (86400s).
- **Fingerprint del server**: `sha256:<hex>` della chiave identità locale
  (`data_dir/server_identity.key`); provvisorio finché non ci sarà il
  certificato TLS da pinnare (contratto §12). `server_public_url` (default
  `http://127.0.0.1:8765`) è l'URL inserito nel QR.
- **Rate limit**: in memoria, per processo (non distribuibile in v1 a processo
  singolo; si azzera al riavvio): `rate_limit_auth_per_minute` (60) per IP su
  bootstrap/complete/claim/cancel/refresh, `rate_limit_pairing_start_per_minute`
  (10) per dispositivo admin, `rate_limit_pairing_attempts` (10/min) per pairing
  sui fallimenti di codice/nonce. 429 con `Retry-After` e `X-RateLimit-*`.
  Gli header `X-RateLimit-*` sono presenti sulle risposte 429, non su tutte le
  risposte di successo (da aggiungere se necessario al client).
- **Audit**: azioni `auth.bootstrap`, `auth.pairing.started|completed|confirmed|
  claimed|cancelled`, `auth.session.refreshed|refresh_reuse`, `auth.logout`,
  `auth.device.revoked`; mai codici, nonce o token nei dettagli.
- **API token (AUTH-08)**, push-subscription e `/logs` non sono in questa fetta.
- **B-05 provider**: `kind` ammessi = enum OpenAPI + `fake` (solo con
  `MYAGENTD_ENABLE_FAKE_PROVIDER=true`; nessuna rete, deterministico, per
  test/CI; non è nell'enum del contratto — da decidere se aggiungerlo o tenerlo
  fuori). Adapter reali: `complete`/`list_models` per tutti; streaming SSE
  implementato solo per `openai_chat`-family (fallback non-streaming a un solo
  delta per gli altri; `capabilities.streaming=false` per Anthropic/Gemini/
  Responses). Tool calling/structured/vision: **non ancora** negli adapter
  (`capabilities` fail-closed a false finché non verificate) — fa parte del
  prossimo blocco harness. Error mapping: 402→`quota`, 403 con budget/billing→
  `budget`, 429→`rate_limit` (+`Retry-After`), 401/403→`auth`, 400/404/405/409/
  413/422→`invalid_request`, 5xx/529→`server`, timeout/rete; redirect non
  seguiti (`3xx` → `unknown`). `test`/`probe` su adapter reali richiedono
  `{"consent": true}` → altrimenti `403 policy_denied`; `fake` non richiede
  consenso. Un test/probe negativo risponde 200 con `ok=false` e `error_class`
  (non 502); l'errore di un probe aggiorna `state`/`cooldown` della credenziale
  (auth/quota/budget → `quarantined`; rate_limit/server/timeout/network →
  `cooldown` con `cooldown_until`) e `health` del provider (`healthy`/
  `degraded`). `Provider.health` è un oggetto `{status, error_class, checked_at,
  latency_ms}` con `error_class`/`checked_at`/`latency_ms` a `null` (non
  persistiti); `capabilities_cache` = `{models, model_count, refreshed_at,
  source}`. `Provider.default_model` aggiunto in DB (OpenAPI lo prevede).
  Rotazione credenziale: nuova versione nel vault, la precedente resta
  decifrabile finché non eliminata; nessuna verifica minima automatica della
  nuova chiave prima di dismettere la vecchia (il probe è esplicito). Eliminare
  una credenziale non controlla lease attivi (non esistono ancora: B-06).
  Endpoint credenziali: `rpm_limit`/`tpm_limit`/`budget` in `limits`; `egress`
  accetta stringa (→ `{"proxy": ...}`) o oggetto; `quota_group_id`/`quota_group`
  alias devono coincidere e il gruppo deve esistere (CRUD gruppi in B-06).
  Catalogo: `POST /models/refresh` solo admin; `GET /models` su entrambi i
  listener (auth), filtri `provider_id`/`capability`/`q`, paginazione cursore.
  `pricing_ref` popolato solo per il `fake` (`fake-pricing:<provider>:v1`); i
  costi reali/ledger sono B-06/B-08. `Idempotency-Key` sulle POST provider/
  credenziali (opzionale in OpenAPI) non è ancora gestita.
- **Validazione**: gli errori di schema Pydantic/FastAPI ora rispondono
  **400 `validation_error`** (allineato a `BadRequest` di OpenAPI) invece del
  422 di default; gli errori di validazione manuale sono 400. `method_not_allowed`
  per il 405.
- **Vault**: se il keyring non è disponibile e non c'è passphrase, il vault
  resta `locked` (fail-closed): `serve` parte, `/health` risponde, le future
  operazioni sui segreti falliranno con un errore esplicito. Con passphrase
  sbagliata `serve` termina con errore.
- **Keyring**: se i metadati dicono `provider=keyring` e il keyring non è
  disponibile, il vault resta `locked` anche se è fornita una passphrase
  (il materiale è legato alla KEK nel keyring).
- **Rotazione KEK**: i metadati mantengono più chiavi (`active_kek_id` + `keys`)
  finché `finish_kek_rotation` non ritira la vecchia; un crash a metà rotazione
  non perde dati.
- **Device/sessioni**: lo schema `devices`/`device_sessions`/`pairing_requests`
  è già presente; la logica auth/pairing arriva in B-04.
- **404/405**: gestiti come Problem Details (`not_found`; `405` →
  `method_not_allowed`, aggiunto dal lead al contratto).
- **`X-Request-Id`**: un valore client valido (8–64 caratteri sicuri) viene
  riusato come `trace_id`; altrimenti il server genera `tr_<uuid7>`.

## Sicurezza

- Nessun segreto in file di configurazione, log, eventi o risposte d'errore;
  il vault non ha un endpoint "get raw key".
- `vault.json` contiene solo id chiavi, salt/parametri KDF e valore di verifica
  cifrato (0600, scrittura atomica).
- Directory dati/config/runtime/log `0700`, DB e sidecar `0600`, log `0600`.
- Redazione: segreti registrati nel `Redactor`, campi con nomi sensibili,
  pattern Bearer/`sk-...` come difesa in profondità.
- Limiti dichiarati: Python non azzera la memoria; la passphrase resta in RAM
  del processo in modalità passphrase (serve per ruotare la KEK).

## Test

```bash
.venv/bin/python -m pytest            # unit + integrazione (listener reali)
.venv/bin/ruff check myagentd tests
.venv/bin/mypy myagentd
```

I test usano directory temporanee (`tmp_path`) e mai segreti reali; i test
`e2e` avviano un processo `myagentd serve` reale su porte libere.
`tests/test_openapi_conformance.py` valida le risposte reali contro
`docs/api/openapi.yaml` (dipendenza dev `jsonschema`): se il contratto e il
codice divergono, il gate fallisce in CI.
