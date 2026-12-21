# ADR-0021 — Agenti e team: definizioni validate prima del runtime

- **Stato:** Accettato (M-01 parte 1, 2026-12-21); CRUD e validazione implementati, runtime non ancora.
- **Contesto:** il contratto e `docs/research/team-design.md` descrivono team multi-agente, task DAG, mailbox persistente e coordinatore. Il runtime è un blocco successivo e delicato (un solo worker, sub-run, approvazioni, budget, lock). Salvare team non validati o esporre l'avvio di run team senza orchestrazione creerebbe promesse non mantenute.
- **Decisione:**
  - Profili agente (`agents`) e team (`teams`, `team_members`) sono risorse versionate sul listener admin, con ETag forte, `If-Match` su PATCH/DELETE, validazione completa prima del salvataggio e audit senza contenuti.
  - I campi sono quelli di OpenAPI `AgentProfile*`/`Team*`; `limits` estende il sottoinsieme OpenAPI con `max_tasks`, `max_messages`, `max_coordinator_turns`, `spawn_approval_threshold` (da `team-design.md`), `max_depth` è fissato a 1 in v1.
  - I segreti accidentali nelle definizioni sono rifiutati; `provider_id` referenzia un provider esistente.
  - `DELETE` è hard delete; un agente membro/coordinatore di un team non è eliminabile (`409 agent_in_use`); i team non hanno ancora run attivi da proteggere.
  - Nessun endpoint di esecuzione team in questa fetta; `POST /runs` con `kind="team"` resta da implementare con l'orchestratore.
- **Motivazione:** basso rischio, API e schema stabili per UI e runtime; fail-fast su definizioni incoerenti; niente permessi auto-concessi.
- **Conseguenze:** UI Agenti/Team resta non collegata; il runtime dovrà leggere gli snapshot di versione; `Idempotency-Key` su POST e storico versioni restano da aggiungere.
- **Riferimenti:** `docs/research/team-design.md`, `docs/api/contract.md` §8.2, `services/myagentd/myagentd/team/`.
