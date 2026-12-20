# ADR-0009 — API REST/SSE con OpenAPI 3.1

- **Stato:** Accettato (Fase 2, 2026-12-20)
- **Contesto:** desktop Tauri e Android devono usare lo stesso backend, con streaming, riconnessione, versioning e client generati. WebSocket è utile ma più difficile da attraversare e da trattare come stream ripartibile.
- **Decisione:** REST/JSON + SSE come canale principale; un solo endpoint `/api/v1/events` con filtri e `Last-Event-ID`; WebSocket solo per terminale/sessioni live; OpenAPI 3.1 versionato in `docs/api/openapi.yaml` come sorgente contract-first; client TypeScript/Kotlin generati e testati; due listener operatore/admin (ADR-0012); errori RFC 9457; idempotenza e ETag; bearer token opachi, niente cookie di sessione. Versioning `/api/v1`, deprecazione esplicita. L'admin API è servita solo su loopback e non dalla tailnet.
- **Conseguenze:** streaming SSE via `fetch` con header; eventuale ticket monouso per EventSource; niente RPC ad hoc; il contratto è un artefatto di release.
- **Riferimenti:** `docs/api/contract.md`, `docs/02-architecture.md`, `docs/research/technology-and-platforms.md`.
