# ADR-0019 — Subagenti read-only sincroni (v1)

- **Stato:** Accettato (Fase 5, 2026-12-20); implementato come prima fetta.
- **Contesto:** Codex e OpenCode usano subagenti con contesto separato. In mYagent un subagente può ridurre il contesto del parent e isolare ricerca/review; team persistenti e background sono molto più complessi. Il worker è singolo e il budget del parent non deve essere aggirato.
- **Decisione:**
  - Tool `subagent` disponibile solo nei run agent del parent (non chat, non figli), con `{task, profile?: researcher|reviewer|explorer}`; niente system prompt libero.
  - Il figlio è un run `kind="subagent"` con `parent_run_id`, `mode="agent"`, `autonomy="manual"`, contesto/messaggi propri; può usare **solo tool R0** e non può delegare; profondità massima 1, massimo 3 figli per parent.
  - Esecuzione **sincrona** (parent in attesa); nessun background/parallelo/ripresa del figlio in v1. Il figlio eredita il target del parent, non i permessi di approvazione; R2+ non sono delegabili.
  - Budget del parent = proprio consumo + consumo dei figli (iterazioni/tool call/token/costo); usage registrato sul run figlio, nessun doppio conteggio nelle summary. `RunCounters.subagent_calls` conta i figli; i contatori del parent restano i propri.
  - Il report al parent è un tool result `provenance=untrusted`; eventi/audit `subagent.started/finished` senza contenuti. Pausa/cancel del parent fermano il figlio al boundary successivo.
- **Motivazione:** isola il contesto e prova il modello di delega con superficie di rischio minima (R0), senza aprire team, background o permessi ereditati. Mantiene il worker e i budget semplici.
- **Conseguenze/limiti:** niente delega di scrittura/shell, niente parallelo, niente override modello, niente resume del figlio; un chiamata LLM in volo può completare prima del boundary. Background/parallelo, R2+ con approvazioni e team persistente richiedono un ADR successivo.
- **Alternative scartate:** subagenti R1+ in-process (approvazioni non gestibili), team persistente subito (troppo scope), contesto condiviso (perde l'isolamento), esecuzione fuori budget (bypass).
- **Riferimenti:** `docs/research/agent-feature-adoption.md`, requisito AGENT-16, `runtime/subagents.py`, `docs/api/contract.md` §7.1.4.
