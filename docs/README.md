# Documentazione mYagent

**Data di riferimento:** 21 dicembre 2026 · **Stato:** Fase 4 in corso. Backend
`myagentd` con nucleo runtime testato, UI desktop in anteprima (4 viste, dati di
esempio, non collegata), Android onboarding + layer Ktor (mock); Tauri e
packaging non ancora. Vedi [stato](../README.md), [gap analysis](planning/) e
[ripresa del progetto](../RIPRESA-PROGETTO.txt).

## Percorso di lettura consigliato

1. [Decision brief](00-decision-brief.md) — visione, decisioni, cosa è reale.
2. [Requisiti](01-requirements.md) — requisiti numerati e criteri MVP.
3. [Architettura](02-architecture.md) — componenti, dati, provider, runtime, team,
   workflow, multipiattaforma.
4. [Sicurezza](03-security.md) — minacce, controlli, autonomia, segreti.
5. [Design system](04-design-system.md) — identità, token, componenti, schermate.
6. [Roadmap](05-roadmap.md) e [backlog](06-initial-tasks.md) — fasi, stime, task.
7. [Features](features-evaluation.md) — funzionalità extra valutate.
8. [Contratto API](api/contract.md) e [OpenAPI](api/openapi.yaml) — superficie
   REST/SSE.
9. [ADR](adr/) — decisioni architetturali con alternative e conseguenze.
10. [Ricerca](research/README.md) — fonti datate e analisi competitiva.

## Mappa dei file

| File | Stato | Contenuto |
|---|---|---|
| `00-decision-brief.md` | completo | Sintesi decisionale e stato |
| `01-requirements.md` | completo | Requisiti funzionali/non funzionali |
| `02-architecture.md` | completo | Architettura di sistema |
| `03-security.md` | completo | Threat model e controlli |
| `04-design-system.md` | completo | Brand, token, UI, accessibilità |
| `05-roadmap.md` | completo | Fasi, stime relative, rischi |
| `06-initial-tasks.md` | completo | Task iniziali e DoD |
| `features-evaluation.md` | completo | Valutazione funzionalità |
| `api/contract.md` | bozza da congelare | Contratto REST/SSE |
| `api/openapi.yaml` | bozza | Schema OpenAPI 3.1 |
| `adr/0001…0021` | accettati | Decisioni di Fase 1–2, harness-first, loop annidati, plan review, checkpoint, subagenti, workflow v1, agenti/team, direzione Fase 11 |
| `research/*` | completo | Ricerca con fonti al 2026-12-20 |
| `design/android.md` | specifica | UX mobile e schermate |
| `screenshots/*` | evidenza | Screenshot reali dell'anteprima |
| `../apps/desktop/` | anteprima (fixture) | Home, Conversazioni, Provider e chiavi e Impostazioni > Utilizzo (React, dati di esempio) |
| `../services/myagentd/` | in corso | Backend locale e harness core, 321 test |
| `planning/` | nuovo | Gap analysis 21/12/2026: 9 report su cosa resta e priorità (leggi `09-priorities.md`) |
| `../docs/03-security.md` | — | Modello tecnico (non è la security policy) |

## Convenzioni

- Le fonti esterne sono citate con URL e data; "non verificato" è usato
  esplicitamente.
- Le decisioni che cambiano l'architettura vivono in un ADR.
- Una funzionalità non implementata è marcata come pianificata; nessun risultato è
  simulato.
- Le stime sono relative e indicative, non impegni.
- Le modifiche all'API aggiornano contratto, OpenAPI e client generati nella
  stessa variazione.
