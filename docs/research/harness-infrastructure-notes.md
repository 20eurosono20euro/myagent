# Note su infrastruttura di harness open source (DeepSeek Harness, Hermes)

> **Data:** 2 gennaio 2027 · **Perimetro:** ricognizione read-only su due
> checkout locali usati come riferimento:
> - DeepSeek Harness (DSH): `/home/neokov/neokov/deepseek-harness`,
>   `@deepseek-ai/dsh-root` **0.2.3-alpha.3**, commit `841f76d3c5`
>   (2026-11-28), repository <https://github.com/deepseek-ai/deepseek-harness>;
> - Hermes Agent: `/home/neokov/.hermes/hermes-agent`, commit `73162b00ee`
>   (2026-10-09), repository <https://github.com/NousResearch/hermes-agent>.
>
> Nessuna copia di codice: sono stati letti i file di configurazione e i
> processi (`README`/`CONTRIBUTING`/`AGENTS`, `.github/`, `Makefile`,
> `lefthook.yml`, `scripts/check*`, `scripts/check-*`, `.gitattributes`,
> `CODEOWNERS`) e adattati a mYagent solo i pattern di processo. Il documento
> descrive ciò che mYagent adotta nel batch infrastrutturale 4 e ciò che
> scarta.

## 1. Pattern osservati in DSH

- **Forma canonica dei file**: `.gitattributes` con `* text=auto eol=lf`,
  override `*.cmd text eol=crlf`, `*.pdf binary`, `linguist-generated=true`
  per file generati e `whitespace=-blank-at-eol` per le patch; `.editorconfig`
  come dichiarazione per gli editor (LF, newline finale).
- **Guide per agenti**: `AGENTS.md` di ~20 KB come manuale operativo del
  repository (mappa, comandi, confini tra pacchetti, regole su CI e release),
  con `CLAUDE.md` come symlink; `.github/AGENTS.md` dedicato alle convenzioni
  dei workflow.
- **Hook locali**: `lefthook.yml` con pre-commit mirato ai file in stage
  (lint, pairing delle traduzioni, whitespace, guardie sui manifest vendor) e
  pre-push con il typecheck; il gate completo resta alla CI.
- **Workflow**: molti workflow separati per lane (PR, master-only,
  packaging per OS, pubblicazione), azioni sempre pinnate a SHA, `detect-changes`
  come classifier unico e verdict aggregati richiesti dal branch protection.
- **Template**: issue template in YAML con campi strutturati e PR template con
  sezioni Motivation/Changes/Testing/AI Usage; `CODEOWNERS` con più regole e
  ownership a squadre.
- **`Makefile`** come scorciatoia sottile verso `package.json` (help, build,
  clean, web, desktop, dev-web) e `scripts/check-*` come gate riusabili.

## 2. Pattern osservati in Hermes

- **CI orchestratore**: `ci.yaml` con `permissions: contents: read`, commento
  esplicito sul perché non si usa `secrets: inherit` nelle PR, `concurrency`
  che annulla solo le PR, `timeout-minutes` brevi, classifier `detect-changes`
  con fail-open su push/dispatch, job aggregato `all-checks-pass`.
- **Lint dei workflow**: `.github/actionlint.yaml` per dichiarare runner
  custom, job `lint` che esegue `actionlint` e `shellcheck`, più workflow
  dedicati per `osv-scanner`, `supply-chain-audit`, `lockfile-diff`.
- **Gate locale**: `scripts/check` unico comando Python con opzioni
  `--only`, `--staged`, `--commit`, `--install-hook`, che esegue gli stessi
  controlli bloccanti della CI (lint, code-health ratchet, casi limite come
  collisioni di case, lazy-deps, profili); `lefthook.yml` ridotto a un solo
  job `ruff` sui file in stage.
- **Igiene dei path**: workflow `case-collision-check.yml` e script dedicato,
  perché su Windows/macOS due path che differiscono solo per maiuscole sono lo
  stesso file.
- **Template e proprietà**: issue form YAML con dropdown e checklist, PR
  template con checklist di verifica e tipo di cambiamento, `CODEOWNERS` usato
  come meccanismo di review obbligatoria (`Require review from Code Owners`),
  `SECURITY.md` come trust model.
- **Documentazione**: `CONTRIBUTING.md` ampio con comandi reali, `AGENTS.md`
  per gli agenti, `Dockerfile`/`docker-compose` per l'ambiente.

## 3. Cosa adotta mYagent (batch 4)

| File/area | Cosa fa | Origine del pattern |
|---|---|---|
| `.gitattributes` | LF canonico, binari (`*.png`, `*.woff2`, `*.rpm`, `*.ico`, `*.icns`, `*.myagentbackup`, `*.sqlite3`), `linguist-generated -diff` per `pnpm-lock.yaml`, `linguist-generated` per `schema.d.ts`, patch con contesto | DSH |
| `.github/ISSUE_TEMPLATE/{bug_report,feature_request,config}.yml` | Form YAML in italiano con componente, versione, ambiente, `myagentd status`, log redatti, checklist segreti; issue vuote disabilitate; link a installazione, docs e SECURITY | Hermes + DSH |
| `.github/PULL_REQUEST_TEMPLATE.md` | Cosa/perché, issue, tipo di cambiamento, passi di test, checklist esplicita (gate locale, backend, frontend, Tauri, Android, contratto, docs/secret, DCO, ownership) | Hermes |
| `.github/CODEOWNERS` | Unico owner `@20eurosono20euro`, commenti che mappano le aree del lead e della UI; i pattern `src/api/` (lead) sono l'eccezione esplicita | DSH + Hermes adattato |
| `AGENTS.md` (root) | Manuale operativo: mappa del repo, comandi per parte, flusso contract-first, fonte unica `VERSION`, confini lead/Muse, segreti, ADR, CI/release | DSH + Hermes |
| `.github/workflows/ci.yml` | `workflow_dispatch`, `permissions: contents: read`, `concurrency` con cancel solo su PR, `timeout-minutes` per job; nuovo job `workflow-lint` con PyYAML, `actionlint` v1.7.7 verificato con sha256, shellcheck, collisioni di case | Hermes (permissions/concurrency), DSH (actionlint) |
| `scripts/check-case-collisions.mjs` | Controllo su `git ls-files` di path uguali a meno di maiuscole; esce 1 con i gruppi in conflitto | Hermes |
| `Makefile` | Nuovi target `backend-check`, `api-check`, `docs-check`, `workflows-check`, `check-all`, `hooks`, `clean`; quelli esistenti restano | DSH + Hermes |
| `scripts/check-all.sh` | Gate locale unico con etichette e riepilogo: backend, frontend, contratto, docs/segreti/versioni, `git diff --check`, actionlint se presente, collisioni di case | Hermes `scripts/check` + DSH `Makefile` |
| `.githooks/pre-commit` + `scripts/install-git-hooks.sh` | Hook veloce (`git diff --cached --check`, secret scan, ruff sui soli `.py` in stage, version sync) installato con `make hooks`; salta con avviso se uno strumento manca | DSH `lefthook.yml` + Hermes `--install-hook` |
| `CONTRIBUTING.md` | Sezioni aggiornate: gate locale, hook, contract-first, workflow lint, collisioni di case, Conventional Commits, confini di ownership | DSH + Hermes |

Note sul perimetro: il batch 4 non modifica il comportamento del prodotto né
la UI; le uniche modifiche a file esistenti fuori da `docs/`/`scripts/` sono
`.github/workflows/ci.yml`, `Makefile`, `CONTRIBUTING.md` e il test
`services/myagentd/tests/test_cli_lifecycle.py` (fix del flaky `_free_port`).

## 4. Cosa NON si adotta e perché

- **Doppia lingua dei documenti (`*.i18n.yaml`, `.zh.md`) e pairing delle
  traduzioni**: mYagent scrive documentazione in italiano e non ha un flusso di
  traduzione; un gate di pairing oggi non avrebbe contenuto.
- **Runner self-hosted e matrici multi-OS**: l'infrastruttura attuale gira su
  `ubuntu-latest` e il target della preview è Fedora 42 + Android; aggiungere
  macchine/matrici aumenterebbe i costi senza copertura reale.
- **Orchestratore multi-workflow con `detect-changes` e verdict aggregati**:
  i job mYagent sono pochi e veloci; filtri per path rischiano di saltare
  controlli su cambi condivisi (contratto, docs, script). Si mantengono tutti i
  job su ogni push/PR, con `concurrency` per annullare le PR obsolete.
- **`lefthook` come dipendenza binaria**: il repo non ha un runtime Node/Go
  garantito per il binario e la CI non lo usa; un hook bash in `.githooks/`
  copre lo stesso ruolo senza dipendenze e si disinstalla con
  `git config --unset core.hooksPath`.
- **CODEOWNERS come review obbligatoria multi-squadra**: c'è un solo owner
  GitHub; il file documenta le aree e resta pronto se in futuro si aggiungono
  collaboratori. La review interna lead/Muse è descritta in
  [AGENT_COORDINATION.md](../../AGENT_COORDINATION.md).
- **Workflow per Windows/macOS, installers, updater e sandbox**: fuori portata
  per la preview (vedi [docs/release.md](../release.md), "Limiti noti").
- **`scripts/check` in Python con code-health ratchet**: il gate locale è un
  bash che riusa gli script già presenti (`check.sh`, `pnpm`, Node); un ratchet
  diverso richiederebbe una baseline da mantenere e non è giustificato ora.

## 5. Verifica

- `python3 -c 'import yaml; yaml.safe_load(open(...))'` su tutti i file YAML
  nuovi (template issue, `ci.yml`).
- `actionlint .github/workflows/*.yml` (v1.7.7) pulito.
- `node scripts/check-case-collisions.mjs`, `node scripts/secret-scan.mjs`,
  `node scripts/docs-link-check.mjs`, `node scripts/version-sync.mjs` puliti.
- `github` API: `delete_branch_on_merge=true`, `allow_auto_merge=true`,
  `has_wiki=false`, vulnerability alerts e Dependabot security updates
  abilitati sul repository.

## 6. Limiti

- DSH e Hermes sono progetti grandi, con team e utenti esterni: i pattern qui
  ripresi sono quelli di processo, non le loro architetture di build.
- La ricognizione è un read-only senza esecuzione dei loro test; le versioni
  citate sono snapshot dei checkout locali al 2 gennaio 2027.
- Il gate `workflow-lint` scarica `actionlint` da GitHub nella CI: se la
  release v1.7.7 sparisse o cambiasse asset, il job fallisce finché non si
  aggiorna la versione e lo sha256 nel workflow.
