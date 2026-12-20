# mYagent Desktop — anteprima UI

Questa cartella contiene l'**anteprima reale** di Panoramica, Impostazioni > Usage
e Conversazione:

- React 19 + TypeScript + Vite.
- Design token caldi/scuri (Newsreader + Inter) in [`src/styles/tokens.css`](src/styles/tokens.css).
- Componenti riutilizzabili in [`src/components`](src/components).
- Fixture dichiaratamente dimostrative in [`src/preview/dashboard.ts`](src/preview/dashboard.ts),
  [`src/preview/usage.ts`](src/preview/usage.ts) e
  [`src/preview/conversations.ts`](src/preview/conversations.ts).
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
```

Lo script [`scripts/screenshot.mjs`](scripts/screenshot.mjs) apre la pagina in
Chromium headless, verifica overflow/errori di console e salva
`docs/screenshots/01-dashboard-preview.png`, con `--screen usage`
`docs/screenshots/02-settings-usage-preview.png` e con `--screen conversation`
`docs/screenshots/03-conversation-preview.png`.

## Cosa è collegato

**Nulla di reale lato UI.** `services/myagentd` esiste con un primo nucleo
testato, ma non c'è ancora un client API collegato. La UI dichiara la modalità
demo in tre punti: badge nella topbar, riquadro runtime nella sidebar, nota nel
composer. Le azioni non collegate:

- le voci di navigazione pianificate mostrano un avviso, non una schermata finta;
- "Approva"/"Rifiuta" aggiornano solo lo stato locale e spiegano che nessun
  comando è stato eseguito;
- "Avvia attività" non invia nulla, lascia il composer aperto e mostra un avviso;
- Conversazione: invio, stop/riprendi, menu slash e selettore modello agiscono
  solo sull'anteprima e lo dichiarano; nessun messaggio arriva al runtime;
- Impostazioni > Usage mostra dati sintetici; il filtro 7g/30g/90g aggiorna solo
  la fixture, non interroga un backend. Le altre tab di Impostazioni sono
  pianificate.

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
4. Prossime schermate: Provider/Chiavi, Plugin & Skill, Agenti & Team, Workflow,
   con screenshot di ogni iterazione.
