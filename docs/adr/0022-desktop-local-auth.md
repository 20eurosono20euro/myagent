# ADR-0022 — Desktop locale: bootstrap, pairing e step-up senza terminale

- **Stato:** Accettato (Fase 4, 2026-12-21)
- **Contesto:** l'MVP desktop (Tauri 2 + React) deve poter partire su Fedora
  senza chiedere all'utente di aprire un terminale, pur mantenendo due principi
  già decisi: l'admin API esiste solo su `127.0.0.1:8766` (ADR-0012) e non
  esiste amministrazione remota; le azioni admin richiedono una sessione
  interattiva recente (`admin_recent_seconds`), rinnovabile solo con uno
  step-up locale il cui token monouso è scritto da `myagentd admin-token` in
  `$XDG_RUNTIME_DIR/myagentd/admin-token.json` (0600, TTL 120 s). Il POC Tauri
  (ADR-0023) e il client TS (B1) hanno bisogno di un flusso unico, verificabile
  e senza segreti nella WebView.
- **Decisione:**
  1. **Endpoint.** Il client di default parla con due base URL: operatore
     `http://127.0.0.1:8765/api/v1` e admin `http://127.0.0.1:8766/api/v1`.
     Entrambi sono sovrascrivibili dalla configurazione del guscio (non
     segreta); l'admin resta loopback e non viene mai esposto in tailnet. Le
     route admin sul listener operatore continuano a rispondere `404`
     (ADR-0012; copertura in `tests/test_api.py` e nel gate OpenAPI A1).
  2. **Primo avvio (nessun dispositivo).** Il daemon scrive il segreto di
     bootstrap in `$XDG_RUNTIME_DIR/myagentd/bootstrap.json` (0600, TTL 600 s,
     già implementato). Il guscio Tauri, stesso utente Unix del daemon,
     **legge il file nativo e chiama lui stesso** `POST /auth/bootstrap` sul
     listener admin; il segreto e i token non transitano mai nel JavaScript
     della WebView e non finiscono in log. Dopo il successo il file è rimosso
     dal backend. La CLI `myagentd bootstrap-token` resta per headless/recupero.
  3. **Pairing di un desktop.** Se esistono già dispositivi ma il desktop non è
     registrato, il flusso resta quello del contratto §3: un admin locale (un
     altro dispositivo admin o la CLI sul host) avvia `POST /auth/pairing/start`
     con `Idempotency-Key`, il desktop esegue `complete` sul listener operatore,
     l'admin conferma con `confirm`, il desktop ritira i token con `claim`
     sull'operatore. Anche qui `complete`/`claim` sono chiamate del guscio o del
     client TS; nessun token in URL. Se l'unico admin è il desktop stesso, il
     recupero è locale via CLI sull'host (stesso principio dell'ultimo admin non
     revocabile via API).
  4. **Token.** Access e refresh restano **solo in memoria** nel client TS per
     B1/POC; la persistenza del refresh nel keyring OS e il refresh automatico
     all'avvio sono di C4 (guscio Tauri maturo) e non cambiano il contratto.
     Mai `localStorage`, file in chiaro o log.
  5. **Step-up.** Quando un'azione admin risponde `403 forbidden` perché la
     sessione non è più recente, il guscio Tauri espone un comando nativo
     (`step_up`) che legge `$XDG_RUNTIME_DIR/myagentd/admin-token.json` (0600),
     invia il token a `POST /auth/step-up` sul listener admin con l'access token
     admin corrente e restituisce al JS solo `{reauthenticated,
     authenticated_at, admin_recent_until}`. Il token di ri-autenticazione non
     entra mai nella WebView né nel client HTTP generico. In un browser senza
     guscio lo step-up non è disponibile: il client TS lo segnala come capacità
     assente (`StepUpUnavailableError`) e la UI indica di ripetere l'azione
     dall'app desktop locale o dalla CLI (`myagentd admin-token`).
  6. **Che cosa non cambia.** Nessun endpoint admin sul listener operatore,
     nessuno step-up remoto o via rete, nessuna auto-approvazione, nessun
     segreto in configurazione del client. La UI riporta lo stato di
     connessione reale (`/health`, `/status`) e non simula il collegamento.
- **Motivazione:** usa i meccanismi già esistenti (file 0600 nella runtime dir
  dell'utente, TTL brevi, token monouso) evitando di esporre admin in rete o di
  mettere segreti nel canale WebView; il guscio nativo è l'unico che può leggere
  file con i permessi dell'utente, quindi è il posto giusto per bootstrap e
  step-up. Il flusso è testabile senza GUI: l'API resta chiamabile da TestClient
  e il client TS usa un `stepUpTokenProvider` iniettabile nei test.
- **Conseguenze:**
  - `myagentd admin-token` resta il meccanismo di rinnovo; non serve un
    endpoint/CLI nuovo per l'MVP, solo il comando nativo del guscio in C4.
  - Il desktop senza keyring (B1/POC) perde la sessione al riavvio: accettabile
    e dichiarato finché C4 non aggiunge la persistenza nel keyring.
  - Un browser normale (preview `pnpm preview` o browser esterno) può usare il
    listener operatore con token in memoria, ma non bootstrap/step-up: mostrerà
    lo stato "non collegato"/capacità admin non disponibile.
- **Alternative scartate:** esporre l'admin listener in tailnet (viola
  ADR-0012 e la superficie di attacco); far leggere il token di step-up alla
  WebView (segreto in JS, rischio XSS); endpoint di step-up remoto (decisione
  rimandata a un ADR futuro); chiedere all'utente di copiare token dal terminale
  (UX inaccettabile per l'MVP desktop).
- **Riferimenti:** `docs/api/contract.md` §3, `docs/03-security.md` §3.1–3.2.1,
  ADR-0012, ADR-0023, `services/myagentd/myagentd/auth/service.py`,
  `services/myagentd/tests/test_api.py`, `tests/test_api_security.py`.
