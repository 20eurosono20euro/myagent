# Design system e direzione visiva — «strumento, non vetrina»

> **Stato (21 dicembre 2026, working tree su `2b484a9`):** terza ondata UI, dopo le critiche indipendenti [ui-round2-critique.md](research/ui-round2-critique.md) e [ui-round2-ux.md](research/ui-round2-ux.md). Quattro schermate React/Vite — **Home** (`#/`, `StartView` «Nuova conversazione»), **Conversazioni**, **Provider e chiavi**, **Impostazioni > Utilizzo** — alimentate da fixture in [`apps/desktop/src/preview/`](../apps/desktop/src/preview/) e **non collegate al backend**. Nessuna azione finge un risultato: i dati di esempio sono dichiarati dove stanno i dati, l'invio non collegato lo dice dopo il submit. Screenshot reali (21/12): [Home](screenshots/01-dashboard-preview.png) 1600×900, [Utilizzo](screenshots/02-settings-usage-preview.png) 1600×1200, [Conversazione](screenshots/03-conversation-preview.png) 1600×1000, [Provider e chiavi](screenshots/04-providers-preview.png) 1600×1000.
>
> **Audit storici:** `ui-slop-audit`, `ui-copy-audit`, `ui-ia-audit`, `ui-interaction-audit`, `ui-deadcode-audit`, `ui-a11y-audit`, `ui-a11y-postfix` e `ui-final-audit` (in [`research/`](research/README.md)) descrivono la UI **precedente** (dashboard «Bentornato.», drawer, Dettagli, 22 test): non sono più lo stato corrente. Le due critiche round 2 hanno letto il WIP e fondano questa ondata.

## 1. Personalità: strumento, non vetrina

mYagent deve sembrare un **posto di lavoro tranquillo**, non una dashboard da startup né una vetrina. Parole chiave: *sobrio, concreto, onesto, diretto*.

- **Il lavoro al centro**: la Home non è un inbox né una dashboard, è una conversazione nuova con il composer in linea. Niente saluto, data, metriche, approvazioni o run in scena finché non esistono nel backend.
- **Una stanza di chat, poi documenti**: conversazione a colonna singola con thread e composer; Provider e chiavi e Impostazioni > Utilizzo sono documenti (titolo, righe, tabella), non card né cruscotti.
- **Inter ovunque**, JetBrains Mono solo per codice, percorsi, chiavi, comandi e `kbd`; titoli come frasi, nessun maiuscoletto decorativo. **Superfici piatte** carbone caldo, lilla spento solo per focus/selezione, primario crema/inverso, niente gradienti/glow/ombre decorative.
- **Onestà nel punto del dato**: «Conversazioni di esempio» in sidebar, stato «Non collegato», note «Valori/Dati di esempio» accanto ai numeri, feedback solo dopo l'invio; niente badge `demo` sparsi. Una sola azione primaria per vista.

## 2. Logo e identità sostituibile

- Il wordmark è **testo**: `mYagent` in Inter (15px, 600) reso da `Sidebar` con `brand.wordmark`; non esistono più `BrandMark` né un `<img>` in sidebar.
- [`brand.ts`](../apps/desktop/src/config/brand.ts) è l'unico punto per `wordmark` e `previewStatus` (`Non collegato`); titolo, description e theme-color stanno in [`index.html`](../apps/desktop/index.html).
- Asset: [`mark.svg`](../apps/desktop/public/brand/mark.svg) e [`favicon.svg`](../apps/desktop/public/brand/favicon.svg) restano in `public/brand/` per branding/favicon. Il segno non è montato nella UI; il favicon sì.
- **Sostituibilità**: `brand.ts`, `index.html`, `public/brand/`; nessun componente importa asset hardcoded. Logo provvisorio e non registrato; niente marchi di terzi come icone del prodotto.

## 3. Token di design

Sorgente: [`apps/desktop/src/styles/tokens.css`](../apps/desktop/src/styles/tokens.css).

### 3.1 Colore

| Token | Valore | Uso |
|---|---|---|
| `--bg` / `--bg-deep` | `#131211` / `#100f0e` | Fondo app / sidebar, composer chat, campi, switch |
| `--surface` / `--surface-raised` | `#1a1815` / `#201d19` | Textarea Home, opzioni / palette |
| `--surface-soft` | `rgba(241,236,228,.045)` | Hover, link attivi, feedback inline, codice inline |
| `--panel-top` / `--panel-bottom` | `#1a1815` | Definiti (pannelli piatti), non usati nelle viste attuali |
| `--text` / `--text-2` | `#f1ece4` / `#d2c9bb` | Testo primario (e fondo di `Invia`) / secondario, risposte |
| `--muted` / `--faint` | `#a29a8d` / `#938b7f` | Metadati, etichette / terziario, placeholder, `kbd` |
| `--violet-200` … `--violet-700` | `#ddd3e4` … `#52465b` | Scala lilla spenta (in uso 200–600; 700 definito) |
| `--violet-300` / `--violet-400` / `--violet-500` / `--violet-600` | `#c3b3ce` / `#a793b6` / `#8b7899` / `#6d5d79` | Focus / bordo controlli / bordo switch / fondo switch |
| `--mint` / `--amber` / `--blue` / `--rose` | `#9db595` / `#cfae7c` / `#9aafba` / `#c39c9e` | Operativo / attenzione, tool non riuscito / dato / quarantena |
| `--mint-soft` / `--amber-soft` / `--blue-soft` | `rgba(…,.12)` dei rispettivi | Definiti per gli stati, non usati nelle viste attuali |
| `--border` / `--border-strong` / `--border-subtle` | `rgba(241,236,228,.11)` / `.2` / `.07` | Bordi normali / hover / divisori |
| `--control-border` | `#7d7364` | Bordi dei controlli interattivi (textarea, select, switch, segmenti) |

Raggi: `--radius-sm 6px`, `--radius-md 10px`, `--radius-lg 14px`, `--radius-xl 16px`; bottoni 8px. Ombre: `--shadow-panel: none`, `--shadow-violet: none`; `--shadow-popover: 0 12px 32px rgba(0,0,0,.35)` solo per la palette.

**Regole**

- **Lilla solo per focus e selezione**: anello 2px `--violet-300` offset 2px; switch acceso `--violet-600`; underline della ricerca palette. **Primario crema**: `.button--primary` (`Avvia`) fondo `#e9dfcd` testo `#17150f`; `Invia` fondo `--text` `#f1ece4`, testo `--bg-deep`, hover `#fff`. Grandi aree sature vietate.
- **Nessun gradiente o glow**: sulle 4 viste a 320/768/1440px gli elementi con `background-image` a gradiente sono **0** (Playwright, 21/12); le uniche ombre sono la popover della palette e gli anelli inset.
- **Lo stato non è mai solo colore**: pallini Provider con etichetta (`Operativo`, `Parzialmente operativo`, `In pausa`, `In quarantena`); tool call con testo `Completato` / `Non riuscito` e icona.
- **Contrasto** calcolato sui token (non da axe): `--text` 15,91:1 su `--bg`; `--muted` 6,36:1 su `--surface` e 6,72:1 su `--bg`; `--faint` 5,26:1 su `--surface` e 4,99:1 su `--surface-raised`; `--control-border` 3,80:1 su `--surface` e 4,11:1 su `--bg-deep`.

### 3.2 Tipografia

| Ruolo | Font | Pesi | Note |
|---|---|---|---|
| Titoli | Inter Variable (`--font-display`) | 600 | H1 pagine `clamp(22px, 2vw, 26px)`; Home 24px (22px ≤760px); conversazione 21px (20px ≤480px); h2 Provider/Utilizzo 16px |
| Testo/UI | Inter Variable (`--font-body`) | 400/500/600 | Base 14px; corpo chat 15px; controlli 13px; etichette 12,5–13px; metadati 12px; tabelle 13px (12px ≤460px) |
| Codice/ID/importi | JetBrains Mono Variable (`--font-mono`) | 400/500 | Comandi, output, percorsi, endpoint, chiavi mascherate, `kbd` |

- `--font-display` e `--font-body` sono **lo stesso stack Inter**. **Newsreader è rimosso** da [`apps/desktop/package.json`](../apps/desktop/package.json): restano solo `@fontsource-variable/inter` e `@fontsource-variable/jetbrains-mono`.
- **Pavimento tipografico: 12px**; il controllo Playwright a 320/768/1440px sulle 4 rotte segnala **0 elementi visibili sotto i 12px**. Nessun `text-transform: uppercase` nei CSS (solo `none` in due override); tracking `-0.02em`/`-0.01em` sui titoli.
- Font SIL OFL inclusi nel bundle via `@fontsource-variable` (nessuna CDN a runtime), con i subset latin/latin-ext/greco/cirillico/vietnamita.

### 3.3 Spaziatura, forma, profondità

- Base 4px. Workspace `max-width: 1240px`, padding `28px 32px 32px` (`24px 24px 28px` ≤980px, `18px 16px 22px` ≤760px). Sidebar **208px**, nessuna topbar globale. Larghezze: Home 720px, conversazione 760px, Impostazioni 900px, Provider 980px.
- Conversazione: `.chat-view` alto `calc(100dvh - 60px)` (`-52px` ≤980px, `-89px` ≤760px = 40px padding + 49px barra mobile), thread che scorre, composer ancorato in fondo alla colonna.
- Bordi 1px con alpha basso, `--control-border` per i controlli, campi 8–10px. **Nessuna ombra sui pannelli**, nessun blur, nessuna texture o griglia di sfondo. Overlay palette `rgba(8,7,6,.62)`, pannello `min(540px, 100%)`, raggio 14px, `12vh` dall'alto.

### 3.4 Movimento

- Durate 120–220ms, easing `cubic-bezier(0.22, 1, 0.36, 1)`; overlay palette con `overlay-in` (140ms). Solo feedback: hover, focus, `<details>` (chevron ruotato), switch, palette. Niente spinner di scrittura, pulsazioni, orbite o lift.
- `prefers-reduced-motion: reduce` azzera i token di movimento e riduce animazioni/transizioni a 0,01ms.

### 3.5 Iconografia

- Lucide (ISC), tratto 1,75–1,9, 12–16px (12px footer palette, 14–15px sidebar/tool call, 16px palette). `aria-hidden` se il testo accanto basta; icone per azione o significato, non decorazione. Nessuna emoji, nessun avatar: `Tu` / `mYagent` sono testo.

## 4. Struttura e componenti

### 4.1 Shell desktop

- **Sidebar 208px** (`sticky`, `100dvh`, fondo `--bg-deep`, bordo destro subtle): brand testuale `mYagent`; `<nav aria-label="Conversazioni">` con link `Nuova conversazione` (`#/`, `.button--ghost`, `aria-current="page"` in Home) e gruppo **«Conversazioni di esempio»** con i 3 thread (link reali `#/conversations/<id>`, attivo solo nella vista Conversazioni con id corrispondente); in fondo pulsante `Cerca` + `kbd` `Ctrl K` (`aria-label="Cerca o esegui un comando"`, `aria-keyshortcuts`), `<nav aria-label="Sezioni">` con `Provider e chiavi` (`#/providers`) e `Impostazioni` (`#/settings/usage`), stato `role="status"` **`Non collegato`** (`brand.previewStatus`).
- **Mobile ≤760px**: `.app-shell` a blocco; sidebar = **barra orizzontale sticky di 49px** (`overflow-x: auto`) con brand, `Nuova conversazione` e icone delle sezioni (etichette visibili solo tra 520 e 760px); gruppo «Conversazioni di esempio», trigger `Cerca`, spacer e stato nascosti. Nessun drawer/hamburger: la palette resta su `Ctrl K`.
- **Nessuna topbar globale**: le viste secondarie hanno un `<header>` interno (`.page-head`, `.providers-head`, `.chat-head`). **Skip link** `Vai al contenuto` primo nel DOM: `preventDefault`, focus su `<main id="main-content" tabIndex={-1}>` senza cambiare vista. La navigazione scrive l'hash, aggiorna `document.title` e porta il focus su `main` (`requestAnimationFrame`). Con la palette aperta `.app-shell` è `inert`.
- **Rotte**: `#/` Home; `#/conversations/<id>` Conversazioni; `#/providers` Provider e chiavi; `#/settings/usage` Impostazioni > Utilizzo. `#/conversations` senza id valido o con id sconosciuto ricade sulla prima conversazione (in `App` e `ConversationView`); ogni altro hash apre la Home.
- **Palette (Ctrl/Cmd+K)**: **4 comandi reali** — `Nuova conversazione` (`#/`), `Conversazioni` (`#/conversations/usage-client`), `Provider e chiavi`, `Impostazioni`; nessun «Pianificato».
- **Non ci sono** drawer, toast, pannelli di approvazione o run, azioni finte. **Eliminati in questa ondata**: `ApprovalsCard`, `ActiveRuns`, `NewTaskDrawer`, `Topbar`, `Toast`, `BrandMark`, `src/preview/dashboard.ts`; fixture ridotte: conversazioni `{id,title,messages,toolCalls}`, 3 provider/5 chiavi, utilizzo solo modelli + totali.

### 4.2 Componenti chiave

| Componente | Ruolo e note |
|---|---|
| `App` | Routing hash, titolo documento, palette, `inert` sulla shell, skip link, focus su `main`, ripristino focus all'opener |
| `Sidebar` | Brand, `Nuova conversazione`, 3 conversazioni di esempio, `Cerca`+`Ctrl K`, sezioni, stato `Non collegato`; link con `aria-current`; click con modificatori non intercettato |
| `StartView` | Home = «Nuova conversazione»: composer inline, lede, `Opzioni avanzate` chiuse, `Avvia`, nota di non collegamento, feedback inline (§7.0) |
| `ConversationView` | Chat a colonna singola: titolo, select `Conversazione`, thread con tool call `<details>`, composer ancorato; nessun Dettagli/Budget/Pausa (§7.5) |
| `CommandPalette` | Dialog modale con combobox+listbox, filtro su label/hint, frecce con wrap, Invio, Esc, Tab sull'input, vuoto `Nessun risultato.`, focus ripristinato |
| `ProviderView` | Documento read-only: 3 provider, 5 chiavi, stato parola+pallino, priorità/peso, spesa; nessun pulsante/switch (§7.6) |
| `SettingsView` + `UsageSection` | `Impostazioni` > `Utilizzo e costi`: periodo 7/30/90 giorni, sintesi, tabella per modello, nota di esempio; nessuna tab o voce finta (§7.4) |
| Primitive CSS | `.button`, `.switch`, `.option-row`, `.autonomy-segments`, `.sr-only`, `.skip-link`, `.overlay`, `.palette`, `.chat-*`, `.provider-*`, `.usage-*`; nessun file di componente separato |

### 4.3 Stati e comportamento

Direzione (non tutti implementati): **loading** con skeleton della forma del contenuto; **empty** che spiega cosa manca; **error** con causa, cosa è conservato e azione; **offline** con dato precedente e ora; **permesso negato** con scope mancante; **approvazione** con comando/diff esatto, rischio e scadenza; **distruttivo** con conferma esplicita.

**Stato reale oggi:** nessuna chiamata di rete, quindi nessun loading/errore/offline/permesso negato; l'unico vuoto è `Nessun risultato.` nella palette. `Avvia` disabilitato senza testo (`title` + hint `sr-only`), `Invia` disabilitato senza testo (hint `sr-only`). La Home non mostra dati; i 3 thread sono in sidebar sotto «Conversazioni di esempio». **Niente UI di approvazione o run** finché non c'è il backend.

### 4.4 Interazione e tastiera

- `Ctrl/Cmd+K` apre la palette, `Esc` chiude, frecce su/giù con wrap e Invio selezionano; focus all'opener, `inert` sulla shell, click sul backdrop chiude.
- Home: `Invio` invia (IME protetto), `Shift+Invio` va a capo; le `Opzioni avanzate` chiuse non montano contenuto nel DOM; select `Modalità di permesso` (default `workspace-write` = Scrittura nel progetto; descrizione della scelta sotto); con `Pianificazione automatica` spenta, `Passaggi massimi` e `Revisione del piano` si disabilitano e la revisione torna off.
- Conversazione: `Invio` invia, `Shift+Invio` va a capo; select che aggiorna l'hash e azzera bozza/avviso; nessun menu slash (`/` non apre nulla). Provider: nessun controllo oltre la navigazione. Utilizzo: 3 pulsanti con `aria-pressed`, periodo in `aria-live`, filtro locale che torna a 30 giorni uscendo.
- Focus visibile 2px `--violet-300` offset 2px (`a11y.css`).

## 5. Accessibilità

- **Target** WCAG 2.2 AA; contrasti calcolati sui token (§3.1). **Non** eseguiti audit axe né test con screen reader.
- **Semantica**: `<aside aria-label="Navigazione principale">`, `<nav aria-label="Conversazioni">` / `Sezioni`, `<main id="main-content" tabIndex={-1}>`, `<section aria-labelledby>`, `role="dialog"` con `aria-modal` e `aria-label`, combobox/listbox con `aria-activedescendant` e `aria-expanded`, `role="status"` per stato sidebar, feedback Home, avviso conversazione e palette vuota, `aria-live="polite"` per il periodo Utilizzo, `<details>/<summary>` per le tool call con `aria-label` «titolo: stato», tabella con `caption.sr-only` e `th scope`, periodo `aria-pressed`, `aria-current="page"`.
- **Tastiera/focus**: skip link primo nel DOM e senza cambio hash; focus su `main` dopo la navigazione; palette intrappolata sull'input con Tab, `Esc` chiude, focus ripristinato. Label esplicite o `sr-only` (`Cosa deve fare mYagent`, `Scrivi un messaggio`, `Conversazione`).
- **Non solo colore**: stati con testo/forma; pallini con etichetta; tool call con stato testuale; filtro periodo con `aria-pressed` e peso/sottolineatura.
- **Layout**: 0 overflow orizzontale sulle 4 rotte a 320/768/1440px (Playwright, 21/12); la tabella Utilizzo scorre nel contenitore e nasconde `Cache` ≤620px e `Richieste` ≤460px; chiavi Provider vanno a capo ≤800px. Zoom testo 200% non verificato.
- `prefers-reduced-motion` rispettato. Italiano hardcoded, nessun framework i18n.
- **Difetti noti**: il select del thread duplica la sidebar su desktop; bozza e opzioni Home non sopravvivono al cambio vista; ≤760px gruppo conversazioni, `Cerca` e stato sono nascosti.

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

| # | Schermata | Rotta | Contenuto reale | Stato |
|---|---|---|---|---|
| 1 | **Home** | `#/` | `StartView`: composer inline «Nuova conversazione», `Opzioni avanzate` chiuse, `Avvia`, nota di non collegamento | Anteprima (fixture, §7.0) |
| 2 | **Conversazioni** | `#/conversations/<id>` | Chat a colonna singola: select thread, messaggi, tool call `<details>`, composer; nessun pannello | Anteprima (fixture, §7.5) |
| 3 | **Provider e chiavi** | `#/providers` | Lista read-only: 3 provider, 5 chiavi con stato, priorità/peso, spesa | Anteprima (fixture, §7.6) |
| 4 | **Impostazioni > Utilizzo** | `#/settings/usage` | Documento: sintesi, filtro 7/30/90 giorni, tabella per modello, nota | Anteprima (fixture, §7.4) |
| 5 | Plugin & skill, Agenti & team, Workflow | — | catalogo, team, run, approvazioni | Da realizzare (nessuna voce in UI) |
| 6 | Android | — | onboarding/pairing, chat, attività, approvazioni, impostazioni | Onboarding + layer Ktor; resto da realizzare |

Le chiavi restano annidate nel provider; non esistono altre voci di navigazione o comandi in palette.

### 7.0 Home = nuova conversazione

- h1 `Nuova conversazione`; lede `Lavora su file e comandi, con approvazioni e limiti decisi da te.`; textarea con label `sr-only` «Cosa deve fare mYagent», placeholder `Scrivi cosa deve fare mYagent…`, `maxLength` 4000; `Opzioni avanzate` (`<details>` **chiuso**); nota `L'invio non è ancora collegato al server.`; `Avvia` (disabilitato senza testo).
- **Opzioni avanzate** (solo se aperte): `Pianificazione automatica` (switch, default on), `Passaggi massimi` (1 · esegui e verifica / 2 · rivedi il piano una volta / 3 · rivedi il piano due volte, default 2), `Revisione del piano` (switch, default off), `Modalità di permesso` (select: `Sola lettura`, `Scrittura nel progetto` default, `Accesso completo`, `Revisione automatica`; descrizione della voce scelta sotto; solo anteprima, il valore non viene inviato al backend).
- **Invio**: `Avvia` o Invio mostrano il feedback inline `role="status"` **`Non inviato: l'invio non è ancora collegato.`** e lasciano il testo nel campo; nessuna navigazione, drawer o toast. Nessun dato fittizio in Home: i thread di esempio sono solo in sidebar.
- Screenshot: [01-dashboard-preview.png](screenshots/01-dashboard-preview.png) (1600×900; il comando resta `screenshot`, il nome file `dashboard` è storico).

### 7.1 Direzione per la conversazione desktop

- Il thread è il contenuto: una colonna (max 760px), corpo 15px, niente cronologia fissa, niente pannelli sempre aperti, niente Pausa/Modello/Dettagli finché non ci sono dati veri. Il select thread resta un'eccezione da rivedere su desktop (§9).
- Budget, piano, contesto, permessi e ciclo automatico torneranno solo con dati reali dal backend; le approvazioni apriranno una scheda con comando/diff esatto, rischio e scadenza.
- **Non implementati**: streaming, invio al runtime, menu slash, selettore modello, allegati, copia dei blocchi codice, cronologia persistente.

### 7.2 Direzione per i provider e le chiavi

- Un provider è un'**entità logica**: le chiavi sono righe annidate, non provider duplicati. Chiavi mascherate (`sk-ant-…a1b2`), nessun «mostra», il valore completo non arriva al client.
- Con il backend: stato e cooldown con causa/reset, spesa e limiti, test di connessione vero, chiamate/errori, rotazione e riattivazione esplicita e auditata. Oggi è read-only e lo dichiara; la nota `Dati di esempio · la gestione reale non è ancora collegata.` sparisce solo col collegamento reale.

### 7.3 Direzione Android

- Onboarding: server (URL/QR), pairing, verifica connessione con diagnostica. Lo scheletro copre i tre passi con layer Ktor/OkHttp (`GET /health`, pairing complete/claim/cancel); niente QR/fotocamera, token solo in memoria, resto da realizzare ([`design/android.md`](design/android.md)).
- Home: attività in corso e approvazioni in attesa, composer sempre raggiungibile; chat con bolle leggere, codice scorrevole, stop durante lo streaming; sheet per attività/approvazioni; notifiche con deep link senza contenuti sensibili.
- Token caldi di §3.1; Material 3, target 48dp, minimo 12sp; il pacchetto Android oggi usa i font di sistema.

### 7.4 Utilizzo dentro Impostazioni

- **Collocazione**: `#/settings/usage`, voce sidebar `Impostazioni`; pagina con h1 `Impostazioni`, poi `Utilizzo e costi` (h2) e `Altre sezioni in arrivo.` Nessuna tab, voce pianificata o pulsante `Generale`/`Provider`.
- **Contenuto**: riga di sintesi con periodo, token totali, richieste, cache e costo (`aria-live="polite"`); data del periodo; 3 pulsanti `7 giorni` / `30 giorni` / `90 giorni` (etichette estese in `aria-label`/`title`, default 30); tabella `Modello · Richieste · Input · Output · Cache · Costo` con 5 modelli; nota `Valori di esempio · nessun server collegato.`
- **Niente** grafico, KPI card, donut o barre: il grafico è stato rimosso con la fixture dei bucket; i totali sono calcolati dai modelli (token = input + output, cache a parte, costo = somma dei `costUsd`).
- **Fixture** [`src/preview/usage.ts`](../apps/desktop/src/preview/usage.ts): deterministica, data finale 20 dicembre 2026, moltiplicatori `0,24 / 1 / 2,75`; nessuna rete. Periodo a 30 giorni: `21 nov – 20 dic 2026`.
- **Responsive**: tabella scorrevole nel contenitore; ≤620px sparisce `Cache`, ≤460px `Richieste` e testo a 12px; ≤380px periodo a 13px. Screenshot: [02-settings-usage-preview.png](screenshots/02-settings-usage-preview.png) (1600×1200).

### 7.5 Conversazione

- **Intestazione**: h1 con il titolo; select `Conversazione` (label visiva nascosta) con i 3 thread; nota `Conversazione di esempio · nessun server collegato.` sotto il titolo (visibile anche su mobile; in sidebar c'è «Conversazioni di esempio»), nessun selettore Modello, nessun Dettagli.
- **Thread**: una colonna; messaggi con byline `Tu` / `mYagent`; testo 15px con codice inline tra backtick → `<code>`; tool call come `<details>` con icona file/shell, titolo, stato `Completato` / `Non riuscito` (ambra), chevron; corpo con comando e output in mono. Il thread scorre nella propria area.
- **Composer**: ancorato in fondo, textarea `Scrivi un messaggio…` che cresce fino a 160px, `Invio` invia, `Shift+Invio` va a capo (IME protetto), `Invia` disabilitato se vuoto con hint `sr-only`; l'invio mostra inline `Non inviato: l'invio non è ancora collegato.` (`role="status"`) e **lascia il testo nel campo**. Nessun menu slash.
- **Cambio thread**: il select aggiorna `#/conversations/<id>` e azzera input/avviso; l'hash è la fonte di verità (sidebar, link diretti e select coerenti); id sconosciuto → prima conversazione. Selezione nell'URL (non era così prima). Nessuno stato demo proprio, nessun run/budget/loop/permesso inventato.
- Screenshot: [03-conversation-preview.png](screenshots/03-conversation-preview.png) (1600×1000).

### 7.6 Provider e chiavi

- **Collocazione**: `#/providers`, voce sidebar `Provider e chiavi`, titolo documento `mYagent · Provider e chiavi`; nessuna tab Provider in Impostazioni.
- **Layout documento** (max 980px): h1 `Provider e chiavi`, intro `Ogni provider raccoglie le proprie chiavi, con stato, priorità e spesa.`, nota `Dati di esempio · la gestione reale non è ancora collegata.` (`role="note"`), poi 3 `<article>` separati da bordi da 1px (non card): nome + stato (pallino `aria-hidden` + etichetta), endpoint in mono, specifiche con adapter, strategia ed eventuale gruppo di quota; sotto, elenco chiavi in griglia con intestazioni `Etichetta · Chiave · Priorità · peso · Stato · Spesa`.
- **Provider (3) e chiavi (5)**:
  - **Anthropic** — `anthropic-messages`, `https://api.anthropic.com/v1`, priorità, quota `anthropic-org`, `Parzialmente operativo`; `Principale` operativa (33,60 $ / 35,00 $), `Riserva` `In pausa · 429, riprova tra 4 min` (5,00 $ / 10,00 $).
  - **OpenAI** — `openai-responses`, `https://api.openai.com/v1`, peso, quota `team-core`, `Parzialmente operativo`; `Principale` operativa (21,60 $ / 30,00 $), `Batch` `In quarantena · 401 ripetuti, da ruotare` (3,80 $ / 15,00 $).
  - **Ollama locale** — `ollama-chat`, `http://127.0.0.1:11434`, a rotazione, `Operativo`; `Accesso locale`, operativa, `Nessun costo` (budget 0).
- **Sola lettura**: 0 pulsanti, 0 switch, nessuna azione (`Test connessione`, `Aggiungi chiave`, abilita/disabilita) e nessun toast; spesa come testo, non barra; chiavi mascherate; causa accanto allo stato.
- **Fixture** [`src/preview/providers.ts`](../apps/desktop/src/preview/providers.ts), deterministica, senza rete. **Responsive**: una colonna; ≤800px righe chiave a griglia nome/spesa, chiave/stato, meta; ≤420px stato e meta su righe piene.
- Screenshot: [04-providers-preview.png](screenshots/04-providers-preview.png) (1600×1000; lo script parte da 1600×1000 e allunga se il contenuto lo richiede).

## 8. Verifica e iterazione

- **Screenshot**: [`scripts/screenshot.mjs`](../apps/desktop/scripts/screenshot.mjs) apre la preview in Chromium headless, verifica errori di console, segnala overflow e salva i 4 PNG in [`screenshots/`](screenshots/). Comandi: `pnpm screenshot` (Home; la chiave interna resta `dashboard` per storia), `screenshot:usage`, `screenshot:conversation`, `screenshot:providers`.
- **Verifiche del 21 dicembre 2026** (preview `http://127.0.0.1:4173`):
  - `pnpm test` → **17/17 test Vitest** in [`src/test/App.test.tsx`](../apps/desktop/src/test/App.test.tsx); `pnpm typecheck` e `pnpm build` senza errori.
  - `pnpm audit:css` pulito: **287 regole, 140 classi, 16 file sorgente TS/TSX**, 0 regole morte, 0 classi non usate, 0 keyframes orfani; prefissi dinamici: `chat-tool__status--*`, `chat-msg--*`, `provider-dot--*`.
  - Build: CSS **36,24 kB** (gzip 9,12 kB), JS 252,02 kB (gzip 78,50 kB); sorgenti CSS 2.241 righe in 7 file.
  - Playwright/Chromium sulle 4 rotte a **320/768/1440px**: **0 overflow orizzontale**, **0 elementi con gradiente**, **0 testi visibili <12px**, **0 errori console**. I controlli non sono una suite CI versionata e non c'è visual regression.
  - Home a 1440px: **17 elementi con testo proprio** (esclusi gli `sr-only`; erano 32) e **53 nodi** escludendo SVG e `sr-only` (erano 86) — convenzione di conteggio dell'ondata, incluso `#root`.
  - Provider: 3 `article`, 5 chiavi, 0 pulsanti/switch; palette: 4 opzioni; Conversazione: nessun Dettagli/Budget/Pausa, select che aggiorna l'hash; Home: `Avvia` disabilitato senza testo, invio che non svuota il campo.
- **Guardia CSS**: `pnpm audit:css` ([`scripts/audit-css.mjs`](../apps/desktop/scripts/audit-css.mjs)) fallisce con regole/classi/keyframes non usati; opzioni `--json`, `--verbose`, `--no-fail`.
- **Audit**: critiche di questo giro in [ui-round2-critique.md](research/ui-round2-critique.md) e [ui-round2-ux.md](research/ui-round2-ux.md); gli audit `ui-*` precedenti restano storia. `docs/00-decision-brief.md` e `docs/05-roadmap.md` riportano lo stato corrente (17 test, CSS 36 KB).
- **Non verificato**: audit axe, screen reader reali, zoom testo 200%, `forced-colors`; nessun test con utenti né visione critica delle immagini. Colori e spaziature vanno rivisti a occhio umano.

## 9. Cosa non è ancora coperto (limiti e difetti noti)

- **Nessun collegamento al backend**: Home, Conversazioni, Provider e Utilizzo usano fixture locali; l'invio non parte, il select thread non carica dati reali, il filtro periodo non interroga il server. Ciò che non è collegato lo dichiara inline o in una nota.
- **Nessuno stato** di loading, errore, offline o permesso negato; nessuno stato vuoto reale (solo `Nessun risultato.` in palette). Vanno scritti prima di collegare il backend.
- **Niente approvazioni o run in UI** finché non c'è il backend: niente Home inbox, Pausa/Riprendi, Budget, pannelli di dettaglio.
- **Difetti noti**: il select del thread duplica la sidebar su desktop; bozza e opzioni Home non sopravvivono al cambio vista; ≤760px gruppo conversazioni, `Cerca` e stato sono nascosti; `mark.svg` non è montato.
- **Accessibilità non verificata** con axe/screen reader/zoom 200%; contrasti calcolati sui token. **Temi/colori/spaziature** da rivedere a occhio umano; solo tema scuro; logo provvisorio non registrato.
- **Piattaforme**: nessun guscio Tauri compilato (serve `webkit2gtk4.1-devel`); Android copre solo onboarding + layer Ktor.
- **Non implementati**: i18n, allegati, streaming, cronologia persistente, rotazione/riattivazione chiavi, schermate Plugin & skill, Agenti & team, Workflow.
- **Prossimo passo**: client API e collegamento delle schermate esistenti (Home, Conversazione, Utilizzo, Provider e chiavi all'admin listener locale F-04), stati vuoti/errore/loading, poi guscio Tauri e nuove schermate una alla volta con screenshot e criteri di accettazione.
