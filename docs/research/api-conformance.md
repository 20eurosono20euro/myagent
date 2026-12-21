# Conformità API: contratto versionato vs implementazione `myagentd`

> **Data:** 21 dicembre 2026 · **Perimetro:** revisione read-only di
> `docs/api/contract.md`, `docs/api/openapi.yaml`, `services/myagentd/myagentd/api/**`
> e dei service/chiamate che producono le risposte. Nessuna modifica a codice o
> `docs/api`.
>
> **Metodo.** Confronto statico tra le 158 operazioni OpenAPI (116 path) e le
> route FastAPI registrate (78 operazioni), più probe con `TestClient` in
> directory temporanea (provider `fake`, nessuna rete, nessun segreto reale).
> Dove un campo non è prodotto dal service è stato verificato sia nel router sia
> nella risposta del service.

## Sintesi (top finding)

1. **Copertura:** 78 operazioni OpenAPI sono implementate, tutte presenti nello
   spec; **80 operazioni non esistono** nel codice. Il blocco UI principale
   (Conversation, Usage, Provider & chiavi) ha già l'ossatura HTTP, ma soffre di
   **drift di contratto** su status code, header e idempotenza.
2. **Status/header non conformi:** `POST /events/ticket` risponde `200` invece
   di `201`; `pause`/`resume`/`cancel` rispondono `200` invece di `202`;
   `Location` manca su `POST /runs` e `POST /runs/{id}/retry`; `ETag` manca su
   `GET /runs/{id}` e sulla risposta di `PATCH /runs/{id}/plan`.
3. **Idempotenza incompleta:** `POST /runs` e
   `POST /approvals/{id}/decision` richiedono `Idempotency-Key` in OpenAPI ma
   non la pretendono (la decisione la ignora del tutto); diverse POST con
   `Idempotency-Key` opzionale la ignorano e creano duplicati.
4. **Schema `Run` violato sui default:** il run appena creato espone
   `plan_version: 0` (OpenAPI: minimo 1, required) e
   `verification.checked_at: null` (OpenAPI: `date-time` non nullable). Anche
   l'evento iniziale `run.status` ha `previous_status: null`, non ammesso da
   `RunStatusEventData`.
5. **Gap specifici per la UI:** Usage non espone una serie temporale per il
   grafico 7g/30g/90g e i breakdown non hanno display name; Provider & chiavi
   richiede il listener admin (due base URL + step-up) e non espone budget/spesa
   a livello provider; Conversation non persiste i blocchi
   `tool_call`/`tool_result`/`artifact` in `Message.content`, quindi dopo un
   reload le card tool non sono ricostruibili dai messaggi (resta
   `/runs/{id}/trace`).

---

## 1. Endpoint

Legenda: **implementato** = `Sì` (route presente e risposta conforme salvo note),
`WIP` (presente ma supporta solo un sottoinsieme del contratto), `No` (assente).
Ascoltatore: `operatore + admin` = incluso in entrambe le app; `admin` = solo
listener admin, `404` sull'operatore.

### 1.1 Implementati (78 operazioni)

| Method | Path | Listener | Implementato | Note su request/response |
|---|---|---|---|---:|
| `GET` | `/approvals` | operatore + admin | Sì | Conforme. |
| `GET` | `/approvals/{approval_id}` | operatore + admin | Sì | Extra `decided_at` non in schema (i client lo ignorano). |
| `POST` | `/approvals/{approval_id}/decision` | operatore + admin | Sì | `Idempotency-Key` obbligatoria OpenAPI **non richiesta e ignorata**; idempotenza solo applicativa (stesso esito → stessa risposta); `200`. |
| `POST` | `/auth/bootstrap` | admin | Sì | `200`; `Idempotency-Key` opzionale gestita. |
| `POST` | `/auth/logout` | operatore + admin | Sì | `204`. |
| `GET` | `/auth/me` | operatore + admin | Sì | Conforme. |
| `POST` | `/auth/pairing/complete` | operatore + admin | Sì | `200`; `Idempotency-Key` obbligatoria gestita. |
| `POST` | `/auth/pairing/start` | admin | Sì | `201`; `Idempotency-Key` obbligatoria gestita. |
| `GET` | `/auth/pairings` | admin | Sì | Conforme. |
| `POST` | `/auth/pairings/{pairing_id}/cancel` | operatore + admin | Sì | `204`; `Idempotency-Key` opzionale gestita. |
| `POST` | `/auth/pairings/{pairing_id}/claim` | operatore + admin | Sì | `200`; `Idempotency-Key` obbligatoria gestita. |
| `POST` | `/auth/pairings/{pairing_id}/confirm` | admin | Sì | `204`; `Idempotency-Key` opzionale gestita. |
| `POST` | `/auth/refresh` | operatore + admin | Sì | `200`; `Idempotency-Key` opzionale gestita. |
| `POST` | `/auth/step-up` | admin | Sì | Conforme (`require_admin_actor`). |
| `GET` | `/checkpoints/{checkpoint_id}` | operatore + admin | Sì | Conforme. |
| `GET` | `/conversations` | operatore + admin | Sì | Conforme; `q` FTS, `project_id`, cursore. |
| `POST` | `/conversations` | operatore + admin | Sì | `201` + `Location`; `Idempotency-Key` opzionale OpenAPI **ignorata** (probe: stessa chiave → due conversazioni). |
| `DELETE` | `/conversations/{conversation_id}` | operatore + admin | Sì | `204`; `409 conflict` se run attivo. |
| `GET` | `/conversations/{conversation_id}` | operatore + admin | Sì | Conforme. |
| `PATCH` | `/conversations/{conversation_id}` | operatore + admin | Sì | Conforme (OpenAPI non prevede ETag). |
| `GET` | `/conversations/{conversation_id}/messages` | operatore + admin | Sì | Conforme come forma; il contenuto assistant è solo testo (vedi §2.3). |
| `POST` | `/conversations/{conversation_id}/messages` | operatore + admin | WIP | `202`; `Idempotency-Key` obbligatoria gestita. Solo blocchi `text`; rifiuta `attachments` e `agent_id`/`team_id`/`workflow_id`; `context_options` accettato ma ignorato. |
| `GET` | `/devices` | admin | Sì | Conforme. |
| `DELETE` | `/devices/{device_id}` | admin | Sì | `204`. |
| `POST` | `/devices/{device_id}/revoke` | admin | Sì | Alias, `204`. |
| `GET` | `/events` | operatore + admin | Sì | SSE conforme; envelope senza `step_id` e con `project_id` extra; nessun header `X-RateLimit-*`. |
| `POST` | `/events/ticket` | operatore + admin | Sì | **`200` invece di `201`** (OpenAPI); `Cache-Control: no-store` arriva dal middleware, non dal router. |
| `GET` | `/health` | operatore + admin | Sì | Conforme; `api_version` reale `"v1"` (esempi OpenAPI `"1"`). |
| `GET` | `/models` | operatore + admin | Sì | Campi obbligatori ok; mancano `cost_hint`, `pricing_source`, `pricing_as_of`; extra `provider_name`. |
| `POST` | `/models/refresh` | admin | Sì | **Solo admin (`404` sull'operatore) ma OpenAPI non lo tagga `admin`**; `Idempotency-Key` opzionale ignorata. |
| `GET` | `/openapi.json` | operatore + admin | Sì | Conforme: serve `docs/api/openapi.yaml`; disattivabile via config (`404`). |
| `GET` | `/projects` | operatore + admin | Sì | Conforme. |
| `POST` | `/projects` | operatore + admin | Sì | `201` + `ETag` + `Location`; `Idempotency-Key` opzionale ignorata. |
| `GET` | `/projects/{project_id}` | operatore + admin | Sì | Conforme; `ETag`. |
| `GET` | `/providers` | admin | Sì | Conforme. |
| `POST` | `/providers` | admin | Sì | `201` + `ETag` + `Location`; campo OpenAPI `secrets` rifiutato (`extra=forbid`); `Idempotency-Key` opzionale ignorata. |
| `DELETE` | `/providers/{provider_id}` | admin | Sì | `If-Match` (412), `204`. |
| `GET` | `/providers/{provider_id}` | admin | Sì | Conforme; `ETag` header + body. |
| `PATCH` | `/providers/{provider_id}` | admin | Sì | `If-Match` obbligatorio (412); `ETag`; `secrets` rifiutato. |
| `GET` | `/providers/{provider_id}/credentials` | admin | Sì | Conforme; `ETag` solo per-item, non header. |
| `POST` | `/providers/{provider_id}/credentials` | admin | Sì | `201` + `ETag` + `Location`; `Idempotency-Key` opzionale ignorata. |
| `DELETE` | `/providers/{provider_id}/credentials/{credential_id}` | admin | Sì | `If-Match` (412); `204`. |
| `PATCH` | `/providers/{provider_id}/credentials/{credential_id}` | admin | Sì | `If-Match` (412); `ETag`. |
| `POST` | `/providers/{provider_id}/credentials/{credential_id}/disable` | admin | Sì | `200` + `ETag`. |
| `POST` | `/providers/{provider_id}/credentials/{credential_id}/enable` | admin | Sì | `200` + `ETag`. |
| `POST` | `/providers/{provider_id}/credentials/{credential_id}/probe` | admin | Sì | `200`; `Idempotency-Key` opzionale ignorata. |
| `POST` | `/providers/{provider_id}/credentials/{credential_id}/rotate` | admin | Sì | `200`; `Idempotency-Key` opzionale ignorata. |
| `POST` | `/providers/{provider_id}/disable` | admin | Sì | `200` + `ETag`. |
| `POST` | `/providers/{provider_id}/enable` | admin | Sì | `200` + `ETag`. |
| `POST` | `/providers/{provider_id}/test` | admin | Sì | `200`; consenso/`network_used`; `Idempotency-Key` opzionale ignorata. |
| `GET` | `/quota-groups` | admin | Sì | Conforme. |
| `POST` | `/quota-groups` | admin | Sì | `201` + `ETag` + `Location`; `Idempotency-Key` opzionale ignorata. |
| `DELETE` | `/quota-groups/{group_id}` | admin | Sì | `If-Match` (412); `204`. |
| `GET` | `/quota-groups/{group_id}` | admin | Sì | Conforme; `ETag`. |
| `PATCH` | `/quota-groups/{group_id}` | admin | Sì | `If-Match` (412); `ETag`. |
| `POST` | `/quota-groups/{group_id}/reset` | admin | Sì | `200`; include `reset` verificato; `ETag`. |
| `GET` | `/runs` | operatore + admin | Sì | Filtro OpenAPI `since` assente (parametro ignorato in silenzio). |
| `POST` | `/runs` | operatore + admin | WIP | Solo `kind=agent`; rifiuta `conversation_id`/`agent_id`/`team_id`/`workflow_id`; `Idempotency-Key` obbligatoria OpenAPI ma **opzionale** qui; nessun `Location`; `idempotency` nel body supportato. |
| `GET` | `/runs/{run_id}` | operatore + admin | Sì | **Nessun `ETag`**; `plan_version=0` e `verification.checked_at=null` violano lo schema `Run`. |
| `POST` | `/runs/{run_id}/cancel` | operatore + admin | Sì | **`200` invece di `202`**. |
| `GET` | `/runs/{run_id}/checkpoints` | operatore + admin | Sì | Conforme. |
| `POST` | `/runs/{run_id}/input` | operatore + admin | Sì | `202`; `Idempotency-Key` opzionale gestita. |
| `POST` | `/runs/{run_id}/pause` | operatore + admin | Sì | **`200` invece di `202`**. |
| `PATCH` | `/runs/{run_id}/plan` | operatore + admin | Sì | `200`; `If-Match` (412 se manca, `409 plan_version_conflict` se errato); **nessun `ETag` in risposta**. |
| `POST` | `/runs/{run_id}/plan/approve` | operatore + admin | Sì | `200`. |
| `POST` | `/runs/{run_id}/resume` | operatore + admin | Sì | **`200` invece di `202`**. |
| `POST` | `/runs/{run_id}/retry` | operatore + admin | Sì | `202` ma **senza `Location`**; `Idempotency-Key` opzionale ignorata. |
| `POST` | `/runs/{run_id}/rewind` | operatore + admin | Sì | `200`; `confirm=true` richiesto. |
| `GET` | `/runs/{run_id}/trace` | operatore + admin | Sì | Conforme come forma; step `wait`/`subagent` mappati a `step` invece dei kind dedicati. |
| `GET` | `/status` | operatore + admin | Sì | Conforme. |
| `GET` | `/usage/events` | operatore + admin | Sì | Conforme come forma; `outcome` sempre `"success"`, `latency_ms` sempre `null`. |
| `GET` | `/usage/summary` | operatore + admin | Sì | Conforme come forma; nessuna serie temporale; `by_model` senza display name. |
| `GET` | `/workflows` | admin | Sì | Conforme. |
| `POST` | `/workflows` | admin | Sì | `201` + `ETag` + `Location`; `Idempotency-Key` opzionale ignorata. |
| `DELETE` | `/workflows/{workflow_id}` | admin | Sì | `If-Match` (412); `204`. |
| `GET` | `/workflows/{workflow_id}` | admin | Sì | Conforme; `ETag`. |
| `PATCH` | `/workflows/{workflow_id}` | admin | Sì | `If-Match` (412); `ETag`. |
| `POST` | `/workflows/{workflow_id}/validate` | admin | Sì | `200` con report; conforme. |

### 1.2 Non implementati (80 operazioni)

Tutti assenti dal codice; il listener indicato è quello ricavato dai tag
OpenAPI (le operazioni `admin` devono rispondere `404` sull'operatore).

| Area | Operazioni mancanti | Listener (spec) | Note |
|---|---|---|---|
| Workspace | `GET /workspace` | operatore | Nessuno stato workspace/limiti esposto. |
| Progetti | `PATCH /projects/{id}`, `DELETE /projects/{id}`, `GET /projects/{id}/instructions`, `POST /projects/{id}/index` | operatore | Solo create/list/get; UI progetti non può modificare/eliminare. |
| Conversazioni | `POST /conversations/{id}/compact`, `POST /conversations/{id}/export`, `POST /conversations/import` | operatore | Slash `/compact` e export/import non collegabili. |
| Comandi | `GET /commands` | operatore | Registro slash per `/help` e autocompletamento assente. |
| File | `POST /files`, `GET /files/{id}`, `DELETE /files/{id}`, `GET /files/{id}/content` | operatore | Allega file non implementabile; `messages` rifiuta `attachments`. |
| Run/artefatti | `GET /runs/{id}/artifacts`, `GET /runs/{id}/audit`, `GET /artifacts/{id}`, `GET /artifacts/{id}/content` | operatore | Nessuna persistenza/lettura artefatti via API. |
| Dispositivi | `GET/POST/DELETE /devices/{id}/push-subscription` | operatore (dispositivo/admin per contratto) | Notifiche push da definire; spec non tagga `admin`. |
| Policy | `GET/POST/DELETE /policy/grants*`, `POST /policy/preview`, `GET/POST/PATCH/DELETE /policy/profiles*` | admin | 9 operazioni. |
| Agenti | `GET/POST /agents`, `GET/PATCH/DELETE /agents/{id}` | admin | 5 operazioni. |
| Team | `GET/POST /teams`, `GET/PATCH/DELETE /teams/{id}` | admin | 5 operazioni. |
| Workflow run/schedule | `POST/GET /workflows/{id}/runs`, `GET/POST /workflows/{id}/schedules` | admin | Esecuzione workflow e trigger assenti (CRUD definizione presente). |
| Schedulazioni | `GET/POST /schedules`, `DELETE /schedules/{id}` | admin | 3 operazioni. |
| Estensioni | `GET /tools`, `GET /skills` | operatore | 2 operazioni. |
| Estensioni admin | `POST /skills/import`, `GET/POST /plugins*`, `DELETE /plugins/{id}`, `POST /plugins/{id}/enable|disable`, `GET/POST /mcp/servers*`, `POST /mcp/servers/{id}/connect`, `GET /mcp/servers/{id}/tools`, `POST /import/claude` | admin | 11 operazioni. |
| Memoria | `GET/POST /memory/items`, `PATCH/DELETE /memory/items/{id}`, `POST /memory/search`, `POST /memory/forget` | operatore | 6 operazioni. |
| API token | `GET/POST /api-tokens`, `GET/PATCH/DELETE /api-tokens/{id}` | admin | 5 operazioni. |
| Audit | `GET /audit/events`, `GET /audit/export` | operatore | 2 operazioni. |
| Impostazioni | `GET/PATCH /settings` | admin | 2 operazioni. |
| Backup | `POST /backup`, `GET /backups`, `POST /backups/{id}/restore`, `GET /restores/{id}` | admin | 4 operazioni. |
| Log/diagnostica | `GET /logs`, `GET /diagnostics` | admin | 2 operazioni. |

**Totale:** 78 implementate + 80 mancanti = 158 operazioni OpenAPI.

---

## 2. Divergenze di shape

### 2.1 Status code e header

| Endpoint | Contratto / OpenAPI | Implementazione (verificata) | Impatto |
|---|---|---|---|
| `POST /events/ticket` | `201` + `Cache-Control: no-store` | `200`; `no-store` presente dal middleware globale | Un client generato che accetta solo `201` fallisce; i test attuali fissano `200` (`tests/test_chat.py:583`). |
| `POST /runs/{id}/pause` | `202` | `200` | Client generati e UI che discriminano `202`; idem `resume`, `cancel`. |
| `POST /runs/{id}/resume` | `202` | `200` | Stesso. |
| `POST /runs/{id}/cancel` | `202` | `200` | Stesso. |
| `POST /runs` | `202` + `Location` | `202` senza `Location` | Link alla risorsa assente. |
| `POST /runs/{id}/retry` | `202` + `Location` | `202` senza `Location` | Stesso. |
| `GET /runs/{id}` | `200` + header `ETag` | Nessun `ETag` (né header né campo `etag` nello schema `Run`) | Nessun modo conforme di fare conditional request sul run. |
| `PATCH /runs/{id}/plan` | `200` + header `ETag` | `200` senza `ETag` | Il client non può riusare l'ETag del piano; deve usare `plan_version` dal body. |
| `POST /events/ticket` | `Cache-Control: no-store` esplicito | Presente per effetto di `SECURITY_HEADERS` | Sostanzialmente conforme, ma non per merito del router. |
| Endpoint con `RateLimited` in OpenAPI | `X-RateLimit-Limit/Remaining/Reset`, `429` + `Retry-After` | Header presenti solo sul `429` generato dal rate limiter auth; nessun header sulle risposte `200` e nessun rate limit sulle route non-auth | Ampia divergenza trasversale; le risposte normali non espongono i limiti. |

### 2.2 Idempotenza

`Idempotency-Key` è gestita centralmente solo da `run_action`
(`api/deps.py:115`); i router che non la usano la ignorano completamente.

| Endpoint | OpenAPI / contratto | Implementazione | Evidenza |
|---|---|---|---|
| `POST /runs` | header obbligatorio | `run_action(... idempotency="optional")` (`routers/runs.py:118`) | Probe: POST senza header → `202` con run creato. |
| `POST /approvals/{id}/decision` | header obbligatorio (contract §1; OpenAPI) | Router chiama direttamente il service, nessun header | Probe: `POST /approvals/apr_nonexistent/decision` senza header → `404 not_found`, non `400 validation_error`; l'header non viene letto. |
| `POST /conversations/{id}/messages` | obbligatorio | `run_action(... required)` | Conforme; rifiuta assenza con `400`. |
| `POST /auth/pairing/start`, `complete`, `claim` | obbligatorio | `run_action(... required)` | Conforme. |
| `POST /conversations`, `POST /projects`, `POST /providers`, `POST /providers/{id}/credentials`, `POST /quota-groups`, `POST /workflows`, `POST /models/refresh`, `POST /runs/{id}/retry`, `POST /providers/{id}/credentials/{id}/rotate|probe`, `POST /providers/{id}/test` | `Idempotency-Key` opzionale | Header ignorato (nessun `run_action`) | Probe `POST /conversations` con stessa chiave → due ID diversi; `POST /providers` con stessa chiave → prima `201`, seconda `409` per nome duplicato (non replay). |
| `POST /runs/{id}/input` | opzionale | `run_action(... optional)` | Conforme. |
| `POST /auth/pairings/{id}/confirm`, `cancel`, `bootstrap`, `refresh` | opzionale | `run_action(... optional)` | Conforme. |

Nota: `POST /runs` supporta anche `idempotency` nel body
(`runtime/service.py:348`, campo `idempotency`); l'OpenAPI lo descrive come
"preferire l'header", ma l'header non è obbligatorio nell'implementazione.

### 2.3 Shape di request/response

| Area | OpenAPI / contratto | Implementazione | Impatto |
|---|---|---|---|
| `Run.plan_version` | required, `minimum: 1` | Run appena creato: `plan_version: 0` (`runtime/service.py:251` + default `0` in engine/service) | Validazione schema fallisce; un client che assume `>=1` per `If-Match`/UI deve tollerare `0`. |
| `Run.verification.checked_at` | required, `type: string, format: date-time` (non nullable) | Default `null` (`{"status":"unverified","verifier":"runtime","checked_at":null}`) | Stessa violazione di schema sul run iniziale e sui run senza verifica. |
| `RunStatusEventData.previous_status` | required, `RunStatus` (non nullable) | Evento iniziale `run.status` emesso con `previous_status: null` (`runtime/conversations.py:562`, `runtime/service.py:427`, `runtime/service.py:950`) | Schema evento violato; i client devono gestire `null` non dichiarato. |
| `EventEnvelope` | `step_id?` opzionale; nessun `project_id` in schema | Envelope senza `step_id`; aggiunge `project_id` | Campi `step_id` mai esposti; `project_id` sconosciuto ai client generati. |
| `Message.content` | `MessageContent` ammette blocchi `text`, `image`, `file`, `tool_call`, `tool_result`, `reasoning`, `artifact` | User: solo `text`, stringa trasformata in array; assistant: sempre `[{"type":"text","text":...}]`; nessun blocco tool/artifact | **Blocco UI Conversation:** dopo reload da `GET messages` le card tool call/artefatti non sono ricostruibili; `GET /runs/{id}/trace` copre solo parzialmente. |
| `MessageCreateRequest.content` | blocchi immagine/file/tool; `attachments` | Solo `text`; `attachments` → `400`; `agent_id/team_id/workflow_id` → `400`; `context_options` ignorato | WIP; le funzioni del composer (allegati, delega) non sono collegate. |
| `MessageCreateRequest` / `RunCreateRequest` | `auto_prompt`/`plan_review` solo agent; `max_loop_rounds` cap motore 5 | Validazione presente; cap applicato dal motore (`max_loop_rounds_cap=5`); schema Pydantic senza `maximum` | Comportamento conforme, schema request meno restrittivo. |
| `POST /runs` request | `kind` `agent|team|workflow`; `conversation_id`/`team_id`/`workflow_id`/`agent_id` | `SUPPORTED_RUN_KINDS = ("agent",)`; campi extra rifiutati con `400` | **WIP funzionale:** un client che usa `kind=team/workflow` o `conversation_id` non può avviare il run. |
| `GET /runs` query | `since` | Parametro assente; FastAPI ignora query sconosciuta | Filtro richiesto silenziosamente inefficace. |
| `Model` | campi `cost_hint`, `pricing_source`, `pricing_as_of` (contratto §5.4; opzionali OpenAPI) | `_model_view` non li restituisce; aggiunge `provider_name` extra | UI modelli/privacy costi: manca la stima formattata e i metadati di listino. |
| `Provider` / `ProviderCreate` / `ProviderUpdate` | `secrets` write-only opzionale in OpenAPI | Pydantic `extra="forbid"`: `secrets` → `400` | Divergenza di schema; per il momento i segreti sono solo per credenziale. |
| `Approval` | schema senza `decided_at` | `approval_view` aggiunge `decided_at` | Extra innocuo ma non dichiarato. |
| `TraceNode` | kind dedicati `wait`, `subagent`, `workflow_node` | `run_trace` mappa `plan`→`plan`, `llm`→`llm_call`, `tool`→`tool_call`; tutti gli altri (inclusi `wait`, `subagent`, `verify`) → `step` | UI timeline perde la distinzione wait/subagent. |
| `UsageSummary.by_run` | `run_id` required string | `{"run_id": run_key or None}` → può essere `null` se un evento non ha `run_id` | Edge case di validazione schema. |
| `UsageEvent` | `outcome` success/error/cancelled, `latency_ms` | Sempre `outcome: "success"` e `latency_ms: null` | Forma ok ma dati non veritieri per chiamate fallite/latenza; backlog. |
| `QuotaGroup.budget.window` | `day|month|total` | `window` del gruppo `minute/hour/day/month` viene collassata a `total` per minute/hour | Perdita informativa nella vista budget. |
| `HealthResponse.api_version` | esempi `"1"` | `"v1"` (costante `API_VERSION`) | Basso; decidere una forma unica e allineare OpenAPI/client. |
| `Message.status` | enum include `streaming` | Non viene mai emesso `streaming` (placeholder `pending` → `complete/failed/cancelled`) | Enumerazione più ampia del comportamento; OK per i client, ma da confermare. |
| `Credential.state` | enum include `expired`, `exhausted` | Il service usa `active`, `cooldown`, `quarantined`, `disabled` | I client non vedono i due stati dichiarati; decidere se rimuoverli o implementarli. |
| `ProviderTestResult` | `detail`, `latency_ms`, `network_used` | Presenti; nessuna persistenza dell'ultimo test | UI "ultimo test" non alimentabile dal backend. |
| `WorkflowDefinition.validation` | facoltativo | Può essere `null`; `validate` restituisce il report | Conforme. |
| `Project.index` | `ProjectIndexState` | Sempre `never_indexed` (endpoint index assente) | Coerente con assenza endpoint. |

### 2.4 Errori e headers

- Formato `application/problem+json` con `type`, `title`, `status`, `detail`,
  `code`, `instance`, `trace_id`, `errors` è implementato e coerente
  (`api/problem.py`); `X-Request-Id` è accettato/restituito
  (`api/middleware.py`). **Conforme.**
- `404` sulle route admin non presenti nell'operatore è un `Problem` standard
  (`tests/test_api.py:272`). **Conforme.**
- `Idempotency-Key` mancante su endpoint che la richiede → `400 validation_error`
  (non `409`); coerente con l'OpenAPI `BadRequest`, ma il contratto §1 non fissa
  lo status del missing header. Da congelare.
- Il rate limiting auth restituisce `429` con `Retry-After` e header
  `X-RateLimit-*` (`auth/service.py:147`, `auth/rate_limit.py:82`), ma solo per
  auth/pairing/step-up; le altre route non hanno limiti né header.
- `If-Match`: implementato su provider, credenziale, quota group, workflow e
  piano run; manca una risposta `ETag` su `GET /runs/{id}` e `PATCH /runs/{id}/plan`
  dove OpenAPI la dichiara. `PATCH /runs/{id}/plan` con `If-Match` errato
  restituisce `409 plan_version_conflict` (coerente con la descrizione
  dell'operazione e con il contratto §7.1), mentre la mancanza dell'header
  restituisce `412 precondition_failed`. **Conforme alla descrizione.**

### 2.5 Audience / listener

- **Divergenza reale:** `POST /models/refresh` è implementato solo sul listener
  admin (`app.py:75-78`, `providers.py:197`), ma in OpenAPI ha solo il tag
  `[Models]` e non `admin`. Un client generato lo indirizza al listener
  operatore e riceve `404` (probe confermato). `tests/test_providers.py:939`
  fissa già il `404` sull'operatore. Va aggiunto il tag `admin` (o spostato sul
  listener operatore con autorizzazione esplicita, decisione di contratto).
- Le altre operazioni admin implementate sono correttamente solo admin:
  `/auth/bootstrap`, `/auth/pairing/start`, `/auth/pairings` (GET),
  `/auth/pairings/{id}/confirm`, `/auth/step-up`, `/devices*`, `/providers*`,
  `/quota-groups*`, `/workflows*`.
- Le operazioni con tag `admin` **non implementate** elencate in §1.2 non hanno
  ancora una verifica automatica di non-esposizione sull'operatore; il
  contratto §12 la cita come decisione ancora da congelare.
- `/models` è su entrambi i listener; `/providers` solo admin. La UI che mostra
  il nome del provider accanto al modello non può ottenere i nomi provider dal
  listener operatore con il solo contratto (vedi §3).

### 2.6 Cosa è già conforme (da non regredire)

- Auth/pairing/claim/refresh/logout/me, device list/revoke, step-up: status,
  shape, scope e `Idempotency-Key` dove richiesta.
- Provider/credenziali/quota group: CRUD, `ETag`/`If-Match`, mascheramento
  segreti, `Location` su create, errori `409`/`412`.
- Progetti: create/get/list, `ETag` e `Location`; checkpoint/rewind; piano
  (`If-Match`); approvazioni hash-bound; workflow CRUD/validate.
- Conversazioni: CRUD, paginazione a cursore, `POST messages` con dedup
  `client_message_id` + `Idempotency-Key`; SSE frame `id/event/data` con
  `Last-Event-ID` e `409 event_cursor_expired`.
- Forma di `UsageSummary` e `UsageEvent` (a parte i campi semantici indicati);
  forma di `Provider`, `Credential`, `QuotaGroup`, `WorkflowDefinition`.

---

## 3. Priorità per il collegamento della UI

### 3.1 Conversation — cosa blocca il collegamento

**Già utilizzabile per un MVP di chat:** `GET/POST /conversations`,
`GET messages`, `POST messages` (modalità `chat`/`agent`, `auto_prompt`,
`plan_review`), `GET /events` + ticket, `GET/POST /runs`, approvazioni,
`GET /models`, `GET /projects`.

**Bloccanti / da decidere prima del collegamento:**

1. **Card tool e artifact dopo il reload.** `Message.content` assistant è solo
   testo; `GET messages` non restituisce `tool_call`/`tool_result`/`artifact`.
   La UI ha come fonte alternativa `GET /runs/{id}/trace`, ma la timeline
   completa e i blocchi referenziati del contratto §6 non ci sono. Serve
   decidere: persistere i blocchi nel messaggio (consigliato, allinea al
   contratto) oppure dichiarare `trace` come unica fonte e lasciare i messaggi
   testuali.
2. **Registro comandi slash.** `GET /commands` non esiste; la UI ha `/help` e
   autocompletamento. Temporaneamente hardcode lato client, ma il contratto
   §6.1 lo dichiara fonte unica; implementarlo (XS/S) o rimandare
   esplicitamente.
3. **Allegati e file.** `POST /conversations/{id}/messages` rifiuta
   `attachments`; `/files*` è assente. Il composer "allega file" non è
   collegabile senza un blocco file (M).
4. **Metadati modello/provider e pool.** `GET /models` espone `provider_id` e
   (extra, non in contratto) `provider_name`; `/providers` è admin-only. Per il
   selettore modello con nome provider/pool servono dati non segreti sul
   listener operatore (aggiungere `provider_name` al contratto di `Model` o un
   endpoint di sintesi). Il conteggio pool/cooldown è admin-only: decidere se la
   UI chat lo mostra o lo omette.
5. **Inspector loop/plan:** il run espone `counters` (`loop_rounds`, `replans`,
   `tasks_completed`, `subagents`), `budget.max_loop_rounds`, `plan`, e gli
   eventi `loop.round.*`, `plan.task.*`; non espone `phase`, `task_index` né
   `max_inner_iterations` come campi aggregati. Derivabile in parte, ma da
   esplicitare se l'inspector li mostra in tempo reale.
6. **Slash `/compact` ed export:** endpoint mancanti; rimandare o mostrare come
   non disponibili.
7. **Dettagli minori:** `POST /events/ticket` `200`/`201` (i client HTTP
   generati possono rifiutare), `Message.status=streaming` mai emesso.

### 3.2 Usage — cosa blocca il collegamento

**Già utilizzabile:** `GET /usage/summary` (finestra, totali
`measured`/`estimated`, breakdown per provider/modello/credenziale/run) e
`GET /usage/events` (ledger filtrabile e paginato). Il listener operatore è
corretto per la UI.

**Bloccanti per la schermata `Impostazioni > Usage`:**

1. **Serie temporale per il grafico 7g/30g/90g.** Il contratto/OpenAPI
   espongono solo aggregati di finestra; il grafico a barre impilate per modello
   richiede bucket giornalieri (o periodici) che **non esistono** in
   `UsageSummary`. Serve una decisione di contratto: nuovo campo
   `series`/`buckets` in `GET /usage/summary` oppure endpoint dedicato
   `GET /usage/timeseries?from=&to=&bucket=day&group_by=model` (M).
2. **Display name / provider name nei breakdown.** `by_model` ha
   `provider_id` + `model` (ID), non il `display_name`; la tabella UI mostra
   nome modello e provider. Si può fare join con `GET /models`, ma i modelli
   rimossi dal catalogo o usati in eventi storici perdono il nome e il join
   richiede una chiamata admin per il nome provider (non disponibile
   sull'operatore). Aggiungere `display_name`/`provider_name` opzionali a
   `by_model`/`by_provider` (S).
3. **Totale richieste.** `UsageTotals` non ha un `requests` di primo livello
   (solo dentro `measured`/`estimated`); la UI può sommarli, ma è una
   convenzione non documentata. Aggiungerlo o documentare la somma (XS).
4. **Semantica dei costi:** il design dice "costo stimato formattato dal
   backend"; `usage/summary` restituisce `cost_usd` decimale, non un
   `cost_hint`. La UI può formattarlo; se si vuole rispettare la regola
   "nessun prezzo calcolato nel client", aggiungere un hint formattato (S).
5. **Dati affidabili:** `outcome` sempre `success` e `latency_ms` null nel
   ledger; non bloccano la somma, ma impediscono una vista errori/latenza.

### 3.3 Provider & chiavi — cosa blocca il collegamento

**Già utilizzabile:** tutto il CRUD provider/credenziali/quota group sul
listener admin, con `ETag`/`If-Match`, test, probe, rotate, enable/disable,
rotate; `GET /models` sul listener operatore.

**Bloccanti / rischi:**

1. **Due listener e freschezza admin.** La schermata deve parlare con
   `http://127.0.0.1:8766/api/v1` per provider/credenziali, con `8765` per
   chat/usage. Dopo `admin_recent_seconds` le azioni admin rispondono `403` e
   richiedono `POST /auth/step-up` con un token monouso scritto dalla CLI
   locale (`myagentd admin-token`). La UI non può generare quel token via API:
   serve un flusso utente/CLI esplicito (o un helper desktop locale). Senza
   questo, il collegamento "Provider & chiavi" si rompe dopo pochi minuti di
   sessione. **Decisione di prodotto/architettura, non solo API.**
2. **Budget/spesa per provider.** `Provider` non ha budget né spesa; il
   contratto conosce budget/spesa solo per quota group (`budget`,
   `consumption.cost_usd`) e per credenziale (`limits.budget`, `usage.cost_usd`).
   La fixture UI `preview/providers.ts` mostra `budgetUsd`/`spentUsd`/`cycleLabel`
   per provider. Serve o mappare la card sul quota group (con `quota_group_id`
   → `GET /quota-groups/{id}`), o aggiungere al contratto una sintesi budget
   provider. (M)
3. **Stato/nota del provider.** `Provider.health` è un oggetto
   (`status`, `error_class`, `checked_at`, `latency_ms`) con `error_class` e
   `checked_at` sempre `null` nella vista attuale; `credential_counts` dà i
   conteggi. La UI può comporre "1 in cooldown" dai conteggi, ma non ha una
   `stateNote`/ultimo errore aggregato. Aggiungere campi o accettare la
   composizione client (S).
4. **Ultimo test.** `POST /providers/{id}/test` restituisce l'esito ma non lo
   persiste; la UI mostra `lastTest` (ora, ok, latenza, dettaglio). Salvare
   l'ultimo esito (S) o tenirla in memoria client.
5. **Forma credenziale vs UI.** La UI parla di `healthy/cooldown/quarantined` e
   `budgetUsd/spentUsd`; l'API espone `state` (`active`, `cooldown`,
   `quarantined`, `disabled`, ...), `limits.budget.max_cost_usd`, `usage.cost_usd`,
   `cooldown_until`, `last_error_class`. Va fatto un mapping esplicito lato
   client (S) e documentato; il backend non deve cambiare forma per la UI.
6. **Idempotenza delle create.** `POST /providers`, `POST credentials`,
   `POST quota-groups` ignorano `Idempotency-Key` opzionale: un retry di rete
   può duplicare (provider) o fallire per nome duplicato (`409`). Per la UI
   conviene usare `run_action` (S) o disabilitare il retry automatico.
7. **`cost_hint` assente in `/models`.** Se la schermata provider/modelli mostra
   la stima di costo, il campo dichiarato dal contratto non c'è (S).
8. **Schermata non ancora implementata.** La UI Provider & chiavi è solo una
   fixture (`preview/providers.ts`, `docs/04-design-system.md` §7). Il backend
   è pronto per la maggior parte dei flussi; il lavoro principale è client +
   decisioni su due listener/step-up/budget.

### 3.4 Backlog (non blocca Conversation/Usage/Provider chiavi immediati)

- 80 operazioni mancanti elencate in §1.2: file, artefatti, audit, memoria,
  policy, plugin/skill/MCP, agenti/team, workflow run/scheduling, push,
  settings, backup, logs/diagnostics, API token, commands, compact/export/import.
- `POST /runs` con `kind=team/workflow` e `conversation_id`/`team_id`/
  `workflow_id`/`agent_id`; esecuzione workflow (`/workflows/{id}/runs`).
- `since` su `GET /runs`; campi opzionali `Model.cost_hint`/
  `pricing_source`/`pricing_as_of`.
- Rate limit globale e header `X-RateLimit-*` su tutte le risposte.
- `secrets` provider-level (`ProviderCreate`/`ProviderUpdate`) o rimozione
  dall'OpenAPI.
- `Message.status=streaming` e blocchi `reasoning`/`tool_call` in `Message.content`.
- Persistenza ultimo test provider, stato provider aggregato, budget provider.
- Estensione `UsageSummary` con `requests` top-level e serie temporale.
- `api_version` uniforme (`"v1"` vs `"1"`).
- Pulizia enum non prodotti (`Credential.state=expired/exhausted`).

---

## 4. Prossimi passi ordinati

| # | Azione | Effort indicativo | Esito atteso |
|---|---|---|---|
| 1 | **Gate di conformità automatico**: test che carica `docs/api/openapi.yaml` (JSON Schema 3.1) e valida risposte/status/header delle route implementate con `TestClient`; fallisce su ogni drift. | S (1–2 gg) | Le divergenze diventano regressioni visibili, non scoperte manuali. |
| 2 | **Allineare contratto e codice sugli endpoint già implementati**: ticket `201`; pause/resume/cancel `202`; `Location` su `POST /runs` e `retry`; `ETag` su `GET /runs/{id}` e `PATCH /runs/{id}/plan`; `Idempotency-Key` obbligatoria su `POST /runs` e `decision`; tag `admin` su `/models/refresh`. | S/M (2–3 gg) | Client generati e UI possono fidarsi di status/header. |
| 3 | **Sistemare i default dello schema `Run`/eventi**: `plan_version` 0 vs minimo 1 (omitting o minimo 0), `verification.checked_at` nullable o valorizzato, `previous_status` iniziale nullable/omesso, `step_id` nell'envelope, mapping `wait`/`subagent` nel trace. | S (1–2 gg) | Nessuna violazione di schema sui run appena creati. |
| 4 | **Decidere e realizzare l'accesso admin per Provider & chiavi**: confermare doppio listener, tag `admin` mancanti, flusso step-up/CLI per la UI, auditorium non esposto; aggiungere test di non-esposizione delle route admin. | M (3–5 gg) | La schermata Provider/chiavi non si rompe su `403`/`404` e la sicurezza del listener resta verificata. |
| 5 | **Estendere `GET /usage/summary` per la UI**: serie temporale con bucket (giorno/settimana) per modello/provider, `requests` top-level, display name/provider name nei breakdown; aggiornare OpenAPI/contract e client. | M (3–5 gg) | Grafico 7g/30g/90g, donut e tabella Usage alimentati dal backend. |
| 6 | **Completare il modello dati di Conversation**: persistere blocchi `tool_call`/`tool_result`/`artifact` in `Message.content` (o dichiarare `trace` unica fonte e rimuovere la promessa dal contratto); implementare `GET /commands`; decidere `attachments`/file come fetta successiva. | M (3–5 gg) | Tool card e cronologia ripristinabili dopo reload; slash command non hardcoded. |
| 7 | **Chiudere i gap dati Provider**: budget/spesa per provider (o mapping ufficiale su quota group), ultimo test persistito, `stateNote`/errore aggregato, `cost_hint` su `Model`; documentare mapping enum credenziali nella UI. | M (2–4 gg) | Schermata Provider & chiavi completa senza dati demo. |
| 8 | **Idempotenza e rate limiting**: usare `run_action` su create provider/credenziali/progetto/workflow/quota group/retry; enforcement della decisione approvazione; middleware/header `X-RateLimit-*` e `Retry-After` coerenti con OpenAPI. | M (3–4 gg) | Retry di rete sicuri e contratto §1 rispettato. |
| 9 | **WIP run workflow/team**: implementare `kind=team|workflow` e i campi `conversation_id`/`agent_id`/`team_id`/`workflow_id` oppure restituire un errore esplicito e documentato (`not_implemented`/`400`) e aggiornare OpenAPI; aggiungere `since` ai filtri run. | L (1–2 sett.) | Nessun client che crede di avviare team/workflow e riceve un `400` generico; elenchi filtrabili. |
| 10 | **Piano di chiusura del backlog**: prioritizzare file/attachments, artefatti, push, audit, memoria, policy, plugin/MCP, schedulazioni, backup, diagnostics; per ciascuno aggiornare OpenAPI e test di contratto. | XL (multi-slice) | Copertura progressiva delle 80 operazioni mancanti, senza riaprire i drift di §2. |

---

## 5. Evidenze e riproduzione

- Confronto operazioni: `docs/api/openapi.yaml` (158 operazioni su 116 path) vs
  route registrate in `services/myagentd/myagentd/api/routers/*.py`,
  `api/health.py`, `api/app.py` (78 operazioni; insieme vuoto di operazioni
  implementate fuori spec).
- Probe `TestClient` (directory temporanea, provider `fake`, nessuna rete):
  - `POST /events/ticket` → `200`, body `{ticket, expires_at}`;
  - `POST /runs` senza `Idempotency-Key` → `202` con run creato, senza `Location`;
  - `POST /runs/{id}/pause` → `200`; `cancel` → `200`;
  - `GET /runs/{id}` senza header `ETag`, con `plan_version: 0` e
    `verification.checked_at: null`;
  - `POST /approvals/apr_nonexistent/decision` senza `Idempotency-Key` →
    `404 not_found` (header non letto);
  - `POST /models/refresh` su operatore → `404`; su admin → `200`;
  - `POST /conversations` con stessa `Idempotency-Key` → due ID distinti;
  - `POST /providers` con stessa `Idempotency-Key` → `201` poi `409` nome
    duplicato;
  - `POST /quota-groups/{id}/reset` → `200` con `reset` presente.
- Riferimenti codice principali:
  [`api/app.py`](../../services/myagentd/myagentd/api/app.py),
  [`api/routers/chat.py`](../../services/myagentd/myagentd/api/routers/chat.py),
  [`api/routers/runs.py`](../../services/myagentd/myagentd/api/routers/runs.py),
  [`api/routers/providers.py`](../../services/myagentd/myagentd/api/routers/providers.py),
  [`api/routers/auth.py`](../../services/myagentd/myagentd/api/routers/auth.py),
  [`api/routers/workflows.py`](../../services/myagentd/myagentd/api/routers/workflows.py),
  [`api/schemas.py`](../../services/myagentd/myagentd/api/schemas.py),
  [`api/deps.py`](../../services/myagentd/myagentd/api/deps.py),
  [`api/middleware.py`](../../services/myagentd/myagentd/api/middleware.py),
  [`runtime/service.py`](../../services/myagentd/myagentd/runtime/service.py),
  [`runtime/conversations.py`](../../services/myagentd/myagentd/runtime/conversations.py),
  [`providers/admin_service.py`](../../services/myagentd/myagentd/providers/admin_service.py).
- Test esistenti che **fissano** comportamenti divergenti dallo spec:
  `tests/test_chat.py:583` (ticket `200`), `tests/test_providers.py:939`
  (`/models/refresh` `404` su operatore). Vanno aggiornati insieme alla
  decisione di contratto.
