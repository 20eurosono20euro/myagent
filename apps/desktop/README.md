# mYagent Desktop — anteprima UI

Anteprima reale della UI desktop dopo la terza ondata «strumento, non vetrina» (round 2 anti-AI-slop): **Home** (nuova conversazione con composer inline), **Conversazioni** (chat a colonna singola), **Provider e chiavi** (lista read-only) e **Impostazioni > Utilizzo** (documento).

- React 19 + TypeScript + Vite.
- Design token caldi/scuri con **solo Inter** per titoli e testo e **JetBrains Mono** per il codice in [`src/styles/tokens.css`](src/styles/tokens.css); Newsreader non è più una dipendenza.
- Componenti in [`src/components`](src/components); rotte e comandi in [`src/config/navigation.ts`](src/config/navigation.ts).
- Fixture dimostrative in [`src/preview/conversations.ts`](src/preview/conversations.ts), [`src/preview/providers.ts`](src/preview/providers.ts) e [`src/preview/usage.ts`](src/preview/usage.ts); test in [`src/test`](src/test).

Stato al 21 dicembre 2026 (working tree su `2b484a9`): **nessuna schermata è collegata al backend** e nessuna azione finge un risultato; ciò che non è collegato lo dichiara inline o in una nota. Il design system aggiornato è in [`docs/04-design-system.md`](../../docs/04-design-system.md); le critiche indipendenti che fondano questa ondata sono [`ui-round2-critique.md`](../../docs/research/ui-round2-critique.md) e [`ui-round2-ux.md`](../../docs/research/ui-round2-ux.md).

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

Lo script [`scripts/screenshot.mjs`](scripts/screenshot.mjs) apre la pagina in Chromium headless, verifica errori di console, segnala overflow e salva i quattro PNG in [`docs/screenshots/`](../../docs/screenshots):

| Comando | File | Dimensioni |
|---|---|---|
| `pnpm screenshot` | [`01-dashboard-preview.png`](../../docs/screenshots/01-dashboard-preview.png) | 1600×900 (Home) |
| `pnpm screenshot:usage` | [`02-settings-usage-preview.png`](../../docs/screenshots/02-settings-usage-preview.png) | 1600×1200 |
| `pnpm screenshot:conversation` | [`03-conversation-preview.png`](../../docs/screenshots/03-conversation-preview.png) | 1600×1000 |
| `pnpm screenshot:providers` | [`04-providers-preview.png`](../../docs/screenshots/04-providers-preview.png) | 1600×1000 |

La schermata di default dello script si chiama ancora `dashboard` (nome storico) e apre la Home `#/`. Provider e chiavi parte da 1600×1000 e allunga il viewport all'altezza reale del contenuto se serve; il PNG attuale è 1600×1000. Lo script avvisa se il documento supera il viewport; la preview può essere servita da un altro URL con `MYAGENT_PREVIEW_URL`.

### Guardia CSS

`pnpm audit:css` esegue [`scripts/audit-css.mjs`](scripts/audit-css.mjs) (solo Node builtin) e fallisce se nei fogli di `src/styles/` restano regole con soli selettori di classe non referenziati, classi non usate o `@keyframes` mai richiamati. Le classi dinamiche BEM (`chat-tool__status--${status}`, `chat-msg--${role}`, `provider-dot--${tone}`) sono riconosciute dai prefissi `--`/`__`; `is-active`, `is-selected` e gli altri stati vengono letti dalle stringhe nei template literal. `--verbose` elenca anche i prefissi dinamici e i selettori parzialmente morti; `--json` dà l'output strutturato; `--no-fail` esce con 0. È una guardia conservativa: non valuta i selettori di attributo né le classi costruite a runtime fuori dai template (da aggiungere a `KNOWN_DYNAMIC_CLASSES`); una classe citata solo in `:not(...)` risulta non usata. Stato attuale: **287 regole, 140 classi, 16 file sorgente TS/TSX, 0 regole morte, 0 classi non usate, 0 keyframes orfani**; prefissi dinamici: `chat-tool__status--*`, `chat-msg--*`, `provider-dot--*`.

## Schermate e rotte

| Schermata | Rotta hash | Stato | Contenuto reale |
|---|---|---|---|
| Home | `#/` | Anteprima (fixture) | `StartView` «Nuova conversazione»: composer inline, `Opzioni avanzate` chiuse, `Avvia`, nota di non collegamento; niente inbox né topbar |
| Conversazioni | `#/conversations/<id>` | Anteprima (fixture) | Chat a colonna singola: select thread, messaggi, tool call `<details>`, composer; nessun Dettagli/Budget/Pausa |
| Provider e chiavi | `#/providers` | Anteprima (fixture) | Lista read-only: 3 provider, 5 chiavi annidate con stato, priorità/peso, spesa; nessun pulsante né switch |
| Impostazioni > Utilizzo | `#/settings/usage` | Anteprima (fixture) | Documento: sintesi, filtro 7/30/90 giorni, tabella per modello, nota di esempio; nessun grafico |

- `#/conversations/<id>` apre il thread indicato (l'id è nell'URL); `#/conversations` o un id sconosciuto ricadono sulla prima conversazione (coerentemente in `App` e `ConversationView`). Il select `Conversazione` aggiorna l'hash e azzera bozza e avviso. Un hash diverso da `#/conversations…`, `#/providers` o `#/settings…` apre la Home; `#/settings/anything` apre Impostazioni > Utilizzo.
- **Sidebar 208px**: brand testuale `mYagent`; `Nuova conversazione` (`#/`); gruppo «Conversazioni di esempio» con i 3 thread della fixture; pulsante `Cerca` con `kbd` `Ctrl K`; `Provider e chiavi`; `Impostazioni`; stato `role="status"` `Non collegato`. Nessuna topbar globale, nessun drawer.
- **Mobile ≤760px**: barra orizzontale sticky di 49px con brand, `Nuova conversazione` e icone delle sezioni; gruppo conversazioni, trigger `Cerca` e stato sono nascosti. La palette resta su `Ctrl K`.
- **Palette (Ctrl/Cmd+K)**: 4 comandi reali — `Nuova conversazione`, `Conversazioni`, `Provider e chiavi`, `Impostazioni` (stesse destinazioni della navigazione); filtro su label/hint, frecce, Invio, `Esc`, focus all'opener; nessun «Pianificato».
- **Skip link** `Vai al contenuto` primo nel DOM: porta il focus su `<main>` senza cambiare vista; ogni navigazione da sidebar/palette porta il focus su `main`. Con la palette aperta la shell è `inert`.
- Le schermate non realizzate (Plugin & skill, Agenti & team, Workflow, Android) non compaiono nella UI desktop. In Impostazioni la sola sezione reale è `Utilizzo`, seguita da `Altre sezioni in arrivo.`; **non c'è una tab Provider**.

## Cosa è collegato

**Nulla di reale lato UI.** [`services/myagentd`](../../services/myagentd) esiste con un primo nucleo testato, ma non c'è ancora un client API collegato. La modalità anteprima è dichiarata in pochi punti mirati, non con badge sparsi:

- Sidebar: stato `Non collegato` (`role="status"`) e gruppo `Conversazioni di esempio`.
- Home: nota pre-azione `L'invio non è ancora collegato al server.`; dopo il submit, feedback inline `Non inviato: l'invio non è ancora collegato.`
- Conversazione: dopo l'invio, `Non inviato: l'invio non è ancora collegato.` (`role="status"`); nota `Conversazione di esempio · nessun server collegato.` sotto il titolo (visibile anche su mobile).
- Impostazioni > Utilizzo: `Valori di esempio · nessun server collegato.`
- Provider e chiavi: `Dati di esempio · la gestione reale non è ancora collegata.` (`role="note"`).

### Come funzionano oggi le azioni locali

- **Navigazione**: link reali (`<a href="#/...">`), apribili anche in nuova scheda con Ctrl/Meta/Shift/Alt; il click semplice viene intercettato per aggiornare la vista e spostare il focus su `main`.
- **Palette**: `Ctrl/Cmd+K` apre, `Esc` chiude; combobox+listbox, filtro su label/hint, frecce con wrap, Invio, `Tab` sull'input, focus ripristinato, vuoto `Nessun risultato.`.
- **Home**: textarea `Cosa deve fare mYagent` (max 4000), `Invio` invia e `Shift+Invio` va a capo; `Opzioni avanzate` chiuse di default e non montate nel DOM finché chiuse (`Pianificazione automatica` on, `Passaggi massimi` 1/2/3 default 2, `Revisione del piano` off, `Modalità di permesso` (`Sola lettura` / `Scrittura nel progetto` default / `Accesso completo` / `Revisione automatica`, con descrizione della voce scelta).) `Avvia` è disabilitato senza testo; con testo il submit mostra il feedback e **lascia la bozza nel campo**. Nessuna attività è inviata.
- **Conversazione**: `Invio` invia, `Shift+Invio` va a capo; `Invia` disabilitato se vuoto; il submit mostra il notice inline e **non** svuota il campo. Il select `Conversazione` cambia thread e aggiorna l'hash; il composer cresce fino a ~160px. Nessun menu slash (`/` non apre nulla).
- **Utilizzo**: `7 giorni`, `30 giorni`, `90 giorni` ricostruiscono la fixture (sintesi, data, tabella); il filtro è locale e riparte da 30 giorni uscendo.
- **Provider e chiavi**: schermata **read-only**. Nessun pulsante, switch o azione (`Test connessione`, `Aggiungi chiave`, abilita/disabilita) e nessuna richiesta di rete; chiavi già mascherate, spesa come testo non barra.

Non aggiungere in questa fase pulsanti che fingano un risultato del backend.

## Cosa NON c'è più

Ondata «strumento, non vetrina» (21/12/2026):

- Home dashboard: saluto «Bentornato.», data, `Da approvare`/`In corso`, metriche, orbite di team, workflow, pool provider, card di approvazione, righe di run e `Approva`/`Rifiuta` finti.
- Drawer `Nuova attività` e `NewTaskDrawer`, `Topbar`, `Toast`, `ApprovalsCard`, `ActiveRuns`, `BrandMark`, `src/preview/dashboard.ts`: **eliminati**, non più importati né stilati (CSS senza regole morte).
- Conversazione: `Dettagli` con `Budget`/`Piano`/`Contesto`/`Permessi`/`Avanzate` e ciclo automatico; selettore `Modello`; `Pausa`/`Riprendi`; `mYagent sta scrivendo…`; tool card con piano/loop inventati; menu slash (`/plan`, `/run`, `/status`, `/cost`, `/compact`, `/tools`, `/help`).
- Provider: card con azioni finte, banner «Anteprima locale» con elenco; il quarto provider DeepSeek non fa più parte della fixture.
- Utilizzo: grafico `Token per giorno`, KPI card, donut, barre impilate, legenda, footer della tabella; restano sintesi, filtro e tabella per modello.
- Ovunque: Newsreader (rimosso da `package.json`), topbar, badge `demo`, pillola `Anteprima UI`, nota «Dati di esempio · anteprima locale» in Home, toast.
- Storico dell'ondata precedente (ancora valido): voci pianificate in sidebar e palette, hint `Pianificato`, toast «pianificata», tab di Impostazioni cliccabili o pianificate, `+` duplicato, inspector sempre aperto.

## Fixture reali

| File | Contenuto | Usata da |
|---|---|---|
| [`src/preview/conversations.ts`](src/preview/conversations.ts) | 3 conversazioni (`usage-client`, `license-audit`, `provider-pool`) con `{id, title, messages, toolCalls}`; tool call `file`/`shell` con stato `done`/`failed`, comando e output | Home (link), Conversazioni |
| [`src/preview/providers.ts`](src/preview/providers.ts) | 3 provider (Anthropic, OpenAI, Ollama locale) e 5 chiavi (2+2+1) con stato, mascheratura `sk-…`, priorità/peso, budget/spesa, `stateNote`, `quotaGroup`; strategie `priorità`/`sticky`/`peso`/`a rotazione` | Provider e chiavi |
| [`src/preview/usage.ts`](src/preview/usage.ts) | 5 modelli con richieste/input/output/cache/costo; totali per periodo (`7d`/`30d`/`90d`), moltiplicatori `0,24 / 1 / 2,75`, data finale fissa 20 dicembre 2026; nessun bucket giornaliero | Impostazioni > Utilizzo |

Tutte le fixture sono deterministiche e non effettuano chiamate di rete.

## Test e verifiche

- **17 test Vitest** in [`src/test/App.test.tsx`](src/test/App.test.tsx): Home con composer inline e senza dashboard (`Bentornato.`, `Da approvare`, `In corso` assenti), link sidebar con conversazioni di esempio, palette con 4 comandi e focus ripristinato, bozza conservata dopo l'invio, opzioni avanzate (switch, select, modalità di permesso, disabilitazione), `Ctrl+K`, Impostazioni > Utilizzo senza tab finte, cambio range, conversazione senza pannelli finti, cambio thread con hash, deep link, invio non collegato, nessun menu slash, Provider e chiavi read-only, navigazione da palette con focus su `main`, ritorno alla Home, skip link che non cambia vista.
- `pnpm test` → **17/17 verdi**; `pnpm typecheck` e `pnpm build` senza errori; `pnpm audit:css` pulito (21 dicembre 2026). Build: CSS **36,24 kB** (gzip 9,12 kB), JS 252,02 kB (gzip 78,50 kB); sorgenti CSS 2.241 righe in 7 file.
- Playwright/Chromium sulle 4 rotte a **320/768/1440px**: **0 overflow orizzontale**, **0 gradienti**, **0 testi visibili sotto i 12px**, **0 errori console**. Home a 1440: 17 elementi con testo proprio esclusi gli `sr-only` (erano 32) e 53 nodi escludendo SVG e `sr-only` (erano 86). Non è una suite CI versionata; nessuna visual regression, nessun audit axe o screen reader reale.
- Gli screenshot in [`docs/screenshots/`](../../docs/screenshots) sono PNG dell'app in esecuzione e vanno rigenerati con i comandi sopra dopo modifiche visive.
- **Audit storici**: `ui-slop-audit`, `ui-copy-audit`, `ui-ia-audit`, `ui-interaction-audit`, `ui-deadcode-audit`, `ui-a11y-audit`, `ui-a11y-postfix`, `ui-final-audit` in [`docs/research/`](../../docs/research/README.md) descrivono la UI **precedente** (dashboard, drawer, Dettagli, 22 test): non sono lo stato corrente. Le critiche di questo giro sono `ui-round2-critique.md` e `ui-round2-ux.md`.

## Brand sostituibile

[`src/config/brand.ts`](src/config/brand.ts) definisce `wordmark` (`mYagent`) e `previewStatus` (`Non collegato`); la sidebar usa solo questi due valori. Titolo, description, theme-color e favicon stanno in [`index.html`](index.html). Gli asset [`public/brand/mark.svg`](public/brand/mark.svg) e [`public/brand/favicon.svg`](public/brand/favicon.svg) restano per branding e favicon: il favicon è referenziato in `index.html`, `mark.svg` non è montato nella UI (il vecchio `BrandMark` è stato eliminato). Sostituire asset e valori di `brand.ts` non richiede modifiche ai componenti.

## Limiti noti

- UI non collegata al backend: dati di esempio; l'invio non parte, il select thread non carica nulla, il filtro Utilizzo non interroga il server.
- Nessuno stato di loading, errore o offline; nessuno stato vuoto reale (solo `Nessun risultato.` in palette). Niente approvazioni o run in UI finché non c'è il backend.
- Difetti noti: il select del thread duplica la sidebar su desktop; bozza e opzioni Home non sopravvivono al cambio vista; ≤760px gruppo conversazioni, `Cerca` e stato sono nascosti.
- Nessun audit axe/screen reader; temi, colori e spaziature da rivedere a occhio umano; solo tema scuro; logo provvisorio non registrato. Nessun guscio Tauri compilato; Android copre solo onboarding + layer Ktor ([`docs/design/android.md`](../../docs/design/android.md)).
- La guardia CSS è conservativa (v. «Guardia CSS»); i controlli Playwright non sono versionati in CI.

## Prossimi passi

1. Generare il client TypeScript da [`docs/api/openapi.yaml`](../../docs/api/openapi.yaml) (Fase 4) quando il backend espone conversazioni/SSE reali; l'endpoint previsto per i consumi è `GET /api/v1/usage/summary`.
2. Introdurre un `ApiClient` con stato connesso/non connesso e collegare le schermate esistenti (Home, Conversazione, Utilizzo, Provider e chiavi), scrivendo prima stati vuoti/errore/loading e mantenendo la modalità esempio.
3. Aggiungere il guscio Tauri 2 con capability minime, tray e notifiche.
4. Collegare Provider e chiavi all'admin listener locale (F-04): CRUD reale di provider/chiavi, test di connessione vero, chiamate/errori, rotazione e riattivazione esplicita e auditata; le chiavi restano nel backend e arrivano mascherate.
5. Nuove schermate (Plugin & Skill, Agenti & Team, Workflow, resto di Android), ognuna con screenshot e criteri di accettazione, più la revisione a occhio umano di temi, colori e spaziature.
