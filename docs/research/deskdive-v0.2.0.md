# DeskDive v0.2.0 — analisi e collocazione in mYagent

- **Data:** 20 dicembre 2026 · **Fonte:** repository `lymvista/DeskDive`, tag `v0.2.0`, commit `2fbecbb10422d497c9d5ae5f5815acf7d56155dc` (release 16 dicembre 2026).
- **Metodo:** clone locale del tag in `/tmp` (non nel repository), lettura di README, `Cargo.toml`, `LICENSE-*`, `SECURITY.md`, `NOTICE`, `skills/deskdive/SKILL.md`, `src/mcp.rs`, `src/control/gate.rs`, `deskdive.example.toml`.
- **Vincolo:** questa analisi **non integra** DeskDive e non ne copia codice. Serve a decidere se, quando e come mYagent possa offrire una funzione di *computer use* desktop.

## 1. Cos'è

DeskDive è un agente/controllore desktop nativo in Rust che osserva lo schermo, invia input a mouse e tastiera, mostra un HUD sopra le finestre e può essere usato da un modello (DeepSeek, Gemini Live, Ollama, endpoint OpenAI-compatibili o worker CUDA locali) oppure da un agente esterno via **server MCP stdio**.

Nel repository v0.2.0:

- **Licenza:** `MIT OR Apache-2.0` (entrambi i testi presenti).
- **Rust:** edition 2024, `rust-version = 1.89`; binary release dichiarato ~16,3 MB, senza Electron/Chromium.
- **Superfici:** CLI `deskdive` (`run`, `mcp`, `doctor`, `bench`, `register`), MCP stdio, HUD nativo, cattura X11; moduli per X11, Wayland (feature gated), Windows e macOS.
- **MCP tools** (in `src/mcp.rs`): `desktop_observe` (PNG + geometria display), `desktop_act` (azione o update semantico con envelope anti-stale), `overlay_annotate`, `session_status`, `session_resume`, `session_stop`.
- **Modelli:** configurazione a profili in TOML (`fast`, `reason`, `live`, `whisper`, `grounder`, `dexter`, `vlx`, `router`); chiavi in ambiente o `~/.config/deskdive/env`, non nei file TOML.
- **Sicurezza dichiarata:** il movimento fisico del mouse o un tasto riprendono il controllo e mettono la sessione in pausa; doppio Escape/Stop termina; le azioni distruttive si fermano in `Reviewing` e richiedono un click **locale** su Confirm; le chiamate MCP non possono confermare né aggirare il gate (`SECURITY.md`, `src/control/gate.rs`, UI copy).
- **Wayland:** supporto feature-gated; la cattura nativa è parziale (grim/KWin ScreenShot2) ma **non** input/HUD nativi nella v0.2.0. Su un desktop Wayland con XWayland la sessione viene guidata via XWayland finché non si sceglie esplicitamente Wayland; in Wayland nativo le azioni che toccano il desktop sono rifiutate. La piattaforma primaria testata è Linux X11.

I numeri di performance nel README (capture 1080p 5,74 ms p50, Stop 10,74 ms, loop 49,32 ms/step, ecc.) sono dichiarati dall'autore e **non sono stati riprodotti** in questa sede. Le build macOS/Windows sono pubblicate ma non risultano testate live nel README; vanno considerate non verificate.

## 2. Perché è interessante per mYagent

mYagent ha già nella ricerca browser automation e code execution, ma non un **controllo nativo del desktop**. DeskDive mostra un modello di sicurezza pragmatico che vale la pena studiare:

1. **Separazione osservazione / azione**: `desktop_observe` e `desktop_act` sono distinti; le azioni portano un envelope con sessione, generazione, revisione e observation id per rifiutare comandi basati su uno stato vecchio.
2. **Gate distruttivo locale**: un'azione pericolosa non può essere confermata da un agente remoto o da MCP; serve il click fisico sulla HUD.
3. **Takeover umano**: mouse/tastiera riprendono il controllo; doppio Escape/Stop termina; input tenuti rilasciati.
4. **HUD esclusa dalla cattura**: l'interfaccia di controllo non entra negli screenshot che il modello vede.
5. **Superficie MCP**: un agente come mYagent può usarlo come *tool provider* esterno senza incorporarne il planner o i segreti.

## 3. Collocazione consigliata: obiettivo ultimo, non MVP

**Decisione:** trattare il computer use desktop come **Fase 11, dopo la 1.0 stabile**, non come funzionalità dell'MVP o della 0.1.

Motivi:

- richiede un controllo diretto del desktop dell'utente: rischio di prompt injection, esfiltrazione tramite schermo e azioni irreversibili;
- è fortemente dipendente da OS e compositor; Wayland nativo è ancora incompleto, e Windows/macOS richiedono test dedicati;
- il modello di autorizzazione di mYagent (R4 sensibile, R5 distruttivo, conferma locale) deve essere già stabile e testato;
- non si vuole che un agente remoto (Android, desktop connesso da fuori) possa pilotare lo schermo di casa senza una catena di sicurezza e un consenso esplicito;
- l'ecosistema si muove rapidamente: integrarlo troppo presto significherebbe legare il core a un singolo progetto/versione.

**Implementazione preferita (da rivalutare in Fase 11):** un **bridge opzionale MCP** verso il binario DeskDive, non un fork né una dipendenza obbligatoria del core. mYagent userebbe i suoi tool (`desktop_observe`, `desktop_act`, `overlay_annotate`, `session_status`, `session_resume`, `session_stop`) come strumenti di un agente locale, con policy e audit propri. In alternativa, un toolset nativo mYagent potrà sostituire il bridge se il controllo di HUD/sicurezza non sarà sufficiente.

**Ruolo dell'harness:** mYagent resta il solo proprietario del loop decisionale,
del contesto, dei provider, delle policy, delle approvazioni, della memoria e
dell'audit. DeskDive, nel bridge, è un **motore di osservazione/attuazione
sostituibile**: non decide il piano, non gestisce i segreti di mYagent e non può
confermare un'azione distruttiva.

## 4. Integrazione proposta quando sarà il momento

### 4.1 Bridge MCP

- rilevamento del binario `deskdive` e della versione; nessuna installazione automatica silenziosa;
- avvio come processo figlio stdio, con env minimo; **nessuna condivisione delle provider key di mYagent**;
- `desktop_observe` classificato **R4 sensibile** (lo screenshot può contenere segreti) e sempre escluso dai log; `desktop_act` classificato **R5**;
- doppio controllo: policy mYagent + gate locale di DeskDive; mYagent non deve mai poter confermare `Reviewing`;
- l'esecuzione è consentita **solo in una sessione interattiva locale**; il listener operatore/Android non può invocare i tool di computer use in v1;
- `session_stop` sempre disponibile, anche durante un'azione in corso;
- auditing di chi ha avviato, quali coordinate/azioni, esito, screenshot referenziati (non nel log) e costi;
- output/input limitati, rate limit, scadenza sessione, blocco dell'auto-resume dopo il takeover.

### 4.2 Cosa non fare

- Non esporre `desktop_act` a un agente remoto senza una presenza locale.
- Non salvare screenshot in chiaro nei log o nella memoria; se servono, cifrarli e applicare retention.
- Non duplicare le provider key in `~/.config/deskdive/env`: per il bridge MCP il planner è mYagent; per la modalità interattiva di DeskDive, l'utente configura DeskDive separatamente e ne è responsabile.
- Non promettere Wayland nativo o macOS/Windows: la matrice va verificata per versione.
- Non copiare il codice: licenza compatibile (MIT/Apache-2.0), ma il riuso va fatto con attribuzione e test propri.

### 4.3 Dipendenze e rischi

| Rischio | Impatto | Mitigazione |
|---|---|---|
| Screenshot con dati sensibili | Alto | R4, cifratura/retention, no log, HUD esclusa, opt-in per app/finestra |
| Input injection (prompt injection → click) | Alto | R5, conferma locale, allowlist di app, nessun agente remoto, audit |
| Gate distruttivo aggirato | Alto | Non fidarsi solo del planner; mantenere gate locale indipendente; test di bypass |
| Wayland/OS non supportati | Medio | Matrice esplicita; X11/XWayland prima, Wayland solo quando input/HUD saranno pronti |
| Screenshot remoti? | Alto | Solo sessione locale; divieto esplicito per listener operatore e push |
| Versione/API DeskDive che cambia | Medio | Pin della versione e del commit; contratto MCP verificato; bridge isolato |
| Provider key in file DeskDive | Medio | Documentare separazione; il bridge MCP non le usa; audit |
| Licenza di terze parti | Basso | Verificare `NOTICE`/`THIRD_PARTY_LICENSES` della versione scelta prima di distribuire |
| Doppio HUD/notifiche | Basso | Coordinare visualizzazione con il design system, non bloccare la v1 |

## 5. Stima indicativa (solo Fase 11)

| Attività | Classe | Note |
|---|---|---|
| Bridge MCP + venv/processo figlio + pin versione | L | ~2–3 settimane-uomo |
| Policy R4/R5, sessione locale obbligatoria, audit e redazione | L | ~3 settimane-uomo |
| Integrazione UI (stato, stop, consenso, log, screenshot cifrati) | M | ~2 settimane-uomo |
| Test X11/XWayland, matrice Windows/macOS, limiti Wayland | M | ~2–3 settimane-uomo |
| Threat model, test di prompt injection, pen test | M | ~2 settimane-uomo |

Stima complessiva indicativa: **~11–13 settimane-uomo**, da rivedere dopo un POC e con la versione DeskDive scelta. Non è un impegno né un requisito della 0.1.

## 6. Fonti

Tutte consultate il 20 dicembre 2026:

- Repository e tag: <https://github.com/lymvista/DeskDive/tree/v0.2.0> (commit `2fbecbb10422d497c9d5ae5f5815acf7d56155dc`).
- README: <https://github.com/lymvista/DeskDive/blob/v0.2.0/README.md>.
- Licenze: `LICENSE-MIT`, `LICENSE-APACHE` nel tag.
- Sicurezza: `SECURITY.md` e `src/control/gate.rs` nel tag.
- Tool MCP: `src/mcp.rs` nel tag.
- Configurazione: `deskdive.example.toml` e `skills/deskdive/SKILL.md` nel tag.
- `Cargo.toml` per versione Rust, licenza e dipendenze.

**Stato di verifica:** struttura del sorgente e documentazione lette; nessun test runtime di DeskDive, nessuna esecuzione del binario, nessuna verifica indipendente dei benchmark o delle build Windows/macOS.
