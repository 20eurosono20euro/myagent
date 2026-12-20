# mYagent Desktop — anteprima UI

Questa cartella contiene la **prima anteprima reale** della dashboard desktop:

- React 19 + TypeScript + Vite.
- Design token viola/scuro in [`src/styles/tokens.css`](src/styles/tokens.css).
- Componenti riutilizzabili in [`src/components`](src/components).
- Fixture dichiaratamente dimostrativa in [`src/preview/dashboard.ts`](src/preview/dashboard.ts).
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
```

Lo script [`scripts/screenshot.mjs`](scripts/screenshot.mjs) apre la pagina in
Chromium headless, verifica overflow/errori di console e salva
`docs/screenshots/01-dashboard-preview.png`.

## Cosa è collegato

**Nulla di reale.** Non c'è ancora un client API né `myagentd`. La UI dichiara la
modalità demo in tre punti: badge nella topbar, riquadro runtime nella sidebar,
nota nel composer. Le azioni non collegate:

- le voci di navigazione pianificate mostrano un avviso, non una schermata finta;
- "Approva"/"Rifiuta" aggiornano solo lo stato locale e spiegano che nessun
  comando è stato eseguito;
- "Avvia attività" non invia nulla e chiude con un avviso.

Non aggiungere in questa fase pulsanti che fingano un risultato del backend.

## Brand sostituibile

`src/config/brand.ts` è l'unico punto in cui sono definiti nome, tagline,
versione e percorsi del logo. Gli asset sono in `public/brand/`. Sostituirli non
richiede modifiche ai componenti.

## Prossimi passi

1. Generare il client TypeScript da `docs/api/openapi.yaml` (Fase 4).
2. Introdurre un `ApiClient` con stato connesso/non connesso e rimuovere la fixture
   demo dal percorso di produzione.
3. Aggiungere il guscio Tauri 2 con capability minime, tray e notifiche.
4. Schermata Conversazione, poi Provider/Chiavi, con screenshot di ogni
   iterazione.
