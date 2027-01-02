# AGENTS.md — mYagent

Regole operative per chi lavora su mYagent con agenti di coding, in un
worktree condiviso o in un clone personale. Il documento è pensato per essere
letto prima di modificare il repository. I comandi qui sotto sono quelli reali
del progetto; le convenzioni generali (licenza, DCO, stile) sono in
[CONTRIBUTING.md](CONTRIBUTING.md).

## 1. Cosa è il repository

Monorepo locale-first per un workbench multi-provider e multi-agente:

| Percorso | Cosa contiene |
|---|---|
| `services/myagentd/` | Backend `myagentd`: Python 3.12+, FastAPI, Pydantic 2, SQLAlchemy 2, Alembic, SQLite WAL, vault, runtime, tool, provider, SSE. |
| `apps/desktop/` | UI desktop: React 19, TypeScript, Vite, Vitest. Il client API generato è in `apps/desktop/src/api/`. |
| `apps/desktop/src-tauri/` | Guscio Tauri 2 (Rust): tray, finestra, comandi nativi, packaging RPM. |
| `apps/android/` | Client Android: Kotlin, Jetpack Compose, Gradle. |
| `docs/` | Requisiti, architettura, sicurezza, contratto API (`docs/api/`), ADR (`docs/adr/`), ricerca (`docs/research/`), piani. |
| `scripts/` | Script Node/Bash dei gate: link, segreti, versioni, SBOM, licenze, workflow, release. |
| `.github/` | Workflow CI/release, Dependabot, template issue/PR, CODEOWNERS. |
| `Makefile`, `.githooks/` | Comandi di sviluppo e hook locali. |

`apicluster/` è un repository separato (licenza MIT) usato solo come
riferimento locale: **non va modificato** e non vanno letti `.env`,
`apikeys.txt` o `data/`.

## 2. Comandi

Dalla root del progetto:

| Ambito | Comando | Cosa esegue |
|---|---|---|
| Gate completo | `make check-all` | `scripts/check-all.sh`: backend, frontend, contratto, docs, segreti, versioni, workflow. |
| Backend | `make backend-check` | `services/myagentd/scripts/check.sh`: ruff check, ruff format, mypy, pytest. |
| Backend (diretto) | `cd services/myagentd && ./scripts/check.sh` | Lo stesso controllo senza Make. |
| Frontend | `pnpm verify` | typecheck, test Vitest, `audit:css`, build. |
| Contratto | `pnpm api:check` | Drift tra `docs/api/openapi.yaml` e `apps/desktop/src/api/schema.d.ts`. |
| Contratto | `pnpm api:generate` | Rigenera `schema.d.ts` dal contratto (mai modificarlo a mano). |
| Docs | `make docs-check` | link Markdown, secret scan, version sync. |
| Workflow | `make workflows-check` | actionlint e collisioni di maiuscole nei path. |
| E2E | `pnpm e2e:desktop` (o `node scripts/e2e-desktop.mjs`) | daemon reale + preview + smoke browser (richiede `dist` compilato: `pnpm build`). |
| Hook | `make hooks` | Installa `.githooks/pre-commit` (`core.hooksPath`). |
| UI | `make dev`, `make build`, `make verify` | Sviluppo, build e screenshot della UI. |

Il backend richiede il virtualenv in `services/myagentd/.venv` (vedi
[services/myagentd/README.md](services/myagentd/README.md)). `make check-all`
spegne con un messaggio esplicito se il venv manca; `--skip-backend` salta
solo il backend.

Per Tauri e Android:

- Tauri: `cd apps/desktop/src-tauri && cargo fmt --check && cargo clippy --all-targets -- -D warnings && cargo test --locked` (baseline 26 test, 1 ignorato).
- Android: `cd apps/android && ./gradlew --no-daemon testDebugUnitTest lintDebug assembleDebug` (baseline 84 test JVM).
- La build completa dell'RPM si fa in container con
  `apps/desktop/src-tauri/packaging/build-rpm.sh` (vedi
  [docs/user/fedora-install.md](docs/user/fedora-install.md) e
  [docs/release.md](docs/release.md)).

## 3. Contratto API (contract-first)

1. Modifica prima `docs/api/openapi.yaml` e, se serve, `docs/api/contract.md`.
2. Rigenera il client: `pnpm api:generate`.
3. Verifica il drift: `pnpm api:check`.
4. Implementa o aggiorna il backend e passa il gate di conformità
   `services/myagentd/tests/test_openapi_conformance.py` (incluso in
   `./scripts/check.sh`).
5. Aggiorna test, docs e `CHANGELOG.md` nella stessa variazione.

Il gate controlla route, listener, status e validazione delle risposte contro lo
schema. I client TypeScript/Kotlin sono generati dal contratto, non viceversa.

## 4. Versione

`VERSION` alla radice è la fonte unica (`0.1.0-preview`). La propagazione ai
manifest (npm, Android, Python PEP 440, Cargo/Tauri/RPM) avviene con
`node scripts/version-sync.mjs --write`; il controllo è
`node scripts/version-sync.mjs` (in CI e in `make docs-check`). Non modificare
a mano i manifest di versione.

## 5. Confini di proprietà (worktree condiviso)

- **lead**: backend (`services/myagentd/`), contratto API (`docs/api/`),
  guscio Tauri (`apps/desktop/src-tauri/`), packaging, CI/release, script,
  documentazione operativa (`docs/`, `README.md`, `RIPRESA-PROGETTO.txt`,
  `COSA-CE-DA-FARE.txt`, `AGENT_COORDINATION.md`).
- **Muse**: UI desktop (`apps/desktop/src/**` tranne `src/api/**`,
  `apps/desktop/scripts/`, `docs/04-design-system.md`, `docs/screenshots/**`).

Regole pratiche:

- Non usare `git add -A` né `git add .`: aggiungi solo i percorsi che hai
  modificato e controlla `git status` prima di ogni commit.
- Non toccare file di altri né `apicluster/`.
- Non eseguire reset, checkout o rebase distruttivi sul worktree condiviso.
- Le modifiche lato UI di Muse non si committano dal lead e viceversa; lo stato
  e le richieste di coordinamento vivono in
  [AGENT_COORDINATION.md](AGENT_COORDINATION.md).

## 6. Segreti e dati

- Mai committare o incollare API key, token, password, chiavi private, `.env`,
  `apikeys.txt`, export del keyring o screenshot non redatti.
- Nei test usa solo segreti fittizi; mai chiavi reali.
- Non leggere `.env`, `apikeys.txt`, `apicluster/data/`, `.venv` altrui.
- Per una vulnerabilità non aprire issue/PR pubbliche: segui
  [SECURITY.md](SECURITY.md) (canale privato GitHub Security Advisory).

## 7. Documentazione e ADR

- La documentazione è parte del prodotto e va aggiornata nella stessa
  variazione che cambia comportamento, interfaccia o sicurezza.
- Decisioni durevoli → nuova ADR in `docs/adr/NNNN-titolo-breve.md` (numero
  successivo all'ultimo, stato/contesto/decisione/conseguenze/alternative).
- La ricerca datata vive in `docs/research/` con fonti e URL; le convenzioni
  sono in [docs/research/README.md](docs/research/README.md).
- Dopo ogni modifica a documenti o link: `node scripts/docs-link-check.mjs`
  (per file nuovi non ancora tracciati, passali esplicitamente).

## 8. CI, release e gate

- `.github/workflows/ci.yml`: backend (Python 3.12/3.13), frontend, Tauri,
  Android, supply chain (SBOM/licenze/`pip-audit`), docs, `workflow-lint`
  (YAML, actionlint, zizmor, collisioni di case).
- `.github/workflows/e2e-desktop.yml`: smoke E2E (daemon reale + `vite preview`
  + smoke browser headless) su PR e dispatch.
- Tutte le azioni GitHub sono pinnate a commit SHA; Dependabot aggiorna SHA e
  commento.
- Il rilascio si fa con un tag `v*` e il workflow `release.yml`: processo e
  rollback in [docs/release.md](docs/release.md). `CHANGELOG.md` segue Keep a
  Changelog; le voci in `Unreleased` vanno spostate nella sezione della
  versione prima del tag.
- Il pre-commit (`.githooks/pre-commit`) è veloce e non sostituisce
  `make check-all`; la CI è il gate finale.

## 9. Riferimenti

- [CONTRIBUTING.md](CONTRIBUTING.md) — licenza, DCO, issue, pull request, stile.
- [docs/02-architecture.md](docs/02-architecture.md) — architettura di sistema.
- [docs/03-security.md](docs/03-security.md) — modello di sicurezza e residui.
- [docs/05-roadmap.md](docs/05-roadmap.md) — fasi e stato.
- [docs/research/harness-infrastructure-notes.md](docs/research/harness-infrastructure-notes.md)
  — note su infrastruttura ripresa da DeepSeek Harness e Hermes.
