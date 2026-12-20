# ADR-0008 — Workflow YAML, visuale opzionale

- **Stato:** Accettato (Fase 2, 2026-12-20)
- **Contesto:** i workflow devono essere riusabili, versionabili, testabili e ossidi eseguibili da API/scheduler. Un editor visuale è utile ma non deve essere l'unica sorgente.
- **Decisione:** YAML versionato con JSON Schema come sorgente di verità; nodi start/agent/team/tool/condition/parallel/loop bounded/approval/subworkflow/end; condizioni in linguaggio sicuro senza eval; checkpoint durevoli; trigger manuale/API/schedulato; editor visuale che genera/legge lo stesso YAML è post-v1 (non blocca la 0.1). Ogni nodo produce eventi e costi. I workflow riusano il runtime dei run.
- **Conseguenze:** test/diff/versioning semplici; l'editor visuale può attendere; il motore deve essere robusto contro crash e side effect duplicati.
- **Riferimenti:** `docs/02-architecture.md`, `docs/01-requirements.md`, `docs/research/competitive-landscape.md`.
