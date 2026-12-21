# Critica UI, secondo giro — «strumento, non vetrina»

> 21 dicembre 2026 · Perimetro: Home, Conversazione, Utilizzo, Provider e chiavi, sidebar. Letti: sorgenti e CSS correnti, inclusi i WIP non committati di `ConversationView`, `ProviderView`, `UsageSection`, `SettingsView`, fixture e CSS; [04-design-system.md](../04-design-system.md); [ui-final-audit.md](./ui-final-audit.md), [ui-ia-audit.md](./ui-ia-audit.md), [ui-slop-audit.md](./ui-slop-audit.md), [ui-copy-audit.md](./ui-copy-audit.md). Nessuna visione delle immagini (il modello non accetta input visivi): giudizio da sorgente, fixture e misure dei report. Read-only: scritto solo questo file.

## 0. Verdetto

- La direzione è giusta, ma è ancora una **sottrazione**, non una tesi: chat-first + Inter + via i Dettagli tolgono la messa in scena; il rischio "AI" si sposta dal layout alla **credibilità dei contenuti**.
- Il WIP a metà sarebbe peggio del punto di partenza: `Invia` ancora lilla (`conversation.css:384`), h1 ancora `--font-display` (`conversation.css:44`) che in `tokens.css:5` è Newsreader, e `Dati di esempio` ancora in testa alla conversazione (`ConversationView.tsx:148`).
- Il tetto non è chat vs dashboard: è **se ciò che si vede è vero**. Senza backend l'unica forma onesta è un prodotto vuoto con un interruttore "Modalità esempio", non una demo già popolata.

## 1. Perché leggeva come "AI-generated"

- **Grammatica da dashboard**: data + h1 "Bentornato." + "Ecco dove eravamo rimasti." + "Da approvare"/"In corso" + due CTA nella stessa piega (`App.tsx:231-255`). La gerarchia la dettava il template, non il lavoro.
- **Serif editoriale + palette calda/lilla**: Newsreader 42–58px su un'app operativa (`tokens.css:5`, design system §3.2) segnala "curato" invece di "usabile"; il binomio marrone caldo + viola spento è ormai una firma riconoscibile di UI generate.
- **Dati finti con finta precisione**: "4 agenti · 2 agenti", "42 pacchetti", "12 test superati" e modelli inesistenti con versioni future — `Claude Sonnet 5.5`, `GPT-6.2 Sol`, `DeepSeek V4.1 Flash`, `Gemini 3.8 Flash` (`preview/usage.ts:35-71`). Sembra allucinato perché lo è.
- **Microcopy come decorazione**: "Dati di esempio" ripetuto per schermata, badge, icona per riga, "mYagent sta scrivendo…", inspector con Budget/loop/permessi. Tutto si annuncia.
- **Affordance che simulano**: Approva/Rifiuta finti, Pausa finta, select Modello inerte, tool card con output finto, righe "In corso" che aprono un'altra conversazione. L'occhio dice "tool", il click dice "mockup".
- **Vocabolario da SaaS admin**: KPI, donut, badge, progress, card incorniciate. Toglierlo era giusto; resta da togliere il modo "vetrina" dal contenuto.

## 2. La nuova direzione: sufficiente? Cosa la tradisce ancora

**Funziona.** Composer in Home, una sola colonna, conversazione al centro, Utilizzo/Provider come documenti, Inter al posto della serif, via il pannello Dettagli finto: sono le mosse giuste. Da sole non bastano.

**Cosa la tradisce ancora:**

- **"Nuova conversazione" come titolo**: un empty state con headline grande è onboarding/marketing. In un tool vero il composer È il titolo: placeholder + invio, nessun "Cosa vuoi fare oggi?" né griglie di suggerimenti.
- **Recenti finte in sidebar**: 3–5 titoli con orari inventati impersonano la memoria dell'utente, peggio di un KPI finto. O non ci sono finché non sono reali, o stanno sotto "Esempi" con etichetta unica e stile diverso.
- **Ingressi duplicati**: Home chat-first + voce "Conversazioni" + "Nuova conversazione" + select thread + composer = cinque porte per la stessa stanza. Se la Home è chat, la pagina "Conversazioni" muore; il select thread (`ConversationView.tsx:134`) duplica la sidebar.
- **Sidebar troppo carica**: brand + CTA + recenti + 4 voci + stato/versione. Se la lista scorre e lo stato resta in basso, lo sguardo rimbalza. Un solo primario, max 5 recenti, stato sobrio.
- **Caldo + lilla "di gusto"**: se il lilla resta colore di brand/azione (Invia, selezioni, barre) il template si riconosce comunque. Scegli: neutri caldi + accento crema/inverso; lilla solo su focus, se serve.
- **Inter "di moda"**: Inter va bene, ma non è una personalità. Con h1 ancora Newsreader, `letter-spacing: -0.01em` e bottoni lilla il risultato è "intermezzo": la gerarchia deve venire da scala e spaziatura.
- **Finta competenza dell'assistente**: "Fatto… I test passano", "12 test superati", "Letti 2 file" (`preview/conversations.ts:49-64`) simulano successo. È il segnale AI slop più forte: una conversazione d'esempio mostra una richiesta e una risposta neutra, o si dichiara esempio a livello di thread.
- **Hover/animazioni/icone**: lift, scale, spinner, chevron su righe non espandibili, icona in ogni voce. Movimento solo come feedback; niente "sta scrivendo" se nessuno sta scrivendo.
- **"Anteprima"/"Dati di esempio" ovunque**: `ProviderView.tsx:47`, `UsageSection.tsx:129`, `ConversationView.tsx:148`. La trasparenza è un indicatore globale persistente + messaggio solo all'azione che non ha effetto, non un'etichetta per schermata.

**Cosa manca per sembrare un tool vero:** stati vuoti come default (non come eccezione); colonna di contenuto a misura (~720–760px) con composer in basso; righe e tabelle invece di card; testi operativi al posto di didascalie; tastiera prima di tutto (nuova conversazione, ricerca, invio); 320px e zoom 200% usabili; routing prevedibile; zero decorazione che non porti informazione.

## 3. Riferimenti concreti (adottare / evitare)

| Riferimento | Adottare | Evitare |
|---|---|---|
| Claude / ChatGPT | conversazione = una colonna, composer in basso, storico in sidebar, "new chat" è un'azione non una pagina; la chrome sparisce | saluto "Come posso aiutarti?", card di suggerimenti, shimmer/typing, emoji |
| Linear | righe e liste al posto di card, un solo accento, densità 13–14px, tastiera e palette; impostazioni = elenchi | onboarding illustrato, banner "Novità", icone colorate in ogni voce |
| Things | silenzio e spazio bianco, una riga per oggetto, badge solo se c'è un'azione | categorie/aree e tassonomia per un'app da tre schermate |
| Terminal | testo semplice, mono solo per comandi/percorsi/output; disclosure per il dettaglio | muri di gergo, mono su tutta la UI, cornici decorative |
| Notion | gerarchia documento (h1/h2/testo), blocchi inline, niente badge | KPI, donut, progress, "Ultima attività 2 min fa", card incorniciate |

## 4. Otto raccomandazioni per il prossimo giro

**P0-1 · Layout e IA: una sola stanza di chat.** Home e Conversazioni diventano la stessa schermata; sidebar = brand, "Nuova conversazione", lista conversazioni (vuota o esempi), Impostazioni (Utilizzo e Provider dentro). Via la voce "Conversazioni" e il select thread; redirect dagli hash vecchi (`App.tsx`, `navigation.ts`, `ConversationView.tsx`).

**P0-2 · Empty state di default + "Modalità esempio".** Senza dati la Home mostra composer + "Nessuna conversazione ancora."; le fixture si accendono da un interruttore visibile (sidebar o route `#/preview`). Quando è attiva, **un solo** indicatore persistente ("Modalità esempio · dati non reali") e un'uscita; via le note "Dati di esempio" per schermata. Privacy e onestà diventano uno stato, non un tappeto di etichette. Aggiornare i test che si aspettano i fixture.

**P0-3 · Conversazione credibile.** Togli "Fatto/I test passano/12 test superati" e lo "sta scrivendo"; messaggi d'esempio neutri, tool come riga che si apre e mostra solo ciò che c'è davvero, nessun pannello Dettagli finché non ci sono dati veri. "Non inviato: l'invio non è ancora collegato." compare solo dopo il submit.

**P0-4 · Chiudi tipografia e colori in un colpo.** `tokens.css`: `--font-display` = Inter (o rimuovilo), h1 20–22px/500, corpo 15px/1.55, UI 13–14px, meta 12px, mono solo per comandi/percorsi/chiavi; via letter-spacing decorativo. Primario crema/inverso; lilla solo focus; stati con testo+forma, non pallini colorati ovunque. Elimina gli override legacy che possono far riemergere Newsreader/viola e aggiorna [04-design-system.md](../04-design-system.md), che oggi prescrive ancora serif e "Bentornato.".

**P1-1 · Impostazioni come documenti.** Utilizzo: h1, periodo (3 bottoni), una riga di sintesi, una tabella; grafico monocolore solo se aggiunge informazione; niente KPI/card/donut. Provider: elenco per provider o tabella, stato come parola; nomi modello neutri (via le versioni future). In `SettingsView` "Preferenze e consumi." e "Altre sezioni in arrivo." vanno tolti o resi veri.

**P1-2 · Icone, movimento, chrome.** Icone solo dove portano azione o significato (cerca, chevron, invio testuale), 16px/1.75; niente icona in ogni voce né badge di stato; hover solo cambio di fondo, transizioni 120ms, nessun lift/scale/spinner statico. Sidebar: un solo primario, max 5 recenti, niente versione in faccia; a <760px un trigger di navigazione vero, non solo la palette.

**P1-3 · Passata di copy.** Un termine per cosa; niente "Anteprima/demo" sparsi, niente saluto né data; placeholder "Scrivi un messaggio…" e titolo conversazione = primo messaggio o "Conversazione"; "Nuova conversazione" solo come azione; frasi brevi, zero slogan.

**P2-1 · Accessibilità e regressioni.** Con il CSS riscritto verifica `:focus-visible` su textarea/invia/nav, label visibili o `aria-label`, target ≥40px, `role="dialog"` + focus trap + ritorno focus per il menu mobile, `aria-live` per la nota di invio, contrasto su tutte le superfici, 320px e zoom 200%. Test: il focus non deve sparire rimuovendo Dettagli/pannelli.

## 5. Wireframe

**Home ideale — chat-first, niente vetrina**
```
┌ Sidebar 232px ─────────┬──────────────────────────────────────────────┐
│ mYagent                │                                              │
│ + Nuova conversazione  │   (niente titolo, niente saluto, niente data)│
│                        │                                              │
│ Conversazioni          │   ┌────────────────────────────────────────┐ │
│   Collega Utilizzo     │   │ Scrivi un messaggio…                   │ │
│   Audit licenze        │   │                          [ Invia ]      │ │
│   … (max 5)            │   └────────────────────────────────────────┘ │
│                        │   Nessuna conversazione ancora.              │
│ Impostazioni           │   [ Mostra esempi ]  oppure "Modalità esempio"│
│ Utilizzo · Provider    │                                              │
└────────────────────────┴──────────────────────────────────────────────┘
```

**Conversazione ideale — una colonna, il contenuto comanda**
```
┌ Sidebar (stessa, thread attivo) ┬──────────────────────────────────────┐
│                                  │ Collega Utilizzo al server           │
│                                  │ ──────────────────────────────────── │
│                                  │ Tu                                   │
│                                  │ Collega la schermata all'endpoint…   │
│                                  │                                      │
│                                  │ mYagent                              │
│                                  │ Risposta d'esempio, testo semplice.  │
│                                  │ ▸ Letti 2 file                       │
│                                  │ ▸ Eseguito test                      │
│                                  │                                      │
│                                  │ ┌──────────────────────────────────┐ │
│                                  │ │ Scrivi un messaggio…             │ │
│                                  │ └─────────────────────── [ Invia ] ┘ │
└──────────────────────────────────┴──────────────────────────────────────┘
```
(Thread e composer max 720–760px, composer in basso; nessun pannello Dettagli; "Non inviato…" solo dopo il click.)

## Le 3 cose che decideresti subito

1. **Home = Conversazioni.** Una schermata sola: sidebar con chat + Impostazioni, via la voce "Conversazioni" e il select thread.
2. **Default vuoto, esempi su interruttore.** Un solo indicatore "Modalità esempio"; niente recenti, modelli o successi inventati.
3. **Finisci la migrazione in un colpo o non fare merge:** Inter nei token, primario crema, lilla solo focus, vecchi override CSS cancellati. Un WIP a metà (Invia viola + h1 Newsreader + "Dati di esempio") è più "AI" di prima.
