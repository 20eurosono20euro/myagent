# ADR-0005 — Estensioni: MCP dual-era, Agent Skills e manifest nativo

- **Stato:** Accettato (Fase 2, 2026-12-20)
- **Contesto:** mYagent deve estendersi senza diventare un sistema chiuso. MCP è lo standard di fatto ma è in evoluzione (revisione 2026-07-28 stateless, legacy ≤2025-11-25). Le skill Claude Code sono un superset di Agent Skills; plugin e hook includono codice non portabile.
- **Decisione:**
  - Client MCP **dual-era**; stdio e Streamable HTTP; supporto moderno e legacy da progettare fin dall'inizio.
  - Agent Skills + `AGENTS.md` come formati portabili; import Claude Code in **dry-run** con report supportato/adattato/non supportato.
  - Formato nativo `myagent-plugin.yaml` con permessi default-deny, digest SHA-256, firma Ed25519/Sigstore, lockfile, runtime in processo separato. Nel MVP nessun plugin/hook in-process.
  - Hook nativi opt-in, sandboxati, senza auto-approvazione; marketplace rimandato.
  - `apicluster` non è un framework di estensioni e non viene importato.
- **Conseguenze:** sicurezza e compatibilità richiedono test e documentazione; nessuna promessa di "compatibilità totale Claude"; gli import non eseguono codice.
- **Riferimenti:** `docs/research/extensibility-and-protocols.md`, `docs/03-security.md`, `docs/02-architecture.md`.
