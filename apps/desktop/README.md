# mYagent Desktop — anteprima UI

Questa cartella contiene l'**anteprima reale** di Home, Conversazioni,
Provider e chiavi e Impostazioni > Utilizzo:

- React 19 + TypeScript + Vite.
- Design token caldi/scuri (Newsreader + Inter) in [`src/styles/tokens.css`](src/styles/tokens.css).
- Componenti riutilizzabili in [`src/components`](src/components).
- Fixture dichiaratamente dimostrative in [`src/preview/dashboard.ts`](src/preview/dashboard.ts),
  [`src/preview/usage.ts`](src/preview/usage.ts),
  [`src/preview/conversations.ts`](src/preview/conversations.ts) e
  [`src/preview/providers.ts`](src/preview/providers.ts).
- Test di rendering e interazione in [`src/test`](src/test).

Stato al 21 dicembre 2026 (commit `491b65e`): nessuna schermata è collegata al
backend e nessuna azione finge un risultato reale; ciò che non è collegato lo
dichiara inline, in una nota o con un toast. Il de-slop ha tolto voci
pianificate, menu slash, azioni Provider e badge demo sparsi (v. «Cosa NON c'è
più»). Il design system aggiornato è in
[`docs/04-design-system.md`](../../docs/04-design-system.md).

## Comandi

```bash
pnpm install
pnpm dev          # http://127.0.0.1:5173
pnpm build
pnpm preview      # http://127.0.0.1:4173
pnpm typecheck
pnpm test
pnpm audit:css    # guardia: classi/regole CSS non usate
```

Screenshot (con la preview attiva):

```bash
CHROMIUM_PATH=/usr/bin/chromium-browser pnpm screenshot
CHROMIUM_PATH=/usr/bin/chromium-browser pnpm screenshot:usage
CHROMIUM_PATH=/usr/bin/chromium-browser pnpm screenshot:conversation
CHROMIUM_PATH=/usr/bin/chromium-browser pnpm screenshot:providers
```

Lo script [`scripts/screenshot.mjs`](scripts/screenshot.mjs) apre la pagina in
Chromium headless, verifica errori di console e salva i quattro PNG in
[`docs/screenshots/`](../../docs/screenshots):

| Comando | File | Dimensioni |
|---|---|---|
| `pnpm screenshot` | [`01-dashboard-preview.png`](../../docs/screenshots/01-dashboard-preview.png) | 1600×900 |
| `pnpm screenshot:usage` | [`02-settings-usage-preview.png`](../../docs/screenshots/02-settings-usage-preview.png) | 1600×1200 |
| `pnpm screenshot:conversation` | [`03-conversation-preview.png`](../../docs/screenshots/03-conversation-preview.png) | 1600×1000 |
| `pnpm screenshot:providers` | [`04-providers-preview.png`](../../docs/screenshots/04-providers-preview.png) | 1600×1118 |

Home, Utilizzo e Conversazione usano un viewport fisso. Provider e chiavi parte
da 1600×1000 e allunga il viewport all'altezza reale del contenuto (1118) per
mostrare tutte le card senza scroll. Lo script avvisa se il documento supera
larghezza o altezza del viewport (la preview può essere servita anche da URL
`MYAGENT_PREVIEW_URL`).

### Guardia CSS

`pnpm audit:css` esegue [`scripts/audit-css.mjs`](scripts/audit-css.mjs) (solo
Node builtin, nessuna dipendenza) e fallisce se nei fogli di `src/styles/` ci
sono regole con soli selettori di classe non referenziati nei `.ts`/`.tsx` di
`src/`, classi non usate o `@keyframes` mai richiamati. Le classi dinamiche BEM
(`run-row--${tone}`, `provider-dot--${tone}`, …) sono riconosciute dal prefisso
`--`/`__`; `is-active`, `is-selected` e gli altri stati sono letti dalle
stringhe nei template literal. `--verbose` elenca anche i prefissi dinamici e i
selettori parzialmente morti; `--json` dà l'output strutturato.

È una guardia conservativa: non valuta i selettori di attributo (es.
`[class$="..."]`) né le classi costruite a runtime fuori dai template; se in
futuro servono, vanno aggiunte a `KNOWN_DYNAMIC_CLASSES` nello script. Una
classe citata solo dentro `:not(...)` risulta non usata. Stato attuale: 600
regole, 241 classi, 0 regole morte, 0 classi non usate, 0 keyframes orfani.

## Schermate e rotte

| Schermata | Rotta hash | Stato | Contenuto reale |
|---|---|---|---|
| Home | `#/` | Anteprima (fixture) | Inbox: `Da approvare` + `In corso`, righe non cliccabili, nota `Dati di esempio`; niente topbar |
| Conversazioni | `#/conversations/usage-client` | Anteprima (fixture) | Thread a due zone con `Dettagli` su richiesta; select Conversazione; composer; Pausa/Riprendi |
| Provider e chiavi | `#/providers` | Anteprima (fixture) | 3 card provider in sola lettura, 5 chiavi annidate mascherate; nessun pulsante né switch |
| Impostazioni > Utilizzo | `#/settings/usage` | Anteprima (fixture) | Riepilogo unico, grafico monocolore, tabella a 13px, filtro 7/30/90 giorni |

Dettagli di routing:

- `#/conversations/...` apre la schermata Conversazioni (la selezione del thread
  sta in un select, non nell'URL e non sopravvive al reload).
- Un hash diverso da `#/conversations…`, `#/providers` o `#/settings…` apre la
  Home.
- Non ci sono altre voci in sidebar né in palette: le schermate non realizzate
  (Plugin & skill, Agenti & team, Workflow, Android) non compaiono nella UI
  desktop e non esiste più un toast «pianificata».
- In Impostazioni la sola sezione reale è `Utilizzo`; `Generale, Autonomia,
  Notifiche, Server` sono elencate come testo non interattivo `In arrivo`.
  **Non c'è una tab Provider**: Provider e chiavi è una schermata top-level.

## Cosa è collegato

**Nulla di reale lato UI.** [`services/myagentd`](../../services/myagentd) esiste con un primo nucleo
testato, ma non c'è ancora un client API collegato. La modalità anteprima è
dichiarata in pochi punti mirati, non con badge sparsi:

- Home: nota a fondo pagina
  `Dati di esempio · anteprima locale, nessun server collegato.`; la riga di
  stato della sidebar mostra `Anteprima locale` e la versione `v0.1.0-preview`.
- Drawer `Nuova attività`: nota `Anteprima: l'invio non è collegato al server.`
- Conversazioni: notice inline dopo l'invio `Non inviato: l'invio non è ancora
  collegato.`; toast su Pausa/Riprendi che dichiara che nessun processo è stato
  fermato o riavviato.
- Impostazioni > Utilizzo: nota `Dati di esempio · nessun server collegato.`
  accanto al periodo.
- Provider e chiavi: nota unica `Anteprima · dati di esempio; la gestione reale
  non è collegata.`

### Come funzionano oggi le azioni locali

- **Navigazione**: sidebar con 4 link reali (`<a href="#/...">`, apribili anche
  in nuova scheda con Ctrl/Meta/Shift/Alt), trigger `Cerca` nella topbar (fuori
  dalla Home) e icona di ricerca nella Home aprono la palette; i comandi della
  palette navigano o aprono il drawer. Dopo la navigazione il focus va su
  `main`; lo skip link `Vai al contenuto` porta il focus su `main` senza
  cambiare vista.
- **Command palette**: 5 comandi reali — `Nuova attività` (Componi) e le 4 voci
  di navigazione (Apri). Filtro su label/hint, frecce, Invio, `Esc`; nessuna
  voce `Pianificato`. Mentre il drawer è aperto, `Ctrl/Cmd+K` è ignorato.
- **Approva / Rifiuta** (Home): aggiornano solo lo stato locale
  (`approvalDecision`) e mostrano `Decisione di esempio registrata · nessun comando
  eseguito.` più un toast; nessun comando parte e la decisione si perde al
  reload.
- **Nuova attività** (drawer): `Obiettivo` (max 4000 caratteri) + autonomia
  segmented `Manuale / Assistita / Autonoma` + `Opzioni avanzate` chiuse di
  default (`Pianificazione automatica`, `Passaggi massimi` 1/2/3, `Revisione del
  piano`). `Avvia attività` è disabilitato senza testo; con testo il drawer
  resta aperto, mostra il feedback `Anteprima: nessuna attività inviata.`
  (più ` Pianificazione automatica attiva.` se lo switch è on) e un toast con
  l'inizio dell'obiettivo. Nessuna attività è inviata al runtime.
- **Conversazione**: il select `Conversazione` cambia fixture e azzera bozza,
  pausa e notice; non c'è più un selettore Modello inerte; `Invia` (o Invio)
  mostra il notice inline e **non** svuota il campo;
  `Pausa`/`Riprendi` invertono lo stato locale e mostrano il toast; `Dettagli`
  apre/chiude il pannello locale con Budget, Piano, Contesto, Permessi e
  `Avanzate`. Nessun messaggio arriva al runtime. Non c'è menu slash.
- **Impostazioni > Utilizzo**: `Ultimi 7 giorni`, `Ultimi 30 giorni`,
  `Ultimi 90 giorni` ricostruiscono la fixture (riepilogo, grafico e tabella);
  il filtro non interroga un backend e riparte da 30 giorni uscendo dalla
  schermata.
- **Provider e chiavi**: schermata **read-only**. Non ci sono pulsanti, switch o
  azioni: nessun `Test connessione`, nessun `Aggiungi chiave`, nessun
  abilita/disabilita e nessuna richiesta di rete. Le chiavi sono già mascherate
  nella fixture e la spesa è testo, non una barra modificabile.

Non aggiungere in questa fase pulsanti che fingano un risultato del backend.

## Cosa NON c'è più

- Voci pianificate in sidebar e palette, hint `Pianificato`, toast «pianificata».
- Tab di Impostazioni cliccabili o pianificate; la tab `Provider` (Provider e
  chiavi si apre dalla sidebar o dalla palette).
- Menu slash del composer (`/plan`, `/run`, `/status`, `/cost`, `/compact`,
  `/tools`, `/help`), hint di tastiera nel composer, cronologia fissa a sinistra
  e inspector sempre aperto con run id, `Eventi`, `Loop annidati`, `Verifier` o
  `model_self_review`.
- Azioni Provider finte (`Test connessione`, `Aggiungi chiave`, interruttore
  abilita/disabilita), banner «Anteprima locale» con elenco e badge `dati demo`;
  il quarto provider DeepSeek non fa più parte della fixture.
- Badge `demo` sparsi in Home, drawer, Conversazione e Impostazioni; la pillola
  `Anteprima UI` della vecchia topbar.
- Nella Home: metriche, orbite di team, workflow, pool provider, barre di
  progresso e costi per riga, topbar e `+` duplicato.
- In Utilizzo: KPI card, donut, barre impilate a più colori, legenda e footer
  della tabella.
- I componenti orfani `MetricsRow`, `TeamOrbit`, `WorkflowCard`, `ProviderPool`
  e `lib/style.ts` sono stati eliminati; il CSS legacy non raggiunto è ancora in
  `app.css`.

## Fixture reali

| File | Contenuto | Usata da |
|---|---|---|
| [`src/preview/dashboard.ts`](src/preview/dashboard.ts) | `runs` (3 attività: `security-review`, `android-client`, `license-audit`), `runtime.status` (`Anteprima locale`), `approval` (agente, azione, comando, rischio) | Home, sidebar |
| [`src/preview/usage.ts`](src/preview/usage.ts) | 5 modelli, 3 periodi (`7d`/`30d`/`90d`, default `30d`), bucket giornalieri o da 3 giorni, `endDate` fissa al 20 dicembre 2026, note `Ogni barra = …` | Impostazioni > Utilizzo |
| [`src/preview/conversations.ts`](src/preview/conversations.ts) | 3 conversazioni (`usage-client` attiva, `license-audit` completata, `provider-pool` in pausa), piano, tool call, budget, contesto, permessi, loop | Conversazioni |
| [`src/preview/providers.ts`](src/preview/providers.ts) | 3 provider (Anthropic, OpenAI, Ollama locale) e 5 chiavi (2+2+1) con stato, mascheratura, priorità/peso, spesa, ultimo uso, quota; strategie `priorità`/`peso`/`a rotazione`; stati chiave `Operativa`/`In pausa`/`In quarantena` | Provider e chiavi |

Tutte le fixture sono deterministiche e non effettuano chiamate di rete.

## Test e verifiche

- **22 test Vitest** in [`src/test/App.test.tsx`](src/test/App.test.tsx):
  Home senza topbar con dati dichiarati, palette con 5 comandi e nessun
  `Pianificato`, approvazione locale, drawer (validazione, submit locale,
  opzioni avanzate, autopiano che disabilita Passaggi/Revisione, palette che non
  si impila), Impostazioni > Utilizzo raggiungibile solo da Impostazioni (nessun
  pulsante Provider/Generale), cambio range, Conversazione con Dettagli su
  richiesta, cambio thread, invio non collegato, nessun menu slash,
  Pausa/Riprendi, Provider e chiavi in sola lettura, palette che lo espone,
  navigazione come link, stato vuoto di `ActiveRuns`, descrizioni dei pulsanti
  disabilitati.
- `pnpm test` → 22/22 verdi; `pnpm typecheck` senza errori; `pnpm audit:css`
  pulito (21 dicembre 2026).
- Controlli Playwright sul preview: 0 overflow orizzontale sulle 4 rotte da 320
  a 1600px, 0 gradienti e 0 maiuscoletto nei computed style, testi sotto i 12px
  solo versione sidebar (11px), contatore drawer (11px) e `Esc` palette (11px);
  skip link e focus su `main` dopo la navigazione; 3 card e 5 chiavi Provider,
  0 pulsanti/switch; 5 opzioni in palette. Non sono una suite CI versionata e
  non c'è visual regression; nessun audit axe o screen reader reale.
- `pnpm audit:css` verifica che non restino classi, regole o keyframes CSS
  orfani (vedi «Guardia CSS»).
- Il cleanup CSS del 21 dicembre 2026 ha rimosso 191 regole morte (~1.154
  righe; sorgente CSS 5.632 → 4.268 righe, build CSS 78,8 → 60,6 KB) con 0
  differenze di computed style su 24 stati × 3 larghezze; restano regole legacy
  di `app.css` sovrascritte da `calm.css`, da consolidare in una fase successiva.
- Gli screenshot in [`docs/screenshots/`](../../docs/screenshots) sono PNG
  dell'app in esecuzione e vanno rigenerati con i comandi sopra dopo modifiche
  visive.

## Brand sostituibile

`src/config/brand.ts` è l'unico punto in cui sono definiti nome, wordmark,
tagline, versione e percorsi del logo. Gli asset sono in `public/brand/`.
Sostituirli non richiede modifiche ai componenti (`BrandMark` usa
`brand.logoUrl`; il favicon è referenziato in `index.html`).

## Prossimi passi

1. Generare il client TypeScript da
   [`docs/api/openapi.yaml`](../../docs/api/openapi.yaml) (Fase 4) quando il
   backend espone conversazioni/SSE reali; l'endpoint previsto per i consumi è
   `GET /api/v1/usage/summary`.
2. Introdurre un `ApiClient` con stato connesso/non connesso e collegare le
   schermate esistenti (Home, Utilizzo, Conversazione), mantenendo la modalità
   demo per lo sviluppo UI.
3. Aggiungere il guscio Tauri 2 con capability minime, tray e notifiche.
4. Collegare Provider e chiavi all'admin listener locale (F-04): CRUD reale di
   provider/chiavi, test di connessione vero, chiamate/errori, rotazione e
   riattivazione esplicita e auditata; le chiavi restano nel backend e arrivano
   mascherate.
5. Nuove schermate: Plugin & Skill, Agenti & Team, Workflow e il resto
   dell'app Android (oggi c'è lo scheletro onboarding senza rete), ognuna con
   screenshot e criteri di accettazione.
