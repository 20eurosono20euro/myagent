# 02 — Contratto API vs implementazione `myagentd` (aggiornamento)
> **Data:** 21 dicembre 2026 · **Perimetro:** `docs/api/openapi.yaml`, `docs/api/contract.md`,
> `services/myagentd/myagentd/api/**` (app, routers, schemas, middleware, deps, limits).
> **Metodo:** confronto statico automatico OpenAPI↔decoratori FastAPI + verifica del codice dei
> service. Nessuna modifica a codice/altri doc; nessun file temporaneo, **nessun probe TestClient**
> in questa passata. Banche dati: `docs/research/api-conformance.md` (78/80) e
> `docs/research/security-audit.md`; numeri riverificati sul codice attuale.

## Aggiornamento A1 (21 dicembre 2026) — chiuso

Il blocco **A1** (gate di conformità API + allineamento contratto) è stato
implementato dopo questa analisi. L'analisi sotto resta la fotografia storica
del drift; lo stato corrente è questo:

- **Gate automatico** in `services/myagentd/tests/test_openapi_conformance.py`:
  route implementate ⊆ OpenAPI, tag `admin` solo sull'admin listener (e 404
  sull'operatore), status di successo delle route allineati allo spec, risposte
  runtime validate con JSON Schema (status, `Location`/`ETag`, body), replay e
  conflitti `Idempotency-Key`. Dipendenza dev aggiunta: `jsonschema`.
- **Status/header**: `POST /events/ticket` → `201` + `Cache-Control: no-store`;
  `pause`/`resume`/`cancel` → `202`; `POST /runs` e `POST /runs/{id}/retry` →
  `Location`; `GET /runs/{id}` e `PATCH /runs/{id}/plan` → `ETag`
  `"<plan_version>"`; `POST /providers/{id}/credentials` dichiara anche
  `Location`.
- **Idempotenza**: `Idempotency-Key` obbligatoria su `POST /runs` e
  `POST /approvals/{id}/decision`; opzionale applicata a tutte le POST
  implementate che la dichiarano (`/providers`, `/providers/{id}/test`,
  credenziali create/rotate/probe, `/models/refresh`, `/quota-groups`,
  `/conversations`, `/projects`, `/agents`, `/teams`, `/workflows`,
  `/runs/{id}/retry`); replay con stessi status/body/`Location`/`ETag`, body
  diverso → `409 idempotency_conflict`.
- **Schema `Run`/eventi**: `plan_version` 0 documentato per run senza piano;
  `verification.checked_at` nullable; `previous_status` nullable solo
  sull'evento iniziale; `EventEnvelope` con `project_id` e `step_id` (quando
  presente in `data`). `GET /runs` filtro `since` implementato (su
  `updated_at`, 400 su data non valida).
- **Usage**: `UsageSummary` con `series` giornaliera UTC, `requests` in ogni
  `UsageTotals`, `display_name` in `by_provider`/`by_model`, `provider_name` in
  `by_model`, `by_run.run_id` nullable; `UsageBreakdown.requests` resta.
- **Messaggi**: `Message.content` dell'assistente persiste blocchi
  `tool_call`/`tool_result` (redatti, da `RunStep kind=tool`) prima del blocco
  `text` finale; senza step tool resta `[text]`.
- **Audience**: `POST /models/refresh` taggata `admin`; resta solo admin.
- **Drift trovati dal gate e corretti nello spec**: `ProviderKind` include
  `fake`; `RiskClass` con i valori reali (`R0_read` … `R6_system`);
  `Provider.capabilities_cache` e `Message.usage` nullable.

Cosa resta aperto di questa tabella: `kind=team|workflow` e campi
`conversation_id`/`agent_id`/`team_id`/`workflow_id` su `POST /runs` (rifiuto
400 stabile, motore non ancora presente); `attachments`/`agent_id`/... su
`POST /conversations/{id}/messages`; `Model.cost_hint`/`pricing_*`; `secrets` a
livello provider; mapping `TraceNode` di `wait`/`subagent`; `UsageEvent`
`outcome`/`latency_ms` sempre `success`/`null`; documentazione OpenAPI di
`413`/`429`/`409 event_cursor_expired` e header `X-RateLimit-*`.
## Conteggio aggiornato
| Vista | OpenAPI | Implementate | Mancanti |
|---|---:|---:|---:|
| Totale operazioni | 158 (116 path) | **88** | **70** |
| Tag `admin` | 86 | 46 | 40 |
| Senza tag `admin` | 72 | 42 | 30 |
| Listener **operatore** | 72 (spec) | **41** | **31** |
| Listener **admin** | 158 | **88** | **70** |

- Incremento rispetto alla fotografia precedente: **+10** = CRUD `/agents` (5) e `/teams` (5),
  montati solo sul listener admin (`api/app.py:79-83`, `api/routers/agents.py`), con
  `ETag`/`If-Match`/`Location` e `require_admin`.
- **Anomalia di audience:** `POST /models/refresh` è taggato solo `Models` in OpenAPI
  (`openapi.yaml:953`), ma è implementato su `admin_router` (`routers/providers.py:197-198`):
  sull'operatore risponde `404`. Implementate: 42 operazioni non-admin-tagged, di cui una
  (`/models/refresh`) non è raggiungibile dall'operatore → 41 route reali sull'operatore.
- Nessuna route implementata fuori spec (0 extra). Lo split 41+47 = 88 (47 admin-only).
### Mancanti per dominio (70)
| Dominio | # | Listener spec | Note |
|---|---:|---|---|
| Push subscription dispositivi | 3 | operatore | `GET/POST/DELETE /devices/{id}/push-subscription` |
| API tokens | 5 | admin | `/api-tokens*` |
| Policy | 9 | admin | grants 3, preview 1, profiles 5 |
| Agenti / team | **0** | — | CRUD completo; esecuzione run team ancora assente |
| Workflow run / scheduler | 7 | admin | `/workflows/{id}/runs` (2), `/workflows/{id}/schedules` (2), `/schedules*` (3) |
| Memoria | 6 | operatore | `/memory/items*`, search, forget |
| Skill / plugin / MCP / import | 13 | 2 operatore + 11 admin | `/tools`, `/skills`; import skill, plugins 5, MCP 4, `/import/claude` |
| Conversazioni | 3 | operatore | `/compact`, `/export`, `/import` |
| Workspace | 1 | operatore | `GET /workspace` |
| Progetti | 4 | operatore | `PATCH/DELETE`, `/instructions`, `/index` |
| File | 4 | operatore | `/files*` (upload/GET/DELETE/content) |
| Artefatti / audit run | 6 | operatore | `/runs/{id}/artifacts|audit`, `/artifacts/*` (4), `/audit/events|export` (2) |
| Comandi slash | 1 | operatore | `GET /commands` |
| Impostazioni | 2 | admin | `GET/PATCH /settings` |
| Backup / restore | 4 | admin | `/backup`, `/backups*`, `/restores/{id}` |
| Log / diagnostica | 2 | admin | `/logs`, `/diagnostics` |

Nota: `/auth/pairing/*`, `/devices*` (CRUD/revoca) sono implementati; il layer pairing
Android (nonce, `require_confirmation`, `pending_confirmation`, `claim`) è presente in
`routers/auth.py:94-181` e `schemas.py:36-64`; manca solo `push-subscription`.
## Divergenze di contratto ancora aperte
| # | Area | Contratto/OpenAPI | Implementazione attuale | Evidenza |
|---|---|---|---|---|
| 1 | `POST /events/ticket` | `201` + `Cache-Control: no-store` | **`200`**, body `{ticket, expires_at}`; `no-store` solo dal middleware globale | `routers/chat.py:215-233`, `middleware.py:35-41` |
| 2 | Run pause/resume/cancel | `202` | **`200`** (ritorna il dict del service) | `routers/runs.py:169-194` |
| 3 | `POST /runs` | `202` + `Location` + `Idempotency-Key` obbligatoria | `202`, **niente `Location`**, header **opzionale** (`idempotency="optional"`); replay solo se header presente | `routers/runs.py:102-125`, `deps.py:118-125` |
| 4 | `POST /runs/{id}/retry` | `202` + `Location` + `Idempotency-Key` opzionale gestita | `202` senza `Location`; header ignorato | `routers/runs.py:312-317` |
| 5 | `POST /approvals/{id}/decision` | `Idempotency-Key` obbligatoria | Router chiama il service direttamente: header **non letto** | `routers/runs.py:355-374` |
| 6 | `GET /runs/{id}` e `PATCH /runs/{id}/plan` | header `ETag` | **Nessun `ETag`** (solo body; `If-Match` letto su PATCH) | `routers/runs.py:153-157, 214-234` |
| 7 | Create con `Idempotency-Key` opzionale | replay se presente | Header ignorato su `/conversations`, `/projects`, `/providers`, `/providers/{id}/credentials`, `/quota-groups`, `/workflows`, `/agents`, `/teams`, `/models/refresh` | `routers/chat.py:54-61`, `runs.py:67-74`, `providers.py`, `workflows.py:45-53`, `agents.py:49-58,117-124` |
| 8 | `POST /runs` body | `kind: agent|team|workflow`, `conversation_id`, `agent_id`, `team_id`, `workflow_id` | Solo `kind=agent`; gli altri campi sono rifiutati con `400`; `integration` team/workflow non avviabile | `routers/runs.py:106-113`, `schemas.py:304-316`, `runtime/service.py` |
| 9 | `GET /runs` | filtro `since` | assente (query ignorata in silenzio) | `routers/runs.py:128-138` |
| 10 | Schema `Run` | `plan_version` required `minimum: 1`; `verification.checked_at` required `date-time` non nullable | Run appena creato: `plan_version=0`, `verification.checked_at=null` | `runtime/service.py:519-522`, `runtime/conversations.py:504-507`, `runtime/engine.py:1806-1809` |
| 11 | `run.status` iniziale | `RunStatusEventData.previous_status` required non-null | Emesso `previous_status: null` | `runtime/service.py:543`, `runtime/conversations.py:564` |
| 12 | `EventEnvelope` | `step_id` nullable opzionale; nessun `project_id` | `step_id` mai emesso; aggiunto `project_id` extra | `routers/chat.py:236-252` |
| 13 | `MessageContent` | ammette `tool_call`, `tool_result`, `reasoning`, `artifact`, `image`, `file` | Input: solo blocchi `text`; assistant: sempre un solo blocco `text`; `attachments` rifiutati | `runtime/conversations.py:309-334`, `runtime/engine.py:563` |
| 14 | `MessageCreateRequest` | `attachments`, `agent_id`/`team_id`/`workflow_id` | rifiutati con `400`; `context_options` accettato ma ignorato | `runtime/conversations.py:380-400` |
| 15 | `POST /models/refresh` | tag solo `Models` (audience operatore) | implementato solo admin (`404` su operatore), `Idempotency-Key` ignorata | `routers/providers.py:197-209`, `api/app.py:79-83` |
| 16 | `Model` | `cost_hint`, `pricing_source`, `pricing_as_of` | assenti; aggiunto `provider_name` extra | `providers/admin_service.py:1244-1255` |
| 17 | Provider/credenziali: `secrets` | write-only nello schema OpenAPI | Pydantic `extra="forbid"` → `400`; ulteriori campi futuri rifiutati | `schemas.py:385-413` (e tutti i modelli: `model_config = ConfigDict(extra="forbid")`) |
| 18 | `TraceNode` | kind `wait`, `subagent`, `workflow_node` | mapping solo `plan→plan`, `llm→llm_call`, `tool→tool_call`; il resto (inclusi wait/subagent) → `step` | `runtime/service.py:1070-1087` |
| 19 | `UsageSummary.by_run` / `UsageEvent` | `run_id` string; `outcome` error/cancelled; `latency_ms` | `run_id` può essere `null`; sempre `outcome="success"`, `latency_ms=null` | `runtime/conversations.py:751-759`, `~590-610` |
| 20 | Errori nuovi non documentati | problem+json con `code` | `413 payload_too_large` (body limit) e `429 rate_limited` su connessioni SSE (`Retry-After`), `409 event_cursor_expired`; non presenti su tutte le operazioni OpenAPI | `middleware.py:212-247`, `routers/chat.py:299-315` |
| 21 | Rate limit / header | `X-RateLimit-*` su risposte normali con `RateLimited` | Header solo sul `429` di auth/ticket; nessun header sulle `200`; nessun limite sulle route non-auth | `routers/chat.py:219-232`, `middleware.py:43-45` |

Già conformi (da non regredire): problem+json + `X-Request-Id`; auth/pairing/claim/refresh;
provider/credenziali/quota group (ETag/If-Match, Location, 409/412); progetti, checkpoint,
piano (`If-Match`), approvazioni hash-bound, workflow CRUD/validate, agents/teams CRUD;
conversazioni CRUD + messaggi (dedup `client_message_id`, `Idempotency-Key`), SSE e usage.
## Blocchi per collegare la UI
| Blocco | Stato | Endpoint / modifica minima |
|---|---|---|
| Usage series (grafico 7g/30g/90g) | **Mancante** | Aggiungere `series`/`buckets` a `GET /usage/summary` oppure `GET /usage/timeseries?from&to&bucket=day&group_by=model`; oggi solo aggregati di finestra (`runtime/conversations.py:695-760`) |
| Display name nei breakdown | **Mancante** | `display_name`/`provider_name` in `by_model`/`by_provider`; join con `GET /models` non copre modelli storici né nomi provider (admin-only) |
| Blocchi `tool_call`/`tool_result` nei messaggi | **Mancante** | Persistere i blocchi in `Message.content` (allineato a `MessageContent`) o dichiarare `GET /runs/{id}/trace` unica fonte; oggi solo testo (`engine.py:563`, `conversations.py:309-334`) |
| `/commands` | **Mancante** | Implementare `GET /commands` (pagina `SlashCommandPage`) per `/help` e autocompletamento; oggi hardcoded client |
| `/files` + allegati | **Mancante** | `POST/GET/DELETE /files*` + accettare `attachments` in `POST /conversations/{id}/messages`; `413` già emesso dal body limit |
| List/refresh modelli | Parziale | `GET /models` c'è; `POST /models/refresh` è admin-only e fuori tag → correggere tag/audience; aggiungere `cost_hint`/`pricing_source`/`pricing_as_of` |
| Streaming SSE | Quasi pronto | `/events` + ticket funzionanti; da correggere `201` ticket, `step_id`/`project_id` envelope, header rate limit assenti; `429` connessioni e `409` cursore esistono |
| Provider / spesa | Parziale | `/providers*` solo admin + step-up; manca budget/spesa provider (solo quota group), ultimo test non persistito; `Provider.health` con `checked_at`/`error_class` null |
| Run attivi / approvazioni | Parziale | `GET /runs?status=...` e `/approvals` ci sono; mancano `since`, `ETag` run, filtro stato approvazioni; `phase`/`task_index` non aggregati |
| Workflow / team run | **Mancante** | CRUD agenti/team/workflow presente; mancano `POST/GET /workflows/{id}/runs`, schedules, e `POST /runs` con `kind=team|workflow` |
## Interventi API/contratto ordinati (max 15)
| # | Intervento | Effort | Criterio di accettazione |
|---|---|---|---|
| 1 | Allineare status/header: ticket `201`, pause/resume/cancel `202`, `Location` su `POST /runs` e retry, `ETag` su GET run e PATCH plan | S | Test di contratto su status/header; nessuna risposta `200` dove lo spec dice `201/202` |
| 2 | Rendere `Idempotency-Key` obbligatoria su `POST /runs` e `decision`; applicarla alle create opzionali | S/M | Stessa chiave → stessa risposta; body diverso → `409`; mancante → `400` dove required |
| 3 | Fix schema `Run`/eventi: `plan_version` (min 1 o 0 documentato), `checked_at` nullable/valorizzato, `previous_status` iniziale, `step_id`/`project_id` envelope, trace kind | S | Run creato ed evento `run.status` validano contro JSON Schema OpenAPI |
| 4 | Correggere audience `POST /models/refresh` (tag `admin` o listener operatore) + test di non-esposizione | XS | Con un client generato, l'operazione risponde `200` solo dove lo spec la dichiara |
| 5 | Estendere `UsageSummary` per UI: serie temporale con bucket, `requests` top-level, display/provider name | M | `GET /usage/summary` alimenta grafico 7/30/90 e tabelle senza join admin |
| 6 | Persistere blocchi `tool_call`/`tool_result`/`artifact` in `Message.content` (o dichiarare `trace` unica fonte) | M | Dopo reload `GET messages`/`trace` ricostruiscono le card tool senza dati persi |
| 7 | Implementare `GET /commands` | XS/S | UI ottiene registro slash da API; `/help` non hardcoded |
| 8 | File/attachments: `/files*` + accettare `attachments` e blocchi file/immagine | M | Upload e turno con allegato end-to-end; `413` documentato |
| 9 | Workflow/team run: `POST/GET /workflows/{id}/runs`, `kind=team|workflow` in `POST /runs` | L | Run workflow/team avviabile con `Location` e stato interrogabile |
| 10 | Scheduler: `/schedules*` e `/workflows/{id}/schedules` | M | CRUD schedulazioni con validazione RRULE/timezone |
| 11 | Metadata modelli/provider: `cost_hint`/`pricing_source`/`pricing_as_of`; provider name/hint sul listener operatore; budget/spesa | M | Selettore modello e card provider mostrano dati non segreti senza admin |
| 12 | Artefatti/audit run: `GET /runs/{id}/artifacts|audit`, `/artifacts*`, `/audit/*` | L | Artefatti e audit leggibili via API con paginazione e filtri |
| 13 | `secrets` provider-level o rimozione dall'OpenAPI; allineare `additionalProperties` Pydantic↔OpenAPI | S | Richieste dichiarate in OpenAPI non rifiutate da `extra="forbid"` senza 400 inattesi |
| 14 | Documentare/estendere codici errore: `413 payload_too_large`, `429 rate_limited` SSE, `409 event_cursor_expired`, rate-limit header | S | OpenAPI/contract elencano status e header su tutte le operazioni interessate |
| 15 | Gate di conformità automatico (OpenAPI↔TestClient: status, header, JSON Schema, audience) | S/M | CI fallisce su ogni drift; copre i punti 1-14 |

## Conteggio aggiornato e 5 gap più urgenti
**Conteggio: 88 implementate / 70 mancanti (158 OpenAPI, 116 path).** Operatore **41/72** (31 mancanti); admin **88/158** (70 mancanti). Rispetto a `api-conformance.md`: +10 (agenti/team), -10 mancanti.
1. **Status/header/idempotenza run e ticket**: ticket 200 vs 201; pause/resume/cancel 200 vs 202; mancano `Location` su `POST /runs`/retry, `ETag` su `GET /runs/{id}` e `PATCH plan`; `Idempotency-Key` obbligatoria non pretesa su `POST /runs` e `decision`.
2. **Schema `Run`/eventi**: `plan_version=0`, `verification.checked_at=null`, `previous_status=null` su `run.status`; `step_id` assente e `project_id` extra nell'envelope.
3. **Usage per la UI**: manca la serie temporale 7g/30g/90g e i display name; `by_run` può essere `null`; `outcome`/`latency_ms` non veritieri.
4. **Conversation/UI**: `Message.content` non persiste `tool_call`/`tool_result`/`artifact` (card perse al reload), `attachments` e `agent_id/team_id/workflow_id` rifiutati, `/commands` e `/files` assenti.
5. **Orchestrazione**: mancano `POST/GET /workflows/{id}/runs`, schedules e `POST /runs` con `kind=team|workflow`; `POST /models/refresh` è fuori audience admin e `/models` manca `cost_hint`.
