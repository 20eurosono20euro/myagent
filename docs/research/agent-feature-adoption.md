# Pattern dai competitor da adottare in mYagent

> **Data:** 20 dicembre 2026 · **Fonti:** documentazione ufficiale consultata il 20 dicembre 2026 (URL in fondo). **Perimetro:** funzionalità di harness agentici desunte da Cline, Claude Code, OpenCode, Aider e Codex. **Vincolo:** si adottano **pattern di prodotto**, non codice; nessun codice proprietario è stato copiato. Il confronto ampio è in [`competitive-landscape.md`](competitive-landscape.md).

## 1. Perché questo documento

La ricerca competitiva descrive il mercato; qui si concentra su ciò che conviene **copiare presto** in mYagent, con il limite dichiarato da ciascun progetto. I candidati sono stati scelti perché aumentano sicurezza, controllo e qualità del lavoro agentico senza snaturare il backend locale e multi-client.

## 2. Plan & Act: pianificare prima di eseguire

**Cosa fanno gli altri**

- **Cline — Plan & Act**: in Plan mode legge il codice, cerca e discute, ma non modifica file né esegue comandi; Act esegue il piano mantenendo il contesto della sessione. I due modi sono separati e il modello può essere diverso.
- **Aider — chat modes**: `/ask` discute senza modificare, `/code` modifica, `/architect` usa un modello architetto e un editor; i modi sono invocabili per singolo messaggio o in modo persistente. L'architect mode consuma due chiamate LLM.
- **OpenCode — agenti**: gli agenti built-in `plan` e `build` sono primari; `plan` esplora e pianifica senza modificare i file di progetto; i sotto-agenti hanno permessi propri e un limite di `steps`.

**Adozione in mYagent**

- `plan_review` come **gate esplicito** nel runtime: Auto Prompting genera il piano, il run si ferma in `paused`/`plan_review` prima di ogni task o tool; l'utente può modificare il piano e deve approvarlo con la versione corrente. I tool R2+ restano soggetti alle proprie approvazioni.
- Il piano è già strutturato e versionato in Auto Prompting v2; il gate riusa quel modello senza crearne un secondo.
- **Prima fetta**: niente esplorazione read-only durante la generazione del piano; `plan_review` ferma il piano già prodotto. **Prossimo passo**: una sotto-fase read-only con soli tool R0 per piano informati sul repository, come nella Plan mode di Cline/OpenCode. Non dichiarare “Plan mode completa” finché manca questa parte.
- Non si copia il cambio automatico di modello per Plan/Act né l'architect a due modelli: sono utili, ma non prima che piano, budget e approvazioni siano affidabili.

## 3. Checkpoint e rewind del workspace

**Cosa fanno gli altri**

- **Claude Code**: checkpoint automatici delle modifiche fatte dai tool di editing; `/rewind` permette di ripristinare codice e conversazione, solo conversazione o solo codice, e di riassumere. Limiti dichiarati: i comandi Bash non sono tracciati come strumento separato, le modifiche di sotto-agenti in background possono sfuggire, cambi esterni possono essere sovrascritti, non è un sostituto di Git; conserva gli ultimi 100 checkpoint e ha una retention di circa 30 giorni.
- **Cline**: repository Git **ombra** separato dalla storia del progetto; snapshot dopo ogni tool (file e comandi); confronto e ripristino; cattura anche file non tracciati; può essere pesante su repository grandi.
- **OpenCode**: snapshot prima e dopo ogni step del modello, in un database Git interno; undo/redo con staging; richiede un Git worktree, copre la directory attiva e file tracciati/non ignorati fino a 2 MiB; effetti di shell, DB, rete e Git non vengono annullati; i dati sono sensibili e non è un backup.

**Adozione in mYagent**

- Distinguere il **checkpoint di run** (già esistente: resume, approvazioni, eventi) dal **checkpoint del workspace** (nuovo: snapshot dei file per il rewind). Non sono lo stesso oggetto.
- Shadow store locale, mai commit nel Git dell'utente; snapshot prima/dopo i tool che modificano file; niente pretesa di annullare shell, rete, processi, database o effetti Git.
- Ripristino **esplicito** con anteprima dei file coinvolti, avviso su modifiche esterne, audit e conferma; l'utente può scegliere codice, conversazione o entrambi.
- Retention configurabile, limite di dimensione, file ignorati/oversize esclusi, directory sensibile (0600/0700), pulizia alla cancellazione del run/sessione. Nessuna promessa di backup o di sicurezza contro un repository ostile.
- Questa fetta è stata implementata **dopo Plan Review**; resta CKPT-04 (rewind della conversazione) e l'anteprima UI collegata al backend.

## 4. Subagenti con contesto isolato

**Cosa fanno gli altri**

- **OpenCode**: i subagenti girano in sessioni figlie con contesto fresco, permessi e modello propri, in background; il parent riceve un report quando il figlio è inattivo e dopo ogni giro successivo. I permessi del parent decidono quali subagenti può lanciare; il figlio usa i propri. I `steps` limitano il numero di passi.
- **Codex**: i subagenti sono abilitati di default; il main pianifica, lancia in parallelo, attende e consolida; i thread sono ispezionabili; gli agenti personalizzati possono avere modello e reasoning effort; non risulta un team persistente con task board.

**Adozione in mYagent**

- Un subagente è un **run figlio** con `parent_run_id`, contesto separato, permessi **sottoinsieme** del padre, budget proprio e un riassunto finale; niente contesto condiviso implicito.
- Limiti espliciti su numero, profondità, concorrenza e costo; le approvazioni del figlio restano visibili al parent/utente; il figlio non eredita i permessi di auto-approvazione del padre.
- I subagenti precedono i team persistenti: il team aggiunge task board, mailbox e ownership; non serve per la prima delega.
- Il lavoro multi-agente completo resta Fase 7 (TEAM-01..10). Un “team” senza budget, mailbox e ownership non va spacciato per team.

## 5. Altri pattern utili, ma dopo

| Pattern | Fonte | Decisione |
|---|---|---|
| Permessi per-agente con regole `allow/ask/deny` e wildcard | OpenCode | Utile; il policy engine mYagent ha già classi R0–R6 e autonomia. Aggiungere regole per-tool/per-comando con scadenza, non un DSL libero |
| Limite di `steps` per agente | OpenCode | Già coperto da `max_iterations`/`max_loop_rounds`; esporre come campo del profilo agente |
| Slash commands e comandi personalizzati | Claude Code/OpenCode | Già CHAT-07; il registro centralizzato `GET /commands` è il passo successivo |
| Hooks di lifecycle | Claude Code/Codex/Cline | Non nell'MVP; se introdotti, fuori sandbox solo con consenso, audit e permessi espliciti |
| Team con task board/mailbox | Cline/Claude Code | Fase 7; il modello dei subagenti è il prerequisito |
| Snapshot/undo con stage e redo | OpenCode/Claude Code | Interessante dopo il primo rewind; non indispensabile per la prima fetta |
| Streaming token-per-token | Tutti gli harness | Già Must CHAT-02; il backend oggi emette il testo finale in `message.delta`, quindi è un gap aperto da chiudere presto |
| Compaction / summarize from here | Claude Code/OpenCode | Già CHAT-08; da collegare al checkpoint/rewind |

## 6. Cosa non copiare

- **Hooks e MCP locali fuori sandbox** senza consenso: sono un vettore di supply chain.
- **Auto-approvazione per default** o team illimitati: costo e conflitti non gestibili.
- **Snapshot come backup o transazione**: non annullano shell, servizi, DB, rete né modifiche esterne.
- **Formati proprietari di plugin/hook** come formato nativo: si importa il sottoinsieme standard con matrice di compatibilità.
- **Promesse di "Plan mode"** senza esplorazione read-only o di "rewind" senza limiti dichiarati.
- **Codice o testi** copiati dai progetti con licenza proprietaria o non compatibile. Cline è Apache-2.0, OpenCode MIT, Aider Apache-2.0, Codex CLI Apache-2.0; Claude Code è proprietario. Anche dove il codice è aperto, qui si riusano solo idee e interfacce.

## 7. Ordine di adozione (stato al 2026-12-20)

1. **Plan Review** — implementato: `plan_review`, pausa `plan_review`, `PATCH /runs/{id}/plan`, `POST /runs/{id}/plan/approve`. Manca l'esplorazione read-only.
2. **Workspace checkpoint + rewind** — implementato: shadow store content-addressed, conflitto, ripristino esplicito, limiti; resta CKPT-04 (conversazione) e la UI reale.
3. **Subagenti read-only v1** — implementati: run figlio sincrono, R0, profondità 1, budget aggregato, report; restano background/parallelo, R2+ con approvazioni e override modello.
4. **Streaming token-per-token** — implementato v1: delta SSE reali per chat e agent da conversazione senza auto-prompt; restano tool-call delta, auto-prompt e streaming vero per Anthropic/Gemini/OpenAI Responses.
5. **Comandi personalizzati, hooks, team** — nelle fasi previste (Fase 6–7), con i vincoli di sicurezza già documentati.

## 8. Fonti (consultate 2026-12-20)

- Cline, [Plan & Act Mode](https://docs.cline.bot/core-workflows/plan-and-act).
- Cline, [Checkpoints](https://docs.cline.bot/core-workflows/checkpoints).
- Claude Code, [Checkpointing](https://code.claude.com/docs/en/checkpointing) (versione Markdown: `checkpointing.md`).
- OpenCode, [Agents](https://opencode.ai/docs/agents/).
- OpenCode, [Snapshots](https://opencode.ai/docs/snapshots/).
- Aider, [Chat modes](https://aider.chat/docs/usage/modes.html).
- OpenAI Codex, [Subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents) (sintesi dalla ricerca competitiva; contenuto della pagina non interamente leggibile in questa consultazione).
- Contesto ampio e altre fonti: [`competitive-landscape.md`](competitive-landscape.md).
