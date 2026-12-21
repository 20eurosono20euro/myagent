# Audit dead-code UI desktop (post-redesign calmo)

Perimetro: `apps/desktop` a HEAD `c5149cf` (dopo `e7fac02`), 2026-12-21 ~08:15.
WIP non tracciato di altro agente (`ProviderView.tsx`, `preview/providers.ts`,
`styles/providers.css`) contato come vivo ma escluso dai numeri «legacy».
Nessuna modifica/rebuild: il `dist/` letto (00:18) precede il WIP e non contiene
`providers.css`.

## Numeri chiave

| Voce | Valore |
|---|---|
| CSS sorgente | 6.459 righe / 115.074 B |
| CSS legacy (app+settings+conversation) | 4.839 righe / 87.321 B (app 2.881/52,8 KB, settings 803/14,1 KB, conversation 1.155/20,4 KB) |
| `calm.css` | 876 righe / 14.211 B; `tokens.css` 66 / 1.766 B; `providers.css` WIP 678 / 11.774 B |
| `dist/` | 800 KB su disco (~784 KB di file): JS 288.496 B (gz 86.895), CSS 82.373 B (gz 16.521), 15 woff2 409.316 B (51%), SVG brand ~3,5 KB |
| Regole CSS interamente morte | 146 regole / ~1.232 righe / 19,6 KB sorgente (incl. 4/27/397 B in `providers.css`); nel CSS build 140 regole = 14.240 B (17,3%) |
| Classi CSS morte | 107 / 466 (23%): 40 non citate in nessun TSX + 67 usate solo dai 4 componenti orfani |
| Per foglio (classi morte) | app.css 103/226 (46%), calm 2, settings 1, conversation 0, providers 3 |
| Componenti orfani | 4 file / 362 righe (`MetricsRow` 130, `TeamOrbit` 111, `WorkflowCard` 65, `ProviderPool` 56) |
| Fixture morte | ~191 / 286 righe di `preview/dashboard.ts` (67%) |
| Totale TS/TSX eliminabile in P0 | ~563 righe su 4.739 (~12%) |
| Doppioni calm → legacy | 118/132 selettori calm già presenti nei legacy; 297 dichiarazioni legacy oscurate (248 app 6,5 KB, 30 settings 0,9 KB, 19 conversation 0,8 KB = 8,1 KB); 46 regole si svuotano; 179 regole legacy hanno tutte le classi ri-stilate da calm (candidati da rivedere, non da cancellare in blocco) |

## Cosa è morto

- **Componenti**: nessun import/JSX per `MetricsRow`, `TeamOrbit`, `WorkflowCard`,
  `ProviderPool` (unico riferimento: i file stessi). `lib/style.ts` (`tintStyle`,
  6 r.) serve solo a `TeamOrbit`/`ProviderPool`; `ProviderView` (WIP) non usa
  `ProviderPool`. **Config**: `navGroups` (`config/navigation.ts:42`) mai
  importato; in `config/brand.ts` morti `tagline`, `faviconUrl`, `previewLabel`.
- **Fixture** (`preview/dashboard.ts`): interfacce `MetricPreview`, `AgentPreview`,
  `WorkflowStepPreview`, `ProviderPreview` (23-59); `metrics` (61-94, 4 voci);
  `agents` (144-195, 5 voci); `workflow` (197-207, 4 step); `providers` (209-250,
  4 voci). Campi morti: `RunPreview.agents` (17), `RuntimePreview.daemon/host/
  model/modelMeta/autonomy` (253-258, 271-276), `ApprovalPreview.id` (262, 280).
  Restano vivi `runs`, `runtime.status`, `approval.agent/action/command/risk/expires`.
- **Classi CSS morte**: sidebar vecchia (`workspace-card*`, `nav-group*`, `nav-item__count/signal`, `runtime-mini*`, `sidebar__brand-copy/tagline`), topbar (`preview-pill*`),
  ex-home (`metrics`, `metric-card*`, `spark`, `agent-dots*`, `budget-ring*`, `team-orbit*`, `orbit-*`, `workflow-*`, `providers-panel`, `provider-list`, `provider-row*`, `key-dots*`, `legend-dot*`, `progress--workflow/tiny`),
  residui (`avatar--violet/xs`, `avatar-stack`, `content-grid`, `count-badge`, `eyebrow-spark`, `local-badge`, `mini-label`, `mono`, `page-head__actions/eyebrow`, `run-row__metrics/orb*`, `settings-preview-note`, `soft-badge__dot`, `workforce-note`).
  `mono` è solo una classe: NON togliere JetBrains Mono, `--font-mono` serve altrove.
- **Testi/i18n**: nessun framework i18n né file locale/chiavi; i testi morti sono i label delle fixture/componenti orfani (4 metriche, 5 agenti, 4 step, 4 provider, campi runtime) e spariscono con P0.
  Drift: il README promette un «badge nella topbar» che non esiste più in JSX (`preview-pill` morto); `test/setup.ts` imposta un titolo vecchio («Centro di orchestrazione»).
- **Dipendenze npm**: nessuna runtime inutilizzata. Tutte le icone lucide
  importate sono usate; quelle dei componenti orfani sono già tree-shaken. Le 3
  `@fontsource-variable/*` sono usate; `@testing-library/dom` non è importato
  direttamente (peer di RTL, tenuto per pnpm).
- **Peso**: il JS build non contiene stringhe/componenti orfani (`Release
  readiness`, `ProviderPool`, `team-orbit` assenti) ⇒ P0 non riduce il JS. I
  font sono il 51% del dist: i soli subset Latin (inter 48,4 KB + jetbrains-mono
  40,4 KB + newsreader 58,1 KB = 146,9 KB) tagliano ~262 KB di dist (-64% font),
  con accenti italiani coperti; `latin-ext` solo se servono altri alfabeti.

## Incoerenze di struttura

- `app.css` è il 45% del CSS (2.881 righe), `calm.css` è un override globale
  caricato per ultimo; 6 fogli importati in `main.tsx`, nessun CSS module.
  `settings.css` contiene in gran parte stili Usage; `providers.css` (nuovo)
  duplica il linguaggio calmo ma non i pattern.
- File monolitici: `ConversationView` 644 righe con 5 funzioni top-level
  (`StepIcon`, `ToolCallCard`, `renderInline`, `loopVerificationLabel`),
  `UsageSection` 409 (8 funzioni/5 sotto-componenti), `NewTaskDrawer` 334,
  `App` 311; `ProviderView` WIP è già 453.
- Preview: tipi, dati e formattazione mescolati (`formatConversationTokens/Cost`
  in `preview/conversations.ts`, `buildUsageSnapshot` in `preview/usage.ts`);
  `preview/providers.ts` si affianca senza uno schema comune.
- Test: un solo `test/App.test.tsx` (234 righe, 15 test) per tutte le schermate,
  asserzioni su testi italiani esatti (fragili col copy), nessun guard-rail CSS
  e nessun visual regression nel repo (solo `scripts/screenshot.mjs`, 4 schermate).

## Piano di pulizia

### P0 — rimozione componenti/fixture morte (rischio basso, beneficio alto su manutenzione)
File: eliminare `components/MetricsRow.tsx`, `TeamOrbit.tsx`, `WorkflowCard.tsx`,
`ProviderPool.tsx`, `lib/style.ts`; in `preview/dashboard.ts` togliere 23-59,
61-94, 144-250 e i campi indicati sopra; `config/navigation.ts:42`;
`config/brand.ts` (3 righe). Correggere README (badge topbar) e titolo in
`test/setup.ts`. Verifica: `pnpm typecheck` (`noUnusedLocals` fa da guardia),
`pnpm test`, `pnpm build`; il diff JS/CSS non deve cambiare (solo tree-shaking)
e `pnpm screenshot` per le 4 schermate. Rischio basso; recuperabile da git.

### P1 — consolidamento CSS (rischio medio, beneficio su bundle e manutenzione)
1. Eliminare le 146 regole interamente morte: `app.css` 138 regole / 1.179 righe
   / 18,9 KB (cluster maggiori: 215-289, 419-526, 810-957, 1291-1616, 1848-1950,
   2653-2866, più ~20 cluster minori: elenco esatto via script);
   `calm.css` 2/11/112 B (`page-head__eyebrow`, `settings-preview-note`);
   `settings.css` 2/15/211 B (`settings-preview-note`); `providers.css` WIP
   4/27/397 B (`provider-key*`); rivedere a mano le 8 regole parziali (7 app + 1
   providers).
2. Togliere dai legacy le 297 dichiarazioni oscurate da calm con stesso
   selettore+proprietà (app 248, settings 30, conversation 19) e le 46 regole
   che restano vuote; NON cancellare interi fogli in blocco: le 179 regole con
   classi ri-stilate possono contenere proprietà uniche. `!important` esiste
   solo nel blocco reduced-motion (righe 2613-2616), quindi non blocca gli
   override; attenzione ai `@media` legacy 2624-2881 (verifica separata).
3. Struttura finale: `tokens.css` + `base.css` (estratto da app.css: font/reset/
   layout/keyframes) + `calm.css` come base componenti, poi `screens/conversation.css`,
   `screens/usage.css` (da settings.css), `screens/providers.css`; eliminare
   `app.css` dopo l'estrazione. Rimuovere in parallelo le classi orfane WIP di
   `providers.css`.
Verifica: `pnpm build` → CSS atteso ~60-63 KB (-23/-27%), gz ~12-13 KB; 4
screenshot a width 1440/1340/1170/980/760; `pnpm test`; aggiungere
`scripts/audit-css.mjs` (classi CSS non referenziate = 0) come guardia CI.

### P2 — struttura cartelle/components (rischio basso/medio, solo manutenzione)
- `components/{shell,home,conversation,usage,providers}`; estrarre da
  `ConversationView` `ToolCallCard`/`StepIcon`, da `UsageSection` `UsageKpi`,
  `TokenChart`, `ModelMix`, `ModelTable`; spezzare `NewTaskDrawer`; spostare in
  `lib/` i formatter (`formatConversation*, buildUsageSnapshot`).
- Preview: `preview/types.ts` (o un file per dominio) con dati puri + fixture;
  accorpare `providers.ts` allo stesso schema; rimuovere i tipi morti. Test: un
  file per schermata (`home`, `settings-usage`, `conversation`, `providers`) +
  guardia classi CSS; opzionale visual regression. Verifica: `pnpm verify` +
  screenshot + nessun aumento di bundle.

## Miglior rapporto beneficio/rischio
1. **P0**: ~563 righe TS/TSX (4 componenti + `lib/style.ts` + ~191 righe di
   `preview/dashboard.ts` + config) — rischio nullo, nessun cambio visivo.
2. **Regole CSS morte**: 138 regole / 1.179 righe / 18,9 KB in `app.css`
   (+ calm/settings/providers) = -17% del CSS build, rischio basso se verificato
   con screenshot; taglio a più alta resa immediata.
3. **Font Latin-only**: -262 KB di dist (-64% dei font, -33% del dist totale),
   rischio basso/medio (solo glifi).
4. **Dichiarazioni oscurate da calm**: 297 dichiarazioni / 8,1 KB, rischio medio
   (cascata/media query) → dopo P0/regole morte.
5. **P2**: zero impatto bundle, solo leggibilità e testabilità; da fare dopo.
