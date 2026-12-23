# Design system e direzione visiva — «strumento, con presenza»

**Redesign round 2 — 2026-12-23** (utente, dopo il primo redesign: «ancora non mi convince, continua a migliorarla»): identità da atelier notturno — accento caldo ambra/corallo (`--warm`, `--gradient-identity`) accanto al viola, titoli editoriali serif (`--font-editorial`), Home con composer compatto e suggerimenti icona+titolo+descrizione, permessi a pillola con ambito solo per screen reader, guida a stepper numerato, sidebar con anteprima vera del primo messaggio e fondo riordinato in card, pin su hover/focus, chat con bolle luminose e tool con filo caldo, Provider con barra di quota spesa/budget, costo Utilizzo editoriale 44px, status bar quasi invisibile (conteggio/vista solo per screen reader, Stato/Comandi pillole tenui). Implementazione: token caldi in `tokens.css` + `styles/redesign2.css` + modifiche strutturali in `StartView`/`Sidebar`/`ProviderView`. Merge in attesa di ok utente sugli screenshot.

> **Redesign 2026-12-23** (richiesta esplicita dell'utente: la UI precedente era troppo spenta): inchiostro viola profondo (`--bg #0e0d14`), superfici stratificate con ombre morbide, accento viola usato con intenzione (identità, primario `Invia`, selezione, focus), gradienti misurati (primario, marchio, ambiente di fondo), tipografia più grande (base 15px, Home 32–40px), sidebar 248px con marchio e azione primaria a gradiente, composer Home/chat come card elevata con toolbar interna, suggerimenti a card, guida a tre card, chat con bolle utente a destra e risposte con identità visiva, azioni messaggio discrete (hover/focus, sempre su touch), timeline prompt a punti, Provider/Impostazioni/Utilizzo a card coerenti. Implementazione: token in `tokens.css` + `styles/redesign.css` (caricato prima di `a11y.css`/`print.css`). Restano vincolanti: niente controlli finti o dati inventati fuori modalità esempio marcata, default `Non collegato`, target ≥40px, testo ≥12px, italiano, verbo `Invia`, focus visibile, contrasto AA, forced-colors, reduced-motion e preferenze Aspetto. Le sezioni storiche sotto descrivono le ondate precedenti dove non aggiornate.

> **Stato (22 dicembre 2026, working tree):** quarta ondata UI (**A4 — onestà della UI**), dopo le critiche indipendenti [ui-round2-critique.md](research/ui-round2-critique.md), [ui-round2-ux.md](research/ui-round2-ux.md) e [ui-round2-final.md](research/ui-round2-final.md). Quattro schermate React/Vite — **Home** (`#/`, `StartView` «Nuova conversazione»), **Conversazioni**, **Provider e chiavi**, **Impostazioni > Utilizzo** — con **stato predefinito vuoto e `Non collegato`**: le fixture in [`apps/desktop/src/preview/`](../apps/desktop/src/preview/) compaiono solo attivando l'unico interruttore **«Mostra esempi»** (`sessionStorage` `myagent.esempio`) e sono segnalate da **un unico marker** `Modalità esempio: dati inventati.` nella sidebar sticky, visibile su desktop e mobile. Nessuna azione finge un risultato; nessuna schermata è collegata al backend. Gli screenshot in [`screenshots/`](screenshots/) si rigenerano con [`apps/desktop/scripts/screenshot.mjs`](../apps/desktop/scripts/screenshot.mjs), che ora parte in modalità esempio (`--no-examples` per lo stato vuoto): [Home](screenshots/01-dashboard-preview.png) 1600×900, [Utilizzo](screenshots/02-settings-usage-preview.png) 1600×1200, [Conversazione](screenshots/03-conversation-preview.png) 1600×1000, [Provider e chiavi](screenshots/04-providers-preview.png) 1600×1000.
>
> **Audit storici:** `ui-slop-audit`, `ui-copy-audit`, `ui-ia-audit`, `ui-interaction-audit`, `ui-deadcode-audit`, `ui-a11y-audit`, `ui-a11y-postfix`, `ui-final-audit` e le critiche round 2 in [`research/`](research/README.md) descrivono ondate **precedenti** (dashboard «Bentornato.», drawer, Dettagli, fixture di default, 17 test): non sono più lo stato corrente. `docs/planning/04-ui.md` elenca il debito chiuso in questa ondata.

## 1. Personalità: strumento, non vetrina

mYagent deve sembrare un **posto di lavoro tranquillo**, non una dashboard da startup né una vetrina. Parole chiave: *sobrio, concreto, onesto, diretto*.

- **Il lavoro al centro**: la Home non è un inbox né una dashboard, è una conversazione nuova con il composer in linea. Niente saluto, data, metriche, approvazioni o run in scena finché non esistono nel backend.
- **Una stanza di chat, poi documenti**: conversazione a colonna singola con thread e composer; Provider e chiavi e Impostazioni > Utilizzo sono documenti (titolo, righe, tabella), non card né cruscotti.
- **Inter ovunque**, JetBrains Mono solo per codice, percorsi, chiavi, comandi e `kbd`; titoli come frasi. **Superfici stratificate** inchiostro viola con ombre morbide, accento viola per identità/primario/selezione/focus, gradienti misurati; maiuscoletto solo per etichette di gruppo (sidebar, intestazioni tabella).
- **Onestà in uno stato unico, non in note sparse**: default vuoto + `Non collegato`; un solo controllo persistente `Mostra esempi`; un solo marker `Modalità esempio: dati inventati.`; stati vuoti con causa e azione in ogni vista; fixture con nomi generici e senza affermazioni di successo. Niente badge `demo` sparsi, niente didascalie per schermata.
- **Una sola azione primaria per vista** e un solo verbo per inviare: `Invia` (Home e Conversazione).

## 2. Logo e identità sostituibile

- Il wordmark è **testo**: `mYagent` in Inter (15px, 600) reso da `Sidebar` con `brand.wordmark`; non esistono `BrandMark` né un `<img>` in sidebar.
- [`brand.ts`](../apps/desktop/src/config/brand.ts) definisce solo `wordmark`. **Stato di connessione ed etichette** (`Non collegato`, `Collegamento…`, `Collegato · locale`, `Riconnessione…`, `Errore di connessione`) vivono in [`config/dataSource.ts`](../apps/desktop/src/config/dataSource.ts); titolo, description e theme-color stanno in [`index.html`](../apps/desktop/index.html).
- Asset: [`mark.svg`](../apps/desktop/public/brand/mark.svg) e [`favicon.svg`](../apps/desktop/public/brand/favicon.svg) restano in `public/brand/` per branding/favicon. Il segno non è montato nella UI; il favicon sì.
- **Sostituibilità**: `brand.ts`, `index.html`, `public/brand/`; nessun componente importa asset hardcoded. Logo provvisorio e non registrato; niente marchi di terzi come icone del prodotto. Le fixture usano nomi generici (`Provider di esempio A`, `Modello di esempio 1`), non marchi reali.

## 3. Token di design

Sorgente: [`apps/desktop/src/styles/tokens.css`](../apps/desktop/src/styles/tokens.css). Nessun nuovo token in A4: cambia l'uso.

### 3.1 Colore

| Token | Valore | Uso |
|---|---|---|
| `--bg` / `--bg-deep` | `#131211` / `#100f0e` | Fondo app / sidebar, composer chat, campi, switch |
| `--surface` / `--surface-raised` | `#1a1815` / `#201d19` | Textarea Home, opzioni / palette |
| `--surface-soft` | `rgba(241,236,228,.045)` | Hover, link attivi, feedback inline, codice inline, pannelli `.view-state` |
| `--text` / `--text-2` | `#f1ece4` / `#d2c9bb` | Testo primario / secondario, risposte |
| `--primary-bg` (+hover/active) / `--primary-text` | `#e9dfcd` (`#f4ebdc`/`#ddd0ba`) / `#17150f` | Fondo e testo dell'unico primario (`Invia` Home e chat) |
| `--selected-bg` / `--selected-bar` | `rgba(241,236,228,.075)` / `--violet-400` | Selezione unica: nav, recenti, palette, periodo Utilizzo |
| `--hover-bg` / `--active-bg` | `--surface-soft` / `rgba(241,236,228,.1)` | Hover / pressione, ovunque |
| `--muted` / `--faint` | `#a29a8d` / `#938b7f` | Metadati, etichette / terziario, placeholder, `kbd`, empty sidebar |
| `--violet-200` … `--violet-600` | `#ddd3e4` … `#6d5d79` | Scala lilla spenta, in uso 200–600 |
| `--violet-300` / `--violet-400` / `--violet-500` / `--violet-600` | `#c3b3ce` / `#a793b6` / `#8b7899` / `#6d5d79` | Focus / bordo controlli / bordo switch / fondo switch |
| `--mint` / `--amber` / `--rose` | `#9db595` / `#cfae7c` / `#c39c9e` | Operativo / attenzione, tool non riuscito, icona marker esempio / bloccata |
| `--amber-soft` | `rgba(207,174,124,.12)` | Fondo del marker `Modalità esempio` |
| `--border` / `--border-strong` / `--border-subtle` | `rgba(241,236,228,.11)` / `.2` / `.07` | Bordi normali / hover / divisori, incluso il marker |
| `--control-border` | `#7d7364` | Bordi dei controlli interattivi (textarea, select, switch, segmenti) |

Raggi: `--radius-xs 4px`, `--radius-sm 6px`, `--radius-control 8px` (bottoni, select, segmenti), `--radius-md 10px`, `--radius-lg 14px`; nessun raggio o colore hardcoded fuori da `tokens.css`. Ombre: nessuna sui pannelli; `--shadow-popover: 0 12px 32px rgba(0,0,0,.35)` solo per la palette. I token non usati sono rimossi, non tenuti «per dopo».

**Regole**

- **Viola con intenzione**: anello focus 2px `--violet-300`; primario `Invia` a gradiente viola con ombra dedicata (unico primario per vista); selezione = velo viola `--selected-bg` + barretta `--accent-strong` + peso 650; marchio e costo Utilizzo con gradiente testo. Grandi aree sature oltre primario/sidebar vietate.
- **Ambra discreta** per il marker di esempio (fondo `--amber-soft`, icona `--amber`, bordo `--border`), per tool non riuscito, per cause in pausa e per le icone di errore/permesso negativo.
- **Gradienti e ombre con misura**: ambiente radiale tenue sul fondo, card con `--shadow-card`, composer con `--shadow-composer` e anello viola al focus; stampa senza decorazioni (foglio chiaro), forced-colors con colori di sistema.
- **Lo stato non è mai solo colore**: pallini Provider con etichetta (`Operativo`, `Parzialmente operativo`, `In pausa`, `Bloccata`); tool call con testo `Completato` / `Non riuscito` e icona; marker con icona e testo; stato di connessione testuale con pallino (mint collegato, ambra collegamento/riconnessione, rosa errore, faint non collegato).
- **Contrasto** calcolato sui token (non da axe): `--text` 15,91:1 su `--bg`; `--muted` 6,36:1 su `--surface` e 6,72:1 su `--bg`; `--faint` 5,26:1 su `--surface` e 4,99:1 su `--surface-raised`; `--control-border` 3,80:1 su `--surface` e 4,11:1 su `--bg-deep`.

### 3.2 Tipografia

| Ruolo | Font | Pesi | Note |
|---|---|---|---|
| Titoli | Inter Variable (`--font-display`) | 600 | H1 pagine token `--h1-size: clamp(22px, 2vw, 24px)` (anche Home); conversazione 21px (20px ≤480px); h2 Provider/Utilizzo token `--h2-size: 16px`; distanza titolo→sottotitolo `--head-gap: 8px`; `.view-state__title` 15px |
| Testo/UI | Inter Variable (`--font-body`) | 400/500/600 | Base 14px; corpo chat 15px; controlli 13px; etichette 12,5–13px; metadati 12px; tabelle 13px (12px ≤460px); costo stimato in evidenza **18px/600** |
| Codice/ID/importi | JetBrains Mono Variable (`--font-mono`) | 400/500 | Comandi, output, percorsi, endpoint, chiavi mascherate, `kbd` |

- `--font-display` e `--font-body` sono **lo stesso stack Inter**. **Newsreader è rimosso** da [`apps/desktop/package.json`](../apps/desktop/package.json): restano solo `@fontsource-variable/inter` e `@fontsource-variable/jetbrains-mono`.
- **Pavimento tipografico: 12px**; il controllo Chromium a 320–1600px sulle 4 rotte e in entrambe le modalità segnala **0 elementi visibili sotto i 12px**. Nessun `text-transform: uppercase` nei CSS; tracking `-0.02em`/`-0.01em` sui titoli.
- Font SIL OFL inclusi nel bundle via `@fontsource-variable` (nessuna CDN a runtime), con i subset latin/latin-ext/greco/cirillico/vietnamita.

### 3.3 Spaziatura, forma, profondità

- Base 4px. Workspace `max-width: 1240px`, padding `28px 32px 32px` (`24px 24px 28px` ≤980px, `18px 16px 22px` ≤760px). Sidebar **208px** (192px tra 761 e 980px; comprimibile a icone **61px** con pulsante nella riga brand o `Ctrl/Cmd+B`, scelta salvata su dispositivo, solo desktop), nessuna topbar globale. Larghezze predefinite: Home 720px, conversazione 760px, Impostazioni e Provider 980px centrati come Home/Chat (colonna documento unica); da Impostazioni > Aspetto l'utente può scegliere larghezza contenuto Stretta/Standard/Larga (documento 820/980/1140px, conversazione 640/760/880px) e dimensione testo Standard/Grande/Molto grande (scala 1/1,125/1,25 su ogni font-size, mai sotto la base) e densità Compatta/Standard/Comoda (scala 0,78/1/1,3 solo sul ritmo verticale tra blocchi e messaggi: mai testo o altezze dei controlli, target sempre ≥40px), salvate su questo dispositivo. Aspetto include anche **Movimento** (Come il sistema/Ridotto: Ridotto ferma animazioni, transizioni e scorrimenti morbidi anche se il sistema non lo chiede; non esiste un'opzione che riattivi le animazioni contro `prefers-reduced-motion`), **Contrasto** (Come il sistema/Elevato: Elevato rafforza testo secondario e bordi anche senza `prefers-contrast: more`; non esiste un'opzione che riduca il contrasto sotto la scelta del sistema) e l'interruttore **Riapri dove eri rimasto** (predefinito attivo): al riavvio senza indirizzo esplicito si torna all'ultima vista valida salvata su dispositivo; una conversazione si riapre solo se ancora disponibile, altrimenti Home; spegnerlo cancella subito il percorso salvato. Impostazioni include anche **Stato** (doctor locale: connessione dichiarata, modalità esempio con spegnimento, riepilogo preferenze con ripristino testo/larghezza/densità/movimento/contrasto, conteggio e cancellazione confermata di bozze/storico di sessione, elenco bozze con anteprima prima riga/caratteri, apertura (disabilitata con motivo se la conversazione non è disponibile) ed eliminazione singola confermata; nessun controllo server finto) e **Scorciatoie** (elenco in sola lettura delle scorciatoie vere).
- Conversazione: `.chat-view` alto `calc(100dvh - 60px)` (`-52px` ≤980px); su mobile (≤760px) la shell è una colonna alta `100dvh`, la barra prende l'altezza che le serve e il workspace scorre sotto: la chat riempie lo spazio visibile, il composer resta a schermo anche in landscape basso e con etichette di stato lunghe. Il thread è una regione focusabile da tastiera, come la tabella Utilizzo.
- **Barra mobile ≤760px**: griglia su due righe (`brand | stato | Cerca | icone` e `Nuova conversazione | Mostra esempi`), terza riga per il marker quando gli esempi sono attivi. Nessuna altezza fissa: lo stato connessione può andare a capo a 320px senza sforare.
- Bordi 1px con alpha basso, `--control-border` per i controlli, campi 8–10px. **Nessuna ombra sui pannelli**, nessun blur, nessuna texture o griglia di sfondo. Overlay palette `rgba(8,7,6,.62)`, pannello `min(540px, 100%)`, raggio 14px, `12vh` dall'alto.
- **Target interattivi ≥40px**: link e pulsanti sidebar (40px), `Cerca` e icone mobile 40×40, CTA 40px, voci delle conversazioni di esempio 40px, link esempi in Home 40px, switch 44×40 (binario visivo 36×20), `Invia` 40px, select 40px, range 7/30/90 40px, summary tool call 40px, voci palette e input di ricerca 40px. Il campo di testo della chat è target per intero (textarea `min-height: 42px` con padding interno, niente zone morte).

### 3.4 Movimento

- Durate 120ms (`--motion-fast`), easing `cubic-bezier(0.22, 1, 0.36, 1)`; overlay palette con `overlay-in` (140ms); icona di caricamento `.view-state--loading` con `view-state-spin` (1,4s lineare). Solo feedback: hover, focus, `<details>` (chevron ruotato), switch, palette. Niente spinner di scrittura, pulsazioni, orbite o lift.
- `prefers-reduced-motion: reduce` azzera i token di movimento e riduce animazioni/transizioni a 0,01ms.

### 3.5 Iconografia

- Lucide (ISC), tratto 1,75–1,9, 12–18px. Nuove icone A4: `FlaskConical` (marker esempio), `Inbox`, `LoaderCircle`, `TriangleAlert`, `CloudOff`, `ShieldAlert` (stati di vista). 12px footer palette, 14–15px sidebar/tool call, 16px palette, 18px icone di stato. `aria-hidden` se il testo accanto basta; icone per azione o significato, non decorazione. Nessuna emoji, nessun avatar: `Tu` / `mYagent` sono testo.

## 4. Struttura e componenti

### 4.1 Shell desktop

- **Sidebar 208px** (`sticky`, `100dvh`, fondo `--bg-deep`, bordo destro subtle), in ordine: brand testuale `mYagent` + pulsante `Comprimi barra laterale` 40×40 (`aria-expanded`, `Ctrl/Cmd+B`; compressa: colonna icone 61px, etichette nei nomi accessibili e `title`, lista conversazioni fuori dal tab order, marker esempio annunciato ma non visivo, focus recuperato sul pulsante se era nella lista); `<nav aria-label="Conversazioni">` con `Nuova conversazione` (`#/`, `.button--ghost`, `aria-current="page"` in Home), pulsante `Cerca` + `kbd` `Ctrl K` (`aria-label="Cerca o esegui un comando"`, `aria-keyshortcuts`) e gruppo `Conversazioni` / `Conversazioni di esempio` raggruppato per data (Oggi/Ieri/Ultimi 7/30 giorni/mese) con gruppo `Fissate` in cima quando l'utente fissa una conversazione col pulsante 40×40 `Fissa … in cima all'elenco` (`aria-pressed`, annuncio `role="status"`, scelta salvata su questo dispositivo, voci mai duplicate tra gruppi); spacer; `<nav aria-label="Sezioni">` con `Provider e chiavi` e `Impostazioni`; stato `role="status"` `Non collegato`; marker `Modalità esempio: dati inventati.` (`role="note"`, solo con esempi attivi); switch `Mostra esempi` (`role="switch"`, `aria-checked`).
- **Gruppo conversazioni**: spento → heading `Conversazioni` + `Nessuna conversazione.`; acceso → heading `Conversazioni di esempio` + 3 link reali `#/conversations/<id>` (attivo solo in vista Conversazioni con id corrispondente).
- **Mobile ≤760px**: `.app-shell` a colonna `100dvh` con workspace scorrevole; sidebar = barra a griglia con due righe o tre con marker, altezza naturale. Riga 1: brand, `Non collegato`, `Cerca` (icona 40×40), icone `Provider e chiavi`/`Impostazioni` 40×40. Riga 2: `Nuova conversazione` e switch `Mostra esempi`. Riga 3 (solo esempi): marker a tutta larghezza. Il gruppo `Conversazioni` è nascosto su mobile: i thread di esempio sono raggiungibili da Home (`Conversazioni di esempio`, 3 link) e dal select in Conversazione. Le etichette delle sezioni riappaiono tra 520 e 760px.
- **Nessuna topbar globale**: le viste secondarie hanno un `<header>` interno (`.page-head`, `.providers-head`, `.chat-head`). **Skip link** `Vai al contenuto` primo nel DOM: `preventDefault`, focus su `<main id="main-content" tabIndex={-1}>` senza cambiare vista. La navigazione scrive l'hash, aggiorna `document.title` (in conversazione nomina il thread: `mYagent · <titolo>`) e porta il focus su `main` (`requestAnimationFrame`); anche Indietro/Avanti e hash modificato a mano portano il focus su `main` quando la vista cambia (stessa vista, es. cambio thread dal select, non ruba il focus). Con la palette aperta `.app-shell` è `inert`.
- **Rotte**: `#/` Home; `#/conversations/<id>` Conversazioni; `#/providers` Provider e chiavi; `#/settings/usage` Impostazioni > Utilizzo. `#/conversations` o id sconosciuto ricadono sulla prima conversazione **solo con esempi attivi**; senza esempi la vista Conversazioni mostra lo stato vuoto e la sidebar non evidenzia thread. Hash ignoto (refuso, link vecchio) mostra `Pagina non trovata` con azione `Vai a Nuova conversazione`, nessuna voce sidebar corrente.
- **Palette (Ctrl/Cmd+K)**: **5 schermate reali** — `Nuova conversazione` (`#/`), `Conversazioni` (`#/conversations`, ricade sul primo thread con esempi attivi), `Provider e chiavi`, `Impostazioni`, `Stato e diagnostica` (`#/settings/stato`); nessun «Pianificato». Con gli esempi attivi si aggiungono le conversazioni di esempio, raggruppate per data con gruppo marcato e cercabili anche nel testo dei messaggi caricati; senza esempi nessuna voce conversazione e `Conversazioni` apre lo stato vuoto.
- **Non ci sono** drawer, toast, pannelli di approvazione o run, azioni finte, «Altre sezioni in arrivo.». **Eliminati in A4**: selettore del thread su desktop (resta solo ≤760px), note per schermata `Dati di esempio`/`Valori di esempio`/`Conversazione di esempio`, heading «Altre sezioni in arrivo.». **Eliminati in round 2**: `ApprovalsCard`, `ActiveRuns`, `NewTaskDrawer`, `Topbar`, `Toast`, `BrandMark`, `src/preview/dashboard.ts`.

### 4.2 Componenti chiave

| Componente | Ruolo e note |
|---|---|
| `App` | Routing hash, titolo documento, palette, `inert`, skip link, focus su `main`, ripristino focus all'opener; avvolge l'app in `DataSourceProvider` e ricalcola la rotta quando cambia la modalità esempio (`app-shell--example` per l'altezza mobile) |
| `DataSourceProvider` (`src/state/`) | Contesto `exampleMode`/`source` (`esempio\|live\|vuoto`)/`connection`/`connectionLabel`; legge/scrive `myagent.esempio` in `sessionStorage`; `connection` default `non-collegato`, iniettabile dal futuro client API/test |
| `Sidebar` | Brand, `Nuova conversazione`, gruppo conversazioni (vuoto o esempi), `Cerca`+`Ctrl K`, sezioni, stato connessione, marker unico, switch `Mostra esempi`; un solo DOM riorganizzato via CSS su desktop/mobile; click con modificatori non intercettato |
| `StartView` | Home = «Nuova conversazione»: empty state o elenco esempi + composer, `Opzioni avanzate` chiuse, unico verbo `Invia`, nota di non collegamento, feedback inline; bozza+opzioni in `myagent.bozza.home`; `status`/`onRetry` |
| `ConversationView` | Con esempi: chat a colonna singola, select `Conversazione` solo ≤760px, thread con tool call `<details>`, composer; senza esempi: stato vuoto; `status`/`onRetry`; bozze per thread `myagent.bozza.conversazione.<id>` |
| `ProviderView` | Con esempi: documento read-only con ricerca/filtri locali, 3 provider generici/5 chiavi, stato parola+pallino, priorità/peso, spesa, cause in italiano; senza esempi: stato vuoto; `status`/`onRetry` |
| `SettingsView` + `UsageSection` | `Impostazioni` > `Utilizzo e costi`: costo stimato in evidenza 18px, periodo 7/30/90 giorni, sintesi, tabella per modello, empty state; nessuna tab o voce finta; `status`/`onRetry` |
| `CommandPalette` | Dialog modale con combobox+listbox, filtro per parole su label/hint (accenti ignorati, ordine libero: «utilizzo costi» trova Impostazioni), frecce con wrap, PageDown/PageUp ±5 con clamp, Home/End prima/ultima voce solo a query vuota (con testo restano del caret), Invio, Esc, Tab sull'input, vuoto `Nessun risultato per «…».`, focus ripristinato |
| `ViewState` / `PreparedViewState` | Pannello unico per `empty`/`loading`/`error`/`offline`/`permission` con icona, titolo, causa, azione; `loading`/`offline` `role="status"`, `error`/`permission` `role="alert"`; `PreparedViewState` aggiunge `Riprova` per errore/offline quando c'è `onRetry` |
| `dataSource.ts` / `sessionDraft.ts` | Tipi `DataSource`/`ConnectionStatus`, etichette, lettura/scrittura difensiva di `sessionStorage`; chiavi bozze e helper |
| Primitive CSS | `.button`, `.switch`, `.example-toggle`, `.sidebar__example-marker`, `.option-row`, `.field`, `.sr-only`, `.skip-link`, `.overlay`, `.palette`, `.view-state`, `.start-examples`, `.chat-*`, `.provider-*`, `.usage-*`; nessun file di componente separato |

### 4.3 Stati e comportamento

**Sorgente dati**: `esempio | live | vuoto`. Default `vuoto` (nessun server collegato, esempi spenti). `esempio` quando l'utente accende `Mostra esempi`: fixture in Home/Conversazioni/Provider/Utilizzo e marker unico. `live` è riservato a B1/B2 (`connection === "collegato"`); finché il client API non è cablato la connessione resta `non-collegato` e la sidebar mostra `Non collegato`. Spegnere gli esempi riporta immediatamente tutte le viste allo stato vuoto.

| Vista | Stato vuoto predefinito | Causa | Azione |
|---|---|---|---|
| Home | `Nessuna conversazione ancora` | `mYagent non è ancora collegato a un server: non ci sono conversazioni da riprendere e l'invio non parte.` | `Apri gli esempi` + composer `Invia` |
| Conversazioni | `Nessuna conversazione ancora` | `mYagent non è ancora collegato a un server e non ci sono conversazioni salvate in locale.` | `Apri gli esempi` |
| Provider e chiavi | `Nessun provider collegato` | `mYagent non è ancora collegato a un server: non ci sono provider né chiavi da mostrare.` | `Apri gli esempi` |
| Utilizzo e costi | `Nessun consumo da mostrare` | `mYagent non è ancora collegato a un server: non ci sono dati di utilizzo né costi da calcolare.` | `Apri gli esempi` |

**Stati preparati** (props `status`/`onRetry` su tutte e quattro le viste, non ancora attivati da chiamate reali): `loading` (`Caricamento in corso` — `Sto chiedendo i dati al server locale.`), `error` (`Non è stato possibile caricare i dati` — `Il server locale ha risposto con un errore. Riprova.` + `Riprova`), `offline` (`Server non raggiungibile` — `mYagent non riesce a contattare il server locale. Controlla che sia avviato e riprova.` + `Riprova`), `permission` (`Permesso negato` — `Questa sessione non ha i permessi necessari per vedere questi dati.`). Con uno stato non `ready` la vista nasconde contenuto, filtro e tabella e mostra `PreparedViewState`. Nessuno stato finge dati reali.

**Stato reale oggi:** nessuna chiamata di rete, quindi nessun loading/errore/offline/permesso negato in esecuzione; i vuoti sono quelli della tabella; gli altri vuoti sono `Nessun risultato per «…».` nella palette e `Pagina non trovata` per hash ignoti. `Invia` in Home è disabilitato senza testo (`title` + hint `sr-only`); `Invia` in chat è disabilitato senza testo (hint `sr-only`). **Niente UI di approvazione o run** finché non c'è il backend.

### 4.4 Interazione e tastiera

- `Ctrl/Cmd+K` apre e chiude la palette (toggle), `Esc` chiude, frecce su/giù con wrap e Invio selezionano; focus all'opener, `inert` sulla shell, click sul backdrop chiude.
- **Modalità esempio**: switch `Mostra esempi` (`<button role="switch">`, 40px, attivabile con Invio/Spazio), persistito in `sessionStorage` `myagent.esempio`; un solo controllo persistente, un solo marker; `Apri gli esempi` negli stati vuoti accende lo stesso stato. La preferenza sopravvive al rimontaggio nella stessa sessione e non a un nuovo contesto.
- **Home**: `Invio` invia (IME protetto), `Shift+Invio` va a capo; `Opzioni avanzate` chiuse non montano contenuto nel DOM; select `Permessi` sempre visibile nel composer (default `workspace-write`, conseguenza in una riga accanto; `Accesso completo` in ambra); con `Pianificazione automatica` spenta, `Passaggi massimi` e `Revisione del piano` si disabilitano, la scelta di revisione resta conservata ma ignorata finché disabilitata, e una riga dichiara il motivo (`…richiedono la pianificazione automatica`, collegata con `aria-describedby`). Il livello di permesso non è mai nascosto in un menu; il summary segnala solo le opzioni di pianificazione modificate (`Opzioni avanzate · modificate`). Bozza e opzioni (`goal`, `permissionMode`, `autoPrompt`, `loopRounds`, `planReview`) sopravvivono al cambio vista via `sessionStorage`; `advancedOpen` resta locale.
- **Conversazione**: `Invio` invia, `Shift+Invio` va a capo; il select `Conversazione` (visibile solo ≤760px via CSS; su desktop i thread sono in sidebar) aggiorna l'hash e carica la bozza del thread; bozze separate per thread in `sessionStorage`; nessun menu slash (`/` non apre nulla). Il cambio hash da sidebar aggiorna thread e bozza.
- **Provider**: con esempi, ricerca locale `Cerca provider o chiavi` (per parole senza accenti su nome/adattatore/indirizzo/gruppo/strategia/stato e chiavi; `Esc` svuota) e filtri rapidi segmentati `Tutti` / `Da controllare` / `Budget a rischio` / `Senza chiavi` con conteggi veri e `aria-pressed`; conteggio `N di M provider` in `role="status"`, stato vuoto filtrato con `Mostra tutti i provider` (focus torna alla ricerca). Nessuna azione su provider o chiavi. **Utilizzo**: 3 pulsanti con `aria-pressed`, periodo in `aria-live`, filtro locale che torna a 30 giorni uscendo.
- **Focus visibile** 2px `--violet-300` offset 2px (`a11y.css`); `:focus-visible` su tutti i controlli, inclusi switch e summary.

## 5. Accessibilità

- **Target** WCAG 2.2 AA; contrasti calcolati sui token (§3.1). **Non** eseguiti audit axe né test con screen reader.
- **Semantica**: `<aside aria-label="Navigazione principale">`, `<nav aria-label="Conversazioni">` / `Sezioni`, `<main id="main-content" tabIndex={-1}>`, `<section aria-labelledby>`, `role="dialog"` con `aria-modal` e `aria-label`, combobox/listbox con `aria-activedescendant` e `aria-expanded`, `role="status"` per stato sidebar, feedback Home, avviso conversazione e palette vuota, `role="note"` per il marker esempio, `role="status"`/`role="alert"` per gli stati di vista, `aria-live="polite"` per il periodo Utilizzo, `<details>/<summary>` per le tool call con `aria-label` «titolo: stato», tabella con `caption.sr-only` e `th scope`, periodo `aria-pressed`, `aria-current="page"`, switch `role="switch"` + `aria-checked`.
- **Tastiera/focus**: skip link primo nel DOM e senza cambio hash; focus su `main` dopo la navigazione; palette intrappolata sull'input con Tab, `Esc` chiude, focus ripristinato. Label esplicite o `sr-only` (`Cosa deve fare mYagent`, `Scrivi un messaggio`, `Conversazione`); lo switch `Mostra esempi` ha testo visibile e nome accessibile.
- **Non solo colore**: stati con testo/forma; pallini con etichetta; tool call con stato testuale; filtro periodo segmentato con `aria-pressed`, fondo e peso; marker con icona e testo; stato di connessione testuale con pallino (mint collegato, ambra collegamento/riconnessione, rosa errore, faint non collegato).
- **Layout**: 0 overflow orizzontale a **320–1600px** (8 larghezze × 4 rotte × 2 modalità, Chromium); la tabella Utilizzo mantiene tutte le colonne e scorre nel contenitore focusabile sotto ~640px (Modello sticky a sinistra e Costo sticky a destra durante lo scorrimento, proporzioni fisse 28/13/15/15/14/15%); chiavi Provider vanno a capo ≤800px. Su mobile `Non collegato`, `Cerca`, `Nuova conversazione`, switch e marker sono visibili; i thread di esempio sono raggiungibili da Home e dal select in chat.
- `prefers-reduced-motion` rispettato. Italiano hardcoded, nessun framework i18n.
- **Difetti noti**: il gruppo conversazioni di esempio è nascosto nella barra mobile (spazio a 320px). Zoom 200% (equivalente 640px CSS) e `forced-colors` verificati con Chromium il 2026-12-22: in forced-colors selezione, switch, disabilitati e pallini di stato usano colori di sistema (`Highlight`, `GrayText`, bordi `CanvasText` in `a11y.css`); `prefers-contrast: more` rafforza inchiostro secondario e bordi in `tokens.css`.

## 6. Adattamento multipiattaforma

Oggi esiste solo il frontend React/Vite (nessun guscio Tauri compilato); Android ha onboarding in 3 passi + layer Ktor (§7.3, [`design/android.md`](design/android.md)).

| Piattaforma | Adattamenti |
|---|---|
| Fedora/Linux | Tauri, tema scuro, tray, scorciatoie Ctrl, dialoghi nativi, resa WebKitGTK — da realizzare |
| Windows | Menu/finestra nativi, Ctrl, notifiche solo da app installata, scaling 125–150%, MSI/NSIS — da realizzare |
| macOS | Menu applicazione, Cmd, notifiche firmate, DMG — da realizzare |
| Android | Compose + Material 3; token caldi di §3.1; bottom navigation, composer fisso, sheet approvazioni, niente sidebar desktop. Oggi onboarding + layer Ktor/OkHttp; il resto — da realizzare |
| Futuri desktop | Stessa shell React; adattatori titlebar/menu; nessuna logica di prodotto nel guscio OS |

## 7. Inventario schermate

| # | Schermata | Rotta | Stato predefinito | Con «Mostra esempi» |
|---|---|---|---|---|
| 1 | **Home** | `#/` | `StartView` «Nuova conversazione»: empty state + composer `Invia` | Composer + elenco `Conversazioni di esempio` (§7.0) |
| 2 | **Conversazioni** | `#/conversations/<id>` | h1 `Conversazioni` + empty state; nessun composer | Chat a colonna singola con select mobile, thread, tool call, composer (§7.5) |
| 3 | **Provider e chiavi** | `#/providers` | h1 + intro + empty state `Nessun provider collegato` | Lista read-only: 3 provider generici, 5 chiavi (§7.6) |
| 4 | **Impostazioni > Utilizzo** | `#/settings/usage` | h1 `Impostazioni`, h2 `Utilizzo e costi`, empty state | Costo in evidenza, filtro 7/30/90, tabella per modello (§7.4) |
| 5 | Plugin & skill, Agenti & team, Workflow | — | catalogo, team, run, approvazioni | Da realizzare (nessuna voce in UI) |
| 6 | Android | — | onboarding/pairing, chat, attività, approvazioni, impostazioni | Onboarding + layer Ktor; resto da realizzare |

Le chiavi restano annidate nel provider; non esistono altre voci di navigazione o comandi in palette.

### 7.0 Home = nuova conversazione

- h1 `Nuova conversazione`; lede `Lavora su file e comandi, con approvazioni e limiti decisi da te.`; **composer prima** (azione primaria), poi **empty state** `Nessuna conversazione ancora` con causa e pulsante `Apri gli esempi` (solo a esempi spenti) o l'elenco esempi; textarea con label `sr-only` «Cosa deve fare mYagent», placeholder `Scrivi cosa deve fare mYagent…`, `maxLength` 4000 con contatore `N / 4.000 caratteri` dagli ultimi 400 e hint `sr-only` Invio/Maiusc+Invio via `aria-describedby`; riga `Permessi` (select + conseguenza) e nota `L'invio non è ancora collegato.` con **`Invia`** subito sotto il campo; `Opzioni avanzate` (`<details>` chiuso) sotto il footer, così aprirle non allontana Invia dal testo; (non più `Avvia`; disabilitato senza testo).
- **Con esempi attivi**: sotto il composer compare `Conversazioni di esempio` (h2 14px) con i 3 link reali, visibile solo ≤760px (su desktop la stessa lista è in sidebar); il composer resta invariato e l'invio non parte.
- **Permessi** (sempre visibili nel composer): select `Sola lettura` / `Scrittura nel progetto` (default) / `Accesso completo` (ambra) / `Revisione automatica`, conseguenza in una riga; solo bozza di sessione, dichiarato in UI («Vale per questa bozza: non viene applicato finché l'invio non è collegato.», anche in Opzioni avanzate); a ≤360px etichetta sopra e select a tutta larghezza (valore mai troncato). A viewport basso (≤540px) lede e suggerimenti cedono il posto al composer: Invia sopra la piega anche a 640×320 e 256×480, nota footer su riga propria.
- **Opzioni avanzate** (solo se aperte): `Pianificazione automatica` (switch, default on), `Passaggi massimi` (1 · esegui e verifica / 2 · rivedi il piano una volta / 3 · rivedi il piano due volte, default 2), `Revisione del piano` (switch, default off).
- **Invio**: `Invia` o Invio mostrano il feedback inline `role="status"` **`Non inviato: l'invio non è ancora collegato.`** e lasciano il testo nel campo; nessuna navigazione, drawer o toast. Bozza e opzioni sopravvivono al cambio vista (sessionStorage).
- Screenshot: [01-dashboard-preview.png](screenshots/01-dashboard-preview.png) (1600×900; il comando resta `screenshot`, il nome file `dashboard` è storico).

### 7.1 Direzione per la conversazione desktop

- Il thread è il contenuto: una colonna (max 760px), corpo 15px, niente cronologia fissa, niente pannelli sempre aperti, niente Pausa/Modello/Dettagli finché non ci sono dati veri. Il select del thread su desktop è stato rimosso (resta solo ≤760px, dove la sidebar non mostra i thread).
- Budget, piano, contesto, permessi e ciclo automatico torneranno solo con dati reali dal backend; le approvazioni apriranno una scheda con comando/diff esatto, rischio e scadenza.
- **Non implementati**: streaming, invio al runtime, selettore modello, allegati binari/upload, cronologia persistente. (Menu slash locale e copia dei blocchi codice sono implementati, vedi Thread/Composer sotto.)

### 7.2 Direzione per i provider e le chiavi

- Un provider è un'**entità logica**: le chiavi sono righe annidate, non provider duplicati. Chiavi mascherate (`chiave-esempio-…a1b2`), nessun «mostra», il valore completo non arriva al client.
- Con il backend: stato e cooldown con causa/reset in italiano, spesa e limiti, test di connessione vero, chiamate/errori, rotazione e riattivazione esplicita e auditata. Oggi è read-only e lo dichiara tramite lo stato unico; nessuna nota per schermata.

### 7.3 Direzione Android

- Onboarding: server (URL/QR), pairing, verifica connessione con diagnostica. Lo scheletro copre i tre passi con layer Ktor/OkHttp (`GET /health`, pairing complete/claim/cancel); niente QR/fotocamera, token solo in memoria, resto da realizzare ([`design/android.md`](design/android.md)).
- Home: attività in corso e approvazioni in attesa, composer sempre raggiungibile; chat con bolle leggere, codice scorrevole, stop durante lo streaming; sheet per attività/approvazioni; notifiche con deep link senza contenuti sensibili.
- Token caldi di §3.1; Material 3, target 48dp, minimo 12sp; il pacchetto Android oggi usa i font di sistema.

### 7.4 Utilizzo dentro Impostazioni

- **Collocazione**: `#/settings/usage`, voce sidebar `Impostazioni`; pagina con h1 `Impostazioni`, poi `Utilizzo e costi` (h2). Nessuna tab, voce pianificata o pulsante `Generale`/`Provider`; `Altre sezioni in arrivo.` è stato rimosso.
- **Stato vuoto**: a esempi spenti mostra `Nessun consumo da mostrare` con causa e `Apri gli esempi`; niente filtro, sintesi o tabella.
- **Con esempi**: riga di sintesi con **costo stimato in evidenza** (`.usage-cost`, 18px/600: `71,85 $` a 30 giorni) seguito da `costo stimato · Ultimi 30 giorni` (`aria-live="polite"`); sotto, data del periodo, token totali, richieste, cache; riga derivata dalle sole righe mostrate con modello più costoso (quota %) e costo medio per richiesta (fino a 4 decimali, mai `0,00 $`); 3 pulsanti `7 giorni` / `30 giorni` / `90 giorni` (etichette estese in `aria-label`/`title`, default 30, target 40px); tabella `Modello · Richieste · Input · Output · Cache · Costo` con 5 `Modello di esempio N`. Niente nota di esempio per schermata: vale il marker unico.
- **Esporta CSV**: accanto al periodo, scarica localmente le sole righe mostrate (separatore `;`, decimali con virgola, valori pieni ricalcolabili, riga Totale, esempi marcati nel file, celle anti formula-injection); feedback transitorio `File CSV scaricato.`
- **Ordinamento tabella**: ogni intestazione è un pulsante `Ordina per …` (target 40px, `aria-sort` sulla colonna attiva, freccia visibile solo lì); primo clic numeriche decrescenti e `Modello` crescente alfabetico, clic successivo inverte; ordine stabile a parità di valore; il CSV segue l'ordine mostrato. Solo righe già caricate, nessun dato nuovo.
- **Quota di costo**: sotto ogni modello barra neutra decorativa + testo `N% del costo` calcolato sul totale delle righe mostrate (helper `state/usageInsights.ts`, costi sporchi a zero, forced-colors con colori di sistema). Niente grafico, KPI card o donut; i totali sono calcolati dai modelli (token = input + output, cache a parte, costo = somma dei `costUsd`).
- **Fixture** [`src/preview/usage.ts`](../apps/desktop/src/preview/usage.ts): deterministica, nomi generici (`Modello di esempio 1…5`, id `modello-esempio-N`), data finale 20 dicembre 2026, moltiplicatori `0,24 / 1 / 2,75`; nessuna rete.
- **Responsive**: tabella scorrevole nel contenitore; ≤620px sparisce `Cache`, ≤460px `Richieste` e testo a 12px; ≤380px periodo a 13px. Screenshot: [02-settings-usage-preview.png](screenshots/02-settings-usage-preview.png) (1600×1200).

### 7.5 Conversazione

- **Stato vuoto**: a esempi spenti, h1 `Conversazioni` + `Nessuna conversazione ancora` (causa + `Apri gli esempi`); nessun composer, nessun select. Un deep link `#/conversations/<id>` resta su questo stato finché non si attiva `Mostra esempi`, poi apre il thread.
- **Intestazione (con esempi)**: h1 con il titolo del thread; select `Conversazione` (label visiva nascosta) visibile solo ≤760px con i 3 thread; nessuna nota «Conversazione di esempio» (c'è il marker unico in sidebar), nessun selettore Modello, nessun Dettagli.
- **Thread**: una colonna; messaggi con byline `Tu` / `mYagent`; testo 15px a blocchi sicuri (paragrafi, titoli `#`–`###`, elenchi puntati/numerati con marcatori, annidati fino a tre livelli con rientro di almeno 2 spazi (oltre resta continuazione testuale; sotto-voci dentro la voce padre per lettura, Trova e voce) e liste di controllo `- [ ]`/`- [x]` di sola lettura (casella disegnata, stato sr-only «Completata/Da fare», voce completata attenuata, nessun controllo cliccabile finto), citazioni `>` come `<blockquote>` con barra laterale neutra (paragrafi separati da riga `>` vuota, livelli annidati appiattiti, dentro solo paragrafi), separatore `---`/`***`/`___` come `<hr>` neutro, tabelle Markdown con separatore coerente — intestazioni `th scope="col"`, allineamenti dal separatore, scorrimento interno focusabile solo se scorre, righe irregolari con celle vuote/eccesso scartato, frase con `|` senza separatore resta testo —, codice inline tra backtick → `<code>`, link Markdown `[etichetta](url)` e URL nudi solo http/https verificati (niente credenziali incorporate o altri schemi: restano testo) → `<a target="_blank" rel="noopener noreferrer">` sottolineato con dominio attenuato accanto all'etichetta e avviso sr-only «si apre in una nuova scheda», in stampa URL completo dopo l'etichetta; immagini Markdown `![descrizione](url)` solo http/https verificate come segnaposto con descrizione (o «Immagine senza descrizione») e dominio, pulsante `Mostra immagine`/`Nascondi immagine` 40px `aria-expanded`: la rete verso l'host terzo parte solo al clic, senza referrer, errore dichiarato con `Riprova` e `Apri originale`, in stampa descrizione+dominio e l'immagine solo se già mostrata; niente HTML, il resto resta testo); blocco di codice recintato con etichetta linguaggio (o `Codice`), pulsanti `Copia codice` e `Scarica` 40px con feedback (file locale `codice.<estensione>` solo da linguaggio noto, ignoto/assente → `.txt`), area mono scorrevole focusabile con nome accessibile, in stampa a capo per intero; recinzione senza chiusura (streaming) resa come codice fino a fine testo. `Trova` conta solo il testo visibile (recinzioni e linguaggio esclusi). Tool call come `<details>` con icona file/shell, titolo, stato `Completato` / `Non riuscito` (ambra), chevron, target 40px; corpo con comando e output in mono. Il thread scorre nella propria area.
- **Contenuti**: risposte dichiarate `Risposta di esempio`, tool `Esempio di lettura file`, `Esempio di comando`, `Esempio di controllo licenze`, `Esempio di test`; output `Output di esempio (nessun test eseguito).`; nessun «Fatto», nessun conteggio di test/pacchetti.
- **Composer**: ancorato in fondo, textarea `Scrivi un messaggio…` che cresce fino a 160px (ricalcolo anche al resize finestra e al rimontaggio con bozza presente), `maxLength` 4000 come Home con contatore vicino al limite, hint `sr-only` Invio/Maiusc+Invio, `Invio` invia, `Shift+Invio` va a capo (IME protetto), `Invia` 40px disabilitato se vuoto con hint `sr-only`; l'invio mostra inline `Non inviato: l'invio non è ancora collegato.` (`role="status"`) e **lascia il testo nel campo**. Sotto ogni messaggio utente azioni reali `Copia` e `Riusa come bozza` (riempie il composer locale senza inviare né modificare l'originale; una bozza diversa già scritta non viene sovrascritta; oltre 4.000 caratteri la bozza è troncata con avviso esplicito). Scorrendo indietro oltre 240px dal fondo compare la pillola `Ultimo messaggio` per tornare in fondo (focus alla regione messaggi, movimento ridotto rispettato). Sotto ogni risposta assistente azioni reali `Copia` (clipboard locale, feedback `Copiato.`/`Copia non riuscita.`) e `Leggi`/`Ferma` (sintesi vocale locale del sistema in italiano, testo ripulito dalla formattazione, stop a cambio conversazione/vista) e `Utile`/`Non utile` (`aria-pressed`, voto salvato solo su questo dispositivo e dichiarato nell'annuncio finché manca l'endpoint; ricliccare rimuove); rigenera assente finché manca il backend. Trova (`Ctrl/Cmd+F`) cerca solo nei messaggi, dichiarato nel campo (`azioni escluse`). Anteprima azione: sotto 1100px copre la chat ed è dialogo modale (focus trap, sfondo `inert`), da 1100px rail affiancata non modale. Intestazione chat con riepilogo vero dei soli messaggi caricati (`N messaggi caricati · circa M parole · K azioni`, marcatore esempio quando attivo, fuori dalla stampa) e azioni reali `Cerca`, `Esporta` (Markdown locale), `Stampa` e `Rinomina` (titolo salvato su dispositivo) (foglio chiaro col solo contenuto: niente sidebar/composer/controlli, thread espanso per intero, azioni aperte solo in stampa, data e marcatore esempio sul foglio; su mobile solo icone con `aria-label` completi). Pulsante `Allega testo` in Home e chat: file di testo (max 256 KB) scelto o trascinato sul composer, letto sul dispositivo e inserito in bozza con intestazione `[File: nome]`, troncamento al limite 4.000 dichiarato, tipi non testuali rifiutati con motivo; nessun upload finché manca il backend. Menu slash con soli comandi locali veri (`/nuova`, `/conversazioni`, `/provider`, `/utilizzo`, `/stato`).
- **Cambio thread**: il select (mobile) o il link in sidebar aggiorna `#/conversations/<id>`; l'hash è la fonte di verità; la bozza è separata per thread (`myagent.bozza.conversazione.<id>`) e sopravvive al cambio vista; id sconosciuto → prima conversazione solo con esempi attivi. Nessuno stato demo proprio, nessun run/budget/loop/permesso inventato.
- Screenshot: [03-conversation-preview.png](screenshots/03-conversation-preview.png) (1600×1000).

### 7.6 Provider e chiavi

- **Collocazione**: `#/providers`, voce sidebar `Provider e chiavi`, titolo documento `mYagent · Provider e chiavi`; nessuna tab Provider in Impostazioni.
- **Stato vuoto**: h1 `Provider e chiavi`, intro `I servizi che mYagent può usare, con le loro chiavi.`, poi `Nessun provider collegato` con causa e `Apri gli esempi`.
- **Layout documento** (max 980px, con esempi): h1, intro, barra ricerca/filtri locali (conteggi derivati dai dati mostrati; `Da controllare` = provider o chiave non operativi, `Budget a rischio` = chiave ≥90% del budget), poi 3 `<article>` separati da bordi da 1px (non card): nome + stato (pallino `aria-hidden` + etichetta), endpoint in mono, specifiche con adattatore, strategia ed eventuale gruppo di quota; sotto, elenco chiavi in griglia con intestazioni `Etichetta · Chiave · Priorità · peso · Stato · Spesa`. Nessuna nota di esempio per schermata: vale il marker unico.
- **Provider (3) e chiavi (5), tutti generici**:
  - **Provider di esempio A** — `adapter-esempio-a`, `https://api.esempio.invalid/v1`, priorità, quota `gruppo-esempio-a`, `Parzialmente operativo`; `Principale` operativa (33,60 $ / 35,00 $), `Riserva` `In pausa · Troppe richieste: riprova tra 4 min.` (5,00 $ / 10,00 $).
  - **Provider di esempio B** — `adapter-esempio-b`, `https://api.esempio.invalid/v1`, peso, quota `gruppo-esempio-b`, `Parzialmente operativo`; `Principale` operativa (21,60 $ / 30,00 $), `Secondaria` `Bloccata · La chiave non è più valida: va sostituita.` (3,80 $ / 15,00 $).
  - **Provider locale di esempio** — `adapter-locale-esempio`, `http://127.0.0.1:11434`, a rotazione, `Operativo`; `Accesso locale`, operativa, `Nessun costo` (budget 0).
- **Sola lettura**: unici pulsanti i filtri locali dell'elenco, 0 switch, nessuna azione (`Test connessione`, `Aggiungi chiave`, abilita/disabilita) e nessun toast; spesa come testo, non barra; spesa ≥90% del budget segnalata in testo ambra (`· budget quasi esaurito`, ≥100% `· budget esaurito`, derivata dai dati esistenti; ≤560px su riga propria per non schiacciare il nome chiave); chiavi mascherate; causa in italiano accanto allo stato.
- **Fixture** [`src/preview/providers.ts`](../apps/desktop/src/preview/providers.ts), deterministica, senza rete. **Responsive**: una colonna; ≤800px righe chiave a griglia nome/spesa, chiave/stato, meta; ≤420px stato e meta su righe piene.
- Screenshot: [04-providers-preview.png](screenshots/04-providers-preview.png) (1600×1000; lo script parte da 1600×1000 e allunga se il contenuto lo richiede).

## 8. Verifica e iterazione

- **Screenshot**: [`scripts/screenshot.mjs`](../apps/desktop/scripts/screenshot.mjs) apre la preview in Chromium headless, verifica errori di console, segnala overflow e salva i 4 PNG in [`screenshots/`](screenshots/). Comandi: `pnpm screenshot` (Home; la chiave interna resta `dashboard` per storia), `screenshot:usage`, `screenshot:conversation`, `screenshot:providers`. Default: modalità esempio via `sessionStorage` (`MYAGENT_EXAMPLES=0` o `--no-examples` per lo stato vuoto; in quel caso Conversazione mostra lo stato vuoto).
- **Verifiche del 22 dicembre 2026**:
  - `pnpm verify` → **verde**: typecheck, **64/64 test** (`src/test/App.test.tsx` 24, `src/test/fixtures.test.ts` 2, `src/api/*.test.ts` 38 del client API B1), `audit:css` pulito, build. `pnpm test` da solo: 6 file, 64 test.
  - `pnpm audit:css` pulito: **316 regole, 160 classi, 33 file sorgente TS/TSX**, 0 regole morte, 0 classi non usate, 0 keyframes orfani; prefissi dinamici: `chat-tool__status--*`, `chat-msg--*`, `provider-dot--*`, `view-state--*`.
  - Build: CSS **39,77 kB** (gzip 9,61 kB), JS **261,33 kB** (gzip 80,94 kB); sorgenti CSS **2.503 righe** in 7 file.
  - **Controllo Chromium ad hoc** (preview `http://127.0.0.1:4173`, 8 larghezze — 320, 375, 520, 760, 768, 1024, 1440, 1600 — × 4 rotte × 2 modalità = **64 caricamenti**): **0 overflow orizzontale**, **0 gradienti**, **0 testi visibili <12px**, **0 target interattivi <40px** (esclusi i campi di testo), **0 errori di console**; marker visibile a tutte le larghezze in modalità esempio e assente senza; `Non collegato`, `Cerca` e switch visibili anche a 320px; in Conversazione il select è visibile solo ≤760px e `.chat-view` entra nel viewport (barra 105px/144px); sidebar senza scroll orizzontale. I controlli non sono una suite CI versionata e non c'è visual regression.
  - Test UI: 24 casi in `App.test.tsx` + 2 in `fixtures.test.ts` (elenco nel [`README`](../apps/desktop/README.md)).
- **Guardia CSS**: `pnpm audit:css` ([`scripts/audit-css.mjs`](../apps/desktop/scripts/audit-css.mjs)) fallisce con regole/classi/keyframes non usati; opzioni `--json`, `--verbose`, `--no-fail`.
- **Audit**: critiche del giro precedente in [ui-round2-critique.md](research/ui-round2-critique.md), [ui-round2-ux.md](research/ui-round2-ux.md) e [ui-round2-final.md](research/ui-round2-final.md); il debito e la sua chiusura in [`planning/04-ui.md`](planning/04-ui.md).
- **Non verificato**: audit axe, screen reader reali; nessun test con utenti né visione critica delle immagini. Colori e spaziature vanno rivisti a occhio umano.

## 9. Cosa non è ancora coperto (limiti e difetti noti)

- **Nessun collegamento al backend**: la sorgente `live` non è raggiungibile; Home, Conversazioni, Provider e Utilizzo mostrano lo stato vuoto o, con `Mostra esempi`, fixture locali. L'invio non parte, il select thread non carica dati reali, il filtro periodo non interroga il server.
- **Stati preparati non ancora innescati**: `loading`/`error`/`offline`/`permission` esistono come componenti/props e sono testati, ma nessuna chiamata reale li attiva; vanno mappati sul client API e sullo stato connessione in B1/B2. Gli esempi dovranno spegnersi all'arrivo del primo dato reale.
- **Niente approvazioni o run in UI** finché non c'è il backend: niente Home inbox, Pausa/Riprendi, Budget, pannelli di dettaglio.
- **Difetti noti**: su mobile il gruppo conversazioni di esempio è nascosto nella barra (spazio a 320px) e resta raggiungibile da Home e dal select; `advancedOpen` in Home non è persistito; `mark.svg` non è montato.
- **Accessibilità non verificata** con axe/screen reader/zoom 200%; contrasti calcolati sui token. **Temi/colori/spaziature** da rivedere a occhio umano; solo tema scuro; logo provvisorio non registrato.
- **Piattaforme**: nessun guscio Tauri compilato (serve `webkit2gtk4.1-devel`); Android copre solo onboarding + layer Ktor.
- **Non implementati**: i18n, allegati binari/upload server, streaming, cronologia persistente, rotazione/riattivazione chiavi, schermate Plugin & skill, Agenti & team, Workflow.
- **Prossimo passo**: collegare il client API e l'auth (B1/B2), mappare la connessione reale su sidebar e stati di vista, poi Conversazioni reali read-only e invio/streaming; guscio Tauri e nuove schermate una alla volta con screenshot e criteri di accettazione.
