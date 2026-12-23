# Release, aggiornamento e rollback — runbook

Runbook operativo per le release di mYagent (MVP desktop Fedora, sottoinsieme
Q-03/Q-06). Descrive come si taglia una release, cosa produce il workflow
[`release.yml`](../.github/workflows/release.yml), come si verificano gli asset,
come si aggiorna e si torna indietro su Fedora, e **cosa non è ancora fatto**
(firma RPM, COPR, updater).

Stato attuale: l'artefatto pubblicato è l'RPM `myagent-desktop` **non
firmato**; la release viene creata dal workflow `Release` a partire dal tag
`v<versione>`, con `SHA256SUMS` e note estratte da
[CHANGELOG.md](../CHANGELOG.md). Il workflow non firma nulla e non usa secret
oltre al `GITHUB_TOKEN` effimero. Per l'installazione utente e i limiti della
build vedi [docs/user/fedora-install.md](user/fedora-install.md).

## 1. Cosa viene pubblicato

Per un tag `v<versione>` (es. `v0.1.0-preview`) la GitHub Release contiene:

| Asset | Origine | Note |
|---|---|---|
| `myagent-desktop-<base>-1.fc42.x86_64.rpm` | `apps/desktop/src-tauri/packaging/build-rpm.sh` in container `fedora:42` | `<base>` = versione senza suffisso (`0.1.0-preview` → `0.1.0`); **non firmato** |
| `SHA256SUMS` | [`scripts/release-checksums.mjs`](../scripts/release-checksums.mjs) | una riga per asset, ordinate per nome, formato `sha256sum -c` |
| file `*sbom*` / `*license*` / `*.cdx.json` | artifact dell'ultimo run CI completato sullo stesso commit (job `supply-chain`: `sbom-and-licenses`, `python-supply-chain`) | **best effort**: se il run CI non è disponibile la release parte comunque, senza SBOM |

Titolo: `mYagent <versione>`. La release è marcata **pre-release** quando la
versione contiene un suffisso con `-` (es. `-preview`, `-rc.1`). Le note sono la
sezione `## [<versione>] - YYYY-MM-DD` di `CHANGELOG.md` (obbligatoria, non
vuota) più le note di installazione con l'avvertenza "RPM non firmato".

Il workflow non produce: DEB, AppImage, Flatpak, APK Android, build
Windows/macOS, pacchetti sorgente/SRPM, repository COPR, firme GPG, SBOM
propri (li riusa dal CI).

## 2. Prerequisiti lato repository (una tantum, admin)

- **Repo**: `origin` = `20eurosono20euro/myagent`. Il workflow usa
  `gh` (preinstallato su `ubuntu-latest`) e `docker` (preinstallato su
  `ubuntu-latest`, serve per `build-rpm.sh`).
- **Permessi del workflow**: il workflow dichiara `permissions: contents: read`
  a livello globale e `contents: write` + `actions: read` solo sul job
  `release`. Verifica che le impostazioni del repository/org non impediscano al
  `GITHUB_TOKEN` di ottenere `contents: write` (Settings → Actions → General →
  Workflow permissions). Non servono PAT né repository secret.
- **Protezione dei tag**: aggiungi una ruleset per `v*` (Settings → Rules →
  New tag ruleset) che limiti creazione/aggiornamento/cancellazione dei tag
  agli admin e impedisca di spostare/eliminare un tag pubblicato.
- **Protezione del branch** `main`: CI obbligatoria prima del merge; il tag va
  creato su un commit con CI verde (il workflow di release non esegue backend
  pytest né `cargo test`, vedi §3.4).
- **Approvazione opzionale**: per un gate umano prima della pubblicazione si
  può aggiungere `environment: release` al job `release` con required
  reviewers. Oggi il workflow **non** lo dichiara: se lo aggiungi, configura
  prima l'environment, altrimenti il job resta in attesa.
- **Firma/COPR/updater**: richiedono chiavi e account amministrativi, non
  ancora configurati (vedi §10).

## 3. Tagliare una release

### 3.1 Scegliere la versione e allineare i manifest

La versione sta solo in `VERSION`; `scripts/version-sync.mjs` la propaga a
tutti i manifest. Per una nuova versione (es. `0.2.0-preview`):

```bash
# dalla root del repo, branch allineato a main e pulito
git switch main && git pull --ff-only
node scripts/version-sync.mjs --write 0.2.0-preview
git diff --stat                 # VERSION + manifest elencati sotto
node scripts/version-sync.mjs   # check: exit 0
```

Mappatura attuale (PEP 440 / Cargo / RPM non accettano `-preview`):

| File | Valore per `X.Y.Z-preview` |
|---|---|
| `VERSION`, `package.json`, `apps/desktop/package.json`, Android `versionName` | `X.Y.Z-preview` |
| `services/myagentd/pyproject.toml` | `X.Y.Z.dev0` |
| `apps/desktop/src-tauri/Cargo.toml` / `Cargo.lock`, `tauri.conf.json`, spec RPM | `X.Y.Z` |

> Per ora lo script mappa a PEP 440 solo il suffisso **`-preview`**. Per usare
> altri suffissi (es. `-rc.1`) va prima estesa la mappatura in
> [`scripts/version-sync.mjs`](../scripts/version-sync.mjs) (e verificato
> `python -m build`/pyproject); non improvvisare il suffisso.

### 3.2 Aggiornare CHANGELOG e docs

1. In `CHANGELOG.md` crea `## [<versione>] - YYYY-MM-DD` (stessa forma
   `## [0.1.0-preview] - 2026-12-23`) e sposta lì da `Unreleased` solo le voci
   effettivamente incluse nel commit che sarà taggato.
2. La release **fallisce** se la sezione manca o è vuota. Verifica prima del
   tag:
   ```bash
   grep -q "^## \[0.2.0-preview\]" CHANGELOG.md && echo "sezione ok"
   ```
   `CHANGELOG.md`, `docs/release.md` e gli altri file nuovi devono essere nel
   commit taggato: il workflow li legge dal checkout del tag (non dal branch).
3. Aggiorna eventuali doc utente se cambiano installazione, limiti o
   comportamento (in particolare [docs/user/fedora-install.md](user/fedora-install.md)).
4. Commit e push su `main`:
   ```bash
   git add VERSION package.json apps/desktop/package.json \
     apps/android/app/build.gradle.kts services/myagentd/pyproject.toml \
     apps/desktop/src-tauri/Cargo.toml apps/desktop/src-tauri/Cargo.lock \
     apps/desktop/src-tauri/tauri.conf.json \
     apps/desktop/src-tauri/packaging/myagent-desktop.spec \
     CHANGELOG.md docs/release.md docs/user/fedora-install.md
   git commit -m "chore(release): 0.2.0-preview"
   git push origin main
   ```
5. Attendi la CI verde sul commit (`gh run list --branch main --limit 10`,
   `gh run watch`) e verifica in locale almeno:
   ```bash
   pnpm install --frozen-lockfile
   pnpm verify
   node scripts/secret-scan.mjs
   node scripts/docs-link-check.mjs
   ```

### 3.3 Creare e pushare il tag

```bash
# commit = quello con CI verde e VERSION uguale al tag
git tag -a v0.2.0-preview -m "mYagent 0.2.0-preview"
git push origin v0.2.0-preview
```

Il push del tag avvia il workflow `Release`. Non riusare/spostare un tag già
pubblicato (vedi §8).

Per **ritentare o ripubblicare** la release di un tag esistente (stessa
versione, stesso commit) si usa `workflow_dispatch`, che **richiede che il tag
esista già** e non lo crea:

```bash
# tag come ref: la versione si ricava dal tag
gh workflow run release.yml --ref v0.2.0-preview

# oppure dal branch, indicando la versione (senza o con prefisso v)
gh workflow run release.yml --ref main -f version=0.2.0-preview

gh run list --workflow release.yml --limit 5
gh run watch <run-id>
```

### 3.4 Cosa fa il workflow

Trigger: push di tag `v*`; `workflow_dispatch` con input `version` opzionale.
Concurrency: un solo run per tag, senza `cancel-in-progress`.

1. **Job `prepare`** — ricava la versione (input `version`, oppure ref se è un
   tag), verifica il formato `X.Y.Z[-suffisso]`, verifica via API GitHub che il
   tag `v<versione>` esista, calcola `prerelease = true` se la versione contiene
   `-`.
2. **Job `release`** (checkout del **tag**, non del branch):
   - verifica che `VERSION` nel tag sia uguale alla versione del tag e lancia
     `node scripts/version-sync.mjs` (tutti i manifest allineati);
   - `node scripts/secret-scan.mjs` e `node scripts/docs-link-check.mjs`;
   - `pnpm install --frozen-lockfile` e `pnpm verify` (typecheck, test,
     audit CSS, build → `apps/desktop/dist`);
   - costruisce l'RPM con `SKIP_FRONTEND_BUILD=1 OUT_DIR=… build-rpm.sh`
     (docker, container `fedora:42`, output fuori dal repo);
   - scarica **best effort** gli artifact SBOM/license dall'ultimo run CI
     completato sullo stesso commit (`gh run list --workflow=ci.yml --commit
     <sha> --status completed`; artifact dei job `supply-chain`/`backend`:
     `sbom-and-licenses`, `python-supply-chain`); se manca o fallisce, prosegue
     senza SBOM;
   - genera `SHA256SUMS` con `scripts/release-checksums.mjs` (RPM + eventuali
     SBOM);
   - genera le note da `CHANGELOG.md` + note di installazione;
   - crea la release con `gh release create --verify-tag` oppure, se esiste
     già, aggiorna note (`gh release edit`) e ricarica gli asset con
     `gh release upload --clobber`. Titolo `mYagent <versione>`, flag
     `--prerelease` quando previsto.

**Cosa il workflow non esegue**: backend ruff/mypy/pytest, `cargo
fmt/clippy/test`, build Android, lint OpenAPI. Sono coperti dalla CI
(`.github/workflows/ci.yml`) sul commit prima del tag: il tag va creato solo su
un commit con CI verde. Il workflow di release non aspetta la CI; il job
`tauri` della CI gira anche sul push del tag, ma non è un gate della release.

### 3.5 Se il workflow fallisce

- **Tag inesistente** (dispatch): crea prima il tag; il workflow non lo crea.
- **`VERSION` ≠ tag** o manifest non allineati: il tag punta a un commit
  sbagliato. Se la release non è ancora stata pubblicata, coordina e ricrea il
  tag sul commit corretto; altrimenti pubblica una nuova versione.
- **Sezione CHANGELOG mancante/vuota**: aggiungila in un commit e ricrea il tag
  (solo se la release non è stata pubblicata) oppure pubblica una nuova
  versione.
- **Errore di build/test/docker**: riproduci in locale (`pnpm verify`,
  `apps/desktop/src-tauri/packaging/build-rpm.sh`), correggi, taglia una nuova
  versione. Per un errore transitorio (rete, download artifact) rilancia con
  `gh run rerun <run-id>` o `workflow_dispatch`: il workflow è idempotente e
  aggiorna la release esistente senza duplicare gli asset.

## 4. Verificare gli asset di una release

```bash
gh release download v0.2.0-preview -R 20eurosono20euro/myagent -D release-assets
cd release-assets
sha256sum -c SHA256SUMS
```

`SHA256SUMS` copre tutti gli asset allegati (RPM ed eventuali SBOM): scarica
tutti gli asset nella stessa directory, non solo l'RPM. Poi ispeziona l'RPM:

```bash
rpm -qpi myagent-desktop-*.rpm        # nome, versione, data, "Signature: none"
rpm -qpR  myagent-desktop-*.rpm       # dipendenze runtime
rpm -qlp  myagent-desktop-*.rpm       # contenuto: binari, unità, desktop, icone, sorgenti daemon
rpm -Kv   myagent-desktop-*.rpm       # digests OK; signatures NOT OK = atteso (non firmato)
```

Controlli attesi: nome pacchetto `myagent-desktop`, versione base uguale a
quella del tag; `Signature: none` in questa preview; tra i file
`/usr/bin/myagentd`, `/usr/bin/myagent-desktop`, `/usr/bin/myagentd-install-daemon`,
`/usr/lib/systemd/user/myagentd.service`, `/usr/lib/myagent/daemon/`,
desktop entry, metainfo, icone.

## 5. Installazione pulita e smoke test (Fedora)

Su una VM Fedora 42 pulita (o container per la parte non grafica):

```bash
sudo dnf install ./myagent-desktop-*.rpm
myagentd-install-daemon              # venv per-utente da /usr/lib/myagent/daemon (rete/PyPI)
systemctl --user daemon-reload
systemctl --user enable --now myagentd.service
myagentd status                      # exit 0, servizio attivo, salute ok
myagentd version
curl -s http://127.0.0.1:8765/api/v1/health
```

- La verifica completa di tray, notifiche, keyring e `systemd --user` va fatta
  in una VM desktop Fedora reale: in container headless non sono verificabili
  (limiti dichiarati in [docs/user/fedora-install.md](user/fedora-install.md)).
- In container (`docker run --rm -it -v "$PWD:/artifacts:ro" fedora:42 bash`)
  puoi verificare installazione, `rpm -ql`, `myagentd-install-daemon`,
  fallback processo (`myagentd start` senza systemd utente), `myagentd status`
  e `/health`; non il tray.
- Dopo `sudo dnf remove myagent-desktop`, i dati utente in
  `~/.local/share/myagentd`, `~/.config/myagentd` e `~/.local/share/myagent`
  devono restare. La rimozione non cancella neppure le voci nel keyring.

## 6. Upgrade

I dati utente stanno in directory XDG e non vengono toccati dall'RPM:

- `~/.local/share/myagentd/` — DB `myagentd.sqlite3`, `vault.json`,
  `server_identity.key`, `backups/`;
- `~/.config/myagentd/` — configurazione non segreta;
- `~/.local/state/myagentd/logs/` — log;
- `~/.local/share/myagent/venv` — venv del daemon (rigenerabile).

Procedura consigliata:

```bash
# 1. backup esplicito PRIMA dell'upgrade (DB online consistente + config non segreta)
myagentd backup --label pre-upgrade-<nuova-versione>
#    se vuoi includere anche i segreti, il backup deve essere cifrato:
# myagentd backup --include-secrets --passphrase-file ~/.config/myagentd/backup.pass --label pre-upgrade-secrets
#    (passphrase solo da file 0600 o env MYAGENTD_BACKUP_PASSPHRASE, mai in argv)

# 2. upgrade del pacchetto
sudo dnf upgrade ./myagent-desktop-<nuova>-*.rpm

# 3. riallinea il venv ai nuovi sorgenti e riavvia
myagentd-install-daemon
systemctl --user daemon-reload
systemctl --user restart myagentd.service
myagentd status
```

- Il backup finisce in `~/.local/share/myagentd/backups/` (dir `0700`, file
  `0600`); `--output-dir DIR` ne salva una copia esterna. Senza
  `--include-secrets` il backup non contiene segreti (vault, server identity,
  credenziali); con `--include-secrets` il payload è cifrato AES-256-GCM con
  chiave Argon2id.
- **Migrazioni**: all'avvio successivo all'upgrade il daemon applica le
  migrazioni Alembic. Con SVC-06 (`db/migrate.py`, implementato il 23/12/2026),
  prima dell'upgrade dello schema viene creato automaticamente un backup SQLite
  completo in `~/.local/share/myagentd/backups/pre-migrations/`
  (`<from>_to_<to>_<UTC>.sqlite3` + manifest `.manifest.json`, ultimi 5
  conservati). Il backup è **fail-safe**: se non può essere creato la migrazione
  non parte e il daemon non si avvia. `MYAGENTD_MIGRATION_BACKUP=0` disabilita
  il backup automatico (escape hatch, sconsigliato). Questi backup contengono
  l'intero DB (comprese le tabelle dei segreti) e non sono cifrati come gli
  artifact `.myagentbackup`: proteggili con i permessi `0600`.
- Se l'avvio dopo l'upgrade fallisce: controlla `journalctl --user -u myagentd
  -f` e `~/.local/state/myagentd/logs/`; non cancellare i backup. Ripara o
  esegui il rollback (§7).
- I dati utente (conversazioni, provider, audit) restano tra le versioni; il
  venv va sempre riallineato con `myagentd-install-daemon` dopo l'upgrade
  (l'RPM aggiorna i sorgenti in `/usr/lib/myagent/daemon`, non il venv).

## 7. Rollback

Obiettivo: tornare all'RPM precedente **e** a dati compatibili. Un downgrade
dell'RPM non annulla le migrazioni dello schema né ripristina i dati: il DB
aggiornato può essere incompatibile con il binario vecchio.

### 7.1 Preparare il rollback senza perdere l'attuale

```bash
# backup dello stato attuale (anche se "rotto", per non perdere nulla)
myagentd backup --label pre-rollback-$(date +%Y%m%d%H%M%S)
# e una copia delle directory (a daemon fermo) se vuoi un piano B grezzo
systemctl --user stop myagentd.service
cp -a ~/.local/share/myagentd ~/myagentd-rollback-data-$(date +%Y%m%d%H%M%S)
cp -a ~/.config/myagentd      ~/myagentd-rollback-config-$(date +%Y%m%d%H%M%S)
```

### 7.2 Tornare all'RPM precedente

Da eseguire con il daemon **fermo** (vedi §7.1):

```bash
sudo dnf history list                # trova la transazione dell'upgrade
sudo dnf history undo <ID>           # oppure:
sudo dnf downgrade ./myagent-desktop-<vecchia>-*.rpm  # oppure: dnf remove myagent-desktop && dnf install ./<vecchio>.rpm
myagentd-install-daemon              # riallinea il venv ai sorgenti vecchi
systemctl --user daemon-reload
```

- `dnf history undo` annulla l'intera transazione: verifica che non includa
  altri pacchetti che vuoi mantenere.
- Se `dnf downgrade` non accetta il file locale, usa
  `sudo dnf remove myagent-desktop && sudo dnf install ./myagent-desktop-<vecchia>-*.rpm`:
  la rimozione non tocca i dati utente.
- Se il nuovo daemon ha già migrato il DB, **non avviarlo** con il binario
  vecchio prima di aver ripristinato i dati (§7.3): lo schema nuovo può non
  essere letto dalla versione precedente.

### 7.3 Ripristinare i dati

Scegli una delle due fonti, con il daemon **fermo** (`systemctl --user stop
myagentd.service`; `myagentd status` deve uscire 4):

**A. Backup pre-upgrade esplicito (`myagentd backup`) — consigliato.**

Ripristina prima in una directory pulita e ispeziona:

```bash
myagentd restore <backup_id|/percorso/backup.myagentbackup> \
  --target ~/myagent-restore-$(date +%Y%m%d%H%M%S)
# se il backup è cifrato: --passphrase-file FILE (0600) o env MYAGENTD_BACKUP_PASSPHRASE
```

Il ripristino scrive nel target: il DB (`myagentd.sqlite3`) nella radice, gli
eventuali `vault.json` / `server_identity.key` nella radice, e la
configurazione non segreta in `<target>/config/`. Con il daemon fermo copia

- `myagentd.sqlite3` → `~/.local/share/myagentd/myagentd.sqlite3`
  (permessi `0600`; **rimuovi** `myagentd.sqlite3-wal` e
  `myagentd.sqlite3-shm` prima di ripartire);
- `vault.json` e `server_identity.key`, solo se presenti nel backup, in
  `~/.local/share/myagentd/`;
- i file in `<target>/config/` in `~/.config/myagentd/`.

In alternativa, per un ripristino **in-place** sul daemon fermo:

```bash
myagentd restore <backup_id> --target ~/.local/share/myagentd --force
# attenzione: i file di configurazione finiscono in ~/.local/share/myagentd/config/,
# non in ~/.config/myagentd/: spostali a mano se ti servono.
```

`--force` serve solo con target non vuoto (in-place); il target non può essere
la directory dei backup né un symlink. `--no-verify` salta i controlli di
integrità solo dove previsto: non usarlo per un rollback.

**B. Backup SQLite automatico pre-migrazione (SVC-06, se incluso nella build).**

Il backup contiene **solo il DB** (non config né secret separati). A daemon
fermo e prima di avviare il binario vecchio:

```bash
ls -l ~/.local/share/myagentd/backups/pre-migrations/
cp ~/.local/share/myagentd/backups/pre-migrations/<from>_to_<to>_<UTC>.sqlite3 \
   ~/.local/share/myagentd/myagentd.sqlite3
chmod 600 ~/.local/share/myagentd/myagentd.sqlite3
rm -f ~/.local/share/myagentd/myagentd.sqlite3-wal \
      ~/.local/share/myagentd/myagentd.sqlite3-shm
# poi avvia la versione vecchia: il DB è alla revisione precedente
```

Lo schema del DB torna a quello precedente alla migrazione; la configurazione
resta quella attuale (non fa parte di questo backup). Se più avanti riavvii la
versione nuova, la migrazione viene riapplicata e crea un nuovo backup
pre-migrazione.

**Cosa il rollback NON ripristina**: modifiche ai dati successive al backup
(conversazioni, audit, usage), file dei progetti modificati dagli strumenti,
checkpoint/rewind del workspace (non sono backup), effetti esterni (spesa
provider, comandi shell, invii di rete), contenuto del keyring. I backup senza
segreti non contengono `vault.json`/credenziali: dopo il ripristino potrebbero
servire di nuovo le credenziali. Anche il formato del vault e degli artifact
può cambiare tra versioni: se un vecchio binario non legge i dati, ripristina
un backup creato con la stessa versione.

### 7.4 Verifica post-rollback

```bash
myagentd status
systemctl --user status myagentd.service
curl -s http://127.0.0.1:8765/api/v1/health
myagentd version
```

Apri la UI, controlla che i dati attesi ci siano e che il servizio resti
attivo dopo un riavvio.

## 8. Gestione di una release sbagliata

- **Tag e asset pubblicati sono immutabili**: non spostare né cancellare un tag
  dopo che la release è stata pubblicata (rompe `SHA256SUMS` già distribuiti e
  i link). Per un problema in un asset pubblicato: aggiungi un'avvertenza con
  `gh release edit --notes-file …` (o marca pre-release), ritira la versione
  con una nota e pubblica una nuova versione correttiva (`X.Y.Z+1-preview`).
- **Solo se la release non è stata pubblicata** (workflow fallito o release non
  creata) puoi coordinare e ricreare il tag sul commit corretto:
  `git push --delete origin v<versione>`, `git tag -d v<versione>`, fix e nuovo
  tag. Mai su un tag già annunciato.
- Un incidente di sicurezza (asset manomesso, leak) segue
  [SECURITY.md](../SECURITY.md): rimuovi l'asset/la release, ruota i segreti
  coinvolti e informa privatamente i manutentori.

## 9. Segreti e note di release (policy)

- **Nessun segreto negli artefatti, nel repo, nei log, nelle note o nelle
  SBOM.** Il workflow di release non usa repository secret; l'unico token è il
  `GITHUB_TOKEN` effimero con permessi minimi. La build dell'RPM non ha chiavi
  di firma.
- Il passo `node scripts/secret-scan.mjs` gira nel workflow e nella CI; le note
  pubbliche sono solo la sezione di `CHANGELOG.md` + le note di installazione
  statiche: non incollare path interni, token, output di `env` o log completi.
- I backup utente (`.myagentbackup`), la configurazione (`~/.config/myagentd`),
  il vault e le chiavi provider **non** vanno mai allegati a release, issue o
  PR. Le passphrase si passano solo via file `0600` o variabile d'ambiente, mai
  come argomento della riga di comando.
- Le SBOM/license possono essere pubbliche (nomi/versioni/licenze di
  dipendenze): controlla che non contengano URL o path interni prima di
  allegarle; la generazione è in carico al workflow CI.
- In caso di leak: non aprire una issue pubblica con il segreto; ruota il
  segreto, rimuovi l'artefatto/la release e segui [SECURITY.md](../SECURITY.md).

## 10. Firma RPM, COPR, updater: TODO e come aggiungerli

Non fatti in questa fase (dichiarati come residui in
[docs/planning/06-platform-release.md](planning/06-platform-release.md) e
[docs/user/fedora-install.md](user/fedora-install.md)):

- **Firma GPG dell'RPM**: creare una chiave dedicata (offline, admin; RSA 4096
  o Ed25519), pubblicare fingerprint e chiave pubblica `RPM-GPG-KEY-myagent`
  come asset; importare chiave privata e passphrase solo in secret GitHub
  cifrati (meglio in un environment `release` con reviewer) e aggiungere al
  workflow, dopo la build, un passo di firma (`rpmsign --addsign --define
  "_gpg_name …" <rpm>`) più firma staccata di `SHA256SUMS`
  (`gpg --detach-sign --armor`). Aggiornare
  [docs/user/fedora-install.md](user/fedora-install.md) con
  `rpm --import RPM-GPG-KEY-myagent` e la verifica (`rpm -Kv` con
  "signatures OK"). Mai committare la chiave privata; prevedere backup offline
  e rotazione. Finché non c'è firma, la release resta non firmata e l'unica
  verifica è `SHA256SUMS` dalla pagina di release.
- **COPR / repository dnf**: serve un upstream pubblico e un SRPM costruibile
  dallo spec (`rpmbuild -bs` con i sorgenti); poi un `.copr/Makefile` (target
  `srpm`) o `copr-cli buildscm`, un account/repository COPR e un file `.repo`
  pubblicato. A quel punto `sudo dnf install myagent-desktop` e
  `sudo dnf upgrade` sostituiscono l'installazione da file; la release GitHub
  può continuare ad allegare l'RPM o rimandare al build COPR. Richiede firma
  (o almeno una chiave di repository) e revisione packaging Fedora: non è
  pronto.
- **Updater Tauri**: disattivato; su Fedora l'aggiornamento resta `dnf` e
  l'updater Tauri non copre l'RPM. Se in futuro si aggiungono AppImage,
  Windows o macOS, servirà una chiave updater dedicata (diversa da quella RPM),
  manifest firmato e verifica della firma; non riusare la chiave del packaging.
- **SBOM/SLSA**: oggi gli artifact SBOM/license del CI sono allegati best
  effort. Passo successivo: renderli obbligatori, firmarli/attestarli e
  verificare l'attestazione (`gh attestation verify`) prima dell'installazione.
- **Gate sulla CI**: il workflow di release si affida alla CI verde sul commit
  prima del tag. In futuro si può aggiungere un controllo bloccante che il run
  CI del commit sia verde (o usare environment con reviewer) e includere
  `RUN_TESTS=1` nella build RPM (`cargo test --locked` nel container, supportato
  da `build-rpm.sh` ma non abilitato nel workflow per non allungare la release).

## 11. Riferimenti

- [CHANGELOG.md](../CHANGELOG.md) — note di release (sezione per versione).
- [docs/user/fedora-install.md](user/fedora-install.md) — installazione utente,
  dati, servizio, limiti della build.
- [`.github/workflows/release.yml`](../.github/workflows/release.yml),
  [`scripts/version-sync.mjs`](../scripts/version-sync.mjs),
  [`scripts/release-checksums.mjs`](../scripts/release-checksums.mjs),
  [`apps/desktop/src-tauri/packaging/build-rpm.sh`](../apps/desktop/src-tauri/packaging/build-rpm.sh).
- [docs/02-architecture.md](02-architecture.md) §14 (backup) e
  [services/myagentd/README.md](../services/myagentd/README.md) (CLI
  `backup`/`restore`, ciclo di vita).
- [ADR-0024](adr/0024-tauri-shell-and-packaging.md) (guscio Tauri e RPM),
  [ADR-0023](adr/0023-tauri-poc-service-lifecycle.md) (Tauri 2 e
  systemd --user), [ADR-0022](adr/0022-desktop-local-auth.md) (auth desktop
  locale).
- [docs/planning/06-platform-release.md](planning/06-platform-release.md)
  (piano piattaforma/release e residui dichiarati), [SECURITY.md](../SECURITY.md).
