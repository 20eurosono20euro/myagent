# Design Android — mYagent (Kotlin + Jetpack Compose, Material 3)

> **Stato:** specifica di design proposta. **Implementazione parziale
> (2026-12-21):** in [`apps/android`](../../apps/android) esiste l'onboarding
> Compose in 3 passi + riepilogo con tema, validazione locale,
> ViewModel/StateFlow e layer di rete Ktor/OkHttp per il pairing. Sono
> collegati, solo su richiesta esplicita ("Verifica connessione" al passo 3):
> `GET /health`, `POST /auth/pairing/complete`,
> `POST /auth/pairings/{pairing_id}/claim` e `.../cancel`; il riepilogo resta
> "Anteprima locale" finché non arriva un token reale. Non ci sono ancora QR o
> fotocamera (codice e `pairing_id` si incollano a mano), polling automatico
> della conferma admin, Keystore/persistenza dei token (solo in memoria),
> refresh automatico, logout, endpoint autenticati, notifiche né le altre
> schermate descritte qui. Il manifest dichiara solo `INTERNET`; cleartext solo
> per loopback. Dettagli e limiti in
> [`apps/android/README.md`](../../apps/android/README.md). Lo scheletro usa i
> token caldi di [`docs/04-design-system.md`](../04-design-system.md) §3.1 (la
> §2.1 è allineata). Data: 2026-12-21.
> Riferimenti: [requisiti](../01-requirements.md) (`AND-*`, `AUTH-05`, `REM-06/07`),
> [architettura](../02-architecture.md), [sicurezza](../03-security.md),
> [design system](../04-design-system.md), [contratto API](../api/contract.md),
> [ADR-0004](../adr/0004-android-native.md).
> **Vincolo:** ogni schermata usa solo endpoint del contratto attuale; ciò che
> richiede un'API non ancora prevista è elencato come dipendenza e non simulato.

## 1. Principi

1. **Client thin, server autorevole.** Android non esegue agenti/tool, non apre il DB, non conserva provider key. Run, approvazioni, policy, costi e stato arrivano dal backend; il client non li ricalcola né li anticipa.
2. **Un pollice, un'intenzione.** Composer e azioni principali nella metà bassa dello schermo; una sola CTA primaria per schermata; nessuna sidebar desktop.
3. **Controllo in movimento.** Fermare un run, approvare o rifiutare e leggere lo stato richiedono pochi tocchi, ma le azioni sensibili mostrano sempre comando, scope, hash e scadenza.
4. **Onestà dello stato.** Cache, dati vecchi, code offline e funzioni non disponibili sono dichiarati ("non aggiornato", "in coda", "solo desktop"). Nessun pulsante decorativo, nessun dato demo, nessuna azione finta.
5. **Sicurezza nel percorso.** Keystore, TLS, niente segreti provider, notifiche senza contenuti sensibili di default: sono vincoli di progetto, non opzioni.
6. **Stessa identità, altra ergonomia.** Palette e tipografia vengono dal design system; struttura, densità e interazione sono proprie del mobile.

## 2. Tema e token

Tema **solo scuro** in v1, dynamic color (Material You) disabilitato, font inclusi nell'APK (nessun download remoto). Material 3 fornisce struttura e stati; i colori sono i token mYagent adattati.

### 2.1 Colore (ruoli Material 3)

| Ruolo | Valore | Uso / nota |
|---|---|---|
| `background` / `onBackground` | `#15120f` / `#f2eadf` | Fondo app, testo primario |
| `surface` / `onSurface` | `#1b1713` / `#f2eadf` | Superfici base |
| `surfaceContainerLow` / `Container` / `High` / `Highest` | `#1b1713` / `#1e1a15` / `#221d17` / `#27211a` | Card, barre, sheet, menu |
| `onSurfaceVariant` | `#a99d8c` | Testo secondario (contrasto ≥4,5:1 su `#221d17`) |
| `primary` / `onPrimary` | `#c9b7d5` / `#1c1620` | Testo accentato, icone, link, focus |
| Pulsanti pieni (override brand) | `#f2eadf` / `#15120f` | CTA primarie (crema, non viola) |
| `primaryContainer` / `onPrimaryContainer` | `#2c2433` / `#e0d3e8` | Superfici accentate sobrie |
| `secondary` / `onSecondary` | `#b29bc3` / `#1c1620` | Indicatori e stati attivi |
| `secondaryContainer` / `onSecondaryContainer` | `#2a2330` / `#e0d3e8` | Pillola della tab attiva, chip |
| `tertiary` / `onTertiary` | `#a4bd9b` / `#16200f` | Mint spento: attivo/operativo |
| `error` / `onError` | `#c7a0a2` / `#2a1415` | Errore e distruttivo |
| `outline` / `outlineVariant` | `#6f6553` / `#332c23` | Bordi interattivi / decorativi |
| Stato semantico | mint `#a4bd9b`, ambra `#d4b07a`, rosa `#c7a0a2`, blu `#9eb3bf` | Sempre con icona + etichetta, mai solo colore |

Niente gradienti, glow o viola saturo (#7c3aed/#8b5cf6/#c4b5fd): il tema è caldo e
piatto, come la UI desktop. Contrasto minimo AA (4,5:1 testo, 3:1 UI); il rosa
errore è sempre accompagnato da testo; focus/errore non dipendono dall'animazione.

Grandi aree viola sature vietate; il viola pieno è per CTA, focus e stati attivi; la tab attiva usa `secondaryContainer`. Contrasto minimo AA (4,5:1 testo, 3:1 UI); il rosa errore è sempre accompagnato da testo; focus/errore non dipendono dall'animazione.

### 2.2 Tipografia

| Stile | Font | Peso | Dimensione/riga | Uso |
|---|---|---|---|---|
| Display / Headline | Serif di sistema (Newsreader non incluso nello scheletro) | 500 | 30/36, 24/30 sp | Home, titolo schermata, stato vuoto |
| Title large / medium | Serif di sistema | 500 | 20/26, 16/22 sp | Sezioni, header card/sheet |
| Body large / medium | Sans di sistema | 400 | 16/24, 14/20 sp | Messaggi chat / testo UI |
| Label large | Sans di sistema | 600 | 14/20 sp | Bottoni, tab, chip |
| Monospace | JetBrains Mono | 400/500 | 13/18 sp | Comandi, hash, ID, percorsi, costi |

Nello scheletro attuale i font sono quelli di sistema (nessun file font nell'APK): Newsreader, Inter e JetBrains Mono verranno inclusi quando ci sarà il packaging; il testo corrente usa il sans di sistema come da design system §7.3. Minimo operativo 12 sp; nessun maiuscolo salvo etichette brevi; tracking negativo solo ≥24 sp; cifre tabulari per costi e contatori; dimensioni in `sp` e altezze flessibili (testo che va a capo, mai clipping).

### 2.3 Forma, spazio, movimento

- Base 4 dp: margini schermata 16 dp; gap 8/12/16 dp; target ≥48×48 dp con ≥8 dp tra azioni adiacenti. Card 16 dp, input e bottoni 12 dp, sheet 24 dp in alto, dialog 20 dp, chip a pillola; bordo 1 dp `outlineVariant`, superfici piatte con elevazione tonale, niente ombre pesanti.
- Motivo orbitale solo dove aiuta: linea/nodi sottili negli stati vuoti e nell'indicatore di run attivo; decorativo, escluso da TalkBack.
- Movimento 140–220 ms, easing standard/easeOut, rispetta la scala animazioni di sistema. Con animazioni ridotte: nessun pulse/spin, stato statico con icona e testo; transizioni in dissolvenza o istantanee. Infinita solo la pulsazione del run attivo; niente parallax o animazioni decorative.

## 3. Navigazione e struttura

- **Una Activity**, Jetpack Compose, Navigation Compose, ViewModel + stato UI immutabile per destinazione. Client HTTP Kotlin generato dall'OpenAPI; Ktor o OkHttp per REST e SSE; Room + SQLCipher per la cache; DataStore per preferenze.
- **Bottom navigation (compact, <600 dp):** `Home`, `Chat`, `Attività`, `Approvazioni` (badge con numero di richieste pending). Ingranaggio Impostazioni nella top bar delle schermate radice. `Provider e modelli`, `Questo dispositivo`, `Diagnostica` sono figli di Impostazioni; thread, dettaglio run e dettaglio approvazione sono figli di Chat/Attività/Approvazioni e **nascondono** la barra.
- **Adattivo:** <600 dp bottom bar; 600–839 dp navigation rail; ≥840 dp rail + due pannelli (lista + dettaglio) per Chat e Attività, dettaglio approvazione in pannello/dialog. Stesse destinazioni, nessuna schermata "desktop compressa".
- **Back:** figlio → padre; ripressione della tab corrente → radice della tab; dalle radici diverse da Home → Home; da Home → esci. Predictive back abilitato, stato di navigazione in `SavedStateHandle`; dopo morte del processo si ripristinano rotta + cache e si risincronizza dal server.
- **Composer sempre raggiungibile:** dock in Home, pulsante "Nuova chat" in Chat, composer fisso nel thread. La modalità `chat` (nessun tool) e `agent` (tool secondo policy) è una scelta esplicita, mai dedotta dal testo.
- **Eventi:** una connessione SSE in foreground (`GET /events` con header `Authorization`, streaming OkHttp, niente `EventSource`/ticket), filtri per conversazione/run visibili; `Last-Event-ID` = `seq`; heartbeat 15 s; silenzio >35 s → riconnessione con backoff esponenziale e jitter; `409 event_cursor_expired` → ricarica REST e riapre; al ritorno in foreground risincronizza le schermate aperte. In background nessun socket persistente e nessun foreground service in MVP (§7). Refresh token **single-flight**.
- Transizioni di stato (pausa, ripresa, stop, decisione) sono confermate dal server; il client mostra lo stato restituito, non uno stato ottimistico definitivo (spinner/disabled durante la richiesta, poi riconciliazione).

## 4. Schermate

### 4.1 Onboarding — 3 passi (Must)

1. **Server.** Brand, una frase sul fatto che gli agenti girano sul server dell'utente, campo URL (solo `https://`, normalizzato, nessuna opzione "ignora certificato") e "Scansiona QR" (CameraX + ZXing, permesso fotocamera solo durante la scansione). `GET /health` senza auth mostra versione e `api_version`: server irraggiungibile, certificato non valido e API incompatibile sono errori distinti con azione consigliata.
2. **Pairing.** Codice monouso (precompilato dal QR o digitato, con normalizzazione e countdown), nome dispositivo (default `Android · <modello>`, modificabile), nota "il codice vale una volta e scade"; `client_nonce` casuale (≥128 bit) generato sul dispositivo.
3. **Verifica.** `GET /auth/me`, `GET /status` e la diagnostica locale del client (senza `/diagnostics` admin): esito separato per rete, TLS, autenticazione, versione e pairing; "Fine" abilita Home solo con esito positivo; un fallimento non lascia token orfani.

La diagnostica è riusabile da Impostazioni: controlli con esito, causa e azione; dettaglio tecnico copiabile (host, HTTP status, `trace_id`), mai token né segreti; nessun suggerimento di disattivare l'autenticazione.

### 4.2 Home (Must)

Compone solo endpoint del contratto (`GET /runs`, `GET /approvals?status=pending`, SSE): nessun endpoint dashboard dedicato. Sezioni: stato connessione + workspace; "Approvazioni in attesa" (conteggio, prima scadenza, tap → coda); "In corso" (run attivi con stato, tempo, costo, azione Ferma); "Attività recenti" (ultime 3, link a tutte); dock composer "Chiedi o avvia un task…" che apre composer e modalità. Vuoti: "Nessun run attivo" + composer, "Tutto in regola". Mai metriche o grafici inventati.

```text
+------------------------------------+
| mYagent              (Live) (gear) |
| Buonasera, workspace locale        |
| (!) 2 approvazioni in attesa  >    |
| In corso                           |
| +--------------------------------+ |
| | (o) Analisi repository         | |
| | running · 02:14 · 0,12 USD     | |
| +--------------------------------+ |
| [ Chiedi o avvia un task...    > ] |
| Home   Chat   Attivita'  Approv.   |
+------------------------------------+
```

### 4.3 Chat — elenco e thread (Must)

- **Elenco conversazioni:** paginazione a cursore (`limit`, `after`), titolo, progetto, modello, anteprima ultimo messaggio, ora locale, stato; pull-to-refresh; FAB "Nuova chat"; vuoto con CTA. La ricerca non è in MVP: il contratto non prevede `q` su `/conversations` (dipendenza, §10).
- **Thread:** top bar con titolo, chip modello, stato live; messaggi in ordine server; bolle leggere (utente a destra, assistente a piena larghezza), Markdown sanitizzato senza HTML/JS, code block con scroll orizzontale e "Copia", card tool-call espandibili (stato, rischio, input/output troncati, badge "contenuto non fidato" per `tool.result`), reasoning ripiegato, card approvazione inline che apre il dettaglio. Streaming token-per-token con auto-scroll solo se l'utente è in fondo; chip "Vai all'ultimo messaggio". Stop → `POST /runs/{run_id}/cancel`, parziale conservato e marcato. Errori (`run.error`) con codice, messaggio, `retryable`, `trace_id` e retry esplicito; nessun retry silenzioso.
- **Composer:** ancorato sopra la IME (`imePadding`), 1–6 righe, invio/stop prominente (durante lo streaming diventa "Ferma"); allegati via SAF → `POST /files` → `attachments:[file_id]` (progresso, rimozione, errore MIME/dimensione dal server); toggle Chat/Agente con nota; chip modello apre il picker. `client_message_id` UUID e `Idempotency-Key` per messaggio. Senza un modello utilizzabile l'invio è disabilitato con motivo e rimando al desktop. In attesa di approvazione: banner con link alla decisione, composer utilizzabile ma stato del run visibile.

### 4.4 Attività — elenco e dettaglio run (Must)

- **Elenco:** filtri di stato (Tutti, In corso, In attesa, Completati, Errore) e paginazione; riga con orb+etichetta di stato, titolo, tipo, agente/team se presenti, tempo, costo, badge approvazione; aggiornamento live da SSE.
- **Dettaglio run:** header con stato e motivo; azioni solo se ammesse dallo stato corrente (Pausa, Riprendi, Ferma con conferma, Riprova), ogni `409` spiegato; piano e timeline da `GET /runs/{id}/trace` (step, tool call, approvazioni, errori, timestamp server), espandibile, aggiornata via SSE e risincronizzata su ripresa/riconnessione; budget e uso (iterazioni, tempo, token, costo misurato/stimato) come numeri e stringhe del server, senza calcoli client; artefatti come elenco di metadati (`/artifacts`), apertura contenuto solo se l'endpoint di download sarà congelato; errore con causa, azione consigliata e `trace_id` copiabile; link "Apri conversazione" se presente. Nessuna modifica del piano (non prevista dal contratto).

### 4.5 Approvazioni — coda e decisione (Must)

- **Coda:** `GET /approvals?status=pending`; card con azione, run/agente, progetto, classe di rischio, scadenza e "Apri"; ordinamento per scadenza quando il dato è presente; aggiornamento SSE; vuoto esplicito. Una decisione presa altrove (`approval.resolved`) rimuove la voce con un avviso breve.
- **Dettaglio:** foglio a schermo intero (pannello su schermi larghi) con azione/comando esatto in monospace, argomenti canonicalizzati o diff se forniti dal backend, hash, classe di rischio (icona+testo+colore), scope, effetto, scadenza, agente/run, nota opzionale. **Rifiuta** sempre visibile accanto ad **Approva**; per rischio alto l'approvazione richiede conferma esplicita con l'azione ripetuta. Il dettaglio viene riletto prima di abilitare i pulsanti. Offline: pulsanti disabilitati con motivo ("serve connessione per verificare hash e scadenza").

```text
+------------------------------------+
| <- Approvazione        scade 01:42 |
| Esegui comando shell               |
| run_... · agente Developer · R4    |
| comando:                           |
|   git push --force origin main     |
| hash 9f2c...a1   [Copia]           |
| Effetto: riscrive la storia remota |
| [ Rifiuta ]            [ Approva ] |
+------------------------------------+
```

### 4.6 Provider e modelli (Should)

- `GET /providers` in **sola lettura**: nome, adapter, host, salute, abilitato, conteggi credenziali sani/cooldown; nessun valore di chiave, nessuna azione di aggiunta/modifica/rotazione/probe/eliminazione. Banner: "Chiavi e configurazione si gestiscono dal desktop".
- Picker modelli (`GET /models` con `capability=chat`, filtro locale su disponibilità): nome, provider, capability (streaming, tool, vision, contesto), stato; i non disponibili sono disabilitati con motivo. La scelta è salvata in locale per server e inviata come `model`/`default_model`; senza scelta si usa il predefinito del server. Nessun prezzo calcolato dal client: eventuali stime mostrate come "stimato". `POST /models/refresh` e enable/disable provider non sono esposti in MVP.

### 4.7 Impostazioni (Must) e Questo dispositivo (Must)

- **Impostazioni:** Connessione (URL server, stato, versione, `api_version`, link a Diagnostica); Dispositivo (nome, id, piattaforma, versione app, "Esci" = `POST /auth/logout` + wipe locale); Notifiche (permesso, stato canale push, categorie, "mostra dettagli" **off** di default — Should); Sicurezza (blocco biometrico e protezione screenshot, Should); Dati (spazio cache, cancella cache, ultimo aggiornamento); Accessibilità (segue le impostazioni di sistema); Informazioni (versione, licenze, nota privacy: nessuna telemetria, dati solo verso il server configurato). Le impostazioni globali del server (autonomia, policy, telemetria, backup) restano sul desktop.
- **Questo dispositivo:** nome, id, piattaforma, versione app e stato; "Esci" esegue logout + wipe locale. Non esiste su Android una lista di dispositivi né una revoca remota: l'admin API è solo locale (ADR-0012). La schermata spiega che un nuovo dispositivo si aggiunge dal desktop (QR) e che la revoca di altri dispositivi si fa dal desktop locale. Se il server revoca questo dispositivo, la prima richiesta/SSE fallisce con `401`: wipe di token e cache, ritorno all'onboarding con messaggio "Dispositivo revocato".

## 5. Flussi critici

### 5.1 Pairing (QR/codice)

1. Sul desktop/server autenticato: `POST /auth/pairing/start` → QR (o codice manuale) con `v`, `server_url`, `pairing_id`, `code`, `fingerprint`, `expires_at`; TTL breve (es. 120 s), monouso, rate-limited.
2. Android: URL o scansione QR. Il QR viene validato (`v=1`, schema `https`, scadenza futura, ID/codice nel formato atteso) e il fingerprint TLS del server viene confrontato con quello nel QR **prima** di inviare il codice; mismatch o certificato non valido bloccano il flusso, senza bypass.
3. L'utente conferma il nome dispositivo; l'app invia `POST /auth/pairing/complete` con `pairing_id`, `code`, `device{name, platform:"android", app_version}`, `client_nonce` e `Idempotency-Key` (stesso body su retry: il codice è monouso). Finché il desktop non conferma, la risposta è `status: pending_confirmation` e **non contiene token**. La UI mostra "In attesa di conferma sul desktop" con scadenza e possibilità di annullare.
4. Il desktop (sessione admin locale) vede la richiesta e chiama `POST /auth/pairings/{pairing_id}/confirm`. L'app, in polling breve o su evento, chiama `POST /auth/pairings/{pairing_id}/claim` con codice e `client_nonce`; solo allora riceve `device_id`, token e scadenza.
5. Refresh token cifrato nel Keystore; access token solo in memoria. Poi `/auth/me` e `/status`; se la verifica fallisce dopo il pairing si usano i token ottenuti per ritentare, senza riusare il codice.
6. Errori distinti: `pairing_expired` (rigenerare il QR), `pairing_rate_limited` (rispettare `Retry-After`), `pairing_pending`/`pairing_not_confirmed` (restare in attesa), rete/TLS non raggiungibile, versione API incompatibile. Codice e token non compaiono mai in UI, log o clipboard.
7. Il pairing non si considera completato finché il desktop non conferma; nessun token viene emesso o salvato prima del `claim`.

### 5.2 Decisione di un'approvazione

1. `approval.requested` via SSE (o wake push) aggiorna coda e badge; in primo piano l'app mostra card/banner, in background una notifica senza contenuti.
2. Tap sulla notifica → (eventuale blocco biometrico locale) → dettaglio fresco `GET /approvals/{id}` con `expected_hash` e scadenza.
3. L'utente sceglie Approva/Rifiuta; l'app invia `POST /approvals/{id}/decision` con `{decision, expected_hash, note?}` e `Idempotency-Key`; pulsanti disabilitati durante la richiesta.
4. `409 approval_hash_mismatch` → azione cambiata: ricaricare il dettaglio e chiedere nuova conferma; `409 approval_expired` → chiudere, rimuovere dalla coda, spiegare; `429` → `Retry-After`; `401` → refresh single-flight e un solo retry; errore di rete ambiguo → ritentare con la **stessa** `Idempotency-Key` o rileggere lo stato, mai assumere il successo.
5. Successo → stato risolto; `approval.resolved` propaga agli altri dispositivi. Nessuna decisione viene mai presa dalla shade o da un deep link.

## 6. Stati trasversali, offline e cache

| Stato | Presentazione | Azioni |
|---|---|---|
| Caricamento | Skeleton della forma del contenuto; spinner solo in onboarding/verifica | — |
| Vuoto | Cosa manca + prossimo passo reale (nessun pulsante finto) | CTA contestuale |
| Errore | Causa leggibile, cosa è stato conservato, `trace_id` copiabile, dettaglio tecnico | Riprova / Diagnostica |
| Offline / connessione persa | Banner persistente sotto la top bar: "Dati non aggiornati dalle HH:mm"; chip stato `Offline`; cache visibile con marcatura | Riprova, riconnessione automatica |
| Token scaduto | Refresh silenzioso single-flight; se fallisce, 401 gestito | Rientro o nuovo pairing |
| Dispositivo revocato | Schermata dedicata, nessun dato residuo | Wipe + onboarding |
| Versione incompatibile | "Aggiorna l'app" o "aggiorna il server" da `/health`/`status` | Diagnostica |

- **Cache cifrata** (Room + SQLCipher; passphrase casuale avvolta da chiave del Keystore): elenco conversazioni, ultime N conversazioni/messaggi (limite configurabile, default indicativo 30 conversazioni / 200 messaggi ciascuna), snapshot di run e coda approvazioni, provider/modelli, dispositivi. Nessun contenuto di allegati in cache in MVP; nessun token nel DB.
- **Letture offline:** consentite dalla cache con banner e orario; ogni modifica (stop, pausa, approvazione, revoca) richiede connessione e mostra il motivo. La coda approvazioni in cache **non** è azionabile finché non viene riletta.
- **Scritture offline:** in MVP il composer conserva la bozza localmente e disabilita l'invio con spiegazione. Outbox con invio differito automatico (stesso `client_message_id` e `Idempotency-Key`, stato "In coda") è Should.
- **Stream interrotto:** il testo parziale resta visibile e marcato "risposta interrotta — contenuto parziale"; al ritorno della connessione si ricaricano messaggi e stato del run dal server, senza fingere che lo streaming continui.
- Process death/riapertura: rotta e cache ripristinate, poi risincronizzazione; cache e credenziali eliminate a logout, revoca e "cancella cache".

## 7. Notifiche e deep link

- **Canali:** `Approvazioni` (importanza alta, heads-up: "Approvazione richiesta" / "Un'azione attende la tua decisione"), `Attività` (default: "Attività completata" / "terminata con errore"), `Sistema` (bassa: sessione, revoca, connessione). Di default **nessun contenuto sensibile**: niente comando, argomenti, diff, testo del messaggio, titolo della conversazione né nome progetto/agente nella shade o in lockscreen (`VISIBILITY_PRIVATE`); "Mostra dettagli" è un opt-in esplicito (Should) e non include mai comandi o argomenti.
- **Push wake-only:** il backend invia solo un segnale di risveglio (nessun contenuto, nessun segreto) tramite UnifiedPush/ntfy (flavor F-Droid; topic lungo e casuale, distributore scelto dall'utente, ntfy self-hosted raccomandato) o FCM (flavor Play opzionale). L'app, svegliata da WorkManager, legge dall'API autenticata approvazioni pending e run terminati, poi pubblica la notifica locale. Doze può ritardare la consegna: la notifica è un promemoria, lo stato vero è sempre sul server.
- **Nessuna azione di decisione nella notifica** in v1: solo tap → schermata (eventuale blocco biometrico) → dettaglio approvazione. Dedupe per `approval_id` e `run_id+stato`; la notifica viene rimossa quando la richiesta è risolta o la schermata è aperta; niente doppia notifica se l'app è in primo piano sulla schermata interessata. Permesso `POST_NOTIFICATIONS` richiesto contestualmente con motivazione; se negato l'app funziona con badge in-app.
- **Navigazione interna:** PendingIntent esplicito e immutabile verso `MainActivity` con rotta validata; le notifiche locali non espongono URI. **Deep link esterni** `myagent://` (Should): solo `approval/{id}`, `run/{id}`, `conversation/{id}`; validazione di schema, host e ID (`[A-Za-z0-9_-]{1,64}`), route sconosciute → Home; nessuna azione automatica; se non accoppiato il link viene scartato e si apre l'onboarding. I `deep_link` relativi dell'evento `notification` sono mappati solo su queste route; gli URL esterni si aprono, solo su richiesta, nel browser.
- **Background:** nessun foreground service in MVP; streaming solo in foreground, il run continua sul server. Se in futuro servisse un FGS, deve avere tipo dichiarato e notifica visibile.

## 8. Accessibilità

- Obiettivo **WCAG 2.2 AA** per i flussi principali. TalkBack: etichette `contentDescription` per le sole icone, decorative escluse, heading semantics, `stateDescription` per toggle e chip di filtro, ordine di focus uguale al visuale; sheet/dialog con focus trap e ritorno del focus; errori annunciati.
- `liveRegion` garbato per stato connessione, stato run e approvazioni; **non** annunciare ogni delta di streaming: annunciare "risposta in arrivo" e "risposta completata". Countdown di scadenza annunciato a soglie (es. 1 min, 30 s), non a ogni secondo.
- Target ≥48 dp; nessuna azione solo su hover o swipe (ogni swipe ha un pulsante equivalente); testo in `sp`, nessuna altezza fissa che tagli il testo; layout verificati a font scale 200% e in landscape; bottoni che vanno a capo.
- Contrasto AA, stato mai solo colore (orb + icona + etichetta), niente animazioni obbligatorie; con riduzione movimento il pulse del run attivo è statico e le transizioni sono immediate/dissolvenza. Haptic solo come feedback aggiuntivo. Tastiera fisica/Switch Access: tutti i controlli raggiungibili, Invio seleziona, Back chiude.
- Internazionalizzazione: italiano primario, inglese Should; stringhe in risorse, date/plurali localizzati, costi mostrati come stringhe decimali del server senza arrotondamenti client; testi del server mostrati così come arrivano.

## 9. Sicurezza

- **Keystore:** chiave AES-256-GCM non esportabile (StrongBox se disponibile, altrimenti TEE/software) per cifrare refresh token, `client_nonce` e passphrase del DB; access token solo in memoria. Nessun token in SharedPreferences, log, crash report o clipboard; refresh monouso ruotato con mutex single-flight e persistenza atomica (riuso → wipe e nuovo pairing). Se la chiave del Keystore viene invalidata, wipe della cache e nuovo pairing.
- **TLS:** solo HTTPS; `networkSecurityConfig` con cleartext vietato, trust standard, hostname verification attiva, nessun TrustManager custom o bypass anche in debug; redirect seguiti solo sullo stesso host o rifiutati; il fingerprint del QR verifica il server al pairing. Errori di certificato mostrati in Diagnostica senza scorciatoie. Solo rete/tailnet, nessun server pubblico, coerente con `REM-*`.
- **Niente chiavi provider:** l'app non chiama endpoint di scrittura delle credenziali, non mostra valori completi e non ha accesso al vault; i provider sono metadati in sola lettura. Le azioni sensibili (provider/chiavi, plugin, policy, revoca dispositivi, configurazione) richiedono l'admin listener locale e restano sul desktop/CLI; Android non lo raggiunge.
- **Cache e backup:** DB cifrato, `allowBackup=false`, niente storage esterno, allegati non memorizzati, log redatti e disabilitati in release, build non debuggabile. `FLAG_SECURE` opzionale (Should) per screenshot/anteprima.
- **Permessi minimi:** `INTERNET`, `POST_NOTIFICATIONS`, `CAMERA` solo per la scansione QR, `USE_BIOMETRIC` opzionale; nessun permesso storage (SAF), contatti o posizione. Deep link e PendingIntent validati come in §7; nessuna WebView; Markdown sanitizzato; niente esecuzione di contenuti esterni.
- **Approvazioni:** la decisione è legata a `expected_hash` e scadenza verificati dal backend; l'app non modifica argomenti e non esegue l'azione. Il blocco biometrico locale è un gate UI opzionale, non sostituisce l'autenticazione del backend. Logout e revoca cancellano credenziali, cache e notifiche locali.

## 10. MVP, fasi successive e dipendenze

- **MVP (Fase 8 — Must):** onboarding/pairing con conferma e diagnostica, Home, Chat (elenco, thread, composer con streaming, stop, allegati, modalità chat/agente), Attività (elenco, dettaglio run/timeline, pausa/riprendi/stop/riprova), Approvazioni (coda, dettaglio, decisione), Impostazioni, Questo dispositivo/Esci, notifiche push/locali senza contenuti sensibili, deep link validati, Keystore/TLS/cache cifrata, accessibilità di base, layout adattivo compact/medium, tema e navigazione di questa specifica. La cache di sessione cifrata è Must; la modalità offline completa è Should.
- **Should (subito dopo o se il tempo lo consente):** provider/modelli in sola lettura e picker modello; esperienza offline completa (banner "non aggiornato", bozze, outbox con invio differito); blocco biometrico e `FLAG_SECURE`; "mostra dettagli" nelle notifiche; deep link `myagent://` esterni; rifinitura two-pane su tablet.
- **Fase successiva / fuori ambito Android v1:** gestione di provider e chiavi (aggiunta, rotazione, probe, elimina), workflow/team/plugin/skill/memoria/audit/usage/backup, impostazioni globali e policy, più server/workspace, ricerca conversazioni, download/anteprima artefatti, azioni di approvazione dalla notifica, iOS. Non previsto: inserimento di provider key sul telefono.
- **Dipendenze dal contratto (già previste in [`contract.md`](../api/contract.md), da congelare in OpenAPI e implementare prima della Fase 8; non simulate):**
  1. **Push:** `GET/POST/DELETE /devices/{device_id}/push-subscription` è nel contratto; mancano lo schema OpenAPI definitivo, il dispatch wake-only lato backend (task N-07) e i test con un dispositivo reale.
  2. **Ricerca conversazioni:** `q` su `GET /conversations` è nel contratto; l'implementazione e il test (CHAT-04) sono in Fase 5.
  3. **Download artefatti:** `GET /artifacts/{artifact_id}` e `/content` sono nel contratto; l'endpoint va congelato in OpenAPI.
  4. **Conferma desktop del nuovo dispositivo:** il flusso pending/confirm/claim è nel contratto; la UI desktop e i test di furto/riuso del codice sono in Fase 4/8.

## 11. Inventario schermate

| ID | Schermata | Pri | Criteri di accettazione |
|---|---|---|---|
| A-01 | Onboarding — Server (URL/QR) | Must | URL http rifiutato; QR validato (`v`, https, scadenza, fingerprint); `/health` mostra versione e `api_version`; certificato non valido blocca senza bypass |
| A-02 | Onboarding — Pairing (codice/dispositivo) | Must | Codice da QR o manuale; `complete` con `Idempotency-Key` e stato pending senza token; attesa della conferma desktop; `claim` solo dopo conferma; refresh solo nel Keystore; `pairing_expired`, `pairing_pending` e `pairing_rate_limited` distinti; token mai in UI/log |
| A-03 | Onboarding — Verifica e diagnostica | Must | `/auth/me` e `/status`; errori rete/TLS/auth/versione separati; logout pulisce token e cache; nessun token nel report copiato |
| A-04 | Home | Must | Mostra run in corso, approvazioni in attesa e composer dock; aggiornamenti SSE; vuoti espliciti; nessun dato demo |
| A-05 | Chat — elenco conversazioni | Must | Paginazione cursore, ultimo messaggio, pull-to-refresh, nuova chat; vuoto con CTA; nessuna ricerca finta |
| A-06 | Chat — thread e composer | Must | Invio con `client_message_id`; delta in streaming; stop con `cancel` e parziale conservato; allegati via `/files`; modalità chat/agente esplicita; composer sopra la IME e raggiungibile con una mano |
| A-07 | Attività — elenco | Must | Filtri di stato, paginazione, live update; run in attesa di approvazione evidenziati |
| A-08 | Dettaglio run e timeline | Must | Stato/piano/budget/costi dal server; azioni valide per stato; stop con conferma; `409` spiegato; errore con `trace_id` copiabile |
| A-09 | Approvazioni — coda | Must | Voci da `/approvals?status=pending`; badge live; vuoto; decisione altrove rimuove la voce; offline non azionabile |
| A-10 | Approvazioni — dettaglio e decisione | Must | Dettaglio fresco con azione, hash, rischio, scope, scadenza; Approva/Rifiuta con `expected_hash`; 409 mismatch/expired gestiti; nessuna azione dalla notifica |
| A-11 | Impostazioni | Must | Sezioni Connessione/Dispositivo/Notifiche/Sicurezza/Dati/Info; Esci esegue logout e wipe; cancella cache; nessun segreto |
| A-12 | Questo dispositivo / Esci | Must | Dati del solo dispositivo corrente; "Esci" esegue logout e wipe; nessuna lista/revoca admin; revocato dal server → 401 → wipe + onboarding con spiegazione; indicazione che la revoca di altri dispositivi si fa dal desktop locale |
| A-13 | Notifiche push/locali | Must | Canali senza contenuto sensibile di default; payload push wake-only; tap apre schermata/dettaglio; dedupe; nessun comando approve/deny nella shade |
| A-14 | Provider e modelli (sola lettura) | Should | Provider senza chiavi né azioni di scrittura; picker filtrato dal backend; scelta usata in `model`; non disponibili disabilitati con motivo |
| A-15 | Offline e cache | Should | Lettura da cache con banner "non aggiornato" e ora; scritture disabilitate o in coda con motivo; cache cifrata e cancellabile |
| A-16 | Blocco biometrico e schermate | Should | Gate biometrico locale all'apertura, disattivabile e dichiarato non sostitutivo dell'auth; `FLAG_SECURE` opzionale |
| A-17 | Deep link `myagent://` | Should | Solo route allowlist con ID validati; route sconosciute → Home; nessuna azione automatica; non accoppiato → onboarding |
