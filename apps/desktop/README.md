# mYagent Desktop — anteprima UI

Questa cartella contiene l'**anteprima reale** di Panoramica, Impostazioni > Usage,
Conversazione e Provider & chiavi:

- React 19 + TypeScript + Vite.
- Design token caldi/scuri (Newsreader + Inter) in [`src/styles/tokens.css`](src/styles/tokens.css).
- Componenti riutilizzabili in [`src/components`](src/components).
- Fixture dichiaratamente dimostrative in [`src/preview/dashboard.ts`](src/preview/dashboard.ts),
  [`src/preview/usage.ts`](src/preview/usage.ts),
  [`src/preview/conversations.ts`](src/preview/conversations.ts) e
  [`src/preview/providers.ts`](src/preview/providers.ts).
- Test di rendering e interazione in [`src/test`](src/test).

## Comandi

```bash
pnpm install
pnpm dev          # http://127.0.0.1:5173
pnpm build
pnpm preview      # http://127.0.0.1:4173
pnpm typecheck
pnpm test
```

Screenshot (con la preview attiva):

```bash
CHROMIUM_PATH=/usr/bin/chromium-browser pnpm screenshot
CHROMIUM_PATH=/usr/bin/chromium-browser pnpm screenshot:usage
CHROMIUM_PATH=/usr/bin/chromium-browser pnpm screenshot:conversation
CHROMIUM_PATH=/usr/bin/chromium-browser pnpm screenshot:providers
```

Lo script [`scripts/screenshot.mjs`](scripts/screenshot.mjs) apre la pagina in
Chromium headless, verifica overflow/errori di console e salva
`docs/screenshots/01-dashboard-preview.png`, con `--screen usage`
`docs/screenshots/02-settings-usage-preview.png`, con `--screen conversation`
`docs/screenshots/03-conversation-preview.png` e con `--screen providers`
`docs/screenshots/04-providers-preview.png`. Dashboard (1600×900), Usage
(1600×1200) e Conversazione (1600×1000) hanno un viewport fisso; Provider &
chiavi parte da 1600×1000 e allunga il viewport all'altezza reale del contenuto
(1600×1308) per mostrare tutte le card senza scroll.

## Schermate e rotte

| Schermata | Rotta hash | Stato |
|---|---|---|
| Panoramica | `#/` | Anteprima (demo) |
| Conversazioni | `#/conversations/usage-client` | Anteprima (demo) |
| Provider & chiavi | `#/providers` | Anteprima (demo) |
| Impostazioni > Usage | `#/settings/usage` | Anteprima (demo) |

Le altre voci della sidebar e del command palette sono pianificate e mostrano un
avviso.

## Cosa è collegato

**Nulla di reale lato UI.** `services/myagentd` esiste con un primo nucleo
testato, ma non c'è ancora un client API collegato. La UI dichiara la modalità
demo dove compaiono dati o azioni: badge `dati demo` nelle schermate, riga
runtime nella sidebar e note di anteprima locali (Panoramica, composer, Usage,
Conversazione, Provider & chiavi). Le azioni non collegate:

- le voci di navigazione pianificate mostrano un avviso, non una schermata finta;
- "Approva"/"Rifiuta" aggiornano solo lo stato locale e spiegano che nessun
  comando è stato eseguito;
- "Avvia attività" non invia nulla, lascia il composer aperto e mostra un avviso;
- Conversazione: invio, stop/riprendi, menu slash e selettore modello agiscono
  solo sull'anteprima e lo dichiarano; nessun messaggio arriva al runtime;
- Impostazioni > Usage mostra dati sintetici; il filtro 7g/30g/90g aggiorna solo
  la fixture, non interroga un backend. La tab Provider di Impostazioni apre la
  schermata Provider & chiavi; le altre tab sono pianificate.
- Provider & chiavi mostra quattro provider demo (Anthropic, OpenAI, DeepSeek,
  Ollama locale) con le chiavi annidate e mascherate. «Test connessione»,
  «Aggiungi chiave» e l'interruttore abilitato/disabilitato agiscono solo sullo
  stato locale della schermata e lo dichiarano con toast e nota: nessuna
  richiesta parte verso i provider, nessuna chiave viene creata o salvata e lo
  stato non sopravvive al cambio schermata. Le chiavi demo aggiunte non hanno
  budget né tetto.

Non aggiungere in questa fase pulsanti che fingano un risultato del backend.

## Brand sostituibile

`src/config/brand.ts` è l'unico punto in cui sono definiti nome, tagline,
versione e percorsi del logo. Gli asset sono in `public/brand/`. Sostituirli non
richiede modifiche ai componenti.

## Prossimi passi

1. Generare il client TypeScript da `docs/api/openapi.yaml` (Fase 4) quando il
   backend espone conversazioni/SSE reali.
2. Introdurre un `ApiClient` con stato connesso/non connesso e collegare le
   schermate, mantenendo la modalità demo per lo sviluppo UI.
3. Aggiungere il guscio Tauri 2 con capability minime, tray e notifiche.
4. Prossime schermate: Plugin & Skill, Agenti & Team, Workflow, con screenshot
   di ogni iterazione.
5. Collegare Provider & chiavi all'admin listener locale (F-04): CRUD reale di
   provider/chiavi, test di connessione vero, errori e chiamate, riattivazione
   esplicita e auditata; le chiavi restano nel backend e arrivano mascherate.
