# Gap analysis — cosa resta da fare (21 dicembre 2026)

Nove analisi indipendenti, read-only, sul codice al commit `c4d9742`. Servono a
rispondere a «cosa c'è da svolgere?» con evidenze verificate, non con lo stato
dichiarato nei documenti.

| File | Ambito | Sintesi |
|---|---|---|
| [01-backend-runtime.md](01-backend-runtime.md) | Runtime/core backend | Motore workflow e runtime team assenti; verifier non indipendente; limiti dichiarati; API di prodotto mancanti |
| [02-api-contract.md](02-api-contract.md) | Contratto ↔ implementazione | 88/158 operazioni implementate; 70 mancanti; drift status/header/idempotenza/schema; blocchi UI |
| [03-security.md](03-security.md) | Sicurezza (F-01..F-16) | Chiusi F-01/02/03/07/08/11; parziali F-04/05/06/09/10/12/13/15/16; aperto F-14 (budget/token); audit non centralizzato |
| [04-ui.md](04-ui.md) | UI/UX | Nessun client API/auth; feature backend senza UI; debito copy/onestà/stati; 12 prossimi lavori |
| [05-android.md](05-android.md) | Android | Onboarding + layer Ktor mock; pairing E2E, sessione, SSE, chat, run, approvazioni, notifiche, release |
| [06-platform-release.md](06-platform-release.md) | Tauri, packaging, CI | Niente guscio Tauri/RPM; dipendenze `-devel` mancanti; CI senza Tauri/Android/screenshot/firma/SBOM; backup e CLI servizio assenti |
| [07-extensibility.md](07-extensibility.md) | MCP, skill, plugin, memoria, scheduler, export, token API, push, DeskDive | Inventario 22 voci; primo blocco post-MVP; stime |
| [08-qa-docs.md](08-qa-docs.md) | Test, doc, tracciabilità | 321+17+84 test; niente contract test/E2E reali/visual/a11y; drift documentale; ~46% Must fatto nel campione |
| [09-priorities.md](09-priorities.md) | Piano decisionale | **Da leggere per primo**: percorso MVP desktop dal basso, 3 orizzonti, tagli, rischi, scenari 1/4 settimane |

## Sintesi in 6 righe

1. Il backend è solido ma si usa solo via API/CLI; la UI è un'anteprima con dati
   di esempio e non chiama il backend; Android ha solo onboarding + layer API
   mock; Tauri/packaging non esistono.
2. Il collo di bottiglia è il percorso **installo → configuro una chiave → chat
   → approvo un'azione**, oggi interrotto da contratto, client/auth e
   guscio/packaging.
3. Prima dell'MVP desktop: gate di conformità API, decisione bootstrap/pairing/
   step-up, POC Tauri + packaging, client TS/auth, chat pilota con streaming,
   Provider e chiavi, run/approvazioni/costo in UI, Tauri+RPM, backup, QA e
   sicurezza residua.
4. **Workflow F1 e runtime team F1 sono rimandati dopo l'MVP desktop** (design
   pronti in `docs/research/workflow-engine-design.md` e `team-design.md`).
5. Residui sicurezza da chiudere prima di esporre il servizio: audit
   centralizzato, F-14 budget/token, F-12 limiti, F-04 istruzioni, F-13
   ticket/SSE, TOCTOU rewind.
6. Il file di ripresa per la prossima sessione è
   [`../../RIPRESA-PROGETTO.txt`](../../RIPRESA-PROGETTO.txt).
