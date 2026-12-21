# Review UX — secondo giro: «strumento, non vetrina»

> **Data:** 21 dicembre 2026 · **Perimetro:** prima apertura, flussi principali, copy, stati di connessione, test dei 5 secondi. **Metodo:** lettura read-only del WIP alle 13:45 (`StartView`, `Sidebar`, `App`, `ConversationView`, `ProviderView`, `UsageSection`, `SettingsView`, fixture, CSS) più [04-design-system.md](../04-design-system.md), [ui-final-audit.md](./ui-final-audit.md), [ui-copy-audit.md](./ui-copy-audit.md), [ui-ia-audit.md](./ui-ia-audit.md). **Limite:** nessun test con utenti né visione degli screenshot; il giudizio sul primo avvio è un'ipotesi da validare con 3–5 persone.

## 0. Verdetto

- **La direzione è giusta**: via la dashboard finta, via Dettagli/Pausa/Budget, Utilizzo e Provider come documenti, Inter ovunque. Si toglie la messa in scena; resta da mettere la sostanza.
- **Il rischio nuovo è l'anonimato**: chat-first + Inter + "Cosa vuoi fare?" somigliano a una chat qualsiasi. Senza tre segnali veri — cosa fa mYagent, chi decide (autonomia/approvazioni), cosa è collegato — l'harness non si capisce.
- **Le bugie rimaste non sono visive**: "Recenti" con 3 thread finti si legge come memoria dell'utente; "Dati di esempio" sotto la tabella Utilizzo arriva tardi; chiavi mascherate con "Operativo" sembrano configurate; "Anteprima locale" si legge come "funziona in locale", non "non è collegato".
- **"Anteprima locale" non è uno stato**: oggi convivono 1 stato (`Anteprima locale`) + 3 note "Dati di esempio" + 3 note sul collegamento (Home, Provider, Utilizzo). Serve uno stato connessione nella sidebar e un solo marker per area di dati finti, non un prefisso per schermata.
- **Rischio WIP**: il thread d'esempio dice "Fatto… I test passano"/"12 test superati"; se resta senza etichetta "Esempio" visibile, è la più credibile delle bugie. Test e docs sono ancora quelli vecchi: non dichiarare chiuso il giro.

## 1. Primo avvio

Cosa vede (Home attuale): sidebar con "Nuova conversazione", **Recenti** con 3 titoli, Cerca, Provider e chiavi, Impostazioni, **Anteprima locale**; main con h1 "Nuova conversazione", textarea "Cosa vuoi fare?", "Opzioni avanzate", nota "Anteprima: l'invio non è collegato al server.", "Avvia".
Cosa crede vero: che i 3 thread siano suoi; che le chiavi/provider siano configurati; che "Avvia" stia per avviare qualcosa; che "Anteprima locale" indichi una modalità, non l'assenza di server.
Cosa non capisce: che mYagent è un agente che lavora sul progetto con strumenti e limiti; che è local-first; che i dati sono tutti esempi.
**Sufficiente?** No, così com'è: la nota del composer dice "non collegato", ma il resto della schermata costruisce fiducia su dati finti. Sì con tre correzioni:

1. **Un solo stato connessione in sidebar** (persistente, `role="status"`, pallino neutro): `Non collegato` con sotto `server locale`; quando ci sarà il backend: `Collegato · locale`, `Riconnessione…`, `Errore di connessione`. Non "Anteprima locale" (ambiguo) e niente pallino verde. La versione `v0.1.0-preview` può restare in `title` o in una riga secondaria.
2. **Un solo marker per area di dati finti, sopra i dati**: sidebar `Conversazioni di esempio` (non "Recenti"); Conversazione `Esempio` accanto al titolo; Provider e Utilizzo `Valori di esempio, non i tuoi.`; la Home non ha dati finti, quindi niente nota "Dati di esempio". Il prefisso "Anteprima:" sparisce dalle note: resta solo nella versione.
3. **Vuoti onesti** (oggi non esistono): nessuna conversazione, nessun consumo nel periodo, nessun provider, nessuna attività. Dicono cosa apparirà e il prossimo passo, senza pulsanti che non portano a nulla.

Alternativa più forte, se si accetta il lavoro: Home vuota di default ("Nessuna conversazione ancora." + "Mostra esempi") e fixture dietro un interruttore "Modalità esempio" con un solo indicatore persistente. È l'unica forma che rende impossibile confondere esempio e realtà; in mancanza, vale il minimo sopra.

## 2. Flussi

| Flusso | Chiaro | Confonde / manca |
|---|---|---|
| Nuova conversazione | Composer in Home, CTA in sidebar; Invio invia, Shift+Invio va a capo; il testo resta nel campo e il focus non si perde | Clic su "Nuova conversazione" già in Home: il focus va su `main`, non sulla textarea. "Avvia" qui e "Invia" nel thread: due verbi per la stessa azione. Bozza e opzioni si perdono cambiando vista (stato locale di `StartView`). Dopo un invio riuscito non è deciso dove nasce il thread |
| Riprendere una chat | Link "Recenti" → `#/conversations/<id>`, voce attiva, URL coerente, thread con righe strumento espandibili | Il select in testa duplica la sidebar (utile solo sotto 760px, dove la lista sparisce): su desktop due selettori e un header che sembra un pannello di controllo. Manca uno stato "nessuna conversazione" |
| Guardare i costi | Sidebar → Impostazioni → Utilizzo: h1, sintesi, filtro 7/30/90 giorni, tabella per modello | "Dati di esempio" è **dopo** la tabella: va prima. Sintesi in una riga lunga, difficile da scansionare. "Preferenze e consumi." promette preferenze che non ci sono. Manca vuoto/loading/errore |
| Provider e chiavi | Nota in alto, documenti leggibili, nessun pulsante finto, nessuna azione che mente | Prima lettura da amministratore: `adapter`, `endpoint`, `strategia`, `gruppo di quota`, `Priorità 1 · peso 3`; cause in gergo (`401 ripetuti, da ruotare`). Le chiavi con "Operativo" sembrano già configurate. Nessun percorso per arrivare a configurarne una (accettabile ora, ma va detto) |
| Cosa succede se invio | Feedback inline `Non inviato: l'invio non è ancora collegato.`, testo conservato, nessuna navigazione, `role="status"` | Il feedback arriva solo dopo il click: la nota pre-azione c'è, ma con "Anteprima:" e "server" (gergo). "Dove finisce" il messaggio non è detto; non creare una bolla finta: dire che resta nel campo |
| Tastiera / focus | Ctrl/Cmd+K, Esc, skip link, focus su `main` dopo navigazione, hint per pulsanti disabilitati | Invia disabilitato: hint solo `sr-only`; un utente che non capisce perché non parte non lo vede. Solo `Ctrl K` → `Nuova conversazione`; nessun tasto diretto dalla conversazione. Recents e stato sono `display:none` sotto 760px |

## 3. Copy

| Dove | Oggi | Proposta |
|---|---|---|
| Sidebar stato | `Anteprima locale` | `Non collegato` + sotto `server locale` (poi `Collegato · locale`, `Riconnessione…`) |
| Sidebar lista | `Recenti` | `Conversazioni di esempio` finché i dati sono finti; `Recenti` solo con backend |
| Home placeholder/label | `Cosa vuoi fare?` | `Scrivi cosa deve fare mYagent…`; sotto, una riga: `Legge file, esegue comandi e modifica il progetto; per le azioni rischiose chiede il tuo ok.` |
| Home pulsante | `Avvia` | `Invia` (come in Conversazione). Se si tiene "Avvia", usarlo ovunque e non avere anche "Invia" |
| Home nota | `Anteprima: l'invio non è collegato al server.` | `L'invio non è ancora collegato.`; dopo l'invio: `Non inviato: l'invio non è ancora collegato.` (ok) |
| Home titolo | `Nuova conversazione` | Tenerlo come azione, senza headline grande né "Cosa vuoi fare oggi?": la pagina si spiega con la riga sopra |
| Conversazione | `Dati di esempio` | `Esempio` accanto al titolo (su mobile è l'unica dichiarazione visibile: sidebar nasconde lo stato) |
| Conversazione fixture | `Fatto… I test passano`, `12 test superati` | Neutralizzare o tenere solo con "Esempio" visibile: un esempio non deve vantare successi |
| Impostazioni | `Preferenze e consumi.` / `Altre sezioni in arrivo.` | Togliere il sottotitolo; `Per ora qui trovi solo Utilizzo.` |
| Utilizzo | `Dati di esempio · nessun server collegato.` (in fondo) | `Valori di esempio, non i tuoi consumi.` sopra la tabella |
| Utilizzo | `Ultimi 30 giorni · 53,0M token · 18.420 richieste · 8,4M in cache · 71,85 $` | `Costo stimato` in evidenza, poi `53,0M token · 18.420 richieste · 8,4M da cache` |
| Provider | `Provider e chiavi` / `Ogni provider raccoglie le proprie chiavi, con stato, priorità e spesa.` | `Modelli e chiavi` / `I servizi che mYagent può usare, con le loro chiavi.`; adapter, endpoint, strategia, quota, priorità/peso sotto "Dettagli tecnici" |
| Provider stati | `In quarantena · 401 ripetuti, da ruotare` / `In pausa · 429, riprova tra 4 min` | `Bloccata: la chiave non è più valida, va sostituita` / `In pausa: troppe richieste, riprova tra 4 min`; i codici nel dettaglio |
| Opzione | `Piano, un prompt per ogni compito e un controllo; se serve si riparte dal piano.` | `Divide il lavoro in passi, usa gli strumenti e controlla il risultato; se serve rifà il piano.` |
| Opzione | `Fa le azioni consentite; chiede conferma per quelle rischiose.` | `Esegue le azioni permesse e ti chiede conferma per quelle rischiose.` |

Tenere fuori dalla UI: `runtime`, `backend`, `workspace`, `Esecuzione` (→ `Attività` / `In corso`; "Test eseguito" va bene come riga strumento), `demo`, "Fase 4". "Provider" resta solo nel dettaglio tecnico; "conversazione" è coerente ovunque; "Avvia" non convive con "Invia".

## 4. Onestà e futuro collegamento

- **Connessione/pairing** (oggi assenti): un unico stato in sidebar con transizioni vere (`Non collegato` → `Collegamento…` → `Collegato · locale` → `Riconnessione…` → `Errore di connessione`); il click sullo stato apre un pannello con server locale, esito e "Riprova". Il pairing desktop è locale (myagentd su 127.0.0.1) e non chiede chiavi provider al client: non simulare QR o wizard.
- **Empty** (da scrivere ora): nessuna conversazione → composer; nessun provider → "Nessun modello collegato" + porta a Modelli e chiavi; Utilizzo senza dati → "Nessun consumo in questo periodo."; dopo la prima conversazione il testo cambia di conseguenza.
- **Loading**: al primo avvio "Connessione a myagentd…" senza mostrare fixture; mai fixture e dati reali nella stessa schermata; gli esempi si spengono quando arriva il primo dato vero.
- **Errore/offline**: causa, cosa è stato conservato, azione ("Riprova"); se offline restano gli ultimi dati visibili e marcati con l'ora. Mai schermata bianca né toast unico.
- **Invio**: stati espliciti `invio…` / `inviato` / `non inviato (motivo)` / `Riprova`; la bozza resta finché il messaggio non è accettato; niente doppio invio; la conversazione compare in lista solo dopo conferma (o come "bozza").
- **Approvazioni/attese**: con il backend arriveranno richieste che fermano il lavoro. La Home non ha più un inbox: decidere ora dove vivono (scheda inline nel thread + segnale sulla conversazione/lista), senza costruire una inbox finta oggi.
- **Da non costruire ora**: KPI/grafici, azioni "Aggiungi chiave"/"Test connessione", selettore modello inerte, streaming/typing finto, toast che finge successo, onboarding che blocca l'anteprima, persistenza di finti dati. Le fixture vanno isolate dietro un'unica sorgente (`esempi` / `live`), così il passaggio al backend non richiede di riscrivere la copy.

## 5. Test dei 5 secondi

- **Cosa capisce oggi**: "chat AI in italiano, tema scuro; c'è già della cronologia; non è collegata (se legge la nota); da qualche parte si configurano provider e chiavi". Un titolo come "Audit licenze dipendenze" suggerisce sviluppo, non un agente che lavora.
- **Cosa non capisce**: che mYagent esegue lavoro sul progetto con strumenti, chiede conferma per le azioni rischiose, ha limiti di spesa/passaggi, gira in locale. "Opzioni avanzate" è chiuso e invisibile; "Nuova conversazione" + "Cosa vuoi fare?" + Inter dicono chatbot.
- **Cosa manca, senza dashboard finta**: (a) la riga fattuale sotto il composer; (b) un sommario visibile di autonomia/limiti (es. `Autonomia: Assistita · ti chiede ok per le azioni rischiose`) al posto della sola disclosure "Opzioni avanzate"; (c) esempi dichiarati che mostrano righe strumento (ci sono già) e non successi inventati; (d) lo stato connessione.
- **Criterio di riuscita**: dopo 5 secondi una persona deve saper dire tre cose: è un agente che lavora sul progetto, non solo un chatbot; non è collegato e i dati sono esempi; dove scrivo e cosa succede se invio. Da evitare: hero centrato, "Cosa posso fare per te?", card di suggerimenti, badge "beta", metriche in Home.

## 6. Priorità (max 8, senza backend)

**P0**
1. **Sidebar: stato connessione unico** (`Non collegato` + `server locale`, pallino neutro; via "Anteprima locale" come stato). Un solo marker "esempi" per area, **sopra** i dati (Utilizzo, Provider, Conversazione); via il prefisso "Anteprima:" dalle note.
2. **"Recenti" smette di fingere**: `Conversazioni di esempio` (o default vuoto + "Mostra esempi"); in Conversazione `Esempio` visibile; fixture senza affermazioni di successo ("Fatto… I test passano") finché l'etichetta non è evidente.
3. **Home composer onesto e agentico**: `Scrivi cosa deve fare mYagent…` + riga fattuale su strumenti/approvazioni; nota `L'invio non è ancora collegato.`; un solo verbo (`Invia`); focus sulla textarea dal CTA; testo conservato.
4. **Utilizzo e Provider come documenti leggibili**: "Valori di esempio" in testa; sintesi con costo in evidenza; filtri leggibili; "Modelli e chiavi" e dettagli tecnici secondari; cause in italiano; via "Preferenze e consumi.".

**P1**
5. **Stati vuoti/errore/loading/offline e stato connessione** scritti e implementati (almeno i vuoti con fixture-vuote), con la stessa copy usata dal futuro client.
6. **Decidere ora dove vivono approvazioni e lavoro in attesa** quando ci sarà il backend (thread + segnale in lista/sidebar); documentarlo, senza inbox finta e senza Pausa/Budget finti.
7. **Navigazione/focus/tastiera**: togliere il select thread su desktop (o tenerlo solo <760px e sotto "Altre conversazioni"); CTA "Nuova conversazione" focalizza la textarea; bozza e opzioni sopravvivono al cambio vista; hint visibile per il pulsante disabilitato; Recents e stato raggiungibili anche quando la sidebar si accorcia.

**P2**
8. **Chiusura Inter**: una sola scala (h1 24px, corpo 15px, meta 12px), niente residui serif/legacy che possano riemergere via CSS; `Nuova conversazione` come azione, non come hero; palette: `Conversazioni` → `Ultima conversazione` o via, per non duplicare la sidebar.

## Le 3 modifiche a maggior impatto per l'utente

1. **Togliere la finzione dei "Recenti"**: `Conversazioni di esempio` e un esempio dichiarato tale (o Home vuota + "Mostra esempi"). È ciò che distingue un'anteprima onesta da un'app che mente sulla memoria dell'utente.
2. **Far dire alla Home cosa fa mYagent**: placeholder `Scrivi cosa deve fare mYagent…`, una riga su strumenti/approvazioni e un sommario autonomia visibile. È l'unico modo, senza dashboard, perché in 5 secondi si capisca che è un harness.
3. **Un solo stato in sidebar (`Non collegato`) e note solo dove servono**: "L'invio non è ancora collegato." al momento giusto, "Valori di esempio" sopra i numeri. Chi apre il prodotto capisce subito cosa è vero e cosa non lo è, senza leggere "demo/anteprima" in ogni angolo.
