# ADR-0003 — Adapter per dialetto, pool multi-chiave e vault

- **Stato:** Accettato (Fase 2, 2026-12-20)
- **Contesto:** i provider non sono equivalenti; un provider logico deve poter avere più API key; le chiavi dello stesso progetto/organizzazione condividono spesso i limiti. Le chiavi non devono mai arrivare a client, plugin o prompt.
- **Decisione:**
  - Adapter per dialetto (`openai_responses`, `openai_chat`, `anthropic_messages`, `gemini`, `openai_compatible`, `ollama`, `lmstudio`), non un unico client "OpenAI-compatible".
  - Un `Provider` logico con N `Credential`; un `QuotaGroup` condiviso; strategie priority/round-robin pesato/least-used/sticky; lease, token bucket, cooldown, circuit breaker, budget ledger.
  - Failover trasparente solo prima del primo contenuto utile; dopo un delta o un tool eseguito non si rigioca automaticamente.
  - Segreti solo nel backend: KEK nel keyring OS (o passphrase Argon2id in headless), DEK per segreto, AES-256-GCM, AAD; niente fallback in chiaro.
  - `apicluster` non è una dipendenza né un fork: solo riferimento e, con attribuzione MIT, eventuale estrazione del nucleo del pool.
- **Conseguenze:** più lavoro di adapter/test ma nessuna assunzione falsa di capacità; il costo è controllabile per chiave/gruppo/run; i client non hanno bisogno di chiavi e possono essere revocati.
- **Riferimenti:** `docs/research/providers-and-credentials.md`, `docs/research/apicluster-analysis.md`, `docs/03-security.md`.
