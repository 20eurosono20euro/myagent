# Contribuire a mYagent

mYagent è un progetto open source in fase pre-release: esistono il backend
`services/myagentd` (nucleo runtime testato), l'anteprima UI desktop in
`apps/desktop/` e lo scheletro Android in `apps/android/`; guscio Tauri,
packaging e plugin/MCP sono da fare. I riferimenti principali sono
[docs/02-architecture.md](docs/02-architecture.md),
[docs/03-security.md](docs/03-security.md), [docs/05-roadmap.md](docs/05-roadmap.md)
e le decisioni in [docs/adr/](docs/adr/).

Questo documento spiega come proporre issue e pull request, quali regole
seguire per licenza, stile e segreti, e come aggiornare documentazione e ADR.
Per segnalare una vulnerabilità leggi [SECURITY.md](SECURITY.md): non usare
issue o pull request pubbliche.

## Licenza, copyright e DCO

mYagent è distribuito con **Apache License 2.0** (vedi [LICENSE](LICENSE) e
[NOTICE](NOTICE)). Salvo che tu dichiari esplicitamente il contrario, i
contributi inviati per essere inclusi in mYagent sono rilasciati sotto
Apache-2.0, secondo i termini della licenza e la decisione
[ADR-0011](docs/adr/0011-license.md).

- **Nessun CLA obbligatorio.** Non è richiesta la cessione del copyright: chi
  contribuisce mantiene i propri diritti. Eventuali modifiche a questa policy
  richiedono una nuova ADR o un aggiornamento esplicito dell'ADR-0011.
- **DCO (Developer Certificate of Origin 1.1).** Ogni commit deve essere firmato
  con `git commit -s`, che aggiunge:

  ```
  Signed-off-by: Nome Cognome <indirizzo-email>
  ```

  Con il sign-off certifichi di avere il diritto di inviare il contributo e di
  accettare il DCO (testo e regole: <https://developercertificate.org/>). Usa
  un indirizzo che sei disposto a rendere pubblico nella storia Git. Se un
  contributo ha più autori, ciascuno deve aggiungere il proprio sign-off.
- Se il contributo contiene materiale di terzi, dichiaralo nella pull request
  con provenienza e licenza. Il materiale deve essere compatibile con
  Apache-2.0. Le porzioni derivate da `apicluster` devono mantenere l'avviso
  MIT e vanno riflesse in [NOTICE](NOTICE).

## Struttura del repository

La struttura attuale e quella pianificata sono:

| Percorso | Contenuto | Stato |
|---|---|---|
| `apps/desktop/` | Anteprima UI: React 19, TypeScript, Vite | Presente |
| `apps/android/` | Client Android: Kotlin, Jetpack Compose (ADR-0004) | Presente, scheletro |
| `services/myagentd/` | Backend `myagentd`: Python 3.12+, FastAPI, Pydantic 2, SQLAlchemy 2, Alembic (ADR-0002) | Presente |
| `docs/` | Requisiti, architettura, sicurezza, design, roadmap, ADR, contratto API, ricerca e planning | Presente |
| `Makefile`, `scripts/` | Target di sviluppo (`make help`) e script di verifica: link, segreti, versioni, gate locale | Presente |
| `.githooks/` | Hook Git locali, installati con `make hooks` (`core.hooksPath = .githooks`) | Presente |
| `.github/workflows/` | CI (backend, frontend, Tauri, Android, supply chain, docs) e release | Presente |
| `AGENTS.md` | Regole operative per chi contribuisce con agenti di coding in un worktree condiviso | Presente |
| `apicluster/` | Repository locale separato con licenza MIT, usato solo come riferimento | Presente; **non modificare** |
| `packages/` | Pacchetti condivisi del workspace pnpm | Previsto, non ancora presente |

`apicluster/` è un progetto separato, con il proprio storico Git e la propria
licenza MIT. Non va modificato e non vanno letti o copiati i suoi file di
segreti locali (`.env`, `apikeys.txt`, `data/`). Se in futuro servirà estrarne
del codice, la decisione e l'attribuzione vanno gestite in una issue/ADR
dedicata e in [NOTICE](NOTICE).

La struttura bersaglio completa è in
[docs/02-architecture.md](docs/02-architecture.md); il backlog che la introduce
è in [docs/06-initial-tasks.md](docs/06-initial-tasks.md). Il gate locale
(`make check-all`) e gli hook sono descritti in «Pull request e verifica
locale»; il razionale e le fonti del gate sono in
[docs/research/harness-infrastructure-notes.md](docs/research/harness-infrastructure-notes.md).

## Proporre una issue

Prima di aprire una issue, cerca tra issue e pull request esistenti. Per i bug
indica:

- cosa stavi facendo e cosa ti aspettavi;
- cosa è successo realmente, con il messaggio di errore e, se disponibile, il
  `trace_id`;
- versione o commit, sistema operativo e ambiente rilevante;
- passi minimi per riprodurre il problema;
- log o screenshot **redatti**, senza segreti né dati personali di terzi.

Per una proposta funzionale descrivi il problema da risolvere, la soluzione
proposta, le alternative considerate e l'impatto su documentazione, ADR,
contratto API e modello di sicurezza. Per cambiamenti grandi o che toccano
architettura, sicurezza, licenze o policy dipendenze, apri prima una issue di
discussione e, se serve, una ADR.

Non aprire issue pubbliche per vulnerabilità o segreti esposti: segui
[SECURITY.md](SECURITY.md).

## Pull request e verifica locale

- Crea un branch dedicato e mantieni la pull request focalizzata su un solo
  cambiamento logico; evita riformattazioni di file non toccati.
- Spiega nella descrizione cosa cambia e perché, collega la issue con
  `Closes #...` se esiste e dichiara i test eseguiti.
- Prima di aprire la pull request esegui il **gate locale completo** dalla root:

  ```
  make check-all                        # oppure: ./scripts/check-all.sh
  make check-all ARGS=--skip-backend    # salta solo il backend (es. venv non pronto)
  ```

  `scripts/check-all.sh` esegue, con etichette e riepilogo finale, backend
  (`services/myagentd/scripts/check.sh`), frontend (`pnpm verify`), contratto
  API (`pnpm api:check`), documentazione (`docs-link-check`, `secret-scan`,
  `version-sync`), `git diff --check`, `actionlint` se presente e
  `scripts/check-case-collisions.mjs` se presente. Esce con codice diverso da
  zero se almeno un passo fallisce; `--skip-backend` salta solo il backend.
  Il gate completo è la verifica da dichiarare nella pull request; il razionale
  e le fonti (DeepSeek Harness, Hermes) sono in
  [docs/research/harness-infrastructure-notes.md](docs/research/harness-infrastructure-notes.md).

- Comandi per parte, dalla root del progetto:

  | Ambito | Comando | Cosa fa |
  |---|---|---|
  | Frontend | `pnpm install` | installa le dipendenze del workspace |
  | Frontend | `pnpm verify` | typecheck + test + `audit:css` + build |
  | Frontend | `make test` | `pnpm typecheck` + `pnpm test` |
  | Frontend | `pnpm test` | test Vitest di `apps/desktop` |
  | Frontend | `make build` / `pnpm build` | build di produzione |
  | Frontend | `make verify` | test, build e screenshot della UI |
  | Frontend | `pnpm dev` | avvia l'anteprima UI in sviluppo su 127.0.0.1 |
  | Backend | `make backend-check` | ruff, format, mypy e pytest di `services/myagentd` |
  | Backend | `services/myagentd/scripts/check.sh` | lo stesso controllo, eseguito dal backend |
  | API | `make api-check` | `pnpm api:check`: drift del client generato da OpenAPI |
  | Docs | `make docs-check` | link Markdown, secret scan e version sync |
  | Workflow | `make workflows-check` | actionlint e collisioni di case |

  Il progetto usa pnpm (il campo `packageManager` in `package.json` indica la
  versione richiesta). `pnpm dev` serve solo per lo sviluppo locale.
  Il backend richiede un virtualenv in `services/myagentd/.venv`; se manca,
  crealo come descritto in
  [services/myagentd/README.md](services/myagentd/README.md)
  (`python3 -m venv .venv`, poi `.venv/bin/python -m pip install -e ".[dev]"`).
  `make backend-check` e `scripts/check-all.sh` segnalano il venv mancante con
  un messaggio esplicito.
- **Hook pre-commit.** `make hooks` (oppure `./scripts/install-git-hooks.sh`)
  imposta `core.hooksPath = .githooks` in modo idempotente, solo per il clone
  locale. Il pre-commit è veloce e controlla: `git diff --cached --check`,
  secret scan, `ruff check` sui soli file Python in stage sotto
  `services/myagentd` (se `services/myagentd/.venv/bin/ruff` esiste) e version
  sync. Se uno strumento manca stampa un avviso e non blocca; gli hook leggono
  i file dal working tree, quindi tieni indice e working tree allineati. Un
  hook saltato con `git commit --no-verify` non esonera dal gate completo né
  dalla CI: il pre-commit non sostituisce `make check-all`.
- **Contratto API (contract-first).** `docs/api/openapi.yaml` è la fonte di
  verità: aggiorna prima lo spec e [docs/api/contract.md](docs/api/contract.md),
  poi rigenera il client con `pnpm api:generate` (scrive
  `apps/desktop/src/api/schema.d.ts`, da non modificare a mano) e verifica con
  `pnpm api:check` / `make api-check` che non ci sia drift. Il gate di
  conformità è `services/myagentd/tests/test_openapi_conformance.py` (incluso
  in `check.sh`): controlla staticamente route, listener e status contro lo
  spec ed esegue un campione di operazioni con `TestClient` e provider fake
  validando risposte e schema JSON. Se il contratto cambia, aggiorna spec,
  client, implementazione e test nella stessa pull request.
- **Workflow GitHub e collisioni di case.** `make workflows-check` esegue
  `actionlint` (dal `PATH` oppure `/tmp/actionlint`, se presente) sui file in
  `.github/workflows/` e `node scripts/check-case-collisions.mjs` se esiste; in
  CI gli stessi controlli sono eseguiti nel job `workflow-lint`. Non introdurre
  percorsi che differiscono solo per maiuscole/minuscole (rompono macOS e
  Windows). Se uno strumento non è disponibile localmente, il comando stampa
  un avviso e salta quel controllo.
- **Confini di proprietà e worktree condivisi.** Lo sviluppo può avvenire in un
  worktree condiviso tra più contributori e agenti: lead = infrastruttura e
  backend (`Makefile`, `scripts/`, `.githooks/`, `services/myagentd/`, CI,
  contratto API e documentazione operativa); Muse = UI
  (`apps/desktop/src/**`, `apps/desktop/scripts/screenshot.mjs`,
  `apps/desktop/README.md`, `docs/04-design-system.md`,
  `docs/screenshots/**`). Non usare `git add -A` né `git add .`: aggiungi solo
  i percorsi che hai modificato (`git add <percorso>...`), controlla
  `git status` prima di ogni commit e non toccare file di altri né
  `apicluster/`. Non eseguire reset, checkout o rebase distruttivi sul worktree
  condiviso. Le regole operative per gli agenti sono in [AGENTS.md](AGENTS.md).
- La **CI** (`.github/workflows/ci.yml`) esegue backend (Python 3.12/3.13),
  frontend (drift API, typecheck, test, `audit:css`, build), Tauri, Android,
  supply chain (SBOM/licenze) e controlli docs/OpenAPI (file chiave, YAML e
  Redocly, link, secret scan, version sync). Un fallimento va risolto prima del
  merge.
- Se la modifica cambia interfacce o comportamento, aggiorna test,
  documentazione e contratto API nella stessa pull request. Per la UI, aggiorna
  lo screenshot di riferimento in `docs/screenshots/` quando il cambiamento è
  visibile e dichiara se i dati mostrati sono demo o reali.
- Il merge è a discrezione dei maintainer dopo review e controlli verdi. I
  maintainer possono chiedere modifiche, rebase o squash preservando i
  `Signed-off-by`.

## Stile e qualità

- **Commit e Conventional Commits:** i messaggi seguono
  [Conventional Commits](https://www.conventionalcommits.org/it/v1.0.0/):
  `<tipo>[(scope)][!]: <descrizione>`, con tipo tra `feat`, `fix`, `docs`,
  `test`, `refactor`, `perf`, `chore`, `ci`, `build` e descrizione concisa
  all'imperativo; `!` o un footer `BREAKING CHANGE:` per i cambi incompatibili.
  Esempi dallo storico: `feat(api): ...`, `fix(release): ...`,
  `docs(changelog): ...`. Un commit = un cambiamento logico; firma sempre con
  `git commit -s` (DCO, vedi sopra). Il pre-commit veloce non sostituisce il
  gate locale `make check-all`, da eseguire prima della pull request.
- **Contratto API e workflow:** ogni modifica a `docs/api/openapi.yaml` o al
  comportamento delle route va accompagnata da `pnpm api:generate`, test di
  conformità (`services/myagentd/tests/test_openapi_conformance.py`) e
  contratto aggiornato; i file in `.github/workflows/` devono passare
  `make workflows-check` (actionlint e collisioni di case). Dettagli sopra, in
  «Pull request e verifica locale».
- **TypeScript/UI:** rispetta le opzioni già attive in
  `apps/desktop/tsconfig.json` (`strict`, `noUnusedLocals`,
  `noUnusedParameters`, `noUncheckedIndexedAccess`). Usa componenti React
  funzionali e hook, mantieni i tipi espliciti e i test con Vitest e Testing
  Library in ambiente jsdom. Segui token e pattern di
  [docs/04-design-system.md](docs/04-design-system.md); niente stringhe critiche
  hardcoded e niente contenuto non fidato renderizzato come HTML attivo.
- **Python:** Python 3.12+, FastAPI, Pydantic 2, SQLAlchemy 2 e Alembic
  (ADR-0002), type hint, validazione ai confini, test con fake deterministici;
  ruff, format, mypy e pytest via `make backend-check` o
  `services/myagentd/scripts/check.sh` (virtualenv in
  `services/myagentd/.venv`).
- **Android:** Kotlin + Jetpack Compose (ADR-0004) in `apps/android/`;
  onboarding e layer Ktor per health/pairing con test JVM; Keystore, chat,
  SSE, approvazioni e notifiche non ancora implementati. HTTPS obbligatorio
  tranne loopback; nessuna provider key sul dispositivo.
- Aggiungi test automatici per il comportamento nuovo o corretto; se non è
  possibile, spiega il motivo nella pull request.
- Gli errori devono essere azionabili e avere un `trace_id` dove previsto; non
  esporre stack trace, path host o segreti nelle risposte.
- Non introdurre dipendenze inutili. Per la policy sulle licenze vedi
  [ADR-0011](docs/adr/0011-license.md): MIT, BSD, Apache e ISC sono compatibili;
  MPL, LGPL, GPL e AGPL richiedono review e approvazione esplicita e non sono
  ammessi come default. Dichiara nella pull request ogni nuova dipendenza e la
  sua licenza; aggiorna NOTICE/SBOM quando richiesto.

## Segreti e dati sensibili

I segreti non vanno **mai** committati, e non vanno incollati in issue, pull
request, commenti, messaggi di commit, log, prompt, test, fixture o screenshot.
Questo include API key dei provider, token di sessione, password, cookie,
chiavi private, certificati con chiave, file `.env`, export del keyring e dati
personali di terzi.

- Non leggere, copiare o committare i file di segreti locali di `apicluster/`
  (`.env`, `apikeys.txt`, `data/`) né altri file analoghi.
- Nei test e nelle fixture usa segreti fittizi chiaramente non validi o dei
  mock; non usare chiavi reali nemmeno in repository privati.
- Controlla il diff e gli screenshot prima di ogni commit; la redazione è
  responsabilità di chi apre la pull request.
- Se hai esposto un segreto, **revocalo o ruotalo subito** presso il servizio
  interessato e segnalalo in privato secondo [SECURITY.md](SECURITY.md).
  Cancellare il commit non basta: la storia Git, i fork e le cache possono
  conservarlo.

## Documentazione, API e ADR

La documentazione è parte del prodotto: aggiorna i documenti interessati nella
stessa pull request che cambia comportamento, interfaccia o sicurezza. In
particolare [docs/03-security.md](docs/03-security.md) va aggiornato se cambia
il modello di minacce, le classi di rischio o i controlli; il contratto API in
`docs/api/` (e, quando presenti, lo schema OpenAPI e i client generati) va
aggiornato se cambia un'interfaccia.

Una **ADR** è richiesta per decisioni durevoli e costose da invertire: stack e
architettura, modello dati o API, modello di sicurezza e autonomia, licenze e
policy dipendenze, processo di rilascio. Non serve per fix locali o refactoring
limitati.

- Crea `docs/adr/NNNN-titolo-breve.md` con il numero successivo all'ultimo
  esistente; non riutilizzare numeri.
- Segui lo stile delle ADR esistenti: Stato (es. Accettato, con fase e data),
  Contesto, Decisione, Motivazione, Conseguenze, Alternative scartate,
  Riferimenti. Scrivi in italiano e collega i documenti interessati.
- Una decisione accettata non si riscrive in silenzio: una nuova ADR la
  sostituisce o la integra, spiegando perché.
- Aggiorna [docs/README.md](docs/README.md) e i collegamenti quando aggiungi o
  sposti documenti.

## Comportamento

Ci si aspetta rispetto, collaborazione e critica costruttiva: le review
riguardano il lavoro, non la persona. Non sono tollerati molestie, attacchi
personali, discriminazioni, spam o pubblicazione di dati privati. Chiunque
partecipi a issue, pull request, review o altre discussioni del progetto deve
seguire queste regole; i maintainer possono moderare o rimuovere contributi che
le violano. Non esiste ancora un Code of Conduct formale: questo documento
potrà essere affiancato da uno dedicato in futuro.

## Segnalare una vulnerabilità

Non aprire issue, pull request o discussioni pubbliche con dettagli di
vulnerabilità. Segui la procedura privata in [SECURITY.md](SECURITY.md), che
descrive anche versioni supportate, scope e tempi di risposta indicativi. Il
modello di sicurezza tecnico di riferimento è
[docs/03-security.md](docs/03-security.md).
