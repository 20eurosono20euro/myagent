# ADR-0006 — Runtime agentico durevole proprio

- **Stato:** Accettato (Fase 2, 2026-12-20)
- **Contesto:** un agente deve pianificare, usare tool, fermarsi, riprendere, chiedere approvazioni e restare sotto budget. I framework esterni sono utili come riferimenti ma cambiano e impongono astrazioni; il prodotto deve essere indipendente.
- **Decisione:** implementare un runtime proprio con run/step/eventi/checkpoint, scheduler durevole, policy engine, budget, verifier e Auto Prompting. LangGraph/AutoGen possono essere valutati come librerie opzionali, non come core nascosto. Nessun tool parte senza valutazione della policy; il contesto esterno è marcato e non fidato.
- **Stato di un run:** queued → planning → running → (waiting_approval) → verifying → completed/failed/cancelled/budget_exhausted; paused/interrupted riprendibili dal checkpoint.
- **Motivazione:** controllo su sicurezza, costi, resume, audit e portabilità; nessun lock-in su un framework che può essere archiviato (AutoGen) o cambiare.
- **Conseguenze:** più codice da scrivere e testare; in cambio il comportamento è osservabile e la sicurezza è integrata. I workflow e i team riusano lo stesso engine.
- **Riferimenti:** `docs/02-architecture.md`, `docs/03-security.md`, `docs/research/competitive-landscape.md`.
