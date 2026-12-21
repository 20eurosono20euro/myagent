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
| `docs/` | Requisiti, architettura, sicurezza, design, roadmap, ADR, contratto API, ricerca | Presente |
| `apicluster/` | Repository locale separato con licenza MIT, usato solo come riferimento | Presente; **non modificare** |
| `services/myagentd/` | Backend `myagentd`: Python 3.12+, FastAPI, Pydantic 2, SQLAlchemy 2, Alembic (ADR-0002) | Previsto, non ancora presente |
| `apps/android/` | Client Android: Kotlin, Jetpack Compose (ADR-0004) | Previsto, non ancora presente |
| `packages/` | Pacchetti condivisi del workspace pnpm | Previsto, non ancora presente |

`apicluster/` è un progetto separato, con il proprio storico Git e la propria
licenza MIT. Non va modificato e non vanno letti o copiati i suoi file di
segreti locali (`.env`, `apikeys.txt`, `data/`). Se in futuro servirà estrarne
del codice, la decisione e l'attribuzione vanno gestite in una issue/ADR
dedicata e in [NOTICE](NOTICE).

La struttura bersaglio completa è in
[docs/02-architecture.md](docs/02-architecture.md); il backlog che la introduce
è in [docs/06-initial-tasks.md](docs/06-initial-tasks.md).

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
- Esegui dalla root del progetto i comandi frontend disponibili:

  ```
  pnpm install    # installa le dipendenze del workspace
  pnpm typecheck  # verifica TypeScript di apps/desktop
  pnpm test       # esegue i test Vitest di apps/desktop
  pnpm build      # typecheck + build Vite di apps/desktop
  pnpm dev        # avvia l'anteprima UI in sviluppo su 127.0.0.1
  ```

  Il progetto usa pnpm (il campo `packageManager` in `package.json` indica la
  versione richiesta). `pnpm dev` serve solo per lo sviluppo locale.
- Il backend è in `services/myagentd/`: `./scripts/check.sh` esegue ruff,
  format, mypy e pytest (321 test attesi). Il tooling e i comandi sono descritti
  in [services/myagentd/README.md](services/myagentd/README.md); non documentare
  comandi non ancora disponibili.
- La CI (`.github/workflows/ci.yml`) esegue backend (Python 3.12/3.13),
  frontend (typecheck, test, `audit:css`, build) e controlli docs/OpenAPI.
  Android, Tauri, screenshot, secret scan e SBOM non sono ancora in CI. Un
  fallimento va risolto prima del merge.
- Se la modifica cambia interfacce o comportamento, aggiorna test,
  documentazione e contratto API nella stessa pull request. Per la UI, aggiorna
  lo screenshot di riferimento in `docs/screenshots/` quando il cambiamento è
  visibile e dichiara se i dati mostrati sono demo o reali.
- Il merge è a discrezione dei maintainer dopo review e controlli verdi. I
  maintainer possono chiedere modifiche, rebase o squash preservando i
  `Signed-off-by`.

## Stile e qualità

- **TypeScript/UI:** rispetta le opzioni già attive in
  `apps/desktop/tsconfig.json` (`strict`, `noUnusedLocals`,
  `noUnusedParameters`, `noUncheckedIndexedAccess`). Usa componenti React
  funzionali e hook, mantieni i tipi espliciti e i test con Vitest e Testing
  Library in ambiente jsdom. Segui token e pattern di
  [docs/04-design-system.md](docs/04-design-system.md); niente stringhe critiche
  hardcoded e niente contenuto non fidato renderizzato come HTML attivo.
- **Python:** Python 3.12+, FastAPI, Pydantic 2, SQLAlchemy 2 e Alembic
  (ADR-0002), type hint, validazione ai confini, test con fake deterministici;
  ruff, format, mypy e pytest via `services/myagentd/scripts/check.sh`.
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
