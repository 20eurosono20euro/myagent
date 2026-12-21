# Modalità di permesso: come si vedono, si capiscono e si cambiano

> 21 dicembre 2026 · Perimetro: anteprima React desktop (`StartView`, `ConversationView`, `Sidebar`, `App`, `preview/*`, `styles/*`), [04-design-system.md](../04-design-system.md), i tre `ui-round2-*`, [contract.md](../api/contract.md). Per DSH: `permission-presets` e `ui-permission-presets` (catalogo, picker nel composer, gate di conferma, label `Read Only / Workspace Write / Full access / Auto review`, badge `EXP` da non copiare). Read-only: scritto solo questo file.
>
> Fonti DSH: `/home/neokov/neokov/deepseek-harness/packages/interaction/permission-presets` e `packages/client/ui-permission-presets`.

## Tesi

Una sola modalità, un solo controllo, nel composer. L'utente deve capire tre cose: cosa l'agente può toccare, chi decide (la policy, il modello o lui), cosa è collegato. Il nome non deve rassicurare: «Accesso completo» e «Revisione automatica» si spiegano da soli e si confermano esplicitamente. Niente badge, niente card, niente pannelli: il valore corrente e una frase bastano.

## 1. Nomi, descrizioni, default

| id API | etichetta utente | descrizione (una frase) |
|---|---|---|
| `read-only` | **Sola lettura** | «Legge file e risponde; non modifica nulla e non esegue comandi che scrivono.» |
| `workspace-write` | **Scrittura nel progetto** | «Modifica i file del progetto; comandi e accessi fuori dal progetto ti chiedono il ok (se la sandbox non c'è, chiede sempre).» |
| `danger-full-access` | **Accesso completo** | «Nessuna sandbox e nessuna conferma: può modificare qualsiasi file e lanciare comandi sul computer.» |
| `auto-review` | **Revisione automatica** | «Sperimentale, senza sandbox: lo stesso modello controlla ogni azione prima di eseguirla; può sbagliare, consuma token e se nega decide tu.» |

- **Default:** `workspace-write`, preselezionato in Home e marcato `Predefinita` nel picker. Il default lo decide il server, mai il client.
- **Auto-review:** chi rivede è lo stesso modello della conversazione, non un giudice più affidabile; ogni azione controllata consuma token in più (va detto nel gate, non solo nel tooltip). Se nega o se la revisione fallisce/timeout/risposta non valida, l'azione **non parte** e la decisione passa a te: mai `allow` silenzioso. Il fallimento si mostra come richiesta di approvazione, non come errore rosso.
- **Sola lettura:** si offre solo se il server la fa rispettare da tutti i tool; altrimenti non compare nel catalogo. Meglio nessuna modalità che una finta.
- **Via «Livello di autonomia»** (`Manuale / Assistita / Autonoma`): è lo stesso asse (quando chiedere) con un'altra scala, e «Autonoma» suona come «Accesso completo» senza esserlo. `autonomy` resta nel contratto come dettaglio di policy; l'utente vede solo la modalità di permesso.
- **Default pericoloso:** se il server propone come default `danger-full-access` o `auto-review`, Home la mostra ma non invia finché non si conferma il gate.

## 2. Dove si sceglie

- **Un solo punto per il valore corrente:** `select` nativo nella riga azioni del composer, a sinistra di `Invia`/`Avvia`, in Home e in Conversazione. Label accessibile «Modalità di permesso»; il valore visibile è il testo del select. Sotto, la descrizione della modalità corrente (una riga, 12px, lascia il colore neutro; il testo dice «senza sandbox» quando serve). Nessun selettore in testa al thread, nessun badge in sidebar, nessuna voce in palette.
- **Home:** la modalità fa parte del messaggio (stessa cosa che si vede è quella che parte). `Opzioni avanzate` resta solo per pianificazione e passaggi. **Impostazioni:** una riga documento `Permessi` (solo admin) con `Modalità predefinita`: «Valgono per le nuove conversazioni; quelle già aperte non cambiano.», stesso gate. Nessun'altra impostazione di permessi.
- **Thread già avviato:** lo stesso select resta attivo; il cambio vale dall'azione successiva, non tocca un'azione in corso né un'approvazione già in attesa. Finché il server non conferma, il select mostra il valore precedente con `Cambio…`; se rifiuta (`409 invalid_state`) resta il precedente e compare un errore inline. Cambio solo sulla conversazione corrente.
- **Anteprima senza backend:** niente selettore che cambia solo stato locale, niente `<select disabled>` (una finta affordance è peggio di nessuna). Mostrare il valore come testo (`Permessi: Scrittura nel progetto`), la descrizione e la nota `In anteprima: il cambio modalità arriva con il server.`. Rimandare: picker, gate, cambio a runtime, riga Impostazioni, approvazioni e stati di auto-review.

## 3. Stati e feedback

| Situazione | Dove | Cosa vede l'utente | Da evitare |
|---|---|---|---|
| Sola lettura / sandbox | composer | Descrizione della modalità; «senza sandbox» solo per Accesso completo e Revisione automatica | Badge, pallini, seconda riga di allerta |
| Richiesta di approvazione | thread, al posto dell'azione | Blocco inline (non modale): comando/diff esatto, rischio, scadenza, `Approva` / `Rifiuta`; segnale solo sulla conversazione in sidebar | Toast, inbox, badge su ogni messaggio |
| Auto-review in corso | riga tool | `In revisione…` solo se supera ~400 ms; altrimenti nulla | Spinner, testo che lampeggia, annunci live per ogni chiamata |
| Auto-review nega | thread | Stesso blocco di approvazione, titolo `Revisione automatica: azione bloccata. Decidi tu.` e motivo del modello | Far credere che sia un errore del server |
| Auto-review fallita | thread | Stesso blocco, `Revisione automatica non riuscita: decidi tu.` (fail-closed) | Eseguire l'azione «intanto» |
| Utente rifiuta | riga tool | `Non eseguito (negato)`; run in pausa (`approval_rejected`) | Errore rosso o allarme |
| Revisione approva | — | Nessun segnale in UI; solo audit | Un OK verde per ogni azione |
| Cambio modalità | composer | `role="status"`: `Modalità: {etichetta}.`; errore inline se rifiutato | Ottimismo: mostrare il nuovo valore prima dell'ack |
| Gate Accesso completo / Revisione automatica | dialogo | Titolo, descrizione di §1, checkbox obbligatoria `Ho capito i rischi`, `Attiva` disabilitato finché non è spuntata; `Annulla`/Esc | Conferma senza checkbox o solo con colore |

Anti-slop: nessun `EXP`, nessun badge di modalità ripetuto, niente card; una descrizione per composer, non per messaggio. Il colore è solo un rinforzo, le parole fanno il lavoro.

## 4. Accessibilità e responsive

- **Semantica:** `<label>` visiva o `sr-only` «Modalità di permesso» + `<select>` nativo; descrizione collegata con `aria-describedby`. Gate: `role="dialog"` + `aria-modal`, titolo e descrizione via `aria-labelledby`/`aria-describedby`, focus nel dialogo, trap, Esc = Annulla, focus restituito al select.
- **Stati:** successo cambio in `role="status"` (polite), errore in `role="alert"`. Nessuna live region per la revisione in corso.
- **Tastiera:** Tab al select, frecce/Invio nativi; nessuna scorciatoia che raggiunga Accesso completo o Revisione automatica (niente ciclo da tastiera); il gate non si conferma con Invio implicito.
- **Testo e contrasto:** label 13px, descrizioni/note 12px minimo; avvisi con icona + parole, non solo ambra/rosa; verificare i token `--muted`/`--amber` su `--bg` a 12px (≥4.5:1).
- **Target e layout:** aree ≥40px (44px su mobile), focus 2px lilla. A 320–759px il select va su una riga propria sopra le azioni, a piena larghezza se serve; etichette che vanno a capo, mai troncate con ellissi (`Revisione automatica` deve restare leggibile). Il gate diventa foglio a piena larghezza con scroll. Da 760px select a sinistra di `Invia`; a 1600 il contenuto resta ≤760px. Zoom 200% senza scroll orizzontale.

## 5. Contratto API

- **Campo e valori:** `permission_mode` ∈ `read-only | workspace-write | danger-full-access | auto-review`; default `workspace-write`. `auto-review` è il valore pubblico; se il backend parla DSH, il mapping `auto-review ↔ auto` sta nell'adapter.
- **Catalogo:** `GET /api/v1/permission-modes` (listener operatore, scope `read`) → `{default, items:[{id, available, requires_confirmation, experimental?}]}`. Niente etichette dal server: la copy italiana sta nel client. Il client mostra solo gli `available`; un id sconosciuto non si seleziona.
- **Lettura:** `permission_mode` in `GET /conversations`, `GET /conversations/{id}`, `GET /runs/{id}`. Default in `GET /api/v1/settings` come `permissions.default_mode` (modifica admin con `If-Match`).
- **Nuova conversazione:** `POST /api/v1/conversations` accetta `permission_mode?`; omesso → default del server; valore non disponibile → `422 validation_error`. `POST /conversations/{id}/messages` accetta `permission_mode?` e lo applica atomicamente al turno aggiornando la conversazione: elimina la corsa tra select e invio.
- **Cambio a runtime:** `PATCH /api/v1/conversations/{id}` body `{permission_mode}` (scope `write`). Vale dalla decisione di tool successiva; un'approvazione pending resta com'è; `409 invalid_state` se non applicabile ora. Evento SSE `permission.changed` `{conversation_id, permission_mode, previous, ts, changed_by}`; `run.permission_mode` riflette il valore effettivo.
- **Auto-review che nega:** non è un errore HTTP. Il revisore nega → `approval.requested` con `source:"auto-review"` e `review:{decision:"deny", reason, model}`; il tool non parte, il run va in `waiting_approval`. Il client decide con `POST /approvals/{id}/decision`: se approva, il tool parte; se rifiuta, `approval.resolved`, `tool_call.end.status="denied"` e `error.code="policy_denied"`, run `paused` con `pause_reason="approval_rejected"` (regola attuale). Revisione fallita/timeout/risposta non valida → stesso percorso, `review.status="failed"`, mai `allow` silenzioso. La revisione che approva non produce eventi visibili: solo audit.
- **Errori:** al client bastano `policy_denied` (tool negato) e `approval_expired` (scadenza); nessun codice nuovo per auto-review. `approval.requested` va esteso con `source` e `review`; `tool_call.end.status` con `denied`.

## 6. Copy pronta (10 stringhe chiave, oltre a etichette e descrizioni di §1)

| Uso | Stringa |
|---|---|
| Gate Accesso completo, titolo | `Attivare Accesso completo?` |
| Gate Revisione automatica, titolo | `Attivare la Revisione automatica?` |
| Checkbox di conferma | `Ho capito i rischi` |
| Nome accessibile del select / tooltip | `Modalità di permesso: {etichetta}. {descrizione}` |
| Nota anteprima | `In anteprima: il cambio modalità arriva con il server.` |
| Cambio rifiutato | `Modalità non cambiata: {motivo}. Riprova.` |
| Approvazione dopo auto-review (negata) | `Revisione automatica: azione bloccata. Decidi tu.` |
| Approvazione dopo auto-review (fallita) | `Revisione automatica non riuscita: decidi tu.` |
| Riga Impostazioni, etichetta | `Modalità predefinita` |
| Riga Impostazioni, descrizione | `Valgono per le nuove conversazioni; quelle già aperte non cambiano.` |

`Attiva` / `Annulla` / `Riprova` / `Approva` / `Rifiuta` sono i verbi standard già in uso.

## Proposta di UI in 5 righe

1. Nel composer (Home e chat): select `Modalità di permesso` a sinistra di `Invia`, valore corrente visibile, una descrizione di 12px sotto.
2. Default `Scrittura nel progetto`; `Accesso completo` e `Revisione automatica` richiedono il gate con checkbox; la controparte pericolosa resta scritta nella descrizione.
3. In `Opzioni avanzate` sparisce `Livello di autonomia`; in `Impostazioni` una sola riga `Permessi > Modalità predefinita` (admin).
4. Thread avviato: stesso select, cambio dall'azione successiva, niente effetti retroattivi; approvazioni e revisione sono blocchi inline nel thread, non card né toast.
5. In anteprima: solo valore statico + descrizione + nota «arriva con il server»; il resto arriva col backend.

## 3 decisioni da confermare

1. La modalità di permesso **sostituisce** `Livello di autonomia` in Home (consigliato) oppure i due assi convivono?
2. Default `workspace-write` con gate obbligatorio per `danger-full-access` e `auto-review`, **anche** quando sono il default del server?
3. Auto-review: negazione **e** fallimento portano sempre a una tua approvazione (fail-closed, consigliato), e il valore API pubblico è `auto-review` (mappato su DSH `auto`)?
