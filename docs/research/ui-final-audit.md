# Audit finale "de-slop" UI desktop — verifica indipendente

> **Data:** 21 dicembre 2026 · **Perimetro:** Home, Impostazioni > Utilizzo, Conversazione, Provider & chiavi, drawer "Nuova attività", command palette — preview `http://127.0.0.1:4173`. · **Metodo:** Playwright/Chromium (1440×900; 320/375/768/1024), DOM, computed style, sorgente; nessuna visione immagini. **Read-only** (solo questo file scritto). · **Fonte di verità:** commit `8f8d391`; build servita 09:29 (`index-C_v3ocmO.css` 77.320 B, `index-BJLI1mAt.js` 273.818 B). Il WIP non tracciato in `services/` non tocca la UI. Docs in aggiornamento da altro agente: non valutate.

## 0. Verdetto

- **Il salto è reale e misurabile.** Il pavimento tipografico tiene: minimo visibile 11px (solo metadati: versione, contatore, tasti `Esc`); tutte le voci sotto i 12px sono passate da 24/104/100 a **1 per schermata**, e quel 1 è la versione in sidebar. Zero uppercase visibili, zero gradienti vivi, una sola ombra (anello inset sul filtro periodo), 0 glow.
- **Le 5 modifiche chiave sono atterrate**: conversazione a thread unico 1.100px con corpo 14px e Dettagli on demand; Utilizzo con 4 numeri, 1 grafico monocolore, 1 tabella a 5 modelli; home a colonna; drawer 440px senza scroll; palette 5 voci tutte reali. 16 test verdi, typecheck verde.
- **Non è finita.** Restano ~10 stringhe che riportano esattamente il gergo che i report volevano togliere (`runtime`, `backend`, `workspace`, `&`, `demo`) e un marker anteprima ancora ripetuto 4 volte in Home. I falsi affordance non sono spariti: le righe "In corso" aprono una conversazione demos **diversa** dall'attività cliccata, il select Modello non cambia nulla, un'attività "In pausa" sta ancora in "In corso".
- **Un problema nuovo, serio, su mobile:** il pannello Dettagli è un overlay `position: fixed` con backdrop ma senza `role="dialog"`, `aria-modal`, focus trap né blocco scroll; il focus resta sul pulsante dietro il backdrop e `Tab` percorre la pagina sotto.
- **Il debito CSS non è stato pagato e in proporzione è cresciuto:** 5.499 righe (da 6.459), bundle CSS −6% (77,3 KB vs 82,4 KB; il target del deadcode audit era 60–63 KB), 133/376 classi morte (35% vs 23%), 177 regole morte (~1.005 righe) di cui 142 in `app.css` (837 righe), 27 gradienti viola legacy ancora nel sorgente. `calm.css` è cresciuto a 1.129 righe e sovrascrive ancora 101 selettori di `app.css` su 339.

## 1. Numeri misurati (1440×900, stessi criteri dei report precedenti; prima → dopo)

| Schermata | nodi | bottoni | SVG | box* | testi | fs med. | <12px | ≥14px | ombre | grad. | colori bg | uppercase | alto doc |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Home | 128 → **86** | 8 → 11 | 11 → 6 | 8 → 3 | 46 → 32 | 11,5 → **13** | 24 → **1** | 8 → 9 | 0 → 0 | 0 → 0 | 11 → 5 | 0 → 0 | 900 → 900 |
| Utilizzo | 532 → **216** | 14 → 8 | 16 → 6 | 17 → 7 | 130 → 85 | 10 → **13** | 104 → **1** | 12 → 10 | 41 → **1** | 1 → 0 | 19 → 9 | 9 → **0** | 1.175 → **993** |
| Conversazione | 308 → **153** | 10 → 8 | 26 → 18 | 18 → 7 | 111 → 45 | 10 → **13** | 100 → **1** | 4 → 6 | 5 → **0** | 0 → 0 | 23 → 9 | 5 → **0** | 900 → 900 |
| Provider (nuova) | — → 146 | — → 5† | — → 5 | — → 5 | — → 75 | — → 12 | — → 1 | — → 6 | — → 0 | — → 0 | — → 9 | — → 0 | — → 1.118 |

\*box = nodi visibili con raggio ≥4px, sfondo o bordo, con figli. †solo shell (4 nav + Cerca): la schermata è readonly, 0 controlli propri.  
L'unico <12px per schermata è `.runtime-line__version` (11px, metadati). Contrasto campionato: `--faint` ora `#9a8e7d` = 6,00:1 su sidebar (prima 3,64–4,44 su superfici rialzate). **Il pavimento tipografico regge.**

| Overlay (scope interno) | nodi | bottoni | testi | ≤11px | uppercase | misura | note |
|---|---|---|---|---|---|---|---|
| Drawer | 77 → **40** | 8 | 29 → **17** | 26 → **1** (contatore 11px) | 0 | 490×900 → **440×900** | scrollHeight 940 → **900** (nessuno scroll anche a 320×700); 4 badge demo → 0; avanzate chiuse di default; restano 8 controlli visibili (3 segmenti autonomia) |
| Palette | 126 → **52** | 11 → 6 | 37 → **15** | 26 a 10px → **2** (kbd `Esc` 11px) | 11 → **0** | 630×486 → **560×329** | 11 voci (7 "Pianificato") → **5 voci tutte reali**, 9 SVG |

## 2. Le 5 modifiche chiave: cosa è cambiato, cosa resta

1. **Conversazione** — fatta: 3 pannelli → 1 thread 1.100px + `<aside>` Dettagli 320px on demand (a 1440 il thread scende a 764px); corpo 14px/23,1px in Inter; composer 14px; `h1` 25px Newsreader; `h3` 13px senza uppercase; zero glow/ombre/viola; niente menu slash; tool card = riga `<details>` espandibile; "Loop annidati/Verifier/replan" sono in "Avanzate" chiuso e in italiano. Resta: Dettagli non è un dialog su mobile (v. §3.2); il select "Modello" è l'unico controllo che non produce alcun effetto; mancano stati vuoti ("nessuna conversazione/messaggio") e "Nuova conversazione"; "Budget" e "Finestra usata" sono ancora i termini inglesi/interni che il copy audit proponeva di rinominare.
2. **Utilizzo** — fatta: KPI/colori Tailwind/donut/barre a 5 colori spariti; 4 numeri (Token totali, Richieste, Costo stimato, Cache), 1 grafico monocolore (30 barre `div`), 1 tabella 7 colonne a 12–13px, 0 uppercase; 216 nodi (era 532), 993px (era 1.175), 0 voci sotto 12px. Resta: "Cache" è il 4° numero non previsto dal target (accettabile), la tabella a 320 nasconde Provider/Richieste/Cache (`display:none`, nessuno scroll orizzontale: si perde dato, non layout); la nota dice "nessun backend collegato".
3. **Pavimento tipografico** — fatto: minimo 11px su metadati; `select` e input in Inter; nessun `text-transform: uppercase` vivo; scala 11–58px con 8/9/10 scale distinte (erano 11/12/10). Resta: 11px per contatore e kbd è dentro la regola del design system (metadati ≥11) ma sotto il target "12px per palette/footer"; i CSS legacy contengono ancora 6 `uppercase` (in regole però oscurate/morte).
4. **Home inbox** — fatta: 1 colonna, niente topbar, niente pannelli incorniciati, 3 box (erano 8), 32 testi (46), 0 ombre/gradienti, righe attività con 3 dati (titolo, contesto, stato) invece di 6. Resta: 3 righe "In corso" sono ora bottoni che aprono sempre `#/conversations/usage-client` (il `runId` è ignorato) → affordance falsa; una riga è "In pausa" dentro "In corso" (contraddice l'inbox); il contesto espone ancora `myagent-core`/`mYagent app` e "4 agenti"; i bottoni sono saliti 8 → 11 per le righe cliccabili; 4 menzioni di anteprima/esempio in Home (sidebar "Anteprima locale", meta "Dati di esempio", footer "Dati di esempio · anteprima locale, nessun server collegato", titolo "Da approvare"): ridotte da 6, ma il "un solo indicatore" non è raggiunto; "Da approvare" senza scadenza/empty state.
5. **Drawer / palette** — fatte: drawer 440px, 940 → 900 senza scroll (fits anche 320×700), 0 badge demo, Sparkles e preview-note rimossi, avanzate `<details>` chiuse, copy italiana ("Pianificazione automatica", "Passaggi massimi", "Revisione del piano"); palette 5 comandi reali, 0 "Pianificato", gruppi/hint ripetuti via, 560×329. Resta: la nota del drawer dice "l'invio non è collegato al **runtime**" (la parola che il copy audit vietava); "Avvia attività" disabilitato si affida al solo `title` (hint non visibile); chiudendo il drawer aperto dalla palette il focus finisce su `BODY` (bug già segnalato, non risolto).

## 3. Cosa resta e cosa è peggiorato

### 3.1 Copy / onestà (10 stringhe, tutte sorgente)
- `NewTaskDrawer.tsx:280` "Anteprima: l'invio non è collegato al runtime."; `Sidebar.tsx:44` aria-label "Stato del **runtime** (dati di anteprima)" — parola vietata dal glossario, anche in AX.
- `UsageSection.tsx:199` "Dati di esempio · nessun **backend** collegato."; `preview/conversations.ts:116` titolo "Collega Utilizzo al **backend**" (visibile come h1 e nella select thread).
- `SettingsView.tsx:12` "Preferenze e consumi del **workspace**." (`workspace` non tradotto; e "Preferenze" non esistono: c'è solo Utilizzo).
- "**Provider & chiavi**" in sidebar, h1, palette, titolo documento: il copy audit chiede "Provider e chiavi" (& → e).
- `ApprovalsCard.tsx:53` "Decisione **demo** registrata · nessun comando eseguito." vs toast `App.tsx:141` "Decisione registrata solo nell'anteprima." — due formulazioni, una riporta "demo".
- `SettingsView.tsx:23` "In arrivo: Generale, Autonomia, Notifiche, Server": onesto ma è un annuncio di 4 voci senza porta; con la tab Provider rimossa, Impostazioni è un wrapper attorno a un solo tab.

### 3.2 Mobile / accessibilità (nuovo)
- **Dettagli mobile**: a ≤760/480 diventa `position: fixed` 360px (320 a 320px) con backdrop `rgba(8,6,4,.62)`, ma senza `role="dialog"`, `aria-modal`, focus trap o scroll lock. Aperto da tastiera il focus resta su "Dettagli"; `Tab` va a summary tool-card, textarea, Pausa/Invia (sotto il backdrop), poi al pannello; `Esc` chiude e ripristina il focus. Su desktop invece è un `<aside>` in-flow: ok.
- A ≤760px `.sidebar` è `display:none` (`app.css:2539`, regola legacy preesistente) e **non esiste navigazione alternativa**: le 4 voci spariscono; su Home c'è solo l'icona Cerca (apre la palette), altrove "Cerca" in topbar. Su telefono si naviga solo dalla palette: scopribilità bassa, e la 4ª voce (Provider) è di fatto irraggiungibile senza.
- Nessun overflow orizzontale a 320/375/768/1024 in nessuna delle 4 viste, drawer e palette (verificato); nessun troncamento con ellissi. La palette intrappola `Tab` sull'input; il drawer intrappola `Tab`. Buone basi ARIA/focus-visible (`:focus-visible` globale 2px lilla: prima il composer non aveva outline).

### 3.3 IA / falsi affordance
- **Tab Provider rimossa, sidebar sì**: Provider & chiavi è ora 4ª voce top-level e schermata read-only; Impostazioni ha un solo tab (Utilizzo). La proposta IA era Provider dentro Impostazioni e "Attività" come 4ª voce: la scelta è coerente solo a metà — due ingressi allo stesso posto (sidebar + palette), un Settings che promette "Preferenze" e nega "In arrivo", una schermata di sola lettura senza percorso per aggiungere una chiave ("nessun modello" resta un vicolo cieco).
- **Controlli senza effetto**: select Modello in conversazione (cambia stato locale, non influenza nulla, si resetta cambiando thread); righe "In corso" → conversazione sbagliata; "Pausa/Riprendi" onesto (toast) ma locale; "Approva/Rifiuta" locali e onesti ("Dati di esempio" + esito), il resto del mockup è dichiarato.
- **Onestà migliorata**: provider davvero read-only (0 bottoni, 1 nota "Anteprima · dati di esempio"); palette senza "Pianificato"; drawer e conversazione dichiarano "non inviato"/"anteprima" solo al momento dell'azione; niente "Operativo (demo)" con pallino verde.
- **Mancano ancora**: empty state (0 attività, 0 richieste, 0 conversazioni, periodo senza consumo), stati di caricamento/errore, una "Nuova conversazione" (l'unico entry point è ancora il drawer "Nuova attività" con 8 controlli).

### 3.4 CSS / codice morto
- **Non pagato**: 5.499 righe CSS (−15%); `app.css` 2.646 righe/48,4 KB; `calm.css` 1.129/17,8 KB (era 876); bundle CSS 77.320 B (era 82.373, **−6%**), lontano dal target −23/−27% del deadcode audit.
- **Morte in proporzione aumentata**: 133/376 classi non referenziate (35% vs 23%); 177 regole interamente morte (~1.005 righe): `app.css` 142 regole/837 righe, `calm.css` 35/168. Tra queste `.soft-badge*`, `.preview-note`, `.usage-kpi*`, `.usage-mix-card`, `.conv-command-menu`, `.conv-history__item`, `.chat-user-bubble`, `.team-orbit*`, `.metric-card*`, `.workflow-*`, `.provider-row*`, `.key-dots*`, `.nav-group*`, `@keyframes node-pulse`.
- **Legacy ancora vivo nel sorgente**: `app.css` 27 gradienti (viola `#8b5cf6`/`#6d28d9`/`rgba(124,58,237)`), 25 `box-shadow`, 5 keyframes, 6 `text-transform: uppercase`, 4 `!important`; `calm.css` 18 ombre. Oggi i computed sono puliti **perché** `calm.css` (caricato dopo) li copre: 101/339 selettori di `app.css` sono ri-dichiarati in `calm.css`. È una trappola per il prossimo che tocca la cascata.
- **Orfani**: i 4 componenti (`MetricsRow`, `TeamOrbit`, `WorkflowCard`, `ProviderPool`) e `lib/style.ts` sono spariti; nessun TSX irraggiungibile; `preview/dashboard.ts` 286 → 63 righe; restano 10 export di soli tipi non usati fuori file (basso impatto), prop `onNotice` inutilizzata in `ProviderView`, e `test/setup.ts` con il vecchio titolo "Centro di orchestrazione". 16 test verdi + `tsc --noEmit` verde, ma niente guardia CSS né visual regression: i test asseriscono copy, non lo stile.

## 4. Verdetto: quanto è "umana/semplice" ora

**Molto più di prima, ma non ancora finita.** La lettura è passata da dashboard a pagina: conversazione, Utilizzo e Home si capiscono a colpo d'occhio, il gergo di motore è stato spinto dietro "Dettagli/Avanzate", i colori e le ombre da template sono quasi del tutto usciti. La distanza residua non è visiva: è **di fiducia e di rifinitura** — le 10 stringhe rimaste, due affordance che mentono, un mobile non finito e un CSS che nasconde il vecchio tema sotto un override. Chi apre l'app oggi non direbbe "AI slop"; direbbe "anteprima curata con qualche bug".

**Proposte in ordine di impatto**
1. **Rendere veri o assenti i controlli** (S–M): righe "In corso" → conversazione giusta o non cliccabili; select Modello → o cambia davvero qualcosa o via; "In pausa" fuori da "In corso" (o sezione "Da riprendere"); empty state minimi (0 attività / 0 richieste / nessun messaggio). È ciò che rende l'app credibile.
2. **Passata copy unica** (S, ~10 stringhe + test): `runtime` → "l'invio non è ancora collegato" (drawer) e aria sidebar; `backend` → "nessun server collegato"; `workspace` → "dei consumi"; "Provider e chiavi"; un solo marker "Anteprima · dati di esempio" per schermata (Home: da 4 a 1); "Decisione demo" allineata al toast; "Budget"→"Limiti", "Finestra usata"→"Contesto usato"; `SettingsView` senza "Preferenze" e senza la lista "In arrivo" (o con una CTA reale).
3. **Dettagli mobile come dialog vero** (S): `role="dialog"`, `aria-modal`, focus trap, focus su titolo all'apertura, `overflow:hidden` sul body, focus di ritorno su chiusura; aggiungere una navigazione mobile (menu a scomparsa) perché ≤760px la sidebar sparisce senza rimpiazzo; ripristinare il focus palette → drawer.
4. **Pulizia CSS con guardia** (M): cancellare le 177 regole morte (~1.005 righe), togliere gradienti/ombre/`uppercase` legacy da `app.css`, assorbire in `app.css`/foglio proprietario le regole vive di `calm.css` (o eliminare `calm.css` dopo l'assorbimento), script `audit-css` in CI e 4 screenshot a 1440/1024/375/320 come regressione. Target realistico: < 65 KB CSS, 0 classi morte.
5. **Decidere l'IA di Impostazioni** (M): Provider dentro Impostazioni (o un Settings con sezioni reali); una sola voce di navigazione per cosa; nulla che prometta preferenze inesistenti.

**Rischi di regressione**
- **Pulizia CSS**: `calm.css` oggi *supprime* il tema viola legacy (`app.css` ha ancora gradienti `#8b5cf6`). Eliminare dichiarazioni/override senza screenshot e test visivi può far riemergere il vecchio look proprio dove il calmo è più fragile (palette, toast, pannelli).
- **Semplificare ancora senza stati**: togliere controlli/etichette senza empty state e onboarding trasforma "Provider read-only" e "Impostazioni con 1 tab" in vicoli ciechi al primo avvio; i 16 test verificano la copy, non il comportamento, quindi regressioni di focus/mobile restano verdi.

**Limiti:** niente screen reader reali né axe-core (controlli manuali DOM/AX); nessuna visione degli screenshot (giudizio da misure e codice); README/design doc esclusi di proposito (in aggiornamento da altro agente).

---

**Verdetto (3 righe):** il de-slop visivo è riuscito (pavimento 11–14px, 0 uppercase/gradienti vivi, thread 1.100px, Usage 216 nodi, home 86); la fiducia no: restano 10 stringhe di gergo e 2 affordance false. Il debito CSS è rimasto (5.499 righe, 177 regole morte, sovrapposizione `calm` su `app`) e il nuovo pannello Dettagli mobile non è un dialog accessibile.

**Top 3 next step:** (1) controlli veri o assenti + empty state; (2) passata copy unica (runtime/backend/workspace/&/demo + un solo marker anteprima); (3) Dettagli mobile con focus trap e navigazione mobile; poi pulizia CSS con guardia.
