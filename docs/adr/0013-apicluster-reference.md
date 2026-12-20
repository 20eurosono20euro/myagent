# ADR-0013 — apicluster come riferimento esterno, non come dipendenza

- **Stato:** Accettato (Fase 1, 2026-12-20)
- **Contesto:** nella workspace è presente `apicluster/`, un repository Git separato (branch `release/v1.0.0`, 56 file modificati e 10 non tracciati al momento dell'analisi, nessun remote/tag `v1.0.0`) con licenza MIT. È un proxy single-user OpenAI/Anthropic con un pool di chiavi maturo, ma senza cifratura a riposo, multi-utente, provider nativi, workflow o agenti. La licenza MIT consente il riuso con attribuzione.
- **Decisione:**
  - `apicluster/` non è dipendenza, non è fork del core e non viene versionato nel nuovo repository; è escluso via `.gitignore` e resta un checkout locale di riferimento.
  - Non si copia codice in questa fase. Se in futuro si estrarrà il nucleo del pool o utility di affinity/reset/masking, sarà un task dedicato, con test propri, attribuzione MIT in `NOTICE` e licenza MIT inclusa.
  - Non si riusano l'editor `.env`, l'egress proxy per chiave/UA override, l'autenticazione single-token o la console come codice.
  - Il repository mYagent ha una storia Git propria; l'eventuale integrazione di codice esterno è tracciata con commit e attribuzione.
- **Motivazione:** il working tree di apicluster non è una revisione immutabile; usarlo come dipendenza renderebbe mYagent non riproducibile e legato a policy vendor-specific, configurazione `.env` e assenza di vault. Il valore è nelle idee e in una libreria piccola, non nel monolite.
- **Conseguenze:** nessun segreto o file di apicluster entra nel repository; l'analisi e le raccomandazioni sono in `docs/research/apicluster-analysis.md`. Un clone pulito di mYagent non contiene `apicluster/`; chi vuole riprodurre l'analisi può clonarlo separatamente. L'eventuale estrazione richiede revisione delle licenze delle dipendenze e un ADR successivo se cambia il modello di riuso.
- **Riferimenti:** `docs/research/apicluster-analysis.md`, `NOTICE`, `docs/06-initial-tasks.md` (T-01/T-02).
