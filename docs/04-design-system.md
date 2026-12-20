# Design system e direzione visiva (provvisoria)

> **Stato:** identità provvisoria e prima schermata implementata come anteprima
> React compilata. Lo screenshot di riferimento è
> [`docs/screenshots/01-dashboard-preview.png`](screenshots/01-dashboard-preview.png)
> (1600×900, dati dimostrativi). Le altre schermate sono specificate qui e
> verranno realizzate una alla volta, con screenshot di ogni iterazione.

## 1. Personalità

mYagent non deve sembrare un chatbot con un tema scuro. Deve sembrare una
**console di orchestrazione**: un luogo dove il lavoro di più agenti è visibile,
le priorità sono chiare e l'utente mantiene il controllo.

Parole chiave: *precisa, calma, profonda, operativa, luminosa solo dove serve*.

- **Fondo quasi nero violaceo**, non grigio neutro.
- **Viola dominante** in accenti e superfici, mai un'arcobaleno di gradienti.
- **Mint** per lo stato vivo e operativo, **ambra** per attenzione/approvazione,
  **rosa** per errore/distruttivo. Il colore non è mai l'unico segnale.
- **Tipografia tecnica ma leggibile**: Sora per titoli e numeri, Inter per il
  testo, JetBrains Mono per comandi, ID e costi.
- **Dettagli orbitali**: linee sottili, nodi, anelli. Un motivo riconoscibile,
  non un tema.
- **Densità controllata**: una dashboard operativa può essere densa, ma ogni
  schermata deve avere una gerarchia evidente e un solo prossimo passo.

## 2. Logo e identità sostituibile

- Segno: una **M costruita come costellazione** dentro un quadrato arrotondato
  viola scuro, con nodi luminosi e un alone contenuto. È astratto, senza lettere
  di un brand esistente, adatto a icona 16–512 px.
- Asset: [`../apps/desktop/public/brand/mark.svg`](../apps/desktop/public/brand/mark.svg)
  e favicon [`favicon.svg`](../apps/desktop/public/brand/favicon.svg).
- Wordmark: `mYagent` in Sora 600, letter-spacing negativo. La `Y` maiuscola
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
| `--bg` | `#07050e` | Fondo applicazione |
| `--bg-deep` | `#050309` | Bordo/fondo massimo |
| `--panel-top` / `--panel-bottom` | `rgba(20,14,36,.9)` → `rgba(11,8,22,.94)` | Superfici pannelli |
| `--text` | `#f5f2ff` | Testo primario |
| `--text-2` | `#c1b9d7` | Testo secondario |
| `--muted` | `#8a80a2` | Metadati; contrasto 5,3:1 sul pannello |
| `--faint` | `#877ea1` | Testo terziario; contrasto minimo 4,93:1 sul pannello (AA) |
| `--violet-500` | `#8b5cf6` | Accento principale |
| `--violet-600` | `#7c3aed` | Pressione/gradiente primario |
| `--violet-300` | `#c4b5fd` | Accento luminoso, focus, link |
| `--mint` | `#7df0c4` | Attivo/operativo |
| `--amber` | `#f5c77e` | Attenzione/in attesa |
| `--blue` | `#93c5fd` | Dato/grafico |
| `--rose` | `#fb8fa3` | Errore/distruttivo |
| `--border` | `rgba(196,181,253,.10)` | Bordi normali |
| `--border-strong` | `rgba(196,181,253,.20)` | Hover/focus di contenitore |

**Regole**

- Il viola pieno è riservato a primario, focus e stati attivi. Grandi aree viola
  sature sono vietate: il fondo usa gradienti radiali a bassa opacità.
- I gradienti sono brevi, diagonali e a due stop; nessun arcobaleno.
- Successo/attenzione/errore non sono mai comunicati solo dal colore: icone,
  testo o forma.
- Contrasto minimo: testo normale 4,5:1; testo grande 3:1; UI 3:1. `--faint` è
  il limite inferiore: non usarlo per testi che devono essere letti di fretta se
  si può usare `--muted`.

### 3.2 Tipografia

| Ruolo | Font | Pesi | Note |
|---|---|---|---|
| Display/titoli/numeri | Sora Variable | 600 | Titoli con letter-spacing −0,03/−0,045em |
| Testo/UI | Inter Variable | 400/500/600 | Base 13px; micro-metadati ≥9,5px |
| Codice/ID/costi | JetBrains Mono Variable | 400/500/700 | Comandi, percorsi, badge numerici |

- Scala usata nell'anteprima: 8,5–9,5px per etichette decorative; 10–11,5px per
  metadati; 12–13px per testi; 14,5–15px per titoli pannello; 26–32px per numeri
  e H1. Dopo la revisione, i testi operativi non scendono sotto 10px;
  monogrammi, iniziali e la stringa di versione possono essere 9–9,5px.
- Font con licenza SIL OFL, inclusi nel bundle; nessun caricamento da CDN a
  runtime (privacy e offline).
- Non usare mai text-transform uppercase su testi lunghi: solo etichette brevi.

### 3.3 Spaziatura, forma, profondità

- Base 4px: 4/8/12/16/20/24/28/32. Padding pannelli 14–16px desktop, 12px
  sidebar; gap griglia 14–16px.
- Radii: 8px controlli piccoli, 10px bottoni/input, 12–13px card interne, 16–18px
  pannelli, 999px pillole/avatar.
- Bordi: 1px con alpha basso; l'ombra è secondaria al bordo.
- Profondità: pannello `0 18px 50px rgba(0,0,0,.22)` + highlight interno; popover
  `0 28px 80px rgba(0,0,0,.6)`. Niente ombre nere pesanti.
- Texture: griglia 64px con mask radiale e opacità ~2,6%, solo sullo sfondo.

### 3.4 Movimento

- Durate 140–260ms, easing `cubic-bezier(.22,1,.36,1)`.
- Solo feedback: hover, apertura drawer, toast, pulsazione di stato. Niente
  animazioni decorative infinite oltre al pulse degli agenti attivi e allo spin
  del workflow.
- `prefers-reduced-motion: reduce` azzera animazioni e transizioni.
- Lo stato non dipende dall'animazione: quando è ferma, resta leggibile.

### 3.5 Iconografia

- Set: Lucide (licenza ISC), tratto 1,7–1,8, dimensioni 13–18px.
- Icone semantiche, non decorative: ogni icona ha un `aria-hidden` se il testo
  accanto è sufficiente. Niente emoji nell'interfaccia operativa.
- Avatar: iniziali su gradiente derivato da `--tint`; non usare foto finte.

## 4. Struttura e componenti

### 4.1 Shell desktop

- **Sidebar 264px** (238px a 1340px, rail 76px a 980px, nascosta <760px):
  brand, workspace, gruppi *Opera / Estendi / Sistema*, stato runtime in basso.
  La sidebar non è un menu di marketing: è il controllo del workspace.
- **Topbar 60px**: breadcrumb, trigger comandi (`Ctrl K`), badge anteprima,
  azione rapida nuova attività. Sticky, con blur leggero.
- **Area principale**: intestazione (eyebrow, H1, sottotitolo, una CTA primaria),
  riga metriche, griglia 12 colonne.
- La griglia dell'anteprima:
  - riga 1: Attività 8 colonne, Approvazioni 4 colonne;
  - riga 2: Team, Workflow, Provider pool 4 colonne ciascuno.
- Tutte le schermate future usano la stessa shell; nessuna "pagina speciale" che
  rompe il modello.

### 4.2 Componenti chiave

| Componente | Stati / note |
|---|---|
| `Button` | primary, ghost, small; hover, active, disabled, focus visibile; label orientata al verbo |
| `IconButton` | 34px, aria-label obbligatoria, tooltip |
| `Panel` | header con eyebrow + titolo + meta/azione; contenuto; stato vuoto/errore |
| `MetricCard` | label, valore, trend, hint, micrografico testuale etichettato |
| `StatusChip` | active/waiting/queued; sempre testo + colore; dot animato solo se attivo |
| `Progress` | ruolo `progressbar`, valore accessibile; animazione solo su cambi |
| `Avatar`/`AvatarStack` | iniziali, tint, bordo; stack con indicatore agenti |
| `RunRow` | riga selezionabile, orb di stato, titolo, contesto, progresso, agenti, tempo, costo |
| `TeamOrbit` | nodi agente con linea, stato leggibile, legenda, budget; titolo accessibile |
| `WorkflowSteps` | timeline con stato done/active/queued; icone e testo |
| `ProviderPool` | monogramma, nome, note, pallini chiave healthy/cooldown; footer di sicurezza |
| `ApprovalCard` | comando esatto, rischio, scadenza, azioni; decisione locale nell'anteprima |
| `CommandPalette` | ricerca, gruppi, frecce, Invio, Esc; ogni comando indica se è disponibile/pianificato |
| `NewTaskDrawer` | obiettivo, autonomia, contesto demo, nota che l'invio non è collegato; submit disabilitato senza testo |
| `Toast` | aria-live, messaggi onesti, auto-dismiss |
| `PreviewPill` / `RuntimeMini` | dichiarano sempre la modalità demo |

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
  calcolati; `--faint` è stato portato a `#877ea1` (≥4,93:1 sulle superfici dei
  pannelli).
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
| 1 | **Panoramica** | Metriche, run, team orbit, workflow, approvazioni, provider pool, runtime | **Anteprima implementata** (demo) |
| 2 | **Conversazione** | **cronologia, thread, tool call espandibili, composer con slash, selettore modello, inspector con piano/budget/contesto/permessi, stop/riprendi** | **Anteprima implementata** (demo) |
| 3 | Provider | elenco provider, adapter, endpoint, strategia, quota group, test | Da realizzare |
| 4 | Chiavi provider | più chiavi, priorità/peso, stato, cooldown, budget, rotazione, mascheratura | Da realizzare |
| 5 | Plugin & skill | catalogo, installati, permessi, compatibilità, import Claude, log | Da realizzare |
| 6 | Agenti & team | profili, ruoli, team, budget, mailbox, dipendenze | Da realizzare |
| 7 | Workflow & attività | libreria workflow, editor YAML/visuale, run, trace, approvazioni | Da realizzare |
| 8 | **Impostazioni** | **Usage** con KPI, andamento stacked per modello, mix, cache, tabella e filtro 7g/30g/90g; altre sezioni pianificate | **Parzialmente implementata** (demo) |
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
- Chroma viola/scuro coerente ma Material 3: superfici più piatte, tipografia
  system + Sora per titoli, target 48dp.

### 7.4 Usage dentro Impostazioni (implementata come anteprima)

- **Collocazione**: la sezione vive **solo** in Impostazioni > Usage, non nella
  Panoramica. La sidebar apre Impostazioni; il breadcrumb, la voce attiva e la
  tab `Usage` confermano la posizione. Le altre tab (Generale, Autonomia,
  Provider, Notifiche, Server) sono visibili ma marcate pianificate.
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
  (1600×1120, dati demo).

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

## 8. Verifica e iterazione

- Dashboard, Impostazioni > Usage e Conversazione sono compilate con Vite e
  aperte in Chromium reale; gli screenshot sono PNG dell'app in esecuzione, non
  mockup.
- Verifiche eseguite: typecheck, **13 test Vitest**, build, screenshot,
  assenza di overflow orizzontale da 320 a 1600px, nessun overlap dei nodi del
  team, nessun clipping dei testi, altezza documento = viewport per le tre
  schermate (900 dashboard, 1120 Usage, 1000 Conversazione); ispezione DOM con
  Playwright di focus trap, `inert`, ripristino del focus, palette (combobox,
  `aria-activedescendant`, scroll della voce attiva), toast persistente,
  filtro periodo 7g/30g/90g e interazioni Conversazione (cambio thread,
  selettore modello, menu slash, Ferma/Riprendi, invio non collegato). Il test
  Playwright ha rilevato e fatto correggere un toast che copriva il pulsante
  Riprendi. I controlli Playwright non sono ancora una suite CI versionata: vanno
  portati in CI nella Fase 4. Il contrasto è stato verificato sui token, non con
  un audit axe completo.
- Le fixture demo sono separate in
  [`apps/desktop/src/preview/dashboard.ts`](../apps/desktop/src/preview/dashboard.ts),
  [`apps/desktop/src/preview/usage.ts`](../apps/desktop/src/preview/usage.ts) e
  [`apps/desktop/src/preview/conversations.ts`](../apps/desktop/src/preview/conversations.ts).
- Le schermate non ancora implementate sono dichiarate nel codice e nella UI;
  cliccare una voce pianificata mostra un toast, non una pagina finta.
- Prossime iterazioni visive: revisione umana di Panoramica, Usage e
  Conversazione; poi Provider/Chiavi, Plugin & Skill, Agenti & Team, Workflow,
  Impostazioni (altre tab), Android. Ogni schermata avrà screenshot e criteri di
  accettazione.

## 9. Cosa non è ancora coperto

- Non esiste ancora un'app Tauri compilata: la UI è un frontend Vite reale.
  Il guscio nativo verrà collegato in Fase 4; l'ambiente Fedora non aveva
  `webkit2gtk4.1-devel`.
- I temi chiaro non sono previsti in v1; il tema scuro è il default e unico.
- Le schermate non sono ancora collegate al backend: dashboard, Usage e
  Conversazione usano fixture demo. Il composer non invia messaggi, il selettore
  modello non cambia il provider reale e Ferma/Riprendi non tocca un run. Le
  azioni che richiedono backend sono disabilitate o spiegano di non essere
  collegate.
- Di Impostazioni è implementata solo la tab **Usage**; le altre tab mostrano un
  avviso di sezione pianificata. Anche i dati Usage sono dimostrativi e il
  filtro periodo non interroga un backend.
- Il logo è provvisorio; nessuna registrazione o claim di marchio.
