# mYagent

> **Agenti AI sotto il tuo controllo.** Ambiente di lavoro local-first con team di
> agenti, workflow, plugin/skill, provider multipli e più chiavi API, accessibile
> da desktop e Android attraverso un unico backend.

**mYagent è un agent harness open source**: possiede il ciclo agente, il contesto,
i provider, i tool, le policy, le sessioni, la memoria, i subagenti, i workflow,
i costi e l'audit. Il desktop, Android, i provider, MCP e i motori di computer
use sono capacità/client collegati all'harness, non il prodotto.

**Stato: Fase 1–3 completata, Fase 4 in corso.** `myagentd` ha un primo nucleo
funzionante (settings, SQLite/Alembic, vault, auth/pairing, provider adapter,
tool registry, policy, approvazioni, runtime agentico minimale, conversazioni,
SSE, usage, Auto Prompting v2 con loop annidati, Plan Review, checkpoint/rewind
del workspace, subagenti read-only, chiarimenti `ask`, streaming token-per-token
v1, verifier con evidenze reali, sandbox R2 con bubblewrap e `http.fetch` con allowlist) con test automatici. Il verifier è
`model_self_review` (stessa famiglia del modello, non indipendente), i task del
piano sono sequenziali, Plan Review non include ancora l'esplorazione read-only,
il rewind non annulla shell/rete/DB, i subagenti v1 sono sincroni/read-only e lo
streaming copre chat e agent da conversazione senza auto-prompt; OpenAI Chat,
Anthropic e fake usano streaming vero, Gemini/OpenAI Responses il fallback.
Sono stati aggiunti definizioni workflow YAML validate (CRUD; motore progettato,
non ancora eseguito), profili agente e team (CRUD/validazione; runtime team da
implementare), hardening di sicurezza (root di progetto, tool fs/git, redazione,
cancel, limiti API), CI backend su Python 3.12/3.13 e un'app Android con
onboarding e layer Ktor per health/pairing (testato con mock, non su dispositivo).
Dopo l'allineamento del contratto API (A1), il percorso desktop ha: il
**guscio Tauri 2 reale** (tray con stato e avvio/stop del servizio via
`systemctl --user` allowlistato, notifiche, autostart, single-instance, comandi
nativi di bootstrap/step-up/refresh/keyring, ADR-0024) e un **RPM Fedora**
con daemon in venv per-utente e unità `systemd --user` (verificato in container,
firma non ancora); la decisione sul flusso di autenticazione locale (ADR-0022);
il **client TypeScript generato** da OpenAPI con ApiClient, auth e stato di
connessione (B1); il **verifier indipendente configurabile** (C3); **backup e
ripristino** con API admin + CLI e test in directory pulita (B-11) e backup
automatico pre-migrazione con fail-safe (SVC-06); il ciclo di vita
`myagentd status/start/stop` con lock single-writer e unità systemd hardened
(B-14); endpoint del contratto ora implementati (`GET /commands`, `/workspace`,
`/projects/{id}/instructions`, `GET/PATCH /settings`); e la chiusura dei residui
di sicurezza C5 + batch 2 (redazione centralizzata, budget/token al provider,
limiti, ticket/cursore SSE, rewind con dirfd, segreti spezzati sui delta SSE,
pairing, DNS/SSRF provider, rate limit). Il progetto ha **fonte unica di
versione** (`VERSION`), **CI supply-chain** (azioni a SHA, `pip-audit`, SBOM
CycloneDX, license policy, job Android/Tauri), **Dependabot**, e un **workflow
di release** con runbook (RPM non firmato). Le schermate della UI non sono
ancora collegate al backend, ma la UI è onesta: default vuoto e `Non collegato`,
fixture solo dietro «Mostra esempi» con un marker unico. Restano da fare il
collegamento live della UI (B2/B3/C1/C2 lato UI/Muse), la firma dell'RPM/COPR,
screenshot/visual CI, il blocco su schema DB più nuovo e la release 0.1.
Il repository ha inoltre un gate locale unico (`make check-all`, hook
`.githooks/pre-commit` con `make hooks`), template issue/PR, `CODEOWNERS`,
`AGENTS.md` e CI con job `workflow-lint` (actionlint, YAML, collisioni di case).
Installazione su Fedora: [`docs/user/fedora-install.md`](docs/user/fedora-install.md);
processo di release: [`docs/release.md`](docs/release.md).
Home, Conversazioni, Provider e chiavi e Impostazioni > Utilizzo sono
un'anteprima React reale in stile "strumento, non vetrina": Home = nuova
conversazione con composer inline, chat a colonna singola, Utilizzo e Provider
come documenti, una sola tipografia (Inter), niente dashboard o azioni finte.
All'avvio le schermate mostrano stato vuoto e `Non collegato`; i dati di esempio
si attivano solo con «Mostra esempi» (sessionStorage `myagent.esempio`) e sono
segnalati dal marker `Modalità esempio: dati inventati.`.

![Anteprima della Home mYagent](docs/screenshots/01-dashboard-preview.png)

*Home desktop: nuova conversazione con composer inline e sidebar con
conversazioni di esempio, 1600×900. Nessun agente o provider è realmente
connesso in questa build. Altre schermate:
[Conversazioni](docs/screenshots/03-conversation-preview.png), [Provider e chiavi](docs/screenshots/04-providers-preview.png), [Impostazioni > Utilizzo](docs/screenshots/02-settings-usage-preview.png).*

## Perché mYagent

Non un altro chatbot. Un ambiente che combina, sotto policy e budget:

- **Server locale persistente + client sottili**: desktop e Android usano lo
  stesso workspace; le API key restano solo nel backend.
- **Pool multi-provider e multi-chiave**: più chiavi per provider, priorità,
  failover, budget, rate limit e `quota_group` consapevoli che le chiavi dello
  stesso progetto condividono spesso i limiti.
- **Autonomia graduata**: Manuale / Assistita / Autonoma decise da una policy
  engine, non da un prompt; approvazioni legate all'hash dell'azione.
- **Auto Prompting v2 e loop annidati**: piano strutturato, prompt interni per
  attività, verifica e replan; loop round → task → tool con budget, checkpoint e
  verifica onesta (`verified` solo con evidenza).
- **Plan Review**: il piano iniziale si ferma prima di ogni task/tool; si può
  modificare con versione e approvare; le approvazioni dei tool restano
  separate. Ispirato a Cline Plan & Act, Aider e OpenCode.
- **Checkpoint workspace e rewind**: snapshot ombra dei file, confronto,
  ripristino esplicito e audit; il Git dell'utente resta intatto. Ispirato a
  Claude Code, Cline e OpenCode; limiti dichiarati (non annulla shell/rete/DB).
- **Subagenti isolati**: delega read-only a un run figlio con contesto separato,
  budget aggregato e report; ispirata a Codex/OpenCode. Background/parallelo,
  R2+ e team persistente arrivano dopo.
- **Streaming e verifica**: testo in delta reali via SSE per chat e agent
  semplici; il verifier `model_self_review` riceve evidenze reali (`file`,
  `command`) e non può dichiarare `verified` senza di esse.
- **Modalità di permesso** (da DeepSeek Harness): `read-only`, `workspace-write`
  (default), `danger-full-access`, `auto-review`; ognuna lega sandbox, approvazioni
  e review. In `auto-review` un revisore LLM controlla le azioni con effetti prima
  di eseguirle; se nega decide l'utente, se fallisce l'azione non parte. Vedi
  [`docs/research/dsh-permission-modes.md`](docs/research/dsh-permission-modes.md) e
  [`docs/api/contract.md`](docs/api/contract.md) §7.5.
- **Sandbox R2**: in autonomia, shell solo con allowlist e bubblewrap; sistema in
  sola lettura, root progetto in scrittura, niente rete. Solo Linux in questa fetta.
- **Rete controllata**: `http.fetch` in classe R3, allowlist di domini, SSRF via
  DNS, redirect non seguiti, contenuto non fidato e query omessa da log/audit.
- **Team di agenti governati**: coordinatore, task DAG, mailbox, contesti
  separati, budget e ownership dei file. Oggi esistono profili agente e team
  validati/versionati (M-01 parte 1); orchestratore, board e mailbox sono
  progettati in `docs/research/team-design.md`.
- **Workflow durevoli**: YAML versionato e testabile, con checkpoint, retry,
  approvazioni e scheduler; editor visuale solo quando il motore è stabile. Oggi
  sono implementati CRUD e validazione statica (DAG v1), senza esecuzione.
- **Estensibilità aperta**: MCP dual-era, Agent Skills, `AGENTS.md`, import di
  skill/plugin Claude con report di compatibilità, manifest nativo con permessi
  default-deny.

## Documentazione

| Area | Documento |
|---|---|
| Decisioni in una pagina | [Decision brief](docs/00-decision-brief.md) |
| Requisiti funzionali e non funzionali | [Requisiti](docs/01-requirements.md) |
| Architettura, provider, runtime, team, workflow, multipiattaforma | [Architettura](docs/02-architecture.md) |
| Sicurezza, autonomia, segreti, prompt injection | [Sicurezza](docs/03-security.md) |
| Design system, logo, token, schermate | [Design system](docs/04-design-system.md) |
| Fasi, stime relative, milestone, rischi | [Roadmap](docs/05-roadmap.md) |
| Primi task implementativi | [Backlog](docs/06-initial-tasks.md) |
| Valutazione funzionalità aggiuntive | [Features](docs/features-evaluation.md) |
| Contratto API e eventi SSE | [API contract](docs/api/contract.md) / [OpenAPI](docs/api/openapi.yaml) |
| Design mobile Android | [Specifica Android](docs/design/android.md) |
| Backend `myagentd` | [README backend](services/myagentd/README.md) |
| Decisioni architetturali | [ADR](docs/adr/) |
| Ricerca con fonti datate e analisi apicluster | [Ricerca](docs/research/README.md) |
| Pattern dai competitor: Plan & Act, checkpoint, subagenti | [Adoption](docs/research/agent-feature-adoption.md) |

**Obiettivo ultimo dichiarato (post-1.0):** computer use desktop — osservare lo
schermo e usare mouse/tastiera con HUD, takeover umano, stop e conferma locale
delle azioni distruttive. È la Fase 11, non entra in 0.1/1.0; l'analisi di
[DeskDive v0.2.0](docs/research/deskdive-v0.2.0.md) e l'[ADR-0014](docs/adr/0014-computer-use-late.md)
ne fissano confini e rischi. mYagent resta l'harness: DeskDive sarebbe solo un
motore di cattura/input sostituibile.

## Anteprima UI

Requisiti: Node.js 22+, pnpm, un browser Chromium/Firefox.

```bash
pnpm install
pnpm dev            # http://127.0.0.1:5173
# oppure build di produzione:
pnpm build
pnpm preview        # http://127.0.0.1:4173
```

Test e verifica:

```bash
pnpm typecheck
pnpm test
pnpm build
# con la preview attiva su 4173 e Chromium installato:
CHROMIUM_PATH=/usr/bin/chromium-browser pnpm screenshot
CHROMIUM_PATH=/usr/bin/chromium-browser pnpm screenshot:usage
CHROMIUM_PATH=/usr/bin/chromium-browser pnpm screenshot:conversation
```

### Impostazioni > Usage

![Impostazioni, sezione Usage](docs/screenshots/02-settings-usage-preview.png)

*Usage è dentro Impostazioni, non nella schermata principale: KPI, andamento
stacked per modello, mix, cache e tabella per modello. Filtro periodo 7g/30g/90g
e dati dimostrativi dichiarati; 1600×1200.*

### Conversazione

![Conversazione, anteprima](docs/screenshots/03-conversation-preview.png)

*Chat a colonna singola: messaggi, tool call espandibili e composer. Niente
pannelli di budget/loop/permessi inventati né controlli di pausa finti; l'invio
resta locale all'anteprima; 1600×1000.*

Le schermate sono in [`apps/desktop`](apps/desktop). Il logo è sostituibile da
[`public/brand/`](apps/desktop/public/brand) e da
[`src/config/brand.ts`](apps/desktop/src/config/brand.ts). Il design system e
l'inventario delle schermate sono in
[`docs/04-design-system.md`](docs/04-design-system.md).

Le fixture di esempio sono isolate in
[`apps/desktop/src/preview/conversations.ts`](apps/desktop/src/preview/conversations.ts),
[`apps/desktop/src/preview/usage.ts`](apps/desktop/src/preview/usage.ts) e
[`apps/desktop/src/preview/providers.ts`](apps/desktop/src/preview/providers.ts)
e compaiono solo in modalità esempio; la sorgente dati è
[`src/config/dataSource.ts`](apps/desktop/src/config/dataSource.ts)
(`vuoto`/`esempio`/`live`). Nessun pulsante che richieda un backend finge di
funzionare: l'invio mostra un avviso esplicito e Provider e chiavi è in sola
lettura. L'anteprima è dichiarata dallo stato `Non collegato`, dal switch
«Mostra esempi» e dal marker della modalità esempio; i client API (B1) sono in
[`apps/desktop/src/api/`](apps/desktop/src/api/README.md).

## Struttura del repository

```text
.
├── apps/
│   └── desktop/          # anteprima React/Vite; guscio Tauri in Fase 4
├── docs/                 # ricerca, requisiti, architettura, ADR, API, design
├── packages/             # (previsto) codice condiviso
├── services/myagentd/     # backend locale: auth, vault, provider, harness core
├── apicluster/           # checkout di riferimento locale, NON versionato in questo repo
├── package.json          # workspace pnpm
└── pnpm-workspace.yaml
```

`apicluster` è un progetto separato, con il proprio repository e licenza MIT: è
stato analizzato come riferimento per il pool di chiavi e la gestione errori. Non
è una dipendenza di mYagent e non è incluso nella storia Git di questo
repository; l'analisi e le raccomandazioni di riuso sono in
[`docs/research/apicluster-analysis.md`](docs/research/apicluster-analysis.md).

## Cosa è reale e cosa no

| Elemento | Stato |
|---|---|
| Ricerca, requisiti, architettura, sicurezza, API, roadmap, ADR | Documenti prodotti e revisionabili |
| Logo provvisorio, design token, componenti React | Implementati |
| Home, Conversazioni, Provider e chiavi, Impostazioni > Utilizzo compilate con screenshot reali | Implementate (anteprima onesta: default vuoto, esempi solo dietro «Mostra esempi»; stato live non ancora collegato) |
| Test frontend, typecheck, build | Eseguiti (64 test Vitest in 6 file: 26 UI + 38 client API; guardia `audit:css`, `api:check` di drift OpenAPI→TS; CSS ~40 KB) |
| `myagentd` | Primo nucleo in `services/myagentd`: settings, DB, vault, auth/pairing, provider, pool multi-chiave, tool/policy/approvazioni, sandbox R2, runtime, chat/conversazioni, SSE, usage, step-up, Auto Prompting v2/loop annidati, Plan Review, checkpoint/rewind, subagenti read-only, ask/waiting_input, streaming v1, verifier con evidenze reali, `http.fetch`, workflow CRUD/validazione, agenti/team CRUD/validazione, modalità di permesso e auto-review, hardening sicurezza, gate di conformità OpenAPI↔route e allineamento contratto API (A1), verifier indipendente configurabile (C3), backup/ripristino (B-11), chiusura residui C5, ciclo di vita `myagentd status/start/stop` + lock single-writer + unità systemd hardened (B-14); 498 test |
| App Android | Onboarding Kotlin/Compose + layer Ktor per health/pairing (`client_nonce`, `Idempotency-Key`, `pending_confirmation`), 84 test JVM, APK debug, permesso INTERNET; **flusso testato solo con mock/fake**, niente backend vivo né dispositivo |
| Tauri, packaging, release installabile | **Guscio Tauri 2 reale + RPM Fedora** (`apps/desktop/src-tauri`, tray/notifiche/autostart/keyring/comandi nativi, ADR-0024; build con `packaging/build-rpm.sh` in container `fedora:42`, venv per-utente per il daemon, unità `systemd --user`; firma RPM e repo non ancora; linking UI ai comandi nativi in B2/F-02) |
| Backup e ripristino (B-11) + SVC-06 | **Implementati**: API admin `/backup`, `/backups`, `/backups/{id}/restore`, `/restores/{id}`, CLI `myagentd backup/restore`, artefatto con checksum, segreti solo in backup cifrato (Argon2id + AES-256-GCM); restore atomico e upgrade/rollback testati (9 + 12 test); backup automatico SQLite pre-migrazione (manifest/sha256, ultimi 5, fail-safe, 22 test) |
| CI/CD multi-piattaforma, firme, SBOM | CI con job backend (3.12/3.13), frontend (incluso `api:check`), **Tauri Linux**, **Android** (Gradle unit/lint/APK debug), docs (OpenAPI, link-check, secret scan, versione), **supply-chain** (pip-audit, SBOM CycloneDX, license policy ADR-0011) e **workflow-lint** (actionlint, YAML, collisioni di case); azioni a SHA, Dependabot, workflow di release (`release.yml`); gate locale `make check-all`, hook, template issue/PR, CODEOWNERS, `AGENTS.md`; firme RPM/COPR, screenshot/visual CI da completare |
| Collegamento UI ↔ backend reale | **Parziale**: client TS generato + ApiClient/auth/stato connessione (B1, 38 test con fetch mock) e API server pronte (`/commands`, `/workspace`, `/instructions`, `/settings`, `/conversations*`, `/runs*`); le schermate non chiamano ancora il backend/daemon (B2/B3/C1/C2 lato UI/Muse) |

## Licenza

Codice nuovo: [Apache License 2.0](LICENSE). Vedi [NOTICE](NOTICE) per copyright,
marchi e parti di terze parti. Il progetto non concede l'uso del nome o del logo
provvisorio come marchio.

## Sicurezza

Segnalazioni: vedi [SECURITY.md](SECURITY.md). Il modello di sicurezza tecnico è
in [`docs/03-security.md`](docs/03-security.md). Non includere segreti in issue,
screenshot, log o pull request.
