# Design system e direzione visiva (provvisoria)

> **Stato (21 dicembre 2026, commit `8f8d391`):** identità provvisoria e quattro
> schermate implementate come anteprima React/Vite — **Home**, **Conversazioni**,
> **Provider e chiavi** e **Impostazioni > Utilizzo**. Sono tutte alimentate da
> fixture locali in [`apps/desktop/src/preview/`](../apps/desktop/src/preview/) e
> nessuna è collegata al backend. L'ondata "de-slop" ha tolto dalla navigazione
> e dalla palette le voci pianificate, i componenti orfani e le azioni finte; lo
> stato reale è in §7. Screenshot reali:
> [Home](screenshots/01-dashboard-preview.png) (1600×900),
> [Utilizzo](screenshots/02-settings-usage-preview.png) (1600×1200),
> [Conversazione](screenshots/03-conversation-preview.png) (1600×1000),
> [Provider e chiavi](screenshots/04-providers-preview.png) (1600×1118).

## 1. Personalità

mYagent non deve sembrare un chatbot con un tema scuro, né una dashboard da
startup. Deve sembrare un **posto di lavoro tranquillo**: una scrivania dove si
capisce subito cosa è in corso, cosa aspetta una risposta e da dove riprendere.

Parole chiave: *calma, umana, concreta, sobria*.

- **Fondo carbone caldo**, non nero-blu né viola fluorescente.
- **Un solo accento lilla spento**, usato per stati selezionati e focus; il
  primario è crema. Il colore non è mai l'unico segnale.
- **Titoli editoriale in Newsreader**, testi in Inter, codice in JetBrains Mono.
  Nessun titolo in maiuscolo con tracking; i titoli sono frasi, non etichette.
- **Niente gradienti, glow, griglie decorative, vetro o bagliori orbitali.**
  Un bordo sottile e una superficie piatta fanno quasi tutto.
- **Meno componenti in scena**: la Home è un inbox con *Da approvare* e *In
  corso*. Metriche, orbite di team, workflow e pool di provider non stanno in
  Home e non sono voci di navigazione. Provider e chiavi ha una schermata
  dedicata (§7.6).
- **Microcopy in italiano naturale**: "Bentornato.", "Ecco dove eravamo
  rimasti.", "Da approvare", non "Centro operativo" o "workforce".
- **Densità controllata**: una sola azione primaria per schermata e un solo
  prossimo passo evidente. Il resto può aspettare.

## 2. Logo e identità sostituibile

- Segno: una **M costruita come costellazione** dentro un quadrato arrotondato
  viola scuro, con nodi luminosi e un alone contenuto. È astratto, senza lettere
  di un brand esistente, adatto a icona 16–512 px.
- Asset: [`../apps/desktop/public/brand/mark.svg`](../apps/desktop/public/brand/mark.svg)
  e favicon [`favicon.svg`](../apps/desktop/public/brand/favicon.svg).
- Wordmark: `mYagent` in Newsreader 500, letter-spacing negativo. La `Y` maiuscola
  aiuta la lettura e resta riconoscibile in piccolo.
- **Sostituibilità**: il percorso del logo, il nome, la tagline e la versione
  vivono in [`apps/desktop/src/config/brand.ts`](../apps/desktop/src/config/brand.ts).
  I componenti usano `brand.logoUrl` tramite `BrandMark`; nessun componente
  importa un asset hardcoded. Per cambiare identità si sostituiscono i file in
  `public/brand/` e i valori di `brand`. Il favicon è referenziato in
  `apps/desktop/index.html`.
- Uso: non deformare, non cambiare i colori del segno, mantenere spazio minimo
  pari al 25% del lato; non usare il logo come sfondo ripetuto.
- Il logo è provvisorio e non è registrato. Non usare marchi di terzi (OpenAI,
  Anthropic, Google, ecc.) come icone del prodotto.

## 3. Token di design

Sorgente: [`apps/desktop/src/styles/tokens.css`](../apps/desktop/src/styles/tokens.css).

### 3.1 Colore

| Token | Valore | Uso |
|---|---|---|
| `--bg` | `#15120f` | Fondo applicazione |
| `--bg-deep` | `#100e0c` | Fondo sidebar, blocchi codice, campi |
| `--surface` | `#1b1713` | Pannelli, card, drawer |
| `--surface-raised` | `#221d17` | Palette, toast, controlli selezionati |
| `--surface-soft` | `rgba(243,235,222,.035)` | Hover, righe, chip |
| `--panel-top` / `--panel-bottom` | `#1b1713` | Pannelli piatti (stesso valore) |
| `--text` | `#f2eadf` | Testo primario |
| `--text-2` | `#cec2b0` | Testo secondario |
| `--muted` | `#a99d8c` | Metadati; 6,69:1 su `--surface` |
| `--faint` | `#9a8e7d` | Testo terziario; 5,55:1 su `--surface`, 5,21:1 su `--surface-raised` |
| `--violet-200` … `--violet-700` | `#e0d3e8` … `#5d4c67` | Scala dell'accento lilla spento |
| `--violet-300` / `--violet-400` | `#c9b7d5` / `#b29bc3` | Accento spento, focus, stati attivi, barre del grafico |
| `--mint` / `--mint-soft` | `#a4bd9b` / `rgba(164,189,155,.12)` | Attivo/operativo |
| `--amber` / `--amber-soft` | `#d4b07a` / `rgba(212,176,122,.12)` | Attenzione/in attesa |
| `--blue` / `--blue-soft` | `#9eb3bf` / `rgba(158,179,191,.12)` | Dato/grafico |
| `--rose` | `#c7a0a2` | Errore/quarantena |
| `--border` | `rgba(243,235,222,.10)` | Bordi normali |
| `--border-strong` | `rgba(243,235,222,.19)` | Hover/focus di contenitore |
| `--border-subtle` | `rgba(243,235,222,.06)` | Divisori e bordi dei pannelli |
| `--control-border` | `#7c705e` | Bordi dei controlli interattivi (switch, segmented, range, textarea, select); 3,68:1 su `--surface` |

Raggi: `--radius-sm 6px`, `--radius-md 10px`, `--radius-lg 14px`,
`--radius-xl 16px`; bottoni 8px; pillole solo per dots/badge minimi.
Ombre: `--shadow-panel: none`, `--shadow-violet: none`;
`--shadow-popover: 0 16px 44px rgba(0,0,0,.36)` solo per palette e toast.

**Regole**

- L'accento lilla è riservato a focus, selezione e stato attivo; il primario usa
  il crema `#e9dfcd` con testo `#1b1713`. Grandi aree sature sono vietate.
- **Nessun gradiente decorativo o glow.** Il fondo è piatto e il grafico
  dell'Utilizzo è monocolore (`--violet-400`); sulle quattro viste gli elementi
  con `background-image` a gradiente sono **0** (misurato con Playwright).
- Successo/attenzione/errore non sono mai comunicati solo dal colore: icone,
  testo o forma. I pallini di stato di Provider e chiavi hanno sempre l'etichetta
  accanto.
- Contrasto minimo: testo normale 4,5:1; testo grande 3:1; UI 3:1. `--faint` è
  `#9a8e7d` (5,55:1 su `--surface`, 5,21:1 su `--surface-raised`); i valori sono
  calcolati sui token, non da un audit axe.

### 3.2 Tipografia

| Ruolo | Font | Pesi | Note |
|---|---|---|---|
| Display/titoli | Newsreader Variable | 500 | H1 Home 42–58px; H1 delle pagine 36–46px; titoli pannello 16–27px |
| Testo/UI | Inter Variable | 400/500/600 | Base 14px; corpo chat 14px; metadati 12px; tabelle 13px |
| Codice/ID/costi | JetBrains Mono Variable | 400/500/700 | Comandi, percorsi, chiavi mascherate, `kbd` |

- **Pavimento tipografico:** i testi visibili non scendono sotto i 12px, con tre
  eccezioni misurate a 11px: la versione nella riga di stato della sidebar
  (`v0.1.0-preview`), il contatore `0/4000` del drawer e i tasti `Esc` della
  command palette. Il conteggio è verificato sulle viste a riposo e con drawer o
  palette aperti.
- **Nessun maiuscoletto decorativo:** sulle quattro viste il numero di elementi
  visibili con `text-transform: uppercase` è **0** (misurato). La data della Home
  usa solo `capitalize`.
- Scala usata: 12–13px per metadati ed etichette; 13px per le tabelle e i testi
  secondari; 14px per il corpo; 19–27px per i titoli dei pannelli; 42–58px per
  l'H1 della Home.
- Font con licenza SIL OFL, inclusi nel bundle; nessun caricamento da CDN a
  runtime (privacy e offline).

### 3.3 Spaziatura, forma, profondità

- Base 4px: 4/8/12/16/20/24/28/32. Area principale `max-width: 1240px`, padding
  `36px 40px 44px` (`28px 26px 32px` sotto 980px, `22px 18px 28px` sotto
  760px); sidebar 224px; topbar 52px (54px sotto 760px).
- Nella Home i due blocchi sono **liste nude**: nessun bordo, sfondo o raggio
  (`.home-grid > .panel` viene azzerato). I pannelli veri sono le card di
  Utilizzo (raggio 12px) e di Provider e chiavi (14px); drawer e palette hanno
  raggio 14px.
- Bordi: 1px con alpha basso; `--control-border` per i controlli interattivi.
  **Nessuna ombra sui pannelli**, nessun blur; l'ombra è solo di palette e toast
  (`--shadow-popover`).
- **Nessuna texture**: niente griglia di sfondo (`body::before` è disabilitato in
  `calm.css`).

### 3.4 Movimento

- Durate 120–220ms, easing `cubic-bezier(.22,1,.36,1)`.
- Solo feedback: hover, apertura drawer/palette, spinner di scrittura e icona di
  passo attivo. Niente pulsazioni o orbite decorative.
- `prefers-reduced-motion: reduce` azzera animazioni e transizioni.
- Lo stato non dipende dall'animazione: quando è ferma, resta leggibile.

### 3.5 Iconografia

- Set: Lucide (licenza ISC), tratto 1,7–1,8, dimensioni 13–18px.
- Icone semantiche, non decorative: ogni icona ha un `aria-hidden` se il testo
  accanto è sufficiente. Niente emoji nell'interfaccia operativa. Il logo in
  sidebar è un `<img>` con `aria-hidden` e `alt` vuoto, accanto al wordmark.
- Non ci sono avatar nelle schermate attuali: le righe mostrano nome/ruolo come
  testo. Nessuna foto finta.

## 4. Struttura e componenti

### 4.1 Shell desktop

- **Sidebar 224px** (rail 76px a 980px, nascosta <760px): brand, **quattro voci
  reali** — *Home, Conversazioni, Provider e chiavi, Impostazioni* — senza
  gruppi, e in fondo la riga di stato `Anteprima locale` con la versione
  `v0.1.0-preview` (`role="status"`, nascosta nel rail). Nessuna workspace-card, nessuna voce
  pianificata, nessun toast "pianificata": le schermate non realizzate non sono
  in navigazione né nella palette.
- **Topbar 52px solo fuori dalla Home** (Conversazioni, Provider e chiavi,
  Impostazioni): breadcrumb con la sola pagina corrente (`Conversazione`,
  `Provider e chiavi`, `Impostazioni`) e pulsante `Cerca` con `Ctrl K`. Nessun
  badge promozionale, nessun pulsante `+`, nessun blur.
- **Home**: header con data, H1 serif `Bentornato.`, sottotitolo `Ecco dove
  eravamo rimasti.`, icona di ricerca (apre la palette) e CTA primaria `Nuova
  attività`. Poi l'inbox con *Da approvare* e *In corso* e la nota `Dati di
  esempio · anteprima locale, nessun server collegato.` Non ci sono metriche,
  orbit, workflow o pool.
- **Main**: `<main id="main-content" tabIndex={-1}>`; dopo una navigazione da
  sidebar o palette il focus viene spostato su `main` nel frame successivo. Il
  primo elemento del DOM è lo skip link `Vai al contenuto` (`#main-content`).
  Lo skip link preventDefault e focalizza `main` senza cambiare hash/vista; le
  voci della sidebar sono `<a href="#/...">` reali (link con `aria-current`).
- **Rotte hash**: `#/` Home; `#/conversations/...` Conversazioni;
  `#/providers` Provider e chiavi; `#/settings/usage` Impostazioni > Utilizzo.
  Qualsiasi altro hash apre la Home.
- **Overlay**: palette e drawer non sono mai montati insieme (`Ctrl K` è
  ignorato mentre il drawer è aperto); con un overlay aperto la shell ha
  `inert`.

### 4.2 Componenti chiave

| Componente | Stati / note |
|---|---|
| `App` | Routing hash, topbar condizionale, palette/drawer esclusivi, `inert` sulla shell, focus su `main`, toast unico |
| `Sidebar` + `runtime-line` | 4 voci reali con `aria-current="page"`; stato runtime demo in basso (`role="status"`) |
| `Topbar` | Breadcrumb pagina corrente + trigger `Cerca` (`Ctrl K`); solo fuori dalla Home |
| `CommandPalette` | **5 comandi reali**: `Nuova attività` (Componi) + le 4 voci di navigazione (Apri). Nessuna voce `Pianificato`. Combobox + listbox, filtri su label/hint, frecce con wrap, Invio, Esc, Tab riporta all'input, focus ripristinato alla chiusura; vuoto `Nessun risultato.` |
| `NewTaskDrawer` | Dialog laterale (`role="dialog"`, `aria-modal`), focus trap, focus iniziale su `Obiettivo`. Controlli: `Obiettivo` (textarea, max 4000, contatore), `Livello di autonomia` segmented `Manuale / Assistita / Autonoma` (radio, default Assistita, una sola descrizione), `Opzioni avanzate` (`<details>` **chiuso** con `Pianificazione automatica` switch, `Passaggi massimi` select 1/2/3, `Revisione del piano` switch), una sola nota `Anteprima: l'invio non è collegato al server.`, `Annulla` / `Avvia attività` (disabilitato senza testo, `title` «Scrivi prima un obiettivo»). Con Pianificazione automatica off, Passaggi e Revisione si disabilitano e Revisione torna off. L'invio resta locale: feedback inline + toast, drawer aperto |
| `ApprovalsCard` | `Da approvare` (senza meta); agente, azione, comando esatto in mono, rischio, `Rifiuta` / `Approva`; dopo la decisione il contenuto diventa `Decisione di esempio registrata · nessun comando eseguito.` e parte un toast. Decisione solo in memoria |
| `ActiveRuns` | `In corso` con 3 righe non interattive: titolo, contesto, stato a destra (`In esecuzione`, `In esecuzione`, `In coda`); nessun click finto. Nessuna barra, tempo o costo |
| `ConversationView` | Thread a una colonna (fino a 1100px); `Dettagli` apre/chiude un secondo pannello da 320px (sotto 1100px drawer con backdrop). Select `Conversazione` (3 fixture) e `Modello` (4 modelli), composer, `Pausa`/`Riprendi`, tool card `<details>`. Dettagli in §7.5 |
| `SettingsView` + `UsageSection` | Una sola voce reale `Utilizzo` (non un pulsante) e nota non interattiva `In arrivo: Generale, Autonomia, Notifiche, Server`; nessuna tab Provider. Usage: riepilogo unico, un grafico monocolore, una tabella. Dettagli in §7.4 |
| `ProviderView` | Sola lettura: 3 card provider (`article`) con 5 chiavi annidate, stato, spesa, quota. **Nessun pulsante, nessuno switch, nessun toast**; una sola nota di anteprima. Dettagli in §7.6 |
| `Toast` | `role="status"`, `aria-live="polite"`, auto-dismiss 6s, pausa su hover/focus, chiusura con X; sollevato sopra il composer in Conversazione |
| `BrandMark` | Immagine del logo da `brand.logoUrl`, decorativa |
| Primitive CSS | `.button` (primary/ghost/sm, disabled), `.icon-button` (32px, 34px in Home), `.panel`, `.progress` (`role="progressbar"` usata nei Dettagli), `.switch` (`role="switch"`), segmented autonomia, chips. Non sono file di componente separati |

**Componenti orfani eliminati** in `8f8d391`: `MetricsRow.tsx`, `TeamOrbit.tsx`,
`WorkflowCard.tsx`, `ProviderPool.tsx` e `lib/style.ts`. Non sono importati da
nessun file. Il CSS legacy che li stilava (`.metric-card*`, `.team-orbit*`,
`.workflow-*`, `.provider-row*`, `.runtime-mini*`, ecc.) è ancora presente in
`app.css` ma non è raggiunto dai componenti montati: la pulizia del CSS è un
passo separato, non completato.

### 4.3 Stati e comportamento

Stati richiesti per il prodotto (direzione, non tutti implementati):

- **Loading**: skeleton con forma simile al contenuto; nessuno spinner a tutto
  schermo per una singola card.
- **Empty**: spiega cosa manca e offre l'azione successiva; non nasconde i
  controlli.
- **Error**: causa, cosa è stato conservato, azione (riprova/apri log); nessun
  blank screen.
- **Offline/connessione persa**: banner persistente con ultimo aggiornamento;
  i dati precedenti restano visibili e marcati come non aggiornati.
- **Permesso negato**: dice chi/cosa lo richiede, quale scope manca, come
  chiedere; non un generico "errore".
- **Approvazione**: comando/diff esatto in primo piano, rischio, scadenza,
  effetto; "Rifiuta" non è nascosto.
- **Distruttivo**: conferma esplicita, mai default su Invio, niente "non
  mostrare più".

**Stato reale oggi:** non esistono chiamate di rete, quindi non esistono stati
di loading, errore, offline o permesso negato. L'unico stato vuoto è `Nessun
risultato.` nella palette; `Avvia attività` è disabilitato senza obiettivo;
`Invia` è disabilitato senza testo. La card `Da approvare` ha sempre una
richiesta demo e passa a decisione locale. Gli stati vuoti/errore vanno scritti
prima di collegare il backend.

### 4.4 Interazione e tastiera

- `Ctrl/Cmd+K` apre la palette (non mentre il drawer è aperto); `Esc` chiude
  prima la palette, poi il drawer; frecce + Invio selezionano. Nel drawer:
  focus trap, Arrow keys nel radiogroup dell'autonomia, `Esc`/X/`Annulla`
  chiudono e ripristinano il focus; anche il clic sul backdrop chiude.
- Focus sempre visibile (2px `--violet-300`, offset 2px).
- I controlli disabilitati: `Avvia attività` spiega con `title` e
  `aria-describedby` la nota di anteprima; `Invia` è disabilitato senza testo ma
  non ha un messaggio esplicito; `Passaggi massimi` e `Revisione del piano`
  sono disabilitati quando `Pianificazione automatica` è off.
- La palette mostra **solo comandi reali** (5). Non esistono voci "Pianificato"
  né toast per sezioni non disponibili.
- Non ci sono menu slash nel composer, né scorciatoie `g`+lettera o `/` per il
  focus.
- Non ci sono schermate né azioni "pianificate" da cliccare.

## 5. Accessibilità

- Target: **WCAG 2.2 AA** per i flussi principali.
- Contrasto: corpo ≥4,5:1; testi grandi ≥3:1; UI ≥3:1. Valori calcolati sui
  token: `--faint #9a8e7d` 5,55:1 su `--surface` e 5,21:1 su
  `--surface-raised`; `--muted #a99d8c` 6,69:1 su `--surface`;
  `--control-border #7c705e` 3,68:1 su `--surface` e 3,98:1 su `--bg-deep`.
  Non è stato eseguito un audit axe completo.
- Semantica: `<aside aria-label="Navigazione principale">`, `<nav
  aria-label="Sezioni">`, `<main id="main-content">`, `<section
  aria-labelledby>`, `role="dialog"` con `aria-modal`, `role="status"` per
  runtime e toast, `aria-live` per il periodo Usage, `role="progressbar"` con
  valori nei Dettagli, `role="img"` con descrizione per il grafico, tabella con
  `caption.sr-only` e `th scope`, filtri periodo con `role="group"` e
  `aria-pressed`.
- Tastiera: skip link primo nel DOM; tutti i controlli raggiungibili; ordine DOM
  sensato; focus trap nel drawer; palette intrappolata sull'input; `Esc`
  chiude; il focus va su `main` dopo la navigazione. Lo skip link fallisce
  fuori dalla Home (§9).
- Non solo colore: ogni stato ha testo o forma; i pallini di stato hanno
  l'etichetta accanto; la selezione del range Usage ha sfondo, anello inset e
  `aria-pressed`; il grafico ha una descrizione testuale.
- Font scalabile: layout a colonne che non si rompe a 320px; nessun overflow
  orizzontale misurato da 320 a 1600px sulle quattro viste. Lo zoom testo 200%
  non è stato verificato.
- Movimento ridotto: rispettato via CSS media query (`prefers-reduced-motion`).
- Touch (Android): target ≥48dp; composer raggiungibile dal pollice; sheet
  anziché drawer laterale; nessun hover come unico affordance. Vale per le
  schermate Android non ancora realizzate (§7.3).
- Lingua: italiano primario, inglese secondario; testi e date localizzabili.
  Oggi le stringhe sono italiane e hardcoded nei componenti: non c'è un
  framework i18n.

## 6. Adattamento multipiattaforma

Sul desktop oggi esiste solo il frontend React/Vite; guscio Tauri e app Android
sono in fasi diverse (Android ha lo scheletro onboarding, senza rete).

| Piattaforma | Adattamenti |
|---|---|
| Fedora/Linux | Finestra Tauri, tema scuro; tray; font di sistema come fallback; scorciatoie Ctrl; dialoghi file nativi; integrazione con tema/DPI; attenzione a WebKitGTK (test di resa) — da realizzare |
| Windows | Menu/finestra nativi, scorciatoie Ctrl, notifiche solo da app installata, scaling 125–150%, font ClearType, Taskbar/tray; MSI/NSIS — da realizzare |
| macOS | Aspetto nativo, menu applicazione, scorciatoie Cmd, Vibrancy solo se non compromette il contrasto; notifiche firmate; DMG — da realizzare |
| Android | Compose + Material 3; palette e tipografia condivise; bottom navigation, composer fisso, sheet per approvazioni; notifiche push; niente sidebar desktop. Oggi c'è solo lo scheletro onboarding (senza rete) |
| Futuri desktop | Stessa shell React; adattatori per titlebar/menu e convenzioni; nessuna logica di prodotto nel guscio OS |

Il design system vive in token e componenti riutilizzabili; le differenze di
piattaforma sono larghezza, input, convenzioni e integrazione, non una diversa
identità.

## 7. Inventario schermate

| # | Schermata | Rotta | Contenuto reale | Stato |
|---|---|---|---|---|
| 1 | **Home** | `#/` | Inbox: `Da approvare` (una richiesta di esempio con Approva/Rifiuta) + `In corso` (3 attività, righe non interattive); saluto, data, `Nuova attività`, nota `Dati di esempio`; niente topbar | **Anteprima implementata** (fixture, §7.0) |
| 2 | **Conversazioni** | `#/conversations/usage-client` | Thread a due zone con `Dettagli` solo su richiesta; select Conversazione e Modello; composer, Pausa/Riprendi; niente cronologia fissa né slash menu | **Anteprima implementata** (fixture, §7.5) |
| 3 | **Provider e chiavi** | `#/providers` | 3 card provider in sola lettura con 5 chiavi annidate mascherate, stato, spesa, quota; nessun pulsante né switch | **Anteprima implementata** (fixture, §7.6) |
| 4 | **Impostazioni > Utilizzo** | `#/settings/usage` | Riepilogo unico, grafico monocolore `Token per giorno`, tabella `Token per modello` a 13px, filtro 7/30/90 giorni | **Anteprima implementata** (fixture, §7.4) |
| 5 | Plugin & skill | — | catalogo, installati, permessi, compatibilità, import Claude, log | Da realizzare (nessuna voce in UI) |
| 6 | Agenti & team | — | profili, ruoli, team, budget, mailbox, dipendenze | Da realizzare (nessuna voce in UI) |
| 7 | Workflow & attività | — | libreria workflow, editor YAML/visuale, run, trace, approvazioni | Da realizzare (nessuna voce in UI) |
| 8 | Android | — | onboarding/pairing, chat, attività, approvazioni, impostazioni | Scheletro onboarding (Compose, senza rete); resto da realizzare |

Le chiavi dei provider non sono una schermata separata: vivono annidate nella
card del provider (§7.6). Non esistono altre voci di navigazione o comandi in
palette.

### 7.0 Home (implementata come anteprima)

- **Contenuto**: data odierna in italiano (`Intl.DateTimeFormat`), H1
  `Bentornato.`, sottotitolo `Ecco dove eravamo rimasti.`, icona `Cerca o esegui
  un comando` (apre la palette, `title="Cerca (Ctrl K)"`) e pulsante primario
  `Nuova attività`. Sotto, in quest'ordine: `Da approvare` e `In corso`.
- **Da approvare**: un solo esempio (`Developer · Team Core` chiede di eseguire
  un comando shell; comando `pnpm test --filter auth && pnpm lint`; rischio
  medio). `Approva`/`Rifiuta` cambiano solo lo stato locale: il contenuto
  diventa `Decisione di esempio registrata · nessun comando eseguito.` e parte un
  toast `Decisione registrata solo nell'anteprima. Nessun comando eseguito.`
  La decisione non sopravvive al reload.
- **In corso**: 3 righe (`Revisione sicurezza del provider pool` — In
  esecuzione; `Integrazione client Android` — In pausa; `Audit licenze
  dipendenze` — In coda), ognuna con titolo, contesto e stato. Sono pulsanti:
  aprono Conversazioni (il click naviga a `#/conversations/usage-client`).
- **Onestà**: la Home ha una nota `Dati di esempio` a fondo pagina; a fondo
  pagina c'è la nota unica `Dati di esempio · anteprima locale, nessun server
  collegato.` Non ci sono badge `demo` sparsi.
- **Topbar**: assente in Home (test dedicato).
- **Screenshot**: [01-dashboard-preview.png](screenshots/01-dashboard-preview.png)
  (1600×900, fixture).

### 7.1 Direzione per la conversazione desktop

**Stato attuale in §7.5.** Principi emersi dal de-slop:

- La conversazione è prima di tutto un **thread leggibile**: una colonna fino a
  1100px, corpo 14px, niente cronologia fissa (la scelta del thread sta in un
  select nel toolbar) e niente terzo pannello sempre aperto.
- I dettagli tecnici (budget, piano, contesto, permessi, ciclo automatico) si
  aprono **solo su richiesta** con `Dettagli`, in un pannello di 320px o in un
  drawer sotto 1100px.
- Le azioni sensibili non si risolvono con un "sì" testuale: aprono una scheda
  approvazione con comando esatto, rischio e scadenza (oggi solo la card demo in
  Home).
- Una modalità "solo chat" distinta da un run agentico e il passaggio esplicito
  ad "agente" restano direzione non implementata.
- **Non implementati**: streaming reale, invio verso il runtime, menu slash e
  comandi, selettore modello collegato al provider, allegati, copia dei blocchi
  codice, cronologia persistente.

### 7.2 Direzione per i provider e le chiavi

> **Stato:** la schermata dedicata **Provider e chiavi** è read-only (§7.6). Non
> esiste una tab Provider in Impostazioni. Mancano chiamate/errori reali,
> rotazione, test di connessione, aggiunta/rimozione chiavi e riattivazione
> auditata: nulla di questo è simulato con pulsanti finti.

- Un provider è una **card logica**; le chiavi sono righe annidate, non provider
  duplicati.
- Le chiavi sono mascherate (`sk-ant-…a1b2`) e non esiste un pulsante "mostra"
  per la chiave completa; il valore completo non arriva al client.
- Quando ci sarà il backend: stato e cooldown con causa e reset, spesa e limiti,
  test di connessione vero, chiamate/errori, riattivazione esplicita e auditata.
- La nota `Anteprima · dati di esempio; la gestione reale non è collegata.`
  sparisce solo quando la schermata è collegata al backend reale.

### 7.3 Direzione Android

- Onboarding in 3 passi: server (URL/QR), pairing, verifica connessione con
  diagnostica. Lo scheletro attuale copre i tre passi **senza rete** (nessun
  permesso `INTERNET`/`CAMERA`, nessun pairing reale).
- Home: attività in corso e approvazioni in attesa, composer sempre raggiungibile.
- Chat mobile con bolle leggere, codice scorrevole orizzontalmente, pulsante stop
  prominente durante lo streaming.
- Drawer/sheet "Attività" con stato, agente, tempo, costo; dettaglio con timeline.
- Notifiche: completamento, errore, richiesta di approvazione; deep link alla
  schermata corretta. Le notifiche non espongono comandi o contenuti sensibili
  per default.
- Chroma caldo/scuro coerente ma Material 3: superfici più piatte, tipografia
  system + Newsreader per titoli, target 48dp.

### 7.4 Utilizzo dentro Impostazioni (implementata come anteprima)

- **Collocazione**: la sezione vive **solo** in Impostazioni > Utilizzo, non
  nella Home. La sidebar apre `Impostazioni`; la pagina ha titolo `Impostazioni`,
  sottotitolo `Preferenze e consumi del workspace.`, una sola voce reale
  `Utilizzo` (uno `<span aria-current="page">`, non un pulsante) e la riga non
  interattiva `In arrivo: Generale, Autonomia, Notifiche, Server`. **Non c'è
  una tab Provider** e non ci sono tab pianificate cliccabili o toast.
- **Contenuto**: una riga di riepilogo (`Token totali`, `Richieste`, `Costo
  stimato`, `Cache`), un grafico **monocolore** `Token per giorno` (una barra per
  bucket in `--violet-400`; 7 barre per 7 giorni, 30 barre per 30 giorni, 30
  barre da 3 giorni per 90 giorni) e una sola tabella `Token per modello` a
  13px, 5 modelli. Colonne: `Modello`, `Provider`, `Richieste`, `Input`,
  `Output`, `Cache`, `Costo`. **Non** ci sono KPI card, donut, barre impilate o
  legenda colorata.
- **Filtro periodo**: tre pulsanti con etichette visibili `Ultimi 7 giorni`,
  `Ultimi 30 giorni`, `Ultimi 90 giorni` (default 30 giorni), `aria-pressed`,
  `title` uguale; cambiano riepilogo, grafico, tabella e la riga di contesto
  (`Ultimi 30 giorni · 21 nov – 20 dic 2026`). Non c'è stato in URL: uscendo
  dalla schermata il filtro torna a 30 giorni.
- **Semantica**: `Token totali = input + output`; la cache è mostrata a parte e
  non viene sommata due volte. Il costo è la somma dei `costUsd` della fixture
  mostrata come stima (`$71,85` sui 30 giorni); nessuna chiamata di rete. Il
  contratto previsto è `GET /api/v1/usage/summary`
  ([`docs/api/openapi.yaml`](api/openapi.yaml)).
- **Stato demo**: la sola nota `Dati di esempio · nessun server collegato.`
  accanto al periodo; nessun badge `dati demo`, nessun footer.
- **Fixture**: [`apps/desktop/src/preview/usage.ts`](../apps/desktop/src/preview/usage.ts),
  deterministica, con data finale fissa al 20 dicembre 2026 e moltiplicatori
  `0.24 / 1 / 2.75` per i tre periodi; non effettua chiamate di rete.
- **Accessibilità**: pulsanti periodo con `aria-pressed`, periodo aggiornato in
  `aria-live="polite"`, grafico con `role="img"` e `aria-label` che riporta
  periodo, bucket, massimo e totale, tabella con `caption.sr-only` e
  `th scope`, nessun dato comunicato solo tramite colore.
- **Responsive**: la tabella scorre nel proprio contenitore (`overflow-x:auto`);
  sotto 760px sparisce la colonna Provider, sotto 620px Cache e il riepilogo
  diventa griglia 2×2, sotto 460px Richieste e il testo passa a 12px; nessun
  overflow orizzontale del documento da 320 a 1600px.
- **Screenshot**: [02-settings-usage-preview.png](screenshots/02-settings-usage-preview.png)
  (1600×1200, fixture).

### 7.5 Conversazione (implementata come anteprima)

- **Toolbar**: titolo della conversazione, stato (`In esecuzione`, `In pausa`,
  `Completata`; pallino solo per gli stati attivi/in attesa), select
  `Conversazione` con 3 fixture, select `Modello` con 4 modelli, pulsante
  `Dettagli` con `aria-expanded`. Nessun progetto, modello o badge nel titolo
  della pagina.
- **Layout**: pagina larga fino a 1100px con il thread a **una colonna**; con
  `Dettagli` aperto la griglia diventa `minmax(0,1fr) 320px`; sotto 1100px i
  dettagli sono un drawer fisso a destra con backdrop. **Non** c'è più la
  cronologia a sinistra né un inspector sempre aperto.
- **Thread**: messaggi utente con bordo sinistro e byline `Tu` + orario;
  risposte con byline `mYagent`, nome agente e orario. Il Markdown è gestito
  solo per il codice inline (backtick → `<code>`), non per blocchi interi. Le
  tool call sono `<details>` a riga singola con icona, titolo, meta, stato
  (`Completato`, `In esecuzione`, `In attesa`) e chevron; il contenuto mostra
  comando, passi del piano o output. Nel thread attivo la prima tool card (piano
  di lavoro) è aperta, le altre sono chiuse. Mentre un thread attivo non è in
  pausa compare `mYagent sta scrivendo…` con `role="status"`.
- **Composer**: textarea (`Scrivi un messaggio…`) con Invio per inviare e
  Shift+Invio per andare a capo (composizione IME protetta), pulsante `Invia`
  disabilitato se vuoto, `Pausa`/`Riprendi` solo sui thread attivi o in attesa.
  **Non c'è menu slash**, né hint di tastiera o selettore provider nel composer.
  L'invio non chiama il runtime: mostra inline `Non inviato: l'invio non è
  ancora collegato.` e lascia il testo nel campo.
- **Pausa/Riprendi**: aggiorna solo lo stato locale (il thread in attesa parte
  in pausa), cambia etichetta e fa sparire/ricomparire l'indicatore di
  scrittura; emette un toast `In pausa solo nell'anteprima: nessun processo è
  stato fermato.` / `Ripresa solo nell'anteprima: nessun processo è stato
  riavviato.` I thread completati non hanno il pulsante.
- **Dettagli** (solo su richiesta): si apre con il pulsante omonimo e si chiude
  con X, `Esc` o clic sul backdrop, riportando il focus sul pulsante. Contiene
  `Esecuzione di esempio` + agente, poi `Budget` (token e costo con
  `role="progressbar"`), `Piano`, `Contesto` (finestra usata con progressbar,
  cache attiva), `Permessi` (chip testuali), e un `<details>` `Avanzate` chiuso
  con `Ciclo automatico` (passaggio `x` di `y` · fase), `Compiti`, `Strumenti`,
  `Controllo` e la riga `Controllo del modello · ripianificazioni N`. Non ci
  sono run id, `Eventi`, `Loop annidati`, `Verifier` o `model_self_review`.
- **Cambio thread**: il select azzera input, pausa, modello e notice, e carica
  la fixture scelta; l'hash resta `#/conversations/usage-client` (la selezione
  non è nell'URL). Il select modello cambia solo il valore mostrato.
- **Onestà**: nessun badge `demo` nella vista; unicamente il notice di invio e i
  toast di Pausa/Riprendi. Fixture in
  [`apps/desktop/src/preview/conversations.ts`](../apps/desktop/src/preview/conversations.ts):
  3 conversazioni (`usage-client` attiva, `license-audit` completata,
  `provider-pool` in pausa), 4 modelli, piano, tool call, budget, contesto,
  permessi e loop sintetici.
- **Screenshot**: [03-conversation-preview.png](screenshots/03-conversation-preview.png)
  (1600×1000, fixture).

### 7.6 Provider e chiavi (implementata come anteprima)

- **Collocazione**: rotta `#/providers`, voce sidebar `Provider e chiavi` (nessun
  gruppo), attiva con `aria-current="page"`; breadcrumb topbar
  `Provider e chiavi`; titolo pagina `mYagent · Provider e chiavi`. La palette la elenca tra
  i 5 comandi reali (`Apri`). **Non** c'è una tab Provider in Impostazioni.
- **Layout**: 3 card logiche in **una colonna** (`.provider-grid` a
  `minmax(0,1fr)`): Anthropic, OpenAI, Ollama locale. Ogni `article` (con
  `aria-labelledby`) mostra nome, stato (`Operativo` / `Parzialmente
  operativo`), riga specifiche con adapter ed endpoint in mono e strategia
  (`priorità`, `peso`, `a rotazione`), eventuale nota di stato, spesa o nota
  locale, `Chiavi · N` con righe annidate e nota quota in chiusura.
- **Chiavi (5 in tutto)**: ogni riga ha nome, chiave mascherata
  (`sk-ant-…a1b2`, `sk-proj-…d8e2`, `ollama-…4f7a`), `priorità N · peso N`,
  spesa (`33,60 $ / 35,00 $` oppure `nessun tetto di spesa`), `usata … fa` e,
  solo se non operativa, lo stato con pallino e causa: `In pausa · 429, riprova
  tra 4 min` (Anthropic, Riserva) e `In quarantena · 401 ripetuti, da ruotare`
  (OpenAI, Batch). Le chiavi sane non mostrano stato.
  - **Anthropic** (`anthropic-messages`, `https://api.anthropic.com/v1`,
    strategia priorità): `Parzialmente operativo`, nota `1 chiave in pausa:
    riprova tra 4 min.`, budget `dicembre 2026` `38,60 $ / 45,00 $`; 2 chiavi
    (Principale sana, Riserva in pausa).
  - **OpenAI** (`openai-responses`, `https://api.openai.com/v1`, strategia
    peso): `Parzialmente operativo`, nota `1 chiave in quarantena: il traffico
    usa la principale.`, budget `25,40 $ / 40,00 $`; 2 chiavi (Principale sana,
    Batch in quarantena).
  - **Ollama locale** (`ollama-chat`, `http://127.0.0.1:11434`, strategia a
    rotazione): `Operativo`, `Nessun costo API: l'inferenza resta su questa
    macchina.`, 1 chiave (`Accesso locale`, sana, `nessun tetto di spesa`).
- **Quote**: nota per card. Anthropic «Quota del gruppo anthropic-org: 40
  richieste al minuto condivise tra le 2 chiavi; aggiungerne non aumenta la
  quota.»; OpenAI «Quota del gruppo team-core: 120 richieste al minuto; le
  chiavi si dividono lo stesso tetto.»; Ollama «Nessun limite di richieste:
  l'inferenza resta su questa macchina.» Non c'è più DeepSeek tra i provider
  demo.
- **Sola lettura**: nessun pulsante, nessuno switch, nessun `role="switch"`, 0
  controlli interattivi nelle card. Non esistono più `Test connessione`,
  `Aggiungi chiave` né abilita/disabilita. La schermata non emette toast
  (`onNotice` è accettato ma non usato).
- **Stato demo**: dati sintetici e una sola nota `Anteprima · dati di esempio;
  la gestione reale non è collegata.`; nessun banner con elenco, nessun badge
  `dati demo`. Fixture in
  [`apps/desktop/src/preview/providers.ts`](../apps/desktop/src/preview/providers.ts);
  nessuna chiamata di rete.
- **Accessibilità**: card come `article` con `aria-labelledby`, liste chiavi con
  `aria-labelledby`, stato sempre testo + pallino `aria-hidden`, chiavi sempre
  mascherate, nessuna barra progress (la spesa è testo), nessuna azione da
  tastiera oltre la navigazione.
- **Responsive**: una colonna a ogni larghezza; sotto 760px card e righe chiave
  vanno a capo (lo stato della chiave perde `margin-left:auto`); nessun overflow
  orizzontale da 320 a 1600px.
- **Screenshot**: [04-providers-preview.png](screenshots/04-providers-preview.png)
  (1600×1118: lo script parte da 1600×1000 e allunga il viewport all'altezza
  reale del contenuto).

## 8. Verifica e iterazione

- Le quattro schermate sono compilate con Vite e servite in anteprima; gli
  screenshot sono PNG dell'app reale, non mockup. Lo script
  [`apps/desktop/scripts/screenshot.mjs`](../apps/desktop/scripts/screenshot.mjs)
  controlla errori di console e overflow e salva i quattro PNG.
- **Pulizia CSS (21 dicembre 2026)**: rimosse 191 regole morte (~1.154 righe,
  classi non referenziate 140→0, 0 keyframe orfani) con 0 differenze di computed
  style su 24 stati × 3 larghezze; sorgente 5.632→4.268 righe, CSS build
  78,8→60,6 KB. Guardia `pnpm audit:css` in CI. Restano regole legacy di
  `app.css` sovrascritte da `calm.css` (consolidamento futuro).
- **Verifiche del 21 dicembre 2026 sul commit `8f8d391`** (preview
  `http://127.0.0.1:4173`):
  - `pnpm test`: **22 test Vitest** in
    [`apps/desktop/src/test/App.test.tsx`](../apps/desktop/src/test/App.test.tsx),
    tutti verdi; `pnpm typecheck` senza errori.
  - Playwright/Chromium: **0 overflow orizzontale** sulle 4 rotte a 320, 375,
    600, 760, 980, 1280 e 1600px; **0 gradienti** e **0 maiuscoletto** nei
    computed style delle 4 viste a 1600px; testi sotto i 12px solo la versione
    in sidebar (11px) a riposo, più contatore del drawer e `Esc` della palette
    (11px) quando aperti.
  - Home: nessuna topbar; 2 heading (`Da approvare`, `In corso`); 3 righe
    non cliccabili; nota `Dati di esempio`; skip link primo nel DOM e focus su
    `main` (senza cambiare vista).
  - Palette: esattamente 5 opzioni (`Nuova attività`, Home, Conversazioni,
    Provider e chiavi, Impostazioni), nessun `Pianificato`.
  - Impostazioni: una sola voce `Utilizzo` e `In arrivo` non interattivo;
    nessun pulsante `Provider` o `Generale`; range `Ultimi 7/30/90 giorni`;
    5 righe in tabella a 13px; 0 KPI card e 0 donut.
  - Provider: 3 `article`, 2 heading `Chiavi · 2` + 1 `Chiavi · 1`, 5 chiavi
    mascherate, 0 pulsanti e 0 switch, nota read-only presente.
  - Conversazione: `Dettagli` chiuso all'apertura; nessuna cronologia, nessun
    menu slash, nessun `Loop annidati`/`model_self_review`; `Dettagli` apre
    320px e contiene Budget/Piano/Contesto/Permessi/Avanzate.
- **Non verificato**: audit axe o screen reader reali, zoom testo 200%,
  forced-colors; i controlli Playwright non sono ancora una suite CI versionata
  e non c'è visual regression. I contrasti sono calcolati sui token.
- Le fixture sono separate in
  [`apps/desktop/src/preview/dashboard.ts`](../apps/desktop/src/preview/dashboard.ts),
  [`usage.ts`](../apps/desktop/src/preview/usage.ts),
  [`conversations.ts`](../apps/desktop/src/preview/conversations.ts) e
  [`providers.ts`](../apps/desktop/src/preview/providers.ts). Non contengono
  chiamate di rete.
- Le schermate non ancora realizzate **non** sono dichiarate nella UI con voci
  o toast: non hanno voce in sidebar e non compaiono in palette. Il prossimo
  lavoro è collegare ciò che esiste (API, Provider e chiavi all'admin listener
  locale F-04, guscio Tauri) e poi aggiungere le schermate una alla volta con
  screenshot e criteri di accettazione.

## 9. Cosa non è ancora coperto

- Non esiste ancora un'app Tauri compilata: la UI è un frontend Vite reale. Il
  guscio nativo resta da collegare; l'ambiente di sviluppo Fedora richiede
  `webkit2gtk4.1-devel` per compilarlo.
- I temi chiari non sono previsti in v1; il tema scuro è il default e unico.
- Le schermate non sono collegate al backend: Home, Utilizzo, Conversazioni e
  Provider e chiavi usano fixture locali. Il composer non invia messaggi, il
  selettore modello non cambia il provider reale, Pausa/Riprendi non tocca un
  run, `Approva`/`Rifiuta` non esegue comandi. Le azioni non collegate lo
  dichiarano inline o con toast; non ci sono più azioni Provider da simulare.
- Di Impostazioni è implementata solo la sezione **Utilizzo**; le altre
  (`Generale`, `Autonomia`, `Notifiche`, `Server`) sono una riga `In arrivo`
  non interattiva. **Non c'è una tab Provider**: Provider e chiavi è una
  schermata top-level. Anche i dati Utilizzo sono dimostrativi e il filtro
  periodo non interroga un backend.
- Provider e chiavi non mostra chiamate/errori reali né rotazione,
  riattivazione o fingerprint reali; non ci sono azioni di scrittura. Il
  prossimo passo è l'admin listener locale (F-04): CRUD reale di provider e
  chiavi, test di connessione vero, errori e chiamate, riattivazione esplicita
  e auditata; le chiavi restano nel backend e arrivano mascherate.
- **Difetti noti**: il link `Vai al contenuto` da una vista diversa dalla Home
  cambia l'hash in `#main-content` e `viewFromHash` riporta alla Home (il focus
  va comunque su `main`). La selezione del thread, la bozza del composer, il
  modello, la pausa e il filtro Utilizzo sono stato locale non persistito:
  cambiando vista o ricaricando tornano ai valori iniziali. Lo stato di
  `Approva`/`Rifiuta` e la bozza del drawer vivono solo in memoria.
- Il CSS contiene ancora regole legacy non raggiunte (stili di componenti
  eliminati in `app.css`); la pulizia è rimandata.
- Il logo è provvisorio; nessuna registrazione o claim di marchio.
