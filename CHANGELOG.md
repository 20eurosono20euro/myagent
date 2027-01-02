# Changelog

Tutte le modifiche rilevanti di mYagent sono documentate in questo file.

Il formato segue [Keep a Changelog](https://keepachangelog.com/it/1.1.0/) e il
versionamento segue [Semantic Versioning](https://semver.org/lang/it/). Il file
`VERSION` alla radice è la fonte unica della versione: il processo di release
(bump, tag, workflow, verifica, upgrade/rollback) è in
[docs/release.md](docs/release.md).

## [Unreleased]

Nessuna modifica in lavorazione.

## [0.1.0-preview] - 2026-12-23

Prima anteprima della MVP desktop per Fedora: guscio Tauri 2 + daemon locale
`myagentd`, RPM **non firmato**, backup/ripristino e client API generato.
Non è una 1.0: vedi "Limiti noti" qui sotto.

### Added

- **Base già presente in `main` prima di questa anteprima**: daemon locale
  `myagentd` (FastAPI, due listener solo loopback: operatore `127.0.0.1:8765`,
  admin `127.0.0.1:8766`), SQLite WAL con Alembic, vault AES-256-GCM, auth con
  bootstrap/pairing/refresh e step-up admin, provider con pool multi-chiave,
  harness con run durevoli, tool, policy, approvazioni hash-bound, sandbox
  bubblewrap, streaming, checkpoint/rewind, subagenti read-only, verifier,
  definizioni di workflow/agenti/team; client Android con layer Ktor e
  schermate iniziali (debug, non pubblicabile).
- **A2/A3 — Tauri 2 e auth desktop locale**: POC Tauri 2 compilato in container
  Fedora e decisione sidecar/systemd (ADR-0023); flusso desktop locale
  bootstrap/pairing/step-up con file monouso `0600`, token in memoria e admin
  non esposto in rete (ADR-0022).
- **A4 — UI onesta**: stato predefinito vuoto/"Non collegato", modalità
  esempio esplicita con marker unico, stati vuoti/errore/caricamento, target
  accessibili, rimozione dei dati inventati non etichettati.
- **B1 — Client TS generato da OpenAPI**: `apps/desktop/src/api/` con
  `schema.d.ts` rigenerabile, `ApiClient` (listener operatore/admin,
  `Idempotency-Key`, refresh 401 single-flight), `TokenStore` in memoria,
  `AuthService`, `ConnectionMonitor` e gate di drift `pnpm api:check`.
- **C3 — Verifier indipendente**: reviewer configurabile
  (`MYAGENTD_VERIFIER_PROVIDER_ID/MODEL/REQUIRE_INDEPENDENT` e override
  `input.verifier`), etichette veritiere `model_self_review` / `independent` /
  `independent_unavailable`, fail-closed senza fallback silenzioso; evidenze
  reali invariate.
- **B-11 — Backup e ripristino**: snapshot SQLite online WAL-safe + configurazione
  non segreta in `<data_dir>/backups/*.myagentbackup` (manifest e checksum;
  `include_secrets=true` cifra il payload con AES-256-GCM e chiave Argon2id);
  API admin `POST /backup`, `GET /backups`, `POST /backups/{id}/restore`,
  `GET /restores/{id}`; CLI `myagentd backup|restore` (headless; ripristino
  in-place a daemon fermo con `--force`).
- **C4 — Guscio Tauri 2 reale e RPM Fedora**: tray con stato/avvio/arresto/
  riavvio del servizio, chiusura finestra nel tray, single-instance,
  `--hidden`, notifiche, autostart, comandi nativi per bootstrap/step-up/
  refresh/keyring, CSP ristretta e capability minime; RPM reale
  `myagent-desktop` con guscio, sorgenti del daemon + launcher/installer del
  venv per-utente, unità `systemd --user`, desktop entry, AppStream e icone.
  Installazione pulita e smoke headless verificati in container; guida in
  [docs/user/fedora-install.md](docs/user/fedora-install.md).
- **SVC-06 — Backup automatico pre-migrazione**: prima di un upgrade Alembic
  (DB esistente, revisione != head) snapshot SQLite WAL-safe completo in
  `<data_dir>/backups/pre-migrations/<from>_to_<head>_<UTC>.sqlite3` (dir 0700,
  file 0600) con manifest JSON (sha256, size, db, versione), ultimi 5
  conservati, fail-safe (se il backup fallisce la migrazione non parte),
  `MYAGENTD_MIGRATION_BACKUP=0` per disabilitare, `restore_pre_migration_backup()`.
  Snapshot non cifrato: contiene anche le tabelle dei segreti.
- **API del contratto implementate**: `GET /commands` (registro slash statico
  veritiero: 6 `available`, 5 `planned` con motivo), `GET /workspace`
  (workspace locale, versione schema, limiti reali), `GET
  /projects/{id}/instructions` (native > AGENTS.md > CLAUDE.md, cap 16k,
  delimitatori non fidati), `GET/PATCH /settings` (solo admin recente, ETag
  `"<version>"`, `If-Match` 412, merge parziale, audit redatto, persistenza in
  `app_settings[key=settings]`; i valori non sono ancora applicati al runtime).
- **Diagnostica, log e audit**: `GET /diagnostics` (versioni, DB/migrazioni,
  vault senza segreti, sintesi provider dallo stato `health` persistito senza
  probe di rete, log recenti), `GET /logs` (lettura bounded e ri-redatta di
  `myagentd.log` + rotazioni, filtri e cursore), `GET /audit/events` (filtri e
  outcome/attore derivati conservativamente, `details` ri-redatti),
  `GET /audit/export` (verifica dell'intera catena SHA-256, caveat espliciti per
  export filtrato/troncato, nessun checkpoint persistito).
- **Conversazioni — export/import/compact**: `POST /conversations/{id}/export`
  (markdown/json redatto, allegati solo metadati), `POST /conversations/import`
  (validazione stretta, nessun tool/run, 201+Location, idempotenza, 400/413/409),
  `POST /conversations/{id}/compact` (rotta presente ma risponde onestamente
  `409 invalid_state`: il motore non ha ancora il job di compattazione, niente
  riepiloghi finti).
- **B-14 — Ciclo di vita del daemon**: `myagentd status [--json]` (exit 0
  attivo / 4 non attivo), `start`, `stop`; lock single-writer
  `flock` su `<data_dir>/myagentd.lock` (una seconda istanza `serve` esce con
  codice 3); unità `systemd --user` con hardening conservativo.
- **CI/QA**: job backend (Python 3.12 e 3.13), frontend, Tauri Linux (fmt,
  clippy, test, build release), Android (unit test, lint, APK debug), docs
  (OpenAPI, link Markdown, secret scan, coerenza versione) e **supply-chain**
  (azioni GitHub pinnate a SHA; `pip-audit` senza vulnerabilità nei deps,
  `pip` pinnato 26.3.1; SBOM CycloneDX Python/Node/Rust; license policy
  ADR-0011 con 0 violazioni e 10 warning MPL-2.0; eccezioni permissive riviste
  Zlib/Unicode-3.0/BlueOak-1.0.0/OFL-1.1); Dependabot per
  actions/pip/npm/cargo/gradle; fonte unica di versione `VERSION` con
  `scripts/version-sync.mjs`.
- **Release**: workflow `release.yml` su tag `v*` e `workflow_dispatch`
  (RPM in container, `SHA256SUMS`, note da questo changelog, prerelease per i
  suffissi come `-preview`) e runbook [docs/release.md](docs/release.md).

### Changed

- **A1 — Contratto API allineato e gate di conformità**: `Idempotency-Key`
  obbligatoria su `POST /runs` e decisioni, `202` su pause/resume/cancel,
  `Location`/`ETag` coerenti, filtro `since` sui run, `series`/`requests`/
  display name nell'usage, blocchi `tool_call`/`tool_result` nei messaggi,
  tag `admin` su `/models/refresh`; test automatico che valida route, stato,
  header e JSON Schema contro OpenAPI, inclusa la 404 runtime delle route
  admin sul listener operatore.
- **Versione da fonte unica**: `VERSION` (`0.1.0-preview`) propagata da
  `node scripts/version-sync.mjs --write` a npm/desktop/Android
  (`0.1.0-preview`), Python/PEP 440 (`0.1.0.dev0`), Cargo/Tauri/RPM (`0.1.0`).
- **Documentazione di installazione Fedora** in
  [docs/user/fedora-install.md](docs/user/fedora-install.md) e ADR 0022/0023/
  0024.

### Fixed

- **C5 — Residui di sicurezza**: redazione centralizzata su audit/note/
  approvazioni/piano; F-14 (`max_tokens` al provider limitato dal budget
  residuo, controllo post-chiamata, token stimati su stream interrotti);
  F-12 (limiti su `fs.read`, `input.task`, deadline DNS/`http.fetch`,
  `list_approvals` paginato); F-13 (ticket SSE legato al device,
  `X-RateLimit-*`, cursore/gap per workspace); F-09 (rewind con
  `dirfd`/`O_NOFOLLOW`); F-04 (`AGENTS.md`/`CLAUDE.md` come contenuto non
  fidato delimitato). Test di regressione dedicati.
- **Dipendenze**: `httpx` dichiarato tra le dipendenze runtime di `myagentd`.
- **E2E desktop smoke**: `scripts/e2e-desktop.mjs` (`make`? no: `pnpm e2e:desktop`)
  avvia un `myagentd serve` reale in directory temporanea (vault passphrase usa e
  getta, provider fake) e il `vite preview` del `dist`; verifica health, bootstrap,
  provider fake, conversazione/turno, run completato, messaggi, SSE con Bearer e
  ticket, export/import, asset del preview; smoke headless con `playwright-core`
  già presente (shell renderizzata, nessun errore di pagina, fetch cross-origin
  verso /health del daemon). Workflow `.github/workflows/e2e-desktop.yml`
  (PR + dispatch, permessi read, concorrenza, azioni a SHA).
- **Igiene repository e gate locale (infrastruttura, ispirata a DeepSeek Harness e
  Hermes)**: `.gitattributes` (LF canonico, binari, generati), template issue
  YAML e PR, `CODEOWNERS` (mappa delle aree lead/Muse), `AGENTS.md` root con
  mappa del repo, comandi, contract-first, versione unica e confini di
  ownership; `Makefile` con `backend-check`, `api-check`, `docs-check`,
  `workflows-check`, `check-all`, `hooks`, `clean`; `scripts/check-all.sh`
  (gate locale completo con riepilogo); `.githooks/pre-commit` +
  `scripts/install-git-hooks.sh`; `scripts/check-case-collisions.mjs`; CI con
  `workflow_dispatch`, `permissions: contents: read`, `concurrency` (annulla
  solo PR), `timeout-minutes` per job e nuovo job `workflow-lint` (YAML,
  actionlint v1.7.7 verificato con sha256, shellcheck, collisioni di case);
  `CONTRIBUTING.md` aggiornato; nota in
  [docs/research/harness-infrastructure-notes.md](docs/research/harness-infrastructure-notes.md).
  Fix del test flaky `_free_port` in `test_cli_lifecycle.py`.
- **Hardening backup/ripristino**: restore atomico su target nuovo/vuoto
  (rename della staging), `--force` = swap della directory con hardlink dei
  file extra (niente symlink seguiti, sidecar SQLite stale rimossi), restore
  concorrente sullo stesso target → `409 restore_failed`, fix URI SQLite per
  target con spazi/`?`/`#`; `--no-verify` salta solo i checksum; test di
  upgrade/rollback e CLI/corruzione.
- **Sicurezza batch 2**: F-05 (coda trattenuta sui `message.delta` per segreti
  spezzati tra chunk), F-15 (cancel pairing solo admin o richiedente con
  code+nonce; `GET /auth/pairings` filtrato per workspace; hint step-up
  corretto), F-16 (DNS/SSRF su `base_url` provider con timeout; loopback/
  privati/link-local/metadata rifiutati salvo adapter locale),
  F-10 (token/ID sconosciuti in 256 shard SHA-256 invece del bucket unico del
  peer).

### Limiti noti (0.1.0-preview)

- **RPM non firmato** (`rpm -qpi` mostra "Signature: none"): nessuna chiave
  GPG, nessun repository COPR/`dnf`; scaricare gli asset solo dalla pagina di
  release e verificare `SHA256SUMS` (`sha256sum -c SHA256SUMS`). Firma RPM,
  COPR e aggiornamenti firmati sono lavoro futuro (vedi
  [docs/release.md](docs/release.md)).
- **Updater Tauri disattivato**: su Fedora l'aggiornamento è `dnf`; l'updater
  non copre l'RPM.
- **UI non ancora collegata** ai comandi nativi del guscio (bootstrap,
  pairing, step-up, keyring, notifiche, autostart) né al flusso live della
  conversazione: la finestra mostra tray e stato del servizio, ma il
  bootstrap/pairing dalla UI non si completa. Per la CLI/HTTP locale vedi
  [docs/user/fedora-install.md](docs/user/fedora-install.md).
- **Verifiche su desktop reale non fatte**: tray, notifiche e keyring sono
  verificati in container headless o a livello di codice; il round-trip su un
  Secret Service sbloccato e la resa su GNOME/KDE/X11/Wayland vanno collaudati
  a mano. `myagentd status/start/stop` non sono stati provati con
  `systemd --user` vivo (solo fake/monkeypatch).
- **Piattaforme**: solo Fedora 42 (glibc ≥ 2.39, WebKitGTK 4.1); niente DEB,
  AppImage o Flatpak; Windows/macOS non supportati. Android è a livello di APK
  debug, senza firma release. Il daemon non ha sidecar PyInstaller: il primo
  `myagentd-install-daemon` richiede rete/PyPI.
- **SBOM/license**: quando il workflow CI li genera sullo stesso commit,
  vengono allegati alla release (best effort); il workflow di release non li
  rigenera.

[Unreleased]: https://github.com/20eurosono20euro/myagent/compare/v0.1.0-preview...HEAD
[0.1.0-preview]: https://github.com/20eurosono20euro/myagent/releases/tag/v0.1.0-preview
