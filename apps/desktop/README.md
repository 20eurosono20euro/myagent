# mYagent Desktop — anteprima UI

Anteprima reale della UI desktop: **Home** (nuova conversazione con composer inline), **Conversazioni** (chat a colonna singola), **Provider e chiavi** (lista read-only) e **Impostazioni > Utilizzo** (documento). Dalla quarta ondata (A4 «onestà della UI») lo stato predefinito è **vuoto e non collegato**: nessuna fixture compare finché non si attiva esplicitamente **«Mostra esempi»**.

- React 19 + TypeScript + Vite.
- Design token caldi/scuri con **solo Inter** per titoli e testo e **JetBrains Mono** per il codice in [`src/styles/tokens.css`](src/styles/tokens.css).
- Componenti in [`src/components`](src/components); rotte e comandi in [`src/config/navigation.ts`](src/config/navigation.ts); stato della sorgente dati in [`src/config/dataSource.ts`](src/config/dataSource.ts) e [`src/state/`](src/state).
- Fixture dimostrative in [`src/preview/conversations.ts`](src/preview/conversations.ts), [`src/preview/providers.ts`](src/preview/providers.ts) e [`src/preview/usage.ts`](src/preview/usage.ts); visibili solo con la modalità esempio attiva. Test in [`src/test`](src/test) e, per il client API, [`src/api`](src/api).
- Stati di vista riusabili (vuoto, caricamento, errore, offline, permesso negato) in [`src/components/ViewState.tsx`](src/components/ViewState.tsx).

Stato al 22 dicembre 2026: **nessuna schermata è collegata al backend** e nessuna azione finge un risultato. La sidebar dichiara `Non collegato` e le viste mostrano stati vuoti con causa e azione; le fixture sono dati inventati, con nomi generici, dietro un unico interruttore persistente e un unico marker. Il design system aggiornato è in [`docs/04-design-system.md`](../../docs/04-design-system.md).

## Comandi

```bash
pnpm install
pnpm dev          # http://127.0.0.1:5173
pnpm build
pnpm preview      # http://127.0.0.1:4173
pnpm typecheck
pnpm test
pnpm audit:css    # guardia: classi/regole/keyframes CSS non usati
pnpm verify       # typecheck + test + audit:css + build
```

Screenshot (con la preview attiva):

```bash
CHROMIUM_PATH=/usr/bin/chromium-browser pnpm screenshot
CHROMIUM_PATH=/usr/bin/chromium-browser pnpm screenshot:usage
CHROMIUM_PATH=/usr/bin/chromium-browser pnpm screenshot:conversation
CHROMIUM_PATH=/usr/bin/chromium-browser pnpm screenshot:providers
```

Lo script [`scripts/screenshot.mjs`](scripts/screenshot.mjs) apre la pagina in Chromium headless, verifica errori di console, segnala overflow e salva i quattro PNG in [`docs/screenshots/`](../../docs/screenshots). Per default attiva la **modalità esempio** via `sessionStorage` (`myagent.esempio=1`), così le schermate mostrano i dati di esempio e il marker; `--no-examples` (o `MYAGENT_EXAMPLES=0`) fotografa lo stato vuoto predefinito. In quel caso la schermata Conversazione non ha un thread e mostra lo stato vuoto.

| Comando | File | Dimensioni |
|---|---|---|
| `pnpm screenshot` | [`01-dashboard-preview.png`](../../docs/screenshots/01-dashboard-preview.png) | 1600×900 (Home) |
| `pnpm screenshot:usage` | [`02-settings-usage-preview.png`](../../docs/screenshots/02-settings-usage-preview.png) | 1600×1200 |
| `pnpm screenshot:conversation` | [`03-conversation-preview.png`](../../docs/screenshots/03-conversation-preview.png) | 1600×1000 |
| `pnpm screenshot:providers` | [`04-providers-preview.png`](../../docs/screenshots/04-providers-preview.png) | 1600×1000 |

La schermata di default dello script si chiama ancora `dashboard` (nome storico) e apre la Home `#/`. Provider e chiavi parte da 1600×1000 e allunga il viewport all'altezza reale del contenuto se serve. Lo script avvisa se il documento supera il viewport; la preview può essere servita da un altro URL con `MYAGENT_PREVIEW_URL`.

### Guardia CSS

`pnpm audit:css` esegue [`scripts/audit-css.mjs`](scripts/audit-css.mjs) (solo Node builtin) e fallisce se nei fogli di `src/styles/` restano regole con soli selettori di classe non referenziati, classi non usate o `@keyframes` mai richiamati. Le classi dinamiche BEM (`chat-tool__status--${status}`, `chat-msg--${role}`, `provider-dot--${tone}`, `view-state--${kind}`) sono riconosciute dai prefissi `--`/`__`; `is-active`, `is-selected` e gli altri stati vengono letti dalle stringhe nei template literal. `--verbose` elenca anche i prefissi dinamici e i selettori parzialmente morti; `--json` dà l'output strutturato; `--no-fail` esce con 0. È una guardia conservativa: non valuta i selettori di attributo né le classi costruite a runtime fuori dai template (da aggiungere a `KNOWN_DYNAMIC_CLASSES`); una classe citata solo in `:not(...)` risulta non usata. Stato attuale: **316 regole, 160 classi, 33 file sorgente TS/TSX, 0 regole morte, 0 classi non usate, 0 keyframes orfani**; prefissi dinamici: `chat-tool__status--*`, `chat-msg--*`, `provider-dot--*`, `view-state--*`.

## Sorgente dati e modalità esempio

La UI ha una macchina a tre stati in [`src/config/dataSource.ts`](src/config/dataSource.ts):

| Stato | Quando | Cosa mostra |
|---|---|---|
| `vuoto` | Default: nessun server collegato e «Mostra esempi» spento | Stato vuoto in ogni vista (causa + azione), sidebar senza thread, status `Non collegato` |
| `esempio` | L'utente attiva «Mostra esempi» | Fixture locali in Home/Conversazioni/Provider/Utilizzo + marker unico |
| `live` | Riservato a B1/B2, quando la connessione sarà `collegato` | Dati reali dal server locale (non ancora implementato) |

- **Controllo unico**: switch `Mostra esempi` nella sidebar (`role="switch"`, `aria-checked`, attivabile da tastiera), visibile su desktop e mobile (≥320px). Non esistono altri interruttori: gli stati vuoti hanno un pulsante contestuale `Apri gli esempi` che accende lo stesso stato.
- **Persistenza**: `sessionStorage` con chiave `myagent.esempio` (`"1"` quando attiva, rimossa quando spenta). Nessun segreto; la preferenza non sopravvive alla chiusura della sessione. Storage assente o non disponibile non rompe la UI (resta lo stato in memoria).
- **Marker unico**: `Modalità esempio: dati inventati.` (`role="note"`, icona ambra), nella sidebar sticky, quindi visibile su desktop e mobile in tutte le viste. Le vecchie note per schermata (`Dati di esempio…`, `Valori di esempio…`, `Conversazione di esempio…`) sono state rimosse.
- **Live onesto**: finché non esiste un client API, `connection` resta `non-collegato`; la sidebar mostra `Non collegato` (`role="status"`) e nessuna vista finge dati reali. Il provider accetta già una `connection` (`collegamento`, `collegato`, `riconnessione`, `errore`) e le etichette sono pronte.
- **Stati preparati**: ogni vista accetta `status?: "ready" | "loading" | "error" | "offline" | "permission"` e `onRetry?`; con uno stato diverso da `ready` mostra `PreparedViewState` (`ViewState`) al posto del contenuto, con causa e, per errore/offline, `Riprova`. Oggi nessuna chiamata reale li attiva: sono pronti per B1/B2 e coperti dai test.

## Schermate e rotte

| Schermata | Rotta hash | Stato vuoto predefinito | Con «Mostra esempi» |
|---|---|---|---|
| Home | `#/` | h1 `Nuova conversazione`, empty state `Nessuna conversazione ancora` (causa + `Apri gli esempi`), composer | Stesso composer + elenco `Conversazioni di esempio` (3 link) |
| Conversazioni | `#/conversations/<id>` | h1 `Conversazioni`, empty state `Nessuna conversazione ancora`, nessun composer | Chat a colonna singola: titolo, select (solo ≤760px), thread con tool call `<details>`, composer |
| Provider e chiavi | `#/providers` | h1 `Provider e chiavi`, intro, empty state `Nessun provider collegato` | 3 provider generici, 5 chiavi annidate, stato/causa in italiano, priorità/peso, spesa; nessun pulsante |
| Impostazioni > Utilizzo | `#/settings/usage` | h1 `Impostazioni`, h2 `Utilizzo e costi`, empty state `Nessun consumo da mostrare`; niente filtro/tabella | Costo stimato in evidenza, filtro 7/30/90 giorni, tabella con 5 `Modello di esempio N` |

- `#/conversations/<id>` apre il thread indicato solo con gli esempi attivi; senza esempi la vista è vuota e la sidebar non evidenzia thread. Con gli esempi, un id sconosciuto ricade sulla prima conversazione (in `App` e `ConversationView`). Un hash diverso da `#/conversations…`, `#/providers` o `#/settings…` apre la Home; `#/settings/anything` apre Impostazioni > Utilizzo.
- **Sidebar desktop (208px)**: brand `mYagent`; `Nuova conversazione` (`#/`); gruppo `Conversazioni` (vuoto: `Nessuna conversazione.`) o `Conversazioni di esempio` (3 link); pulsante `Cerca` con `kbd` `Ctrl K`; `Provider e chiavi`; `Impostazioni`; status `Non collegato`; marker della modalità esempio (se attiva); switch `Mostra esempi`.
- **Sidebar mobile ≤760px**: barra sticky a griglia su due righe (`--mobile-header-height: 105px`, 144px con il marker): brand, stato `Non collegato`, trigger `Cerca` (icona, 40×40) e icone delle sezioni; sotto, `Nuova conversazione` e switch `Mostra esempi`. Il gruppo `Conversazioni` è nascosto su mobile: i thread di esempio si raggiungono dalla Home (`Conversazioni di esempio`) e dal select `Conversazione` in chat (visibile solo ≤760px; su desktop il select è nascosto perché i thread sono in sidebar).
- **Palette (Ctrl/Cmd+K)**: 4 comandi reali — `Nuova conversazione`, `Conversazioni`, `Provider e chiavi`, `Impostazioni` (stesse destinazioni della navigazione); filtro su label/hint, frecce, Invio, `Esc`, focus all'opener; nessun «Pianificato». Senza esempi `Conversazioni` apre lo stato vuoto.
- **Skip link** `Vai al contenuto` primo nel DOM: porta il focus su `<main>` senza cambiare vista; ogni navigazione da sidebar/palette porta il focus su `main`. Con la palette aperta la shell è `inert`.
- In Impostazioni la sola sezione reale è `Utilizzo e costi`: `Altre sezioni in arrivo.` è stato rimosso e **non c'è una tab Provider**.
- Le schermate non realizzate (Plugin & skill, Agenti & team, Workflow, Android) non compaiono nella UI desktop.

## Cosa è collegato

**Nulla di reale lato UI.** [`services/myagentd`](../../services/myagentd) esiste con un primo nucleo testato e il client API TypeScript sta arrivando in parallelo in [`src/api`](src/api) (B1), ma nessuna schermata lo usa ancora. La dichiarazione di non collegamento è concentrata in due punti:

- Sidebar: status `Non collegato` (`role="status"`); con esempi attivi, marker `Modalità esempio: dati inventati.` (`role="note"`).
- Home e Conversazione: nota pre-azione `L'invio non è ancora collegato.`; dopo il submit, feedback inline `Non inviato: l'invio non è ancora collegato.` (`role="status"`).
- Stati vuoti di Home, Conversazioni, Provider e Utilizzo: ognuno spiega la causa (`mYagent non è ancora collegato a un server…`) e offre `Apri gli esempi`.

Niente `Dati di esempio`/`Valori di esempio` sparsi: la modalità esempio è uno stato unico.

### Come funzionano oggi le azioni locali

- **Navigazione**: link reali (`<a href="#/...">`), apribili anche in nuova scheda con Ctrl/Meta/Shift/Alt; il click semplice viene intercettato per aggiornare la vista e spostare il focus su `main`.
- **Palette**: `Ctrl/Cmd+K` apre, `Esc` chiude; combobox+listbox, filtro su label/hint, frecce con wrap, Invio, `Tab` sull'input, focus ripristinato, vuoto `Nessun risultato.`.
- **Home**: unico verbo `Invia` (non più `Avvia`); `Invio` invia e `Shift+Invio` va a capo; `Opzioni avanzate` chiuse di default e non montate nel DOM finché chiuse (`Pianificazione automatica` on, `Passaggi massimi` 1/2/3 default 2, `Revisione del piano` off, `Modalità di permesso` con default `workspace-write` e descrizione della voce scelta). `Invia` è disabilitato senza testo; con testo il submit mostra il feedback e **lascia la bozza nel campo**. Bozza e opzioni sono persistite in `sessionStorage` (`myagent.bozza.home`) e sopravvivono al cambio vista. Nessuna attività è inviata.
- **Conversazione**: `Invio` invia, `Shift+Invio` va a capo; `Invia` disabilitato se vuoto; il submit mostra il notice inline e **non** svuota il campo; bozza separata per thread in `sessionStorage` (`myagent.bozza.conversazione.<id>`) e conservata tra i cambi vista; il select `Conversazione` (solo mobile) cambia thread e aggiorna l'hash; il composer cresce fino a ~160px. Nessun menu slash (`/` non apre nulla).
- **Utilizzo**: `7 giorni`, `30 giorni`, `90 giorni` ricostruiscono la fixture (costo stimato, data, totali, tabella); il filtro è locale e riparte da 30 giorni uscendo. Con esempi spenti non ci sono filtro né tabella.
- **Provider e chiavi**: schermata **read-only**. Nessun pulsante, switch o azione (`Test connessione`, `Aggiungi chiave`, abilita/disabilita) e nessuna richiesta di rete; chiavi già mascherate, spesa come testo non barra.

Non aggiungere in questa fase pulsanti che fingano un risultato del backend.

## Fixture (solo modalità esempio)

| File | Contenuto | Usata da |
|---|---|---|
| [`src/preview/conversations.ts`](src/preview/conversations.ts) | 3 conversazioni (`usage-client`, `license-audit`, `provider-pool`) con risposte dichiarate `Risposta di esempio` / `Output di esempio`; tool call `Esempio di …` con stato `done`/`failed`, comando e output; nessun risultato celebrativo | Home (link), Conversazioni |
| [`src/preview/providers.ts`](src/preview/providers.ts) | 3 provider generici (`Provider di esempio A`, `Provider di esempio B`, `Provider locale di esempio`) con endpoint `.invalid`/locale e 5 chiavi mascherate `chiave-esempio-…`; stati, cause in italiano (`Troppe richieste: riprova tra 4 min.`, `La chiave non è più valida: va sostituita.`), priorità/peso, budget/spesa, `quotaGroup`; strategie `priorità`/`fissa`/`peso`/`a rotazione` | Provider e chiavi |
| [`src/preview/usage.ts`](src/preview/usage.ts) | 5 modelli generici `Modello di esempio 1…5` con richieste/input/output/cache/costo; totali per periodo (`7d`/`30d`/`90d`), moltiplicatori `0,24 / 1 / 2,75`, data finale fissa 20 dicembre 2026; nessun bucket giornaliero | Impostazioni > Utilizzo |

Tutte le fixture sono deterministiche, generiche e non effettuano chiamate di rete. I test [`src/test/fixtures.test.ts`](src/test/fixtures.test.ts) vietano espressioni come `Fatto:`, `N test superati`, `N pacchetti`, versioni inventate (`claude-sonnet`, `gpt-6`, `deepseek-v4`, `gemini-3`, `qwen3`) e chiavi/endpoint reali.

## Test e verifiche

- **26 test UI**: `src/test/App.test.tsx` (24) copre stato vuoto predefinito e assenza di fixture, controllo unico e unico marker, attivazione/disattivazione della modalità esempio in tutte le viste, persistenza `sessionStorage`, empty state con causa/azione, stati preparati (`loading`/`error`/`offline`/`permission` + `Riprova`), copy (`Invia` unico verbo, niente `Altre sezioni in arrivo.`, costo in evidenza, cause in italiano), bozze/opzioni persistenti, select solo come controllo del thread, deep link, palette, skip link e focus; `src/test/fixtures.test.ts` (2) presidia il contenuto delle fixture. In più ci sono i test del client API in `src/api/*.test.ts` (B1).
- `pnpm verify` → **verde**: typecheck, **64/64 test** (6 file: 24 App + 2 fixture + 38 client API), `audit:css` pulito, build. Build: CSS **39,77 kB** (gzip 9,61 kB), JS **261,33 kB** (gzip 80,94 kB); sorgenti CSS **2.503 righe** in 7 file.
- **Controllo Playwright ad hoc** (Chromium, preview `127.0.0.1:4173`, 8 larghezze × 4 rotte × 2 modalità = 64 caricamenti): **0 overflow orizzontale**, **0 gradienti**, **0 testi visibili <12px**, **0 target interattivi <40px** (esclusi i campi di testo), **0 errori di console**; marker visibile in modalità esempio a 320–1600px e assente senza esempi; `Non collegato`, `Cerca` e switch visibili anche a 320px; in Conversazione il select è visibile solo ≤760px e la vista entra nel viewport; nessuno scroll orizzontale della sidebar. Non è una suite CI versionata e non c'è visual regression.
- Deviazioni non verificate: audit axe, screen reader reali, zoom testo 200%, `forced-colors`; nessun test con utenti.
- Gli screenshot in [`docs/screenshots/`](../../docs/screenshots) sono PNG dell'app in esecuzione e vanno rigenerati con i comandi sopra dopo modifiche visive (default: modalità esempio).
- **Audit storici**: `ui-slop-audit`, `ui-copy-audit`, `ui-ia-audit`, `ui-interaction-audit`, `ui-deadcode-audit`, `ui-a11y-audit`, `ui-a11y-postfix` e `ui-final-audit` in [`docs/research/`](../../docs/research/README.md) descrivono la UI **precedente** (dashboard, drawer, Dettagli, 22 test): non sono lo stato corrente. Le critiche del giro precedente sono `ui-round2-critique.md`, `ui-round2-ux.md` e `ui-round2-final.md`.

## Brand sostituibile

[`src/config/brand.ts`](src/config/brand.ts) definisce solo `wordmark` (`mYagent`); la sidebar usa quel valore. Lo stato di connessione e le sue etichette (`Non collegato`, `Collegamento…`, `Collegato · locale`, `Riconnessione…`, `Errore di connessione`) vivono in [`src/config/dataSource.ts`](src/config/dataSource.ts). Titolo, description, theme-color e favicon stanno in [`index.html`](index.html). Gli asset [`public/brand/mark.svg`](public/brand/mark.svg) e [`public/brand/favicon.svg`](public/brand/favicon.svg) restano per branding e favicon: il favicon è referenziato in `index.html`, `mark.svg` non è montato nella UI (il vecchio `BrandMark` è stato eliminato). Sostituire asset e valori di `brand.ts` non richiede modifiche ai componenti.

## Cosa NON c'è più

Ondata A4 «onestà della UI» (22/12/2026):

- Fixture mostrate di default e note per schermata (`Dati di esempio · …`, `Valori di esempio · …`, `Conversazione di esempio · …`): sostituite da stato vuoto predefinito, switch `Mostra esempi` e marker unico.
- Contenuti inventati: `Fatto: … I test passano`, `12 test superati`, `42 pacchetti`, `36 superati · 2 falliti`, modelli `claude-sonnet-5-5`, `gpt-6-2-sol`, `deepseek-v4-1-flash`, `gemini-3-8-flash`, `qwen3-32b`, provider/endpoint/chiavi realistici (`Anthropic`, `OpenAI`, `Ollama`, `sk-ant-…`, `sk-proj-…`).
- `Avvia` in Home (ora `Invia` ovunque), `Altre sezioni in arrivo.`, nota `L'invio non è ancora collegato al server.` (ora `L'invio non è ancora collegato.`).
- Select del thread duplicato su desktop (ora solo ≤760px), target sotto i 40px (icone sidebar 30px, CTA 32px, range 24px, `Invia` 36px, select 32px, summary tool 28px, switch 20px), stato/Cerca/nascosti su mobile.

Ondata «strumento, non vetrina» (21/12/2026):

- Home dashboard: saluto «Bentornato.», data, `Da approvare`/`In corso`, metriche, orbite di team, workflow, pool provider, card di approvazione, righe di run e `Approva`/`Rifiuta` finti.
- Drawer `Nuova attività` e `NewTaskDrawer`, `Topbar`, `Toast`, `ApprovalsCard`, `ActiveRuns`, `BrandMark`, `src/preview/dashboard.ts`: **eliminati**, non più importati né stilati (CSS senza regole morte).
- Conversazione: `Dettagli` con `Budget`/`Piano`/`Contesto`/`Permessi`/`Avanzate` e ciclo automatico; selettore `Modello`; `Pausa`/`Riprendi`; `mYagent sta scrivendo…`; tool card con piano/loop inventati; menu slash (`/plan`, `/run`, `/status`, `/cost`, `/compact`, `/tools`, `/help`).
- Provider: card con azioni finte, banner «Anteprima locale» con elenco; il quarto provider DeepSeek non fa più parte della fixture.
- Utilizzo: grafico `Token per giorno`, KPI card, donut, barre impilate, legenda, footer della tabella; restano sintesi, filtro e tabella per modello.
- Ovunque: Newsreader (rimosso da `package.json`), topbar, badge `demo`, pillola `Anteprima UI`, nota «Dati di esempio · anteprima locale» in Home, toast.
- Storico dell'ondata precedente (ancora valido): voci pianificate in sidebar e palette, hint `Pianificato`, toast «pianificata», tab di Impostazioni cliccabili o pianificate, `+` duplicato, inspector sempre aperto.

## Limiti noti

- UI non collegata al backend: lo stato `live` non è raggiungibile; l'invio non parte, il select thread non carica nulla, il filtro Utilizzo non interroga il server. Gli stati `loading`/`error`/`offline`/`permission` sono implementati e testati ma nessuna chiamata reale li attiva ancora.
- Niente approvazioni o run in UI finché non c'è il backend; nessuna vista Memoria/Plugin/Skill/Workflow.
- `Apri gli esempi` accende la modalità esempio anche se la sorgente futura sarà `live`: quando arriverà il backend, gli esempi dovranno spegnersi all'arrivo del primo dato reale (previsto da B1/B2).
- Su mobile il gruppo delle conversazioni di esempio è nascosto nella barra (spazio a 320px): gli esempi si raggiungono da Home e dal select in Conversazione. La tabella Utilizzo nasconde `Cache` ≤620px e `Richieste` ≤460px (comportamento invariato).
- Nessun audit axe/screen reader; temi, colori e spaziature da rivedere a occhio umano; solo tema scuro; logo provvisorio non registrato. Nessun guscio Tauri compilato; Android copre solo onboarding + layer Ktor ([`docs/design/android.md`](../../docs/design/android.md)).
- La guardia CSS è conservativa (v. «Guardia CSS»); i controlli Playwright non sono versionati in CI.

## Prossimi passi

1. Collegare `ApiClient` + auth (B1/B2) e mappare la connessione reale (`collegamento`/`collegato`/`riconnessione`/`errore`) sulla sidebar e sugli stati di vista già pronti; spegnere gli esempi quando arrivano dati reali.
2. Conversazioni reali read-only (`GET /conversations`, `GET /messages`) con gli stati `loading`/`error`/`offline` e poi invio/streaming/stop; mantenere la modalità esempio separata e dichiarata.
3. Aggiungere il guscio Tauri 2 con capability minime, tray e notifiche.
4. Collegare Provider e chiavi all'admin listener locale (F-04): CRUD reale di provider/chiavi, test di connessione vero, chiamate/errori, rotazione e riattivazione esplicita e auditata; le chiavi restano nel backend e arrivano mascherate.
5. Nuove schermate (Plugin & Skill, Agenti & Team, Workflow, resto di Android), ognuna con screenshot e criteri di accettazione, più la revisione a occhio umano di temi, colori e spaziature.
