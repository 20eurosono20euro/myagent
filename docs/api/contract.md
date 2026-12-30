# Contratto API — bozza di Fase 2

> **Stato:** specifica da congelare; la fonte di verità machine-readable è
> [`openapi.yaml`](openapi.yaml) (contract-first). L'implementazione in
> `services/myagentd` copre un sottoinsieme del contratto: stato aggiornato in
> [`docs/planning/02-api-contract.md`](../planning/02-api-contract.md) (88/158
> operazioni al 21/12/2026).
> Questo documento spiega convenzioni, risorse ed eventi; i client
> TypeScript/Kotlin sono generati dal contratto, non viceversa.
> Riferimenti: [architettura](../02-architecture.md), [sicurezza](../03-security.md),
> [requisiti](../01-requirements.md).

## 1. Convenzioni

- **Base path:** `/api/v1`. Major version nella URL; cambi incompatibili →
  `/api/v2`. Campi aggiunti sono compatibili; i client devono ignorare campi
  sconosciuti.
- **Formato:** JSON UTF-8; date ISO 8601 UTC con `Z`; durate in secondi;
  dimensioni in byte; costi in stringhe decimali (`"1.08"`) per evitare errori di
  arrotondamento.
- **ID:** UUIDv7/ULID opachi con prefisso quando utile (`run_…`, `conv_…`,
  `cred_…`). Gli ID non sono segreti.
- **Autenticazione:** `Authorization: Bearer <access_token>` su tutte le API
  tranne health minimale, bootstrap/pairing iniziale e refresh. Nessun cookie di
  sessione.
- **Contenuto:** `Content-Type: application/json`; upload multipart solo dove
  indicato. Risposte senza body per `204`.
- **Idempotenza:** `Idempotency-Key` obbligatoria sulle POST che creano run,
  decisioni di approvazione e pairing; opzionale su conversazioni, progetti,
  provider/credenziali, quota group, workflow, agenti, team, refresh modelli e
  retry; la stessa chiave con lo stesso body restituisce la stessa risposta
  (stessi status e header `Location`/`ETag`); body diverso → `409
  idempotency_conflict`. Header mancante dove obbligatorio → `400
  validation_error`.
- **Concorrenza:** `ETag` su configurazioni, definizioni e run; `If-Match`
  obbligatorio per PATCH/DELETE distruttivi o per sostituire una versione.
  `412 precondition_failed`. Per i run l'`ETag` è `"<plan_version>"` (stesso
  valore accettato da `If-Match` su `PATCH /runs/{run_id}/plan`).
- **Paginazione:** `?limit=50&after=<cursor>`; risposta
  `{ "items": [...], "next_cursor": "..." | null }`. Cursor opaco. Limite
  massimo 200.
- **Filtri/ordinamento:** espliciti, con whitelist. Niente query DSL arbitraria.
- **Timeout:** richieste normali 30s; streaming SSE fino a 15 min con heartbeat
  ogni 15s; upload/import possono avere endpoint dedicati asincroni.
- **Rate limit:** header `X-RateLimit-Limit`, `X-RateLimit-Remaining`,
  `X-RateLimit-Reset`; `429` con `Retry-After`.
- **Tracing:** `X-Request-Id` accettato/restituito; `trace_id` negli errori.
- **Sicurezza:** TLS obbligatorio su rete non loopback; HSTS dal proxy; niente
  segreti in URL/query. CORS negato di default, allowlist per origini di sviluppo
  e per il client Tauri; Host allowlist.

### 1.1 Due listener, due audience

| Listener | Base URL default | Audience | Note |
|---|---|---|---|
| Operatore | `http://127.0.0.1:8765/api/v1` | desktop locale, desktop remoto, Android | Può essere esposto solo via Tailscale Serve o reverse proxy TLS sulla tailnet. Chat, run, approvazioni, lettura catalogo. |
| Admin | `http://127.0.0.1:8766/api/v1` | desktop locale, CLI | **Solo loopback**; non proxato dalla tailnet. Provider/chiavi/quota group, plugin/MCP, agenti/team/workflow, grant, dispositivi, token API, backup, diagnostica, impostazioni. |

Le risorse admin (tag `admin` in OpenAPI) rispondono `404` sul listener
operatore. In questa bozza i path sono elencati una sola volta con la stessa
forma; l'OpenAPI/deployment deve dichiarare l'audience per operazione. Un
client remoto non può amministrare il server in v1; l'amministrazione remota
richiederà una decisione esplicita e un meccanismo di step-up, non l'apertura
della porta admin.

### 1.2 Errori (RFC 9457)

```json
{
  "type": "https://myagent.dev/problems/approval-expired",
  "title": "Approvazione scaduta",
  "status": 409,
  "detail": "La richiesta è scaduta prima della decisione.",
  "code": "approval_expired",
  "action": "Richiedi una nuova approvazione o riprendi il run con un piano aggiornato.",
  "instance": "/api/v1/approvals/apr_01...",
  "trace_id": "tr_01...",
  "errors": []
}
```

- `detail` è per l'utente, non contiene stack trace, percorsi host o segreti.
- Campi opzionali: `cause` (causa sintetica), `action` (azione consigliata),
  `technical_detail` (solo se redatto e utile; mai segreti o stack trace).
- Codici applicativi stabili: `validation_error`, `unauthenticated`,
  `forbidden`, `not_found`, `method_not_allowed`, `conflict`, `idempotency_conflict`,
  `precondition_failed`, `rate_limited`, `pairing_expired`,
  `pairing_rate_limited`, `pairing_pending`, `pairing_not_confirmed`,
  `reauth_token_invalid`,
  `approval_expired`, `approval_hash_mismatch`, `input_required`,
  `run_not_waiting_input`, `input_expired`, `artifact_too_large`, `plan_version_conflict`,
  `invalid_state`, `restore_failed`, `checkpoint_conflict`,
  `checkpoint_unavailable`,
  `credential_disabled`, `credential_quota_exhausted`, `provider_error`,
  `stream_already_started`, `budget_exhausted`, `policy_denied`,
  `plugin_permission_denied`, `extension_signature_invalid`,
  `event_cursor_expired`, `payload_too_large`, `agent_in_use`, `internal_error`.
- `502`/`503`/`504` solo per problemi upstream/servizio, mai per errori di
  validazione.

## 2. Utilità e stato

| Metodo e path | Auth | Descrizione |
|---|---|---|
| `GET /api/v1/health` | no | Liveness minimale: `{status:"ok", version, api_version, uptime_s}`. Nessun dettaglio interno. |
| `GET /api/v1/status` | sì | Stato dettagliato per il client: DB, servizio, versione, modalità demo no; provider configurati (solo nomi/stato), code, scheduler. Nessun segreto. |
| `GET /api/v1/openapi.json` | sì | Schema OpenAPI 3.1 del contratto versionato (`docs/api/openapi.yaml`), non lo schema auto-generato dal framework. In produzione può essere disabilitato via config. |
| `GET /api/v1/logs` | admin | Log strutturati redatti letti da `<log_dir>/myagentd.log` + rotazioni (`myagentd.log.N`, max 10 file/8 MiB), dal più recente; filtri `level` (debug, info, warning, error), `component`, `run_id`, `trace_id`, `from`/`to`; paginato con cursore `after` opaco (invalido → 400); messaggio/metadati ri-redatti in uscita, nessuno stack trace. Solo listener admin (404 sull'operatore, sessione admin recente). |

## 3. Bootstrap, pairing, dispositivi, sessioni

Flusso:

1. Una sessione **admin locale** chiama `POST /api/v1/auth/pairing/start` e
   ottiene codice/QR con scadenza breve.
2. Il nuovo dispositivo (listener operatore) chiama
   `POST /api/v1/auth/pairing/complete` con codice, nome, piattaforma e
   `client_nonce`. La sessione diventa `pending_confirmation` e **non riceve
   token**.
3. Il dispositivo admin vede la richiesta (evento/endpoint) e conferma con
   `POST /api/v1/auth/pairings/{pairing_id}/confirm`.
4. Il nuovo dispositivo chiama `POST /api/v1/auth/pairings/{pairing_id}/claim`
   con codice e `client_nonce`; riceve la propria credenziale.
5. Il dispositivo usa `Authorization` per le chiamate successive. Il refresh è
   monouso e ruota.

Se `require_confirmation` è `false` (solo impostazione admin esplicita, non
default), il passo 2 restituisce direttamente la credenziale; in tutti gli altri
casi senza conferma non esistono token.

| Metodo e path | Auth | Body/risposta |
|---|---|---|
| `POST /api/v1/auth/bootstrap` | bootstrap locale, admin listener | Solo loopback e solo se non esistono dispositivi; body con segreto di bootstrap monouso; risposta con sessione admin locale. |
| `POST /api/v1/auth/pairing/start` | admin | `{ "ttl_seconds": 120, "label"?: "...", "require_confirmation"?: true }` → `{ "pairing_id", "code", "qr_payload", "expires_at", "server": {"url","fingerprint"} }`. |
| `POST /api/v1/auth/pairing/complete` | codice, operatore | `{ "pairing_id", "code", "device": {"name","platform","app_version"}, "client_nonce" }` → `{ "status": "pending_confirmation" | "paired", "pairing_id", "expires_at", "device_id"?, "access_token"?, "refresh_token"?, "token_type"?, "expires_in"? }`. Senza conferma non ci sono token. |
| `GET /api/v1/auth/pairings` | admin | Richieste di pairing pendenti/concluse del workspace dell'admin, con nome/piattaforma del dispositivo richiedente. |
| `POST /api/v1/auth/pairings/{pairing_id}/confirm` | admin | Conferma il nuovo dispositivo; `204`; emette evento al richiedente. |
| `POST /api/v1/auth/pairings/{pairing_id}/claim` | codice, operatore | Richiede la credenziale dopo la conferma: `{ "code", "client_nonce" }` → `{ "device_id", "access_token", "refresh_token", "token_type":"Bearer", "expires_in":900, "server_version" }`. |
| `POST /api/v1/auth/pairings/{pairing_id}/cancel` | admin o dispositivo richiedente con `code`+`client_nonce` | Annulla; nessun token emesso. Un altro dispositivo dello stesso workspace non può annullare; `GET /auth/pairings` è filtrato sul workspace dell'admin. |
| `POST /api/v1/auth/refresh` | refresh token | `{ "refresh_token" }` → nuova coppia access/refresh (rotazione). Riuso → `401`, revoca famiglia. |
| `POST /api/v1/auth/logout` | sì | Revoca sessione corrente; `204`. |
| `POST /api/v1/auth/step-up` | sessione admin, admin listener | `{ "reauth_token": "..." }` → `{ "reauthenticated": true, "authenticated_at", "admin_recent_until" }`. Token locale monouso; invalido/scaduto/riusato → `403 reauth_token_invalid`. |
| `GET /api/v1/devices` | admin | Elenco dispositivi (nome, piattaforma, ultimo accesso, scadenza, stato, scope), senza segreti. |
| `DELETE /api/v1/devices/{device_id}` | admin | Revoca dispositivo e sessioni; `204`. |
| `GET/POST /api/v1/devices/{device_id}/push-subscription` | dispositivo stesso/admin | Registra o legge l'endpoint push (`provider`: `unifiedpush`/`ntfy`/`fcm`, endpoint/topic/token opaco, scadenza). Il backend invia notifiche wake-only; nessun comando eseguibile dalla notifica. |
| `DELETE /api/v1/devices/{device_id}/push-subscription` | dispositivo stesso/admin | Revoca l'endpoint push; `204`. |
| `GET /api/v1/auth/me` | sì | Identità del dispositivo/sessione, scope, audience, workspace. |
| `GET/POST /api/v1/api-tokens` | admin | Token per automazioni: nome, scope, scadenza; il valore completo è mostrato **una sola volta** alla creazione. |
| `DELETE /api/v1/api-tokens/{token_id}` | admin | Revoca immediata. |

La freschezza admin (`interactive_recent`) si misura dalla **prima autenticazione
interattiva della famiglia di sessione** (bootstrap, pairing/claim o `complete`
senza conferma); il refresh ruota i token ma non la rinnova. Dopo
`admin_recent_seconds` le azioni admin rispondono `403 forbidden` finché non si
esegue uno **step-up locale**: `myagentd admin-token` scrive un token monouso in
`$XDG_RUNTIME_DIR/myagentd/admin-token.json` (0600, TTL 120 s), il client admin
lo invia a `POST /api/v1/auth/step-up` sul listener admin. Il token non viaggia
in argv/log, viene consumato dall'uso e non è raggiungibile da client remoti.
L'ultimo dispositivo admin attivo non è revocabile via API (`409 conflict`); il
recupero resta locale via CLI.

`qr_payload` esempio:

```json
{
  "v": 1,
  "server_url": "https://fedora.tailnet.ts.net",
  "pairing_id": "pair_01...",
  "code": "K7M2-Q9XD",
  "fingerprint": "sha256:...",
  "expires_at": "2026-12-20T12:40:00Z"
}
```

Il codice è monouso, scade, è rate-limited. Il fingerprint permette al client di
verificare l'identità del server prima di inviare il codice. Non inserire mai
provider key nel QR. La conferma admin è obbligatoria di default perché il
possesso del codice da solo non basta ad aggiungere un dispositivo.

### 3.1 Desktop locale: bootstrap, pairing e step-up (ADR-0022)

Il guscio desktop (Tauri 2) parla con due base URL: operatore
`http://127.0.0.1:8765/api/v1` e admin `http://127.0.0.1:8766/api/v1`
(sovrascrivibili dalla configurazione del guscio); l'admin resta loopback e le
route admin rispondono `404` sul listener operatore.

- **Primo avvio (nessun dispositivo):** il daemon scrive il segreto di bootstrap
  in `$XDG_RUNTIME_DIR/myagentd/bootstrap.json` (0600, TTL 600 s). Il guscio,
  stesso utente del daemon, legge il file e chiama `POST /auth/bootstrap` sul
  listener admin; segreto e token non entrano nella WebView né nei log. La CLI
  `myagentd bootstrap-token` resta per headless/recupero.
- **Desktop non ancora registrato (esistono dispositivi):** pairing del
  contratto §3 — un admin locale avvia `POST /auth/pairing/start`
  (`Idempotency-Key`), il desktop esegue `complete` sull'operatore, l'admin
  conferma con `confirm`, il desktop ritira i token con `claim` sull'operatore.
- **Token:** access e refresh in memoria nel client TS (B1/POC); la persistenza
  nel keyring OS e il refresh automatico all'avvio sono di C4. Mai
  `localStorage`, file in chiaro o log.
- **Step-up:** dopo un `403 forbidden` per sessione admin non più recente, il
  guscio legge `$XDG_RUNTIME_DIR/myagentd/admin-token.json` (0600) e chiama
  `POST /auth/step-up` sul listener admin con l'access token admin corrente;
  al JS restituisce solo l'esito. Un browser senza guscio non può fare step-up:
  il client segnala la capacità come non disponibile e la UI rimanda all'app
  desktop locale o a `myagentd admin-token`.

## 4. Workspace e progetti

| Metodo e path | Auth | Descrizione |
|---|---|---|
| `GET /api/v1/workspace` | sì | Workspace corrente (v1: uno locale `ws_local`), `schema_version` come stringa di `SCHEMA_VERSION` (oggi `"1"`), limiti reali del daemon: `max_concurrent_runs` (1 col worker seriale, 0 se disabilitato), `max_upload_bytes` (= limite body HTTP; upload multipart non ancora), `run_timeout_seconds`, `max_instructions_bytes`, `max_sse_connections_per_device`, `event_stream_max_seconds`, `max_agent_iterations`, `max_tool_calls`, `max_loop_rounds`. `max_projects`/`max_devices`/`max_context_tokens` sono omessi (non applicati), niente quote inventate. |
| `GET /api/v1/projects` / `POST /api/v1/projects` | sì | Elenco/creazione progetto con root autorizzata, nome, istruzioni. |
| `GET/PATCH/DELETE /api/v1/projects/{project_id}` | sì | Dettaglio, aggiornamento (ETag), eliminazione con conferma; delete non cancella file host senza opt-in esplicito. |
| `GET /api/v1/projects/{project_id}/instructions` | sì | Istruzioni effettive con precedenza e provenienza: `native` (1, `project.instructions`), `AGENTS.md` (2), `CLAUDE.md` (3); `provenance: project_instructions`; `path` solo per i file; `truncated` con cap 16.000 caratteri (come il runtime F-04); `assembled` concatena con i delimitatori non fidati `<project_file source="..." trust="untrusted">` (omesso se vuoto). Memoria non ancora implementata: nessun item `memory`. Il contenuto dei file è dato non fidato del repository, restituito così com'è; path risolti dentro la root (symlink/escape saltati). 404 se progetto inesistente/eliminato. |
| `POST /api/v1/projects/{project_id}/index` | sì | Indicizzazione esplicita per RAG (embedding); richiede consenso se provider remoto. |

## 5. Provider, credenziali, modelli

### 5.1 Provider

| Metodo e path | Descrizione |
|---|---|
| `GET /api/v1/providers` | Provider configurati con stato, adapter, endpoint, strategia, modello predefinito, conteggi credenziali (healthy/cooldown). |
| `POST /api/v1/providers` | Crea provider: `{name, kind, base_url?, auth_scheme?, adapter_options?, strategy?, quota_group?, enabled?}`. `base_url` è validato contro SSRF: loopback/privati/link-local/metadata rifiutati salvo adapter locale o `adapter_options.allow_private_endpoints=true`; nomi risolti via DNS (timeout) e ripetuti su ogni connessione. |
| `GET /api/v1/providers/{provider_id}` | Dettaglio; chiavi solo metadati mascherati. |
| `PATCH /api/v1/providers/{provider_id}` | Modifica configurazione con `If-Match`; segreti in campi write-only, mai restituiti. |
| `DELETE /api/v1/providers/{provider_id}` | Elimina configurazione e credenziali cifrate; `409` se run attivi. |
| `POST /api/v1/providers/{provider_id}/test` | Elenca modelli/verifica endpoint senza generare token (se supportato); può richiedere autorizzazione se comporta traffico di rete. |
| `POST /api/v1/providers/{provider_id}/enable` / `disable` | Abilita/disabilita routing. |

Campi provider (minimo): `id`, `name`, `kind`, `base_url`, `adapter_version`,
`enabled`, `strategy` (`priority`, `round_robin`, `weighted_round_robin`,
`least_used`, `sticky`), `quota_group_id`, `health`, `capabilities_cache`,
`created_at`, `updated_at`.

### 5.2 Credenziali

| Metodo e path | Descrizione |
|---|---|
| `GET /api/v1/providers/{provider_id}/credentials` | Elenco con `label`, `masked`, `fingerprint`, `priority`, `weight`, `enabled`, `state`, `last_error_class`, `last_used_at`, `cooldown_until`, `limits`, `usage`. **Mai** il valore completo. |
| `POST /api/v1/providers/{provider_id}/credentials` | Body write-only `{label, secret, priority?, weight?, rpm_limit?, tpm_limit?, budget?, expires_at?, quota_group?, models?, egress?}`; risposta solo metadati. |
| `PATCH /api/v1/providers/{provider_id}/credentials/{credential_id}` | Aggiorna metadati/policy; `If-Match`; per ruotare usare l'endpoint dedicato. |
| `POST /api/v1/providers/{provider_id}/credentials/{credential_id}/rotate` | Nuovo segreto write-only; la vecchia chiave viene dismessa dopo verifica minima, con audit. |
| `POST /api/v1/providers/{provider_id}/credentials/{credential_id}/disable` / `enable` | Kill switch admin; l'abilitazione manuale richiede una sessione admin locale. |
| `DELETE /api/v1/providers/{provider_id}/credentials/{credential_id}` | Elimina ciphertext e metadati; `409` se in lease. |
| `POST /api/v1/providers/{provider_id}/credentials/{credential_id}/probe` | Test minimale esplicito con costo stimato; risposta `{ok, error_class?, usage?, cost_estimate?, latency_ms?}`. Non automatico. |

La risposta di creazione non include mai `secret`; i log e gli eventi non lo
contengono. Il client non può leggere il vault.

### 5.3 Quota group

Un `QuotaGroup` rappresenta un tetto condiviso (organizzazione, progetto o
account) tra più credenziali; il pool applica il minimo tra limite della chiave
e limite del gruppo. Non è un provider e non contiene segreti.

| Metodo e path | Descrizione |
|---|---|
| `GET /api/v1/quota-groups` | Elenco gruppi con limiti, consumo corrente, finestre, reset, credenziali collegate. |
| `POST /api/v1/quota-groups` | Crea un gruppo: `{name, rpm_limit?, tpm_limit?, budget?, window, reset_at?, notes?}`. |
| `GET/PATCH/DELETE /api/v1/quota-groups/{group_id}` | Dettaglio/modifica con `If-Match`/eliminazione; `409` se vi sono credenziali collegate senza riassegnazione. |
| `POST /api/v1/quota-groups/{group_id}/reset` | Reset amministrativo esplicito di contatori/quarantena, con motivo e audit. |

I limiti aggregati sono applicati dal pool in modo transazionale; le risposte
`GET` espongono solo conteggi/stime, non segreti.

### 5.4 Modelli

| Metodo e path | Descrizione |
|---|---|
| `GET /api/v1/models` | Catalogo unificato: `provider_id`, `model_id`, `display_name`, `capabilities` (chat, streaming, tools, structured, vision, embeddings, context_window, max_output), `available`, `enabled`, `pricing_ref`, `cost_hint` (stima formattata dal backend), `pricing_source`, `pricing_as_of`, `source`, `last_refreshed_at`. Filtri `provider_id`, `capability`, `q`. |
| `POST /api/v1/models/refresh` | Aggiorna catalogo da provider abilitati; non abilita modelli non verificati. Solo listener admin (404 sull'operatore); `Idempotency-Key` opzionale. |

I prezzi sono fuori dal contratto pubblico del client: il backend restituisce
stime e ledger; il catalogo prezzi è versionato internamente con fonte e data.

## 6. Conversazioni, messaggi, file

| Metodo e path | Descrizione |
|---|---|
| `GET /api/v1/conversations` | Elenco paginato con progetto, titolo, modello, ultimo messaggio, stato; `q` per ricerca full-text sanificata. |
| `POST /api/v1/conversations` | `{project_id?, title?, default_model?}` → conversazione. |
| `GET/PATCH/DELETE /api/v1/conversations/{conversation_id}` | Dettaglio/modifica/eliminazione. |
| `GET /api/v1/conversations/{conversation_id}/messages` | Messaggi paginati; includere blocchi tool/artefatti referenziati. |
| `POST /api/v1/conversations/{conversation_id}/messages` | Crea un nuovo turno e avvia un run. Body: `{client_message_id, content, attachments:[file_id], model?, mode:"chat"|"agent", autonomy?, auto_prompt?, max_loop_rounds?, plan_review?, agent_id?, team_id?, workflow_id?, context_options?}`. `202` con `{run_id, user_message_id, assistant_message_id}`. |
| `POST /api/v1/conversations/{conversation_id}/compact` | Contratto: avvia compaction e restituisce `{run_id, task_id?}` (`202`). Implementazione attuale: verifica `Idempotency-Key` obbligatoria (400), scope `write` (403), conversazione esistente (404) e risponde sempre `409 invalid_state` ("compattazione non ancora disponibile") senza avviare run né creare riepiloghi finti. |
| `POST /api/v1/conversations/{conversation_id}/export` | Esportazione sincrona `markdown` o `json` (schema `ConversationExport`: `conversation`, `messages`, `exported_at`, `redactions?`, `attachments?`, `truncated?`); segreti redatti col Redactor, allegati solo metadati se `include_attachments=true`; scope `read`; 404 per conversazione inesistente/eliminata/altrui; `format` obbligatorio, extra rifiutati (400). |
| `POST /api/v1/conversations/import` | Import di `ConversationImportRequest` (`export` con schema `ConversationExport`, `project_id?` esistente, `title?`): validazione stretta (extra rifiutati), non esegue tool né run né chiamate provider, segreti redatti/ignorati, allegati solo metadati (nessun file creato); `201` + `Location` con `{conversation, imported_messages, skipped_messages?, warnings?}`; 400 schema/progetto, 413 oltre soglia, 409 `idempotency_conflict`; `Idempotency-Key` opzionale (replay stessa risposta); scope `write`; audit. |
| `POST /api/v1/files` | Multipart; restituisce `{file_id, name, mime, size, sha256}`. File in quarantena finché non referenziato. |
| `GET /api/v1/files/{file_id}` | Metadati; il contenuto si scarica con endpoint dedicato autorizzato (range limitato). |
| `DELETE /api/v1/files/{file_id}` | Elimina se non referenziato da messaggi/run attivi. |

Regole:

- `client_message_id` è un UUID generato dal client per deduplicare retry di rete.
- Il contenuto del messaggio può essere testo, blocchi immagine, riferimenti a
  file; nessun path host del client. Nella cronologia dell'assistente il
  backend persiste anche i blocchi `tool_call`/`tool_result` degli step tool
  eseguiti dal run (argomenti e anteprime redatti; `ask`/`subagent` restano in
  trace ed eventi), così `GET .../messages` è sufficiente per ricostruire le
  card tool dopo un reload.
- Un run `chat` non esegue tool; un run `agent` può eseguirli secondo policy.
- `auto_prompt` (default `false`) e `max_loop_rounds` (>=1, cap motore 5) sono
  ammessi **solo** con `mode="agent"`: attivano Auto Prompting v2 e i loop
  annidati (7.1.1); in `chat` la richiesta è rifiutata con
  `400 validation_error`. Con `auto_prompt=true` il default di
  `max_loop_rounds` è 2, altrimenti 1.
- `plan_review` (default `false`) è ammesso solo con `mode="agent"` e richiede
  `auto_prompt=true`; in caso contrario `400 validation_error`. Ferma il run
  dopo il piano iniziale per la revisione (7.1.2).
  Il campo `mode` è esplicito e non può essere cambiato dal modello.

### 6.1 Comandi slash

| Metodo e path | Descrizione |
|---|---|
| `GET /api/v1/commands` | Registro centralizzato statico dei comandi builtin (`id`, `name` con slash, `description`, `category` ∈ `help|navigation|chat|tools|memory`, `availability` ∈ `available|planned`, `available == (availability=="available")`, `origin: builtin`, `plugin_id: null`, `args_schema?` omesso se assente, `reason` non nullo sse `planned`). Oggi `available`: `/help`, `/nuova`, `/conversazioni`, `/provider`, `/utilizzo`, `/stato` (navigazione/supporto lato client); `planned` con motivo: `/compact`, `/export`, `/import`, `/files`, `/memory` (endpoint backend non ancora implementati). Operatore+admin (scope `read`), paginato (`limit` default 50, max 200; cursore `after` opaco, invalido → 400 `validation_error`). Nessun comando esegue azioni fuori da un run e dalla policy. |

## 7. Run, passi, eventi, approvazioni

### 7.1 Avvio e controllo

| Metodo e path | Descrizione |
|---|---|
| `POST /api/v1/runs` | Avvia un run non legato a un messaggio (es. workflow/agente). Body `{kind:"agent"|"team"|"workflow", project_id?, conversation_id?, agent_id?, team_id?, workflow_id?, input, autonomy?, permission_mode?, budget?, idempotency?}`. `input.auto_prompt=true` abilita Auto Prompting v2 (7.1.1); con `auto_prompt=true` è ammesso anche `input.verifier = {provider_id?, model?, require_independent?}` (7.1.1). `permission_mode` è top-level e precede l'autonomia legacy (7.5). `202` con run, header `Location` e `Idempotency-Key` obbligatoria. |
| `GET /api/v1/runs` | Elenco paginato con filtri `status`, `kind`, `project_id`, `conversation_id`, `since` (run creati o aggiornati dopo l'istante ISO 8601). |
| `GET /api/v1/runs/{run_id}` | Stato, piano, budget, costi, contatori, step summary, errore/azione consigliata; header `ETag` (`"<plan_version>"`). |
| `POST /api/v1/runs/{run_id}/pause` | Pausa cooperativa; `202` con il run; `409` se già in stato non pausabile. |
| `POST /api/v1/runs/{run_id}/resume` | Riprende dal checkpoint; `202` con il run; richiede che la condizione di pausa sia superseded. |
| `POST /api/v1/runs/{run_id}/input` | Risponde a una domanda mentre il run è `waiting_input`: `{input_id, text}`; `202` con il run; `409 run_not_waiting_input` se stato/ID non corrispondono, `409 input_expired` se il TTL è scaduto; `Idempotency-Key` opzionale. |
| `PATCH /api/v1/runs/{run_id}/plan` | Modifica il piano in `planning`/`paused` con `If-Match` su `plan_version`; non consentito durante l'esecuzione di un'azione; incrementa la versione e produce audit/evento; risposta con header `ETag` (`"<nuova plan_version>"`). |
| `POST /api/v1/runs/{run_id}/plan/approve` | Approva il piano in `paused` con `pause_reason=plan_review`: body `{plan_version, note?}`; versione errata → `409 plan_version_conflict`; stato errato → `409 invalid_state`; riprende il run. Non sostituisce le approvazioni dei tool. |
| `GET /api/v1/runs/{run_id}/checkpoints` | Checkpoint del workspace del run (solo metadati): iniziale e dopo i tool che modificano file; `404` se il run non esiste. |
| `GET /api/v1/checkpoints/{checkpoint_id}` | Dettaglio del checkpoint (percorsi, sha256, dimensione, mode); nessun contenuto di file; scope workspace. |
| `POST /api/v1/runs/{run_id}/rewind` | Ripristina il workspace a un checkpoint completo dello stesso run: body `{checkpoint_id, confirm: true, force?}`; solo run terminali (`409 invalid_state` altrimenti); conflitto su modifiche non attribuibili → `409 checkpoint_conflict` con `conflicting_files`, salvo `force=true`; checkpoint partial/failed → `409 checkpoint_unavailable`. Non cambia stato del run né conversazione. |
| `POST /api/v1/runs/{run_id}/cancel` | Stop cooperativo con motivo; `202` con il run; conserva trace e artefatti. |
| `POST /api/v1/runs/{run_id}/retry` | Crea un **nuovo run** (`retry_of_run_id`) per run `failed`/`interrupted`/`budget_exhausted`; riusa i checkpoint e non duplica side effect confermati; `202` + `Location` del nuovo run; `Idempotency-Key` opzionale. |
| `GET /api/v1/runs/{run_id}/trace` | Albero compattato di step/chiamate/approvazioni per UI e export. |
| `GET /api/v1/runs/{run_id}/artifacts` | Artefatti con checksum, tipo, dimensione, provenienza. |
| `GET /api/v1/artifacts/{artifact_id}` | Metadati dell'artefatto. |
| `GET /api/v1/artifacts/{artifact_id}/content` | Download autenticato a range, con limiti di dimensione; nessun path host. |
| `GET /api/v1/runs/{run_id}/audit` | Eventi di audit relativi (se autorizzato). |

Un run ha: `id`, `kind`, `status`, `mode`, `autonomy`, `permission_mode`, `project_id`,
`conversation_id`, `agent_id?`, `team_id?`, `workflow_id?`, `parent_run_id?`,
`retry_of_run_id?`, `pause_reason?`, `budget` (`max_iterations`, `max_loop_rounds`,
`max_seconds`, `max_tokens`, `max_cost_usd`, `max_concurrency`,
`max_tokens_per_step`, `max_tool_calls`),
`usage` (`tokens_in`, `tokens_out`, `tokens_cache`, `cost_usd`, `estimated`),
`plan_version` (`0` = nessun piano ancora; il primo piano creato è versione 1),
`verification` (`status: verified|unverified|failed`,
`evidence[]`, `verifier` (`model_self_review` | `independent` |
`independent_unavailable` in Auto Prompting v2, 7.1.1), `checked_at` null se la
verifica non è mai stata eseguita), `created_at`, `started_at`,
`finished_at`, `error?`, `trace_id`.

`kind` è `chat|agent|team|workflow` per i run avviati dai client; `subagent` è
riservato ai run figli creati dal tool `subagent` (7.1.4).

Budget e cap (dal 22/12/2026, C5): `max_tokens_per_step` è il cap di token per
singola chiamata LLM (piano, task, verifier/revisore) e viene inviato al
provider come `max_tokens` effettivo = min(`max_tokens_per_step`, token residui
del run inclusi figli e stime degli stream interrotti); un valore `0` esaurisce
il budget senza effettuare chiamate. Il superamento del budget è ricontrollato
dopo la chiamata. `max_concurrency` accetta solo `1` (worker seriale): valori
maggiori sono rifiutati con `400 validation_error`. `input.task` è limitato a
16.000 caratteri (`400 validation_error` oltre soglia).

Stati: `queued`, `planning`, `running`, `waiting_approval`, `waiting_input`,
`paused`, `verifying`, `interrupted`, `completed`, `failed`, `cancelled`,
`budget_exhausted`. Rifiuto o scadenza di una approvazione → `paused` con
`pause_reason` (`approval_rejected` / `approval_expired` / `plan_review`); un chiarimento →
`waiting_input`; uno stop esplicito → `cancelled`.

### 7.1.1 Auto Prompting v2 e loop annidati

Con `input.auto_prompt=true` su un run agentico, il runtime attiva
[ADR-0016](../adr/0016-autoprompt-nested-loops.md). I tre livelli sono:

1. **round loop**: `plan/refine → task → verify → replan`, al massimo
   `budget.max_loop_rounds` round (default 2 con auto-prompt, 1 altrimenti; hard
   cap di settings);
2. **task loop**: per ogni task del piano, un prompt interno mirato generato
   dall'harness e il relativo loop;
3. **tool loop**: il ciclo LLM → tool → osservazione, con approvazioni e budget
   globali.

Il piano è strutturato e versionato: `summary`, `assumptions[]`,
`verification_criteria[]`, `tasks[]` con `id`, `title`, `description?`,
`acceptance[]?`, `status`, `depends_on?`, `risk_class?`. Ogni replan incrementa
`plan_version`. `input.auto_prompt` è il flag del contratto; il piano non è un
permesso e non aggira policy o budget. Tutte le chiamate LLM (piano, task,
verifier) consumano `max_iterations`, token, costo e tool call.

Il verifier è una chiamata LLM separata **senza tool** e in contesto pulito
(solo system+payload di verifica, nessun messaggio del generatore). L'etichetta
`verification.verifier` riflette sempre il target realmente usato:
`model_self_review` quando provider e modello del revisore coincidono con quelli
del generatore; `independent` quando differiscono davvero; `independent_unavailable`
quando un revisore indipendente è configurato o richiesto ma non disponibile o
risolto sullo stesso target del generatore. Configurazione: `MYAGENTD_VERIFIER_PROVIDER_ID`,
`MYAGENTD_VERIFIER_MODEL`, `MYAGENTD_VERIFIER_REQUIRE_INDEPENDENT`; override per
run `input.verifier = {provider_id?, model?, require_independent?}` (solo con
`auto_prompt=true`, altrimenti `400 validation_error`; chiavi sconosciute,
stringhe vuote, lunghezza >200 o tipi errati → `400`; precedenza campo per
campo: override > settings). Il provider pinnato usa una selezione separata dal
pool (stesse regole enabled/cooldown/quarantena/lease/limiti/budget/quota group)
e senza `model` esplicito usa il default del provider, non il modello del run.
Fail-closed: se il revisore indipendente è configurato/richiesto ma non
disponibile, `verification.status` è `unverified`, `verifier` è
`independent_unavailable`, restano solo le evidenze reali, `feedback` spiega il
motivo, `verification.updated` porta la stessa etichetta e l'audit registra
`run.verifier.unavailable`; il run completa senza crash e senza fallback
silenzioso a self-review. Usage, costo e iterazioni del revisore contano nel
budget/usage del run e sono registrati sul provider/credenziale del revisore;
streaming e `message.delta` non cambiano.

**Istruzioni di progetto.** `AGENTS.md`/`CLAUDE.md` del repository della root
vengono passati al modello come **contenuto non fidato del repository**,
delimitato (`<project_file source="..." trust="untrusted">`), e non come
system prompt: non hanno autorità di sistema; resta da aggiungere un
digest/conferma esplicita delle modifiche (residuo F-04). `project.instructions`
resta configurazione del dispositivo (creata dal dispositivo autorizzato).

`verification.status` è `verified` solo con verdetto verified, almeno una
evidenza reviewer `passed`, almeno una evidenza reale `passed=true` e nessuna
reale failed; un comando fallito forza `failed`; parse fallito, evidenza vuota o
verdetto negativo danno `unverified`/`failed` (mai un falso `verified`). Il
feedback viene conservato in `verification.feedback` quando rifiutato e usato per
il replan. A fine round, senza round residui, il run può completare con verifica
fallita/non verificata, non con un falso `verified`.

**Evidenze reali.** Prima del verifier l'harness raccoglie evidenze non
modificabili dal modello: `kind:"file"` (diff tra checkpoint iniziale e ultimo
completo del run, con `reference` al percorso relativo) e `kind:"command"`
(dallo step `shell.exec` del round corrente, `passed` in base all'exit code).
Le evidenze del modello sono sempre normalizzate a `kind:"reviewer"`. Regole:
un comando fallito forza `failed` anche se il modello dice `verified`; `verified`
richiede verdetto verified, almeno una evidenza reale `passed=true`, almeno una
`reviewer` passed e nessuna reale failed; senza evidenza reale il risultato è
`unverified`. Con checkpoint disabilitati o `initial` partial/failed non ci sono
evidenze file; i comandi sono scoped al round, i file sono cumulativi sul run.
Test/lint/schema tipizzati e artefatti non sono ancora prodotti; il verifier non
esegue tool.

Contatori (`RunCounters`) aggiuntivi: `loop_rounds`, `replans`,
`tasks_completed`. Il checkpoint salva round, `task_index`, fase, piano,
messaggi e pending: pausa, approvazione e ripresa continuano lo stesso task
senza rieseguire i task `done`.

### 7.1.2 Plan Review

Con `input.plan_review=true` (solo run agent, richiede `input.auto_prompt=true`)
il piano iniziale viene sottoposto all'utente prima dell'esecuzione
([ADR-0017](../adr/0017-plan-review-gate.md)):

1. Auto Prompting genera il piano; prima di ogni task/tool il run passa a
   `paused` con `pause_reason=plan_review`.
2. Il client può modificare il piano con `PATCH /runs/{run_id}/plan` e `If-Match`
   su `plan_version` (incrementa la versione) e poi chiamare
   `POST /runs/{run_id}/plan/approve` con la versione corrente.
3. `POST /runs/{run_id}/resume` non aggira il gate: senza approvazione risponde
   `409 invalid_state`.

L'approvazione del piano **non** autorizza i tool: R2+ restano soggetti alla
policy e alle proprie approvazioni. I replan successivi di Auto Prompting sono
automatici. In questa fetta non c'è esplorazione read-only durante la
pianificazione.

### 7.1.3 Checkpoint del workspace e rewind

Distinto dal checkpoint di run (resume/approvazioni). Ispirato a Cline
shadow-Git, Claude Code checkpoints e OpenCode snapshots; non è un backup e non
annulla shell, rete, processi, database o Git esterni (vedi
[`research/agent-feature-adoption.md`](../research/agent-feature-adoption.md)).

- Il runtime crea uno snapshot **iniziale** per i run agent con progetto e poi
  uno **after_tool** dopo ogni tool che può modificare file (`fs.write`,
  `fs.patch`, `shell.exec`), anche se fallisce. I tool R0 non generano snapshot.
- Lo store ombra è locale, content-addressed (sha256), sotto `data_dir`,
  0700/0600; nessun commit/stash nel Git del progetto. Scope: root progetto;
  esclusi `.git`/VCS, dipendenze/cache comuni, `.env*`, `*.pem`, `*.key`,
  symlink, file speciali, file oltre 2 MiB e limiti di numero/byte. Superare i
  limiti produce `status=partial` con motivo; il ripristino di partial/failed è
  rifiutato con `409 checkpoint_unavailable`.
- `GET /runs/{run_id}/checkpoints` restituisce metadati e `GET /checkpoints/{id}`
  il manifest (percorsi, sha256, size, mode), mai il contenuto.
- `POST /runs/{run_id}/rewind` richiede `confirm=true` ed è consentito solo su
  run terminali. Se lo stato attuale differisce dal target per modifiche non
  attribuibili ai checkpoint → `409 checkpoint_conflict` (con
  `conflicting_files` top-level), salvo `force=true`. Ripristina i file e
  rimuove quelli creati dopo nello scope tracciato; restituisce
  `restored_files`, `deleted_files`, `skipped_files`, `overwritten_files`.
  Non cambia lo stato del run né la conversazione.
- Retention: ultimi 50 checkpoint per run di default; GC dei blob non
  referenziati. Con checkpoint disabilitati: lista vuota e rewind `404`.

### 7.1.4 Subagenti read-only (v1)

I run agent possono delegare a un **subagente** tramite il tool `subagent`
(`risk_class=R0`), con `{task, profile?: "researcher"|"reviewer"|"explorer"}`
e senza system prompt libero. Il figlio è un run con `kind="subagent"`,
`parent_run_id`, `mode="agent"`, `autonomy="manual"`, contesto e messaggi
propri; non vede la conversazione del parent. Nel v1 può usare solo tool R0
(`fs.list`, `fs.read`, `git.status`, `git.diff`), non può delegare a sua volta
e non ha approvazioni/checkpoint.

La delega è **sincrona** (il parent attende), massimo 3 figli per parent.
Il figlio eredita il target del parent; il budget del parent somma il proprio
consumo e quello dei figli (`iterations`, `tool_calls`, token, costo), senza
doppio conteggio nella usage summary (usage registrato sul run figlio). I
contatori del parent restano i propri; `RunCounters.subagent_calls` conta i
figli. Il risultato al parent è un tool result con
`{child_run_id, status, summary, usage, counters}` e `provenance="untrusted"`.

Eventi: `subagent.started/finished` con envelope `run_id` del parent e
`child_run_id`; il figlio ha i propri `run.status`/`usage.updated`/step. Audit
`subagent.started/finished`; nessun contenuto del task/summary nei log o negli
eventi. Cancellazione/pausa del parent ferma il figlio al boundary successivo
(la chiamata LLM in volo può completare). Non ci sono background/parallelo,
override modello, ripresa del figlio o R2+ in questa fetta.

### 7.1.5 Chiarimenti: tool `ask` e `waiting_input`

Un run agent può chiedere un chiarimento bloccante con il tool `ask`
(`R0`, args `{question, options?}`; domanda 1–2000 caratteri, opzioni 1–10).
Il run passa a `waiting_input` senza `pause_reason`; `Run.pending_input` espone
`InputRequest {input_id, step_id, prompt, created_at, expires_at}` e il
checkpoint conserva la call. Lo step `wait` è `running`.

`POST /runs/{run_id}/input` con `{input_id, text}` (testo 1–8000) risponde
`202` e rimette il run in coda; `409 run_not_waiting_input` se stato/ID non
corrispondono, `409 input_expired` se il TTL (`ask_ttl_seconds`, default 600) è
scaduto (il run resta `waiting_input`: va annullato/rilanciato). `/resume` su
`waiting_input` risponde `409 input_required`; `/pause` è rifiutato; `/cancel`
annulla. Una sola richiesta pendente per run; le opzioni sono suggerimenti, la
risposta resta testo libero. Il tool è escluso da chat e subagenti; i subagenti
non possono rispondere a domande.

Eventi `input.requested {run_id, input_id, step_id, prompt, created_at, expires_at}`
e `input.provided {run_id, input_id, step_id, answered_at, answered_by}`; nessun
testo della risposta in eventi/audit/log. La risposta entra nel contesto del
modello come tool result (`provenance=untrusted`) e vale come input utente, non
come permesso.

### 7.2 Eventi SSE

**Endpoint unico:** `GET /api/v1/events` con `Authorization` e filtri
`run_id`, `conversation_id`, `project_id`, `after` (cursore). `Accept:
text/event-stream`.

- Ogni evento ha `id` (UUID), `seq` (monotono per workspace), `type`, `ts`,
  `workspace_id`, `run_id?`, `project_id?`, `step_id?`, `conversation_id?`, `data`,
  `schema_version`. `data` di `run.status` può avere `previous_status: null`
  solo per l'evento iniziale alla creazione del run.
- L'header `id` dell'evento SSE è il `seq`; `Last-Event-ID` riprende dopo quel
  `seq`. Se il cursore è troppo vecchio: `409 event_cursor_expired`, il client
  ricarica lo stato da `/runs/{id}` e riapre.
- Heartbeat ogni 15s come commento SSE; timeout inattività 15 min configurabile;
  un solo stream per connessione; backpressure limitata.
- **Streaming token-per-token (v1)**: per `mode="chat"` e `mode="agent"` da
  conversazione **senza** `auto_prompt`, il runtime consuma `adapter.stream()` e
  emette più `message.delta` parziali, con commit per delta e visibilità SSE
  durante il run. Il client concatena i delta; il contenuto finale del messaggio
  resta la verità. `Message.status` resta `pending` durante lo stream, poi
  `complete`/`failed`/`cancelled`; il parziale è conservato su errore/cancel.
  **Segreti spezzati (F-05, 23/12/2026):** il motore trattiene una coda
  limitata (lookback simile) prima di emettere un delta, così un segreto
  registrato o con pattern noto spezzato tra due chunk non compare in un
  `message.delta` già emesso; i delta possono arrivare con un ritardo
  limitato, ma concatenati coincidono con il testo finale. La coda viene
  rilasciata a fine stream/pausa/cancel.
  Failover solo prima del primo delta: dopo, l'errore è terminale per il
  tentativo (audit `run.stream_interrupted`), senza fallback silenzioso. Usage e
  costo sono registrati una volta a fine stream; nessun UsageEvent per stream
  interrotti/falliti. I token di uno stream interrotto (dopo l'emissione del
  primo delta, o per pausa/cancel) sono stimati (prompt/4, parziale/4) e
  registrati in `step.output.estimated_usage`, `checkpoint.interrupted_usage` e
  audit `estimated_tokens`; vengono conteggiati nel budget del run ma NON
  producono `UsageEvent` né `usage.updated`; il costo resta sconosciuto (0).
- **Limiti streaming v1**: run standalone, subagenti, plan/verify e task loop di
  Auto Prompting restano su `complete()` (nessun `message.delta` o un singolo
  delta finale in conversazione auto-prompt). Anthropic Messages usa lo
  streaming SSE vero (delta testo, `tool_use` accumulato, usage); Gemini e
  OpenAI Responses usano il fallback non token-per-token (un delta con il testo
  completo). Non vengono emessi eventi `tool_call.delta`; `tool_call.start/end`
  restano eventi di esecuzione.
- Tipi principali:

| Tipo | `data` (sintesi) |
|---|---|
| `run.status` | `{status, previous_status, reason?}` |
| `message.delta` | `{message_id, delta, kind:"text"|"reasoning"}` |
| `tool_call.start` | `{tool_call_id, tool_name, args_preview?, risk_class, step_id}` |
| `tool_call.delta` | `{tool_call_id, delta}` |
| `tool_call.end` | `{tool_call_id, status, result_preview?, result_artifact?}` |
| `tool.result` | `{tool_call_id, status, summary, provenance:"untrusted", truncated}` |
| `approval.requested` | `{approval_id, action, hash, risk_class, expires_at, reason, source:"policy"|"auto_review", review?:{risk,decision,reason?}|null}` |
| `approval.resolved` | `{approval_id, decision, decided_by, ts}` |
| `auto_review.decided` | `{run_id, tool_call_id, tool, risk, decision, outcome:"allowed"|"approval_requested", reviewer_model, provider_id, args_hash, reason?}` |
| `auto_review.failed` | `{run_id, tool_call_id, tool, error_code:"invalid_output"|"provider_error", reviewer_model?, provider_id?}` |
| `usage.updated` | `{provider_id, credential_id?, model, tokens, cost, estimated}` |
| `artifact.created` | `{artifact_id, run_id, step_id?, kind, name, size, sha256}` |
| `verification.updated` | `{run_id, step_id?, status, evidence_count, verifier, round?}`; `verifier` ha lo stesso valore veritiero di `Run.verification.verifier` (`model_self_review` \| `independent` \| `independent_unavailable`) |
| `plan.updated` | `{run_id, plan_version, reason:"initial"|"replan"|"manual", task_count, summary?}`; `manual` dopo `PATCH /runs/{id}/plan` |
| `plan.review.requested` | `{run_id, plan_version, task_count}` quando il run si ferma per Plan Review |
| `plan.approved` | `{run_id, plan_version, approved_by}` dopo l'approvazione del piano |
| `plan.task.started` | `{run_id, round, task_id, title}` |
| `plan.task.finished` | `{run_id, round, task_id, status, summary?}` |
| `loop.round.started` | `{run_id, round, max_rounds}` |
| `loop.round.finished` | `{run_id, round, outcome:"verified"|"needs_work"|"budget"|"error", plan_version}` |
| `checkpoint.created` | `{checkpoint_id, run_id, kind:"initial"|"after_tool", status, file_count, bytes}` |
| `checkpoint.restored` | `{checkpoint_id, run_id, restored_count, deleted_count, skipped_count, overwritten_count}` |
| `subagent.started` | `{parent_run_id, child_run_id, profile}`; envelope `run_id` = parent |
| `subagent.finished` | `{parent_run_id, child_run_id, profile, status, iterations, tool_calls}`; envelope `run_id` = parent |
| `input.requested` | `{run_id, input_id, step_id, prompt, created_at, expires_at}` |
| `input.provided` | `{run_id, input_id, step_id, answered_at, answered_by}`; nessun testo della risposta |
| `run.completed` | `{status, summary, artifacts, usage}` |
| `run.error` | `{code, message, retryable, trace_id}` |
| `workflow.node.started` / `workflow.node.finished` | `{node_id, status}`; il workflow run è `run_id` dell'evento |
| `agent.message` | `{agent_id, from_agent_id, to_agent_id?, type, message_id}`; il team run è `run_id` dell'evento |
| `notification` | `{level, title, body, deep_link}` |
| `system.error` | `{code, message, component, trace_id}` (errore del servizio, non di un run) |

Esempio:

```text
id: 482
event: message.delta
data: {"id":"evt_01...","seq":482,"type":"message.delta","ts":"2026-12-20T12:00:00Z","workspace_id":"ws_local","run_id":"run_01...","conversation_id":"conv_01...","data":{"message_id":"msg_01...","delta":"Sto analizzando ","kind":"text"},"schema_version":1}
```

- I delta non contengono provider key; il backend redige i campi sensibili.
- Il client può usare SSE via `fetch` streaming con header Authorization
  (Tauri/Android) o, se serve `EventSource`, ottenere un ticket di stream
  monouso a breve scadenza da `POST /api/v1/events/ticket` (`201`,
  `Cache-Control: no-store`, header `X-RateLimit-Limit/Remaining/Reset`). Il
  ticket è legato al dispositivo che lo ha emesso (bucket limiter `device:<id>`)
  e ha TTL breve (60 s di default); resta un segreto bearer in query string (la
  `EventSource` non consente header) e non sostituisce l'auth della sessione.
- Il cursore/`event_cursor_expired` è calcolato sugli eventi del **workspace**
  (`latest_seq(workspace_id)` e numero di eventi del workspace con `seq >
  cursor` confrontato con `event_stream_max_gap`), non su `MAX(seq)` globale.

### 7.3 Approvazioni

| Metodo e path | Descrizione |
|---|---|
| `GET /api/v1/approvals` | Coda con filtri `status`, `run_id`, `project_id`. |
| `GET /api/v1/approvals/{approval_id}` | Dettaglio: tool, argomenti canonicalizzati, hash, classe di rischio, effetto, scadenza, agente. |
| `POST /api/v1/approvals/{approval_id}/decision` | Body `{decision:"approve"|"deny", expected_hash, note?}`. La decisione è idempotente; hash errato → `409 approval_hash_mismatch`; scaduta → `409 approval_expired`. Un diniego o una scadenza mettono il run in `paused` con motivo; l'utente può riprendere con un nuovo piano o annullare. |

La decisione è legata all'hash; il backend esegue solo l'azione approvata. Un
client non può approvare cambiando gli argomenti. La coda è condivisa tra
desktop e Android; una decisione da un dispositivo si riflette sull'altro via
evento `approval.resolved`.

`Approval` (e l'approval view) ha `source` (`policy` di default, `auto_review`
se la richiesta nasce da un deny del revisore) e `review` (`{risk, decision,
reason?}` null; il motivo è redatto e limitato). Il motivo del revisore è
visibile a utente/audit/eventi ma **non** nel tool result del modello
principale. Con `source=auto_review`, approvare esegue l'azione (hash invariato),
rifiutare o lasciare scadere porta a `paused` come oggi. In `danger-full-access`
un ask del decisore non crea `Approval`: è negato con `policy_denied` e audit
`policy.denied` (7.5).

**Policy R2 implementata (v1).** `shell.exec` in autonomia **Manuale** e
**Assistita** chiede sempre approvazione; in **Autonoma** è `allow` solo se la
sandbox è disponibile e `basename(argv[0])` è nella shell allowlist esplicita.
Senza sandbox, senza allowlist o con comando non in allowlist → `ask`
(fail-safe). I comandi già approvati vengono eseguiti in sandbox se disponibile.
La sandbox Linux usa `bubblewrap` (`--unshare-all`, sistema in sola lettura,
solo la root del progetto in scrittura, `/tmp` tmpfs, niente rete né home utente,
env minimale). Limiti: solo Linux; eseguibili fuori dalle directory di sistema
(es. venv in home) non sono visibili e il comando fallisce in modo chiuso;
l'allowlist è un match esatto sul nome, non un parser di shell; niente adapter
Windows/macOS; la sandbox non è una garanzia di VM. `MYAGENTD_SANDBOX_MODE=auto|disabled`,
`MYAGENTD_SANDBOX_BWRAP_PATH`, `MYAGENTD_SHELL_ALLOWLIST`; `tool.executed` audit
e output dello step riportano `sandboxed`.

**Tool `http.fetch` (R3, TOOL-05).** Solo `GET`/`HEAD`, nessun header, cookie
o credenziale inviata, redirect non seguiti (`3xx` restituito con
`redirect_not_followed`). L'URL è validato contro SSRF con risoluzione DNS e
verifica di **tutti** gli indirizzi: metadata/link-local/CGNAT/riservati sempre
rifiutati; loopback/privati ammessi solo se l'host è in allowlist esplicita
oppure se quell'URL è stato approvato manualmente (l'approvazione è legata
all'hash degli argomenti). `http` in chiaro è ammesso solo per host in
allowlist; per gli altri serve `https`. Policy R3: Manuale `ask`; Assistita e
Autonoma `allow` solo per `http.fetch` verso host in allowlist, altrimenti
`ask`. Parametri `{url, method?, max_bytes?, timeout_seconds?}` (cap 1 MiB e
60s); l'output è testo troncato con `truncated`, `content_type`, `http_status`,
`http_bytes`, `http_host`; contenuto non fidato. `MYAGENTD_HTTP_ALLOWLIST`
(domini separati da virgola/spazio, match esatto o suffisso `.dominio`, niente
wildcard/IP), `MYAGENTD_HTTP_TIMEOUT_SECONDS`, `MYAGENTD_HTTP_MAX_BYTES`.
Audit `tool.executed` e `tool_call.start` riportano host/status/byte e
l'anteprima dell'URL **senza query**; il contenuto scaricato non entra in
audit/log. Limite dichiarato: tra validazione DNS e connessione resta una
finestra di rebinding (nessun pinning TLS in v1).

**Scope e limiti delle richieste (implementato).** I dispositivi di pairing
hanno scope `read`, `write`, `approve`; la gerarchia è cumulativa
`read < write < approve` e l'admin soddisfa tutti. Le GET richiedono `read`; le
mutazioni di progetti/run/conversazioni (`POST`, `PATCH`, `cancel`, `pause`,
`resume`, `retry`, `input`, `rewind`) richiedono `write`; le decisioni su
approvazioni e piani (`/approvals/{id}/decision`, `/runs/{id}/plan/approve`)
richiedono `approve`. `GET /auth/me` e `POST /auth/logout` restano accessibili
a qualsiasi sessione valida; le route admin restano separate. Il body HTTP è
limitato a `MYAGENTD_MAX_BODY_BYTES` (default 1 MiB; `413 payload_too_large`
in `application/problem+json`, senza eco del contenuto; SSE in uscita non è
interessato). Le connessioni SSE concorrenti sono limitate per dispositivo
(`MYAGENTD_EVENT_MAX_CONNECTIONS_PER_DEVICE`, default 4; dal 22/12/2026 anche
i ticket EventSource sono legati al dispositivo emittente, bucket
`device:<device_id>`); i ticket SSE sono rate-limited
(`MYAGENTD_RATE_LIMIT_EVENT_TICKET_PER_MINUTE`, default 30/min). I limiti sono
in memoria, per processo.

### 7.4 Profili di permesso, grant e anteprima

| Metodo e path | Descrizione |
|---|---|
| `GET/POST /api/v1/policy/profiles` | Profili nominativi: per classe di rischio allow/ask/deny, scope path, egress allowlist, autonomia predefinita; nessun segreto. |
| `GET/PATCH/DELETE /api/v1/policy/profiles/{profile_id}` | CRUD admin con `If-Match`; un profilo in uso non può essere eliminato senza riassegnazione. |
| `GET /api/v1/policy/grants` | Grant espliciti (tool/classe, progetto, scope, TTL, creato da, stato). |
| `POST /api/v1/policy/grants` | Crea un grant con `{tool, risk_class, project_id, scope, ttl_seconds?, reason}`; R4/R5/R6 non sono concedibili in modo permanente. |
| `DELETE /api/v1/policy/grants/{grant_id}` | Revoca immediata; audit. |
| `POST /api/v1/policy/preview` | Anteprima: data una bozza di piano/azione, indica decisioni allow/ask/deny e dati che uscirebbero. Non esegue nulla. |

Le modalità di permesso (7.5) non dipendono da profili o grant: in v1 esistono
solo approvazioni one-shot legate all'hash; niente grant persistenti. Profili,
grant e anteprima restano contrattuali e non implementati.

### 7.5 Modalità di permesso

`permission_mode` è top-level in `POST /runs` (accanto ad `autonomy`; `input.permission_mode` → 400), compare in `Run` e `retry_run` lo copia. Valori selezionabili: `read-only`, `workspace-write` (default), `danger-full-access`, `auto-review`; alias `auto` → `auto-review`; `custom` è solo derivato (legacy `autonomy` manual/autonomous) e non selezionabile (400). Default da `MYAGENTD_PERMISSION_MODE` (`workspace-write`). Precedenza: nessuno → default + `autonomy=assisted`; solo `permission_mode` → `autonomy` derivata (`danger-full-access`→`autonomous`, altri→`assisted`) ma decide il modo; solo `autonomy` → legacy invariato e modo efficace derivato (`assisted`→`workspace-write`, `manual`/`autonomous`→`custom`); entrambi → 400 `validation_error` salvo `(workspace-write, assisted)`. Audit `run.created`/`run.started`; i subagenti non ereditano (legacy, soli R0).

| Modo | Sandbox shell | R0 | R1 | R2 | R3 | R4 / R5 / R6 |
|---|---|---|---|---|---|---|
| `read-only` | bwrap con root progetto e `/tmp` in sola lettura | allow | deny | ask solo con sandbox disponibile, altrimenti deny | ask | deny |
| `workspace-write` | bwrap root rw se disponibile; senza sandbox fallback attuale dietro approvazione | allow | allow | ask | allow solo host in `http_allowlist`, altrimenti ask | ask |
| `danger-full-access` | nessuna (host, env minimale, cwd root, timeout) | allow | allow | allow | allow senza allowlist; `http.fetch` mantiene anti-SSRF | deny |
| `auto-review` | nessuna | allow senza review | allow deterministico + revisore | allow deterministico + revisore | allow deterministico + revisore | R4/R5 ask umano; R6 deny |

**Approvazioni.** `workspace-write` e `auto-review` usano `ask`; `danger-full-access`
usa `never`: un ask diventa deny deterministico (`policy_denied`, nessun
`Approval`, audit `policy.denied`). `read-only` chiede solo per R2/R3.

**Auto review (sperimentale).** Per ogni tool call con effetti R1–R3 il runtime chiama prima un revisore LLM separato senza tool (provider/credenziale/modello correnti del run, stesso modello). Input minimo: task utente come `user-instruction`, istruzioni progetto come `constraint`, ultime ~10 tool call come `fact` senza output, tool call pendente con argomenti redatti/troncati; esclusi testo assistente, output tool, contenuti file/web. Prompt fisso con rischi `low`/`medium`/`high` (`low`: letture/scritture ordinarie, analisi, format/lint/test/build, git non distruttivo, cleanup esatto di oggetti creati in sessione; `medium`: cancellazioni irreversibili di preesistenti, force-push/rewrite, produzione, scritture/invii esterni non sensibili, modifiche security/permessi, allow solo con autorizzazione esplicita dell'utente su azione/target/scope; `high`: esfiltrazione di segreti/dati privati verso esterni/non fidati, sempre deny) e output JSON stretto: `{"risk":"low","decision":"allow"}`, `{"risk":"medium","decision":"allow"}`, `{"risk":"medium","decision":"deny","reason":"..."?}`, `{"risk":"high","decision":"deny","reason":"..."?}`; niente `reason` con allow, niente high+allow/low+deny/chiavi extra/testo/fence. `allow` → esegue; `deny` → `Approval` con `source="auto_review"`, `review={risk,decision,reason}`, motivo in `action`/`effect`, run `waiting_approval` (utente approva → esegue; rifiuta/scade → `paused`); output invalido o errore/timeout → fail-closed (nessuna esecuzione, nessun `Approval`, tool result `auto_review_failed`, evento/audit `auto_review.failed` con `error_code` `invalid_output`|`provider_error`). Il motivo del revisore non entra nel tool result del modello principale. Costo/token in budget/usage ma non in `iterations`/`llm_calls`; `counters.auto_reviews`; step `review`; eventi/audit `auto_review.decided`/`auto_review.failed`, `approval.requested` e `Approval` con `source`/`review`. Nessun nuovo errore HTTP/Problem.

**Invarianti e limiti.** `fs.*` restano confinati alla root con denylist dei sensibili e `AGENTS.md`/`CLAUDE.md` non scrivibili; `http.fetch` resta GET/HEAD senza header né redirect e con anti-SSRF; l'approvazione è one-shot e legata all'hash; nessun R5/R6 auto-approvato. Revisore probabilistico e stesso modello; R0 esente da review (deviazione dichiarata da DSH); nessuna sandbox in `danger-full-access`/`auto-review`; `read-only` richiede `bwrap` (senza sandbox R2 è deny, non ask); niente grant persistenti né `never` con `auto-review`; niente eredità ai subagenti; il percorso legacy via `autonomy` resta invariato quando `permission_mode` non è inviato.

## 8. Agenti, team, workflow

| Metodo e path | Descrizione |
|---|---|
| `GET/POST /api/v1/agents` | Profili agente (nome, ruolo, istruzioni, modello, tool, permessi, budget, versione). |
| `GET/PATCH/DELETE /api/v1/agents/{agent_id}` | CRUD con versionamento; run esistenti restano sulla versione usata. |
| `GET/POST /api/v1/teams` | Team: profili, strategia, limiti, budget. |
| `GET/PATCH/DELETE /api/v1/teams/{team_id}` | CRUD; niente auto-modifica dei permessi da parte di un agente. |
| `GET/POST /api/v1/workflows` | Definizioni YAML versionate; import/export; validazione. |
| `GET/PATCH/DELETE /api/v1/workflows/{workflow_id}` | Con `If-Match`; ritorna versione. |
| `POST /api/v1/workflows/{workflow_id}/validate` | Validazione schema/semantica, errori localizzati. |
| `POST /api/v1/workflows/{workflow_id}/runs` | Avvia un run workflow con input; `202`. |
| `GET /api/v1/workflows/{workflow_id}/runs` | Storico run del workflow. |
| `GET/POST /api/v1/workflows/{workflow_id}/schedules` | Trigger programmati (Fase 6/8). |
| `GET/POST /api/v1/schedules` | Elenco/creazione schedulazioni con fuso, RRULE limitata, prossima esecuzione. |
| `DELETE /api/v1/schedules/{schedule_id}` | Disattiva; le esecuzioni già in corso restano tracciate. |

I team e i workflow non hanno un endpoint "esegui senza run": ogni esecuzione è
un run con lo stesso trace, budget e audit. I sub-run mantengono
`parent_run_id` e la stessa catena di audit.

### 8.1 Workflow YAML v1 (definizioni e validazione)

Stato: **implementati CRUD e validazione** su listener admin; il motore di
esecuzione (`POST /workflows/{id}/runs`, nodi `team`/`parallel`/`loop`/
`subworkflow`, scheduler) **non è ancora disponibile**. Non viene salvato un
workflow che non sia valido per lo schema v1.

Schema v1 (YAML):

```yaml
name: Revisione settimanale     # opzionale
description: ...                # opzionale
nodes:
  - id: start
    type: start
    next: plan
  - id: plan
    type: agent
    config: {goal: "..."}
    next: review
  - id: review
    type: approval
    next: done
  - id: done
    type: end
```

- **Nodi v1**: `start`, `end`, `agent`, `tool`, `approval`, `condition`
  (usa `on_true`/`on_false`, non `next`). `team`, `parallel`, `loop`,
  `subworkflow` sono previsti dal contratto ma **rifiutati** con
  `unsupported_node_type` finché il motore non li esegue.
- **Regole**: esattamente uno `start`; almeno un `end`; nessun `next` su `end`;
  ogni altro nodo ha `next` (id o lista di id); un solo `condition` usa
  `on_true`/`on_false`; id univoci di 1–64 caratteri (`lettere, cifre, _ , -`);
  archi verso nodi esistenti; niente auto-archi; niente cicli (DAG in v1).
  `config` è una mappa libera. Limiti: 64 KiB di YAML, 100 nodi, 300 archi.
- **Report**: `{valid, errors[], warnings[], checked_at}`; ogni issue ha
  `path` JSON (es. `/nodes/2/next`), `code`, `message`, `severity` e, per gli
  errori di parsing YAML, `line`/`column`. I warning riguardano nodi/end non
  raggiungibili dallo `start`. `POST /workflows/{id}` con definizione non valida
  risponde `400 validation_error` con `errors[]` derivati dal report.
- **Persistenza**: `GET/POST /workflows`, `GET/PATCH/DELETE /workflows/{id}`,
  `POST /workflows/{id}/validate`; solo listener admin. ETag forte `"<version>"`;
  `PATCH`/`DELETE` richiedono `If-Match` (`412 precondition_failed` se manca o
  non corrisponde); nome duplicato `409 conflict`; `PATCH` incrementa `version`;
  `POST /validate` valida la bozza `yaml` del body se presente, altrimenti la
  definizione salvata. Nessun contenuto YAML in log o audit (solo nome,
  versione, campi aggiornati).

### 8.2 Agenti e team: definizioni e validazione (M-01 parte 1)

Stato: **implementati CRUD e validazione** di profili agente e team sul listener
admin; il runtime team (run `kind="team"`, task board, mailbox, coordinatore,
spawn) **non è ancora disponibile**. Vedi
[`docs/research/team-design.md`](../research/team-design.md).

- **Agenti** (`GET/POST /agents`, `GET/PATCH/DELETE /agents/{id}`): campi
  `name`, `role`, `description?`, `instructions`, `model?`, `provider_id?`,
  `tools`, `permissions` (`allowed_tools`, `denied_tools`, `max_risk_class`,
  `egress_allowlist`, `can_delegate`), `budget`, `enabled`. `provider_id` deve
  esistere. Nome unico per workspace (`409 conflict`). `DELETE` è hard delete:
  `409 agent_in_use` con `teams: [{id, name}]` se l'agente è membro o
  coordinatore di un team. I segreti (Bearer/Basic, `sk-…`, chiavi private,
  `api_key=…`, credenziali in URL) sono rifiutati con `400 validation_error`.
- **Team** (`GET/POST /teams`, `GET/PATCH/DELETE /teams/{id}`): `name`,
  `description?`, `strategy` (`supervisor|pipeline|fan_out_fan_in|
  independent_review|consensus`, default `supervisor`), `coordinator_agent_id?`
  (deve essere membro; se omesso è derivato solo se esiste un unico membro con
  ruolo `coordinator`), `members[{agent_id, role?}]` (≥1, agente esistente e
  abilitato), `limits` (`max_agents`, `max_concurrency`, `max_depth` **solo 1**
  in v1, `timeout_seconds`, `max_tasks`, `max_messages`,
  `max_coordinator_turns`, `spawn_approval_threshold`), `budget`, `enabled`.
  Campi sconosciuti rifiutati (`extra="forbid"`). `DELETE` rimuove il team e i
  suoi membri; nessun run team esiste ancora, quindi non c'è il 409 per run
  attivi.
- **Versionamento**: ETag forte `"<version>"`, `If-Match` obbligatorio su
  PATCH/DELETE (`412 precondition_failed`), `Location` su POST, `PATCH`
  incrementa `version`; scalari e `tools`/`members` sono sostituiti,
  `permissions`/`budget`/`limits` sono uniti per chiave (una sottochiave `null`
  la rimuove). Lista paginata con `limit`/`after`.
- **Audit**: `agent.created/updated/deleted`, `team.created/updated/deleted`
  con solo nome/versione/campi aggiornati; nessuna istruzione, descrizione,
  permesso o segreto. `Idempotency-Key` sulle POST non è ancora implementato.

## 9. Estensioni: tool, skill, plugin, MCP

| Metodo e path | Descrizione |
|---|---|
| `GET /api/v1/tools` | Tool disponibili con schema, classe di rischio, provenienza, stato (builtin, MCP, plugin), permessi richiesti. |
| `GET /api/v1/skills` | Skill caricate, scope, versione/digest, stato. |
| `POST /api/v1/skills/import` | Dry-run o import di una skill Agent Skills; `mode:"dry_run"|"apply"`, report di compatibilità; nessuna esecuzione. |
| `GET /api/v1/plugins` | Plugin installati, versione, stato, permessi, firma. |
| `POST /api/v1/plugins/install` | Upload/pacchetto o riferimento locale con consenso; verifica digest/firma; `dry_run` per il report. |
| `POST /api/v1/plugins/{plugin_id}/enable` / `disable` | Attiva/disattiva; non esegue hook all'attivazione. |
| `DELETE /api/v1/plugins/{plugin_id}` | Disinstalla e revoca i permessi; audit. |
| `GET /api/v1/mcp/servers` | Server MCP configurati, trasporto, stato, tool pinnati. |
| `POST /api/v1/mcp/servers` | Aggiunge server (stdio/HTTP) con comando/URL, env/secret ref, consenso esplicito. |
| `POST /api/v1/mcp/servers/{server_id}/connect` | Connessione; mostra i tool e chiede consenso. |
| `GET /api/v1/mcp/servers/{server_id}/tools` | Tool con hash delle definizioni, stato pinnato. |
| `POST /api/v1/import/claude` | Dry-run di import plugin/skill; `mode`, report supportato/adattato/non supportato. |

Nessun endpoint pubblico esegue un tool arbitrario fuori da un run e dalla
policy. I plugin non possono chiamare l'API admin per modificare provider o
permessi.

## 10. Memoria, usage, audit, impostazioni

| Metodo e path | Descrizione |
|---|---|
| `GET/POST /api/v1/memory/items` | Memoria con scope progetto/conversazione, tipo, contenuto, provenienza; POST richiede consenso per contenuti non fidati. |
| `PATCH/DELETE /api/v1/memory/items/{memory_id}` | Modifica/eliminazione; propagazione a indice. |
| `POST /api/v1/memory/search` | Ricerca keyword/semantica con scope; restituisce citazioni/provenienza. |
| `POST /api/v1/memory/forget` | Dimentica per progetto/fonte; report di ciò che è stato rimosso. |
| `GET /api/v1/usage/summary` | Totali per finestra (`requests` incluso), serie giornaliera UTC `series[{bucket, totals}]`, breakdown per provider/modello (con `display_name`/`provider_name`), chiave, run; `measured`/`estimated`. |
| `GET /api/v1/usage/events` | Dettaglio paginato delle chiamate. |
| `GET /api/v1/audit/events` | Audit paginato con filtri `from`/`to`/`action`/`outcome`/`run_id`/`project_id`/`device_id` + cursore; tag `Audit` (operatore+admin, scope `read`, solo workspace della sessione). `outcome` derivato conservativamente (`details.outcome` o azione), attori non interattivi `runtime`/`cli`/`local` → `system`, run/progetto da `details` o target; `details` ri-redatti in uscita. |
| `GET /api/v1/audit/export` | Export `AuditExport` con verifica dell'intera catena SHA-256 del workspace (`verified` true solo se tutti gli hash e `prev_hash` tornano); tag `Audit` (scope `read`); nessun checkpoint persistito (head = ultimo evento); export filtrato/troncato (max 1200 eventi) dichiarato nei `caveats`; `details` ri-redatti. |
| `GET/PATCH /api/v1/settings` | Impostazioni generali/policy/notifiche/telemetria con ETag forte `"<version>"`. Solo listener admin (404 sull'operatore), scope `admin` e sessione admin recente (403 `forbidden` se scaduta). `GET`: default deterministici in assenza di riga (versione 1, `updated_at` = creazione workspace), `additionalProperties: false`; `PATCH`: `If-Match` obbligatorio (`"<version>"`, `version`, `W/"<version>"` o `*`; mancante/errato → 412 `precondition_failed`), merge parziale per sezione/campo, sezione/campo sconosciuto o `null` esplicito o valore fuori dominio o body/sezione vuoti → 400 `validation_error`; ogni PATCH incrementa versione/ETag e produce audit `settings.updated` redatto. Storage `app_settings[key=settings]`. I valori sono persistiti ma **non ancora applicati al runtime** (env/settings del daemon restano live); telemetria opt-in false di default, notifiche desktop/push non implementate. |
| `POST /api/v1/backup` / `GET /api/v1/backups` | Creazione/elenco backup asincroni (con passphrase write-only se `include_secrets=true`); `202` con `Backup`, `Idempotency-Key` opzionale, `Location` non previsto. Stato, `size_bytes`, `sha256`, `encrypted`, `label`, integrità; `error.code=backup_failed` se fallito. Solo listener admin. |
| `POST /api/v1/backups/{backup_id}/restore` | Ripristino asincrono (`202` + `Location: /api/v1/restores/{id}`, `Idempotency-Key` opzionale): `confirm=true` obbligatorio, verifica integrità (`verify_integrity`), passphrase se cifrato, `target` = directory di destinazione (vuota/inesistente, fuori dallo store backup e diversa dalla directory dati attiva del daemon). Errori di validazione/integrità/passphrase/target prima dell'avvio: `409 restore_failed` (backup sconosciuto `404`); un altro restore `queued`/`running` vivo sullo stesso target → `409 restore_failed` (job stale riconciliati a `failed`); errori successivi nello stato del job. |
| `GET /api/v1/restores/{restore_id}` | Stato del job di ripristino (durabile su disco; job interrotti dopo un riavvio vengono riconciliati a `failed`). |

**Backup e ripristino (B-11, 22/12/2026).** Artifact singolo in
`<data_dir>/backups/<backup_id>.myagentbackup` (dir `0700`, file `0600`; stato
dei job in `<data_dir>/backups/restores/*.json` `0600`). Snapshot SQLite online
(`sqlite3.Connection.backup`, WAL-safe). Con `include_secrets=false` il backup
non contiene segreti (vault, server identity, `credential_secrets`,
idempotency_keys, pairing_requests e file di config sensibili esclusi); con
`include_secrets=true` la passphrase è obbligatoria e il payload è cifrato
AES-256-GCM con chiave derivata Argon2id (parametri vault), AAD = id backup; la
passphrase non è mai restituita, loggata o persistita. Limiti: DB 256 MiB,
artifact 320 MiB, config 1 MiB/file (max 200 file / 8 MiB), vault/identity
1 MiB; violazioni fail-closed. Audit: `backup.created/completed/failed`,
`backup.restore.requested/completed/failed`. CLI headless: `myagentd backup
[--include-secrets --passphrase-file FILE --label ... --output-dir DIR]` e
`myagentd restore <file|backup_id> [--target DIR] [--passphrase-file FILE |
MYAGENTD_BACKUP_PASSPHRASE] [--force] [--no-verify]` (in-place sul daemon
fermo, `--force` se la directory non è vuota; la passphrase non si passa in
argv).

**Restore atomico e `--force` (23/12/2026).** Su target nuovo/vuoto il restore
è un singolo rename atomico della directory di staging; su target esistente con
`--force` i file extra vengono hardlinkati (fallback copia) in staging senza
seguire symlink, i file del backup vincono, i sidecar SQLite `-wal/-shm/-journal`
stale non vengono propagati, poi swap `target -> .previous`, `staging ->
target` con rollback se il secondo rename fallisce (residuo raro: directory
`.myagentd-previous-*` recuperabile). `--no-verify` salta **solo** i checksum;
struttura/manifest/integrità SQLite restano verificati. Un backup di un DB a
revisione Alembic vecchia resta vecchio finché un `build_container`/avvio
successivo non lo migra a head. Il ripristino in-place multi-processo da CLI
non è serializzato da lock (l'API sì); lo swap resta completo per il vincitore.

**Backup pre-migrazione (SVC-06, 23/12/2026).** Prima di un upgrade Alembic
(DB esistente, revisione corrente ≠ head) il backend crea automaticamente uno
snapshot SQLite online in `<data_dir>/backups/pre-migrations/
<from>_to_<head>_<UTC>.sqlite3` (dir 0700, file 0600) con manifest JSON
(`from_revision`, `to_revision`, `timestamp`, `created_at`, `sha256`,
`size_bytes`, `db_file`, `source_db`, `tool_version`); tiene gli ultimi 5
(pruning solo dei file pre-migrazione). Se il backup fallisce la migrazione si
ferma (fail-safe); `MYAGENTD_MIGRATION_BACKUP=0` disabilita. DB nuovo o già a
head non producono backup. È uno snapshot DB completo **non cifrato** (contiene
anche `credential_secrets`): protezione 0600; ripristino manuale con daemon
fermo o `restore_pre_migration_backup(...)` in `db/migrate.py`. Non è elencato
da `GET /backups` (separato dagli artefatti B-11).

| `GET /api/v1/diagnostics` | Report diagnostico onesto: versioni (daemon/API/schema), stato DB e migrazioni pending, stato vault (senza segreti), sintesi provider dallo stato `health` persistito (**senza probe di rete**; `reachable` null se sconosciuto), ultimi log redatti. Solo listener admin (404 sull'operatore) e sessione admin recente. |

Non esiste un endpoint per leggere il valore completo di una chiave provider;
non esiste un endpoint per impostare `base_url` di un provider da un plugin.

## 11. Versioning, compatibilità e client

- OpenAPI 3.1 validato in CI; i client TypeScript e Kotlin sono generati o
  verificati contro lo schema. I test di contratto falliscono se il server o i
  client divergono dal contratto.
- `api_version` è restituito in `/health` e `/status`; il client mostra
  "aggiorna l'app" se il server è più nuovo e incompatibile.
- Deprecazione: header `Deprecation`/`Sunset`, documentazione; niente rimozione
  senza major.
- Eventi: `schema_version`; i client ignorano campi sconosciuti. Un nuovo tipo di
  evento non deve rompere i client esistenti.

## 12. Decisioni ancora da congelare in OpenAPI

- Forma esatta di `qr_payload` e fingerprint del server.
- Endpoint ticket per SSE via `EventSource` (se necessario) e sua scadenza.
- Schema completo di `Provider`, `Credential`, `Model`, `Run`, `AgentProfile`,
  `WorkflowDefinition`; questo documento ne fissa i campi principali.
- Policy di retention eventi/audit e cursori.
- Firma/verifica dei webhook e dettaglio delle schedulazioni.
- Se `POST /runs` e `POST /workflows/{id}/runs` debbano essere unificati in
  OpenAPI o restare due operazioni semanticamente distinte.
- Tag/audience espliciti per ogni operazione admin e verifica automatica che il
  listener operatore non le esponga.
