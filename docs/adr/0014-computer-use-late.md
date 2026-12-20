# ADR-0014 — Computer use desktop dopo la 1.0, tramite bridge opzionale

- **Stato:** Accettato come direzione (Fase 3, 2026-12-20); implementazione **non** iniziata.
- **Contesto:** [DeskDive v0.2.0](https://github.com/lymvista/DeskDive/tree/v0.2.0) (MIT OR Apache-2.0, Rust) dimostra un modello pragmatico di computer use locale: cattura schermo, input mouse/tastiera, HUD, takeover fisico, stop immediato e gate distruttivo che solo un click locale può confermare. mYagent non ha oggi questa capacità. È ad alto rischio: screenshot possono contenere segreti e un agente può cliccare/scrivere in modo irreversibile; Wayland nativo è incompleto e Windows/macOS richiedono test propri.
- **Decisione:**
  - Il computer use desktop è un **obiettivo ultimo**, Fase 11, **dopo la 1.0 stabile**. Non entra in MVP, 0.1 o 1.0.
  - Prima implementazione da valutare: **bridge MCP opzionale** verso il binario DeskDive (versione/commit pinnati), processo separato, disattivabile, **non** dipendenza obbligatoria del core.
  - I tool `desktop_observe`/`desktop_act`/`session_*` sono esposti solo a **sessioni interattive locali**; listener operatore/Android non possono avviarli né influenzarli. Restano soggetti a policy mYagent (R4 sensibile, R5 distruttivo) e al gate locale di DeskDive; nessuna conferma remota.
  - Nessuna provider key di mYagent è condivisa con il bridge. Screenshot non finiscono in chiaro nei log o nella memoria non cifrata.
  - L'harness resta mYagent (ADR-0015): il loop decisionale, il contesto, le policy, le approvazioni, la memoria e l'audit non vengono delegati a DeskDive. DeskDive è un backend di cattura/input sostituibile.
  - Un toolset nativo mYagent potrà sostituire il bridge solo con un ADR successivo; non si copia codice né si promette parità di piattaforma.
- **Motivazione:** la separazione osservazione/azione, il gate locale non aggirabile e la sessione supervisionata sono un buon modello di sicurezza; il bridge riduce il tempo di arrivo e mantiene isolato un componente in rapida evoluzione. Rimandarlo protegge il percorso verso 0.1/1.0 e permette di testare prima auth, policy e multipiattaforma.
- **Conseguenze:** nuove richieste CUSE-01..09 in `docs/01-requirements.md`, backlog dedicato in roadmap Fase 11, analisi in `docs/research/deskdive-v0.2.0.md`. Richiede threat model aggiornato, test su display reali, verifica licenze di terze parti e una UI di consenso locale. Nessun lavoro di questa fase.
- **Alternative scartate:** integrare DeskDive nel core come dipendenza (rischio e lock-in), forkare il progetto (manutenzione), esporlo ai client remoti (rischio inaccettabile), promettere Wayland nativo/Windows/macOS senza test.
- **Riferimenti:** `docs/research/deskdive-v0.2.0.md`, `docs/01-requirements.md` §2.15, `docs/05-roadmap.md` Fase 11, `docs/03-security.md`.
