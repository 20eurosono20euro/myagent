# Architecture Decision Records

Le decisioni che cambiano architettura, sicurezza, licenza o multipiattaforma
vivono qui. Formato: contesto → decisione → conseguenze → alternative.

| ADR | Decisione | Stato |
|---|---|---|
| [0001](0001-desktop-tauri.md) | Tauri 2 come guscio desktop multipiattaforma | Accettato |
| [0002](0002-backend-service.md) | Backend Python/FastAPI come servizio autonomo | Accettato |
| [0003](0003-provider-pool.md) | Adapter per dialetto, pool multi-chiave e vault | Accettato |
| [0004](0004-android-native.md) | Android nativo in Kotlin + Jetpack Compose | Accettato |
| [0005](0005-extensibility.md) | MCP dual-era, Agent Skills, manifest nativo | Accettato |
| [0006](0006-agent-runtime.md) | Runtime agentico durevole proprio | Accettato |
| [0007](0007-multi-agent.md) | Orchestrazione multi-agente governata | Accettato |
| [0008](0008-workflow-yaml.md) | Workflow YAML, editor visuale post-v1 | Accettato |
| [0009](0009-api-contract.md) | REST/SSE, OpenAPI contract-first | Accettato |
| [0010](0010-remote-access.md) | Accesso remoto tailnet + auth applicativa | Accettato |
| [0011](0011-license.md) | Apache-2.0 e policy dipendenze | Accettato |
| [0012](0012-admin-listener.md) | Admin API su listener locale separato | Accettato |
| [0013](0013-apicluster-reference.md) | apicluster come riferimento esterno, non dipendenza | Accettato |
| [0014](0014-computer-use-late.md) | Computer use desktop dopo la 1.0, bridge DeskDive opzionale | Direzione accettata |
| [0015](0015-harness-first.md) | mYagent è un agent harness, non un wrapper | Accettato |
| [0016](0016-autoprompt-nested-loops.md) | Auto Prompting v2 con loop annidati | Accettato |
| [0017](0017-plan-review-gate.md) | Plan Review: approvazione del piano prima di eseguire | Accettato (implementato) |
| [0018](0018-workspace-checkpoints.md) | Checkpoint workspace in store ombra, rewind esplicito | Accettato |
| [0019](0019-read-only-subagents.md) | Subagenti read-only sincroni (v1) | Accettato |
| [0020](0020-workflow-yaml-v1.md) | Workflow YAML v1: definizioni validate prima del motore | Accettato |
| [0021](0021-agents-teams-definitions.md) | Agenti e team: definizioni validate prima del runtime | Accettato |
| [0022](0022-desktop-local-auth.md) | Desktop locale: bootstrap, pairing e step-up senza terminale (guscio nativo, admin solo loopback) | Accettato |
| [0023](0023-tauri-poc-service-lifecycle.md) | POC Tauri 2 superato il gate; servizio locale via `systemd --user`, sidecar PyInstaller rimandato | Accettato |
| [0024](0024-tauri-shell-and-packaging.md) | Guscio Tauri 2 MVP: tray/servizio, auth nativa (bootstrap/step-up/refresh/keyring), notifiche/autostart, RPM Fedora con daemon in venv per-utente | Accettato |

## Stato delle decisioni

- **Accettato:** vincola l'implementazione; modificarlo richiede un nuovo ADR o
  un aggiornamento esplicito con motivazione.
- **Proposto:** da discutere prima di bloccare lo stack.
- **Superato:** sostituito da un altro ADR, con link.

## Decisioni ancora da prendere (non bloccano Fase 3)

- Computer use desktop: bridge MCP verso DeskDive o toolset nativo, da decidere
  con un nuovo ADR dopo un POC in Fase 11.
- Se l'amministrazione remota in futuro userà step-up o OIDC.
- Canale di firma/notifica delle release (GitHub Actions vs forge self-hosted).
- Modalità di distribuzione Play/F-Droid e relativa policy di notifiche.

Vedi [`docs/06-initial-tasks.md`](../06-initial-tasks.md) per i task collegati e
[`docs/05-roadmap.md`](../05-roadmap.md) per le fasi.
