# Prompt originale del progetto mYagent

> Brief originale fornito dall'utente (estratto da `Untitled 1.odt`, 21/12/2026).
> È il riferimento di prodotto/visione citato in `README.md`, `docs/00-decision-brief.md`
> e `docs/01-requirements.md`. Le decisioni tecniche successive sono negli ADR (`docs/adr/`).

## mYagent — Progettazione e sviluppo di un agente AI multipiattaforma open source

## 1. Ruolo e obiettivo generale

Agisci come un team multidisciplinare di sviluppo software composto da:

Software architect e system architect.

Senior full-stack developer.

AI engineer specializzato in agenti autonomi e orchestrazione LLM.

Backend e API engineer.

Frontend/UI/UX designer.

Android developer.

Linux desktop developer.

Windows desktop developer.

macOS desktop developer.

Cybersecurity engineer.

QA engineer e technical writer.

Il tuo compito è progettare e sviluppare mYagent, un agente AI avanzato, modulare, multipiattaforma e completamente open source.

Non voglio un semplice chatbot con una bella interfaccia grafica. Voglio realizzare un ambiente di lavoro AI completo, capace di utilizzare strumenti, eseguire attività articolate, pianificare operazioni, gestire workflow, collaborare con altri agenti e integrarsi con plugin e skill esterne.

Il progetto dovrà essere sviluppato inizialmente per Fedora Linux e Android, ma dovrà essere predisposto fin dall'inizio per supportare in futuro anche:

macOS.

Windows.

Ubuntu.

Debian.

L'obiettivo è avere un unico prodotto, con un'esperienza coerente e funzionalità condivise, distribuito attraverso applicazioni specifiche per ogni sistema operativo.

Non limitarti a implementare le funzionalità più ovvie: studia il panorama attuale degli agenti AI, individua le soluzioni tecniche migliori e proponi funzionalità realmente utili che possano distinguere mYagent dagli strumenti già esistenti.

Prima di iniziare a scrivere codice, svolgi una fase approfondita di ricerca e analisi.

## 2. Piattaforme e modalità di utilizzo

Il progetto dovrà essere accessibile da computer e smartphone, con un'architettura centralizzata.

## 2.1 Applicazioni desktop multipiattaforma

La prima piattaforma desktop da sviluppare è Linux Fedora.

Voglio un'applicazione desktop vera e propria, installabile ed eseguibile come un normale programma, non una semplice pagina web aperta nel browser attraverso un collegamento sul desktop.

Requisiti:

Applicazione desktop standalone.

Avvio tramite icona nel menu applicazioni.

Supporto alle notifiche native.

Gestione delle finestre e delle impostazioni dell'applicazione.

Possibilità di mantenere attivo il servizio backend anche quando la finestra principale viene chiusa, secondo le preferenze dell'utente.

Avvio automatico del servizio, configurabile.

Gestione chiara dello stato del server e della connessione.

Possibilità di aggiornare l'applicazione senza perdere configurazioni, conversazioni o dati.

Distribuzione mediante formati adeguati al sistema operativo.

Integrazione con le funzionalità native della piattaforma.

## Roadmap dei sistemi operativi desktop

Fedora sarà la prima piattaforma desktop ufficialmente supportata e sulla quale concentrare lo sviluppo iniziale.

Successivamente dovranno essere realizzate le seguenti versioni:

Piattaforma

Distribuzione prevista

Priorità

Fedora Linux

RPM e Flatpak, valutando AppImage

Prima versione

Ubuntu

DEB, Snap o Flatpak, valutandone la convenienza

Futura

Debian

DEB e Flatpak, ove appropriato

Futura

Windows

Installer EXE/MSI e aggiornamenti

Futura

macOS

Applicazione DMG e distribuzione compatibile con macOS

Futura

Android

APK installabile

Prima versione

Le versioni future non devono essere semplici conversioni superficiali dell'interfaccia: devono essere applicazioni desktop effettivamente installabili, con una corretta integrazione nell'ambiente operativo di riferimento.

## Requisito architetturale fondamentale

Non progettare mYagent come un'applicazione legata esclusivamente a Fedora.

Fin dall'inizio, separa le funzionalità specifiche del sistema operativo dal codice condiviso.

Prevedi:

Un core applicativo indipendente dal sistema operativo.

Un'interfaccia grafica condivisibile tra le piattaforme, dove opportuno.

Un livello di astrazione per le funzionalità native.

Gestione portabile delle configurazioni.

Gestione multipiattaforma delle notifiche.

Gestione dei percorsi e delle autorizzazioni filesystem.

Gestione sicura delle credenziali tramite i sistemi nativi disponibili.

Gestione dei processi e dei servizi in base al sistema operativo.

Sistema di aggiornamento specifico per piattaforma.

Packaging e distribuzione indipendenti.

Test automatici su ogni piattaforma supportata.

Valuta attentamente tecnologie come Tauri, Electron, Qt e altre soluzioni eventualmente più adatte. Confrontale considerando prestazioni, consumi, sicurezza, integrazione con i sistemi operativi e facilità di manutenzione.

Voglio evitare di dover riscrivere gran parte del progetto quando arriverà il momento di sviluppare le versioni per Windows, macOS, Ubuntu e Debian.

La scelta tecnologica deve essere motivata, non effettuata per abitudine.

## 2.2 Server locale e accesso remoto

Il computer Fedora dovrà ospitare il backend principale di mYagent.

Il server dovrà rimanere attivo indipendentemente dal fatto che l'interfaccia desktop sia aperta.

Il risultato desiderato è il seguente:

Avvio del computer.

Avvio del servizio mYagent, automaticamente o manualmente.

Disponibilità del backend sulla rete autorizzata.

Possibilità di collegarsi dal computer attraverso l'applicazione desktop.

Possibilità di collegarsi dallo smartphone Android anche quando non si è collegati alla stessa rete Wi-Fi.

Devi quindi progettare un sistema di accesso remoto affidabile e sicuro.

Analizza soluzioni come Tailscale, WireGuard, VPN privata e altre soluzioni self-hosted eventualmente più appropriate.

Non esporre indiscriminatamente il backend su Internet. Prevedi autenticazione, autorizzazione, cifratura delle comunicazioni, gestione delle sessioni e protezione contro accessi non autorizzati.

Valuta inoltre la futura possibilità di ospitare il backend su Windows o macOS e di collegare client desktop da sistemi operativi differenti.

L'architettura dovrà consentire di separare il server dal client: il backend potrà essere eseguito su una macchina, mentre le applicazioni desktop e mobili potranno collegarsi da altri dispositivi autorizzati.

L'obiettivo è avere un unico ambiente AI utilizzabile da più dispositivi, senza creare istanze separate dell'agente.

## 2.3 Applicazione Android

La versione Android dovrà essere distribuita come file APK installabile.

Non voglio semplicemente replicare l'interfaccia desktop su uno schermo più piccolo: l'esperienza mobile dovrà essere progettata appositamente.

Caratteristiche richieste:

Interfaccia più semplice e intuitiva.

Possibilità di scrivere e inviare prompt.

Visualizzazione delle conversazioni.

Consultazione delle risposte dell'agente.

Possibilità di interrompere un'attività.

Visualizzazione dello stato di esecuzione.

Accesso alle funzionalità principali dell'agente.

Selezione del modello, quando disponibile.

Possibilità di allegare file e immagini, se supportato.

Notifiche sul completamento delle attività o su richieste di autorizzazione.

Gestione della connessione con il server desktop.

Schermata per configurare e verificare la connessione.

La versione mobile deve poter sfruttare tutte le capacità del backend, pur mantenendo una UI più essenziale.

Valuta se sviluppare l'applicazione nativamente con Kotlin oppure utilizzare una soluzione multipiattaforma. Motiva la decisione considerando prestazioni, compatibilità, manutenzione e qualità dell'esperienza Android.

## 3. Identità visiva e interfaccia

Il nome provvisorio del progetto è mYagent.

Crea un'identità grafica temporanea, professionale e facilmente sostituibile.

## 3.1 Tema grafico

L'intera applicazione deve avere una personalità visiva riconoscibile:

Tema prevalentemente scuro.

Viola come colore dominante.

Gradienti viola utilizzati con moderazione.

Accenti luminosi per gli stati attivi.

Contrasti ben studiati.

Tipografia moderna e leggibile.

Iconografia coerente.

Animazioni fluide, ma non invasive.

Layout ordinato e professionale.

Evita un'interfaccia generica che sembri una copia di ChatGPT o di altri chatbot.

Voglio una UI che trasmetta l'idea di una vera piattaforma di orchestrazione AI.

## 3.2 Logo provvisorio

Inventa un logo originale e anonimo, facilmente sostituibile in futuro.

Non dedicare troppo tempo all'identità definitiva: per ora serve un simbolo riconoscibile e coerente con il tema viola e scuro.

Prevedi che il logo possa essere sostituito senza dover modificare manualmente numerosi componenti dell'applicazione.

## 3.3 Interfaccia desktop

Progetta un'interfaccia desktop che consenta di controllare in modo intuitivo le diverse funzionalità dell'agente.

Valuta la presenza di:

Sidebar laterale.

Cronologia delle conversazioni.

Area principale di interazione.

Editor dei prompt.

Selettore dei modelli AI.

Indicatore dello stato dell'agente.

Visualizzazione dei processi in corso.

Pannello delle attività e dei workflow.

Gestione degli agenti secondari.

Gestione dei plugin e delle skill.

Console dei log.

Gestione dei provider e delle API key.

Impostazioni generali.

Non inserire tutto nella schermata principale: organizza le informazioni secondo una gerarchia visiva chiara.

La UI deve essere modulare e poter crescere senza diventare caotica.

## 3.4 Interfaccia mobile

La versione Android dovrà avere una sua identità funzionale coerente con quella desktop.

Dovrà privilegiare:

Navigazione semplice.

Composer dei prompt facilmente accessibile.

Conversazioni leggibili.

Stato dei task.

Notifiche.

Accesso alle attività in corso.

Gestione delle approvazioni.

Le funzionalità avanzate dovranno essere accessibili senza appesantire l'esperienza quotidiana.

## 3.5 Progettazione iterativa della UI

Questa parte è particolarmente importante.

Prima di sviluppare tutte le schermate, realizza una prima proposta grafica.

Procedi per schermate e componenti:

Dashboard principale.

Interfaccia di conversazione.

Configurazione dei provider.

Gestione delle API key.

Gestione dei plugin e delle skill.

Gestione degli agenti e dei team.

Workflow e attività.

Impostazioni.

Interfaccia mobile Android.

Ogni volta che completi una schermata o una modifica visiva significativa, genera e mostrami uno screenshot reale dell'interfaccia.

Voglio seguire lo sviluppo visivo passo dopo passo e poter suggerire modifiche durante il lavoro.

Gli screenshot devono provenire dall'applicazione effettivamente realizzata o da una build di anteprima funzionante, non essere semplici descrizioni testuali.

Organizza il codice della UI in componenti riutilizzabili e mantieni una libreria di design coerente.

Il design system dovrà essere condiviso tra le future versioni desktop, adattandosi alle convenzioni e alle dimensioni delle diverse piattaforme.

## 4. Ricerca approfondita: cosa deve saper fare un agente AI moderno

Prima di scegliere le tecnologie e iniziare l'implementazione, conduci una ricerca approfondita sullo stato attuale degli agenti AI.

Non fermarti alle definizioni generiche: analizza architetture, framework, strumenti, standard, prodotti concorrenti, funzionalità e limiti.

Consulta documentazione ufficiale, repository open source, progetti attivi, pubblicazioni tecniche ed esempi implementativi.

Verifica che le informazioni siano aggiornate alla data effettiva della ricerca.

## 4.1 Analisi del panorama

Studia e confronta, tra gli altri, questi progetti e sistemi:

Claude Code.

OpenAI Codex.

OpenHands.

LangGraph.

AutoGen.

CrewAI.

n8n.

Dify.

Flowise.

Continue.

Aider.

Open Interpreter.

Altri agent framework e strumenti che ritieni particolarmente interessanti.

Non devi necessariamente integrare tutti questi progetti. Devi capire quali funzionalità offrono, come sono strutturati e quali idee vale la pena adottare.

Per ogni soluzione rilevante individua:

Funzioni principali.

Architettura.

Modalità di orchestrazione.

Gestione degli strumenti.

Memoria e contesto.

Supporto ai modelli.

Estensibilità.

Gestione dei workflow.

Supporto multi-agente.

Punti di forza.

Limiti e criticità.

Licenza e possibilità di riutilizzo.

Cita le fonti e distingui sempre le funzionalità effettivamente disponibili da quelle ancora sperimentali o pianificate.

## 4.2 Funzioni essenziali di un agente

Analizza e definisci come implementare almeno queste capacità:

Pianificazione e ragionamento

Interpretazione degli obiettivi.

Decomposizione di attività complesse.

Creazione di piani.

Esecuzione per fasi.

Verifica dei risultati.

Gestione degli errori.

Revisione del piano durante l'esecuzione.

Utilizzo degli strumenti

Chiamate a tool.

Accesso controllato al filesystem.

Esecuzione di comandi.

Interazione con API.

Navigazione web, ove prevista.

Elaborazione di file.

Gestione di input e output strutturati.

Memoria

Memoria della conversazione.

Memoria persistente.

Memoria di progetto.

Recupero delle informazioni rilevanti.

Gestione del contesto.

Indicizzazione e ricerca semantica, quando utile.

Controllo dell'utente sui dati memorizzati.

Autonomia

Esecuzione di attività articolate.

Monitoraggio dei processi.

Retry controllati.

Recupero dagli errori.

Interruzione e ripresa delle attività.

Richiesta di approvazione quando necessaria.

Gestione dei progetti

Contesto separato per progetto.

File di riferimento.

Istruzioni persistenti.

Workflow dedicati.

Cronologia delle modifiche.

Attività parallele.

Osservabilità

Log.

Tracciamento delle operazioni.

Token utilizzati.

Consumo stimato.

Tempo di esecuzione.

Chiamate ai provider.

Errori e diagnostica.

Non trattare queste funzionalità come una semplice lista da implementare indiscriminatamente. Valuta priorità, complessità e utilità reale.

## 5. Funzionalità avanzate da integrare

Voglio che mYagent possa diventare una piattaforma agentica completa.

Analizza e proponi le migliori funzionalità disponibili, distinguendo quelle indispensabili da quelle avanzate.

## 5.1 Agent Team Work e multi-agent orchestration

Una delle funzionalità più importanti è la possibilità di lavorare con più agenti.

Analizza sistemi di orchestrazione multi-agente e modalità simili agli Agent Teams di Claude Code, ai sistemi di subagent e alle architetture multi-agent collaborative.

Voglio poter:

Creare agenti con ruoli differenti.

Assegnare loro compiti specifici.

Avviare più agenti in parallelo.

Assegnare un coordinatore o orchestratore.

Delegare attività.

Condividere informazioni e risultati.

Mantenere contesti distinti quando opportuno.

Creare dipendenze tra attività.

Monitorare il lavoro di ogni agente.

Intervenire durante l'esecuzione.

Interrompere o riassegnare attività.

Consolidare i risultati finali.

Valuta ruoli come:

Planner.

Researcher.

Developer.

Code reviewer.

Tester.

Debugger.

Security auditor.

Documentation writer.

Coordinator.

Prevedi la possibilità di creare team personalizzati.

Non implementare un sistema nel quale ogni agente comunica liberamente senza controllo: progetta un sistema di orchestrazione che gestisca messaggi, permessi, priorità, risultati, costi e stato delle attività.

Analizza le strategie di comunicazione tra agenti e confronta i diversi modelli di collaborazione.

## 5.2 Auto Prompting e miglioramento iterativo

Voglio una modalità denominata provvisoriamente Auto Prompting.

Questa modalità deve permettere all'agente di ricevere un obiettivo anche poco dettagliato, elaborarlo e migliorare autonomamente il processo necessario per raggiungerlo.

Il flusso ideale:

L'utente descrive l'obiettivo.

L'agente analizza la richiesta.

Individua eventuali ambiguità.

Costruisce un piano.

Scompone il lavoro in attività.

Genera prompt interni specifici per ogni attività.

Delega alle skill, ai tool o agli agenti appropriati.

Esegue il lavoro.

Controlla i risultati.

Corregge gli errori.

Ripete il ciclo quando necessario.

Restituisce il risultato verificato.

Prevedi limiti configurabili per iterazioni, tempo, token e budget.

L'utente deve poter scegliere il livello di autonomia:

Manuale: ogni operazione importante richiede un intervento.

Assistito: l'agente propone e procede entro i permessi concessi.

Autonomo: l'agente completa le attività autorizzate senza richiedere conferma a ogni passaggio.

Le operazioni sensibili devono comunque rispettare le autorizzazioni e le policy di sicurezza.

## 5.3 Workflow

Progetta un sistema di workflow visuali e/o configurabili.

Deve consentire di:

Creare sequenze di attività.

Collegare più agenti e strumenti.

Definire condizioni.

Gestire ramificazioni.

Definire dipendenze.

Eseguire attività in parallelo.

Gestire errori e retry.

Salvare workflow riutilizzabili.

Avviare workflow manualmente.

Monitorare l'esecuzione.

Registrare input, output e risultati.

Valuta se implementare un editor visuale a nodi, una configurazione YAML/JSON o una combinazione dei due.

## 5.4 Plugin e strumenti

Implementa un'architettura modulare per estendere le capacità dell'agente.

L'utente deve poter aggiungere, attivare, disattivare, configurare e rimuovere plugin.

Prevedi:

Catalogo dei plugin.

Plugin locali.

Plugin remoti, se sicuri.

Configurazione dei permessi.

Gestione delle dipendenze.

Versionamento.

Compatibilità.

Log delle operazioni.

Possibilità di sviluppare plugin personalizzati.

Analizza standard e protocolli come MCP (Model Context Protocol), valutando attentamente compatibilità, sicurezza e utilità.

Non implementare un sistema chiuso: privilegia standard documentati e interfacce che rendano possibile l'integrazione futura con altri ecosistemi.

## 5.5 Claude Code Skills e Plugin

Voglio poter utilizzare, ove tecnicamente possibile, le skill e i plugin dell'ecosistema Claude Code.

Studia in particolare:

Struttura delle skill.

File di istruzioni e metadati.

Plugin.

Comandi personalizzati.

Hook.

Agenti specializzati.

Integrazione con strumenti esterni.

Convenzioni e formati di configurazione.

Analizza la documentazione ufficiale e gli esempi open source.

L'obiettivo è realizzare un livello di compatibilità che consenta di importare e utilizzare skill e plugin compatibili, evitando di obbligare l'utente a ricrearli da zero.

Prima di implementare l'importazione, verifica quali funzionalità siano realmente compatibili e quali richiedano un adattatore.

Non dichiarare compatibilità totale quando non è garantita.

Prevedi inoltre un formato nativo mYagent per skill e plugin, documentato e facilmente estensibile.

## 6. Provider AI e gestione delle API key

Questa sezione è fondamentale.

Voglio poter utilizzare provider differenti e configurare uno o più modelli per ciascun provider.

Analizza i principali provider e le relative API, tra cui:

OpenAI.

Anthropic.

Google Gemini.

DeepSeek.

Mistral.

Groq.

OpenRouter.

Ollama.

LM Studio.

Provider compatibili con API OpenAI.

Altri provider interessanti che emergeranno dalla ricerca.

Non limitarti a una lista statica: progetta un sistema che permetta di aggiungere nuovi provider attraverso adapter.

## 6.1 Gestione multipla delle API key

È indispensabile poter configurare più API key appartenenti allo stesso provider.

Per esempio, deve essere possibile configurare cinque API key OpenAI all'interno di un'unica configurazione logica OpenAI.

Non voglio dover creare cinque provider differenti o cinque endpoint distinti per poterle utilizzare.

La struttura deve permettere:

Un provider.

Più API key associate allo stesso provider.

Uno o più modelli disponibili.

Una configurazione centralizzata.

Un endpoint logico unico per quel provider.

Gestione indipendente delle caratteristiche di ogni chiave.

Prevedi strategie configurabili di selezione delle chiavi:

Round robin.

Failover automatico.

Selezione della chiave disponibile.

Gestione dei limiti di rate.

Gestione di errori e quote esaurite.

Retry controllati.

Disattivazione temporanea delle chiavi problematiche.

Priorità e preferenze per singola chiave.

Valuta anche la possibilità di distinguere chiavi primarie e secondarie.

Tieni conto che non tutti i provider offrono le stesse condizioni di utilizzo, limiti o funzionalità: il sistema deve gestire queste differenze senza dare per scontata l'equivalenza delle API key.

## 6.2 Sicurezza delle credenziali

Le chiavi API non devono mai essere memorizzate in chiaro nei log o nei file di configurazione.

Prevedi:

Cifratura delle credenziali a riposo.

Integrazione con il keyring del sistema quando disponibile.

Gestione sicura dei segreti.

Mascheramento delle chiavi nell'interfaccia.

Protezione dei dati durante le chiamate.

Possibilità di eliminare o sostituire le credenziali.

Nessuna trasmissione non autorizzata delle chiavi.

Nessuna esposizione di segreti ai plugin o agli agenti che non ne hanno necessità.

Valuta anche il funzionamento della gestione delle chiavi tra backend e client mobile, evitando di replicare inutilmente le credenziali sui dispositivi.

Tieni conto che le tecnologie native per la protezione dei segreti possono differire tra Fedora, Ubuntu, Debian, Windows e macOS: implementa un livello di astrazione che consenta di utilizzare i meccanismi di sicurezza appropriati per ogni sistema operativo.

## 7. Sistema di comandi rapidi

Inserisci una lista di comandi slash utilizzabili nell'interfaccia di conversazione.

Voglio un sistema simile a quello dei moderni strumenti agentici, con suggerimenti automatici mentre si digita /.

Analizza quali comandi siano più utili e implementa almeno una prima serie di comandi principali.

Esempi da valutare:

Comando

Funzione

/help

Mostra l'elenco dei comandi disponibili.

/new

Avvia una nuova conversazione.

/clear

Pulisce il contesto della conversazione corrente.

/model

Seleziona il modello AI.

/provider

Seleziona il provider.

/plan

Richiede o mostra un piano di lavoro.

/run

Avvia un'attività o un workflow.

/stop

Interrompe l'attività corrente.

/resume

Riprende un'attività sospesa.

/status

Mostra lo stato dell'agente.

/agents

Mostra gli agenti disponibili.

/team

Gestisce i team di agenti.

/plugins

Gestisce i plugin.

/skills

Mostra e gestisce le skill.

/tools

Mostra gli strumenti disponibili.

/memory

Gestisce la memoria dell'agente.

/compact

Compatta il contesto della conversazione.

/cost

Mostra il consumo e i costi stimati.

/logs

Visualizza i log pertinenti.

/export

Esporta una conversazione o un risultato.

/settings

Apre le impostazioni.

Questi sono esempi iniziali, non un elenco definitivo.

Valuta altri comandi utili per lo sviluppo software, la ricerca, l'automazione, la gestione dei progetti e l'orchestrazione multi-agente.

I comandi devono avere una documentazione e una gestione centralizzata, così da poter essere estesi dai plugin.

## 8. La cartella apicluster

All'interno del progetto è presente una cartella chiamata apicluster.

Devi esaminarla con attenzione prima di progettare il sistema dei provider.

Potrebbe contenere soluzioni, codice, configurazioni o indicazioni utili per la gestione delle API key e delle richieste ai provider.

Non limitarti a leggerne il nome: analizza file, struttura, dipendenze e implementazione.

Individua:

Quali problemi risolve.

Come gestisce le API key.

Come organizza i provider.

Come gestisce gli endpoint.

Come gestisce errori e limiti.

Quali parti possono essere riutilizzate.

Quali parti devono essere riprogettate.

Eventuali problemi di sicurezza o manutenzione.

Non copiare codice senza comprenderlo. Valuta prima la compatibilità architetturale e le licenze.

Se trovi soluzioni valide, integrale in modo coerente con mYagent e documenta le decisioni.

## 9. Sicurezza e controllo dell'autonomia

La sicurezza non deve essere aggiunta alla fine, ma deve essere un requisito strutturale.

Un agente autonomo può accedere a strumenti, file, processi e servizi: devi quindi progettare un sistema di permessi granulare.

Prevedi almeno:

Autenticazione degli utenti e dei dispositivi.

Gestione delle sessioni.

Autorizzazioni per singolo strumento.

Permessi per progetto.

Isolamento dei processi quando necessario.

Protezione contro prompt injection.

Controlli sugli input provenienti da fonti esterne.

Validazione degli output dei tool.

Protezione da accessi non autorizzati al filesystem.

Limitazioni per l'esecuzione dei comandi.

Conferme prima di operazioni distruttive o sensibili.

Audit log.

Gestione delle richieste di approvazione.

Prevedi un sistema in cui l'utente possa autorizzare operazioni specifiche o configurare livelli di fiducia.

L'agente deve sapere quali azioni può svolgere autonomamente e quali richiedono un'approvazione.

Non fidarti automaticamente dei contenuti forniti da plugin, pagine web, file o altri agenti.

## 10. Funzionalità aggiuntive da valutare

Durante la ricerca, individua ulteriori funzionalità che possano rendere mYagent competitivo e realmente utile.

Prendi in considerazione, tra le altre:

Ricerca web e ricerca approfondita.

Analisi di documenti.

Supporto multimodale.

Visione artificiale.

Elaborazione di immagini.

Gestione di repository Git.

Assistenza allo sviluppo software.

Terminale integrato.

Editor di file.

Browser automation.

Esecuzione di codice in ambienti isolati.

RAG e knowledge base.

Memoria per progetto.

Pianificazione di attività.

Automazioni programmate.

API pubbliche per integrazioni esterne.

Webhook.

Gestione delle notifiche.

Esportazione e importazione delle conversazioni.

Template di prompt.

Libreria di workflow.

Marketplace o catalogo di plugin e skill.

Profili e ruoli degli agenti.

Monitoraggio di costi e consumi.

Versionamento delle configurazioni.

Backup e ripristino.

Cerca anche idee meno scontate che possano differenziare il progetto.

Per ogni funzionalità proposta, specifica:

A cosa serve.

Quale problema risolve.

Quali tecnologie richiede.

Quanto è complessa da realizzare.

Quali dipendenze introduce.

Quanto è importante per la prima versione.

Se è più adatta a una fase successiva.

Non riempire il programma di funzioni inutili solo per renderlo apparentemente più completo.

## 11. Architettura software

Dopo la ricerca, definisci un'architettura modulare e scalabile.

Studia la separazione tra:

Desktop client.

Mobile client.

Backend principale.

Agent runtime.

Provider manager.

Model adapter.

Tool manager.

Plugin manager.

Skill manager.

Workflow engine.

Multi-agent orchestrator.

Memory manager.

Database.

Authentication manager.

Configuration manager.

Logging e monitoring.

Valuta come separare i componenti in modo che siano facilmente testabili, sostituibili e aggiornabili.

Il backend dovrebbe esporre API documentate, adatte sia al client desktop sia a quello Android.

Definisci:

Contratti delle API.

Modelli dei dati.

Sistema di autenticazione.

Gestione degli eventi.

Comunicazione in tempo reale.

Gestione delle attività asincrone.

Persistenza.

Versionamento delle API.

Strategie di aggiornamento.

Confronta le possibili tecnologie per backend, frontend, database, runtime agentico e comunicazione tra componenti.

Non scegliere uno stack tecnologico prima di averne valutato i pro e i contro.

## 11.1 Architettura multipiattaforma

Questa sezione è un requisito strategico.

Prepara l'architettura affinché Fedora sia soltanto la prima implementazione desktop e non una dipendenza strutturale del prodotto.

Valuta e definisci:

Separazione tra core condiviso e integrazioni specifiche per sistema operativo.

Compatibilità delle librerie utilizzate con Fedora, Ubuntu, Debian, Windows e macOS.

Gestione dei processi e dei servizi.

Accesso al filesystem.

Gestione dei percorsi e delle directory applicative.

Gestione delle credenziali.

Notifiche native.

Avvio automatico.

Aggiornamenti.

Packaging.

Firma dei pacchetti e degli eseguibili, dove necessaria.

Compatibilità con le diverse architetture hardware, ove ragionevole.

Pipeline di build e test specifiche per ogni sistema operativo.

Non sviluppare subito tutte le versioni: non voglio disperdere le risorse della prima fase.

Voglio però che ogni scelta architetturale tenga conto delle future piattaforme.

Prepara una matrice di compatibilità che indichi quali componenti sono condivisi, quali devono essere adattati e quali richiedono implementazioni specifiche.

Prevedi inoltre una strategia di CI/CD che consenta, una volta raggiunta la fase appropriata, di compilare, testare e pubblicare gli installer per tutte le piattaforme.

Presta particolare attenzione alla possibilità di far evolvere mYagent in futuro verso più utenti e più server, pur mantenendo inizialmente una configurazione semplice con un solo computer principale.

## 12. Open source e licenza

mYagent deve essere un progetto realmente open source.

Non basta rendere pubblico il codice: anche il processo di sviluppo e le dipendenze devono essere coerenti con questa scelta.

Prevedi:

Repository Git organizzato.

README completo.

Documentazione tecnica.

Guida all'installazione.

Guida alla configurazione.

Istruzioni per gli sviluppatori.

Contributi esterni.

Issue e segnalazioni.

Test automatici.

CI/CD.

Versionamento.

Release.

Changelog.

Licenza open source.

Verifica delle licenze delle dipendenze.

SBOM o inventario delle componenti software.

Confronta licenze come Apache 2.0, MIT e AGPLv3, considerando obiettivi del progetto, distribuzione, utilizzo commerciale e modifiche ai servizi di rete.

Verifica anche che le dipendenze utilizzate siano compatibili con la distribuzione multipiattaforma del prodotto.

Proponi la licenza più coerente e motiva la scelta.

Non integrare dipendenze senza verificare eventuali limitazioni di utilizzo o redistribuzione.

## 13. Metodologia di lavoro e utilizzo di subagent

Il progetto è ampio: voglio sfruttare in modo efficace tutte le capacità dell'ambiente di sviluppo agentico disponibile.

Utilizza subagent, workflow paralleli e task specializzati quando supportati dall'ambiente.

Non limitarti a un unico flusso di lavoro sequenziale se puoi suddividere attività indipendenti.

Organizza il lavoro, per esempio, nei seguenti stream:

Ricerca e analisi del panorama AI.

Architettura e progettazione del backend.

Analisi di provider, API e gestione delle chiavi.

Ricerca sui sistemi multi-agent e workflow.

Analisi di plugin, skill e MCP.

UI/UX desktop multipiattaforma.

UI/UX Android.

Analisi della compatibilità Windows e macOS.

Analisi della compatibilità Ubuntu e Debian.

Sicurezza.

Testing e qualità.

Documentazione e packaging open source.

Ogni subagent deve avere:

Obiettivo chiaro.

Contesto necessario.

Attività assegnate.

Risultati attesi.

Criteri di completamento.

Prevedi un agente coordinatore che mantenga una visione complessiva del progetto, individui conflitti tra le proposte e consolidi le decisioni.

Non generare subagent in maniera indiscriminata: crea tutti quelli realmente utili, evitando duplicazioni, conflitti sui file e spreco di contesto.

Utilizza workflow paralleli per le ricerche e le attività indipendenti. Le modifiche alle componenti condivise devono invece essere coordinate.

Mantieni una documentazione aggiornata delle decisioni architetturali.

## 14. Piano di sviluppo e implementazione

Non tentare di sviluppare l'intero progetto in un'unica operazione.

Procedi per fasi, consegnando componenti realmente funzionanti.

## Fase 1 — Discovery e ricerca

Analizza il repository.

Analizza la cartella apicluster.

Studia i progetti concorrenti.

Consulta la documentazione ufficiale.

Analizza tecnologie e framework.

Individua le funzionalità essenziali.

Individua le funzionalità distintive.

Valuta la compatibilità multipiattaforma.

Prepara il documento dei requisiti.

Deliverable: ricerca documentata, analisi comparativa e specifica funzionale.

## Fase 2 — Architettura

Definisci l'architettura generale.

Scegli lo stack tecnologico.

Definisci moduli e responsabilità.

Progetta il database.

Definisci le API.

Progetta il sistema di provider.

Progetta il runtime degli agenti.

Definisci il sistema di sicurezza.

Progetta l'astrazione multipiattaforma.

Prepara una roadmap tecnica.

Deliverable: architettura documentata, diagrammi, decisioni tecniche e piano di implementazione.

## Fase 3 — Design UI/UX

Definisci il design system.

Realizza il logo provvisorio.

Progetta la dashboard desktop.

Progetta l'interfaccia conversazionale.

Progetta la gestione dei provider.

Progetta i pannelli di controllo.

Progetta la versione Android.

Definisci gli adattamenti previsti per i futuri desktop.

Deliverable: prime schermate funzionanti e screenshot per la revisione.

## Fase 4 — MVP desktop e backend

Realizza una prima versione funzionante per Fedora che comprenda:

Applicazione desktop installabile.

Backend persistente.

Collegamento al server.

Gestione dei provider.

Gestione multipla delle API key.

Selezione dei modelli.

Chat funzionante.

Storico delle conversazioni.

Gestione delle configurazioni.

Sistema di log.

Sicurezza di base completa.

Architettura pronta per le future piattaforme desktop.

Deliverable: applicazione Fedora installabile e utilizzabile.

## Fase 5 — Runtime agentico

Integra:

Pianificazione.

Esecuzione di tool.

Memoria.

Gestione delle attività.

Retry e recupero dagli errori.

Modalità Auto Prompting.

Controllo dell'autonomia.

Interruzione e ripresa.

Deliverable: agente funzionante, capace di completare task reali.

## Fase 6 — Plugin, skills e workflow

Integra:

Plugin manager.

Skill manager.

Compatibilità con formati esterni.

Supporto MCP.

Sistema di comandi.

Workflow engine.

Importazione ed esportazione delle configurazioni.

Deliverable: ambiente estensibile.

## Fase 7 — Multi-agent

Integra:

Creazione e gestione degli agenti.

Subagent.

Team.

Coordinatore.

Esecuzione parallela.

Comunicazione.

Gestione dei risultati.

Monitoraggio.

Controllo dei costi.

Deliverable: sistema multi-agent utilizzabile.

## Fase 8 — Applicazione Android

Realizza l'applicazione Android e la distribuzione APK.

Integra il collegamento al backend, l'autenticazione, la chat, le notifiche e le principali funzionalità mobili.

Deliverable: APK installabile e utilizzabile collegato al server Fedora.

## Fase 9 — Porting desktop multipiattaforma

Dopo aver stabilizzato l'architettura e la prima versione Fedora, pianifica e sviluppa le versioni desktop per:

Ubuntu.

Debian.

Windows.

macOS.

L'ordine effettivo potrà essere modificato in base alla complessità tecnica e alla domanda degli utenti.

Per ogni piattaforma:

Adatta l'integrazione con il sistema operativo.

Realizza il packaging specifico.

Verifica gli aggiornamenti.

Implementa le notifiche native.

Verifica la gestione dei servizi.

Controlla la protezione delle credenziali.

Esegui test automatici e manuali.

Prepara le istruzioni di installazione.

Verifica che le funzionalità principali siano equivalenti a quelle della versione Fedora.

Deliverable: pacchetti desktop installabili e versioni ufficialmente supportate per ogni sistema operativo.

## Fase 10 — Stabilizzazione e release

Test funzionali.

Test di sicurezza.

Test delle API.

Test multi-agent.

Test di connettività remota.

Test di compatibilità multipiattaforma.

Verifica delle prestazioni.

Ottimizzazione.

Documentazione.

Packaging.

Release open source.

Deliverable: release stabile e documentata.

## 15. Standard di qualità

Non voglio un prototipo assemblato velocemente e pieno di compromessi.

Segui questi principi:

Codice pulito e modulare.

Architettura comprensibile.

Tipizzazione dove supportata.

Gestione centralizzata degli errori.

Nessun segreto hardcoded.

Nessun endpoint duplicato inutilmente.

Nessuna funzionalità fittizia presentata come completata.

Nessun pulsante puramente decorativo.

Nessuna schermata scollegata dal backend senza indicarlo chiaramente.

Test automatici per le funzionalità principali.

Documentazione aggiornata.

Dipendenze motivate.

Attenzione alle prestazioni.

Attenzione alla sicurezza.

Compatibilità futura.

Quando una funzionalità non è ancora implementata, deve essere dichiarata chiaramente come pianificata o sperimentale.

Non simulare risultati, connessioni o operazioni che non sono realmente avvenute.

Una scelta tecnica è da considerare valida soltanto se non compromette inutilmente la possibilità di distribuire mYagent su tutti i sistemi operativi previsti.

## 16. Modalità operative durante lo sviluppo

Voglio un approccio proattivo.

Non fermarti continuamente per chiedere il permesso di svolgere attività tecniche ordinarie già autorizzate da questa richiesta.

Prendi decisioni tecniche motivate, documentale e prosegui autonomamente quando il rischio è contenuto.

Chiedi un mio intervento soltanto quando:

Serve una decisione che cambia significativamente l'architettura.

È necessaria una credenziale o un'autorizzazione non disponibile.

L'operazione comporta rischi importanti per dati o sistema.

Esistono alternative sostanzialmente differenti che richiedono una scelta.

È arrivato il momento di revisionare una parte dell'interfaccia.

Mantieni aggiornato lo stato dei lavori con:

Fase corrente.

Attività completate.

Attività in corso.

Problemi incontrati.

Decisioni prese.

Prossimi obiettivi.

Non dichiarare completato qualcosa soltanto perché il codice è stato scritto: verifica che funzioni.

## 17. Primo incarico: inizia da qui

Per il momento non partire direttamente con lo sviluppo completo.

Voglio che tu inizi eseguendo queste attività:

1. Ispezione del progetto

Esamina la struttura del repository, identifica il contenuto della cartella apicluster, verifica linguaggi, dipendenze, codice già presente, configurazioni e possibili vincoli.

Non modificare o sovrascrivere codice esistente senza averne prima compreso la funzione.

2. Ricerca approfondita

Studia lo stato attuale degli agenti AI, le architetture più interessanti, gli strumenti disponibili, i sistemi multi-agent, i workflow, i plugin, le skill e le migliori soluzioni per realizzare il progetto.

Utilizza fonti aggiornate e documentazione ufficiale quando disponibile.

3. Analisi competitiva

Confronta mYagent con le soluzioni esistenti e individua le opportunità per renderlo realmente diverso.

Non voglio soltanto riprodurre le funzionalità di Claude Code, Codex o altri strumenti: voglio combinare le migliori idee in un ambiente autonomo, multipiattaforma e aperto.

4. Specifica progettuale

Prepara una documentazione approfondita contenente:

Visione del prodotto.

Requisiti funzionali.

Requisiti non funzionali.

Funzionalità indispensabili.

Funzionalità avanzate.

Architettura proposta.

Stack tecnologico consigliato.

Confronto delle alternative.

Modello di gestione dei provider.

Modello di orchestrazione degli agenti.

Sicurezza.

Design system.

Strategia multipiattaforma.

Roadmap.

Rischi e criticità.

Stima relativa della complessità delle varie fasi.

5. Prima proposta grafica

Dopo la definizione preliminare dell'architettura, crea una prima versione della dashboard desktop in tema viola e scuro.

Mostrami uno screenshot reale per poter valutare e correggere la direzione grafica.

6. Preparazione dello sviluppo

Prepara la struttura iniziale del progetto, documenta le decisioni e definisci i primi task implementativi.

Non costruire tutto in modo monolitico: ogni parte deve poter essere sviluppata, verificata e migliorata indipendentemente.

## 18. Obiettivo finale

Voglio realizzare mYagent, una piattaforma AI open source che unisca in un unico ambiente:

Potenza di un agente AI autonomo.

Flessibilità di un sistema multi-agent.

Estensibilità tramite plugin e skill.

Automazione mediante workflow.

Supporto per numerosi provider e modelli.

Gestione intelligente di più API key.

Applicazione desktop Linux Fedora.

Applicazione desktop Windows.

Applicazione desktop macOS.

Applicazione desktop Ubuntu.

Applicazione desktop Debian.

Applicazione Android.

Accesso remoto sicuro.

Interfaccia professionale e riconoscibile.

Architettura scalabile e aperta.

La compatibilità multipiattaforma deve essere una caratteristica progettata alla radice, non una modifica da affrontare quando il progetto sarà già completato.

Il risultato deve essere un vero prodotto software, non una demo, non una semplice chat e non una raccolta di funzionalità scollegate.

Punta alla qualità architetturale, alla solidità tecnica, all'esperienza utente e alla possibilità di evoluzione del progetto.

Inizia dalla ricerca, dall'ispezione del repository e dall'analisi progettuale. Poi passa alla realizzazione concreta, mostrando progressivamente ciò che sviluppi e verificando ogni componente prima di procedere.

---

## Aggiornamento direzione UI — 2026-12-23 (istruzioni dell'utente)

Parole dell'utente (2026-12-23 19:39 CET), registrate su sua richiesta
(«committa tutto quello che t ho detto nel prompt file»):

> «devi copiare spudoratamente hermes e deepseek, utilizza una grafica che
> si ispiri all'8 bit per e arealfruit agero, revisiona completamente i
> colori voglio che prendi una direzione totalmente diversa da prima
> utilizza colori chiari come bianco azzurro verde, la parola chiave d
> tutto è l'estetica Frutiger Aero Aesthetic fai una ricerca approfondita
> su questa componente e poi implementa anche il liquid glass di apple su
> cui devi svolgere una ricerca artistica»

Contesto: l'utente ha bocciato i redesign scuri precedenti (round 1 viola,
round 2 atelier notturno, poi scelta terminale subito superata da questa
direzione) e ha allegato 5 immagini di riferimento Frutiger Aero (bolle,
acqua, pesci tropicali, delfini, cielo azzurro, prato verde, vetro lucido,
icone glossy anni 2000, cromature).

Interpretazione operativa vincolante:

1. **Pattern Hermes/DeepSeek**: replicare fedelmente pattern di layout,
   gerarchia e interazioni di quei prodotti agent, riscrivendoli da zero e
   adattandoli a mYagent. Non si copiano codice, asset, loghi, nomi o testi
   proprietari.
2. **Frutiger Aero** come parola chiave estetica: natura + tecnologia,
   acqua e bolle, cielo azzurro, verde prato, superfici glossy e
   traslucide, luce solare, ottimismo anni 2004–2013. Ricerca approfondita
   documentata nel repo prima dell'implementazione.
3. **Apple Liquid Glass**: superfici in vetro liquido (traslucenza,
   rifrazione simulata, riflessi speculari, bordi luminosi, profondità),
   con ricerca artistica documentata e fallback solidi.
4. **Colori chiari**: bianco, azzurro, verde. Direzione totalmente diversa
   dai round scuri precedenti.
5. **Accento 8-bit**: dettagli pixel (marchio, micro-pattern, indicatori)
   integrati con gusto, senza sacrificare leggibilità.
6. Vincoli invariati: niente controlli finti o dati inventati fuori dalla
   modalità esempio marcata, default «Non collegato», target ≥40px, testo
   ≥12px, italiano, verbo «Invia», contrasto AA verificato sul chiaro,
   focus visibile, forced-colors, reduced-motion, preferenze Aspetto
   funzionanti, nessun budget per provider a pagamento.

Precisazione dell'utente (2026-12-23 19:40 CET): «È NECESSARIO CHE
INTRODUCI QUESTA GRAFICA». Bolle, acqua, pesci e motivi Frutiger Aero
vanno introdotti davvero come grafica decorativa evidente nell'interfaccia
(Home e Chat: sfondo ambientale, composer, sidebar, stati vuoti), non solo
come ispirazione per colori e vetro. Motivi originali disegnati da zero in
SVG/CSS (bolle traslucide, onde, pesci tropicali stilizzati, foglie, luce
solare, riflessi): niente asset copiati dalle immagini di riferimento o da
terzi, niente loghi. Decorazioni `aria-hidden`, leggibilità e contrasto AA
preservati, animazioni disattivate con movimento ridotto, fallback pulito
in forced-colors.
