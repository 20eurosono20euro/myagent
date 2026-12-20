# ADR-0015 — mYagent è un agent harness, non un wrapper

- **Stato:** Accettato (Fase 3, 2026-12-20)
- **Contesto:** mYagent deve essere un ambiente agentico completo, non una UI sopra un modello o sopra un altro agente. La richiesta di aggiungere computer use (DeskDive) come obiettivo ultimo rende necessario fissare il confine: mYagent possiede il ciclo agente, il contesto, le policy, le sessioni, i tool, i provider e l'osservabilità; motori esterni (computer use, agenti di terzi, framework, MCP) sono capacità sostituibili, non il nuovo cervello del prodotto.
- **Decisione:**
  - **mYagent è l'harness**: loop plan → act → observe → verify, sessioni durevoli, contesto e compattazione, provider/adapter, tool registry, policy engine, approvazioni, memoria, subagenti/team, workflow, audit, costi ed eventi vivono nel core.
  - Il client desktop/Android è un client dell'harness; non esegue il loop. I provider sono adapter; MCP, skill e plugin sono estensioni; DeskDive o altri motori di computer use sono **backend di capacità** chiamati dall'harness.
  - Un agente/framework esterno può essere eseguito come **tool/backend opzionale** (via MCP/ACP) ma non sostituisce il core, non possiede le policy e non vede/gestisce i segreti di mYagent.
  - La compatibilità con Claude Code, Codex, ACP, A2A o DeskDive è un adapter, non un'architettura alternativa.
- **Motivazione:** senza questo confine il prodotto diventerebbe un aggregatore fragile: perderebbe controllo su autonomia, budget, audit e sicurezza, e dipenderebbe dalla roadmap di un terzo. Il valore di mYagent è l'harness governato che può cambiare modello, provider, tool e motore computer-use senza riscrivere il prodotto.
- **Conseguenze:** il loop e la policy sono la parte più protetta e testata; integrazioni esterne sono processi/adapter isolati, con contratti e versioni; nessun "agente esterno" può auto-approvarsi. La UI e i client espongono le capacità dell'harness, non quelle di un singolo fornitore.
- **Riferimenti:** `docs/02-architecture.md`, `docs/01-requirements.md`, `docs/adr/0014-computer-use-late.md`, `docs/research/deskdive-v0.2.0.md`.
