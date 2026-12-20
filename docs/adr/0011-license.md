# ADR-0011 — Licenza Apache-2.0 e politica dipendenze

- **Stato:** Accettato (Fase 2, 2026-12-20)
- **Contesto:** mYagent è un prodotto open source multipiattaforma, con possibile adozione commerciale e contributi esterni. `apicluster` è MIT. Le dipendenze devono restare compatibili con la distribuzione.
- **Decisione:**
  - Licenza del progetto: **Apache License 2.0** per il nuovo codice mYagent.
  - Le parti derivate da `apicluster` mantengono il copyright/notice MIT; nessun codice copiato senza attribuzione.
  - DCO per i contributi (niente CLA obbligatorio in questa fase); trademark non concesso dalla licenza.
  - Policy dipendenze: MIT/BSD/Apache/ISC compatibili; MPL/LGPL/GPL/AGPL solo con review e approvazione esplicita; SBOM e license scan in CI.
- **Motivazione:** Apache-2.0 offre una garanzia brevettuale esplicita, è ampiamente adottata da aziende e comunità, e non impone copyleft sul plugin ecosystem. MIT è più semplice ma senza patent grant; AGPLv3 protegge meglio i servizi di rete ma può frenare adozione e contributi in ambienti commerciali, e non è necessaria per un prodotto local-first.
- **Conseguenze:** mantenere `LICENSE`, `NOTICE`, avvisi di terze parti e SBOM; verificare licenze di ogni nuova dipendenza; non includere moduli GPL/AGPL per default.
- **Riferimenti:** `LICENSE`, `NOTICE`, `CONTRIBUTING.md`, `docs/research/competitive-landscape.md` (licenze dei concorrenti), `docs/research/apicluster-analysis.md`.
