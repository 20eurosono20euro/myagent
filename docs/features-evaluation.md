# Valutazione delle funzionalità aggiuntive

> Criteri: utilità reale per l'utente, differenziazione, costo, rischio,
> dipendenze. **Priorità:** P0 = Must per il perimetro indicato (MVP desktop se
> Fase 4–5, release 0.1 se Fase 6–8); P1 = Should, non blocca il gate ma è
> prevista entro la 0.1; P2 = Could/avanzata dopo la 0.1; P3 = rimandata.
> Complessità: S/M/L/XL.
> Nessuna di queste voci è implementata salvo quanto indicato nella dashboard
> demo.

## 1. Capacità richieste dal brief

| Funzionalità | A cosa serve / problema | Tecnologia e dipendenze | Complessità | Rischio principale | Pri | Fase |
|---|---|---|---|---|---|---|
| Ricerca web | Trovare fonti aggiornate senza copiare/incollare | API di ricerca del provider o motore configurato, tool HTTP con allowlist, citazioni, contenuti come non fidati | M | Prompt injection, costi, qualità delle fonti | P1 | 6 |
| Deep research | Piano di ricerca multi-fonte, sintesi con evidenze | Planner + sub-agenti Researcher + memoria/trace + limiti di budget | L | Costo, tempi, allucinazioni; richiede verifica fonti | P2 | 7 |
| Analisi documenti | Estrarre testo/tabelle/struttura da PDF/DOCX/XLSX/HTML/CSV | Parser locali (`pypdf`, `python-docx`, `openpyxl`, `beautifulsoup`) con sandbox e limiti; OCR solo se richiesto | M | Macro, file malevoli, dimensione; non eseguire contenuto | P1 | 5 |
| Multimodalità / visione | Capire screenshot, diagrammi, immagini | Adapter capability; input immagine; storage artefatti; privacy avvisi | M | Provider diversi, costi, dati sensibili | P1 | 5–6 |
| Elaborazione immagini | Ridimensionare, ritagliare, OCR, confrontare screenshot | Libreria locale (Pillow), tool espliciti, sandbox; output come artefatti | S | Dipendenze native, sicurezza file | P2 | 6 |
| Repository Git | Capire stato, diff, cronologia; proporre commit | Tool git in sandbox con allowlist; approvazione per scritture; niente push automatico | M | Force-push/reset distruttivi; credenziali | P0 (read) / P1 (write) | 5 |
| Assistenza sviluppo software | Task reali su repo, test, patch, review | Runtime agente + tool fs/shell/git + verifier + contesto progetto | L | Qualità e sicurezza delle patch; loop costosi | P0 | 5 |
| Terminale integrato | Eseguire comandi con output visibile | Sessione backend, SSE/WebSocket, stessi permessi e sandbox della shell | M | Escape, processi orfani, output enorme | P1 | 6 |
| Editor di file | Modificare file senza uscire dall'app | Editor web (CodeMirror/Monaco) + salvataggio via backend + diff/conferma | M | Editing remoto, conflitti, XSS | P1 | 6 |
| Browser automation | Agire su siti, raccogliere dati | Playwright in sandbox, profilo effimero, allowlist, screenshot, approvazioni per azioni esterne | L | Login/cookie, azioni irreversibili, bot detection | P2 | 6–7 |
| Computer use desktop | Osservare lo schermo e pilotare mouse/tastiera come un utente | Bridge MCP opzionale a [DeskDive v0.2.0](research/deskdive-v0.2.0.md) o toolset nativo con HUD, capture, gate distruttivo locale; solo sessione locale | XL | Screen data, input injection, Wayland/OS, aggiramento gate | P2 | 11 |
| Voce bidirezionale per computer use | Dare comandi vocali durante una sessione locale | STT/TTS locali o provider con consenso; audio non persistente di default | L | Privacy microfono, costi, latenza | P2 | 11+ |
| Esecuzione codice isolata | Provare script, analizzare dati | Container/bubblewrap/microVM, rete negata, limiti CPU/memoria/tempo | L | Sandbox escape; differenze OS | P1 | 6 |
| RAG / knowledge base | Risposte su documenti di progetto con fonti | Chunking, embedding (locale dove possibile), indice separato, citazioni, refresh | L | Privacy embedding, qualità retrieval, memoria obsoleta | P1 | 6 |
| Memoria per progetto | Preferenze, decisioni, fatti persistono | Memoria strutturata con provenienza, scope, FTS, embedding opzionale; UI controllo | M | Memory poisoning, dati sensibili, cancellazione | P0 (base) / P1 (semantica) | 5–6 |
| Pianificazione attività | Task complessi in fasi verificabili | Planner JSON Schema, task DAG, checkpoint, verifier | L | Overplanning, costo, fragilità | P0 | 5 |
| **Plan Review (Plan & Act)** | L'agente modifica file prima che il piano sia condiviso | `plan_review`: pausa dopo il piano, `PATCH` del piano con `If-Match`, approvazione legata a `plan_version`; tool R2+ restano soggetti a policy; esplorazione read-only in una fetta successiva | M | Pausa in più, abuso di approvazioni, piano troppo generico | P1 | 5 |
| **Checkpoint workspace + rewind** | Un cambiamento sbagliato è difficile da annullare senza Git | Store ombra locale prima/dopo i tool che scrivono, confronto, ripristino esplicito e audit; dichiarare che shell/rete/DB non sono annullati; non è backup | L | Spazio, modifiche esterne, falsa sicurezza, file grandi | P1 | 5 |
| **Subagenti isolati** | Un contesto unico si satura e mischia compiti | Run figlio con contesto separato, permessi sottoinsieme, budget, profondità e report; il team persistente resta Fase 7 | L | Costo, conflitti file, fuga di permessi, ricorsione | P1 | 7 |
| Automazioni programmate | Eseguire workflow/report a orari | Scheduler durevole con fuso, audit, limiti, notifiche | M | Esecuzioni non volute, timezone, crash | P1 | 6 |
| API pubbliche | Integrare mYagent con altri sistemi | OpenAPI, token API con scope, rate limit, audit, versioning | M | Esposizione, abuso, auth | P1 | 6–8 |
| Webhook | Ricevere eventi da servizi/notificare | Endpoint firmati HMAC, replay window, allowlist, nessuna esposizione pubblica di default | M | Spoofing/replay; serve tunnel/VPN | P2 | 8 |
| Notifiche | Sapere che un run finisce o richiede approvazione | Desktop nativo, UnifiedPush/ntfy/FCM, preferenze, rate limit | M | Doze, privacy, dipendenza Google opzionale | P0 | 4/8 |
| Export/import conversazioni | Portabilità e backup | Markdown/JSON versionato, artefatti, redazione | S | Segreti, file enormi | P1 | 6 |
| Template di prompt | Riusare istruzioni buone | Libreria versionata, variabili validate, anteprima, niente eval | S | Injection nelle variabili | P1 | 6 |
| Libreria workflow | Condividere automazioni | YAML versionati, catalogo locale, import con review, firma in futuro | M | Import di workflow malevoli | P1 | 6 |
| Marketplace plugin/skill | Scoprire estensioni | Indice firmato, metadata, livelli di fiducia, revoca, nessun auto-update | L | Supply chain; richiede firma/sandbox | P2 | 8+ |
| Profili e ruoli agente | Ruoli riutilizzabili e team | Profili versionati, permessi, budget, template | S | Deriva istruzioni/permessi | P1 | 7 |
| Monitoraggio costi | Evitare bollette e loop | Ledger token/costo per run/chiave/modello, budget e avvisi, stime vs misure | M | Stime inaccurate, prezzi che cambiano | P0 | 4–5 |
| Versionamento configurazioni | Sapere cosa è cambiato | Versioni con diff, rollback, audit; segreti esclusi | S | Rollback di configurazioni con segreti | P1 | 6 |
| Backup e ripristino | Non perdere lavoro | Snapshot DB + config, cifratura, verifica, test di ripristino | M | Backup non testati, segreti | P0 | 4 |
| Cronologia/modifiche | Ricostruire cosa ha fatto l'agente | Trace, diff, artefatti, audit | M | Volume dati, retention | P0 | 5 |
| Attività parallele | Più run indipendenti | Scheduler con concorrenza, budget, lock per progetto | M | Race su file, costo | P1 | 7 |

## 2. Funzionalità distintive proposte (non solo copiare i concorrenti)

| Idea | Cosa risolve | Come | Complessità | Pri | Fase |
|---|---|---|---|---|---|
| **Agent Flight Recorder** | Non si capisce perché un agente ha fatto una scelta o speso tanto | Trace gerarchico persistente: prompt, risposta, tool call, approvazioni, costi, differenze di contesto; export e replay *senza side effect* | L | P1 | 5–6 |
| **Evidence Ledger** | Risposte "verificate" che in realtà sono affermazioni del modello | Ogni conclusione finale collega prove (test, file, output tool, fonti) o dichiara "non verificato"; il verifier non può inventare prove | M | P0 | 5 |
| **Policy Dry-Run / simulatore di autonomia** | L'utente scopre i rischi solo quando l'agente esegue | Simula un piano e mostra quali azioni richiederebbero approvazione, quali dati uscirebbero, quale costo | M | P0 | 5 |
| **Provenance / taint ledger** | Prompt injection e data exfiltration | Ogni contenuto ha origine e livello di fiducia; le azioni di uscita sono marcate; triade letale conservativa | L | P0 | 5 |
| **Workspace multi-dispositivo one-workspace** | Desktop e mobile creano due agenti separati | Backend unico, pairing, SSE, notifiche push, sessione remota; niente sync di provider key | M | P0 | 4/8 |
| **Quota-group dashboard** | Cinque chiavi sembrano cinque volte la capacità | Mostra capacità reale per gruppo, quarantena, reset, motivo dei 429, budget residuo | S | P0 | 4 |
| **Context budget & cache inspector** | Prompt enormi e costi che esplodono | Mostra ripartizione del contesto, token per sezione, cache hit e affinity di chiave; compaction controllabile | M | P1 | 5–6 |
| **Capability Passport per plugin/skill** | L'utente non sa cosa può fare un'estensione | Manifest leggibile: file, rete, segreti, processi, hook; permessi effettivi e audit | M | P1 | 6 |
| **Offline-first mobile inbox** | Il telefono perde notifiche o non ha rete | Cache conversazioni, coda comandi, stato "non inviato", push wake; nessuna esecuzione locale | M | P1 | 8 |
| **Local-only mode verificabile** | Privacy dichiarata ma non dimostrata | Comando/diagnostica che mostra provider configurati, chiamate di rete recenti, telemetria off, dipendenze locali | S | P1 | 6 |
| **Task templates + autoprompt v2** | L'utente non sa scrivere un prompt da agente | Obiettivi → piano strutturato → prompt per task → tool loop → verifier → replan; loop annidati con round/task/tool, budget, checkpoint e checklist di verifica | L | P1 | 5 |
| **Human-in-the-loop inbox** | Approvazioni perse tra desktop e telefono | Coda approvazioni unica, scadenza, notifica, decisione idempotente, audit | M | P0 | 5/8 |
| **Report di compatibilità** | Claim "compatibile Claude" non verificabili | Import dry-run con tabella supportato/adattato/non supportato e motivazioni | S | P1 | 6 |
| **Budget guard cross-provider** | Fallback o team bruciano più del previsto | Prenotazione budget transazionale per run/team/giorno, kill switch e notifica | M | P0 | 5 |

## 3. Cose da non fare ora

- Marketplace pubblico e auto-update delle estensioni.
- Browser automation personale con cookie dell'utente.
- Agenti che si creano a vicenda senza limiti di profondità/budget.
- Motore di workflow con scripting arbitrario (`eval`).
- RAG con embedding remoti attivati in silenzio.
- Coda distribuita/Redis/Postgres per un singolo utente.
- Supporto multi-utente completo prima di aver stabilizzato l'MVP.
- "Compatibilità totale" con Claude Code, Codex o altri host.
- Telemetria obbligatoria per "migliorare il prodotto".

## 4. Priorità per l'MVP

**Dentro l'MVP desktop:** git (letture e scritture con approvazione), agente
sviluppo, pianificazione, memoria base, costi, backup, notifiche desktop.
Ricerca web, lettura documenti, multimodalità, RAG, team, workflow, browser
automation, automazioni programmate e task paralleli completi sono
Should/avanzati: Fase 6+.

**Filo conduttore della roadmap:** il prodotto deve eccellere in **task di sviluppo
controllati** (filesystem, shell, git, test, review) prima di allargarsi a
ricerca profonda e automazioni web. Questa è la scelta che riduce il rischio di
sicurezza e rende l'MVP utile a chi sviluppa.
