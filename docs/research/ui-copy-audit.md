# Audit della copy UI — `apps/desktop`

**Data:** 21 dicembre 2026. **Ambito:** tutti i testi visibili di `apps/desktop`:
`index.html`, `src/App.tsx`, 15 componenti (11 montati, 4 non montati: `MetricsRow`,
`TeamOrbit`, `WorkflowCard`, `ProviderPool`), le 3 fixture in `src/preview`, più
`aria-label`, `title`, `placeholder`, toast e messaggi di stato. Revisione statica,
solo proposta: nessun file di codice è stato toccato.

## In sintesi

- La home è già calma; il problema si concentra in **Nuova attività**, **Dettagli
  esecuzione** e **Impostazioni > Usage**: lì convivono inglese di funzione,
  catene di gergo (`Piano strutturato → prompt per task → tool loop → verifier →
  replan`) e etichette interne (`model_self_review`, `R0 lettura`, `Fase 4`).
- La modalità anteprima è dichiarata **fino a sei volte** nella stessa schermata
  (badge, footer, nota, caption, disclaimer): onestà sì, ripetizione no.
- Nomi incoerenti per la stessa cosa: `Usage`/`Utilizzo`, `Conversazione`/
  `Conversazioni`, `attività`/`run`, `composer`/`Nuova attività`, `pool`/`chiavi`.
- Nessuno stato vuoto, di errore o di caricamento esiste oggi (la UI è tutta
  fixture): vanno scritti prima di collegare il backend.
- `index.html` è rimasto indietro: titolo "Centro di orchestrazione" e
  descrizione "orchestrazione di agenti AI", contro la direzione del design doc.

## Glossario (decisione: cosa resta in inglese e cosa no)

Regola: **resta in inglese solo il nome proprio o tecnico della cosa** (provider,
token, nomi di modelli/servizi, comandi, percorsi, tasti). Tutto il resto è
italiano corrente. Le voci ⚑ sono decisioni di prodotto: `Auto Prompting` e
`Plan Review` possono restare nomi interni in docs e codice, ma non in UI.

| Termine | Regola nella UI | Esempi |
|---|---|---|
| `token`, `provider`, `prompt` | restano in inglese, minuscoli | "Token totali", "2/2 chiavi attive", "provider Anthropic" |
| ⚑ `Auto Prompting` | → **Pianificazione automatica** | azione, titolo del pannello, toast |
| ⚑ `Plan Review` | → **Revisione del piano** | switch e descrizione |
| `Loop annidati`, `round` | → **Ciclo automatico**, **passaggio** | "Passaggio 1 di 2", "Passaggi massimi" |
| `task`, `tool`, `verifier`, `replan` | → **compito**, **strumento**, **controllo**, **ripianificazione** | "Compiti", "Strumenti", "controllo del modello" |
| `run` | **attività** (ciò che avvii) / **esecuzione** (il dettaglio tecnico); mai "run" in copy, tranne l'id `run_demo_*` | "Nuova attività", "Dettagli", "Esecuzione" |
| `workflow` | → **flusso di lavoro**; schermata **Flussi di lavoro** | "Avvia un flusso di lavoro" |
| `sessioni`, `thread` | → **conversazione** | "/cost → Token e costo di questa conversazione" |
| `budget` | → **limite di spesa** (costo) / **limite di token**; sezione **Limiti** | "Limite di spesa", "Limiti" |
| `Usage` | → **Utilizzo** (tab, breadcrumb, testi); `/usage/summary` resta letterale | "Impostazioni > Utilizzo", "Utilizzo e costi" |
| `composer` | → **Nuova attività** (il pannello si chiama così) | "Apri Nuova attività", "Chiudi Nuova attività" |
| `workspace` | → **spazio di lavoro** in prosa; si toglie dal breadcrumb | "consumi dello spazio di lavoro" (o solo "consumi") |
| `demo`, `dimostrativo`, `solo UI` | → **anteprima** (modalità) e **dati di esempio** (i numeri) | "Anteprima locale", "Dati di esempio, non reali" |
| `pool`, `cooldown` | → **chiavi attive**, **in pausa** | "4/5 chiavi attive · 1 in pausa" |
| `runtime`, `backend`, `client API` | mai in copy: dire cosa succede | "l'invio non è ancora collegato" |
| `shell`, `endpoint`, `API`, `/plan`, `Ctrl K`, `Shift` | restano: sono tecnici veri | "Esegui un comando shell", "`/usage/summary`" |
| `R0/R1/R2`, `model_self_review`, `group_by`, `cost_hint` | mai in copy: etichette italiane | "Lettura", "Modifica file", "Comandi · con conferma" |
| `&` nelle etichette | → **e** | "Agenti & team" → "Agenti e team"; "Provider & chiavi" → "Provider e chiavi" |
| `Input`/`Output` | restano, coerenti in tutta la UI | non "Ingresso + uscita" |
| `Preset` | non usare (non esiste oggi nel sorgente): **Profilo** / **Impostazione salvata** | — |

## Guida di voce (5 regole)

1. **Una frase, un'informazione.** Titoli corti e concreti ("Da approvare", "In corso"); mai slogan o aggettivi di vanto (intelligente, unificato, potenziato, senza sforzo).
2. **Di' cosa succede davvero**, non com'è fatto: niente "Fase 4", "runtime", "client API", "solo UI". Se un'azione non arriva a destinazione: "non è ancora collegato" + cosa non accade.
3. **Un concetto, un termine** (glossario); una cosa per volta. Se badge + nota + footer dicono la stessa cosa, tieni il punto in cui serve.
4. **Stato del sistema in terza persona, azioni in seconda**: "In attesa di approvazione", "Approvata solo nell'anteprima" (non "gestita"); "Scrivi…", "Approva", "Riprendi".
5. **L'inglese solo dove è il nome della cosa**; "Anteprima" una volta per schermata (indicatore persistente), non in ogni angolo.

## Prima → dopo (le stringhe che contano)

Percorsi relativi a `apps/desktop/`.

| Dove | Prima | Dopo |
|---|---|---|
| `index.html:13` | mYagent · Centro di orchestrazione | mYagent |
| `index.html:9` | …anteprima dell'interfaccia desktop per l'orchestrazione di agenti AI. | …anteprima dell'interfaccia desktop per lavorare con agenti AI. |
| `src/App.tsx:132` | “X” è pianificata per una fase successiva. In questa anteprima sono disponibili Panoramica, Conversazioni e Impostazioni > Usage. | La schermata “X” non è ancora nell’anteprima. Per ora ci sono Panoramica, Conversazioni e Impostazioni. |
| `src/App.tsx:149` | “X” è pianificata per una fase successiva. In questa anteprima è attiva solo la sezione Usage. | La sezione “X” non è ancora nell’anteprima. Per ora c’è solo Utilizzo. |
| `src/App.tsx:156-157` | Anteprima locale: la decisione è stata registrata solo nell’interfaccia. Nessun comando è stato eseguito. | Decisione registrata solo nell’anteprima. Nessun comando eseguito. |
| `src/App.tsx:165` | Anteprima: nessuna attività è stata inviata. Auto Prompting attivo, 2 round massimi · Plan Review attivo. Il runtime sarà collegato in Fase 4. | Nessuna attività inviata: l’invio non è ancora collegato. |
| `src/App.tsx:168-170` | Anteprima: “X” non è stata inviata. Il runtime sarà collegato in Fase 4. | “X” non è stata inviata: l’invio non è ancora collegato. |
| `src/App.tsx:199-201,77-80` | Conversazione / mYagent · Conversazione | Conversazioni / mYagent · Conversazioni |
| `src/App.tsx:242` | Dati demo · questa è un’anteprima locale, nessun server è collegato. | (eliminare: lo dice già l’indicatore in sidebar) |
| `src/components/Topbar.tsx:13` | Workspace / Panoramica | Panoramica |
| `src/components/Topbar.tsx:36`, `NewTaskDrawer.tsx:156` | Apri il composer per una nuova attività / Chiudi il composer | Apri Nuova attività / Chiudi Nuova attività |
| `src/config/navigation.ts:18,30-39` | Provider & chiavi · Agenti & team · Plugin & skill · Log & audit · Workflow; gruppi Opera/Estendi/Sistema | Provider e chiavi · Agenti e team · Plugin e skill · Log e audit · Flussi di lavoro; Lavoro/Estensioni/Sistema |
| `src/preview/dashboard.ts:272`, `Sidebar.tsx:47` | Operativo (demo) + pallino verde; aria “Stato del runtime (dati di anteprima)” | Anteprima locale + pallino neutro; aria “Stato del servizio (anteprima)” |
| `src/components/NewTaskDrawer.tsx:172` | Descrivi cosa deve ottenere il team. Puoi essere breve: in modalità Auto Prompting il primo passo è chiarire il piano. | Cosa vuoi ottenere? Una frase basta. |
| `NewTaskDrawer.tsx:41,46,51` | Chiede conferma per ogni azione che modifica lo stato. / Esegue le azioni consentite e chiede conferma per quelle sensibili. / Procede entro budget e policy, senza conferme superflue. | Chiede conferma prima di ogni modifica. / Fa le azioni consentite; chiede conferma per quelle rischiose. / Procede entro i limiti, senza chiedere ogni volta. |
| `NewTaskDrawer.tsx:215,221,228,230-231` | Auto Prompting / Loop annidati / Piano strutturato → prompt per task → tool loop → verifier → replan. | Pianificazione automatica / Ciclo automatico / Piano, un prompt per ogni compito, gli strumenti, un controllo; se serve si riparte dal piano. |
| `NewTaskDrawer.tsx:237,244-246` | Round massimi; 1 · esecuzione + verifica; 2 · un replan; 3 · due replan | Passaggi massimi; 1 · esegui e verifica; 2 · rivedi il piano una volta; 3 · rivedi il piano due volte |
| `NewTaskDrawer.tsx:250` | Cap 5 lato motore · ogni chiamata consuma budget | Massimo 5 passaggi. Ognuno consuma parte del limite di spesa. |
| `NewTaskDrawer.tsx:261,269,271-272` | Plan Review / Pianifica prima / Il run si ferma dopo il piano: revisione e approvazione prima del primo task. | Revisione del piano / Revisione del piano / Si ferma dopo il piano e aspetta il tuo ok prima di iniziare. |
| `NewTaskDrawer.tsx:295-296` | Budget attività · 2,00 $ · 20 iterazioni | Limite di spesa · 2,00 $ · 20 passaggi |
| `NewTaskDrawer.tsx:305-306` | Questa è l’anteprima del composer. L’invio a mYagent non è collegato al runtime in questa fase: nessuna attività verrà avviata. | Anteprima: l’invio non è ancora collegato, quindi nessuna attività verrà avviata. |
| `NewTaskDrawer.tsx:324` | Scrivi un obiettivo per abilitare il pulsante | Scrivi prima un obiettivo (meglio come hint visibile sotto il campo) |
| `src/components/ApprovalsCard.tsx:20` | gestita | nessuna in attesa |
| `ApprovalsCard.tsx:32`, `dashboard.ts:282` | chiede il permesso / Eseguire un comando shell | vuole eseguire / un comando shell |
| `ApprovalsCard.tsx:81-84` | Approvazione registrata (solo UI) / Richiesta rifiutata (solo UI) / Anteprima locale: nessun comando è stato eseguito. | Approvata solo nell’anteprima / Rifiutata solo nell’anteprima / Nessun comando è stato eseguito. |
| `ApprovalsCard.tsx:91` | Le azioni sensibili richiedono sempre una conferma esplicita. | Ti chiediamo sempre conferma prima di un’azione sensibile. |
| `src/components/CommandPalette.tsx:136` | Nessun comando corrisponde alla ricerca. | Nessun risultato. Prova con “Panoramica” o “Impostazioni”. |
| `src/App.tsx:50,58` | Apri composer / Pianificato | Apri Nuova attività / Non ancora disponibile |
| `src/components/SettingsView.tsx:25,38` | tab Usage; Preferenze, autonomia degli agenti e consumi del workspace. | tab Utilizzo; Preferenze, autonomia degli agenti e consumi. |
| `src/components/UsageSection.tsx:327,330-333` | Impostazioni / Usage; Token, richieste e costo stimato per modello. La sezione raccoglie il consumo dell’intero workspace. | Impostazioni / Utilizzo; Token, richieste e costo stimato per modello. |
| `UsageSection.tsx:152,154` | Mix per modello; Quota sul totale token | Ripartizione per modello; Quote sul totale dei token |
| `UsageSection.tsx:336,363-364,396,310-311` | dati demo / Anteprima locale · nessun dato reale / Stima demo · prezzi non reali / footer dimostrativo + “Costo stimato dal backend…” | un solo “Dati di esempio, non reali” accanto al periodo; il resto si elimina |
| `src/components/ConversationView.tsx:292,323` | 3 thread / Thread dimostrativi · nessun server collegato | 3 conversazioni / (eliminare) |
| `ConversationView.tsx:363` | mYagent sta elaborando… | mYagent sta scrivendo… |
| `ConversationView.tsx:409` | Scrivi un messaggio… digita / per i comandi | Scrivi un messaggio… |
| `ConversationView.tsx:200` | Anteprima locale: nessun messaggio inviato. Il client API sarà collegato in Fase 4. | Nessun messaggio inviato: l’invio non è ancora collegato. |
| `ConversationView.tsx:237-238` | Anteprima locale: run messo in pausa solo nell’interfaccia. Nessun processo è stato fermato. / …ripreso… | In pausa solo nell’anteprima: nessun processo è stato fermato. / Ripresa solo nell’anteprima: nessun processo è stato riavviato. |
| `ConversationView.tsx:463` | Anteprima locale · i messaggi non vengono inviati al runtime. | Anteprima: i messaggi non vengono inviati. |
| `ConversationView.tsx:472` | Dettagli run | Dettagli (l’eyebrow è già “Esecuzione”) |
| `ConversationView.tsx:485,496,513` | Budget; aria “Budget token utilizzato” / “Budget costo utilizzato” | Limiti; aria “Token usati” / “Costo usato” |
| `ConversationView.tsx:524-525,543,561,572` | Loop annidati + badge Auto Prompting; Task loop; Tool loop; Verifier | Ciclo automatico (senza badge); Compiti; Strumenti; Controllo |
| `ConversationView.tsx:530,62-64,581` | Round 1/2; superata · modello; model_self_review · replan 0 | Passaggio 1 di 2; superato · dal modello; controllo del modello · ripianificazioni 0 |
| `ConversationView.tsx:590` | Finestra usata | Contesto usato |
| `src/preview/conversations.ts:96,102,108` | pool 2/2; pool 4/5 · 1 cooldown; pool 3/3 | 2/2 chiavi attive; 4/5 chiavi attive · 1 in pausa; 3/3 chiavi attive |
| `conversations.ts:141,159,161,183,189` | Collega Usage al backend; …sezione Usage…; Collega la sezione Usage | Collega Utilizzo al backend; …sezione Utilizzo…; Collega la sezione Utilizzo |
| `conversations.ts:123-129` | /plan …piano del run; /run …attività o un workflow; /cost …della sessione; /compact Compatta il contesto con riepilogo; /tools …i tool disponibili | /plan …piano dell’attività; /run Avvia una nuova attività; /cost …di questa conversazione; /compact Riassume il contesto per fare spazio; /tools …gli strumenti disponibili |
| `conversations.ts:194-196,268` | Auto Prompting · piano; 3 task · round 1/2 | Piano di lavoro; 3 compiti · passaggio 1 di 2 |
| `conversations.ts:229` | R0 lettura; R1 patch; R2 shell · chiedi | Lettura; Modifica file; Comandi · con conferma |
| `preview/dashboard.ts:100,116` | Code review · 4 agenti · progetto myagent-core; Feature · 2 agenti · progetto mYagent app | Revisione codice · 4 agenti · progetto myagent-core; Funzionalità · 2 agenti · progetto mYagent app |

## Da eliminare

- `index.html:13,9`: "Centro di orchestrazione" e "orchestrazione di agenti AI".
- `App.tsx:165,170` e `ConversationView.tsx:200`: "Fase 4", "runtime", "client API".
- `App.tsx:242`: footer demo della home (duplicato dell'indicatore in sidebar).
- `NewTaskDrawer.tsx:234,275,288,298`: i quattro badge `demo`; resta la nota unica 302-308.
- `NewTaskDrawer.tsx:250`: "Cap 5 lato motore…" (gergo interno, sostituito).
- `ConversationView.tsx:281,323,474`: badge/footer demo duplicati; `463` resta come unica nota della schermata.
- `UsageSection.tsx`: badge `dati demo` o riga "Anteprima locale · nessun dato reale" (uno dei due), `396`, `310-311`; `caption` 247-248 senza "Dati dimostrativi.".
- `CommandPalette.tsx:180-182`: nota footer "In questa anteprima sono attive…".
- `ConversationView.tsx:581`: "model_self_review · replan 0"; `conversations.ts:229`: enumi `R0/R1/R2`.
- `ConversationView.tsx:478`: l'id `run_demo_…` come testo: etichettare "ID (esempio)" o togliere.
- Copy nei 4 componenti non montati (`In azione`, `Team Core`, `Pool di chiavi`, `sotto controllo`, `3 ruoli attivi`, `Agenti operativi`, `Ingresso + uscita`): da riscrivere prima di montarli o rimuovere.

## Stati vuoti, errori, casi mancanti

- **Nessun errore esiste oggi**: nessuna fetch. Tono da fissare ora: cosa non è riuscito + cosa fare + azione ("Riprova"), senza scuse, punti esclamativi o "Oops".
- **In corso**: manca lo stato vuoto → "Nessuna attività in corso. Avviane una per iniziare." con CTA (e variante dopo la prima attività: "Nessuna attività in corso. Le finiamo presto.").
- **Da approvare**: la card assume sempre una richiesta; mancano "Nessuna richiesta da approvare." e lo stato "Scaduta: la richiesta non è più valida.".
- **Command palette**: il vuoto esiste ma va reso umano (vedi tabella, `CommandPalette.tsx:136`).
- **Nuova attività**: niente errore di validazione visibile; il `title` su un bottone disabilitato non si legge in molti browser → hint visibile "Scrivi un obiettivo per continuare.".
- **Conversazione**: mancano vuoto (nessuna conversazione / nessun messaggio), errore invio, esito invio; "Ferma/Riprendi" aggiornano solo lo stato locale.
- **Usage**: mancano caricamento, errore e "Nessun consumo in questo periodo."; i trend "+12,4%" non hanno base di confronto → "rispetto ai 30 giorni precedenti".
- **Impostazioni**: le tab pianificate sono segnalate solo in `title`/aria e con toast al click; serve un segno visibile ("presto" o icona) per chi guarda.
- **Connessione**: la sidebar mostra sempre pallino verde; serve uno stato "Non collegato" / "Riconnessione…".

## Note implementative

- I test asseriscono copy destinata a cambiare (`src/test/App.test.tsx:12,25,34,60,69-71,94,96,147-150,162,173,177-178`; `src/test/setup.ts:6`): vanno aggiornati nello stesso commit della copy.
- I 4 componenti non montati non sono visibili oggi; il loro copy è censito ma va sistemato prima del montaggio.
- `Auto Prompting` e `Plan Review` restano nomi interni in docs/codice; se il prodotto li vuole come nomi visibili, aggiornare il glossario, non solo le stringhe.

## Le 8 stringhe da cambiare subito

1. `index.html:13` — "mYagent · Centro di orchestrazione" → **"mYagent"**.
2. `App.tsx:165,170` + `ConversationView.tsx:200` — "Il runtime sarà collegato in Fase 4." / "Il client API sarà collegato in Fase 4." → **"L'invio non è ancora collegato."**.
3. `preview/dashboard.ts:272` — "Operativo (demo)" → **"Anteprima locale"** (e pallino neutro: non è operativo nulla).
4. `NewTaskDrawer.tsx:215-231` — "Auto Prompting" / "Loop annidati" / "Piano strutturato → prompt per task → tool loop → verifier → replan." → **"Pianificazione automatica"** / **"Ciclo automatico"** / **"Piano, un prompt per ogni compito, gli strumenti, un controllo; se serve si riparte dal piano."**.
5. `ConversationView.tsx:524-581` — "Loop annidati / Task loop / Tool loop / Verifier / model_self_review · replan 0" → **"Ciclo automatico / Compiti / Strumenti / Controllo / controllo del modello · ripianificazioni 0"**.
6. `App.tsx:156-157` — "Anteprima locale: la decisione è stata registrata solo nell'interfaccia. Nessun comando è stato eseguito." → **"Decisione registrata solo nell'anteprima. Nessun comando eseguito."**.
7. `SettingsView.tsx:25` (+ `UsageSection.tsx:327`, `App.tsx:149`) — "Usage" → **"Utilizzo"**.
8. `NewTaskDrawer.tsx:234,275,288,298` — quattro badge **"demo"** → eliminare; resta la nota unica al 302-308.
