# 06 — Piattaforma, packaging, CI/CD e release

> Analisi READ-ONLY del 21/12/2026 su `/home/neokov/MyAgent` (Fedora 44, host di sviluppo).
> Fonti: `.github/workflows/ci.yml`, `Makefile`, `services/myagentd/pyproject.toml` + `scripts/check.sh`, `package.json`/`apps/desktop/package.json`, `apps/android/app/build.gradle.kts`, `docs/05-roadmap.md`, `docs/06-initial-tasks.md`, `docs/02-architecture.md` §3/§12, `docs/03-security.md` §13–15, ADR-0001/0002/0004/0011, `docs/research/technology-and-platforms.md` §3/§7, `RIPRESA-PROGETTO.txt`. Comandi ambiente eseguiti senza modifiche.

## 1. Cosa esiste oggi (verificato)

1. `ci.yml`: 3 job (`backend`, `frontend`, `docs`) su push/PR/workflow_dispatch, `permissions: contents: read`, concurrency, timeout 15/15/10 min; nessun segreto, nessun artifact, nessun deploy.
2. Backend: matrix Python **3.12/3.13**, `pip install -e ".[dev]"` (senza lockfile), `scripts/check.sh` = ruff check + format + mypy + pytest (`PYTHON=python`).
3. Frontend: pnpm frozen-lockfile (Node 22, pnpm 11.28.5 da `packageManager`), `typecheck`, `test`, `audit:css`, `build`.
4. Docs: presenza di 16 file chiave, YAML OpenAPI valido, Redocly pinnato `@redocly/cli@2.97.0`.
5. **Non coperto**: Tauri, Android, screenshot/E2E, firme, SBOM/license, secret scan, CVE, drift client, release/artifacts; esiste solo `ci.yml` (niente `release.yml`, Dependabot, Renovate) e **`git remote` è vuoto** (nessuna CI eseguita, nessun tag).

## 2. Gap per area

**Guscio Tauri 2 (F-01).** Non esiste `src-tauri/` (`Cargo.toml`, `tauri.conf.json`, capability, CSP, icone, updater). Ambiente: `rustc/cargo 1.99.1` presenti, niente `rustup` né `tauri-cli`; runtime `webkit2gtk4.1 2.54.2`, `libsoup3`, `gtk3` installati, ma **mancano i pacchetti -devel** (`webkit2gtk4.1-devel`, `libsoup3-devel`, `gtk3-devel`, `libappindicator-gtk3-devel`, `librsvg2-devel`, `libxdo-devel`): Tauri non compila. Niente tray, notifiche, autostart, single-instance, deep-link; niente gating capability/CSP. **Sidecar/daemon**: l'architettura prevede sidecar PyInstaller onedir in local mode e `systemd --user myagentd.service` in server mode: nessuno dei due esiste; la CLI ha solo `serve|doctor|version|admin-token|bootstrap-token` (B-14 aperto: manca `status/start/stop`). **Pairing/bootstrap/keyring**: backend ha bootstrap-token, pairing, refresh e vault keyring/passphrase; il desktop è a fixture, senza client TS né adapter keyring OS per il token. **Updater**: assente; serve chiave dedicata offline e non copre RPM/DEB (solo AppImage/.app/MSI) — su Fedora resta a `dnf`.

**Packaging.** Fedora: nessun `.spec`, unit systemd, `.desktop`, AppStream o icona (solo `mark.svg`); `rpmbuild`/`rpm-build`/`systemd-rpm-macros` mancanti (`docker`/`podman` presenti → build in container). Ubuntu/Debian: `dpkg-deb` c'è, mancano `debhelper`/`fakeroot`; nessun DEB né repo APT/InRelease. AppImage: niente `appimagetool`/`linuxdeploy`; Flatpak: `flatpak` c'è, `flatpak-builder` no, ed è solo thin client per ADR-0001. Windows/macOS: nessun tool (msitools/wixl/nsis/mingw/osxcross) né runner/certificati; roadmap li mette in Fase 9 verso 1.0.

**Android.** Build debug soltanto: nessun `signingConfig` release, niente minificazione, niente APK/AAB pubblicabile. `versionCode=1`, `versionName=0.1.0-preview`. JDK 17 e Android SDK 37.2/build-tools 36 vivono in `/tmp` (java di sistema = 25); wrapper Gradle 9.9.4 nel repo; nessun job CI, nessun test su device/emulatore, nessun flavor F-Droid/Play, nessun keystore.

**CI qualità.** Screenshot solo manuali (`scripts/screenshot.mjs` con `playwright-core` e `CHROMIUM_PATH` hardcoded): fuori CI, nessuna baseline visual, nessun axe/Pa11y, `pnpm verify` non li include, `make screenshot` copre 3 schermate su 4. Niente secret scan, CVE scan (`pip-audit`, `pnpm audit`, `trivy`/osv), license policy (ADR-0011), SBOM, provenance/SLSA, drift dei client, link-check markdown. Le 7 `uses:` sono su **tag mobili** (`@v7`…), non su SHA. Python senza lockfile (`uv.lock`/requirements assenti) nonostante `docs/03` §13; pnpm-lock e catalogo Gradle ci sono.

**Release e deploy.** Nessun workflow di release, upload, canale o ambiente protetto; nessun tag, changelog, note, checklist Q-06; nessuna procedura di rollback o test upgrade; chiavi di firma non definite. **Versioning incoerente**: Python `0.1.0.dev0`, root/desktop/Android `0.1.0-preview`; nessuna fonte unica né policy SemVer. **Backup/restore (B-11) assente**: nessun endpoint/CLI di backup o ripristino (grep su router e CLI), nessun test in directory pulita (criterio MVP 6 non soddisfatto). **Diagnostica**: `doctor`, `/health` e log JSON redatti esistono; A-11 (report diagnostico, metriche locali, export/support bundle) no. **Docs utente/installazione/runbook** assenti (README = anteprima dev). Q-05 (pen test) assente.

### Aggiornamento C4 (22/12/2026) — guscio Tauri reale e RPM Fedora

Lo stato sopra è quello dell'analisi del 21/12; dopo C4 il quadro è cambiato:

- **Guscio Tauri 2 (F-01) — fatto in `apps/desktop/src-tauri/`**: tray con
  stato servizio e avvio/arresto/riavvio via adapter allowlist
  `systemctl --user` (doppio clic per fermare), chiusura finestra → tray,
  single-instance, `--hidden` per autostart, notifiche (plugin notification),
  autostart (plugin autostart) e comandi nativi `native_bootstrap`,
  `native_step_up`, `native_refresh`, `keyring_save/load/clear_session`,
  `native_notify`, `autostart_get/set`, `service_status`, `service_action`.
  Capability `core:default`; CSP self + IPC + solo `127.0.0.1:8765/8766`;
  `withGlobalTauri: true` (nessuna dipendenza npm aggiunta); updater spento
  (su RPM l'aggiornamento resta `dnf`). Dettagli e contratto JS:
  [ADR-0024](../adr/0024-tauri-shell-and-packaging.md) e
  `apps/desktop/src-tauri/README.md`.
- **RPM reale (`packaging/myagent-desktop.spec` + `packaging/build-rpm.sh`)**:
  binario, desktop entry, icona, AppStream, unità `systemd --user`, launcher
  `/usr/bin/myagentd`, installer `/usr/bin/myagentd-install-daemon` e sorgenti
  del daemon in `/usr/lib/myagent/daemon`; venv per-utente in
  `~/.local/share/myagent/venv` (niente sidecar PyInstaller, ADR-0023). Build
  in container `fedora:42`; evidenza in ADR-0024. Firma RPM e repo non fatti.
- **Restano aperti**: collegamento delle schermate della UI ai comandi nativi
  (B2/F-02, lato UI/Muse), firma RPM, DEB/AppImage/Flatpak e updater (oltre
  0.1). **B-14 fatto il 22/12/2026:** lock single-writer (`<data_dir>/myagentd.lock`),
  `myagentd status/start/stop`, hardening dell'unità e test in
  `tests/test_cli_lifecycle.py`; resta la verifica con `systemd --user` vivo
  (bus utente/linger), come già dichiarato per il tray C4. **Aggiornato dopo C4**: backup/ripristino (B-11) è
  implementato (API admin + CLI, 9 test in directory pulita, vedi
  `docs/api/contract.md` §8 e `services/myagentd/README.md`); job CI Tauri
  aggiunto in `.github/workflows/ci.yml` (ubuntu-24.04: fmt/clippy/test/build
  release con dist Vite); `httpx` è ora tra le dipendenze runtime in
  `services/myagentd/pyproject.toml` (rimosso il workaround dall'installer).

### Aggiornamento 23/12/2026 — release, backup, SVC-06, supply chain

- **B-14 fatto**: lock single-writer `flock` su `<data_dir>/myagentd.lock`,
  `myagentd status [--json]/start/stop` (systemd --user con argomenti fissi o
  fallback processo con pidfile 0600/log), unità hardened
  (`NoNewPrivileges`, `PrivateTmp`, `ProtectSystem=full`, `KillMode=mixed`;
  `ProtectHome` assente per i progetti in `$HOME`), 8 test in
  `tests/test_cli_lifecycle.py`; `systemd-analyze verify` ok (manca solo
  `/usr/bin/myagentd` su host). Resta la verifica con `systemd --user` vivo.
- **SVC-06 fatto**: backup automatico SQLite WAL-safe pre-migrazione in
  `<data_dir>/backups/pre-migrations/` (manifest+sha256, ultimi 5, fail-safe,
  `MYAGENTD_MIGRATION_BACKUP=0`), `restore_pre_migration_backup(...)`, 22 test in
  `tests/test_migration_backup.py`; è uno snapshot DB completo non cifrato.
  Resta il blocco esplicito su schema più nuovo del software.
- **Backup hardening (B-11 follow-up)**: restore atomico (rename staging su
  target nuovo/vuoto; swap `target → .previous → staging` con `--force`),
  restore concorrente sullo stesso target → 409 `restore_failed`, fix URI SQLite
  con spazi/`?`/`#`, 12 test in `tests/test_backup_upgrade.py`.
- **API spec'd** implementate: `GET /commands`, `GET /workspace`,
  `GET /projects/{id}/instructions`, `GET/PATCH /settings` (admin, ETag/If-Match,
  merge parziale, audit, persistenza in `app_settings[key=settings]`; valori
  persistiti ma non ancora applicati al runtime), 7 test in
  `tests/test_spec_endpoints.py`.
- **Sicurezza batch 2**: F-05 (coda trattenuta sui delta SSE), F-15 (cancel
  pairing solo admin o richiedente con code+nonce; list filtrato per workspace;
  hint admin corretto), F-16 (DNS/SSRF su `base_url` provider), F-10 (shard
  256 per token/ID sconosciuti); 11 test in
  `tests/test_security_residuals_2.py`. Residui in docs/03-security.md.
- **CI/QA**: azioni GitHub pinnate a SHA; job `supply-chain` (Python 3.13
  `pip-audit` senza vulnerabilità dopo pin `pip==26.3.1`, `pip-licenses`,
  SBOM CycloneDX Python/Node/Rust, license-check ADR-0011 con eccezioni
  permissive riviste e 10 warning MPL-2.0; artefatti `sbom-and-licenses` e
  `python-supply-chain`); job **Android** verde; **Dependabot** (PR #2/#3
  verdi); `VERSION` unico + `version-sync` in CI; `docs-link-check` e
  `secret-scan` in CI.
- **Release**: `.github/workflows/release.yml` (tag `v*` + dispatch; verifica
  VERSION, `pnpm verify`, secret/link check, RPM in container `fedora:42`,
  SHA256SUMS, release GitHub con note da CHANGELOG, prerelease se `-preview`,
  SBOM best-effort dalla CI; RPM **non firmato**), `CHANGELOG.md`,
  `docs/release.md` (runbook release/upgrade/rollback), `scripts/release-checksums.mjs`.
  Non eseguito realmente (nessun tag); restano tag protection, GPG/COPR,
  updater.
- **Test**: backend **483 pytest**; UI 64 Vitest (branch UI di Muse in
  revisione separata); Rust 26 test + 1 ignored.

## 3. Prerequisiti (prima dei pacchetti)

1. Contratto stabile + client TS generato (T-05, chiusura drift in `api-conformance.md`); altrimenti il guscio si lega a un'API che cambia.
2. Desktop collegato (F-02): health, bootstrap/pairing, keyring, token in memoria/keyring; poi shell F-01.
3. Ciclo di vita servizio B-14 (status/start/stop/doctor, lock, health) e decisione ADR: local mode = sidecar o unità systemd.
4. Backup/ripristino B-11 (criterio MVP 6) e backup pre-migrazione.
5. Host/CI: installare i `-devel` (serve root, non disponibile in questa sessione), tool RPM; creare il remote GitHub e gli ambienti/segreto protetti; avviare subito GPG, keystore Android e (per 1.0) Authenticode/Apple, per i tempi di rilascio.
6. Fonte unica di versione + changelog + scheletro docs utente.

## 4. Piano ordinato (max 12)

| # | Task | Effort | Dip. | Criteri di accettazione / verifica | Dopo 0.1 |
|---|---|---|---|---|---|
| 1 | **T-03** POC Tauri + gate WebKitGTK (T-06) | S/M | — | Installare `-devel`; finestra che carica `dist` con tray/notifica/single-instance; misurare avvio a freddo e RSS; RPM in container Fedora. Verifica: `pkg-config --modversion webkit2gtk-4.1`, `cargo build`; ADR con esito (procedi/Electron) | — |
| 2 | **Q-01** Igiene supply chain | S | — | Gitleaks, Actions su SHA, Dependabot (pip/npm/cargo/gradle/actions), lock Python con hash, `pip-audit` + `pnpm audit`, license scan vs ADR-0011, SBOM CycloneDX come artifact. Verifica: job fallisce su segreto piantato e su licenza vietata | Provenance SLSA, firma artefatti |
| 3 | **Q-02** CI Tauri/Android/screenshot | M | 1 | Job Tauri (`ubuntu-latest` + apt webkit2gtk4.1-dev + clippy/test), Android (`testDebugUnitTest lintDebug assembleDebug`), screenshot Playwright con Chromium pinnato e `CHROMIUM_PATH` parametrizzato, link-check docs, cache Cargo/Gradle. Verifica: PR verde + artifact | Visual multi-OS, E2E Tauri |
| 4 | **B-14** CLI ciclo di vita + unità systemd | S/M | — | **Fatto (22/12/2026):** `myagentd status [--json]`/`start`/`stop` (systemd --user con argomenti fissi oppure fallback processo con pidfile 0600/log), lock single-writer `flock` su `<data_dir>/myagentd.lock` (secondo `serve` exit 3), unità `myagentd.service` con hardening conservativo (NoNewPrivileges, PrivateTmp, ProtectSystem=full, KillMode=mixed; ProtectHome assente per progetti in $HOME); `systemd-analyze verify` ok (solo /usr/bin/myagentd assente su host); test `tests/test_cli_lifecycle.py` (8). Restano: verifica con systemd --user reale (bus utente) e linger/server mode | Linger/server mode |
| 5 | **B-11** Backup/ripristino | S/M | — | Snapshot consistente (SQLite online), integrità, esclusione segreti, restore asincrono; test in directory pulita e upgrade/rollback (NFR-REL-2) | Backup completo cifrato |
| 6 | **Versioning + scaffolding release** | S | — | Fonte unica (es. `version.txt`) propagata a pyproject/package/Android; SemVer; script bump + changelog; tag; `release.yml` draft con artifact. Verifica: script di coerenza in CI | Canali beta |
| 7 | **F-02 + F-01** Desktop collegato + shell Tauri | L | 1,2,6 | Client TS, pairing/bootstrap + keyring, tray, notifiche, autostart, single-instance, capability minime, CSP, updater spento su RPM. Verifica: E2E install→pair→chat su macchina pulita, token non in localStorage, `cargo clippy/test` | Deep-link, updater AppImage |
| 8 | **Q-03** RPM Fedora (desktop + daemon + unit + desktop file + icona) | M | 4,7 | Spec, dipendenze runtime (`webkit2gtk4.1`, `libappindicator` se tray), AppStream, unità. Verifica: `rpm -qpR/-qlp`, install pulita in container/VM → chat, upgrade e rimozione conservano i dati | DEB, AppImage, Flatpak thin, apt repo |
| 9 | **N-05** Firma Android + CI | S/M | 3 | Keystore in secret CI, `signingConfig` release, versione dalla fonte unica, APK artifact. Verifica: `apksigner verify`, install su device/emulatore, pairing via tailnet + approvazione/rifiuto remoti | Flavor F-Droid/Play, push |
| 10 | **Q-03** Docs utente + runbook | M | 4,5,8 | Installazione Fedora, prerequisiti, provider, pairing, sicurezza, backup/ripristino, troubleshooting, upgrade/rollback. Verifica: utente nuovo completa install→chat seguendo i docs; link-check in CI | Sito, traduzioni |
| 11 | **A-11** Diagnostica/monitoraggio | S | 4 | Report versioni/DB/errori senza segreti, `doctor --json`, support bundle, verifica retention/rotazione log. Verifica: test nessun segreto nel report | Telemetria opt-in, metriche |
| 12 | **Q-05 + Q-06** Red team interno + release 0.1 | M | tutte | Threat model review e remediation; checklist 0.1, changelog, note, SBOM, RPM+APK firmati, checksum, rollback provato. Verifica: install pulita, upgrade dalla RC e rollback senza perdita dati | Pen test esterno, Win/macOS, updater |

**Rimandare oltre 0.1:** Windows/macOS (Fase 9 → 1.0), DEB/AppImage/Flatpak e updater Tauri, canali beta, telemetria, provenance/SLSA, pen test esterno, flavor Play/F-Droid e push (N-04/N-07).

## 5. Rischi

- **WebKitGTK su Fedora**: runtime 2.54.2 ok ma `-devel` assente; resa tray/notifiche dipende da `libappindicator`; build su base troppo nuova alza la glibc minima (usare container Ubuntu 22.04/Debian 12); su Fedora l'updater Tauri non copre l'RPM (resta `dnf`). Mitigazione: gate #1 time-boxed, fallback Electron già previsto da ADR-0001. **Esito gate (22/12, ADR-0023):** build Tauri 2.13.1 + RPM POC riusciti in container `fedora:42` (binario 4,26 MiB, 0 warning, smoke headless e single-instance ok), glibc minima 2.39; tray/notifiche non ancora verificati; si procede con Tauri 2.
- **Sidecar Python**: peso (decine di MB), avvio a freddo, falsi positivi AV, firma per OS, doppio runtime e drift di versione (CI 3.12/3.13, host 3.14); decidere presto sidecar vs unità systemd per non duplicare pacchetti.
- **Cross-OS**: questa macchina non può produrre MSI/DMG né firmare; niente `gh`, runner hosted assenti; certificati con lead time lungo → 0.1 Fedora-first, il resto dopo.
- **Risorse CI**: build Rust + Gradle pesanti; serve cache e timeout; runner Ubuntu non hanno webkit2gtk4.1 di default (apt + licenze SDK Android); screenshot Chromium ≠ resa WebKitGTK (baseline separate).
- **Firme**: perdita della chiave updater/APK = incidente di prodotto; custodia offline e rotazione da documentare; segreti solo in ambienti protetti con reviewer.
- **Scope 0.1**: la "0.1 completa" della roadmap include Android remoto (Fase 8) mentre Android è ancora mock; dichiarare 0.1 senza desktop collegato né backup sarebbe disonesto.

## Top 5

1. **Gate #1**: POC Tauri e decisione WebKitGTK/Electron con numeri (rischio più alto, sblocca packaging).
2. **Desktop collegato** (client TS + pairing/keyring) e shell Tauri F-01/F-02: senza questo il pacchetto installa una vetrina.
3. **B-14 + B-11**: servizio gestibile (unità) e backup/ripristino verificato, criteri MVP 1 e 6.
4. **Igiene CI/supply chain** (#2/#3): secret scan, lock, SHA, SBOM, job Tauri/Android/screenshot; oggi la CI copre solo Python/React/docs.
5. **Release 0.1** (#6/#8/#9/#10/#12): versione unica, RPM+APK firmati, changelog, docs install/rollback.

## Definizione di "release 0.1 installabile"

Su Fedora (corrente e base compatibile) e Android, un utente esterno senza toolchain di sviluppo:

1. installa l'**RPM firmato** (desktop Tauri + daemon + unità `systemd --user` + icona/desktop file) con `dnf`; al primo avvio pairing/bootstrap, stato del servizio in tray e UI, nessun browser; l'APK **firmato** si installa e si associa via tailnet;
2. configura un provider con due chiavi cifrate e un modello, fa chat in streaming, riavvia app e servizio e ritrova la conversazione;
3. esegue un run agentico reale con piano, tool call, approvazioni e costo, e lo ferma/riprende; da Android approva/rifiuta e revoca il dispositivo;
4. esporta un backup e lo ripristina in una directory pulita senza perdere configurazioni, conversazioni e memoria;
5. aggiorna da una RC precedente e torna indietro senza perdita dati; `dnf remove` conserva i dati utente;
6. riceve artefatti con **checksum, SBOM, changelog e note**, docs di installazione/backup/rollback, nessun segreto in log/artefatti, CI verde (secret scan, SBOM, test, build Tauri/Android/UI).

Fuori da 0.1: Windows/macOS, AppImage/Flatpak/DEB, updater in-app, notifiche push, multi-utente.
