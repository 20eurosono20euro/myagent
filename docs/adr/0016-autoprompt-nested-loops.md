# ADR-0016 — Auto Prompting v2 con loop annidati

- **Stato:** Accettato (Fase 5, 2026-12-20)
- **Contesto:** il runtime ha un ciclo agente con tool calling e un Auto Prompting minimale (un piano sintetico prima del loop). Non basta per task complessi: serve un ciclo esterno che verifichi l'esito e ripiani, un livello per attività con prompt mirati e il ciclo tool interno. Senza limiti espliciti, loop annidati diventano costosi e difficili da fermare; senza verifica onesta, "verified" diventa una promessa vuota.
- **Decisione:**
  - **Tre livelli**: (1) round loop `plan/refine → task → verify → replan`; (2) task loop sui task del piano; (3) tool loop interno già esistente. Ogni livello ha limiti e checkpoint.
  - `input.auto_prompt=true` abilita Auto Prompting v2; `budget.max_loop_rounds` limita i round esterni (default 2 con auto-prompt, 1 altrimenti; hard cap di settings).
  - Il piano è strutturato (`summary`, `tasks`, `assumptions`, `verification_criteria`) e versionato; ogni replan incrementa `plan_version`. Il prompt per task è generato dall'harness, deterministico e tracciabile, non è un permesso.
  - Il verifier è una chiamata LLM separata senza tool, etichettata `model_self_review`: `verified` richiede almeno un'evidenza `passed=true`; parse fallito o evidenza vuota danno `unverified`/`failed`. Un verifier modello non è una verifica indipendente.
  - Feedback del verifier → replan se restano round; altrimenti il run può completare con `verification=failed/unverified`, mai con `verified`.
  - Tutte le chiamate LLM (piano, task, verifier) consumano `max_iterations`, token, costo e tool call del budget globale. Gli output dei tool restano non fidati; policy e approvazioni non si ereditano dal self-prompt.
  - Checkpoint salva round, task_index, fase, piano, messaggi e pending: pausa/approvazione/ripresa continuano lo stesso punto; nessun task già done viene rieseguito.
  - Eventi API: `plan.updated`, `plan.task.started/finished`, `loop.round.started/finished`, `verification.updated` con round opzionale. Contatori: `loop_rounds`, `replans`, `tasks_completed`.
- **Motivazione:** il metodo "task → prompt → esecuzione → verifica → replan" è più efficace di un singolo loop su task lunghi, ma solo se i limiti e la verifica sono espliciti. Tenere i tre livelli nel runtime proprio (non in un framework) preserva audit, resume e sicurezza.
- **Conseguenze:** più chiamate LLM e più stato nel checkpoint; costo e latenza aumentano (mitigati da `max_loop_rounds` e budget). Il fake provider va esteso con un piano e un verifier deterministici. La UI deve mostrare round, task, verifier e replan, non solo il testo finale.
- **Alternative scartate:** un loop unico (non verifica/ripiana), agenti esterni che si auto-verificano senza etichetta (overclaim), loop illimitati "fino a riuscire" (costo/sicurezza), verifier con tool propri (rischio eccessivo e approvazioni aggirabili).
- **Riferimenti:** `docs/02-architecture.md` §7.2, `docs/01-requirements.md` AGENT-07/08/09/13/14, `docs/03-security.md` §18, `docs/api/contract.md` §7, `docs/api/openapi.yaml`.
