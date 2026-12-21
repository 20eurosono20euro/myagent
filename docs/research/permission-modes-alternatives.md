# Modalità di permesso, approvazione e sandbox negli altri harness

> **Data:** 2026-12-21 · **Fonti:** documentazione ufficiale consultata il 2026-12-21 (URL in fondo) e codice locale mYagent (`services/myagentd/myagentd/policy/engine.py`, `sandbox/bwrap.py`, `docs/03-security.md`). **Metodo:** solo fonti ufficiali; "verificato" = dichiarato dalla documentazione ufficiale, "non verificato" = non confermato. Nessun codice copiato; nessuna modifica oltre a questo file.

## 0. Cosa copre già DeepSeek Harness

- **`workspace-write`** (default): sandbox `workspace-write` + approval `ask`; le azioni che escono dal workspace chiedono approvazione. **`danger-full-access`**: sandbox full + approval `never`. **`auto-review`** (sperimentale, spento di default): full access + `ask`, un modello revisore valuta ogni tool call prima dell'esecuzione (allow → esegue, deny → chiede all'utente; con `never` il deny è definitivo); policy fissa (basso=allow, medio=serve autorizzazione, alto=deny), fail-closed su output invalido; nessuna sandbox, nessun grant persistente, policy non configurabile. Il preset lega **sandbox + approval** in un'unica scelta; `custom` è derivato e `auto-review` non può essere default. [F1][F2]

## 1. Altri harness

### Claude Code (verificato: [S1][S2][S3])
- **Modalità**: `default`/Manual (legge nel working dir; chiede per edit, shell, rete), `acceptEdits` (auto edit + comandi fs comuni `mkdir/touch/mv/cp` entro working dir), `plan` (letture + comandi valutati dal classifier, niente modifiche), `auto` (classifier model-based; **default** in terminale interattivo da v2.1.283), `dontAsk` (nega tutto ciò che chiederebbe; restano allow rule e read-only; per CI), `bypassPermissions` (salta i prompt; restano deny/ask rule e alcune azioni mai auto-approvate; solo container/VM).
- **Regole** `allow`/`ask`/`deny`: ordine **deny → ask → allow**, vince il primo match (la specificità non conta); sintassi `Tool(spec)` (`Bash(npm run *)`, `Read(./.env)`, `WebFetch(domain:…)`). I deny bloccano in ogni modalità; allow inutili in bypass. "Don't ask again" salva Bash/WebFetch per repository (`.claude/settings.local.json`), gli edit valgono fino a fine sessione. Regole di progetto valide solo dopo workspace trust.
- **Sandbox**: opt-in (`/sandbox`), OS-enforced su macOS/Linux/WSL2; scritture solo in cwd+temp, rete con richiesta, letture quasi tutte; **non è un confine di sicurezza** (bypassabile da un repo ostile), hook e MCP locali girano fuori. Rischi: bypass e classifier sono fiducia nel modello; `dontAsk` può comunque essere approvato da mod installate.

### OpenAI Codex CLI (verificato: [S4][S5])
- **Sandbox mode**: `read-only`, `workspace-write` (default; rete spenta; `.git`, `.agents`, `.codex`, `.aws` restano read-only), `danger-full-access` (nessuna sandbox; con `--dangerously-bypass-approvals-and-sandbox`/`--yolo` nemmeno approvazioni). Default: repo git → `workspace-write`+`on-request` ("Auto"), non-git → `read-only`.
- **Approval policy**: `on-request`, `never` (funziona con ogni sandbox), `granular` (auto-rifiuta categorie: sandbox, regole, MCP, request_permissions, skill). Le policy richieste **`untrusted` è ritirata/non supportata** e **`on-failure` è deprecata** ("usare `on-request` o `never`") [S5].
- **Chi approva**: l'utente oppure `approvals_reviewer = "auto_review"` (revisore AI separato; policy su esfiltrazione/credenziali/persistenza/distruttivo; critico negato, alto serve autorizzazione, fail-closed su timeout/parse error; policy configurabile a livello locale/org). Tool MCP distruttivi chiedono sempre approvazione. Profili permessi (`:read-only`, `:workspace`, `:danger-full-access`, `extends`, domini di rete, deny vince). OS sandbox: Seatbelt, bwrap+seccomp, MXC. Rischi: `danger-full-access`/`--yolo`; con rete attiva e proxy off l'uscita è diretta.

### OpenCode (verificato: [S6][S7])
- **Config V2** `permissions`: lista ordinata `{action, resource, effect: allow|deny|ask}`, **vince l'ultimo match**; azioni `read/edit/shell/glob/grep/subagent/skill/webfetch/websearch/external_directory` e tool MCP; nessun match → `ask`; con più risorse: qualsiasi deny nega, altrimenti ask, altrimenti allow. Default: allow `*` tranne `.env` in ask; ogni agente aggiunge regole (`plan` nega edit salvo `~/.opencode/plan`, `explore` è read-only di fatto, `title`/`summary` negano tutto). I subagenti usano i **propri** permessi, non un sottoinsieme del padre.
- **Approvazioni**: `once` / `always` (salva un pattern allow project-scoped; non supera mai un deny configurato) / `reject`; le `policies` hard-deny girano dopo regole e salvataggi e non concedono mai accesso. **Nessuna sandbox**: `shell` gira con i permessi dell'utente; lo scanner shell è best-effort (sintassi/dynamic eval → serve approvazione; deny su comando non analizzabile → errore); `external_directory` è allow di default (nessun prompt fuori progetto): rischio da configurare.

### Aider e Cursor
- **Aider** (verificato: [S8][S9]): chat mode `code`/`ask`/`architect`/`help`; `ask` non modifica mai i file; `--yes-always` conferma automaticamente ogni prompt (incluse shell suggerite); nessuna sandbox né policy per-tool documentata. Utile solo il pattern "ask = sola lettura".
- **Cursor**: `cursor.com/docs` reindirizza a `docs.grok.com` (documentazione API Grok), non alla documentazione Cursor; i dettagli su modalità/permessi **non sono verificati** da fonte ufficiale in questa sessione e non li uso.

## 2. Confronto con mYagent

- Oggi mYagent ha **tre assi separati**: autonomia (`manual`/`assisted`/`autonomous`, dalla policy engine), classi **R0–R6**, approvazione one-shot `approve`/`deny` con hash argomenti e TTL, sandbox **bwrap** (rete off, namespace isolati, sistema ro, **root progetto rw**) con `sandbox_mode` solo `auto`/`disabled` [M1][M2]. Non ci sono `allow`/`ask`/`deny` per tool/path, né grant persistenti (la doc li promette, il codice no), né modalità read-only della sandbox, né auto-review.
- Equivalenze: `assisted`/`autonomous` ≈ `workspace-write` (con approvazione ask per R2+); manca `danger-full-access`, `read-only`, `auto-review` e un preset unico che leghi sandbox+approval. `plan_review` esiste ma senza esplorazione read-only R0 [M3]. La mappatura "modalità → policy" va resa esplicita e persistita per sessione/run, non affidata al prompt.

## 3. Proposte

### 3.1 Da copiare da DSH (obbligatorie)
1. **`workspace-write` (default)**: sandbox bwrap root rw + rete off + approval `ask` per R2+; R0/R1 auto; R3 solo allowlist; R4–R6 ask/hard-deny. Costo **S** (bundle degli knob esistenti), nessuna nuova dipendenza. Rischio basso.
2. **`danger-full-access`**: sandbox off + approval `never`; **solo opt-in esplicito** (conferma di sessione, bloccato come default, consigliato in container/VM). Costo **S**. Rischio alto: mantengo comunque hard-deny su R5/R6 come deviazione consapevole da DSH, se il contratto mYagent resta "mai auto-approvazione di distruttivo".
3. **`auto-review` (sperimentale, opt-in)**: full access + `ask`; revisore per chiamata via provider/modello già configurati; deny → chiede all'utente, `never` → definitivo; fail-closed su output invalido/timeout; log e budget per la chiamata extra. Costo **M** (una chiamata LLM per tool, senza cache, più audit/redazione); dipende da provider, budget e sessioni esistenti. Non default; policy configurabile in una fetta successiva (DSH non ce l'ha).

### 3.2 Le 3 aggiunte migliori oltre DSH
1. **Sola lettura / Piano (P0, costo S–M)**: preset con soli tool R0, sandbox read-only (root ro, rete off, riuso di bwrap) e nessuna approvazione per R0; edit/shell negati, non "chiesti". Riempie il gap di Codex `read-only`, Claude `plan`, OpenCode `plan`/`explore`, Aider `ask`; riusa `plan_review` e i subagenti R0. Rischio basso; abilita piani informati sul repository.
2. **Regole `allow`/`ask`/`deny` strutturate per tool/path (P1, costo M)**: forma fissa `{tool, pattern, effect, scope}`, **deny > ask > allow**, niente DSL libero; R4–R6 sempre hard-deny; wildcard shell solo su allowlist di comandi (niente `Bash(*)`); regole di progetto solo dopo workspace trust. Sopra queste regole il preset **`accept-edits`** (R1 auto in workspace, R2+ ask) costa quasi zero ed è l'equivalente di Claude `acceptEdits`. Rischio: config troppo larga; mitigato da deny-first e validazione.
3. **Grant persistenti con scope e scadenza (P1–P2, costo M)**: "consenti per questo progetto/classe" con TTL, revoca immediata, audit e vista nelle impostazioni; mai per R5/R6; resta legato all'hash degli argomenti per la singola azione; default = `once`. È già promesso in `docs/03-security.md`; il codice implementa solo approve/deny. Rischio: privilegi che invecchiano; dipende da API approvazioni, auth (scope `approve`) e UI.

### 3.3 Cosa NON aggiungere ora
- **`dontAsk`/`never` senza sandbox come default o in CI senza container**: fail-open su azioni distruttive; il fail-closed attuale è corretto.
- **Classifier "auto" come default** (Claude) o auto-review sempre attivo: costo/latenza e falsi negativi; resta opt-in con budget.
- **DSL di permessi e allow pattern proposti dal modello** (es. `shell: git status * → allow`, `mcp__*`, `Bash(*)`): fragili e aggirabili; mYagent ha già classi + allowlist.
- **Permessi propri del subagente non sottoinsieme del padre** (OpenCode): rompe l'isolamento; si mantiene "sottoinsieme del padre, niente auto-approvazione ereditata".
- **Auto-approvazione da hook/MCP** e **rete automatica per la shell** (Codex `network_access`): restano esclusi; rete solo via allowlist R3.
- **Grant permanenti per R5/R6** o pattern globali `*`; niente `--yolo` senza conferma e audit.

## 4. Tabella finale

| Modalità/feature proposta | Comportamento | Sandbox | Approvazione | Origine | Priorità |
|---|---|---|---|---|---|
| **Sola lettura / Piano** | solo R0; edit/shell negati | read-only (root ro, rete off) | nessuna (R0) | Codex/Claude/OpenCode/Aider | **P0** |
| **accept-edits** | R0+R1 auto in workspace (esclusi `.git`/config protetti) | workspace-write | ask per R2+ e fuori scope | Claude | **P1** |
| **workspace-write** (DSH) | R0/R1 auto, R2 allowlist+sandbox, R3 allowlist | bwrap root rw, rete off | ask/policy per R2+ | DSH | **P0** (default) |
| **danger-full-access** (DSH) | tutto eseguibile | nessuna | never (consiglio hard-deny R5/R6) | DSH | **P0** ma solo opt-in |
| **auto-review** (DSH, exp) | revisore AI per ogni chiamata; allow → esegue, deny → ask | nessuna (o workspace-write in più) | AI + utente su deny | DSH | **P1** opt-in |
| **Regole allow/ask/deny** (trasversale) | per tool/path, deny > ask > allow, hard-deny R4–R6 | — | — | Claude/OpenCode | **P1** |
| **Grant con scadenza** (trasversale) | scope progetto/classe, TTL, revoca, audit | — | `once` default | OpenCode/Claude + doc mYagent | **P1–P2** |

## 5. Top 3 raccomandazioni oltre a DSH

1. **Sola lettura / Piano con sandbox read-only** (`P0`): il gap più visibile rispetto a tutti gli harness e il più economico da chiudere.
2. **Regole `allow`/`ask`/`deny` strutturate (deny-first)**, con `accept-edits` come preset derivato (`P1`): copre la granularità di Claude/OpenCode senza un DSL.
3. **Grant persistenti con scope + TTL + revoca + audit** (`P1–P2`): chiude una promessa già scritta e riduce la fatica di approvazione, con rischio controllato.

## Fonti (consultate il 2026-12-21)

- [S1] Claude Code, *Choose a permission mode*: https://code.claude.com/docs/en/permission-modes.md
- [S2] Claude Code, *Configure permissions*: https://code.claude.com/docs/en/permissions.md
- [S3] Claude Code, *Bash sandboxing overview*: https://code.claude.com/docs/en/sandboxing.md
- [S4] OpenAI Codex, *Agent approvals & security*: https://learn.chatgpt.com/docs/agent-approvals-security.md
- [S5] OpenAI Codex, *Configuration reference*: https://learn.chatgpt.com/docs/config-file/config-reference.md (e *Permissions*: https://learn.chatgpt.com/docs/permission-modes.md)
- [S6] OpenCode, *Permissions*: https://opencode.ai/docs/permissions/
- [S7] OpenCode, *Agents*: https://opencode.ai/docs/agents.md
- [S8] Aider, *Chat modes*: https://aider.chat/docs/usage/modes.html
- [S9] Aider, *Options reference*: https://aider.chat/docs/config/options.html
- [F1] DSH `packages/interaction/permission-presets/README.md`; [F2] DSH `packages/experimental/auto-review/README.md` (letti il 2026-12-21 in `/home/neokov/neokov/deepseek-harness`).
- [M1] `docs/03-security.md` §6; [M2] `services/myagentd/myagentd/policy/engine.py`, `sandbox/bwrap.py`; [M3] `docs/research/agent-feature-adoption.md` §2–§4 (stato 2026-12-20).
