## Cosa fa questa PR?

<!-- Descrivi la modifica con chiarezza: quale problema risolve e perché questo approccio è quello giusto. -->



## Issue collegata

<!-- Collega la issue che questa PR affronta; se non esiste, valuta di aprirne una prima. -->

Fixes #

## Tipo di cambiamento

<!-- Spunta la voce che si applica. -->

- [ ] 🐛 Bug fix (corregge un problema senza rompere il comportamento esistente)
- [ ] ✨ Nuova funzionalità (aggiunge capacità senza rompere il comportamento esistente)
- [ ] 🔒 Correzione di sicurezza (le vulnerabilità non divulgate seguono [SECURITY.md](https://github.com/20eurosono20euro/myagent/blob/main/SECURITY.md): canale privato, non una PR pubblica)
- [ ] 📝 Documentazione
- [ ] ✅ Test (nuova copertura o test più robusti)
- [ ] ♻️ Refactor (nessun cambio di comportamento)
- [ ] 🏗️ Infra, CI, packaging o release

## Modifiche

<!-- Elenca le modifiche specifiche; per il codice indica i percorsi dei file. -->

-

## Come testare

<!-- Passi per verificare la modifica. Per i bug: riproduzione + prova che la correzione funziona. -->

1.
2.
3.

## Checklist

<!-- Da completare prima di chiedere la review. -->

### Codice e verifica locale

- [ ] Ho letto [CONTRIBUTING.md](https://github.com/20eurosono20euro/myagent/blob/main/CONTRIBUTING.md) e [AGENTS.md](https://github.com/20eurosono20euro/myagent/blob/main/AGENTS.md)
- [ ] I messaggi di commit seguono [Conventional Commits](https://www.conventionalcommits.org/) (`fix(scope):`, `feat(scope):`, ...) e includono il sign-off DCO (`git commit -s`)
- [ ] La PR contiene **solo** modifiche collegate a questa correzione/feature: niente `git add -A`, niente file WIP di altri worktree
- [ ] Backend: `cd services/myagentd && ./scripts/check.sh` passa (ruff, format, mypy, pytest; baseline 498+ test)
- [ ] Frontend: `pnpm verify` passa (typecheck, test Vitest, `audit:css`, build; baseline 64 test)
- [ ] Tocchi Tauri/Rust? In `apps/desktop/src-tauri` passano `cargo test --locked` (26 test, 1 ignorato), `cargo fmt --check` e `cargo clippy --all-targets -- -D warnings`
- [ ] Tocchi Android? In `apps/android` passa `./gradlew --no-daemon testDebugUnitTest lintDebug assembleDebug` (baseline 84 test JVM)
- [ ] Ho eseguito il gate locale `make check-all` (oppure `scripts/check-all.sh`) oppure ho dichiarato quali parti non erano disponibili
- [ ] Tocchi `docs/api/openapi.yaml`, `docs/api/contract.md` o il client API? Ho aggiornato il contratto nella stessa PR, rigenerato il client con `pnpm api:generate`, e `pnpm api:check` più il gate di conformità `services/myagentd/tests/test_openapi_conformance.py` sono verdi
- [ ] `node scripts/docs-link-check.mjs` non segnala link rotti (per i file nuovi non ancora tracciati: passali esplicitamente) e `node scripts/secret-scan.mjs` è pulito
- [ ] Ho aggiunto o aggiornato i test per il comportamento nuovo o corretto (obbligatori per i bug fix)

### Documentazione e housekeeping

- [ ] Documentazione aggiornata dove serve (README, `docs/`, docstring) — oppure N/A
- [ ] ADR aggiornata o aggiunta se la decisione è durevole (`docs/adr/NNNN-titolo-breve.md`) — oppure N/A
- [ ] `CHANGELOG.md` aggiornato se il cambiamento è rilevante per una release; `VERSION` resta la fonte unica (controllo con `node scripts/version-sync.mjs`, scrittura con `--write`) — oppure N/A
- [ ] Confine di ownership rispettato: backend/API/Tauri/packaging/infra e documentazione di lead, UI `apps/desktop/src` (tranne `src/api`) di Muse; vedi [AGENTS.md](https://github.com/20eurosono20euro/myagent/blob/main/AGENTS.md) e [AGENT_COORDINATION.md](https://github.com/20eurosono20euro/myagent/blob/main/AGENT_COORDINATION.md) — oppure N/A
- [ ] Per modifiche visibili alla UI: screenshot di riferimento in `docs/screenshots/` aggiornati e dati demo/reali dichiarati — oppure N/A
- [ ] Ho controllato il diff e gli screenshot: nessun segreto, chiave API, token o dato personale

## Screenshot / log

<!-- Se applicabile, aggiungi screenshot o output (redatti) che mostrano la correzione o la funzionalità. -->
