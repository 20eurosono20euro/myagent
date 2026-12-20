# ADR-0007 — Orchestrazione multi-agente governata

- **Stato:** Accettato (Fase 2, 2026-12-20)
- **Contesto:** i subagenti sono utili; i team liberi senza coordinatore, budget o ownership sono costosi e imprevedibili. mYagent vuole team realmente utilizzabili.
- **Decisione:** team = profili agente + strategia + budget + limiti di concorrenza. Il coordinatore crea un task DAG; ogni task è assegnato a un agente con contesto, permessi e budget propri. Messaggi tramite mailbox persistente e tipizzata (`request`, `result`, `question`, `status`, `artifact`); niente chat libera non tracciata. Il coordinatore serializza le scritture o assegna lease per file; delega con profondità/numero/budget limitati. Strategie: supervisore, pipeline, fan-out/fan-in, review indipendente, consenso limitato.
- **Conseguenze:** risultati attribuibili e costo controllabile; più complessità UI/engine in Fase 7; nessuna auto-escalation di permessi.
- **Riferimenti:** `docs/02-architecture.md`, `docs/01-requirements.md`, `docs/research/competitive-landscape.md`.
