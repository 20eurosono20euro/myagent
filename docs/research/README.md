# Ricerca mYagent — indice e sintesi

**Data di riferimento e consultazione fonti:** 20 dicembre 2026.
Ogni documento cita URL ufficiali e segna come "non verificato" ciò che non è
stato confermato. Le versioni dei prodotti cambiano rapidamente: questo è uno
snapshot, non una verità permanente. Nessun benchmark è stato eseguito; nessuna
analisi legale vincolante è stata prodotta.

| Documento | Contenuto | Righe |
|---|---|---|
| [`competitive-landscape.md`](competitive-landscape.md) | 18 progetti: Claude Code, Codex, OpenHands, LangGraph, AutoGen, CrewAI, n8n, Dify, Flowise, Continue, Aider, Open Interpreter + Goose, Cline, OpenCode, Microsoft Agent Framework, LiteLLM, Temporal. Funzioni, architettura, licenze, gap. | 341 |
| [`extensibility-and-protocols.md`](extensibility-and-protocols.md) | MCP (revisione 2026-07-28/dual-era), Agent Skills, plugin e hook Claude Code, A2A, ACP, AGENTS.md, formato nativo e matrice di compatibilità. | 438 |
| [`providers-and-credentials.md`](providers-and-credentials.md) | Provider e API, capability, quote condivise, adapter, pool multi-chiave, errori/streaming, vault e keyring, schema/API. | 400 |
| [`technology-and-platforms.md`](technology-and-platforms.md) | Tauri/Electron/Qt/Flutter, FastAPI/Axum, SQLite/Postgres, Android, packaging, Tailscale/WireGuard, CI/CD, matrice OS, rischi. | 298 |
| [`apicluster-analysis.md`](apicluster-analysis.md) | Analisi del repository locale `apicluster`: architettura, pool, sicurezza, licenza MIT, ciò che riusare e ciò che riscrivere. | 186 |
| [`deskdive-v0.2.0.md`](deskdive-v0.2.0.md) | DeskDive v0.2.0: computer use desktop nativo, tool MCP, gate distruttivo locale, limiti Wayland, licenza e collocazione come obiettivo post-1.0. | 112 |
| [`agent-feature-adoption.md`](agent-feature-adoption.md) | Pattern dai competitor da adottare: Plan & Act, checkpoint/rewind, subagenti, limiti dichiarati e ordine di adozione per mYagent. | 93 |
| [`ui-ia-audit.md`](ui-ia-audit.md) | Audit IA della UI: Home come inbox, sidebar, conversazioni vs attività, cose da nascondere, 3 decisioni aperte. | 113 |
| [`ui-copy-audit.md`](ui-copy-audit.md) | Audit della copy italiana: glossario, guida di voce, 46 stringhe prima→dopo, stringhe da eliminare. | 159 |
| [`team-design.md`](team-design.md) | Progetto del team multi-agente M-01: modello dati, orchestrazione, mailbox, budget, sicurezza, piano a fette. | 120 |
| [`workflow-engine-design.md`](workflow-engine-design.md) | Progetto del motore workflow v1: run/nodi persistenti, semantica nodi, variabili, approvazioni, budget, eventi, piano a fette. | 115 |
| [`dsh-permission-modes.md`](dsh-permission-modes.md) | Ricerca su DSH (0.2.3-alpha.3): preset read-only/workspace-write/danger-full-access/auto, approval ask/never, Auto review (rischio, JSON, fail-closed), limiti. | 87 |
| [`permission-modes-alternatives.md`](permission-modes-alternatives.md) | Confronto con Claude Code, Codex CLI, OpenCode, Aider: cosa adottare oltre a DSH, cosa evitare, fonti. | 84 |
| [`permission-modes-ux.md`](permission-modes-ux.md) | UX/API delle modalità di permesso in mYagent: etichette, dove si scelgono, stati, copy, accessibilità. | 96 |
| [`myagent-permission-modes-design.md`](myagent-permission-modes-design.md) | Progetto implementabile per mYagent: set modalità, mapping policy/sandbox, auto-review, API, test, fette. | 86 |
| [`api-conformance.md`](api-conformance.md) | Confronto OpenAPI vs implementazione: 78 operazioni presenti, 80 mancanti, drift di status/header/idempotenza/schema, blocchi UI, prossimi passi. | 477 |
| [`ui-slop-audit.md`](ui-slop-audit.md) | Audit visivo anti-AI-slop: numeri misurati su 4 schermate, proposte P0–P2, home e conversazione target. | 152 |
| [`ui-interaction-audit.md`](ui-interaction-audit.md) | Audit interazioni e onestà: 62 controlli, falsi affordance, focus, stato perso, rumore demo, 5 azioni da sistemare. | 126 |
| [`ui-deadcode-audit.md`](ui-deadcode-audit.md) | Audit codice morto e CSS: 4 componenti orfani, 563 righe TS/TSX, 146 regole CSS morte, piano di pulizia e bundle. | 126 |
| [`ui-a11y-audit.md`](ui-a11y-audit.md) | Audit accessibilità: contrasto calcolato, focus, tastiera, target, overflow, problemi P0. | 93 |
| [`security-audit.md`](security-audit.md) | Audit sicurezza backend: 16 findings con prove (root progetto arbitraria, git config, redazione, cancel, checkpoint). | 497 |
| [`ui-final-audit.md`](ui-final-audit.md) | Audit finale dopo il de-slop: numeri prima→dopo, problemi residui (copy, CSS, dettagli mobile), top 3 next step. | 86 |
| [`ui-a11y-postfix.md`](ui-a11y-postfix.md) | Verifica accessibilità dopo le fix: finding risolti/parziali/regressioni e priorità residue. | 52 |
| [`ui-round2-critique.md`](ui-round2-critique.md) | Critica indipendente round 2: perché la UI leggeva come AI-generated, limiti della direzione chat-first, wireframe e raccomandazioni. | 108 |
| [`ui-round2-ux.md`](ui-round2-ux.md) | Review UX round 2: primo avvio, onestà degli esempi, flussi, copy, test dei 5 secondi, priorità. | 96 |
| [`ui-round2-final.md`](ui-round2-final.md) | Verifica indipendente finale round 2: misure, flussi Playwright, residui di onestà/copy, confronto con le critiche. | 81 |
| [`harness-infrastructure-notes.md`](harness-infrastructure-notes.md) | Pattern di infrastruttura da DeepSeek Harness e Hermes (gitattributes, template, CI, gate locale, actionlint): cosa adotta mYagent (batch 4) e cosa scarta. | 110 |

## 1. Sintesi per decisioni

### Mercato e posizionamento

- I concorrenti si dividono in harness di coding, piattaforme self-hosted,
  framework di orchestrazione, piattaforme visuali e infrastruttura. mYagent
  attraversa queste categorie: **il rischio è la dispersione**, la nicchia è
  l'integrazione governata.
- Convergenza su **MCP**, **Agent Skills**, **AGENTS.md** e, in prospettiva,
  **ACP**. I plugin restano frammentati e spesso proprietari.
- La combinazione *backend locale persistente + desktop Fedora + Android +
  accesso remoto + pool multi-chiave + team governati + workflow* non è coperta
  da nessuno dei 18 profili. OpenHands e Cline sono i riferimenti architetturali
  più vicini; Goose/OpenCode per l'agente locale; LiteLLM per il routing; Temporal
  per la durabilità.
- **Multi-provider è comune, multi-key nativo no.** Più chiavi non aumentano la
  quota dello stesso progetto/organizzazione: servono `quota_group`, budget e
  disponibilità, non illusioni di capacità.
- I **subagenti** sono maturi; i team persistenti sono rari/sperimentali e
  costosi. Il valore per mYagent è la governance (coordinatore, task board,
  mailbox, budget, ownership dei file), non il numero di agenti.
- **Workflow canvas-first non basta**: Flowise è stata archiviata (2026), AutoGen
  sostituito da Microsoft Agent Framework, Continue è in modalità read-only e
  Aider ha rallentato. La durabilità e il codice/YAML sono più difendibili di
  una canvas rigida.
- **Da non fare**: rincorrere i coding agent sul loro terreno, promettere
  compatibilità totale, copiare licenze non OSI (n8n SUL, Dify modificata),
  team senza budget, autonomia senza approvazioni, chiavi sui client.

### Standard ed estensioni

- MCP corrente: revisione **2026-07-28** stateless (`server/discover`, niente
  sessioni/initialize, MRTR). I server esistenti possono essere legacy
  (≤ 2025-11-25): serve un client **dual-era**. HTTP+SSE è deprecato dal
  2025-03-26; SSE come framing di Streamable HTTP resta valido.
- Sicurezza MCP: tool poisoning, tool shadowing, rug pull, prompt injection,
  server locali compromessi. Servono consenso, pinning delle definizioni,
  validazione output, sandbox, segreti per-server, audit.
- Agent Skills: cartella con `SKILL.md`, frontmatter YAML, progressive disclosure.
  È il formato portabile; Claude Code è un superset con campi e sintassi non
  portabili.
- Plugin Claude Code: manifest opzionale `.claude-plugin/plugin.json`; include
  skill, comandi, agenti, hook, `.mcp.json`, binari. Gli hook (35 eventi) girano
  con pieni privilegi fuori sandbox e possono auto-approvare: in mYagent opt-in,
  sandbox, nessuna auto-approvazione.
- Formato nativo proposto: `myagent-plugin.yaml`, permessi default-deny, digest
  SHA-256 e firma Ed25519/Sigstore, lockfile, import `--dry-run`, nessun codice
  in-process nel MVP.

### Provider e credenziali

- "OpenAI-compatible" non è un contratto: Chat Completions è il minimo comune
  denominatore; Responses, strict tool calling, structured output, streaming
  usage ed embedding variano per provider e modello.
- Quote per organizzazione/progetto/account, non per chiave: obbligatorio un
  `quota_group` con tetto aggregato.
- Failover trasparente sicuro solo **prima del primo contenuto utile**. Dopo
  output consumato o tool eseguito, niente replay automatico.
- Vault: KEK nel keyring OS (o passphrase Argon2id in headless), DEK per segreto,
  AES-256-GCM; niente fallback silenzioso in chiaro. Client e plugin non vedono
  le provider key.
- Errori/streaming sono specifici per adapter (402/403/429/529/codici custom,
  errori SSE mid-stream). La classificazione deve stare nell'adapter.
- MVP: adapter OpenAI, Anthropic, DeepSeek, OpenAI-compatible, locali; pool con
  lease/token bucket/budget/cooldown/circuit breaker; audit e masking.

### Tecnologia e multipiattaforma

- **Desktop:** Tauri 2 + UI web. Electron come piano B se WebKitGTK non basta;
  Qt/Flutter non scelti per v1. Flatpak è un thin client, non l'agente locale
  completo (sandbox).
- **Backend:** FastAPI come servizio autonomo; POC PyInstaller per il packaging;
  alternativa Rust/Axum se il team è Rust-first o il peso del sidecar è eccessivo.
- **Dati/API:** SQLite WAL in v1; PostgreSQL per multi-utente; REST+SSE; OpenAPI
  3.1; client TS/Kotlin generati.
- **Android:** Kotlin + Compose; UnifiedPush/ntfy per F-Droid/self-host, FCM come
  flavor Play opzionale; Keystore; push per wake, non socket persistente.
- **Remoto:** Tailscale + Serve con auth applicativa, niente Funnel/port
  forwarding; Headscale o WireGuard self-hosted come alternative.
- **CI/CD:** matrix multi-OS, firme per piattaforma, SBOM CycloneDX/SPDX,
  attestazioni SLSA, presidio CRA. Le performance vanno misurate nella POC,
  non dedotte.

### apicluster

- Valido come **riferimento e sorgente di idee**: state machine del pool,
  affinità, reset, lease, pacing, test e disciplina CI. Licenza MIT.
- **Non** usarlo come dipendenza esterna o fork del core: manca cifratura a
  riposo, multi-utente, provider nativi, workflow, team; ha policy vendor
  intrecciate e un working tree non committato (56 M + 10 non tracciati, nessun
  tag v1.0.0).
- Riuso lieve consigliato: nucleo pool (~400–500 righe), `affinity`,
  `reset_schedule`, utility di masking/redazione/parse Retry-After, forse
  `toolcalls.py` come adapter opzionale. Il resto va riprogettato.
- Evitare: egress proxy per chiave/UA override (rischio ToS e incidente reale
  documentato), editor `.env` da web come vault, UI/console come codice.

## 2. Impatto sui documenti di progetto

Le scoperte sono già riflesse in:

- [Decision brief](../00-decision-brief.md) e [requisiti](../01-requirements.md);
- [architettura](../02-architecture.md) e [sicurezza](../03-security.md);
- [design system](../04-design-system.md), [roadmap](../05-roadmap.md) e
  [backlog](../06-initial-tasks.md);
- [contratto API](../api/contract.md) e [ADR](../adr/).

Decisioni che meritano attenzione nelle prossime fasi:

1. **ACP come facciata futura**: il confine client↔agente di mYagent è REST/SSE;
   ACP v1/v2 può diventare un'alternativa per editor/client di terzi. Non è
   nell'MVP; va tenuto come adapter, non come riscrittura del core.
2. **Dual-era MCP**: il design deve prevedere entrambe le ere dal primo client,
   anche se l'implementazione moderna completa arriva dopo.
3. **Cline hub-spoke** è un riferimento per sessione autorevole e client sottili;
   non copiare il modello di team (task board) senza budget e isolamento.
4. **LiteLLM/Temporal** restano opzionali: utili come gateway/scheduler in
   deployment avanzati, non come dipendenze obbligatorie del single-user.
5. **ACP/A2A e agenti esterni**: un'agente esterno (Claude Code, Codex, Goose)
   potrebbe essere eseguito come backend opzionale in una fase avanzata. Non è
   compatibilità nativa e non entra nell'MVP.

## 3. Limiti e aggiornamento

- Snapshot al 2026-12-20; niente benchmark; nessun audit di sicurezza dei
  prodotti esterni; niente parere legale.
- Flowise non è stata verificata oltre README/licenza/annuncio di EOL.
- Le funzioni "sperimentali" o "preview" possono cambiare in poche settimane.
- Prima di una decisione che dipende da una versione/API specifica, ricontrollare
  la fonte ufficiale e aggiornare il documento.
- La ricerca è stata svolta con subagent separati e verificata a campione; le
  affermazioni non confermabili sono marcate. Il documento di analisi di
  `apicluster` riflette il working tree locale, non un tag rilasciato.
