# Audit IA — mYagent desktop: lavoro umano, non gergo del backend

> **Data:** 21 dicembre 2026 · **Perimetro:** architettura dell'informazione della UI desktop.
> **Fonti lette:** [`navigation.ts`](../../apps/desktop/src/config/navigation.ts), [`App.tsx`](../../apps/desktop/src/App.tsx), [`Sidebar.tsx`](../../apps/desktop/src/components/Sidebar.tsx), [`CommandPalette.tsx`](../../apps/desktop/src/components/CommandPalette.tsx), [`SettingsView.tsx`](../../apps/desktop/src/components/SettingsView.tsx), [`NewTaskDrawer.tsx`](../../apps/desktop/src/components/NewTaskDrawer.tsx), [`ConversationView.tsx`](../../apps/desktop/src/components/ConversationView.tsx), [`ActiveRuns.tsx`](../../apps/desktop/src/components/ActiveRuns.tsx), [`ApprovalsCard.tsx`](../../apps/desktop/src/components/ApprovalsCard.tsx), [`04-design-system.md`](../04-design-system.md), [`contract.md`](../api/contract.md), router `runs`/`chat`/`providers`/`workflows`, ADR 0016–0019.
> **Limite:** audit statico (codice, test, documenti); nessun test con utenti e nessuna esecuzione dell'app. La UI è ancora un'anteprima demo non collegata al runtime.

## 0. Verdetto

- La riduzione visiva è giusta: 3 voci reali in sidebar, home calma, un solo accento. Ma **l'IA è rimasta quella del backend**: "run", "task loop", "verifier", "replan", "checkpoint", "provider", "usage", "workflow", "team" sono concetti di implementazione esposti o in attesa di esserlo.
- **La palette non è una palette di azioni**: mappa le 10 voci di navigazione più "Nuova attività" (`App.tsx:44-64`) e 7 su 11 sono marcate "Pianificato". Selezionarle mostra un toast (`App.tsx:131-133`). È un cimitero di schermate, non un acceleratore.
- **Il flusso più frequente, conversare, non ha un inizio**: non esiste un pulsante "Nuova conversazione"; l'unica azione primaria è "Nuova attività" (`App.tsx:219-229`), che apre un drawer con obiettivo, autonomia, Auto Prompting, round massimi, Plan Review, modello e budget (`NewTaskDrawer.tsx:162-301`).
- **La Home non è ancora un inbox**: "In corso" è un elenco statico non cliccabile (`ActiveRuns.tsx:20-48`) e la fixture mette un'attività "In attesa di approvazione" dentro "In corso" (`preview/dashboard.ts:110-125`) mentre la stessa richiesta compare in "Da approvare". Il backend conosce tre Attese dell'utente distinte: `waiting_approval`, `paused/plan_review`, `waiting_input`; la Home ne mostra una sola, demo.
- **Il primo avvio non esiste come flusso**: l'app apre "Bentornato." su dati demo; pairing/auth e provider esistono nel backend e negli endpoint, ma non hanno una porta d'ingresso nella UI.

## 1. Mappa concettuale

| Termine attuale | Cos'è per la persona | Nome UI proposto | Dove vive |
|---|---|---|---|
| `run` (in UI "Dettagli run", "Avvia run") | Un lavoro eseguito dall'agente: passi, budget, stato, attese | **Attività** | Home, Attività, contesto; "run" solo in Dettagli tecnici e API |
| Conversazione | Lo scambio di messaggi; dove si chiede e si continua | **Conversazione** | Conversazioni; le chat pure (`kind=chat`) non stanno in Attività |
| Task / step del piano | I passi che l'attività propone ed esegue | **Piano / passi** | Dettaglio attività, revisione piano; "task loop" solo in Dettagli |
| Agente | Chi esegue il lavoro (profilo, ruolo, permessi) | **agente** (profilo in Impostazioni) | Dentro l'attività, non in sidebar; "mYagent" è l'assistente, non "l'agente" |
| Subagente | Delega interna a contesto isolato | **subagente** (solo in Dettagli) | Nessuna entità di navigazione; compare come passo dell'attività |
| Team | Più agenti coordinati con compiti condivisi | **team** — non esposto | Fase 7; oggi esistono solo i subagenti read-only |
| Workflow | Definizione YAML versionata, automazione riusabile o pianificata | **Automazione** | Nascosto finché non esiste un motore; oggi solo CRUD admin (`workflows.py`) |
| Approvazione | Permesso per un'azione concreta (comando, file, rete), legato a hash e scadenza | **Approvazione** | "In attesa di te" in Home, dettaglio nel contesto |
| Plan Review / `ask` | Piano da rivedere prima di eseguire / domanda bloccante dell'agente | **Piano da rivedere** / **Domanda** | Stessa inbox, etichette e azioni distinte |
| Checkpoint / rewind | Istantanea dei file del workspace; non annulla shell, rete, DB | **Punto di ripristino** / **Ripristina** | In fondo al dettaglio attività; distinto da "Riprendi" (riavvio del run) |
| Provider / chiave | Servizio AI, endpoint, credenziali, quote condivise | **Modelli e chiavi** | Impostazioni; "provider" solo nel dettaglio tecnico |
| Usage | Token, richieste, costo stimato | **Utilizzo e costi** | Impostazioni; "Usage" va tolto dalla UI |
| Auto Prompting, loop annidati, verifier, replan | Configurazione e diagnostica avanzata | **Opzioni** con etichette in lingua | Drawer sotto "Opzioni", chiuso; inspector dietro "Dettagli" |

**Chiari da tenere:** Conversazioni, Impostazioni, In corso, Da approvare, Approva/Rifiuta, "Bentornato.", "Ecco dove eravamo rimasti.".
**Da evitare nella UI:** run, task, loop annidati, verifier, replan, Auto Prompting, Plan Review, checkpoint, rewind, provider, usage, workflow, team, subagenti, thread. "Attività" è accettabile come nome utente del run se il glossario è unico; "Panoramica" è un titolo da report, "Home" è più umano.

## 2. Schermate e navigazione: dove sta cosa

| Voce | Oggi | Proposta |
|---|---|---|
| Panoramica | Sidebar (3 voci reali); saluto, In corso, Da approvare, nota demo | **Home = inbox**; rinomina consigliata "Home"; badge con il numero di cose in attesa di te |
| Attività | Voce sidebar e palette marcata pianificata | **4ª voce in sidebar solo quando lo storico è reale**; attenzione e "in corso" restano in Home |
| Approvazioni | Solo card demo in Home; nessuna voce | **Nessuna voce dedicata**: "In attesa di te" in Home + badge su Home + voce in palette; notifiche/deep link aprono il contesto |
| Conversazioni | Sidebar; thread demo fisso, nessuna "nuova"; "Nuova attività" apre il drawer | Sidebar + **"Nuova conversazione"** primaria (Conversazioni e topbar "+"); thread + composer; dettagli tecnici su richiesta |
| Agenti & team | Palette, pianificata | **Nascosta**; profili agente in Impostazioni quando reali (Fase 7); team rimandato |
| Workflow | Palette, pianificata | **Nascosto** (CRUD WIP, nessun motore); poi "Automazioni" in Impostazioni o 5ª voce solo se usata quotidianamente |
| Provider & chiavi | Palette + tab "Provider" in Impostazioni, entrambe pianificate: due vicoli ciechi | **Impostazioni > Modelli e chiavi**; niente voce top-level; ingressi da onboarding, empty state, selettore modello, palette |
| Plugin & skill / Memoria / Log & audit | Tre voci in palette, pianificate | **Nascoste**; poi Impostazioni > Estensioni / Memoria / Registro |
| Tab Impostazioni | 6 tab, 1 attiva (`Usage`), 5 toast | Solo tab reali; "Usage" → "Utilizzo e costi"; niente tab pianificate finché non ci sono dati |
| Command palette | 11 voci di cui 7 pianificate; elenco di schermate | **Solo azioni e oggetti reali**: nuova conversazione/attività, cerca, apri in attesa, vai a costi/modelli; niente "Pianificato" |
| Contesto (in-page) | Inspector sempre aperto con run id, budget, loop, verifier, permessi R0–R2 | Approvazione, piano, domanda, ripristino, modello, costo dell'attività **nel contesto**; inspector dietro "Dettagli" |

Regola di allocazione: voce in sidebar solo per un'area di lavoro frequente; Impostazioni per configurazione rara; palette per azioni e salti; contesto per ciò che serve mentre si decide. Se una cosa non è reale, non è una voce.

## 3. Home: un unico inbox di lavoro, non una dashboard

- **Niente metriche sopra la piega**: token, costo, agenti operativi, workflow e orbite non dicono cosa fare adesso e sono già in Impostazioni > Utilizzo e costi o nelle schermate dedicate.
- **Ordine dell'inbox** (una sola card per attività, mai due sezioni insieme):
  1. **In attesa di te** — approvazioni tool (comando, rischio, scadenza, Approva/Rifiuta), piani da rivedere ("Apri piano" → modifica → approva), domande (`ask`: "Rispondi"). In cima, con scadenza visibile; max 3 + "Vedi tutti".
  2. **In corso** — attività `running`/`queued` con ultimo passo noto e tempo; niente percentuali se il backend non le fornisce.
  3. **Da riprendere** — `paused` (dopo rifiuto/scadenza), `interrupted`, `budget_exhausted`: "Riprendi" o "Riprova" con il motivo.
  4. **Conversazioni recenti** — ultime 3–5, con "Apri tutte".
- **Sopra la piega:** saluto, una sola azione primaria, "In attesa di te" (se c'è) e l'inizio di "In corso". Una riga sobria in fondo: "Spesa del mese: … · Utilizzo e costi".
- **Stati vuoti onesti:** senza modello collegato, "Collega un modello per iniziare" con una sola CTA; senza lavoro, il composer direttamente in Home. "Bentornato." compare solo dopo una connessione reale, mai su dati demo.
- **Un solo contatore di attenzione:** approvazioni + piani + domande; è il numero sul badge di Home. Un'attività in attesa non resta anche in "In corso".

## 4. Flussi principali

| Flusso | Oggi | Proposta | Clic (oggi → dopo) | Dove ci si perde oggi |
|---|---|---|---|---|
| Primo avvio / pairing | Nessun onboarding: si apre "Bentornato." su dati demo; pairing e provider esistono solo nel backend | Server locale o indirizzo/QR → conferma dispositivo → collega un modello (chiave o Ollama) → Home; se manca il modello, empty state in Home | n/d → 3 passi | "Bentornato." prima di qualsiasi connessione; stato "demo" in fondo alla sidebar; nessuna strada verso una chiave |
| Nuova conversazione | Sidebar → thread demo fisso; nessun "nuova"; unica CTA "Nuova attività" apre il drawer con 7 decisioni | "Nuova conversazione" in Conversazioni/topbar apre thread vuoto con composer; "Assegna un lavoro" è una scelta esplicita; autonomia, Auto Prompting, Plan Review e budget stanno sotto "Opzioni" chiuse con default sensati | 2 + configurazione → 1 | Chi vuole chattare finisce in un workspace agente; gergo ("loop annidati", "verifier") prima del primo messaggio |
| Riprendere un'attività | Righe "In corso" non cliccabili; "Riprendi" esiste solo nella conversazione demo; nessuna lista di ciò che è in pausa | Card in "Da riprendere" → dettaglio attività → "Riprendi" (2 clic); stato e motivo visibili; "Pausa" e "Annulla" distinti | n/d → 2 | Run in attesa di approvazione duplicato in "In corso" e "Da approvare"; "Ferma" non dice se mette in pausa o annulla |
| Approvare / rispondere / rivedere piano | Solo una richiesta demo Approva/Rifiuta, locale; `ask` e Plan Review assenti | Inbox unico: tool = Approva/Rifiuta (1 clic); piano = "Apri piano" → modifica → approva (2–3); domanda = "Rispondi" inline (1) | 1 → 1–3 | Tre attese diverse sembrano una sola; dopo la decisione non si dice che il run riparte |
| Controllare costi | 2 clic: Impostazioni → tab `Usage` già attiva; filtro 7g/30g/90g; nessun costo in Home né nell'attività | Impostazioni > Utilizzo e costi (2 clic); costo dell'attività nel dettaglio; link da palette; riga in Home | 2 → 2 | Etichetta inglese "Usage" contro il titolo italiano "Utilizzo e costi"; nessun segnale di spesa fuori dalle impostazioni |
| Cambiare provider/chiave | Due vicoli ciechi: palette "Provider & chiavi" → toast; tab "Provider" → toast | Impostazioni > Modelli e chiavi (aggiungi, prova, ruota); scorciatoia da palette "Aggiungi chiave" e dal selettore modello "Gestisci modelli…"; empty state in Home | n/d → 3–4 | Non esiste un percorso che porti a una chiave reale; il selettore modello non collega alla configurazione |

## 5. Naming, raggruppamento, sidebar finale

**Sidebar finale (4 voci, nessun gruppo; "Lavoro / Sistema" solo se crescerà):**

1. **Home** — inbox, badge delle attese. (Rinomina di "Panoramica"; reversibile.)
2. **Attività** — tutti i lavori agentici, filtro e ricerca, subagenti annidati; le chat pure restano in Conversazioni. Solo con backend e storico reali.
3. **Conversazioni** — thread, ricerca, "Nuova conversazione".
4. **Impostazioni** — sezioni solo quando reali: Utilizzo e costi · Modelli e chiavi · Autonomia e permessi · Estensioni · Memoria · Server e dispositivo · Registro · Notifiche · Generale.

**Oggi** la sidebar resta a 3 (Home, Conversazioni, Impostazioni) finché "Attività" non può mostrare lavoro vero; in fondo, stato di connessione reale ("myagentd connesso · v…"), non "demo". Nessuna voce pianificata in sidebar, palette o tab.

## 6. Cosa rimandare e cosa nascondere

- **Rimandare:** marketplace delle estensioni, editor visuale dei workflow, metriche/KPI in Home, team e profili agente, plugin/skill/MCP, memoria, audit esportabile, automazioni programmate, computer use (Fase 11).
- **Nascondere finché non è reale:** tutte le voci "Pianificato" in palette e tab Impostazioni (oggi 7 voci `navItems` non disponibili e 5 tab), i relativi toast; "Agenti & team", "Workflow", "Provider & chiavi", "Plugin & skill", "Memoria", "Log & audit"; Auto Prompting, loop annidati, verifier e Plan Review dal composer principale; l'inspector con run id, budget, permessi R0–R2, loop e verifier. Un CRUD workflow senza motore non è una funzione da mostrare.

## 7. Rischi e migrazione

- **Glossario unico, non rinomine sparse:** il backend e il contratto restano tecnici (`run`, `workflow`, `provider`, `usage`, `checkpoint`); la UI traduce in un solo modulo di copy. "Attività" (lavoro) ≠ "passo" (task del piano) ≠ "conversazione" (thread): congelare ora evita di doverlo rifare dopo.
- **Route e deep link:** oggi l'hash conosce solo 3 viste (`App.tsx:25-28, 105-116`). Notifiche e deep link (`run/{id}`, `conversation/{id}`, `approval/{id}`) devono aprire rispettivamente dettaglio attività, conversazione e inbox; `#/settings/usage` va mantenuto o rediretto a "Utilizzo e costi".
- **Test e documenti da aggiornare insieme:** `App.test.tsx` si aspetta "Agenti & team" pianificata in palette e "Usage" raggiungibile solo da Impostazioni; `04-design-system.md` §4.1/§7.4 descrive sidebar a 3 voci e Usage unico. Rimuovere le voci pianificate senza aggiornarli rompe i test e lascia la doc falsa.
- **Rischio di semplificare troppo:** nascondere i provider senza onboarding, empty state e scorciatoie rende "nessun modello" un vicolo cieco. "Pausa" e "Annulla" hanno semantiche diverse nel backend (`/pause`, `/cancel`): non ridurle a "Ferma".
- **Ordine di migrazione:** (1) glossario + rimozione voci pianificate, (2) onboarding e Modelli e chiavi, (3) Nuova conversazione e composer con Opzioni chiuse, (4) Home inbox collegata ad approvazioni/piano/domande, (5) storico e Attività come 4ª voce, (6) riga costi e rinomina Usage.

## Proposta di IA in 5 righe

1. **Home è l'unico inbox**: in attesa di te → in corso → da riprendere → conversazioni recenti; niente metriche, una card per attività, badge delle attese.
2. **Sidebar a 4 voci** (Home, Attività, Conversazioni, Impostazioni), con Attività visibile solo quando lo storico è reale; oggi 3.
3. **Conversazioni** è dove si chatta (nuova conversazione in 1 clic, Opzioni chiuse); **Attività** è dove si guarda e si riprende un lavoro; un run non vive in due posti.
4. **Impostazioni** contiene Utilizzo e costi, Modelli e chiavi, Autonomia e permessi ed Estensioni/Registro; provider e usage non sono voci top-level.
5. **Palette solo per azioni reali** e solo decisioni nel contesto; tutto il pianificato sparisce dalla UI finché non funziona.

## 3 decisioni da prendere

1. **Sidebar: 3 o 4 voci?** Consiglio 4 voci come destinazione, ma "Attività" entra solo con backend e storico reali; nel frattempo Home assorbe tutto. Alternative: tenere 3 voci e mettere lo storico in una vista raggiunta da "Vedi tutte le attività".
2. **Modelli e chiavi: dentro Impostazioni o voce top-level?** Consiglio dentro Impostazioni, con ingressi obbligatori da onboarding, empty state della Home, selettore modello e palette; una voce top-level solo se in futuro la gestione delle chiavi diventa un'attività quotidiana.
3. **Attese dell'utente: un inbox unico in Home o una schermata "Da approvare" dedicata?** Consiglio inbox unico in Home (approvazioni tool, piani, domande) con badge e nessuna voce separata; una schermata dedicata solo quando il volume di richieste non sta più sopra la piega.
