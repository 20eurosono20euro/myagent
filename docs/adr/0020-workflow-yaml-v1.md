# ADR-0020 — Workflow YAML v1: definizioni validate prima del motore

- **Stato:** Accettato (Fase 6 anticipata, 2026-12-21); CRUD e validazione implementati, motore non ancora.
- **Contesto:** il contratto prevede workflow YAML versionati con nodi start/agent/team/condition/parallel/loop/approval/subworkflow/end. Il runtime agentico è maturo, ma un motore di workflow completo (DAG, parallelismo, loop limitati, checkpoint per nodo, scheduler) è un blocco a sé. Salvare definizioni non validate o dichiarare eseguibili nodi che il motore non gestisce creerebbe workflow che falliscono a metà o promesse false.
- **Decisione:**
  - In v1 si salvano solo definizioni **validate**: schema YAML, un solo `start`, almeno un `end`, `next`/`on_true`/`on_false` validi, id univoci, archi verso nodi esistenti, nessun ciclo (DAG), limiti 64 KiB/100 nodi/300 archi.
  - Tipi ammessi in v1: `start`, `end`, `agent`, `tool`, `approval`, `condition`. `team`, `parallel`, `loop`, `subworkflow` sono **rifiutati esplicitamente** finché non esistono nel motore.
  - Persistenza versionata con ETag forte; `PATCH`/`DELETE` richiedono `If-Match`; il report di validazione è salvato con la definizione e restituito da `POST /workflows/{id}/validate`.
  - Nessun endpoint di esecuzione in questa fetta; `POST /workflows/{id}/runs`, scheduler e nodi avanzati arrivano dopo, con lo stesso runtime (run/step/eventi/checkpoint/audit).
- **Motivazione:** basso rischio, base dati e API stabili per la UI e per il motore; fail-fast sugli errori di definizione; nessun contenuto YAML in log/audit.
- **Conseguenze:** i workflow con loop/parallelo non sono ancora esprimibili; la UI Workflow non può avviare run; il motore dovrà migrare le definizioni v1 senza romperle. `team` e `workflow` restano concetti distinti.
- **Alternative scartate:** salvare YAML non validato e fallire a runtime; supportare subito tutti i nodi con stub; usare un motore esterno (Temporal/n8n) nel core.
- **Riferimenti:** `docs/api/contract.md` §8.1, `docs/01-requirements.md` WF-01..WF-03, `services/myagentd/myagentd/workflows/`.
