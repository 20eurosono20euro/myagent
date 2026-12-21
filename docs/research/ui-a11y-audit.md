# Audit accessibilità e qualità percepita — UI desktop mYagent (preview)

**Data** 21 dic 2026 · **Ambiente** `http://127.0.0.1:4173` (Vite preview) · Chromium headless `/usr/bin/chromium-browser` via `playwright-core` 1.66 · **Ambito** Panoramica, Impostazioni > Usage, Conversazione, drawer «Nuova attività», command palette (Ctrl+K), toast; passata sintetica su `#/providers` (comparsa a metà audit, fuori richiesta).
**Build misurata** `apps/desktop/dist/assets/index-BZcRQFBz.css` (stabile) + `index-DV21qkLO.js`; durante l'audit il preview è stato ricostruito più volte (ultimo `index-DX62yi4g.js`, 08:23, cambia solo ProviderView). Le misure finali sono state ripetute sul CSS definitivo; le viste in ambito non sono cambiate dopo il rebuild.
**Metodo** script Node in `/tmp/a11y-audit/*.mjs`: contrasto WCAG calcolato da `getComputedStyle` con compositing di alpha/opacity lungo la catena dei background; bounding box/`scrollWidth`; focus ring reale via `Tab`/`:focus-visible`; albero AX via CDP `Accessibility.getFullAXTree`. `page.accessibility.snapshot()` non è più disponibile in Playwright 1.66. **Nessun axe-core installato**: controlli manuali + DOM/AX, non sostituiscono axe né screen reader reali.

## Esito in breve
- **495 voci testo/controllo misurate** su 7 stati (deduplicate per selettore+colore+sfondo+font): **27 selettori unici sotto AA**, tutti causati da `--faint` su superfici rialzate/tinte (3,64–4,44:1). Zero fallimenti su Panoramica (45), Usage (63), Provider (93), toast (39).
- **Nessun overflow orizzontale** a 320/375/600/768/1024/1280/1600 per tutte le viste, palette e drawer (`scrollWidth == innerWidth`), ma **troncamenti con perdita di testo** a 320/375 e 1280 (v. M5).
- **Nessun testo <10px**, ma il pavimento è **10px**: 60 voci a 10px in Conversazione, 20 in Usage; in palette 49 voci <12px (v. A3).
- Buona base ARIA/focus trap/inert/reduced-motion (v. «Cosa è già a posto»); i problemi gravi sono **focus del composer**, **contrasto `--faint`**, **scala tipografica**, **contrasto non testuale + residui del vecchio tema viola**, **semantica del menu slash**.

## Finding — ALTA

**A1 · Composer: focus tastiera quasi invisibile (WCAG 2.4.7, 1.4.11)**
- File: `apps/desktop/src/styles/conversation.css:656` (`.conv-composer textarea:focus-visible { outline: none }`), `:633` (`.conv-composer__box:focus-within`).
- Misura: con textarea focalizzata da Tab `outlineStyle: none`; unico indicatore il box: bordo `rgba(167,139,250,.4)` su `#100e0c` = **2,07:1** vs pannello adiacente (serve 3:1), alone `rgba(139,92,246,.08)` = **1,07:1**, bordo a riposo 1,25:1. Colori viola legacy, non del tema caldo.
- Raccomandazione: outline `2px solid` accento caldo su `:focus-within` (o sulla textarea) con offset 2px, contrasto ≥3:1 rispetto a `#100e0c`; rimuovere `#a78bfa/#8b5cf6`.

**A2 · `--faint` sotto WCAG AA sulle superfici effettive**
- File: `apps/desktop/src/styles/tokens.css:22` (`--faint: #8c8170`), usato in `app.css` (palette, badge, meta), `conversation.css`, `settings.css`.
- Misura: `#8c8170` su `--surface #1b1713` = 4,66:1 (passa di misura), ma su `--surface-raised #221d17` = **4,37**, su `#201c18` = **4,44**, su `#2a2621` = **3,93**, su `#29241e` = **4,03**, su item palette selezionato `#312b25` = **3,64**, su badge drawer `#261e2a` = **4,22**. Nodi sotto AA: palette **20** (`.palette__group`, `.palette__hint.is-planned`, `.palette__footer`, `kbd` "Esc" 4,03), Conversazione **5** (`.conv-history__time` selezionato 3,93; `time` bolla utente 4,37; `.tool-plan__meta` 4,44), drawer **2** (`.soft-badge` "demo" 4,22–4,4). Tutti 10–10,5px.
- Raccomandazione: alzare `--faint` a ≈`#a39788` (misurato: 4,88 sul caso peggiore `#312b25`, 5,84 su raised, 6,23 su surface) oppure usare `--muted` su quelle superfici; non usare `--faint` sotto 11px.

**A3 · Scala tipografica: 10px pervasivi, heading più piccoli del body**
- Misura a 1600px (voci testo <12px, dedup selettore+dimensione): **Conversazione 84** (60 a 10px, 1 a 10,35, 12 a 10,5, 7 a 11, 4 a 11,5), **Usage 42** (20 a 10, 8 a 10,5, 13 a 11, 1 a 11,5), **palette 49**, **drawer 46**, **Panoramica 24** (2 a 10, 20 a 11, 2 a 11,5). Minimo rilevato 10px.
- Casi critici: h3 `.conv-section` "Budget", "Loop annidati", "Contesto", "Permessi", "Eventi" = **10px** (body 14px, `text-transform: uppercase`); `.usage-table` intera a 10px; `.usage-legend__name` 10,5px; `.palette__group/hint` 10px; metadati chat 10px.
- Raccomandazione: floor 11–12px per metadati, 12–13px per tabelle/form, h3 ≥13px (o togliere h3 a etichette 10px). Impatto diretto su leggibilità e qualità percepita, amplificato su 320–375px.

## Finding — MEDIA

**M1 · Contrasto non testuale basso e residui del vecchio tema viola (WCAG 1.4.11 + coerenza)**
- Bordi/controlli sotto 3:1: `--border` 0.10 → **1,29:1**, `--border-strong` 0.19 → **1,72:1** su `#1b1713`; `.switch` track `rgba(139,92,246,.35)` → **1,54:1**; `.switch__thumb` bianco; `.radio-mark` border `rgba(196,181,253,.35)` → **2,28:1**; `.usage-range__button.is-active` bg `rgba(139,92,246,.24)` → **1,31:1**; `.autonomy-option.is-selected` bg → **1,13:1**; `#new-task-goal`, `#new-task-loop-rounds` box bordo 1,29–1,72:1.
- Computed ancora viola/néon (non nel tema caldo): switch/radio/autonomy (`app.css`), `#new-task-goal:focus` border `rgba(167,139,250,.45)` + shadow `rgba(139,92,246,.1)` (`app.css:2192`), `.usage-range__button.is-active` (`settings.css:177`), `.conv-project`, `.chat-inline-code`, `.tool-card__status` icon, `.conv-plan__step--done` icon, colori serie `.usage-chart` `#a78bfa/#7df0c4/#60a5fa/#f5c77e/#fb8fa3` (`src/preview/usage.ts:71-115`), testo `.tool-card__command` `rgb(216,200,255)`, **toast** (`app.css:2503-2533`: gradiente `rgba(139,92,246,.16)`, bordo `rgba(196,181,253,.2)`, `.toast__icon` su `rgba(139,92,246,.17)`, sfondo calcolato `#151025`). Il testo resta leggibile (es. `.conv-project` 11,26:1; toast 15,55:1; serie 6,14–12,84:1), ma la palette è incoerente col redesign warm (Panoramica pulita; Usage/Conversazione/drawer/toast no).
- Raccomandazione: portare bordi e stati a ≥3:1 con tinte calde (`--violet-100..700`, `--mint/amber/rose`), rimuovere `#8b5cf6/#a78bfa/#c4b5fd` e la serie neon; unificare switch/radio/pill sul token set.

**M2 · Menu slash del composer: pattern combobox incompleto (4.1.2, tastiera)**
- File: `apps/desktop/src/components/ConversationView.tsx` (textarea + `.conv-command-menu`).
- Misura: la textarea espone `aria-expanded/aria-controls/aria-activedescendant` ma **senza `role="combobox"`** (in AX è `textbox`, non combobox; `aria-expanded` non è supportato su role textbox); le opzioni sono `<button role="option">` con `tabIndex=0`: con menu aperto `Shift+Tab` dalla textarea va su `#conv-command-compact` (misurato), `Tab` va su «Ferma» lasciando il menu aperto; **Esc non chiude** il menu (valore "/" e menu ancora aperto); nessun annuncio live per "nessun comando". Frecce e Enter funzionano (`aria-activedescendant` → `conv-command-run`, selezione applicata, menu chiuso).
- Raccomandazione: `role="combobox" aria-autocomplete="list"`, opzioni `tabIndex={-1}`, Esc e blur/Tab chiudono il menu, stato vuoto con `role="status"`.

**M3 · Label in Name (2.5.3 AA): filtri Usage**
- File: `apps/desktop/src/components/UsageSection.tsx` (`.usage-range__button`), `src/preview/usage.ts:296-300`.
- Misura: nome accessibile `aria-label` "Ultimi 7 giorni/30 giorni/90 giorni", testo visibile "7g/30g/90g"; il nome non contiene il testo visibile (AX: nome "Ultimi 7 giorni"). `title` duplica. Toggle con `aria-pressed` + live region funzionano (selezione 90g → periodo aggiornato, focus mantenuto).
- Raccomandazione: `aria-label="30g — Ultimi 30 giorni"` o rimuovere `aria-label` e usare `aria-describedby`/testo completo visibile.

**M4 · Target touch**
- Misura (1600px; sotto 44px): Panoramica 10/10, Usage 16/16, Conversazione 10/17, palette 11/22, drawer 16/20. Esempi: `.usage-range__button` 30×27 e 36×27, `.nav-item` 195×38, `.settings-tab` 34px alto, `.button` 30px alto, `.command-trigger` 190×32, `.icon-button` 32×32, `.toast__close` 22×22.
- WCAG 2.2 AA 24×24 non rispettato da: input palette **531×20,1**, switch drawer **32×18** (×2), switch ProviderView **32×18**, chiusura toast **22×22** (l'eccezione di spaziatura può salvarne alcuni, ma è fragile).
- Raccomandazione: area minima 32–44px (input ricerca ≥32 alto, switch con hit area ≥24×24, close toast ≥24 letto 32, gap ≥8px).

**M5 · Troncamenti con perdita di contenuto a 320/375 e a 1280**
- Misura (`scrollWidth` vs `clientWidth`, `text-overflow: ellipsis`, nessun `title`): Usage 320 `.usage-kpi__label` "Token totali" 61 vs 38, `.usage-kpi__hint` 142–175 vs 113 (a 375: 175 vs 141); Conversazione 320 `.tool-card__title` 115 vs 58, `.tool-card__meta` 81–139 vs 58 (a 375: 139 vs 131); Usage 1280 `.usage-legend__name` 92–104 vs 74 ("DeepSeek V4.1 Flash" troncato, visibile solo il prefisso). Panoramica 320 `.approval__command` 238 vs 196 (accettabile per un comando).
- Raccomandazione: wrap su KPI e tool-card a ≤375, legenda su 2 righe o tooltip/`title` accessibile, non troncare i nomi dei modelli a 1280.

**M6 · Gerarchia heading**: outline corretta e senza salti (Panoramica h1→h2×2; Usage h1→h2×4; Conversazione h1→h2×2→h3×5; in AX i h3 uppercase "BUDGET/LOOP ANNIDATI/…"), ma i h3 a 10px sono più piccoli del body: v. A3. Provider: in AX i h3 "Chiavi · N" precedono gli h2 provider — da verificare (fuori scope).

## Finding — BASSA

- **B1 Skip link** (`App.tsx`, `app.css:127`): dopo Tab è visibile (y=10; transizione 120ms; outline UA 1px bianco 16:1, sfondo `#151025` fuori tema). Dopo Enter su "Vai al contenuto" `activeElement` resta `BODY` (hash `#main-content`); `<main id="main-content">` è senza `tabindex="-1"` → screen reader non sposta il focus (in Chromium il Tab successivo entra comunque in main). Aggiungere `tabindex="-1"` e focus esplicito.
- **B2 Palette stato vuoto** (`CommandPalette.tsx`): "Nessun comando corrisponde…" è un `<p>` dentro `role=listbox` senza `role=option/status` (non annunciato), `aria-expanded` resta `"true"`, Enter non fa nulla. Aggiungere `role=status`/`aria-live` e aggiornare `aria-expanded`.
- **B3 Runtime status** (`Sidebar.tsx`): `.runtime-line` ha `role=status` + `aria-label="Stato del runtime (dati di anteprima)"`; l'AX name è solo quello e il valore "Operativo (demo) v0.1.0-preview" è solo figlio. Rimuovere l'aria-label o esporre il valore nel live text.
- **B4** `UsageSection.tsx`: `.usage-kpis` ha `aria-label="Indicatori di utilizzo"` su un `<div>` senza ruolo (AX: `generic`; ARIA 1.2 sconsiglia name su generic). Usare `role="group"` o `<section aria-labelledby>`.
- **B5 Toast** (`Toast.tsx`): auto-dismiss 6s (verificato: sparito dopo 6,2s), pausa solo su hover/focus; messaggi lunghi non rileggibili (2.2.1); close 22×22. Persistenza o ≥10s + target ≥24.
- **B6 Pulsanti primari disabilitati** (Invia, Avvia attività): `opacity .42` su `#e9dfcd` → label 3,21–3,23:1 (esenti perché disabilitati) ma restano blocchi chiari; il perché dell'abilitazione è solo `title` per Avvia (non raggiungibile da tastiera su elemento disabilitato); `aria-describedby` della preview è esposto in AX. Valutare `aria-disabled` + messaggio visibile.
- **B7 Focus ring misto**: `<select>` modello e `<summary>` tool-card usano il ring UA (3px `#f2eadf`, 14,25–14,94:1) invece del ring accento; visibile ma incoerente. Estendere le regole `:focus-visible`.
- **B8 Navigazione sidebar** (`Sidebar.tsx`): `<button>` per la navigazione (Enter funziona, `aria-current="page"`, focus mantenuto) invece di `<a href="#/...">` (niente link-list, nuova scheda, tasto destro).
- **B9 Etichette switch drawer** (`NewTaskDrawer.tsx`): nome accessibile "Auto Prompting" / "Plan Review" mentre il testo visibile adiacente è "Loop annidati" / "Pianifica prima"; usare `aria-labelledby` verso il `<strong>` visibile o includere entrambi (2.5.3/dictation).
- **B10 Provider & chiavi** (fuori scope, sintetico): 93 testi, 0 sotto AA, 0 overflow 320–1600, 1 target <24 (switch 32×18), nessun nome vuoto.

## Cosa è già a posto (verificato)
- **Focus**: su button/input/textarea/switch/radio/select drawer `outline: 2px solid rgb(201,183,213)` offset 2px, contrasto **8,62–10,29:1**; solo `:focus-visible`; ordine Tab lineare (skip → sidebar → topbar → main → contenuto), skip-link primo; nessun `tabindex` positivo.
- **Drawer**: `role=dialog`, `aria-modal`, `aria-labelledby="new-task-title"`, `.app-shell` `inert`; focus iniziale su `#new-task-goal`; Tab/Shift+Tab avvolgono correttamente (Annulla→Chiudi→textarea); Esc chiude e ripristina il focus su «Nuova attività»; radio con roving arrow (ArrowDown → `autonomy-autonomous`, `aria-checked` coerente); switch con Space; select «Round massimi» disabilitato quando Auto Prompting è off.
- **Palette**: Ctrl+K apre, focus su input, `role=dialog` + `combobox` + `listbox` + `option`, `aria-activedescendant`, ArrowUp/Down/Enter/Esc, Tab intrappolato sull'input, focus ripristinato (`command-trigger`), `inert` su app-shell; 11 opzioni, nessun nome vuoto. (In AX `dialog: "Menu dei comandi"`, `combobox: "Cerca schermate e comandi"`.)
- **Composer**: frecce/Enter sul menu aggiornano `aria-activedescendant`/`aria-selected` e applicano il comando; submit → `role=status`; focus resta nella textarea.
- **Reduced motion**: con `prefers-reduced-motion: reduce` **0** animazioni/transizioni >50ms (spin 0,01ms/1 iter; overlay/drawer 0,01ms; drawer, switch, button, autonomia, usage bar, righe tabella, tab, filtri tutti coperti da `app.css:2609`, `calm.css:872`, `conversation.css:1149`, `settings.css:796`).
- **ARIA/struttura**: nessun id duplicato, nessun riferimento ARIA rotto (`aria-controls/labelledby/describedby/activedescendant`), nessun focusable in `aria-hidden`, nessun bottone/link/input senza nome accessibile (AX), tutte le icone lucide/immagini `aria-hidden` o `role=img` con label, nessun SVG decorativo esposto; landmark etichettati (aside/nav/main), heading outline senza salti, tabelle con `caption.sr-only` + `th scope`, progressbar con `aria-valuenow`, grafici `role=img` con `aria-label`, filtri `role=group`, live region su periodo Usage e toast (`role=status aria-live=polite aria-atomic`), `lang="it"`, `<title>` per vista.
- **Contrasto**: `--text` su superfici scure 13,89–16,21:1; `--text-2` 10,15; `--muted` 5,55; `--faint` 4,66 sulla surface base (ma v. A2 su raised/tinte); semantici su surface/raised: mint **8,77/8,22**, amber **8,73/8,19**, blue **8,19/7,69**, rose **7,62/7,15**; chip stato 8,77/8,73; placeholder **palette 5,21 · drawer 5,05 · composer 5,04**; `kbd` Ctrl K / badge su surface 4,66–4,88; disabilitati 3,21–3,23 (esenti).
- **Layout**: 0 overflow orizzontale su 7 larghezze × 4 viste + palette + drawer; a 320 il drawer occupa tutta la larghezza e scrolla internamente; palette 280px a 320 senza uscire dallo schermo; scroll annidati solo previsti (drawer, lista palette, thread a ≤375 / 1024 / 1280, inspector a 1280).

## 5 problemi più gravi
1. **Composer senza focus visibile** — indicatore 2,07:1 / alone 1,07:1, `outline: none` (`conversation.css:656/633`): chi naviga da tastiera perde il punto di focus nel campo principale della Conversazione. (A1)
2. **`--faint` sotto AA su superfici rialzate/tinte** — 27 selettori unici, minimo 3,64:1 (palette), 3,93:1 (cronologia), 4,22:1 (drawer); la maggior parte a 10px, quindi doppiamente difficile. (A2)
3. **Pavimento tipografico 10px** — 60 voci a 10px in Conversazione (h3 inclusi), 20 in Usage, 49 voci <12px in palette (10px per `.palette__group/hint`); gerarchia visiva schiacciata. (A3)
4. **Controlli/stati sotto 3:1 + residui viola** — bordi 1,29–1,72:1, switch 1,54:1, radio 2,28:1, pill filtri 1,31:1; switch/radio/focus/grafici ancora `#8b5cf6/#a78bfa/#c4b5fd` mentre il tema è caldo. (M1)
5. **Semantica interattiva**: filtri Usage con nome "Ultimi 7 giorni" vs visibile "7g" (2.5.3, M3) e menu slash del composer con `aria-expanded` su textarea senza `role=combobox`, `Esc` che non chiude, opzioni tabbili raggiungibili solo con Shift+Tab (M2).

## Limiti
- Niente axe-core/Pa11y né test con NVDA/VoiceOver/Orca o browser reali su Windows/macOS: le violazioni sono state ricavate da computed styles, DOM e AX tree Chromium.
- Il contrasto è calcolato su background compositati da colori CSS; gradienti/immagini non sono modellati (unico testo su `background-image`: `.toast__content`, 15,55:1 sul colore di base, ampio margine; il plot del grafico Usage è decorativo con `role=img` e label). `--faint` e colori con `opacity <1` sono stimati con compositing.
- `page.accessibility.snapshot()` assente in Playwright 1.66 (verificato: `Cannot read properties of undefined`); usato CDP.
- Il preview è stato ricostruito più volte durante l'audit: il CSS è rimasto `index-BZcRQFBz.css`, il JS è cambiato solo per ProviderView; la nuova vista `#/providers` non era nell'ambito richiesto e ha ricevuto solo una passata sintetica (contrasto, overflow, target, AX).
- Non verificati: zoom testo 200%/text-spacing (1.4.12), forced-colors/high-contrast, screen reader su live region, comportamento RTL/lingue lunghe, focus non oscurato da elementi sticky (2.4.11) oltre all'ordine Tab misurato.
