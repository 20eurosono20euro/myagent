# Audit "AI slop" visivo — UI desktop

> **Data:** 21 dicembre 2026 · **Perimetro:** Panoramica, Impostazioni > Usage, Conversazione, drawer "Nuova attività", command palette (Ctrl K).
> **Baseline misurata:** preview su `http://127.0.0.1:4173`, build `dist` del 21/12 00:18 (`index-CGijzYLm.js`, `index-vin5XOPQ.css`), che include `e7fac02`, `bc936c0`, `d30cc4f`. Le modifiche non committate in corso (`ProviderView`) non sono incluse.
> **Metodo:** Playwright/Chromium a 1440×900 (più 1280×800, 1024×768, 820×900), conteggio dei nodi visibili e `getComputedStyle`. Nessuna vision delle immagini: il giudizio viene da DOM, computed style, misure e codice.
> **Fonti codice:** [calm.css](../../apps/desktop/src/styles/calm.css), [settings.css](../../apps/desktop/src/styles/settings.css), [conversation.css](../../apps/desktop/src/styles/conversation.css), [app.css](../../apps/desktop/src/styles/app.css), [UsageSection.tsx](../../apps/desktop/src/components/UsageSection.tsx), [ConversationView.tsx](../../apps/desktop/src/components/ConversationView.tsx), [NewTaskDrawer.tsx](../../apps/desktop/src/components/NewTaskDrawer.tsx), [CommandPalette.tsx](../../apps/desktop/src/components/CommandPalette.tsx), [04-design-system.md](../04-design-system.md), [ui-ia-audit.md](./ui-ia-audit.md).

## 0. Verdetto

- **La home è a metà strada.** 0 ombre, 0 gradienti, 0 animazioni, titoli Newsreader, superfici calde. Restano: micro-testo ovunque, due CTA per la stessa cosa, topbar ridondante, righe attività con 6 dati ciascuna, note "demo" ripetute.
- **Usage e Conversazione sono state toccate solo in superficie.** Non è un'impressione: là il 10px è il corpo del testo (74 nodi su Usage, 75 su Conversazione, 26 in palette), gli header tornano uppercase, i colori dei grafici sono ancora quelli di Tailwind, il viola `rgb(139,92,246)` è ancora il colore di selezione, icone e badge.
- **Il design system è già la regola giusta; la UI la viola.** La tabella Tipografia di [04-design-system.md](../04-design-system.md) chiede base 14px, testi operativi ≥12px, metadati ≥11px, niente uppercase con tracking, un solo accento, niente glow. Misurato: testo ≥14px su 8/46 elementi in home, 12/130 in Usage, 4/111 in Conversazione.
- **Lo "stile AI" residuo non è più il gradiente: è l'etichettatura.** KPI colorati, donut, badge, "eyebrow", mono a 10px e nomi interni (`Loop annidati`, `Verifier`, `run_demo_*`, `model_self_review · replan`) esposti come se fossero UI.
- **Debito vecchio:** 4 componenti orfani (362 righe TSX), 107/466 classi CSS morte (23%; in `app.css` 103/226 = 46%), 5.781 righe di CSS per 3 schermate con `calm.css` che sovrascrive gli altri fogli. Conteggio completo in [ui-deadcode-audit.md](./ui-deadcode-audit.md).

## 1. Numeri misurati (1440×900, build servito)

| Schermata | nodi vis. | bottoni | SVG | box* | testi | fs mediana | <12px | ≥14px | ombre | grad. | colori bg | uppercase | alto doc |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Home `#/` | 128 | 8 | 11 | 8 | 46 | 11,5px | 24 | 8 | 0 | 0 | 11 | 0 | 900 |
| Usage `#/settings/usage` | 532 | 14 | 16 | 17 | 130 | 10px | 104 | 12 | 41 | 1 | 19 | 9 | 1.175 |
| Conversazione `#/conversations/usage-client` | 308 | 10 | 26 | 18 | 111 | 10px | 100 | 4 | 5 | 0 | 23 | 5 | 900 |

\*box = nodi visibili con raggio ≥4px, sfondo o bordo, e figli (proxy di card, chip, input). A 1024×768: home 1.043, Usage 1.626; la conversazione nasconde l'inspector solo sotto i 1170px e resta a 3 colonne `228px 578px 306px` a 1440.

| Overlay (scope interno) | nodi | bottoni | testi | ≤11px | uppercase | misura | note |
|---|---|---|---|---|---|---|---|
| Drawer "Nuova attività" | 77 | 8 | 29 | 26 | 0 | 490×900 | `scrollHeight` 940: 40px da scorrere; 4 badge "demo" |
| Palette Ctrl K | 126 | 11 | 37 | 26 (a 10px) | 11 | 630×486 | 11 voci, 7 "Pianificato"; 15 SVG; footer a 10px |

Scale di font distinte: 11 in home, 12 in Usage, 10 in Conversazione (incluso `10,35px` da `.chat-inline-code`). Raggi diversi: 7 in home, 8 in Usage, 12 in Conversazione (4–16px, 50%, 999px). Colori di testo distinti: 9 / 7 / 9.

**Già pulito:** home senza ombre né gradienti; conversazione senza gradienti vivi; le uniche animazioni sono 3 `spin`; pannelli piatti con raggio 14px e bordo `rgba(243,235,222,.06)`.

## 2. Quanto resta del vecchio stile "AI dashboard"

- **Usage** — 4 KPI card con icona colorata (`.usage-kpi__icon` viola, sfondi `rgba(139,92,246,.14)`), range attivo viola `rgba(139,92,246,.24)` (`.usage-range__button.is-active`, non sovrascritto da `calm.css`), 30 barre × 5 segmenti = **150** `span.usage-bar__segment`; 5 colori Tailwind (`#a78bfa #7df0c4 #60a5fa #f5c77e #fb8fa3`, [preview/usage.ts](../../apps/desktop/src/preview/usage.ts) 71–115) ripetuti su **165** nodi (barre + pallini legenda + pallini tabella + barre quota); donut 166px con `filter: drop-shadow`; 41 ombre (30 `usage-bar` con anello inset, 10 pallini con glow `0 0 8px`, 1 range attivo); 9 etichette uppercase (8 `th` + "TOKEN" al centro del donut); tabella e celle a 10px. La ripartizione per modello è mostrata **tre volte** (barre, donut, tabella) e i totali sono ripetuti nei 4 KPI.
- **Conversazione** — layout a 3 pannelli sempre aperti: cronologia 228px (duplica la voce sidebar "Conversazioni"), thread 578px, inspector 306px; il testo dei messaggi è **11,5px** (`.chat-message__text`, `.chat-user-bubble p`), composer 11,5px, hint e disclaimer 10px; inspector con 5 `h3` uppercase 10px/`letter-spacing:1px` (`conversation.css` 803–810), `run_demo_*` in mono viola, `Loop annidati`/`Verifier`/`replan`, 3 `.conv-chip`; 5 ombre tra cui avatar con ombra viola `rgba(76,29,149,.26) 0 8px 18px` e 2 glow; icone in box colorati (`.tool-card__icon` 26px, viola/blu/verde), `.conv-project` e `.conv-loop__badge` in pillola viola; 26 SVG.
- **Drawer/palette** — drawer: 4 badge "demo", box `.preview-note` con icona Sparkles (10px, fondo viola), righe Modello/Budget read-only, 3 card autonomia con descrizioni 10px, hint "Cap 5 lato motore · ogni chiamata consuma budget"; `select` nativi a 10,5px in Arial (non ereditano Inter). Palette: 7 voci su 11 marcate "Pianificato", icona + hints "Apri" ripetuti, gruppo uppercase ripetuto per ogni voce (OPERA ×5, ESTENDI ×3, SISTEMA ×2), footer 10px "In questa anteprima…".
- **CSS legacy ancora applicato** — `usage-kpi`, `usage-donut`, `usage-table`, `conv-inspector`, `conv-loop`, `tool-card` sono classi vive; `calm.css` le copre solo in parte (kpi card, card grafici, toolbar, bolla, sfondi pannello: 599–767), non tipografia, tabelle, inspector, loop, tool card. `settings.css` contiene ancora gradienti e glow di `.usage-kpi`/`.usage-kpi::after` (210–250) e `.usage-donut svg` (`drop-shadow`, 448–463), oggi solo neutralizzati in parte a valle.
- **Codice morto** — `MetricsRow.tsx` (130), `TeamOrbit.tsx` (111), `WorkflowCard.tsx` (65), `ProviderPool.tsx` (56): non importati da nessuno e assenti dal bundle. CSS dedicato in `app.css`: `.metric-card*` 812–976, `.team-orbit*`/`.orbit-*` 1293–1500, `.workflow-*` 1500–1622, `.provider-row*`/`.key-dots*` 1854–1940 (≈580 righe) + ~200 righe sparse di sidebar vecchia (`.workspace-card*`, `.runtime-mini*`, `.nav-group*`, 202–525) assenti da TSX e bundle; per il totale delle regole interamente morte (146 regole / ~1.232 righe) vedi [ui-deadcode-audit.md](./ui-deadcode-audit.md).
- **Frasi demo ripetute** — "demo": 2 su home, 3 su Usage, 4 in Conversazione; "Anteprima locale"/"non reale"/"dimostrativo": altre 5 su Usage. Un solo indicatore globale basta (dettaglio in [ui-interaction-audit.md](./ui-interaction-audit.md)).

## 3. Confronto con riferimenti "umani" (metro, non da copiare)

| Riferimento | Cosa prendere | Cosa evitare | Nostro scarto |
|---|---|---|---|
| Linear | densità 12–14px, una superficie, un accento, righe non card | — | conversazione: 11,5px e 3 pannelli |
| Things | home = lista di poche cose con 1–2 dati per riga, molto respiro | — | "In corso": 6 dati per riga (titolo, stato, contesto, barra, tempo, costo) |
| GitHub | tabelle a 12–13px, header in sentence case, un solo colore di stato | grafici multipli | Usage: 4 KPI + 2 grafici + tabella, header uppercase 10px |
| Notion | gerarchia di titoli, niente badge decorativi | — | 3 eyebrow + 3 h2 + h1 nella stessa vista Usage |
| Readwise | calore della carta, titoli serif, corpo generoso | — | la home ci è vicina; il corpo 11px la tradisce |

## 4. Proposte prioritarie

### P0-1 · Conversazione: leggibile, dettagli su richiesta
**Problema.** 3 pannelli fissi; thread 578px; testo 11,5px; 100/111 nodi testuali sotto i 12px e **zero** testi a 14px; 5 h3 uppercase 10px; 23 colori di sfondo; viola e glow residui; inspector sempre aperto con gergo interno.
**Modifica.**
- `ConversationView.tsx`: stato `detailsOpen` e pulsante "Dettagli" nel toolbar; montare `.conv-inspector` solo se aperto (o in un `<aside>` laterale); togliere `.conv-history` dal layout (è già in sidebar) o ridurla a `<select>`; via eyebrow "Conversazione", `.conv-project`, icona `Cpu` + label "Modello" + `.conv-model__meta`, `.soft-badge demo`, `BrandMark` avatar per ogni messaggio, `.conv-composer__hints` (4 `kbd`) e `.conv-composer__disclaimer`; nell'inspector: via `Eventi` (duplica i tool card) e "Loop annidati"/"Verifier" dietro "Avanzate", `run_demo_*` fuori dalla vista.
- `conversation.css` / `calm.css`: `.conv-layout { grid-template-columns: minmax(0, 1fr); }`; `.chat-message__text, .chat-user-bubble p { font-size: 14px; line-height: 1.65; }`; `.chat-user-bubble { border: 0; border-radius: 0; background: transparent; box-shadow: none; padding: 0 0 0 12px; border-left: 2px solid var(--border); }`; `.chat-avatar { display: none; }`; `.conv-section h3 { text-transform: none; letter-spacing: 0; font-family: var(--font-body); font-size: 13px; color: var(--muted); }`; `.conv-composer textarea { font-size: 14px; min-height: 56px; }`; `.conv-composer__box:focus-within { border-color: var(--border-strong); box-shadow: none; }`; `.tool-card__icon { width: auto; height: auto; border: 0; background: transparent; color: var(--muted); }`; `.chat-inline-code, .conv-run-meta code { color: var(--text-2); background: var(--surface-soft); }`; `.conv-history__dot--active, .conv-event__dot--running { box-shadow: none; }`; portare a 12px `.tool-card__title/meta/status`, `.tool-plan__label/meta`, `.conv-budget-row`, `.conv-loop__*`, `.conv-chip`, `.conv-event`.
**Effetto.** Thread da 578 a ~1.100px; corpo da 11,5 a 14px; nodi testuali sotto i 12px da 100/111 a ~0; 3 pannelli → 1 (+ dettagli su richiesta); 0 glow. La conversazione smette di sembrare un pannello di controllo e diventa una pagina da leggere.

### P0-2 · Usage: una tabella e un grafico, non una dashboard
**Problema.** 532 nodi; 130 testi con mediana 10px (74 a 10px); 4 KPI + barre stacked + donut + tabella per lo stesso dato; 165 nodi in 5 colori saturi; 41 ombre; 9 uppercase; 3 eyebrow + h1 46px + h2 29px; doc alta 1.175px.
**Modifica.**
- `UsageSection.tsx`: eliminare `UsageKpi`/`.usage-kpis` e `ModelMix`/`.usage-mix-card`; al loro posto una riga riepilogo (Token totali · Richieste · Costo stimato) in 13px; `TokenChart` con **una** `span.usage-bar` per giorno (30 invece di 150 segmenti), monocolore; `ModelTable` come unica vista dei 5 modelli; via gli eyebrow e un solo titolo (h1 "Utilizzo e costi" + tab; non h1+h2 insieme).
- `preview/usage.ts` 71–115: togliere `color` o usare i token spenti (`#b29bc3`, `#a4bd9b`, `#9eb3bf`, `#d4b07a`, `#c7a0a2`).
- `settings.css`: `.usage-table, .usage-table tbody td { font-size: 13px; }`; `.usage-table thead th { font-size: 11,5px; text-transform: none; letter-spacing: 0; }`; `.usage-table__provider, .usage-table__num, .usage-table__percent, .usage-chart__labels, .usage-chart__foot, .usage-table__foot, .usage-context { font-size: 12px; }`; `.usage-range__button { font-family: var(--font-body); font-size: 12px; }`; `.usage-range__button.is-active { background: var(--surface-soft); color: var(--text); box-shadow: none; }`; `.usage-legend__dot, .usage-table__dot { box-shadow: none; }`; eliminare i blocchi `.usage-mix*`/`.usage-donut*` e `.usage-kpi*`.
- `SettingsView.tsx`: lasciare in `.settings-tabs` solo le tab reali (Usage, Provider); le 4 pianificate oggi sono 4 vicoli ciechi.
- Una sola nota demo (in `.usage-head__controls`); via `.usage-context__demo` e i footer duplicati.
**Effetto.** 532 → ~330 nodi; testi 130 → ~90; nodi a 10px 74 → 0; 7 contenitori di dati → 2; 165 nodi colorati → 30 barre in una tinta; doc da 1.175 a <1.000; una gerarchia leggibile.

### P0-3 · Pavimento tipografico e fine del maiuscoletto (globale)
**Problema.** Violazione diretta del design system: 10px come corpo (74 Usage, 75 Conversazione, 26 palette, 11 drawer); uppercase in Usage (9), Conversazione (5), palette (11); `select` a 10,5px in Arial; sin troppo "codice" (mono) per numeri e costi.
**Modifica (in `calm.css`, che è caricato per ultimo; o direttamente nei fogli proprietari eliminando le vecchie dichiarazioni).**
```css
.usage-table, .usage-table tbody td, .usage-legend__name { font-size: 13px; }
.usage-table thead th, .usage-table__num, .usage-chart__labels, .usage-chart__foot,
.usage-table__foot, .usage-context, .home-date, .panel__meta, .run-row__elapsed,
.run-row__cost, .status-chip, .risk-chip, .soft-badge, .home-demo, .button--sm,
.palette__hint, .palette__group, .conv-section h3, .conv-budget-row, .conv-context-row,
.conv-run-meta, .tool-card__meta, .tool-card__status, .tool-plan__meta, .conv-chip,
.conv-event, .conv-composer__hints { font-size: 12px; }
.conv-section h3, .usage-table thead th, .palette__group, .usage-donut__center span { text-transform: none; letter-spacing: 0; }
.conv-model__control select, .loop-rounds select { font-family: var(--font-body); font-size: 12px; }
```
**Effetto.** Mediana tipografica da 10–11,5 a 12–13px; 0 uppercase decorativi; select coerenti; i testi operativi tornano leggibili senza toccare il layout.

### P1-1 · Home = inbox, non dashboard
**Problema.** 8 bottoni e **due** CTA per la stessa azione (`+` in topbar e "Nuova attività"); breadcrumb "Workspace / Panoramica" che duplica h1/title; ogni riga "In corso" mostra 6 dati (18 in 3 righe); footer policy non azionabile; "demo" in sidebar + nota a fondo pagina; 20/46 testi a 11px; 11 SVG.
**Modifica.** `App.tsx`: `<Topbar>` solo su Conversazioni/Impostazioni/Provider, sulla home spostare il trigger ⌘K nella sidebar e togliere il `+`; `ActiveRuns.tsx`: via `<span className="progress">`, `.run-row__elapsed`, `.run-row__cost`, `.run-row__context` (o solo una riga di contesto a 13px), stato a destra; `ApprovalsCard.tsx`: via `<footer className="approval-policy">`, una sola riga meta (rischio · scadenza), via icona Terminal/Clock; `calm.css`: `.home-head h1 { font-size: clamp(38px, 3.6vw, 48px); }`, `.run-row__title { font-size: 15px; }`, `.home-demo { display: none; }`, "In corso" come lista nuda (`.runs-panel { border: 0; background: transparent; }`), una sola indicazione demo nel `runtime-line` ("Anteprima · dati demo").
**Effetto.** 128 → ~95 nodi; 2 CTA → 1; topbar rimossa (⌘K in sidebar); 2–3 elementi principali: saluto, approvazioni, lista attività.

### P1-2 · Drawer "Nuova attività": meno decisioni, zero scroll
**Problema.** 490×900 ma `scrollHeight` 940; 10 controlli e 8 bottoni; 26/29 testi ≤11px; 4 badge "demo"; `.preview-note` con Sparkles e fondo viola; righe Modello/Budget finte; 3 card autonomia con descrizioni 10px; gergo di motore.
**Modifica.** `NewTaskDrawer.tsx`: via i 4 `<span className="soft-badge">demo</span>`, il blocco `.preview-note` e `.drawer__context`; autonomia → `<select>` a 3 voci (32px) + una riga di descrizione 12px; Auto Prompting/Round massimi/Pianifica prima dentro `<details className="advanced">` chiuso di default; placeholder accorciato; contatore 0/4000 a 11px. CSS: `.drawer { width: min(440px, 100vw); }`, `.field__label { font-size: 12px; }`, `.field textarea { font-size: 14px; background: var(--bg-deep); border-color: var(--border); }`, `.autoprompt-option.is-on { background: var(--surface-soft); }`, `.loop-rounds select { font-family: var(--font-body); font-size: 12px; }`.
**Effetto.** 940 → ≤820px senza scroll; 10 → 5 controlli visibili + un `<summary>` "Opzioni avanzate" chiuso; 4 badge demo → 0; una decisione primaria; il drawer scende a 440px.

### P1-3 · Palette: da indice a acceleratore
**Problema.** 11 voci di cui 7 "Pianificato" (6 con Provider in arrivo); 15 SVG; 11 etichette di gruppo uppercase 10px ripetute per item; hint "Apri" su ogni voce; footer 10px; 630×486.
**Modifica.** `App.tsx`: costruire `commands` solo da `navItems.filter(i => i.available)` + "Nuova attività"; `CommandPalette.tsx`: raggruppare una volta per group con heading 12px (o niente gruppi con 4–5 voci), hint solo per "Nuova attività", via `.palette__footer-note`; CSS: `.palette { width: min(560px, 100%); }`, `.palette__group { font-size: 12px; text-transform: none; letter-spacing: 0; }`, `.palette__hint { font-size: 12px; }`, `.palette__footer { font-size: 11px; }`, via il box 28px di `.palette__icon` (icona nuda 16px).
**Effetto.** 630×486 → ~560×350; 11 → 5 voci; 15 → ~9 SVG; 26 nodi a 10px → 0; usabile con la tastiera, non da leggere come un menu.

### P2-1 · Pulizia: via i morti e i doppi fogli
**Problema.** 4 componenti non importati (362 righe TSX); 107/466 classi CSS morte (23%), di cui 103/226 in `app.css` (46%); 30 gradienti, 30 ombre, 5 keyframe in `app.css`; `calm.css` (876 righe) che sovrascrive `app.css`+`settings.css`+`conversation.css` (4.839 righe) creando un secondo sistema in parallelo.
**Modifica.** Eliminare `MetricsRow.tsx`, `TeamOrbit.tsx`, `WorkflowCard.tsx`, `ProviderPool.tsx` e i blocchi CSS elencati al §2 (incluse le media query che li citano); l'elenco completo è in [ui-deadcode-audit.md](./ui-deadcode-audit.md). Assorbire le regole vive di `calm.css` nei fogli proprietari (o in un unico `app.css`) e cancellare le dichiarazioni legacy sovrascritte (gradienti KPI, toolbar, bolla, glow); tenere solo `@keyframes spin`, `overlay-in`, `drawer-in`, `toast-in`.
**Effetto.** −362 righe TSX, −146 regole CSS interamente morte (~1.232 righe; nel build 140 regole = 14,2KB dei 82,4KB), −1 foglio e −1 ordine di sovrascrittura; meno probabilità che lo stile vecchio riemerga da una regola non coperta.

### P2-2 · Colori, raggi, ombre: una scala sola
**Problema.** 19 colori di sfondo in Usage, 23 in Conversazione; 41 ombre in Usage, 5 in Conversazione; 12 raggi diversi in Conversazione; viola `rgb(139,92,246)` in `.usage-range__button.is-active`, `.usage-kpi__icon`, `.preview-note`, `.autoprompt-option.is-on`, `.tool-card__icon`, `.chat-inline-code`, `.conv-project`, `.conv-loop__badge`.
**Modifica.** Mappare su token: un solo accento `--violet-400`, stati solo testo (`--mint`/`--amber`/`--rose`), niente `box-shadow` su pallini/barre/avatar (`.usage-legend__dot`, `.usage-table__dot`, `.usage-bar`, `.conv-history__dot`, `.conv-event__dot`, `.chat-avatar`), raggi solo 6/10/14 (+ 999 per pillole), via i `color` Tailwind da `preview/usage.ts` (già in P0-2).
**Effetto.** Da ~20 colori di sfondo a ~8; 46 ombre → ~0; sguardo coerente con la home calda.

## 5. Home target (massimo 3 elementi principali)

```
Sidebar: mYagent · Panoramica / Conversazioni / Impostazioni    [Cerca ⌘K]  [Anteprima · dati demo]
Main (max 1136):
  lunedì 21 dicembre
  Bentornato.                                      [Nuova attività]
  Ecco dove eravamo rimasti.

  Da approvare (solo se c'è)
  D  Developer · Team Core chiede di eseguire un comando shell
     pnpm test --filter auth && pnpm lint
     Rischio medio · scade 09:42                          Rifiuta   Approva

  In corso
  Revisione sicurezza del provider pool                In esecuzione
  Audit licenze dipendenze                             In coda
```
Elementi principali: (1) saluto, (2) blocco approvazioni, (3) lista In corso. Via topbar, bordo pannello su "In corso", progress, costi, tempi come metadato, contesto, footer policy, nota demo, `+` duplicato.

## 6. Conversazione target (leggibile prima che "dashboard")

```
Collega Usage al backend · In esecuzione                                   [Dettagli]
────────────────────────────────────────────────────────────────────────────────────
  Tu · 14:32
  Collega Usage al backend con client tipizzato, sezione Usage e test di contratto.

  mYagent
  Ho collegato la sezione Usage al client tipizzato; restano i test di contratto.
  ▸ Eseguito · pnpm test --filter usage · 12s        ← una riga, 12px, apri per output

  [ Scrivi un messaggio…                                   ]        [ Invia ]
  (niente hint di tastiera, niente disclaimer, niente badge "demo")
```
- Thread unico ~1.100px; cronologia nella sidebar o in un `<select>`; inspector (Budget, Contesto, Permessi) solo dal pulsante "Dettagli", in un drawer destro da 360px con righe 12–13px; "Loop annidati/Verifier" sotto "Avanzate".
- Messaggi a 14px, senza bolla colorata né avatar per messaggio; tool call come riga singola espandibile; un solo pulsante primario (Invia); "Ferma" solo mentre il run è attivo.

## 7. Le 5 modifiche con impatto maggiore (in ordine)

1. **Conversazione**: via il terzo pannello (inspector → "Dettagli"), thread unico, corpo 14px, niente viola/glow (P0-1). 100/111 testi oggi sotto i 12px; il prodotto si usa qui.
2. **Usage**: rimuovere KPI card, donut e barre a 5 colori; un riepilogo, 1 grafico monocolore, 1 tabella a 13px (P0-2). Da 532 a ~330 nodi, da 74 a 0 nodi a 10px.
3. **Pavimento tipografico**: 12px minimo per le etichette, zero uppercase/tracking, select in Inter (P0-3). È il fix più economico e vale su tutte le schermate.
4. **Home inbox**: via topbar e CTA duplicata, righe attività con un solo metadato, una sola nota demo (P1-1). Da 128 a ~95 nodi, 2 CTA → 1.
5. **Drawer/palette**: togliere "demo", Sparkles, voci "Pianificato" e footer; opzioni avanzate chiuse (P1-2/P1-3). Da 10 a 5 controlli, niente scroll, 11 → 5 voci in palette.
