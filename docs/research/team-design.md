# M-01 — Team multi-agente: progetto implementabile (Fase 7)

**Stato:** progetto, non implementato. **Perimetro:** profili agente, team, run team, task board/DAG, mailbox persistente, budget, lock, strategie, API/eventi/audit.
**Riferimenti:** `docs/02-architecture.md` §7–8, `docs/01-requirements.md` TEAM-01..10, `docs/api/contract.md` §7.2/7.3/8, `docs/api/openapi.yaml` (AgentProfile*, Team*, AgentMessageEventData, Run*), ADR-0007/0019.
**Vincoli runtime:** un solo `RunWorker` esegue un run `queued` alla volta; `Run(kind, parent_run_id, checkpoint, budget, usage)` è l'unità durevole; oggi ogni figlio con `parent_run_id` è un subagente read-only (`engine._allowed_tool_names`); il budget aggrega i figli diretti (`_aggregate_usage`); eventi via `EventRecord` (envelope `run_id`); audit concatenato; ogni azione su file/rete passa dalla policy engine.

## 1. Modello dati

**Nessuna identità parallela al run.** Un team run è una riga `runs` (`kind="team"`, `mode="agent"`, `team_id`, `team_version`, `parent_run_id=NULL`, `budget`); i task girano come sub-run `runs` (`kind="agent"`, `parent_run_id=team_run.id`, `team_id`, `agent_id`, `agent_version`, `input.team={task_id, attempt, team_agent_id}`). Non esistono `team_run_id` né tabella `team_runs`: `team_run_state` è un'estensione 1:1 di `runs`; API ed eventi usano solo `run_id`. Una migrazione Alembic additiva: tabelle sotto + `runs.agent_version`, `runs.team_version` nullable.

```text
agents(id agt_*, workspace_id, name, role, description, instructions, model, provider_id,
       tools JSON, permissions JSON /*AgentPermissions*/, budget JSON, enabled, version,
       created_at, updated_at, deleted_at)  UQ(workspace_id, name) WHERE deleted_at IS NULL
teams(id team_*, workspace_id, name, description, strategy, coordinator_agent_id,
      limits JSON /*TeamLimits + max_tasks, max_messages, max_coordinator_turns,
      spawn_approval_threshold*/, budget JSON, enabled, version, timestamps, deleted_at)
  UQ(workspace_id, name) WHERE deleted_at IS NULL
team_members(team_id FK teams, agent_id FK agents, role TEXT libero, ord INT,
             PK(team_id, agent_id))  -- coordinator deve essere membro; ruoli non hardcoded
team_run_state(run_id PK FK runs CASCADE, team_id, team_version, coordinator_agent_id,
               strategy, phase, limits_snapshot JSON, budget_snapshot JSON,
               config_snapshot JSON, next_task_seq INT, next_message_seq INT,
               coordinator_turns INT, timestamps)  -- snapshot immutabile del run
team_agents(id ta_*, run_id FK runs CASCADE, profile_id FK agents, name, role, tools JSON,
            budget JSON, spawned_by /*team|coordinator*/, created_at)
  -- istanze effettive (membri + agenti secondari): unico spazio di authority del run
team_tasks(id tt_*, run_id FK runs CASCADE, key /*t1..*/, title, description, status,
           assigned_agent_id, budget JSON, write_paths JSON, attempts, max_attempts,
           version, result_message_id, error JSON, timestamps)
  UQ(run_id, key); IX(run_id, status), IX(run_id, assigned_agent_id)
team_task_deps(task_id FK team_tasks CASCADE, depends_on_task_id FK team_tasks CASCADE,
               PK(task_id, depends_on_task_id))  -- DAG validato (ciclo rifiutato)
team_agent_runs(id tar_*, run_id FK runs, task_id FK team_tasks NULL, agent_id, attempt,
                kind /*task|coordinator*/, phase /*plan|resolve|synthesize|null*/,
                child_run_id FK runs UNIQUE, status, error_code, timestamps)
  UQ parziale(task_id) WHERE status IN ('queued','running','waiting_approval')
team_file_leases(id, run_id, task_id, agent_id, path_glob, acquired_at, expires_at,
                 released_at, released_by)  IX(run_id) WHERE released_at IS NULL
team_messages(id tm_*, run_id FK runs CASCADE, seq INT, type, from_agent_id, to_agent_id,
              task_id NULL, reply_to_id NULL, source_run_id FK runs NULL, payload JSON,
              body_bytes INT, created_at, delivered_at NULL, consumed_at NULL)
  UQ(run_id, seq); IX(run_id, to_agent_id, consumed_at)
```

- Task `status`: `pending|ready|running|waiting_approval|blocked|failed|done|cancelled`; `blocked` = question in attesa; `waiting_approval` = figlio in attesa di decisione; `failed.error.code ∈ {budget_exhausted, timeout, tool_error, agent_error, cancelled}`.
- `team_messages.type ∈ {request, result, question, status, artifact}` (contratto §7.2). Una riga per destinatario; `seq` per run generato sotto transazione da `team_run_state.next_message_seq`. `payload` con schema per tipo (request `{goal, context_refs?}`, result `{summary, status, artifacts[], child_run_id, usage}`, question `{prompt, options?, blocking:true}`, status `{phase, note}`, artifact `{artifact_id?, path?, sha256?, kind}`), max 8 KiB, redatto dal `Redactor` prima del salvataggio; mai in eventi/audit/log, `untrusted` per chi lo legge. Nessun altro canale scrivibile.
- Lease: in v1 `path_glob` è path relativo normalizzato o `dir/**` (niente `..`, assoluti, symlink risolti); overlap controllato in `BEGIN IMMEDIATE`; TTL = timeout task; rilascio a fine attempt (anche su errore). `write_paths` del task è la richiesta, il lease la concessione. Checkpoint: solo snapshot iniziale del team run; i figli non catturano checkpoint per-tool in v1 (scritture parallele + snapshot whole-root non compongono) e il rewind del team risponde `409 checkpoint_unavailable`.

## 2. API minima

Agenti/team sul listener **admin** (contratto §8, ADR-0012); run sul listener esistente.

| Endpoint | Request | Risposta / ETag / idempotenza / errori |
|---|---|---|
| `GET/POST /api/v1/agents` | `AgentProfileCreate` (opz. `template`; nessun ruolo obbligatorio) | `201` + `ETag`/`Location`; `Idempotency-Key` opz.; `409` nome duplicato |
| `GET/PATCH/DELETE /agents/{id}` | `AgentProfileUpdate`; `If-Match` obbligatorio su PATCH/DELETE | `412 precondition_failed`; PATCH incrementa `version`; DELETE soft, `409 agent_in_use` se team/run attivi lo usano; i run restano sulla versione usata |
| `GET/POST /api/v1/teams` | `TeamCreate`: coordinator membro, membri abilitati, strategy enum, `max_depth=1`, `max_agents` ≥ numero membri, budget validi | `201`; `400 validation_error` con `errors[]` |
| `GET/PATCH/DELETE /teams/{id}` | `TeamUpdate`; `If-Match` | `409 team_has_active_runs` su DELETE; i permessi non sono modificabili da un agente |
| `POST /api/v1/runs` | `{kind:"team", team_id, project_id, input:{task}, autonomy?, budget?, idempotency?}` | `202` run view; `Idempotency-Key` opz., replay identico; `400` team disabilitato/strategy non implementata/task invalido; budget eff. = min(richiesta, team.budget) |
| `GET /runs/{id}` | — | run view + `team:{strategy, phase, coordinator_agent_id, budget, usage_aggregate, task_counts, agents[], messages_count, coordinator_turns}`; `usage` team = somma discendenti, usage_events sui figli (no doppio conteggio) |
| `GET /runs/{id}/team/tasks` | `status?`, `after?`, `limit?` | paginato; `404` se non è team run |
| `GET /runs/{id}/team/messages` | `after_seq`, `to_agent_id?`, `type?`, `task_id?`, `limit?` | paginato per `seq`; payload redatto, `provenance:"untrusted"`, `body_bytes`; nessun segreto |
| `POST /runs/{id}/team/tasks/{task_id}/reassign` | `{agent_id, reason?}`; `If-Match` = `"{task.version}"`; `Idempotency-Key` opz. | `200` task; `409 task_not_reassignable` (done/cancelled); `400` agente non membro/disabilitato; attempt attivo annullato in modo cooperativo, nuovo figlio con contesto pulito e messaggi consegnati |
| `POST /runs/{id}/team/tasks/{task_id}/cancel` | `If-Match`; `Idempotency-Key` opz. | task `cancelled`, attempt annullato, lease rilasciati; `409` se già terminale |
| `POST /runs/{id}/pause` `/resume` `/cancel` | esistenti | semantica team (sotto); cancel cascata su figli/approvazioni/lease/task running |
| `GET /api/v1/approvals?team_run_id=&run_id=&status=` | filtro nuovo; decisione invariata | approval view con `parent_run_id`, `team_id`, `agent_id`; decide solo un dispositivo; la decisione riaccoda il figlio e il scheduler lo riprende |
| `GET /runs/{id}/trace` | — | root team → task → agent_run → child run → step/approvazioni |

Errori RFC 9457 esistenti (`detail`, `action`, `errors[]`); nuovi codici: `agent_in_use`, `team_has_active_runs`, `team_not_running`, `task_not_reassignable`, `lease_conflict`, `team_limit_exceeded`, `strategy_not_implemented`. Nessun endpoint team modifica profili, grant o policy.

## 3. Esecuzione

**Worker e ruoli.** `RunWorker` esegue solo run top-level (`parent_run_id IS NULL`: i figli team non entrano mai nella coda del worker). Per `kind="team"` delega a un `TeamOrchestrator` (nessun LLM proprio) che orchestra con un `ThreadPoolExecutor(max_workers=min(max_concurrency, settings.team_max_concurrency))`: ogni task è `engine.execute(child_id)` in una sessione propria. SQLite WAL + `busy_timeout`, transazioni brevi, retry su `OperationalError`; default `max_concurrency=2` (cap 4). Un team run occupa il worker per tutta la durata: gli altri run top-level attendono (limite v1).

**Fasi.** `planning` (il coordinatore crea il DAG con `team.task.create|assign`; validazione: ≥1 task, DAG aciclico, membri/limiti/budget rispettati) → `executing` (scheduler) → `resolving` (turno coordinatore se ci sono question, task failed/blocked o nessun task dispatchabile) → `synthesizing` (turno finale con board + risultati) → `done`. Ogni turno del coordinatore è un nuovo child run `team_agent_runs.kind="coordinator"` con contesto fresco (board + mailbox propria), `max_coordinator_turns` default 6 (oltre: team `failed` `team_turns_exhausted`). Le decisioni restano step del child + `RunStep` sul team run (`kind="team.plan"|"team.dispatch"|"team.synthesize"`).

**Coordinatore e tool di controllo.** Coordinatore = agente del team con i permessi effettivi del profilo più tool `team.*`, disponibili solo a lui e solo nel proprio run: `team.task.create|assign|reassign|cancel`, `team.message.send|read`, `team.agent.spawn`, `team.finish {summary, disagreements}`. Nuova classe di rischio `R7_team_control` (nuova riga in `03-security.md` §6.1 e `RiskClass`): consentita solo al coordinatore del run in cui scrive, nessun effetto su file/rete, ogni chiamata è step + audit, niente approvazioni. I worker non hanno `team.*`, `subagent` né possono creare team. `team.agent.spawn` crea una riga `team_agents` da profilo esistente (tool ⊆ tool effettivi del coordinatore, budget dal residuo), soggetta a `max_agents`, `max_depth=1` e approvazione se `spawned ≥ spawn_approval_threshold`.

**Scheduler (loop deterministico, stato solo su DB).** A ogni tick: (1) se team `cancelled`/`paused`, governa i figli; (2) riallinea `team_agent_runs` con `runs` (completed/failed/waiting_approval/interrupted, approvazioni decise); (3) chiude i task con risultato, pubblica il `result` al coordinatore, valuta le deps e marca `ready`; (4) consegna i messaggi non consumati al prossimo attempt/turno; (5) verifica budget e timeout; (6) dispatcha i task `ready` con deps `done`, agente abilitato, slot libero, lease acquisibile e budget residuo; (7) avvia `resolving` o `synthesizing` secondo lo stato. Limiti duri: `max_tasks` (50), `max_messages` (500), `timeout_seconds` (allo scadere: figli cancellati, sintesi se possibile, team `failed` con motivo).

**Contesto separato.** Ogni child run ha `checkpoint.messages` proprio e riceve solo: system (profilo + istruzioni progetto), testo del task, messaggi mail non consumati indirizzati a lui (`provenance=agent/untrusted`, `message_id`), riferimenti a artefatti. Mai il contesto di coordinatore, parent o altri agenti; la root del progetto è condivisa (l'isolamento è di contesto e messaggi, non di filesystem). Task senza `write_paths` → solo tool R0; chi scrive deve avere lease sul path: `fs.write/fs.patch` fuori lease → errore tool `team_path_not_owned`; `shell.exec` richiede lease `**` (serializza i comandi). Il check è nel runtime prima/dopo la policy, che resta l'unica fonte allow/ask/deny.

**Budget.** Team: `runs.budget` = min(request, team.budget). Agente: `profile.budget`. Task: `team_tasks.budget` opzionale (posto dal coordinatore). Al dispatch il child riceve `budget = min(agente_residuo, task_budget?, team_residuo, quota per-slot)`; `_guard_budget` lo applica. In più un hook `team_budget_guard` nel child, prima di ogni chiamata LLM/tool, legge in transazione breve il consumo aggregato del team e i limiti; se superati → `_RunFailure("budget_exhausted", code="team_budget_exhausted")`. Budget di **agente** esaurito: child `budget_exhausted`, task `failed` con quel codice, evento `team.budget.exhausted` (scope agent), gli altri rami continuano e il coordinatore può riassegnare. Budget **team** esaurito: nessun nuovo dispatch, figli fermi al boundary, sintesi parziale, team `budget_exhausted`. Warning all'80% (`team.budget.warning`). Le chiamate LLM in volo possono sfondare di al più una chiamata per figlio attivo (controllo pre-chiamata + rilettura, non prenotazione esatta).

**Strategie.** `supervisor` (v1): DAG del coordinatore, ordine dello scheduler. `pipeline`: catena nell'ordine dei membri, handoff via `result`, nessuna ri-pianificazione. `fan_out_fan_in`: N task paralleli, join in attesa di tutti, sintesi del coordinatore. `independent_review`: produttore e reviewer con contesti separati, il reviewer riceve solo riferimenti a output/artefatti. `consensus`: round limitati con obiezioni registrate. Strategia non implementata → `400 strategy_not_implemented` all'avvio; la strategia è configurazione (non emergente) e il coordinatore non può cambiarla.

**Risultato.** `team.finish` salva `{summary, disagreements, unresolved}`; l'orchestratore aggiunge `contributions:[{agent_id, task_ids, child_run_ids, result_message_ids, usage}]` dal DB e `total_usage`; i task `failed` non possono essere omessi. Esito in `checkpoint.team_result` / `GET /runs/{id}`; `run.completed` con summary redatta e usage aggregato.

**Crash, pausa, stop.** All'avvio `recover_interrupted` marca `interrupted` team e figli `running`. Su `/resume` del team: attempt con figlio `completed` → `done`; figli `interrupted`/`failed` retryabili con `attempts < max_attempts` e budget residuo → nuovo attempt; lease scaduti rilasciati; figli `queued`/`waiting_approval` riagganciati senza duplicare attempt (indice univoco parziale). Pausa: team `paused`, figli `running` → `paused` (non cancellati) al boundary; al resume tornano `queued` e li riprende lo scheduler. Cancellazione: cascata; la chiamata LLM in volo può completare (dichiarato).

## 4. Sicurezza

- **Nessuna auto-concessione.** Permessi effettivi del child = `profile.tools ∩ permissions.allowed_tools − denied_tools`, con `risk_class ≤ permissions.max_risk_class`, ristretti da `write_paths`/lease e strategia; autonomia child = autonomia team run (mai più alta). La policy engine valuta ogni tool call; l'approvazione di un figlio non è ereditata né usata dal parent.
- **Grant e spawn.** Solo il listener admin crea/modifica agenti/team; un agente non raggiunge i path admin. `team.task.create`/`team.agent.spawn` non superano `max_agents`, profondità 1, budget del team né concedono tool che il coordinatore non ha; oltre soglia serve un'approvazione utente (Approval legata all'hash, TTL, mai auto-approvata da modello/agente/hook).
- **Approvazioni visibili.** Ogni richiesta di un figlio ha `run_id` figlio, `parent_run_id` team, `team_id`, `agent_id`; `GET /approvals?team_run_id=` le elenca; la decisione è solo di un dispositivo; diniego/scadenza → figlio `paused`, task `waiting_approval`/`blocked`, coordinatore informato; il coordinatore non decide e, a team cancellato, le approvazioni pendenti dei figli vengono cancellate.
- **Niente canali liberi.** Solo `team_messages` (validata per tipo/dimensione, redatta, persistita); output di tool/file sono `untrusted`; niente memoria/contesto condiviso né messaggi fuori mailbox; ogni lettura passa da API autenticata; il contenuto è dato, non istruzione.
- **Limiti.** `max_agents`, `max_concurrency`, `max_depth=1`, `max_tasks`, `max_messages`, `timeout_seconds`, `max_coordinator_turns`, budget team/agente/task; worker senza `subagent` né team; team annidato via workflow fuori v1.
- **Redazione.** `Redactor` su payload messaggi, titoli/descrizioni task, summary, log; eventi/audit solo ID, tipi, stati, conteggi, durate, percentuali; mai testo di task/messaggi/risultati in SSE, audit o log; l'API restituisce contenuto redatto e `body_bytes`.

## 5. Eventi SSE, audit, contatori

Nuovi tipi (envelope `run_id` = team run; i figli emettono i propri con `run_id` figlio): `team.started {team_id, strategy, members, coordinator_agent_id}`, `team.plan.updated {task_count, added}`, `team.task.started {task_id, key, agent_id, child_run_id, attempt}`, `team.task.finished {task_id, key, status, child_run_id, error_code?}`, `team.task.reassigned {task_id, from_agent_id, to_agent_id, reason?}`, `team.agent.started/finished {agent_id, child_run_id, task_id?, kind, status}`, `team.budget.warning {scope, agent_id?, task_id?, used, limit, pct}`, `team.budget.exhausted {scope, agent_id?, task_id?, limit}`, `agent.message {agent_id, from_agent_id, to_agent_id, type, message_id, task_id?}` (già in contratto; nessun body). Figli: `run.status`, `approval.requested/resolved`, `usage.updated`, `tool_call.*`, `run.error` con `run_id=child_run_id`, correlati da `team.agent.started/finished`. Aggiornare `contract.md` §7.2 e `EventType`/schemi OpenAPI.
Audit (hash chain, `details` senza contenuti): `agent_profile.created/updated/deleted`, `team.created/updated/deleted`, `team.run.started/completed/failed`, `team.task.created/reassigned/cancelled`, `team.lease.acquired/denied`, `team.message.sent` (`message_id, type, to, bytes`), `team.agent.spawned`, `team.budget.exhausted`, più gli audit esistenti dei figli (`approval.*`, `run.*`, `tool.executed`).
Contatori (`RunCounters`): `team_tasks_total/done/failed/running`, `team_agents_used/spawned`, `team_messages_sent`, `team_approvals_pending`, `team_coordinator_turns`; `usage` aggregato come sopra.

## 6. Fette e test

**Fetta 1 (v1 minima, uscita Fase 7).** Migration; CRUD agenti/team (ETag/If-Match/idempotenza/versione); team run `supervisor` con 2–3 agenti, DAG con dipendenze e parallelismo limitato (`max_concurrency` 1–2); mailbox tipizzata; budget team/agente; `GET /runs/{id}`, task, messaggi; cancel/pause/resume; approvazioni dei figli visibili e decidibili; eventi/audit; recovery. Test (`tests/test_team_*.py`, mock provider come `test_subagents.py`): ordine dipendenze (il dipendente non parte prima del produttore), `max_concurrency=1` serializza / `=2` sovrappone due task R0, isolamento (un worker non vede il messaggio dell'altro), tipi/limiti messaggio, budget agente → solo ramo fermo + evento, budget team → sintesi parziale e stato `budget_exhausted`, cancel/pause/resume, crash simulato (child running → recovery → resume senza attempt duplicato), approvazione figlio → task `waiting_approval` → decisione → ripresa, nessuna escalation (tool fuori profilo, `subagent`/`team.*` negati a worker e non-coordinatore, spawn oltre `max_agents` rifiutato), SSE e audit senza contenuti.
**Fetta 2.** `pipeline` e `fan_out_fan_in`; lease e task di scrittura (parallelo su path disgiunti, conflitto → `lease_conflict`, `shell.exec` con lease `**`), reassign/cancel task, question worker → turno `resolving`, sintesi con attribuzione/conflitti, `team.agent.spawn` con soglia di approvazione; test `test_team_strategies.py`, `test_team_leases.py`, `test_team_synthesis.py`.
**Fetta 3.** `independent_review`, `consensus` a round limitati, template profili/team, metriche costi/qualità per team e agente, UI Agenti & team + board + mailbox + trace, stress test concorrenza SQLite. A2A (TEAM-10) è Fase 9, fuori da M-01.

## 7. Limiti dichiarati e decisioni aperte

- **Worker singolo:** un team run occupa il worker fino alla fine; team paralleli o run interattivi attendono. Mitigazione futura: pool worker o scheduler team dedicato con claim separato. Aperto: priorità tra run top-level.
- **Budget:** cap pre-chiamata + rilettura transazionale; chiamate in volo possono sfondare di poco. Aperto: prenotazione per chiamata (stima token/costo) se i test mostrano scostamenti; il pool credenziali prenota già, il team no.
- **Checkpoint/rewind:** nessun checkpoint per-tool nei figli, nessun rewind del team in v1; il merge dei file tra task resta esplicito (coordinatore/manuale). Aperto: snapshot per task e merge a tre vie.
- **SQLite:** scritture concorrenti dipendono da WAL + `busy_timeout`; default `max_concurrency=2`, stress test obbligatorio prima di alzare il cap; Postgres non in v1.
- **Coordinatore:** un child run per turno (contesto fresco da board + mailbox) evita stato nascosto ma ripete token; `max_coordinator_turns`. Aperto: contesto persistente con checkpoint del coordinatore.
- **Da congelare in OpenAPI/contratto:** classe `R7_team_control` (con approvazione sicurezza), campi `TeamLimits` aggiuntivi, percorso `GET /runs/{id}/team/*` (vs `/teams/{id}/runs`), filtro `team_run_id` su `/approvals`, assenza del body nei messaggi SSE, default di `spawn_approval_threshold`. A2A, team annidati, agenti remoti e streaming token-per-token dei worker restano fuori v1.
