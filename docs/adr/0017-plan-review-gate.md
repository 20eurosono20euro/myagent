# ADR-0017 — Plan Review: approvare il piano prima di eseguire

- **Stato:** Accettato (Fase 5, 2026-12-20); implementazione in corso.
- **Contesto:** Auto Prompting v2 genera un piano strutturato e poi lo esegue autonomamente. Cline separa Plan e Act (in Plan mode si legge/discute senza modificare), Aider distingue `/ask`/`/code`/`/architect`, OpenCode ha agenti `plan` e `build`. Per task costosi o rischiosi l'utente deve poter rivedere il piano prima che parta il primo tool. L'esecuzione di un piano approvato non deve però diventare un permesso per azioni R2+.
- **Decisione:**
  - Introdurre `plan_review=true` (solo run agent, richiede `auto_prompt=true`): dopo il piano iniziale il run va in `paused` con `pause_reason=plan_review`, prima di ogni task o tool.
  - Il piano è modificabile in pausa con `PATCH /runs/{run_id}/plan` e `If-Match` su `plan_version`; le modifiche sono validate, incrementano la versione e sono tracciate.
  - `POST /runs/{run_id}/plan/approve` richiede `plan_version` corrente e porta il run a `running`; versione errata → 409 `plan_version_conflict`. Le approvazioni dei tool restano separate e non vengono ereditate.
  - Il gate vale per il piano iniziale; i replan successivi di Auto Prompting restano automatici. `POST /runs/{id}/resume` non deve aggirare il gate.
  - **Limite dichiarato:** questa fetta non esegue esplorazione read-only durante la pianificazione; una sotto-fase Plan con soli tool R0 (stile Cline/OpenCode) è il passo successivo e non va spacciata per già presente.
- **Motivazione:** basso costo architetturale (riusa piano, versione e checkpoint esistenti), alto valore di controllo; separa "decidere cosa fare" da "poterlo fare". Evita di riusare le approvazioni dei tool per un oggetto di natura diversa.
- **Conseguenze:** nuovo `pause_reason` e due eventi; stato/checkpoint più ricchi; la UI deve mostrare piano in revisione e comandi di approvazione; test di non esecuzione prima dell'approvazione. Nuovo punto in cui un run può fermarsi.
- **Alternative scartate:** esecuzione automatica del piano (comportamento attuale, non adatto a task rischiosi), riusare `ApprovalRequest` dei tool (semantica e hash diversi), modalità Plan-only separata (più API e stato per la prima fetta).
- **Riferimenti:** `docs/research/agent-feature-adoption.md`, `docs/01-requirements.md` AGENT-15, `docs/02-architecture.md`, `docs/api/contract.md`, Cline Plan & Act, Aider chat modes, OpenCode Agents.
