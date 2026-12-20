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

## Stato delle decisioni

- **Accettato:** vincola l'implementazione; modificarlo richiede un nuovo ADR o
  un aggiornamento esplicito con motivazione.
- **Proposto:** da discutere prima di bloccare lo stack.
- **Superato:** sostituito da un altro ADR, con link.

## Decisioni ancora da prendere (non bloccano Fase 3)

- Strategia Git per il checkout locale `apicluster` (escluso, submodule o
  estrazione di una libreria con attribuzione MIT).
- Provider adapter nativo Gemini: implementazione nella Fase 4 o rinvio alla
  Fase 5 (vedi backlog B-05).
- Se l'amministrazione remota in futuro userà step-up o OIDC.
- Canale di firma/notifica delle release (GitHub Actions vs forge self-hosted).
- Modalità di distribuzione Play/F-Droid e relativa policy di notifiche.

Vedi [`docs/06-initial-tasks.md`](../06-initial-tasks.md) per i task collegati e
[`docs/05-roadmap.md`](../05-roadmap.md) per le fasi.
