# Panorama competitivo degli agenti AI per mYagent

> **Data di riferimento:** 2026-12-20. **Consultazione fonti:** 2026-12-20 (tutte le URL in questo file sono state aperte in questa data).
> **Perimetro:** 18 progetti: 12 richiesti (Claude Code, OpenAI Codex, OpenHands, LangGraph, AutoGen, CrewAI, n8n, Dify, Flowise, Continue, Aider, Open Interpreter) e 6 emersi dalla ricerca (Goose, Cline, OpenCode, Microsoft Agent Framework, LiteLLM, Temporal).
> **Metodo:** solo documentazione, specifiche e repository ufficiali; le versioni sono l'ultima release osservata su GitHub/PyPI il 2026-12-20. "Non verificato" indica un dato non confermabile dalle fonti consultate; "sperimentale/preview" indica uno stato dichiarato dal progetto, non una valutazione. Non ho eseguito benchmark né test di sicurezza; nessuna consulenza legale. `apicluster/` non è stata letta né modificata; nessun segreto è stato letto o riportato.
> **Documenti collegati:** [tecnologie e piattaforme](./technology-and-platforms.md), [provider e credenziali](./providers-and-credentials.md), [estendibilità e protocolli](./extensibility-and-protocols.md). Questo file copre il confronto competitivo, i gap e le implicazioni di prodotto; non ripete il dettaglio di stack, provider o standard.

## 0. Esito in breve

1. **Il mercato è diviso in cinque famiglie**: harness di coding (Claude Code, Codex, Cline, OpenCode, Continue, Aider, Open Interpreter), piattaforme self-hosted (OpenHands, Goose), framework di orchestrazione (LangGraph, CrewAI, AutoGen/MAF), piattaforme visuali/workflow (n8n, Dify, Flowise), infrastruttura (LiteLLM, Temporal). mYagent attraversa tutte e cinque: è un rischio di dispersione e, insieme, la sua nicchia.
2. **Convergenza forte su quattro standard**: MCP per tool e dati, Agent Skills (`SKILL.md`) per le istruzioni riusabili, `AGENTS.md` per il contesto di progetto, ACP per il confine client↔agente. I plugin restano invece il punto più proprietario e meno portabile (Claude Code, Codex/ChatGPT, SDK Cline, plugin OpenCode).
3. **Nessuno dei 18 profili copre la combinazione dichiarata da mYagent**: backend locale persistente + client desktop nativo (Fedora) + client Android nativo + accesso remoto sicuro + multi-provider/multi-key + multi-agent controllato + workflow + import di skill/plugin. OpenHands e Cline sono i riferimenti architetturali più vicini; Goose e OpenCode i più vicini sul piano dell'agente locale; Dify e n8n su workflow e multi-key; LiteLLM e Temporal sulle rispettive primitive.
4. **Il multi-provider è quasi ovunque; il multi-key nativo quasi mai.** Claude Code è lock-in Anthropic; Codex è OpenAI-centrico (con provider custom e OSS); gli altri usano cataloghi o LiteLLM. Dify consente più credenziali per provider; strategie di rotazione/failover native non sono verificate come in LiteLLM. Il pool di chiavi è una funzione di disponibilità, isolamento, rotazione e budget, non un moltiplicatore di quota (cfr. [provider e credenziali](./providers-and-credentials.md)).
5. **Il multi-agent è maturo come "subagenti", immaturo come "team".** Subagenti con contesto isolato sono disponibili in Claude Code, Codex, Goose, Cline, OpenCode, Open Interpreter e OpenHands SDK (TaskToolSet); team persistenti con task board esistono in Cline (CLI/SDK/Kanban), sono sperimentali in Claude Code e OpenHands Projects, e non sono documentati in Codex/OpenCode/Goose. I costi e i conflitti di file sono il limite dichiarato da Claude Code stesso.
6. **Il workflow visuale da solo non basta**: Flowise è stata archiviata il 13 agosto 2026 e chiusa il 31 agosto 2026; i fondatori citano la difficoltà del low-code rigido davanti alla complessità e la migrazione verso i coding agent. n8n e Dify restano forti, ma su stack pesanti e licenze non OSI. Per mYagent il workflow deve essere un motore eseguibile e durevole, non solo una canvas.
7. **La manutenzione è un rischio competitivo reale**: AutoGen è archiviato e sostituito da Microsoft Agent Framework; Continue è read-only con release finale 2.0.0; Flowise è EOL; Aider ha rallentato (ultima release PyPI febbraio 2026, ultimo push maggio 2026). Evitare lock-in su framework e formati proprietari è una scelta di sopravvivenza, non un'astrazione teorica.
8. **MVP consigliato**: un solo agente, server-first, con sessione autorevole lato backend, pool multi-key con quota group e failover pre-stream, sandbox/approvazioni, log e costi, import di Agent Skills, `AGENTS.md` e client MCP. Multi-agent e workflow visuale sono fasi successive; l'Android è un client thin con approvazioni e notifiche, non un desktop compresso.

## 1. Criteri di lettura e di confronto

- **Disponibile**: documentato come funzione corrente nella documentazione ufficiale. **Sperimentale/preview**: etichettato come tale dal progetto (es. Agent Teams, Projects, Agents n8n). **Roadmap**: non inclusa se non verificata; non riporto promesse di rilascio.
- **Multi-agent**: distingo (a) subagenti delegati e sincroni, (b) team con task condivisi e messaging, (c) orchestrazione a grafo/flow che invoca più agenti. Sono cose diverse e hanno costi diversi.
- **Workflow**: distingo canvas visuale, workflow come codice/YAML, automazioni trigger/webhook/schedule e durabilità (checkpoint, ripresa, HITL). "Workflow" senza durabilità non è equivalente a Temporal o LangGraph.
- **Licenza**: verificata sul file `LICENSE` o metadati del repository ufficiale; per i progetti con licenze ibride indico la parte riutilizzabile e i vincoli. Non è un parere legale.
- **Maturità**: "stabile" significa release correnti e uso documentato; non implica assenza di bug o sicurezza. "EOL" significa fine vita dichiarata.

## 2. Standard trasversali (perché contano nel confronto)

| Standard | Funzione | Adozione osservata | Implicazione per mYagent |
|---|---|---|---|
| **MCP** (rev. 2026-07-28) | Tool, risorse e prompt esterni; client/server | Claude Code, Codex, Cline, Goose, OpenHands, OpenCode, CrewAI, n8n, Dify, Open Interpreter, LiteLLM | Client MCP è un requisito MVP; sicurezza e consenso sono a carico dell'host, non del server |
| **Agent Skills** (`SKILL.md`) | Istruzioni, script e risorse con progressive disclosure | Claude Code, Codex, Cline, Goose, OpenHands, OpenCode, Open Interpreter | Formato di import prioritario; il sottoinsieme standard è portabile, le estensioni Claude no |
| **AGENTS.md** | Contesto e istruzioni di progetto, senza schema | Claude Code, Codex, Goose, OpenHands, OpenCode, Open Interpreter | Import immediato, costo basso, aspettativa alta degli utenti |
| **ACP** (v1 stabile, v2 preview) | Protocollo editor/client↔agente via JSON-RPC; sessioni, tool call, permessi, terminali | Goose, OpenHands, Open Interpreter; client compatibili ACP | Candidato naturale per il confine desktop/Android↔backend; da valutare come facciata oltre all'API REST/SSE |
| **A2A** (v1.0.0) | Interoperabilità agent-to-agent | CrewAI, Microsoft Agent Framework, LiteLLM; non core negli harness | Utile per integrare agenti esterni in fase avanzata, non per l'MVP |

Fonti: [ACP](https://agentclientprotocol.com/), [Agent Skills](https://agentskills.io/), [AGENTS.md](https://agents.md/), [MCP](https://modelcontextprotocol.io/docs/getting-started/intro), [A2A](https://a2a-protocol.org/latest/) — consultate 2026-12-20. Nota: Claude Code, Codex, Goose e OpenHands dichiarano l'adesione allo standard Agent Skills; Cline e OpenCode usano `SKILL.md` con frontmatter YAML ma non dichiarano formalmente l'adesione alla specifica nelle pagine consultate; Open Interpreter usa `.agents/skills`. Dettaglio e proposta di formato nativo in [estendibilità e protocolli](./extensibility-and-protocols.md).

## 3. Profili dei progetti

### 3.1 Harness di coding agent

#### 3.1.1 Claude Code
- **Tipo e licenza:** harness di coding proprietario (CLI, IDE, desktop, web/mobile). `LICENSE.md`: "© Anthropic PBC. All rights reserved", soggetto ai Commercial Terms; nessuna licenza open source. Release osservata: **v2.1.353**.
- **Funzioni e architettura:** loop agentico con tool built-in (Read/Edit/Write/Bash/WebSearch/WebFetch, MCP), sessioni, subagenti, worktree, sandbox Bash, modalità di permesso, Agent SDK (CLI, Python, TypeScript). Superfici: terminale, VS Code/JetBrains, desktop, cloud/web, mobile; sessioni cloud, Remote Control e Projects.
- **Orchestrazione e multi-agent:** subagenti con contesto isolato e riassunto al main; **Agent view** (research preview); **Agent Teams** (lead + teammate, task list condivisa, messaging diretto; **sperimentale, disabilitata di default**, senza isolamento worktree); **dynamic workflows** (script JavaScript che orchestrano subagenti; disponibili nei piani a pagamento, API e Bedrock/GCP/Foundry; default 16 agenti concorrenti, max 256).
- **Strumenti, memoria, contesto:** tool built-in; `CLAUDE.md`/`AGENTS.md`, auto memory, `.claude/rules`, skill con progressive disclosure, compaction, MCP tool search, hook. Il contesto è per sessione; la memoria auto è un layer di richiamo, non configurazione applicata.
- **Provider:** solo modelli Claude via Anthropic API, Amazon Bedrock, Google Cloud Agent Platform, Microsoft Foundry o gateway compatibili. Non supporta OpenAI, Gemini o modelli locali come provider di modello.
- **Estensibilità:** skill (standard Agent Skills + estensioni), plugin come unità di distribuzione (skill, agenti, hook, server MCP, mod; marketplace), hook, comandi, MCP, Agent SDK. Gli hook e i server MCP locali girano **fuori dalla sandbox**.
- **Workflow:** dynamic workflow JS, routine/scheduled task, Projects, headless `-p`; non è un engine DAG visuale generalista.
- **Forza / limiti:** harness più completo e diffuso, ecosistema di plugin e skill enorme, controlli di sicurezza e SDK eccellenti. Limiti: licenza proprietaria (non riutilizzabile), lock-in Anthropic, costo token elevato, team sperimentali e costosi, funzioni cloud legate all'account.
- **Maturità:** core stabile; Agent Teams sperimentale; Agent view research preview; Projects public beta. Fonti (consultate 2026-12-20): [repo](https://github.com/anthropics/claude-code), [overview](https://code.claude.com/docs/en/overview), [agents](https://code.claude.com/docs/en/agents), [agent teams](https://code.claude.com/docs/en/agent-teams), [workflows](https://code.claude.com/docs/en/workflows), [plugin](https://code.claude.com/docs/en/plugins/overview), [model config](https://code.claude.com/docs/en/model-config), [LICENSE](https://github.com/anthropics/claude-code/blob/main/LICENSE.md).

#### 3.1.2 OpenAI Codex
- **Tipo e licenza:** coding agent OpenAI: CLI locale, estensione IDE, app desktop, Codex Web/Cloud. Repository CLI **Apache-2.0**; app, cloud e directory plugin sono servizi/ecosistema OpenAI, non coperti dalla licenza Apache-2.0 del repository (termini specifici non verificati). Release osservata: **rust-v0.179.0**.
- **Funzioni e architettura:** client locali con agente, sandbox OS-enforced, approvazioni e policy di rete; cloud con workspace isolati; Codex app-server per integrare autenticazione, cronologia e stream di eventi in client propri; SDK TypeScript/Python.
- **Orchestrazione e multi-agent:** **subagenti abilitati di default** nei client locali correnti; il main agent pianifica, lancia in parallelo, attende e consolida; thread dei subagenti ispezionabili e `/subagents`; agenti personalizzati con modello e reasoning effort propri. Non risulta un team persistente con task board nella documentazione consultata.
- **Strumenti, memoria, contesto:** shell/file/edit, MCP, web; `AGENTS.md` (globale + repo), memorie locali, skill (standard Agent Skills), plugin come unità di distribuzione condivisa tra ChatGPT e Codex; contesto spostato nei subagenti per ridurre "context rot".
- **Provider:** modelli OpenAI via piano ChatGPT o API key; Bedrock, Vertex AI e gateway; `model_providers` personalizzati e modelli OSS locali via `--oss` (LM Studio/Ollama).
- **Estensibilità:** skill, plugin (app + skill), MCP, subagenti, SDK/app-server, integrazioni enterprise; personalizzazione via `config.toml`.
- **Workflow:** automazioni/scheduled task, Codex Cloud, skill/plugin per processi ripetibili; non un engine di workflow a grafo.
- **Forza / limiti:** harness di coding molto forte, CLI Apache-2.0, subagenti, sandbox e cloud integrati, ampia copertura enterprise. Limiti: ecosistema di plugin/app legato a ChatGPT; orchestrazione di team non documentata; parte del valore è nei servizi proprietari; licenza Apache-2.0 del repo non copre app/cloud.
- **Maturità:** stabile; subagenti correnti; alcune funzioni enterprise/cloud hanno disponibilità per piano. Fonti (consultate 2026-12-20): [repo](https://github.com/openai/codex), [customization](https://learn.chatgpt.com/docs/customization/overview), [subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents), [MCP](https://learn.chatgpt.com/docs/extend/mcp), [security](https://learn.chatgpt.com/docs/agent-approvals-security), [config reference](https://learn.chatgpt.com/docs/config-file/config-reference).

#### 3.1.3 Cline
- **Tipo e licenza:** coding agent in VS Code, JetBrains, CLI, desktop e SDK. **Apache-2.0** (README: © Cline Bot Inc.); il plugin JetBrains **non è open source**. Release osservata: **v4.1.30**.
- **Funzioni e architettura:** core agente condiviso; **hub-spoke**: un daemon locale (hub) coordina sessioni, eventi, approvazioni e schedule, gli spoke eseguono il loop dell'agente, i client (CLI, IDE, desktop, app custom) si collegano via WebSocket. Desktop Tauri + sidecar Bun + UI Next.js. Le sessioni sopravvivono alla chiusura della finestra e più client possono seguirle.
- **Orchestrazione e multi-agent:** **Agent Teams** con task board, mailbox e mission log persistiti (`~/.cline/data/db/teams.db`); coordinatore + specialisti; disponibile solo in SDK, CLI e Kanban, **non** nelle estensioni VS Code/JetBrains e non con `--yolo`. Subagenti paralleli più semplici; stato di team riprendibile con `--id`.
- **Strumenti, memoria, contesto:** edit con diff e checkpoint, bash, browser, MCP, plugin (tool e hook via SDK), `.clinerules`, skill, Memory Bank; monitoraggio errori linter/compilatore; contesto per sessione.
- **Provider:** Anthropic, OpenAI, Google, OpenRouter, Vercel AI Gateway, Bedrock, Azure/Vertex, Cerebras/Groq, Ollama/LM Studio, API OpenAI-compatible; configurazione via SDK o UI.
- **Estensibilità:** MCP, plugin SDK, skill, regole, comandi, canali di messaggistica (Slack/Telegram/Discord/WhatsApp/Linear), CLI headless, scheduling, SDK TypeScript.
- **Workflow:** Plan/Act, agenti schedulati (cron), team; non un engine DAG visuale.
- **Forza / limiti:** architettura hub-spoke è il riferimento più diretto per "server locale + client multipli"; team persistenti; ampio supporto provider; open source. Limiti: funzioni frammentate per superficie; desktop solo macOS/Windows (Linux non indicato); JetBrains chiuso; nessun client Android; complessità operativa del daemon.
- **Maturità:** stabile v4.x; Agent Teams disponibile ma con limiti di superficie, non etichettato sperimentale nella pagina consultata. Fonti (consultate 2026-12-20): [repo](https://github.com/cline/cline), [hub-spoke](https://docs.cline.bot/sdk/architecture/hub-spoke), [Agent Teams](https://docs.cline.bot/cli/agent-teams), [subagents](https://docs.cline.bot/features/subagents), [desktop](https://docs.cline.bot/usage/cline-desktop), [skills](https://docs.cline.bot/customization/skills).

#### 3.1.4 OpenCode
- **Tipo e licenza:** coding agent open source: TUI, desktop (beta), web e Docker; server HTTP con API/OpenAPI. **MIT**. Release osservata: **v2.6.6**.
- **Funzioni e architettura:** architettura client/server: il server espone API HTTP e stream di eventi; TUI/desktop/web sono client; configurazione JSONC; agenti definiti in Markdown/JSONC con prompt, modello, permessi e modalità; sessioni, compaction, snapshot, worktree, LSP, formatter.
- **Orchestrazione e multi-agent:** agenti primary (`build`, `plan`, personalizzati) e subagenti (`general`, reviewer, ecc.) con contesto separato; non risulta un team persistente con task board o mailbox nella documentazione consultata.
- **Strumenti, memoria, contesto:** tool di lettura/scrittura/shell, MCP, skill, comandi, plugin, permessi/policy, snapshot e compaction; istruzioni di progetto; memoria a lungo termine dedicata non documentata come feature distinta.
- **Provider:** catalogo da **models.dev**; OpenAI, Anthropic, Google, Bedrock, Vertex, GitHub Copilot, Ollama, endpoint custom e gateway (es. LiteLLM, Kong, Bifrost, Portkey); `/connect` e `/models`.
- **Estensibilità:** plugin (pacchetti npm/locali con hook e tool), skill, MCP, comandi, agenti, API server; parte dell'API è marcata **Experimental** nella reference.
- **Workflow:** nessun engine di workflow visuale; automazione tramite API/server, comandi e plugin.
- **Forza / limiti:** server API pulito e ben documentato, catalogo provider ampio, plugin/skill/MCP, MIT; desktop beta. Limiti: focus coding; niente team/workflow engine; Android assente; desktop ancora beta; parte dell'API sperimentale.
- **Maturità:** v2 stabile come prodotto, desktop beta, API parzialmente experimental. Fonti (consultate 2026-12-20): [repo](https://github.com/anomalyco/opencode), [docs](https://opencode.ai/docs/), [agents](https://opencode.ai/docs/agents/), [server API](https://opencode.ai/docs/server/), [plugins](https://opencode.ai/docs/plugins/), [providers](https://opencode.ai/docs/providers/).

#### 3.1.5 Continue
- **Tipo e licenza:** coding agent per IDE e CLI: VS Code, JetBrains, CLI. **Apache-2.0**. Release finale **v2.0.0**; il repository è **read-only** e "no longer actively maintained".
- **Funzioni e architettura:** agente/chat, autocomplete, edit; configurazione `config.yaml` con modelli, ruoli, regole, prompt, context provider, MCP; client IDE/CLI; nessun server multi-client o orchestratore documentato.
- **Orchestrazione e multi-agent:** non risultano subagenti, team o coordinamento multi-agente nella documentazione consultata.
- **Strumenti, memoria, contesto:** tool dell'agente, MCP, regole, prompt, context provider, `@` file/codebase; contesto per conversazione.
- **Provider:** ampio supporto modelli via configurazione (provider hosted e locali); ruoli modello separati per chat/autocomplete/edit.
- **Estensibilità:** MCP, regole, prompt, context provider, configurazione YAML; niente marketplace di plugin paragonabile a Claude/Codex.
- **Workflow:** nessun engine di workflow; automazione solo via CLI/IDE.
- **Forza / limiti:** ecosistema IDE maturo, configurazione dichiarativa, MCP, licenza permissiva. Limiti: progetto **discontinuato** (read-only, niente fix di sicurezza), nessun multi-agent/workflow, JetBrains sconsigliato a favore della CLI.
- **Maturità:** EOL di fatto; release finale 2.0.0. Fonti (consultate 2026-12-20): [repo](https://github.com/continuedev/continue), [docs](https://docs.continue.dev/), [MCP](https://docs.continue.dev/customize/deep-dives/mcp), [customization](https://docs.continue.dev/customize/overview).

#### 3.1.6 Aider
- **Tipo e licenza:** pair programmer da terminale. **Apache-2.0**. Ultima release PyPI **0.86.2** (12 febbraio 2026), tag v0.86.0; ultimo push repository 22 maggio 2026.
- **Funzioni e architettura:** CLI Python; repo map via tree-sitter, formati di edit, commit Git automatici, `/undo`, lint/test automatici, watch mode, voice-to-code, immagini/URL, modalità `code`/`ask`/`architect`; in `architect` un modello propone e un editor model applica.
- **Orchestrazione e multi-agent:** nessun team o subagente; la coppia architect/editor è una pipeline a due modelli, non un sistema multi-agente.
- **Strumenti, memoria, contesto:** tool di lettura/edit file, esecuzione lint/test, repo map, file in chat/read-only, `/add`/`/drop`; nessuna memoria persistente strutturata o RAG documentata.
- **Provider:** OpenAI, Anthropic, Gemini, Groq, xAI, Azure, Cohere, DeepSeek, Ollama, LM Studio, OpenRouter, GitHub Copilot, Vertex, Bedrock, API OpenAI-compatible.
- **Estensibilità:** configurazione YAML, alias modello, script; MCP non documentato nella sitemap/docs consultata; nessun sistema di plugin.
- **Workflow:** nessun engine; modalità chat e scripting.
- **Forza / limiti:** eccellente integrazione Git/repo-map, minimale, model-agnostic, funziona con modelli locali. Limiti: solo coding, niente multi-agent/workflow/plugin/MCP documentati, niente UI/server/Android; ritmo di rilascio rallentato; non è una piattaforma.
- **Maturità:** stabile ma attività ridotta (release febbraio 2026, push maggio 2026). Fonti (consultate 2026-12-20): [repo](https://github.com/Aider-AI/aider), [chat modes](https://aider.chat/docs/usage/modes.html), [LLMs](https://aider.chat/docs/llms.html), [PyPI](https://pypi.org/project/aider-chat/).

#### 3.1.7 Open Interpreter
- **Tipo e licenza:** coding agent da terminale, oggi **fork Rust di Codex**; desktop/app e ACP. **Apache-2.0**. Release osservata: **rust-v0.0.71** (7 dicembre 2026).
- **Funzioni e architettura:** runtime Rust; esecuzione di comandi e modifica file; sandbox nativa macOS/Linux/Windows; `exec`, daemon, sessione, web chat locale; ACP (`interpreter acp`) e compatibilità con Codex exec protocol/SDK; app desktop e Workstation come client separati.
- **Orchestrazione e multi-agent:** superficie subagenti ereditata/emulata dagli harness; nessun team persistente con task board documentato.
- **Strumenti, memoria, contesto:** MCP, skill in `.agents/skills`, hook, permessi, `AGENTS.md`, ricerca web, computer-use/QA skill, sessioni riprendibili; configurazione in `~/.openinterpreter` per lo stato non standard.
- **Provider:** focus su modelli low-cost/open (Kimi, DeepSeek, GLM/Z.AI) più qualsiasi provider OpenAI-compatible; catalogo provider generato; `/model` e `/harness`.
- **Estensibilità:** skill, MCP, hook, ACP, harness sostituibili (`native`, `claude-code`, `kimi-code`, `qwen-code`, `deepseek-tui`, `swe-agent`, `minimal`, ecc.), compatibilità Codex SDK.
- **Workflow:** nessun engine visuale; automazione con `exec`/daemon/app-server e ACP; harness come "profilo di comportamento".
- **Forza / limiti:** idea forte di harness emulation e portabilità (standard condivisi, formati leggibili), binario Rust, attenzione ai modelli economici. Limiti: **0.0.x**, maturità precoce; dipendenza dal fork di Codex; niente team/workflow; documentazione in rapida evoluzione.
- **Maturità:** sperimentale/early (0.0.x), sviluppo attivo. Fonti (consultate 2026-12-20): [repo](https://github.com/openinterpreter/openinterpreter), [terminal docs](https://www.openinterpreter.com/docs/terminal), [harness](https://www.openinterpreter.com/docs/terminal/harness), [sandbox](https://www.openinterpreter.com/docs/terminal/sandbox), [ACP](https://www.openinterpreter.com/docs/terminal/acp).

### 3.2 Piattaforme e agenti self-hosted

#### 3.2.1 OpenHands (Agent Canvas)
- **Tipo e licenza:** piattaforma open source per coding agent e automazioni: Agent Canvas, Cloud, Enterprise, Software Agent SDK, Agent Server, Automation Server. **MIT**; edizione Enterprise commerciale. Release osservata: **v1.57.0**.
- **Funzioni e architettura:** Agent Server esegue agente, tool, workspace e conversazioni con API REST/WebSocket; Agent Canvas è il frontend; backend locale, Docker, VM, cloud o DigitalOcean; automazioni su schedule, webhook ed eventi; SDK Python; backend di esecuzione isolati (Docker/Apptainer/API); supporto ACP per Claude Code, Codex, Gemini, Pi, OpenCode e altri.
- **Orchestrazione e multi-agent:** **Projects** (coordinatore + worker, file condivisi, project memory) è **sperimentale e disattivato di default**; `TaskToolSet` dell'SDK lancia subagenti sincroni e riprendibili; agenti ACP delegati; più conversazioni in parallelo; Projects è coordinato da un lead.
- **Strumenti, memoria, contesto:** MCP, plugin (skill, hook, server MCP, agenti, comandi), skill con trigger per keyword/glob, hook; **Context Condenser**; memoria persistente **opt-in** a due livelli (utente/progetto) in `MEMORY.md` e log giornalieri; `AGENTS.md`.
- **Provider:** qualsiasi LLM supportato da **LiteLLM** (OpenAI, Anthropic, Gemini/Vertex, Bedrock, Azure, Groq, OpenRouter, Moonshot, locali LM Studio/Ollama/vLLM/SGLang); profili LLM, fallback e task-based routing; gli agenti ACP portano il proprio modello.
- **Estensibilità:** skill, plugin, MCP, hook, ACP, SDK, Agent Server, automazioni; registry di skill in `OpenHands/extensions`.
- **Workflow:** automazioni (schedule/webhook/eventi), Projects, conversazioni parallele; non una canvas visuale a nodi.
- **Forza / limiti:** l'analogo architetturale più vicino a mYagent (server + client + self-host + ACP + SDK + sandbox + automazioni), MIT e molto attivo. Limiti: stack pesante (Node 24, uv, Docker), Projects sperimentale, memoria persistente opt-in, desktop in preview, nessuna app Android nativa documentata, supporto Fedora non verificato.
- **Maturità:** core stabile; desktop preview; Projects sperimentale; alcune funzioni SDK (es. Critic) sperimentali. Fonti (consultate 2026-12-20): [repo](https://github.com/OpenHands/OpenHands), [introduzione](https://docs.openhands.dev/overview/introduction), [Projects](https://docs.openhands.dev/openhands/usage/agent-canvas/projects), [TaskToolSet](https://docs.openhands.dev/sdk/guides/task-tool-set), [persistent memory](https://docs.openhands.dev/sdk/guides/persistent-memory), [plugin](https://docs.openhands.dev/overview/plugins), [MCP](https://docs.openhands.dev/overview/model-context-protocol).

#### 3.2.2 Goose
- **Tipo e licenza:** agente generalista open source (coding, ricerca, scrittura, automazione, dati), desktop nativo macOS/Linux/Windows + CLI; parte della **Agentic AI Foundation (Linux Foundation)**. **Apache-2.0**. Release osservata: **v1.64.0**; runtime riusabile **oi-kit** in alpha.
- **Funzioni e architettura:** runtime Rust; desktop e CLI; backend ACP per app terze (`goose acp`); modelli locali in-process senza server di inferenza; 85+ provider; sessioni, permessi, estensioni.
- **Orchestrazione e multi-agent:** **subagenti** sequenziali o paralleli, con tool call visibili; creazione autonoma in modalità di permesso "autonomous", **disabilitati** in manual/smart approval; custom agents; ricette con `sub_recipes`; non risulta un team persistente con task board.
- **Strumenti, memoria, contesto:** estensioni MCP, skill, plugin, hook, `AGENTS.md`/`.goosehints`/istruzioni persistenti, sessioni riprendibili, compaction (oi-kit); contesto di progetto tramite file.
- **Provider:** 85+ tra Anthropic, OpenAI, Gemini, OpenRouter, Bedrock, Azure, Ollama, LM Studio, Docker Model Runner, provider locali e gateway; scelta modello per sessione.
- **Estensibilità:** MCP come canale principale, skill, plugin, hook, ricette, custom agents, ACP; `CUSTOM_DISTROS.md` per distribuzioni brandizzate.
- **Workflow:** ricette YAML/JSON con parametri, subricette, retry, output strutturato, attività desktop, esecuzione headless/schedulata; non una canvas visuale.
- **Forza / limiti:** runtime Rust riusabile, desktop + CLI + ACP, MCP-first, ampio supporto provider e Linux nativo, governance aperta. Limiti: niente Android/server multi-dispositivo documentato; oi-kit alpha; subagenti limitati dalle modalità di approvazione; niente team board.
- **Maturità:** prodotto stabile; oi-kit alpha; il main branch può essere avanti rispetto alle release. Fonti (consultate 2026-12-20): [repo](https://github.com/aaif-goose/goose), [subagents](https://goose-docs.ai/docs/guides/context-engineering/subagents), [ricette](https://goose-docs.ai/docs/guides/recipes/recipe-reference), [provider](https://goose-docs.ai/docs/getting-started/providers), [oi-kit](https://goose-docs.ai/docs/oi-kit/).

### 3.3 Framework di orchestrazione

#### 3.3.1 LangGraph
- **Tipo e licenza:** framework/runtime di orchestrazione low-level per agenti stateful e long-running. **MIT**; release **1.3.5** (18 dicembre 2026). LangSmith (observability/deploy) è un prodotto commerciale separato.
- **Funzioni e architettura:** grafi di stato (`StateGraph`), nodi, edge, stato condiviso, subgraph; ispirato a Pregel/Beam; Python e JS; non prescrive prompt o architettura d'agente; può essere usato senza LangChain, ma le integrazioni di modello/tool arrivano da LangChain.
- **Orchestrazione e multi-agent:** controllo a grafo con nodi deterministici e agentici; pattern documentati (subagenti come tool, handoff, skill, router, workflow custom); **Deep Agents** è il layer più alto con planning/subagenti/filesystem; nessun team UI o task board nativo.
- **Strumenti, memoria, contesto:** checkpointer (stato per thread, HITL, time travel, fault tolerance) e store (memoria cross-thread) con backend SQLite/Postgres; interrupt per HITL; streaming; tool via LangChain; **MCP** tramite `langchain[mcp]` (beta in LangChain ≥1.4, non nel core LangGraph).
- **Provider:** agnostico tramite integrazioni LangChain (OpenAI, Anthropic, Google, locali, ecc.); nessun provider proprio.
- **Estensibilità:** nodi, subgraph, checkpointer/store custom, callback, LangSmith; nessun plugin marketplace, desktop o Android.
- **Workflow:** il workflow è il core: grafo durevole, riprendibile, con HITL; Agent Server/LangSmith Deployment opzionali per la produzione.
- **Forza / limiti:** primitive di stato/durabilità/HITL tra le più solide; ecosistema ampio; MIT. Limiti: libreria per sviluppatori, non prodotto finito; niente tool/UI/Android; MCP beta e fuori dal core; complessità concettuale; osservabilità/deploy avanzati commerciali.
- **Maturità:** core stabile; MCP adapter beta; deployment gestito commerciale. Fonti (consultate 2026-12-20): [repo](https://github.com/langchain-ai/langgraph), [overview](https://docs.langchain.com/oss/python/langgraph/overview), [multi-agent](https://docs.langchain.com/oss/python/langgraph/multi-agent), [persistence](https://docs.langchain.com/oss/python/langgraph/persistence), [MCP](https://docs.langchain.com/oss/python/langchain/mcp).

#### 3.3.2 CrewAI
- **Tipo e licenza:** framework Python per agenti e workflow multi-agente; **MIT**. Release **1.15.54** (19 dicembre 2026); **CrewAI AMP** è il control plane commerciale (deploy, observability, governance).
- **Funzioni e architettura:** due primitivi: **Crews** (agenti con ruolo/goal/tool e task) e **Flows** (workflow event-driven con stato, branching, routing); standalone, non richiede LangChain; progetto JSONC o Python.
- **Orchestrazione e multi-agent:** processi `sequential` e `hierarchical` con manager LLM/agent; planning; delega; Flows con `@start`, `@listen`, `@router`, stato condiviso, esecuzione parallela, persistenza stato (`@persist`); checkpointing delle Crew; human input/review (README).
- **Strumenti, memoria, contesto:** tool, MCP via DSL (`mcps`), A2A (README), knowledge, guardrail; **Memory** unificata con scope/categorie/importanza inferiti dall'LLM e recall ibrido (similarità + recency + importanza); embedding configurabile.
- **Provider:** SDK nativi per molti provider, LLM per agente, Ollama/LM Studio; esempi per OpenAI, Anthropic, Google e altri.
- **Estensibilità:** tool custom, MCP, A2A, skill per coding agent, AMP; nessun client desktop/Android documentato; il control plane AMP è commerciale.
- **Workflow:** Flows è il motore; adatto a processi multi-step con logica deterministica e Crews annidate; non durable execution di livello Temporal.
- **Forza / limiti:** modello mentale chiaro, multi-agent rapido, Flows potenti, comunità ampia, MIT. Limiti: framework per sviluppatori, non prodotto end-user; costo/ imprevedibilità dei team; observability e governance avanzate solo in AMP; niente client mobile/desktop.
- **Maturità:** stabile 1.x, rilascio molto attivo. Fonti (consultate 2026-12-20): [repo](https://github.com/crewAIInc/crewAI), [introduzione](https://docs.crewai.com/en/introduction), [Crews](https://docs.crewai.com/en/concepts/crews), [Flows](https://docs.crewai.com/en/concepts/flows), [memory](https://docs.crewai.com/en/concepts/memory), [MCP](https://docs.crewai.com/en/mcp/overview), [LLMs](https://docs.crewai.com/en/concepts/llms).

#### 3.3.3 AutoGen (Microsoft)
- **Tipo e licenza:** framework multi-agente di Microsoft Research, **archiviato e non più mantenuto**. Codice **MIT** (`LICENSE-CODE`), documentazione **CC-BY-4.0** (il file `LICENSE` root è CC-BY-4.0: non va confuso con la licenza del codice). Ultima release PyPI **0.7.5** (30 settembre 2025).
- **Funzioni e architettura:** **Core** (message passing, agenti event-driven, runtime locale/distribuito, Python/.NET), **AgentChat** (API opinionata per prototipi e pattern multi-agente), **Extensions** (client di modello, tool, MCP), **Studio** (GUI no-code per prototipi).
- **Orchestrazione e multi-agent:** chat a due agenti, group chat, `AgentTool` per orchestrazione tramite tool, team AgentChat; Magentic-One come esempio di team; Studio per prototipazione.
- **Strumenti, memoria, contesto:** function tool, `McpWorkbench` per server MCP, code execution; contesto gestito dagli agenti/team; non emerge un layer di memoria unificato paragonabile a CrewAI nella documentazione consultata.
- **Provider:** client di modello estensibili (OpenAI/Azure e altri via Extensions); scelta e feature dipendono dal client.
- **Estensibilità:** tool, MCP, client modello, runtime distribuito, Studio; ecosistema ampio ma congelato.
- **Workflow:** team e group chat; Studio; non un engine di workflow durevole documentato come LangGraph o Temporal.
- **Forza / limiti:** ha influenzato il design di team e agenti; Studio e pattern utili come riferimento. Limiti: **archiviato**, nessun bug/security fix, uso sconsigliato in produzione; licenza da rispettare per componente (codice MIT, documentazione CC-BY-4.0); supporto comunitario limitato; migrazione a MAF.
- **Maturità:** archiviato (stato GitHub al 2026-12-20; il README dichiara "Project archived and no longer maintained" e "maintenance mode"). Fonti (consultate 2026-12-20): [repo](https://github.com/microsoft/autogen), [LICENSE-CODE](https://github.com/microsoft/autogen/blob/main/LICENSE-CODE), [PyPI](https://pypi.org/project/autogen-agentchat/), [MAF](https://github.com/microsoft/agent-framework).

#### 3.3.4 Microsoft Agent Framework (MAF)
- **Tipo e licenza:** framework per agenti e workflow multi-agente in Python, .NET e Go; successore di AutoGen; **MIT**. Release Python **1.29.0** (18 dicembre 2026); 1.0 dichiarata production-ready nel README di AutoGen.
- **Funzioni e architettura:** agenti, middleware, provider multipli, workflow a grafo, hosting Foundry, DevUI interattiva, agenti dichiarativi YAML, skill; AF Labs per funzioni sperimentali (benchmark, RL, ricerca).
- **Orchestrazione e multi-agent:** workflow a grafo con pattern sequenziale, concorrente, handoff e collaborazione di gruppo; checkpointing, streaming, human-in-the-loop, time-travel; A2A e MCP per interoperabilità.
- **Strumenti, memoria, contesto:** tool, middleware, skill, sessione/stato e checkpoint; memoria a lungo termine non è il focus dichiarato del README (non verificato come primitiva dedicata).
- **Provider:** Microsoft Foundry, Azure OpenAI, OpenAI, GitHub Copilot SDK e altri provider; esempi per provider in Python/.NET.
- **Estensibilità:** middleware, skill, workflow, agenti dichiarativi, A2A, MCP, DevUI, hosting; AF Labs sperimentale.
- **Workflow:** graph workflow con durability/restartability dichiarate; il Durable Agent Framework è un'estensione separata (non verificata in dettaglio).
- **Forza / limiti:** enterprise-ready, multi-linguaggio, workflow a grafo e observability (OpenTelemetry), percorso di migrazione da AutoGen. Limiti: framework, non prodotto end-user; ecosistema Microsoft/Azure-centrico; niente desktop/Android; parte delle funzioni in AF Labs.
- **Maturità:** 1.x stabile; AF Labs sperimentale; SDK Go in repository separato. Fonti (consultate 2026-12-20): [repo](https://github.com/microsoft/agent-framework), [README](https://github.com/microsoft/agent-framework/blob/main/README.md), [AutoGen (predecessore)](https://github.com/microsoft/autogen).

### 3.4 Piattaforme visuali e workflow

#### 3.4.1 n8n
- **Tipo e licenza:** piattaforma di automazione workflow con capacità AI native; **fair-code**: Sustainable Use License (uso interno/non commerciale, no hosting/resa come servizio) + n8n Enterprise License; **non OSI**. Release **3.6.8**.
- **Funzioni e architettura:** Node.js, canvas visuale, nodi, codice JS/Python, self-host Docker o cloud; 1500+ integrazioni e 9000+ template (README); esecuzione workflow, credenziali; RBAC/audit tra le funzioni enterprise dichiarate nel README.
- **AI e orchestrazione:** nodo **AI Agent** con modello, tool, memoria, chain e vector store; **MCP server**; nel 2026 gli **Agents** sono artifact di prima classe in **Preview** (da n8n 2.32.3): istruzioni, tool, skill, knowledge, canali chat/Teams/WhatsApp/API, schedule, guardrail, budget di spesa, approvazioni, sandbox condivisa, evaluation.
- **Multi-agent:** orchestrati tramite workflow, nodo AI Agent e nodo "Message an Agent"; non risulta un coordinatore/team nativo con task board.
- **Strumenti, memoria, contesto:** tool e memoria tramite nodi; knowledge base (Preview su self-hosted); MCP; contesto di conversazione; log ed evaluation.
- **Provider:** OpenAI, Anthropic, Google, modelli open-source e provider via nodi/credenziali; cambio provider senza riscrivere il workflow.
- **Estensibilità:** migliaia di nodi, codice, MCP, pacchetti `.n8np`, workflow SDK TypeScript, API/CLI; plugin della community.
- **Workflow:** il core: trigger manuali/schedule/webhook, branching, parallelo, approvazioni, sotto-workflow; non durable execution generalista.
- **Forza / limiti:** integrazioni e template enormi, visuale + codice, self-host, HITL e governance negli Agents Preview; adozione massiccia. Limiti: licenza fair-code con restrizioni; stack pesante; Agents ancora Preview; canvas faticosa su processi complessi (lezione Flowise); niente desktop/Android nativi; non è un coding agent.
- **Maturità:** workflow core stabile; Agents Preview; knowledge base self-hosted Preview. Fonti (consultate 2026-12-20): [repo](https://github.com/n8n-io/n8n), [Agents](https://docs.n8n.io/build/build-and-manage-agents/), [AI](https://docs.n8n.io/build/integrate-ai/), [licenza](https://docs.n8n.io/n8n-community-license/).

#### 3.4.2 Dify
- **Tipo e licenza:** piattaforma per app LLM, agenti, RAG e workflow; **Dify Open Source License**: Apache 2.0 modificato con condizioni aggiuntive (divieto di ambiente multi-tenant senza autorizzazione; obbligo di mantenere logo/copyright nel frontend). **Non OSI**; edizione Enterprise separata. Release **1.21.0**.
- **Funzioni e architettura:** workspace, model provider, workflow/chatflow visuali, knowledge pipeline/RAG, agenti con sandbox, external agents, plugin marketplace, API di servizio, log e monitoraggio (Opik/Langfuse/Phoenix), deploy Docker Compose/cloud.
- **Orchestrazione e multi-agent:** **Dify Agent** (con sandbox e tool/skill; usabile come chat app o nodo workflow) e **External Agent** come passo di workflow; più agenti possono passarsi il testimone in un workflow; non risulta un team con task board.
- **Strumenti, memoria, contesto:** tool, MCP, skill, file, sandbox; memoria di conversazione legata alla finestra del modello; knowledge base e RAG con pipeline; log per sessione.
- **Provider:** molti provider via marketplace/plugin, modelli custom, **più credenziali per lo stesso provider** (gestione chiavi per provider/modello); selezione e failover avanzati non verificati come in LiteLLM.
- **Estensibilità:** plugin marketplace, MCP, API, external agents, knowledge pipeline; niente client desktop/Android nativi.
- **Workflow:** Workflow (run singolo) e Chatflow (conversazione); trigger schedule/webhook; nodi, condizioni, strumenti, agenti; canvas visuale.
- **Forza / limiti:** piattaforma visuale + RAG + agenti tra le più complete, self-host, API, multi-key, marketplace. Limiti: licenza con restrizioni (multi-tenant/logo) non adatta al riuso acritico; la documentazione avverte che il runtime Agent **non è un confine di sicurezza hardened** tra utenti ostili; stack Docker pesante; niente desktop/Android; canvas meno adatta di un agent runtime al coding.
- **Maturità:** stabile; edizione Community vs Enterprise; alcune funzioni (agent sandbox) dichiarate con limiti di sicurezza espliciti. Fonti (consultate 2026-12-20): [repo](https://github.com/langgenius/dify), [Agent](https://docs.dify.ai/en/self-host/use-dify/build/new-agent/overview), [workflow](https://docs.dify.ai/en/self-host/use-dify/build/workflow-chatflow), [provider](https://docs.dify.ai/en/self-host/use-dify/workspace/model-providers), [LICENSE](https://github.com/langgenius/dify/blob/main/LICENSE).

#### 3.4.3 Flowise
- **Tipo e licenza:** costruttore visuale di agenti/workflow AI; **archiviato il 13 agosto 2026**, EOL il 31 agosto 2026. Licenza: Apache-2.0 per il core, con directory `packages/server/src/enterprise` e file indicati sotto licenza commerciale; il repository è misto (GitHub non riconosce un'unica licenza).
- **Funzioni e architettura:** Node backend, UI React, nodi/componenti di terze parti, API Swagger; npm/Docker/self-host; canvas visuale con agent flow.
- **Orchestrazione e multi-agent:** canvas a nodi; il dettaglio multi-agente non è verificato: la documentazione ufficiale (`docs.flowiseai.com`) non era raggiungibile dalla sessione di ricerca il 2026-12-20.
- **Strumenti, memoria, contesto:** nodi tool, memoria e vector store; dettaglio non verificato dopo l'archiviazione.
- **Provider:** integrazioni via nodi; copertura aggiornata non verificata.
- **Estensibilità:** nodi/componenti custom, API; ecosistema congelato.
- **Workflow:** canvas visuale; il motivo dichiarato della chiusura è che l'approccio low-code rigido "hits the limit" davanti alla complessità e che gli sviluppatori migrano verso i coding agent.
- **Forza / limiti:** prototipazione rapida e bassa barriera d'ingresso. Limiti: **EOL**, nessun fix, npm/Docker deprecati, docs offline, nessuna roadmap; da non adottare per nuovi progetti.
- **Maturità:** EOL/archiviato; ultima release osservata 3.1.4. Fonti (consultate 2026-12-20): [repo](https://github.com/FlowiseAI/Flowise), [README](https://github.com/FlowiseAI/Flowise/blob/main/README.md), [annuncio](https://github.com/FlowiseAI/Flowise/discussions/6727), [LICENSE](https://github.com/FlowiseAI/Flowise/blob/main/LICENSE.md).

### 3.5 Infrastruttura

#### 3.5.1 LiteLLM
- **Tipo e licenza:** AI Gateway e SDK Python: API unificata OpenAI-compatible verso 100+ provider. **MIT** per il core; directory `litellm/enterprise/` sotto licenza commerciale. Release **1.114.2** (19 dicembre 2026).
- **Funzioni e architettura:** SDK e proxy server; virtual keys, budget, rate limit, spend tracking, load balancing, fallback/retry, auto-router, guardrail, observability, admin dashboard; MCP Gateway e A2A; integrazione con harness (Claude Code, Codex, OpenCode, Pi) via proxy.
- **Orchestrazione e multi-agent:** non è un orchestratore; espone agenti A2A e tool MCP come endpoint unificati. Multi-key/multi-deployment: il Router bilancia più deployment dello stesso modello con chiavi diverse, con retry/fallback.
- **Strumenti, memoria, contesto:** nessun tool di coding o memoria d'agente; tool MCP e agenti A2A sono integrazioni; logging/tracing e callback verso observer esterni.
- **Provider:** 100+ (OpenAI, Anthropic, Gemini, Bedrock, Azure, Vertex, vLLM, Nvidia, OpenRouter, ecc.), formati OpenAI o nativi.
- **Estensibilità:** callback, guardrail, router, MCP, A2A, configurazione proxy; funzioni enterprise a pagamento.
- **Workflow:** nessun engine di workflow.
- **Forza / limiti:** riferimento diretto per pool di chiavi, routing, budget e costi; maturo e diffuso; disaccoppia l'app dai provider. Limiti: infrastruttura, non prodotto; latenza e operations aggiuntive; parte delle funzioni è enterprise; non risolve multi-agent, workflow o UX.
- **Maturità:** stabile, rilasci molto frequenti. Fonti (consultate 2026-12-20): [repo](https://github.com/BerriAI/litellm), [README](https://github.com/BerriAI/litellm/blob/main/README.md), [LICENSE](https://github.com/BerriAI/litellm/blob/main/LICENSE), [PyPI](https://pypi.org/project/litellm/).

#### 3.5.2 Temporal
- **Tipo e licenza:** piattaforma di **durable execution** per workflow e attività; **MIT**. Release server **v1.33.0** (17 dicembre 2026).
- **Funzioni e architettura:** Temporal Service (self-host o Cloud), worker e SDK (Go, Java, .NET, Python, TypeScript, PHP, Ruby, Rust), workflow deterministici, attività per effetti collaterali, Event History come sorgente di verità; task queue, timer, retry, signal/query/update, child workflow, Nexus.
- **Orchestrazione e multi-agent:** non è un framework d'agente; supporta loop agente long-running, isolamento per worker/task queue, child workflow e pattern "agente come workflow". Durable AI documenta pattern per agenti, memoria, gateway MCP e agent gateway.
- **Strumenti, memoria, contesto:** nessun tool LLM o memoria nativi; integrazioni e cookbook per pattern AI; lo stato è nei workflow/attività e nell'Event History.
- **Provider:** nessuno; è agnostico rispetto al modello e al provider.
- **Estensibilità:** SDK, interceptor, Nexus, worker custom, integrazioni; forte observability/audit tramite history e Web UI.
- **Workflow:** il core: workflow durevoli, riprendibili dopo crash, attese lunghe e approvazioni umane; non un editor visuale.
- **Forza / limiti:** affidabilità e recupero eccellenti per task lunghi e HITL; audit e replay; maturo. Limiti: complessità operativa (server, worker, determinismo, versioning), overkill per workflow locali semplici, nessuna UX d'agente; curva di apprendimento.
- **Maturità:** stabile; pattern Durable AI in evoluzione. Fonti (consultate 2026-12-20): [repo](https://github.com/temporalio/temporal), [workflows](https://docs.temporal.io/workflows), [Durable AI](https://docs.temporal.io/ai), [durable execution](https://docs.temporal.io/durable-execution).

## 4. Tabella comparativa sintetica

Legenda: **n.v.** = non verificato; **n.d.** = non documentato; **exp.** = sperimentale; **Sì** = disponibilità documentata, non parità di funzioni. Le licenze sono quelle del progetto/repository; i servizi cloud e le edizioni enterprise possono avere termini separati.

| Progetto | Categoria | Licenza | Multi-provider | Multi-agent | Workflow | Estensibilità | Client / OS | Maturità |
|---|---|---|---|---|---|---|---|---|
| **Claude Code** | Harness coding | Proprietaria | No (solo Claude) | Subagenti; team exp. | Workflow JS, routine | Skill, plugin, MCP, hook, SDK | CLI, IDE, desktop, web/mobile | Stabile; team exp. |
| **Codex** | Harness coding | Apache-2.0 (CLI) | Sì (OpenAI + custom/OSS) | Subagenti | Automations, cloud | Skill, plugin, MCP, SDK | CLI, IDE, desktop, cloud | Stabile |
| **Cline** | Harness + SDK | Apache-2.0 (JetBrains chiuso) | Sì (ampio) | Team (CLI/SDK); subagenti | Plan/Act, schedule | MCP, plugin SDK, skill | IDE, CLI, desktop mac/Win | Stabile; team per superficie |
| **OpenCode** | Harness coding | MIT | Sì (models.dev + custom) | Subagenti | No | Plugin, skill, MCP, API | TUI, desktop beta, web, Docker | Stabile; desktop beta |
| **Continue** | Harness IDE | Apache-2.0 | Sì | No | No | MCP, regole, config | VS Code, JetBrains, CLI | EOL/read-only |
| **Aider** | Harness CLI | Apache-2.0 | Sì (ampio) | No (architect+editor) | No | Config, script; MCP n.d. | CLI | Stabile; attività ridotta |
| **Open Interpreter** | Harness CLI | Apache-2.0 | Sì (low-cost + OpenAI-compat) | Subagenti | No (exec/ACP) | MCP, skill, hook, ACP, harness | CLI, ACP, web chat | Early 0.0.x |
| **OpenHands** | Piattaforma self-host | MIT | Sì (LiteLLM/ACP) | Projects exp.; TaskToolSet | Automations | Skill, plugin, MCP, ACP, SDK | Web; desktop preview; no Android | Stabile; Projects exp. |
| **Goose** | Agente self-host | Apache-2.0 | Sì (85+) | Subagenti; subricette | Ricette | MCP, skill, plugin, hook, ACP | Desktop Linux/mac/Win, CLI | Stabile; oi-kit alpha |
| **LangGraph** | Framework | MIT | Sì (via LangChain) | Pattern su grafo | Sì (grafo) | Nodi, subgraph, store; MCP beta | Libreria/Agent Server | Stabile; MCP beta |
| **CrewAI** | Framework | MIT | Sì (SDK nativi) | Crews | Flows | Tool, MCP, A2A, memoria | Libreria Python | Stabile |
| **AutoGen** | Framework | MIT codice / CC-BY-4.0 doc | Sì (client) | Team AgentChat | Team/Studio | Tool, MCP, Studio | Python/.NET/Studio | Archiviato |
| **MAF** | Framework | MIT | Sì | Workflow multi-agente | Sì (grafo) | Middleware, skill, A2A/MCP, DevUI | Python/.NET/Go | Stabile; Labs exp. |
| **n8n** | Workflow + agenti | Fair-code (SUL) | Sì | Workflow + agenti | Sì (canvas) | 1500+ nodi, MCP, skill, agenti | Web/self-host | Stabile; Agents Preview |
| **Dify** | Piattaforma LLM/app | Apache 2.0 modificato | Sì (marketplace) | Agent node/workflow | Sì (canvas) | Plugin, MCP, RAG, external agent | Web/API/self-host | Stabile; licenza non OSI |
| **Flowise** | Visual builder | Apache-2.0 core + enterprise | n.v. | n.v. | Canvas | Nodi/componenti | Web/self-host | EOL/archiviato |
| **LiteLLM** | Gateway/SDK | MIT + enterprise | Sì (100+) | No (A2A/MCP) | No | Callback, guardrail, router | SDK/proxy | Stabile |
| **Temporal** | Durable execution | MIT | N/A | No (workflow/worker) | Sì (durable) | SDK, Nexus, worker | Server + SDK | Stabile |

**Lettura della tabella.** Solo Claude Code è monocultura di modello; Codex è il più aperto tra i grandi harness (custom provider + OSS locale), ma il valore cloud/plugin resta OpenAI. Il multi-agent "vero" (team persistente) è oggi una nicchia: Cline lo offre con limiti di superficie, Claude Code e OpenHands lo tengono sperimentale. Il workflow visuale è maturo in n8n/Dify, ma entrambi hanno licenze Non-OSI e nessun client desktop/Android nativo. La durabilità seria sta in LangGraph/Temporal, non nei canvas.

## 5. Gap e opportunità differenzianti per mYagent

1. **Un unico ambiente self-hosted su desktop + Android, con accesso remoto sicuro.** Nessun profilo unisce backend locale persistente, client desktop nativo Fedora, client Android nativo e accesso remoto senza cloud. OpenHands è web-first con desktop in preview; Cline è hub-spoke locale ma senza Android e con desktop solo macOS/Windows; Goose è desktop/CLI senza Android; Claude Code ha mobile/Remote Control ma è proprietario e cloud; Codex è cloud/OpenAI. **Opportunità:** sessione autorevole sul server, pairing dispositivo, tailnet (cfr. [tecnologie e piattaforme](./technology-and-platforms.md)), notifiche e approvazioni native su Android. È il gap più difendibile.
2. **Pool multi-provider e multi-key nativo, con quota consapevole.** Molti harness espongono una chiave per provider o delegano a un gateway. LiteLLM dimostra il valore di routing, budget, cooldown e fallback; Dify consente più credenziali per provider; OpenHands usa LiteLLM. **Opportunità:** pool con `quota_group`, priorità/sticky, circuit breaker, failover pre-stream, budget per task/agente, ledger costi e audit, con chiavi solo nel backend. Attenzione: più chiavi non moltiplicano la quota dello stesso account/organizzazione; il vantaggio è disponibilità, isolamento e controllo, non capacità (cfr. [provider e credenziali](./providers-and-credentials.md)).
3. **Multi-agent controllato, con budget, file ownership e supervisione mobile.** I team esistono ma sono o sperimentali (Claude Code, OpenHands Projects) o limitati a certe superfici (Cline). Il mercato premia i subagenti, non le reti di agenti che chiacchierano. **Opportunità:** coordinatore + task board + mailbox + mission log persistente + budget per team/agente + partizione dei file/worktree + approvazioni da desktop e Android + resume. Il differenziatore è la **governance**, non il numero di agenti.
4. **Workflow durevole e agentico, non canvas-first.** n8n e Dify hanno canvas forti ma licenze Non-OSI, stack pesanti, nessun client nativo; Flowise è EOL; Goose ha ricette YAML; Temporal e LangGraph hanno la durabilità ma non il prodotto. **Opportunità:** workflow come codice/YAML + visualizzazione opzionale, run ledger, checkpoint, HITL, retry e trigger, con lo stesso runtime dell'agente. Il workflow non deve essere un prodotto separato.
5. **Layer di portabilità neutro per skill, plugin e agenti esterni.** Claude Code è il posto dove nascono le skill, ma i suoi plugin includono componenti non portabili (hook, mod, binari, comandi) e la licenza è proprietaria. Codex ha la sua directory plugin; Cline e OpenCode hanno SDK/plugin propri. **Opportunità:** import del sottoinsieme standard (Agent Skills + MCP + `AGENTS.md`) con matrice di compatibilità esplicita, poi adattatori per hook/plugin; facciata ACP per usare agenti esterni (Claude Code, Codex, OpenCode, Goose) come "backend" opzionali, come fa OpenHands. È un moltiplicatore di valore, non una promessa di compatibilità totale (cfr. [estendibilità e protocolli](./extensibility-and-protocols.md)).
6. **Fiducia, privacy e autonomia graduata.** Self-host, modelli locali, keyring, audit, sandbox e approvazioni sono richiesti da utenti tecnici e ambienti regolati. Claude Code e Codex sono forti ma cloud/vendor; Goose e OpenHands sono open ma parziali su mobile e multi-key. **Opportunità:** default sicuri (rete off, workspace-write, approvazioni), modalità di autonomia esplicite, audit log, nessun segreto sui client, supply chain di skill/plugin firmata. Da non vendere come "sandbox = sicurezza": anche Claude Code avverte che la sandbox non è un confine di sicurezza contro un repository malevolo.
7. **Cosa NON è un gap:** la qualità pura del coding agent (Claude Code, Codex, Cline, OpenCode, OpenHands sono avanti e lo restano), la canvas visuale (n8n/Dify/Flowise l'hanno già), il numero di provider (LiteLLM ne ha 100+), il RAG generico (Dify). Entrare in queste aree in modo frontale significa spendere il budget contro incumbent e perdere. mYagent deve integrarle o differenziarsi su controllo, dispositivi, governance e portabilità.

## 6. Idee da adottare e idee da evitare

### 6.1 Da adottare
1. **Server autorevole + client sottili (hub-spoke/ACP).** Sessioni, stato, code di eventi e approvazioni vivono sul backend; desktop e Android si riconnettono e riprendono. Riferimenti: Cline hub-spoke, OpenHands Agent Server, OpenCode server API, Goose ACP.
2. **Skill e istruzioni progressive.** `AGENTS.md` per il progetto, Agent Skills per procedure riusabili, MCP per i tool; caricare solo descrizioni e corpo quando serve. Riferimenti: Claude Code, Codex, Goose, OpenHands, OpenCode; Cline per skill/MCP.
3. **Plugin come unità di distribuzione, non come runtime.** Manifest + permessi + versioni + firma; il runtime mYagent resta il confine di fiducia. Riferimenti: Claude Code plugin, Cline SDK plugin, OpenCode plugin.
4. **Pool di chiavi e routing con semantica LiteLLM.** `quota_group`, lease/token bucket, cooldown, circuit breaker, `Retry-After`, failover solo prima del primo token, budget e ledger; valutare LiteLLM come gateway opzionale, non come dipendenza obbligatoria dell'MVP.
5. **Durabilità a livello di run e task.** Checkpoint, resume, HITL, retry per step, event log; LangGraph/Temporal come modelli concettuali, senza adottare subito un server Temporal nel MVP.
6. **Subagenti per isolare il contesto, non per moltiplicare il caos.** Contesto separato, riassunto al main, modello/effort per subagente, worktree per file; i dynamic workflow di Claude Code mostrano il valore di spostare il piano in codice.
7. **Team con coordinatore + task board + mailbox + mission log.** Modello Cline; stato persistente, ripresa, budget per team, file ownership, approvazioni. Claude Code e OpenHands insegnano anche i limiti: team costosi, conflitti e comportamento sperimentale.
8. **Sicurezza e autonomia graduata.** Modalità read-only/ask/auto/autonomo, regole per tool, sandbox OS/container, rete off di default, approvazioni sensibili, audit; attenzione a hook e MCP locali che girano fuori sandbox.
9. **Observability e costi per run, agente, chiave e modello.** Token, costo, latenza, errori, retry, trace; OpenTelemetry; viste desktop e mobile. Riferimenti: LiteLLM, Cline, OpenHands, Dify, MAF.
10. **Workflow come codice + template.** YAML/JSON con parametri, subricette, retry, output strutturato, trigger; visualizzazione e canvas solo dopo che il motore è stabile. Riferimenti: Goose recipes, n8n/Dify per UX, Temporal per durabilità.

### 6.2 Da evitare
1. **Canvas-first / low-code come prodotto principale.** Flowise è EOL e i suoi fondatori citano il limite del low-code rigido; n8n/Dify sono forti ma pesanti e Non-OSI. mYagent deve essere runtime + control plane, con canvas opzionale.
2. **Rincorsa frontale ai coding agent.** Claude Code, Codex, Cline, OpenCode e OpenHands hanno anni di vantaggio e team dedicati; mYagent deve collaborare (ACP/import) o differenziarsi, non competere sul benchmark di coding.
3. **Promettere compatibilità totale con i plugin Claude Code.** Hook, mod, binari, comandi e campi proprietari non sono portabili; il sottoinsieme standard è un'altra cosa. Dichiarare una matrice di compatibilità e testarla.
4. **Team liberi senza coordinatore, budget o ownership.** Claude Code documenta costi token, conflitti di file e limiti di shutdown; OpenHands Projects è sperimentale. Un "sciame" senza ledger è un modo per bruciare budget e corrompere il workspace.
5. **Autonomia senza approvazioni.** Un agente che esegue shell/plugin/hook senza conferme è un rischio supply chain; la sandbox non è un confine di sicurezza contro un repository ostile. Default sicuri e trust esplicito.
6. **Caricare tutti i tool, skill e server MCP nel contesto.** I plugin Claude Code hanno un costo di contesto anche quando non li usi; usare progressive disclosure, tool search e connessioni MCP lazy.
7. **Chiavi in configurazione, log, prompt o client.** Multi-key solo se il backend custodisce i segreti; niente chiavi su Android, nessun `base_url` modificabile da plugin, nessun segreto nei crash dump. Evitare anche l'illusione che più chiavi = più quota.
8. **Lock-in su un framework o su un formato di plugin.** AutoGen è archiviato, Continue è read-only, Flowise è EOL, Aider ha rallentato. Isolare orchestratore, workflow engine, provider adapter e formato skill dietro interfacce stabili.
9. **Copiare codice da n8n, Dify o Flowise senza rispettarne le licenze.** SUL/fair-code, Apache modificato con vincoli multi-tenant/logo e licenze enterprise non sono equivalenti a MIT/Apache-2.0 per un prodotto distribuito.
10. **Android come desktop compresso o aggiunta tardiva.** Se il protocollo, le sessioni, le approvazioni e le notifiche non sono progettati per il mobile, il client Android diventa un fork. Il backend e il contratto API vanno prima.
11. **Marketplace e workflow visuale nell'MVP.** Sono moltiplicatori di complessità e superficie d'attacco; prima servono loop agente, sicurezza, pool chiavi, sessione e ripresa affidabili.

## 7. Implicazioni per l'MVP

Coerente con la roadmap del brief (Fase 4 desktop/backend, Fase 5 runtime agentico, Fase 6 plugin/skill/workflow, Fase 7 multi-agent, Fase 8 Android) e con le scelte di [tecnologie e piattaforme](./technology-and-platforms.md).

| Area | MVP (Fasi 4–5) | Rimandato | Evidenza competitiva |
|---|---|---|---|
| **Server e sessioni** | Backend FastAPI come servizio autonomo; sessione autorevole, SSE/REST, OpenAPI; sopravvivenza alla chiusura della UI; auth e pairing; contratto ACP-ready | Multi-utente/RBAC, cloud, sync multi-server | Cline hub-spoke; OpenHands Agent Server; OpenCode API server |
| **Provider e chiavi** | Adapter nativi per provider principali, keyring OS, `quota_group`, priorità/sticky, cooldown, circuit breaker, failover pre-stream, budget, ledger costi; LiteLLM solo opzionale | Lease distribuiti, budget per team, KMS, routing cross-provider avanzato | LiteLLM Router; Dify multi-key; [provider e credenziali](./providers-and-credentials.md) |
| **Runtime agente** | Loop singolo agente con planning, tool (fs/shell/HTTP), approvazioni, sandbox, cancellazione, retry, resume, log e costi; import Agent Skills, `AGENTS.md`, client MCP | Team UI, workflow visuale, marketplace, agenti esterni ACP | Claude Code, Codex, OpenHands, Goose, Cline, OpenCode |
| **Client** | Desktop Tauri completo (chat, cronologia, tool call, approvazioni, costi, log); notifiche native; stato connessione | Parità Android, editor visuale workflow, pannelli team | Cline desktop; Goose desktop; OpenHands Canvas |
| **Multi-agent** | Predisporre modello dati (run, task, agent, message, budget); eventualmente subagenti single-level in Fase 5/6 | Coordinatore + board + mailbox, team ricorrenti | Cline Agent Teams; Claude Agent Teams; OpenHands Projects; LangGraph/CrewAI |
| **Workflow** | Modello run/task/checkpoint; esecuzione sequenziale con approvazioni e retry; nessun editor | YAML/DAG, trigger, subricette, canvas, scheduling avanzato | Goose recipes; n8n/Dify; LangGraph/Temporal |
| **Estensibilità** | Skill standard + `AGENTS.md` + MCP; import con report di compatibilità; plugin nativi con permessi | Import plugin Claude, hook sandboxed, marketplace firmato, A2A | Claude Code/Codex skills; [estendibilità e protocolli](./extensibility-and-protocols.md) |
| **Agenti esterni** | Non nell'MVP; valutare ACP come facciata in Fase 6/7 | Orchestrazione di Claude Code/Codex/OpenCode tramite ACP | OpenHands Agent Canvas; Goose/Open Interpreter ACP |

**Gate misurabili prima di dichiarare MVP:** (1) failover pre-stream e rotazione chiavi senza perdita di contesto né leak; (2) nessun segreto in log/config/client; (3) test di prompt injection/tool abuse e tentativo di uscita dalla sandbox; (4) crash del backend e ripresa della sessione/attività; (5) due client (desktop + thin Android) sulla stessa sessione; (6) accuratezza del ledger costi rispetto ai dati del provider; (7) test di compatibilità su un corpus di skill Agent Skills; (8) installazione Fedora, notifiche e pairing remoto.

**Non nell'MVP:** editor visuale di workflow, team multi-agente completo, marketplace, import di plugin Claude, agenti esterni ACP, parità Android, multi-utente. Ognuna di queste aree ha un riferimento forte in un concorrente, ma aggiungerle prima del loop agente e del pool chiavi ripeterebbe l'errore di partire dalla vetrina invece che dal motore.

## 8. Limiti dell'analisi e dati non verificati

- **Snapshot datato:** versioni e funzioni cambiano in settimane (Claude Code, Codex, OpenCode, Cline, n8n rilasciano molto spesso); le etichette "sperimentale/preview" possono decadere o cambiare. Le date di consultazione sono il 2026-12-20.
- **Flowise:** documentazione ufficiale non raggiungibile (DNS) e prodotto archiviato; dettagli su multi-agent, provider e memoria **non verificati**. Le conclusioni si basano su README, LICENSE e annuncio di EOL.
- **Funzioni non testate:** non ho eseguito i prodotti, non ho testato failover multi-key di Dify/OpenCode/OpenHands, compatibilità reale delle skill Claude in Codex/Cline/OpenCode, né resa di ACP tra client diversi. Dove non c'è documentazione esplicita ho scritto "non risulta/non documentato", non "non esiste".
- **Licenze:** verificate sui file di licenza; non è un parere legale. AutoGen ha codice MIT e documentazione CC-BY-4.0; n8n (SUL), Dify (Apache modificato) e Flowise (core + enterprise) non sono OSI e vanno rivisti con attenzione prima di riusare codice. Claude Code e i servizi cloud/enterprise hanno termini separati.
- **Prestazioni e sicurezza:** nessun benchmark comparativo né audit; le affermazioni su sandbox, token e costi sono qualitative o dichiarate dai vendor. Le prestazioni di Tauri/WebKitGTK, Android e backend vanno misurate in POC.
- **Roadmap:** non sono state incluse promesse non verificate; le funzioni "in arrivo" citate dai vendor (es. nuove capacità di agenti/cloud) non sono state conteggiate come disponibili.
- **Perimetro:** non copre Gemini CLI/Antigravity, IDE commerciali (Cursor/Windsurf), piattaforme cloud proprietarie, prodotti enterprise cinesi o framework accademici; non copre prezzi o quote dei provider (rimando a [provider e credenziali](./providers-and-credentials.md)).
