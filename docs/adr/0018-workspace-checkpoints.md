# ADR-0018 — Checkpoint del workspace in store ombra, rewind esplicito

- **Stato:** Accettato (Fase 5, 2026-12-20); implementato.
- **Contesto:** Claude Code, Cline e OpenCode offrono rewind dei file dopo le modifiche dell'agente. Il checkpoint di run di mYagent serve a riprendere l'esecuzione, non a ripristinare file; usare il Git dell'utente creerebbe commit/stash indesiderati. Il ripristino può cancellare modifiche umane se non è esplicito.
- **Decisione:**
  - Uno store ombra **content-addressed** sotto `data_dir` (0700/0600) con manifest per checkpoint; nessun commit/stash/branch nel repository del progetto. Snapshot **iniziale** all'avvio del run agent e **after_tool** dopo ogni tool che può scrivere (anche se fallisce); i tool R0 non generano snapshot.
  - Scope: root progetto; esclusi VCS, dipendenze/cache, `.env*`, chiavi, symlink, file speciali, file oltre 2 MiB e limiti di numero/byte. Oltre i limiti: `partial`/`failed` con motivo, non ripristinabile.
  - Rewind solo su run terminali, con `confirm=true`; conflitto con modifiche non attribuibili → 409 `checkpoint_conflict` e `force=true` esplicito. Ripristino atomico, path safety, nessuna modifica a stato run/conversazione.
  - Non annulla shell, rete, processi, database o Git; non è un backup. Lo store è dato locale sensibile e va trattato come tale.
- **Motivazione:** basso attrito per l'utente, indipendenza da Git, deduplica e audit; il ripristino è un'azione consapevole, non un effetto collaterale.
- **Conseguenze:** costo I/O per repository grandi (mitigato da limiti/config), necessità di retention e GC, UI di conferma/anteprima; il rewind della conversazione resta CKPT-04 (non in questa fetta). Le modifiche di shell vengono catturate nello stato file ma gli effetti esterni no.
- **Alternative scartate:** commit Git automatici nel repo utente, copia integrale non deduplicata, rewind implicito, "snapshot = backup".
- **Riferimenti:** `docs/research/agent-feature-adoption.md`, requisiti CKPT-01..03, `docs/03-security.md` §20, `checkpoints/store.py`/`service.py`.
