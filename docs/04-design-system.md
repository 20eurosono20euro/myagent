# Design system e direzione visiva (provvisoria)

> **Stato:** identità provvisoria e quattro schermate implementate come anteprima
> React compilata: Panoramica, Conversazioni, Provider & chiavi e Impostazioni >
> Usage. Lo screenshot di riferimento della Panoramica è
> [`docs/screenshots/01-dashboard-preview.png`](screenshots/01-dashboard-preview.png)
> (1600×900, dati dimostrativi). Le altre schermate sono specificate qui e
> verranno realizzate una alla volta, con screenshot di ogni iterazione.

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
- **Meno componenti in scena**: la Panoramica è una home con saluto, attività in
  corso e richieste da approvare. Team, workflow e provider hanno le proprie
  schermate future, non devono riempire la home.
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
  Nessun componente importa un asset hardcoded. Per cambiare identità si
  sostituiscono i file in `public/brand/` e i valori di `brand`.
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
| `--bg-deep` | `#100e0c` | Fondo sidebar e blocchi codice |
| `--surface` | `#1b1713` | Pannelli e card |
| `--text` | `#f2eadf` | Testo primario |
| `--text-2` | `#cec2b0` | Testo secondario |
| `--muted` | `#9a8e7d` | Metadati |
| `--faint` | `#8c8170` | Testo terziario; contrasto AA sul pannello |
| `--violet-300` / `--violet-400` | `#c9b7d5` / `#b29bc3` | Accento spento, focus, stati attivi |
| `--mint` | `#a4bd9b` | Attivo/operativo |
| `--amber` | `#d4b07a` | Attenzione/in attesa |
| `--blue` | `#9eb3bf` | Dato/grafico |
| `--rose` | `#c7a0a2` | Errore/distruttivo |
| `--border` | `rgba(243,235,222,.10)` | Bordi normali |
| `--border-strong` | `rgba(243,235,222,.19)` | Hover/focus di contenitore |

**Regole**

- L'accento lilla è riservato a focus, link e stato attivo; il primario usa un
  crema caldo. Grandi aree sature sono vietate.
- **Nessun gradiente decorativo o glow.** Il fondo è piatto; eventuali
  gradienti sono solo nei grafici dei dati e devono essere leggibili.
- Successo/attenzione/errore non sono mai comunicati solo dal colore: icone,
  testo o forma.
- Contrasto minimo: testo normale 4,5:1; testo grande 3:1; UI 3:1. `--faint` è
  il limite inferiore: non usarlo per testi che devono essere letti di fretta se
  si può usare `--muted`.

### 3.2 Tipografia

| Ruolo | Font | Pesi | Note |
|---|---|---|---|
| Display/titoli | Newsreader Variable | 500 | Titoli con letter-spacing −0,02/−0,035em; H1 42–58px |
| Testo/UI | Inter Variable | 400/500/600 | Base 14px; metadati ≥11px; testi operativi ≥12px |
| Codice/ID/costi | JetBrains Mono Variable | 400/500/700 | Comandi, percorsi, badge numerici |

- Scala usata nell'anteprima: 10–11px per etichette e metadati; 12–14px per
  testi; 19–27px per titoli pannello; 36–58px per H1. I testi operativi non
  scendono sotto 10px; nella Panoramica non ci sono testi sotto 10px.
- Font con licenza SIL OFL, inclusi nel bundle; nessun caricamento da CDN a
  runtime (privacy e offline).
- Non usare `text-transform: uppercase` come stile di default; le etichette
  sono in minuscolo, con peso e colore a dare gerarchia.

### 3.3 Spaziatura, forma, profondità

- Base 4px: 4/8/12/16/20/24/28/32. Padding pannelli 22–26px sulla Panoramica,
  14–16px nelle schermate dense; gap griglia 20px sulla home.
- Radii: 6px controlli piccoli, 8px bottoni/input, 10px card interne, 14–16px
  pannelli; pillole solo per avatar e badge minimi.
- Bordi: 1px con alpha basso. **Nessuna ombra sui pannelli**, nessun blur.
  Solo i popover hanno un'ombra perché devono staccarsi dal piano.
- **Nessuna texture**: niente griglia di sfondo.

### 3.4 Movimento

- Durate 120–220ms, easing `cubic-bezier(.22,1,.36,1)`.
- Solo feedback: hover, apertura drawer, toast. Niente pulsazioni o orbite
  decorative; lo spinner compare solo per un'operazione in corso.
- `prefers-reduced-motion: reduce` azzera animazioni e transizioni.
- Lo stato non dipende dall'animazione: quando è ferma, resta leggibile.

### 3.5 Iconografia

- Set: Lucide (licenza ISC), tratto 1,7–1,8, dimensioni 13–18px.
- Icone semantiche, non decorative: ogni icona ha un `aria-hidden` se il testo
  accanto è sufficiente. Niente emoji nell'interfaccia operativa.
- Avatar: iniziali su gradiente derivato da `--tint`; non usare foto finte.

## 4. Struttura e componenti

### 4.1 Shell desktop

- **Sidebar 224px** (rail 76px a 980px, nascosta <760px): brand, solo le sezioni
  disponibili (*Panoramica, Conversazioni, Provider & chiavi, Impostazioni*) e
  una riga di stato runtime in basso. Niente workspace-card, niente voci
  pianificate nel menu: restano nel command palette (`Ctrl K`), dove non fanno
  rumore.
- **Topbar 56px**: breadcrumb, ricerca (`Cerca`, `Ctrl K`) e pulsante nuova
  attività. Nessun badge promozionale, nessun blur.
- **Area principale**: intestazione con data e H1 serif, una CTA primaria, poi
  il contenuto. La home ha due pannelli: *In corso* e *Da approvare*.
- Team, workflow, metriche e orbite non stanno nella home: hanno schermate
  dedicate nel backlog. I provider hanno la schermata dedicata §7.6. Una cosa
  per schermata.
- Tutte le schermate future usano la stessa shell; nessuna "pagina speciale" che
  rompe il modello.

### 4.2 Componenti chiave

| Componente | Stati / note |
|---|---|
| `Button` | primary, ghost, small; hover, active, disabled, focus visibile; label orientata al verbo |
| `IconButton` | 34px, aria-label obbligatoria, tooltip |
| `Panel` | header con eyebrow + titolo + meta/azione; contenuto; stato vuoto/errore |
| `MetricCard` | label, valore, trend, hint, micrografico testuale etichettato (non usato nella home; per la futura schermata Usage) |
| `StatusChip` | active/waiting/queued; sempre testo + colore; dot animato solo se attivo |
| `Progress` | ruolo `progressbar`, valore accessibile; animazione solo su cambi |
| `Avatar`/`AvatarStack` | iniziali, tint, bordo; stack con indicatore agenti |
| `RunRow` | titolo, stato testuale, contesto, barra sottile, tempo e costo; niente orb o avatar nella home |
| `TeamOrbit` | nodi agente con linea, stato leggibile, legenda, budget; riservato alla futura schermata Agenti & team |
| `WorkflowSteps` | timeline con stato done/active/queued; icone e testo; riservato alla futura schermata Workflow |
| `ProviderView` | card logica per provider, chiavi annidate mascherate, stato/cooldown con causa, barre budget, quota group, azioni locali con nota demo; schermata §7.6 |
| `ProviderPool` | monogramma, nome, pallini chiave healthy/cooldown; non usato nella home né in Provider & chiavi (superato da `ProviderView`) |
| `ApprovalCard` | comando esatto, rischio, scadenza, azioni; decisione locale nell'anteprima |
| `CommandPalette` | ricerca, gruppi, frecce, Invio, Esc; ogni comando indica se è disponibile/pianificato |
| `NewTaskDrawer` | obiettivo, autonomia, contesto demo, nota che l'invio non è collegato; submit disabilitato senza testo |
| `Toast` | aria-live, messaggi onesti, auto-dismiss |
| `RuntimeLine` | riga di stato demo in fondo alla sidebar (sostituisce il riquadro RuntimeMini) |

### 4.3 Stati e comportamento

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
- **Approvazione**: comando/diff esatto in primo piano, scadenza, effetto;
  "Rifiuta" non è nascosto.
- **Distruttivo**: conferma esplicita, mai default su Invio, niente "non
  mostrare più".

### 4.4 Interazione e tastiera

- `Ctrl/Cmd+K` apre la palette; `Esc` chiude l'overlay; frecce + Invio
  selezionano.
- Focus sempre visibile (2px `--violet-300`, offset 2px).
- I controlli disabilitati spiegano perché (tooltip o testo).
- La palette mostra solo comandi reali; quelli pianificati sono etichettati e
  non fingono di funzionare.
- Le scorciatoie future (`g`+lettera, `/` per focus) sono specificate ma non
  attive nell'anteprima.

## 5. Accessibilità

- Target: **WCAG 2.2 AA** per i flussi principali.
- Contrasto: corpo ≥4,5:1; testi grandi ≥3:1; UI ≥3:1. I token sono stati
  calcolati; `--faint` è `#8c8170` (≥4,66:1 sul pannello `--surface`).
- Semantica: `<aside aria-label>`, `<nav>`, `<main>`, `<section aria-labelledby>`,
  `role="dialog"` con `aria-modal`, `role="status"` per il runtime, `aria-live`
  per i toast, `role="progressbar"` con valori.
- Tastiera: tutti i controlli raggiungibili; ordine DOM sensato; nessun focus
  trap oltre ai dialog; `Esc` chiude.
- Non solo colore: ogni stato ha testo o forma; i pallini delle chiavi hanno
  etichetta accessibile.
- Font scalabile: layout a colonne che non si rompe con zoom 200%; da verificare
  con test specifici su ogni schermata.
- Movimento ridotto: rispettato via CSS media query.
- Touch (Android): target ≥48dp; composer raggiungibile dal pollice; sheet
  anziché drawer laterale; nessun hover come unico affordance.
- Lingua: italiano primario, inglese secondario; testi e date localizzabili.
  Niente stringhe critiche hardcoded nei componenti.

## 6. Adattamento multipiattaforma

| Piattaforma | Adattamenti |
|---|---|
| Fedora/Linux | Finestra Tauri, tema scuro; tray; font di sistema come fallback; scorciatoie Ctrl; dialoghi file nativi; integrazione con tema/DPI; attenzione a WebKitGTK (test di resa) |
| Windows | Menu/finestra nativi, scorciatoie Ctrl, notifiche solo da app installata, scaling 125–150%, font ClearType, Taskbar/tray; MSI/NSIS |
| macOS | Aspetto nativo, menu applicazione, scorciatoie Cmd, Vibrancy solo se non compromette il contrasto; notifiche firmate; DMG |
| Android | Compose + Material 3; palette e tipografia condivise; bottom navigation, composer fisso, sheet per approvazioni; notifiche push; niente sidebar desktop |
| Futuri desktop | Stessa shell React; adattatori per titlebar/menu e convenzioni; nessuna logica di prodotto nel guscio OS |

Il design system vive in token e componenti riutilizzabili; le differenze di
piattaforma sono larghezza, input, convenzioni e integrazione, non una diversa
identità.

## 7. Inventario schermate

| # | Schermata | Contenuto | Stato |
|---|---|---|---|
| 1 | **Panoramica** | Saluto con data, attività in corso, richieste da approvare, nota demo | **Anteprima implementata** (demo) |
| 2 | **Conversazione** | **cronologia, thread, tool call espandibili, composer con slash, selettore modello, inspector con piano/budget/contesto/permessi, stop/riprendi** | **Anteprima implementata** (demo) |
| 3 | **Provider & chiavi** | **card per provider con adapter, endpoint, strategia, quota group, stato/health, budget e consumo, ultimo test; chiavi annidate** | **Anteprima implementata** (demo, §7.6) |
| 4 | **Chiavi provider** | **più chiavi mascherate con fingerprint, priorità/peso, stato healthy/cooldown/quarantined con causa e reset, budget e ultimo uso; annidate nella card del provider** | **Anteprima implementata** (demo, dentro §7.6) |
| 5 | Plugin & skill | catalogo, installati, permessi, compatibilità, import Claude, log | Da realizzare |
| 6 | Agenti & team | profili, ruoli, team, budget, mailbox, dipendenze | Da realizzare |
| 7 | Workflow & attività | libreria workflow, editor YAML/visuale, run, trace, approvazioni | Da realizzare |
| 8 | **Impostazioni** | **Usage** con KPI, andamento stacked per modello, mix, cache, tabella e filtro 7g/30g/90g; la tab Provider apre Provider & chiavi (§7.6); altre sezioni pianificate | **Parzialmente implementata** (demo) |
| 9 | Android | onboarding/pairing, chat, attività, approvazioni, impostazioni | Da realizzare (Compose) |

### 7.1 Direzione per la conversazione desktop

- Tre zone: cronologia/thread a sinistra o rail (collassabile), conversazione al
  centro, **inspector** contestuale a destra (piano, tool call, memoria, costo).
- Composer fisso in basso: textarea espandibile, pulsante Invia/Ferma, selettore
  modello/provider, allega file, suggerimenti slash con autocompletamento.
- Messaggi: ruolo, contenuto Markdown sanitizzato, blocchi codice con copia,
  tool call come card espandibili con input/output e stato; errori con azione.
- Le azioni sensibili non si risolvono con un "sì" testuale: aprono una scheda
  approvazione con hash, scope e scadenza.
- Una modalità "solo chat" è visivamente distinta da un run agentico; il
  passaggio a "agente" è una scelta esplicita dell'utente.

### 7.2 Direzione per le impostazioni provider

> **Stato:** realizzata come schermata dedicata **Provider & chiavi** (§7.6), non
> dentro le tab di Impostazioni. La tab Provider di Impostazioni apre la
> schermata. Mancano chiamate/errori reali, rotazione e l'azione «riattiva»
> auditata: non sono simulate nell'anteprima.

- Un provider è una **card logica**; le chiavi sono righe annidate, non provider
  duplicati. Mostrare: adapter, endpoint, strategia, quota group, stato,
  chiamate/errori, test, "aggiungi chiave".
- Le chiavi sono mascherate (`sk-…abcd`) con fingerprint; dopo la creazione non
  esiste un pulsante "mostra" per la chiave completa.
- Cooldown e quota hanno causa e tempo di reset; un'azione "riattiva" è esplicita
  e auditata.
- Il badge "dati demo" e il banner di anteprima spariscono solo quando la
  schermata è collegata al backend reale.

### 7.3 Direzione Android

- Onboarding in 3 passi: server (URL/QR), pairing, verifica connessione con
  diagnostica.
- Home: attività in corso e approvazioni in attesa, composer sempre raggiungibile.
- Chat mobile con bolle leggere, codice scorrevole orizzontalmente, pulsante stop
  prominente durante lo streaming.
- Drawer/sheet "Attività" con stato, agente, tempo, costo; dettaglio con timeline.
- Notifiche: completamento, errore, richiesta di approvazione; deep link alla
  schermata corretta. Le notifiche non espongono comandi o contenuti sensibili
  per default.
- Chroma caldo/scuro coerente ma Material 3: superfici più piatte, tipografia
  system + Newsreader per titoli, target 48dp.

### 7.4 Usage dentro Impostazioni (implementata come anteprima)

- **Collocazione**: la sezione vive **solo** in Impostazioni > Usage, non nella
  Panoramica. La sidebar apre Impostazioni; il breadcrumb, la voce attiva e la
  tab `Usage` confermano la posizione. La tab Provider apre la schermata
  Provider & chiavi (§7.6); le altre tab (Generale, Autonomia, Notifiche,
  Server) sono visibili ma marcate pianificate.
- **Contenuto**: quattro KPI (token totali, richieste, cache, costo stimato),
  grafico a barre impilate per modello, donut di composizione con legenda,
  tabella per modello con provider, richieste, input, output, cache, costo e
  quota. Filtro periodo **7g / 30g / 90g** funzionante sui dati demo.
- **Semantica**: `Token totali = input + output`; la cache è mostrata a parte e
  non viene sommata due volte. Il costo è una stima formattata dal backend
  (nell'anteprima è un valore demo); nessun prezzo è hardcoded nel client.
- **Stato demo**: badge `dati demo`, nota "Anteprima locale · nessun dato reale"
  e footer della tabella. La fixture è in
  [`apps/desktop/src/preview/usage.ts`](../apps/desktop/src/preview/usage.ts) e
  non effettua chiamate di rete; il futuro endpoint è
  `GET /api/v1/usage/summary`.
- **Accessibilità**: pulsanti periodo con `aria-pressed`, grafici con `role="img"`
  e descrizione testuale, tabella con `caption` per screen reader, intestazioni
  di colonna con `scope`, nessun dato comunicato solo tramite colore.
- **Responsive**: il grafico e il mix si impilano sotto 1170px; i KPI passano a
  2 colonne; la tabella scorre orizzontalmente nel proprio contenitore; nessun
  overflow orizzontale del documento da 320 a 1600px.
- **Screenshot**: [`docs/screenshots/02-settings-usage-preview.png`](screenshots/02-settings-usage-preview.png)
  (1600×1200, dati demo).

### 7.5 Conversazione (implementata come anteprima)

- **Layout**: toolbar con titolo, progetto, stato, modello/provider; tre colonne
  (cronologia 228px, thread centrale, inspector 306px) sotto 1170px l'inspector
  sparisce, sotto 980px anche la cronologia. Composer fisso in basso.
- **Thread**: messaggi utente in bolla, risposte con avatar; inline code
  renderizzato; tool call come `<details>` native espandibili con comando,
  output e piano a step; indicatore di elaborazione con `role="status"`.
- **Composer**: textarea espandibile, Invio invia (solo anteprima), Shift+Invio
  nuova riga, menu slash con `/plan`, `/run`, `/status`, `/cost`, `/compact`,
  `/tools`, `/help`; frecce su/giù e Invio selezionano; il menu è un listbox.
  L'invio non chiama il runtime e lo dichiara inline.
- **Modello**: select nativo con quattro modelli demo e metadati
  provider/pool; il cambio aggiorna solo l'anteprima.
- **Composer "Nuova attività"**: switch `Auto Prompting` e select `Round
  massimi` (1/2/3, disabilitata se lo switch è off), più switch `Plan Review`
  (disabilitato senza Auto Prompting); il draft li espone, ma l'invio resta
  un'anteprima locale. Il cap 5 e il default 2/1 sono del motore, non del client.
- **Stop**: il pulsante Ferma/Riprendi cambia stato locally e mostra un toast
  che dichiara di non fermare processi reali. Il toast, in questa schermata, è
  sollevato sopra il composer per non coprire i pulsanti di azione.
- **Inspector**: run id demo, budget token/costo con progressbar, contesto,
  permessi R0/R1/R2, eventi e **Loop annidati**: round Auto Prompting
  (`x/y`), task loop con i task del piano, tool loop (`iterazioni/max`),
  verifier `model_self_review` e conteggio replan. La gerarchia è resa con
  rientri e bordi, non solo con testo. L'inspector scorre da solo.
- **Onestà**: badge `demo`, disclaimer del composer, footer "nessun server
  collegato"; fixture in
  [`apps/desktop/src/preview/conversations.ts`](../apps/desktop/src/preview/conversations.ts).
- **Screenshot**: [`docs/screenshots/03-conversation-preview.png`](screenshots/03-conversation-preview.png)
  (1600×1000, dati demo).

### 7.6 Provider & chiavi (implementata come anteprima)

- **Collocazione**: rotta `#/providers`, voce sidebar «Provider & chiavi» nel
  gruppo Estendi, attiva quando la schermata è aperta; breadcrumb
  `Workspace / Provider & chiavi`, titolo pagina `mYagent · Provider & chiavi`.
  La palette (`Ctrl K`) la elenca come comando disponibile («Apri») e la tab
  Provider di Impostazioni apre la stessa schermata.
- **Layout**: quattro card logiche in griglia 2×2 da 1600px (una colonna sotto
  1340px): Anthropic (`priority`), OpenAI (`weighted`), DeepSeek (`sticky`),
  Ollama locale (`round_robin`). Ogni card mostra adapter ed endpoint in mono,
  strategia, quota group, stato (Operativo / Degradato / Disabilitato) con
  causa, budget mensile con barra e consumo, ultimo test (orario, latenza,
  esito) e l'elenco **annidato** delle chiavi: mascherate (`sk-ant-…a1b2`),
  fingerprint sintetico, priorità/peso, stato (Operativa / Cooldown /
  Quarantena) con causa e reset, barra budget per chiave, ultimo uso. Le chiavi
  multiple non diventano provider separati.
- **Quota group**: ogni card ha una nota dedicata. OpenAI e DeepSeek condividono
  «team-core» (120 richieste/min aggregate) e la nota dichiara che il tetto è di
  gruppo, non per chiave; Anthropic ha «anthropic-org», Ollama «locale» (nessun
  tetto, inferenza sulla macchina). Ollama non ha budget API: al posto della
  barra mostra «Inferenza locale · nessun costo API».
- **Stato demo**: dati sintetici; badge `dati demo`, banner «Anteprima locale»
  con l'elenco di ciò che non è collegato e nota di chiusura. Fixture in
  [`apps/desktop/src/preview/providers.ts`](../apps/desktop/src/preview/providers.ts);
  nessuna chiamata di rete.
- **Azioni locali**: «Test connessione» aggiorna l'ultimo test come «simulato
  nell'anteprima»; «Aggiungi chiave» inserisce una riga demo mascherata
  (`sk-ant-…demo1`) con priorità in coda e senza tetto; l'interruttore
  abilita/disabilita il provider e mostra «Disabilitato solo in questa
  anteprima». Ogni azione emette un toast che dichiara di non essere collegata
  al backend e nessuna richiesta parte verso i provider. Le chiavi aggiunte e
  gli stati valgono solo finché la schermata resta montata.
- **Accessibilità**: card come `article` con `aria-labelledby`, chiavi in liste
  etichettate, switch `role="switch"` con `aria-checked`, barre budget
  `role="progressbar"` con `aria-valuetext`, stato mai comunicato solo dal
  colore, focus visibile. La riattivazione di una chiave in cooldown/quarantena
  non è implementata nell'anteprima.
- **Responsive**: griglia a 2 colonne da 1341px, 1 colonna sotto; sotto 760px
  card, chip, righe chiave e pulsanti vanno a capo; nessun overflow orizzontale
  da 320 a 1600px e nessun testo sotto i 10px.
- **Screenshot**: [`docs/screenshots/04-providers-preview.png`](screenshots/04-providers-preview.png)
  (1600×1308, dati demo; l'altezza è quella reale del contenuto, lo script
  allunga il viewport da 1600×1000 all'altezza necessaria).

## 8. Verifica e iterazione

- Dashboard, Impostazioni > Usage, Conversazione e Provider & chiavi sono
  compilate con Vite e aperte in Chromium reale; gli screenshot sono PNG dell'app
  in esecuzione, non mockup.
- Verifiche eseguite: typecheck, **15 test Vitest**, build, screenshot,
  assenza di overflow orizzontale da 320 a 1600px, audit della Panoramica con
  **0 gradienti** e **0 testi sotto i 10px**, altezza documento = viewport per
  Dashboard (900), Usage (1200) e Conversazione (1000), Provider & chiavi
  catturata a 1600×1308 (altezza reale del contenuto); ispezione DOM con
  Playwright di focus trap, `inert`, ripristino del focus, palette (combobox,
  `aria-activedescendant`, scroll della voce attiva), toast persistente,
  filtro periodo 7g/30g/90g e interazioni Conversazione (cambio thread,
  selettore modello, menu slash, Ferma/Riprendi, invio non collegato). Il test
  Playwright ha rilevato e fatto correggere un toast che copriva il pulsante
  Riprendi. I controlli Playwright non sono ancora una suite CI versionata: vanno
  portati in CI nella Fase 4. Il contrasto è stato verificato sui token, non con
  un audit axe completo.
- **Provider & chiavi, audit dedicato** (Playwright, 15 larghezze da 320 a
  1600px): `scrollWidth` = viewport e nessun elemento oltre i bordi a ogni
  larghezza; **0 testi sotto i 10px**; **0 gradienti/ombre** nel contenuto della
  schermata; intestazioni in Newsreader, fondo `#15120f`. Verificati: hash
  `#/providers`, voce sidebar attiva, breadcrumb e titolo, palette (comando
  «Apri»), tab Provider di Impostazioni, deep link, `aria-valuenow`/`valuetext`
  delle barre budget, stato dello switch. Le tre azioni locali producono un
  cambiamento visibile nel DOM e un toast che dichiara la simulazione; nessuna
  richiesta di rete esterna parte al clic (0 richieste fuori da
  `127.0.0.1:4173`).
- Le fixture demo sono separate in
  [`apps/desktop/src/preview/dashboard.ts`](../apps/desktop/src/preview/dashboard.ts),
  [`apps/desktop/src/preview/usage.ts`](../apps/desktop/src/preview/usage.ts),
  [`apps/desktop/src/preview/conversations.ts`](../apps/desktop/src/preview/conversations.ts) e
  [`apps/desktop/src/preview/providers.ts`](../apps/desktop/src/preview/providers.ts).
- Le schermate non ancora implementate sono dichiarate nel codice e nella UI;
  cliccare una voce pianificata mostra un toast, non una pagina finta.
- Prossime iterazioni visive: revisione umana di Panoramica, Usage,
  Conversazione e Provider & chiavi; poi Plugin & Skill, Agenti & Team, Workflow,
  Impostazioni (altre tab), Android. Ogni schermata avrà screenshot e criteri di
  accettazione. Per Provider & chiavi il passo successivo è il collegamento
  all'admin listener locale (F-04): CRUD reale, test di connessione vero,
  chiamate/errori e riattivazione esplicita e auditata.

## 9. Cosa non è ancora coperto

- Non esiste ancora un'app Tauri compilata: la UI è un frontend Vite reale.
  Il guscio nativo verrà collegato in Fase 4; l'ambiente Fedora non aveva
  `webkit2gtk4.1-devel`.
- I temi chiaro non sono previsti in v1; il tema scuro è il default e unico.
- Le schermate non sono ancora collegate al backend: dashboard, Usage,
  Conversazione e Provider & chiavi usano fixture demo. Il composer non invia
  messaggi, il selettore modello non cambia il provider reale e Ferma/Riprendi
  non tocca un run. Le azioni che richiedono backend sono disabilitate o
  spiegano di non essere collegate. In Provider & chiavi test, aggiunta chiave e
  abilita/disabilita sono locali e dichiarati: non toccano il pool, non salvano
  chiavi e non inviano richieste.
- Di Impostazioni è implementata solo la tab **Usage**; la tab Provider apre
  Provider & chiavi; le altre tab mostrano un avviso di sezione pianificata.
  Anche i dati Usage sono dimostrativi e il filtro periodo non interroga un
  backend.
- Provider & chiavi non mostra ancora chiamate/errori reali né rotazione,
  riattivazione o fingerprint reali; il test di connessione è una simulazione
  locale con latenza fissa e le chiavi aggiunte sono righe demo senza tetto.
- Il logo è provvisorio; nessuna registrazione o claim di marchio.
