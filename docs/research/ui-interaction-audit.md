# Revisione interazioni e onestà percepita — anteprima UI (Fase 3)

> **Data:** 21 dicembre 2026 · **Perimetro:** `apps/desktop` su `http://127.0.0.1:4173` (`#/`, `#/conversations/usage-client`, `#/settings/usage`, `#/providers`) · **Metodo:** lettura del sorgente + Playwright/Chromium headless (1600×900, 1280×800, 1280×720, 1024×768) · **Vincolo:** READ-ONLY, nessuna modifica a codice o altri docs.
>
> **Snapshot:** il sorgente è cambiato durante la revisione (aggiunta `ProviderView` alle 08:03–08:09, `dist` ricostruita alle 08:09 e 08:12). Questo documento riflette la build a 4 schermate ricontrollata alle 08:15; modifiche successive non sono coperte.

## 1. Esito in breve

- **62 controlli interattivi visibili** (10 home, 17 conversazione, 16 impostazioni, 19 provider), più palette (11 voci: Nuova attività + 4 disponibili + 6 pianificate) e drawer (10): la maggior parte è locale o decorativa; solo navigazione, approvazioni, drawer, thread, provider, range e pausa cambiano stato, e sempre solo in memoria.
- **Falsi affordance:** 4 tab Impostazioni su 6 (Generale, Autonomia, Notifiche, Server) sono cliccabili ma non fanno nulla (solo toast; "pianificata" è solo in `aria-label`/`title`); 7 comandi slash sono descritti come azioni reali ma sono testo inerte.
- **Onestà:** la card "Da approvare" non ha marker demo prima del click, mostra un countdown statico e chiama "gestita" una decisione solo UI; il footer Usage dichiara "Costo stimato dal backend" mentre i dati sono generati nel client; "Le azioni sensibili richiedono sempre una conferma esplicita" asserisce una policy non implementata; il toast dei tab pianificati dice ancora "è attiva solo la sezione Usage" mentre Provider è attiva.
- **Provider & chiavi** è la schermata più onesta (nota "Anteprima locale" + toast per ogni azione + "simulato" nel test), ma "Aggiungi chiave" crea una chiave finta che appare "Operativa" e non si può rimuovere; le chiavi restano verdi sotto un provider disabilitato.
- **Focus:** X/Esc/Annulla ripristinano correttamente; click su backdrop/overlay, catena palette→drawer e navigazione da tab Provider lasciano il focus su `BODY`; con drawer aperto il toast non è raggiungibile da tastiera.
- **Stato perso:** cambio thread o cambio vista azzerano bozza, modello, pausa e range senza avviso; la selezione del thread non è nell'hash (reload/back tornano al primo); lo stato Provider sparisce al reload.
- **Rumore "demo":** drawer 4 badge + nota, conversazione 3 + 2 frasi, impostazioni 3 + 2 frasi, provider 3 + 2 frasi, palette 1; più "Operativo (demo)" con pallino verde.
- **Stati:** nessun loading/pending/errore; empty solo nella palette; il toast funziona (6 s, pausa hover/focus) ma a 1024×768 copre il composer.

## 2. Tabella completa azione → comportamento → problema → proposta

| # | Azione visibile | Comportamento verificato | Problema | Proposta | Pri |
|---|---|---|---|---|---|
| 1 | Skip link "Vai al contenuto" | Va a `#main-content`; dopo Invio il focus resta su `BODY`, il Tab successivo va a "Nuova attività" | Il focus non si posa su main/h1; lo screen reader non annuncia il salto | `main tabindex="-1"` e focus su h1 | P2 |
| 2 | Sidebar: Panoramica / Conversazioni / Provider & chiavi / Impostazioni | Cambia hash e vista; back/forward ok; focus resta sulla voce; uscendo si perdono bozza, modello, pausa, range | 4 voci contro 10 nella palette; stato locale volatile | Allinea l'IA; solleva lo stato o avvisa della perdita | P2 |
| 3 | Topbar "Cerca · Ctrl K" | Apre la palette; Esc ripristina il focus sul bottone; click fuori → `BODY`; Ctrl+K non fa toggle; focus input differito | Perdita focus su click fuori; "Cerca" apre anche comandi; kbd "Ctrl K" fisso | Toggle; focus immediato; etichetta "Comandi"; kbd adattivo | P2 |
| 4 | Topbar "+" (icona) | Apre il drawer; focus su textarea; Esc/X/Annulla ripristinano il focus sul "+" | Duplica "Nuova attività" già visibile in home; title solo hover | In Panoramica tieni solo il primario; altrove "+" | P2 |
| 5 | "Nuova attività" (header home) | Apre il drawer con focus su textarea | Terzo entry point per la stessa azione (header, "+", palette) | Un primario + palette | P2 |
| 6 | "Approva" e "Rifiuta" | Decisione solo locale: meta "gestita", esito inline "(solo UI)" + toast identico; reload → pending; nessun pending/undo; card senza badge demo e con "scade alle 09:42" statico | L'azione più sensibile sembra reale prima del click; esito "gestita" ambiguo; footer promette una policy non implementata | Badge "Richiesta demo" nella card; via/relabel countdown; esito "Decisione demo registrata"; footer "In produzione…"; pending/errore in Fase 4 | P0 |
| 7 | Righe "In corso" (3) | Solo stato; `li`, cursor auto, nessun link/"Apri" | Non c'è modo di aprire un'attività; la lista suggerisce click per convenzione | Rendi le righe link a Conversazioni o aggiungi "Apri" | P2 |
| 8 | Toast (X, auto-dismiss) | 6 s (misurati ~6,3); hover/focus sospendono e al leave ripartono da 6 s; una sola alla volta (sostituisce); `role=status`; pointer-events auto | A 1024×768 copre il composer (y 545–601; composer da 581); a 1600 copre inspector/grafico/tabella; con drawer aperto la X non è raggiungibile | Posizione che eviti composer/pannelli; coda/durata; X raggiungibile o toast nel dialogo | P1 |
| 9 | Runtime "Operativo (demo)" + footer "Dati demo…" | Visibili in sidebar/home; altrove badge locali | "Operativo" con pallino verde contraddice "anteprima locale"; marker frammentati | Un banner globale "Anteprima · dati demo", senza pallino verde | P1 |
| 10 | Palette: "Nuova attività" | Chiude la palette, apre il drawer, focus su textarea | Chiudendo il drawer con Esc/Annulla il focus va su `BODY` (l'opener era l'input palette, smontato) | Ricorda il trigger precedente alla palette e ripristinalo | P1 |
| 11 | Palette: 4 voci disponibili | Naviga; il focus torna al trigger se ancora montato, altrimenti `BODY`; la voce corrente non è marcata | Dopo la navigazione il focus non va a h1/main; nessuno stato "sei qui" | Focus su h1/main; `aria-current` nella lista | P2 |
| 12 | Palette: 6 voci pianificate | Restano cliccabili; hint "Pianificato" visibile; Enter/click → toast e chiude; il footer dice "apri" | Lista mista tra azioni e annunci; "apri" per ciò che non apre | Gruppo "In arrivo" separato o azione "avvisa"; footer coerente | P2 |
| 13 | Palette: ricerca e stato vuoto | Filtra label/gruppo/hint; reset a ogni apertura; "Nessun comando…"; Enter su vuoto non fa nulla | Match anche su "pianificato"/"apri" (hint) | Ricerca su label/gruppo; hint fuori dal match | P2 |
| 14 | Palette: tastiera e ARIA | Frecce con wrap, Enter, Esc, Tab riporta all'input, `aria-activedescendant`, `inert` su app-shell | Al primo frame il focus è su `BODY`; click su overlay chiude e perde il focus | Focus sincrono all'apertura; ripristino focus su overlay | P2 |
| 15 | Drawer: apertura/chiusura | Textarea focus immediato; Tab/Shift+Tab intrappolati; Esc/X/Annulla → focus al trigger; backdrop click → `BODY`; Ctrl+K bloccato | Perdita focus su backdrop; aperto da palette il focus non torna a nessuno | Ripristino focus anche su backdrop; trigger esplicito passato al drawer | P1 |
| 16 | Drawer: Obiettivo + contatore | 0/4000, maxLength 4000; Avvia disabilitato se vuoto/whitespace; motivo solo in `title` del bottone disabilitato (non focusabile) | Il motivo del disabled non è leggibile da tastiera/touch; Invio nel textarea va a capo | Messaggio inline/aria-live; hint su Invio | P2 |
| 17 | Drawer: Autonomia (3 radio) | Frecce cambiano selezione con wrap, `aria-checked`, focus gestito | — | Ok | — |
| 18 | Drawer: Auto Prompting | Off disabilita Round e Plan Review e spegne Plan; riaccendendo Plan resta off; visibile "Loop annidati" vs nome accessibile "Auto Prompting" | Label-in-name (voice control); badge demo | `aria-labelledby` al testo visibile; un badge unico | P2 |
| 19 | Drawer: Round massimi | Select 1–3; disabled se Auto off; hint "Cap 5 lato motore" | UI max 3 contro "Cap 5" | Allinea hint (cap 3) o opzioni | P2 |
| 20 | Drawer: Plan Review | Switch; disabled se Auto off; riavvia off; "Pianifica prima" vs "Plan Review" | Label-in-name; badge demo | Come sopra | P2 |
| 21 | Drawer: Modello / Budget | Righe statiche "Auto · bilanciato" / "2,00 $ · 20 iterazioni", non modificabili, badge demo | Sembrano impostazioni ma sono info; 4 "demo" in un drawer | Riepilogo read-only in Fase 4 o un badge unico | P2 |
| 22 | Drawer: "Avvia attività" | Valida; feedback inline + toast; drawer resta aperto, obiettivo resta, bottone ancora attivo; modifica obiettivo pulisce il feedback; riaprendo la bozza resta | Feedback doppio; nessuno stato "inviato"; "Fase 4" è jargon interno | Un solo feedback; stato "bozza non inviata"; pulisci/disabilita dopo l'invio; copy utente | P2 |
| 23 | Cronologia (3 thread) | Cambio istantaneo di titolo/stato/messaggi/modello/inspector; input, pausa, modello e notice si azzerano senza avviso; hash invariato | Bozza persa; reload/back riportano al primo thread | Hash per thread; bozza per thread; non azzerare in silenzio | P1 |
| 24 | Modello (select) | Cambia solo `provider · meta`; nessun toast; reset al cambio thread; attivo su thread completati/in pausa; non cambia il run | Controllo cosmetico che sembra agire sul run; scelta persa | Lega la scelta al thread e persisti; "si applica al prossimo messaggio"; disabilita su conclusi | P1 |
| 25 | Menu slash | "/" apre 5 comandi (7 totali; /tools e /help solo filtrando), frecce/Enter/click inseriscono `comando + spazio`, il menu chiude; invio → "nessun messaggio inviato"; nessun comando eseguito | 7 comandi descritti come azioni reali ("Avvia un'attività", "Mostra o modifica il piano") ma sono testo; nessun marker anteprima nel menu; `aria-expanded` su textarea senza `role=combobox` | Rimuovi il menu o marcalo "Comandi demo · non eseguiti"; all'invio riconosci "/" e rispondi "comando non eseguito"; combobox corretto | P0 |
| 26 | Composer (textarea, Invio/Shift+Invio) | Invio invia, Shift+Invio va a capo, IME protetto; hint "/" e "Shift+Invio"; 2 righe fisse, scroll interno | Nessun auto-grow; il testo inviato resta nel campo | Auto-grow fino a N righe; svuota dopo invio | P2 |
| 27 | "Invia" | Disabilitato se vuoto; click/Invio mostra un notice sotto il composer, non pulisce l'input, nessun toast/pending, nessun messaggio aggiunto | Il testo resta e può sembrare inviato; feedback lontano dal bottone; "Fase 4" jargon | Pulisci o marca "bozza"; notice vicino al composer; copy "non inviato in anteprima" | P1 |
| 28 | "Ferma" / "Riprendi" | Solo su thread attivo; chip → "In pausa", typing sparisce, toast; "Riprendi" inverte; il thread nativo "In pausa" non ha Riprendi; stato perso al cambio thread | "Ferma" in realtà sospende; due thread "in pausa" con affordance diverse; stato volatile | Rinomina "Pausa"/"Riprendi"; offri Riprendi su ogni thread in pausa; persisti | P1 |
| 29 | Tool card (`details`) | Native, tastiera ok; prima aperta, altre chiuse; stato e chevron | Solo densità | Ok; valuta default chiuso | P2 |
| 30 | Inspector "Dettagli run" | 5 sezioni read-only (Budget, Loop, Contesto, Permessi, Eventi) + badge demo | Terza colonna ridondante col thread (piano/loop ripetuti) | Toggle "Dettagli" chiuso di default o drawer laterale | P2 |
| 31 | Reload / deep-link conversazione | `#/conversations/usage-client` riapre il primo thread anche se ne era selezionato un altro; input/pausa/modello persi | Link e refresh non riproducono lo stato | Includi `thread` nell'hash; persisti bozze | P1 |
| 32 | Provider: switch "Abilita {provider}" | Disabilita solo la card: `aria-checked` false, stato "Disabilitato", summary "1 disabilitato", toast; Test e Aggiungi chiave restano attivi; riabilita ok; reload ripristina | Sotto il provider disabilitato le chiavi restano "Operative" (verdi); il nome accessibile "Abilita X" non dice lo stato, l'etichetta visibile "Abilitato/Disabilitato" è `aria-hidden`; title solo hover | Chiavi/stato coerenti o nota "non usate finché disabilitato"; etichetta visibile collegata allo switch; niente solo title | P2 |
| 33 | Provider: "Aggiungi chiave" | Aggiunge una riga finta (`sk-proj-…demo1`, "Aggiunta demo", `fp_demo01`, "Operativa", priorità 3, "Nessun tetto di spesa"); aggiorna "Chiavi · 4" e summary 9→10; toast "chiave demo… nessuna chiave creata"; nessun input, nessuna rimozione; reload la cancella | La chiave finta è verde e non rimovibile; il bottone non dice "demo" (lo dicono nota e toast) | Etichetta "Aggiungi chiave demo" o stato "Demo"; "Rimuovi" per le chiavi aggiunte | P2 |
| 34 | Provider: "Test connessione" | Istantaneo (~36 ms): "Ultimo test · adesso · 564 ms · simulato nell'anteprima" + toast "simulato, nessuna richiesta"; su provider disabilitato aggiunge l'avviso; latenze fisse; nessun loading | Onesto; manca solo un pending coerente col mock (accettabile) | Ok; in Fase 4 pending/esito/errore reali | P2 |
| 35 | Provider: card, chip, chiavi | Read-only: strategia (`title`), gruppo, condivisione, budget (`aria-valuetext`), fingerprint (`title`), ultimo test, nota quota; 4 provider, 9 chiavi; nessuna azione per chiave | 12 azioni in schermata (3 × 4 card); tooltip su `span` non focusabili; "2 da attenzionare" statico | Menu "…" per card o dettaglio on-demand; tooltip accessibili; conteggi derivati | P2 |
| 36 | Tab Impostazioni (6) | "Usage" attivo; click su Usage no-op; **Provider** naviga a `#/providers` (focus su `BODY`); Generale/Autonomia/Notifiche/Server abilitati e cliccabili → solo toast; "pianificata" solo in `aria-label`/`title`; il toast dice "è attiva solo la sezione Usage" (falso: Provider è attiva) | 4 controlli su 6 senza effetto sembrano disponibili; messaggio di disponibilità stale; cambio schermata senza focus | Solo Usage/Provider; gli altri 4 in un blocco "In arrivo" non interattivo o disabled con badge visibile; correggi il toast; focus su h1 | P0 |
| 37 | Range 7g / 30g / 90g | Aggiorna periodo, KPI, grafico, tabella, `aria-pressed`, `aria-live`; uscendo si resetta a 30g | Reset non segnalato; stato non in URL | Persisti in hash/query o accetta il reset | P2 |
| 38 | Grafico token | Barre con `title` per giorno, ma plot `aria-hidden`; il grafico espone solo totale/max | Valori per giorno non raggiungibili da tastiera/SR | Tooltip accessibile o tabella/lista alternativa | P2 |
| 39 | Footer tabella Usage | "Costo stimato dal backend; nessun prezzo è calcolato nel client." | **Falso** in questa anteprima: i dati sono generati in `preview/usage.ts` nel client, nessun backend | "Costo dimostrativo generato nel client; nessun prezzo reale"; in Fase 4 tornerà vero | P1 |
| 40 | Marker demo Usage | 3 "demo" visibili + "Anteprima locale" + "dimostrativi" + caption SR | Ridondanza | Un banner di area; tieni solo la precisazione sui prezzi | P1 |

## 3. Stati mancanti

- **Loading/pending:** nessuno (Approva, Invia, Ferma, cambio modello, test provider, range sono istantanei); i componenti non hanno slot pending/error. In Fase 4: Approva → "Invio…" + disabled + errore con retry; Invia → pending e messaggio accodato; modello → "applicazione…"; test provider → spinner + esito/errore.
- **Empty:** solo la palette ha "Nessun comando…"; thread, run, Usage e lista chiavi non hanno varianti a zero (fixture sempre piena; il test provider è sempre `ok: true`). Da progettare per Fase 4.
- **Errori:** nessuno stato, nessun toast d'errore, nessun retry; non testabile senza backend.
- **Disabled:** corretto su Avvia, Round e Plan Review; i 4 tab pianificati non sono disabled; il motivo di Avvia disabilitato è solo un `title` su elemento non focusabile.
- **Toast:** auto-dismiss 6 s, pausa hover/focus, un solo slot, niente Undo; copre composer/inspector come da #8; X irraggiungibile nel drawer; sostituisce senza coda (un'azione copre il feedback della precedente).
- **Feedback:** ok per Approva/Rifiuta, Avvia, Ferma, voci pianificate, range, tutte le azioni Provider; manca per cambio modello e cambio thread; Approva e Avvia duplicano inline+toast.
- **Focus:** ok X/Esc/Annulla e Ctrl+K→Esc dal textarea; rotto backdrop, overlay palette, palette→drawer, navigazione Provider e chiusura toast; nessun focus a main/h1 dopo navigazione; skip link lascia focus su body.
- **Reload:** tutto locale, reset completo (approvazione, bozza conversazione, thread, range, chiavi aggiunte e switch Provider); la bozza drawer sopravvive alla chiusura, non al reload.

## 4. Ridondanze, attrito, doppioni

- **Marker "demo":** home 2 + 1 "anteprima"; conversazione 3 + "Thread dimostrativi" + "Anteprima locale"; impostazioni 3 + "Anteprima locale" + "dimostrativi"; provider 3 + 2 "anteprima"; drawer 4 + nota; palette 1. → un banner globale, e una nota locale solo dove serve (costi, approvazioni, invio, azioni Provider).
- **"Nuova attività" in 3 posti** (header home, "+" topbar, palette): su Panoramica bottone primario e "+" sono adiacenti e fanno la stessa cosa.
- **Tre pattern per il "pianificato":** la sidebar nasconde 6 voci, la palette le elenca con hint, Impostazioni ne mostra 4 come tab abilitati + toast; i toast ripetono "sono disponibili solo Panoramica, Conversazioni, … e Impostazioni > Usage" (uno è rimasto indietro e dice "solo Usage").
- **Doppio feedback** per Approva/Rifiuta e Avvia (stesso messaggio inline + toast).
- **Densità:** Usage ha 6 tab + 3 range + 4 KPI + 2 grafici + tabella; la conversazione è a 3 colonne con inspector di 5 sezioni; Provider ha 12 azioni in 4 card. La stessa quota per modello compare in donut, legenda, tabella e footer.
- **Microcopy:** "Cerca" apre comandi; il footer della palette dice "apri" anche per voci pianificate; "Fase 4" e "Cap 5 lato motore" sono dettagli interni; "Operativo (demo)" con pallino verde; "Modello Auto · bilanciato" nel drawer vs modello specifico in conversazione; "Aggiungi chiave" / "Test connessione" non nominano il demo (lo fa la nota di schermata).

## 5. Coerenza dei pattern

- **Elementi apribili:** righe "In corso" statiche, thread `<button>`, tool card `<details>`, palette `<button>`, provider card `<article>` con azioni interne: nessun pattern unico; "Apri" esiste solo come hint nella palette.
- **Tooltip:** solo `title` nativo su tab pianificati, Avvia disabilitato, "+", range, switch/chip/fingerprint Provider: non visibile da tastiera/touch; meglio badge o testo visibile.
- **Selezione:** `aria-current` (nav, thread), `aria-pressed` (range), `aria-checked` (radio/switch), `aria-selected` (palette) sono coerenti; i tab Impostazioni sono bottoni semplici (accettabile) ma il "pianificato" non è visivo.
- **Bottoni:** primari coerenti (Nuova attività, Approva, Avvia, Invia); Rifiuta/Ferma sono ghost, senza tono di pericolo; le azioni Provider sono ghost `button--sm`, coerenti.
- **Hover/focus:** focus ring globale presente, focus trap del drawer ok; hover ok su thread/tool/palette/provider, assente su righe "In corso" (coerente col non cliccabile).

## 6. Cosa tagliare (max 3 controlli per schermata)

- **Impostazioni:** da 6 tab a 2 reali (Usage, Provider) + eventuale "Altre sezioni (in arrivo)" non interattivo. Controlli: range (3) + tab reali (2).
- **Panoramica:** 3 controlli (Nuova attività, Approva, Rifiuta) + ricerca globale; togli il "+" dalla topbar su Panoramica.
- **Conversazione:** sposta Modello e "Dettagli run" dietro un toggle; composer con 2 azioni (Invia + Pausa nel chip di stato); slash menu rimosso o ridotto a 3 voci marcate demo; cronologia compatta.
- **Provider:** 12 azioni (3 per card × 4) → switch inline + menu "…" per card (Test/Aggiungi chiave); dettaglio chiavi on-demand.
- **Drawer:** chiudi Auto Prompting/Round/Plan Review in "Opzioni avanzate"; rimuovi le righe Modello/Budget e 3 dei 4 badge; tieni Annulla/Avvia.
- **Palette:** solo comandi azionabili; le sezioni pianificate in un blocco "In arrivo" non selezionabile.
- **Usage:** 4 KPI + tabella già dense: elimina il donut "Mix per modello" o la tabella (stessa informazione in 3 punti).

## 7. Verifica Playwright — esiti

- Server raggiungibile (HTTP 200); zero errori/warning console nelle quattro viste.
- **PASS:** navigazione sidebar + back/forward; approvazione locale + reset al reload; drawer focus/trap/toggle/validazione/maxLength; palette ricerca, stato vuoto, frecce, Enter, Esc, `inert`; ripristino focus su X/Esc/Annulla; cambio thread; cambio modello (solo meta); slash + invio; Ferma/Riprendi; tool details; range Usage (token 53,0M → 12,7M → 145,8M; riga Claude 4.820 → 1.157 richieste); toast 6 s e pausa hover; Provider: test (564 ms simulati in ~36 ms reali), Aggiungi chiave (9→10 chiavi, riga demo), switch (stato "Disabilitato", summary "1 disabilitato", riabilita), reset al reload; tab Provider → `#/providers`.
- **FAIL/issue:** focus su backdrop, overlay palette, palette→drawer, skip link e tab Provider; bozza persa su cambio thread/vista; input non svuotato dopo invio; thread "In pausa" senza Riprendi; X del toast irraggiungibile nel drawer; overlap toast a 1024×768; focus su `BODY` dopo navigazione da palette aperta da tastiera; toast stale "solo la sezione Usage"; chiavi "Operative" sotto provider disabilitato.
- Script temporanei in `/tmp/ui-audit/*.mjs` (non versionati); viewport 1600×900, 1280×800, 1280×720, 1024×768.

## 8. Limiti

- Revisione read-only; nessuna modifica a codice o altri docs; nessuno screenshot salvato nel repo.
- Solo Chromium headless: niente Firefox/Safari, mobile/touch, `prefers-reduced-motion`, screen reader reale (ARIA dedotta dal DOM), axe/Lighthouse.
- 1280 e 1024 testati solo su alcuni flussi (overlap toast, dashboard, conversazione): non coprono tutte le combinazioni; Provider testato solo a 1600×900.
- Dati fixture: `services/myagentd` non è collegato; non giudico errori/loading/retry reali, persistenza, concorrenza né approvazioni reali.
- `endDate` è fisso al 2026-12-20 in `preview/usage.ts`: il periodo "Ultimi N giorni" invecchia (limite fixture, non del flusso).
- Conteggi "demo" su `innerText` visibile, esclusi aria-label e caption SR salvo dove indicato.
- Il sorgente è cambiato durante la revisione (ProviderView, build 08:09/08:12): eventuali modifiche dopo le 08:15 non sono verificate.

## 9. Le 5 azioni da sistemare o rimuovere subito

1. **Menu slash (P0):** rimuovilo o marcalo visibilmente "anteprima — non eseguito"; all'invio di `/...` mostra un messaggio dedicato invece di "nessun messaggio inviato" generico.
2. **Tab Impostazioni (P0):** collassa i 4 tab pianificati (Generale, Autonomia, Notifiche, Server) in un blocco "In arrivo" non interattivo; un solo pattern del "pianificato" in tutta l'app, senza toast; correggi il toast che dice ancora "attiva solo la sezione Usage".
3. **Card "Da approvare" (P0):** badge "demo" dentro la card prima del click, via il countdown finto e il claim sulla policy, esito "Decisione demo registrata (nessun comando eseguito)".
4. **Focus (P1):** ripristino su backdrop/overlay e catena palette→drawer; focus su main/h1 dopo navigazione (incl. tab Provider); X del toast raggiungibile anche con drawer aperto.
5. **Rumore "demo" (P1):** un solo banner globale "Anteprima · dati demo"; togli i 4 badge del drawer e i doppioni; correggi "Costo stimato dal backend" in "generato nel client (demo)".

Subito dopo, P1: modello e bozza non devono perdersi a ogni cambio thread/vista; "Ferma" → "Pausa" con Riprendi coerente; "Invia" non deve lasciare il testo come se fosse stato inviato. P2 Provider: etichetta "Aggiungi chiave demo", stato "Demo" per le chiavi finte, coerenza tra provider disabilitato e stato delle chiavi.
