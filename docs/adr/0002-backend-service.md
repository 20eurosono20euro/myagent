# ADR-0002 — Backend Python/FastAPI come servizio autonomo

- **Stato:** Accettato (Fase 2, 2026-12-20)
- **Contesto:** servono orchestrazione agenti, adapter provider, API tipizzate, test e un ecosistema maturo per estrarre testo/PDF, MCP, Pydantic e AI. Il backend deve sopravvivere alla chiusura della finestra e funzionare come servizio su più OS.
- **Decisione:** `myagentd` in **Python 3.12+**, **FastAPI**, **Pydantic 2**, **SQLAlchemy 2**, **Alembic**, **SQLite in WAL**, **REST/JSON + SSE**, OpenAPI 3.1. È un servizio utente autonomo (systemd --user su Fedora; LaunchAgent/SCM in futuro). Il client Tauri non lo incorpora obbligatoriamente. Un POC di packaging (PyInstaller onedir) e un POC Tauri precedono il blocco definitivo dello stack.
- **Motivazione:** ecosistema AI/Python, velocità di sviluppo, OpenAPI e codegen, tipizzazione Pydantic, strumenti di test. SQLite dà zero amministrazione e backup semplice per il single-user; SQLAlchemy/Alembic preservano la via a PostgreSQL.
- **Conseguenze:**
  - Packaging Python e avvio a freddo vanno misurati; se il peso è eccessivo, l'alternativa è Rust/Axum (non un fork di apicluster).
  - Single writer: un solo processo `myagentd` per data directory; lock OS obbligatorio.
  - I segreti non vivono nella configurazione: il vault ha un'interfaccia separata.
  - Le migrazioni devono essere testate e avere backup pre-migrazione.
- **Alternative scartate:** Rust/Axum (prestazioni/packaging migliori ma ecosistema agenti/estrazione da costruire; piano B), Go, Node/Nest (nessun vantaggio decisivo per questo dominio).
- **Riferimenti:** `docs/research/technology-and-platforms.md`, `docs/02-architecture.md`, `docs/api/contract.md`.
