# Installazione su Fedora (mYagent 0.1, guscio desktop + daemon locale)

Guida per installare l'RPM `myagent-desktop` su Fedora, avviare il daemon
`myagentd` come servizio utente e completare il primo avvio.

> **Stato di questa build (23/12/2026).** Il pacchetto RPM, il guscio Tauri
> (tray, finestra, single-instance), i comandi nativi di bootstrap/step-up/
> keyring, notifiche e autostart sono implementati e verificati in container
> (vedi [ADR-0024](../adr/0024-tauri-shell-and-packaging.md)). **Backup e
> ripristino** (B-11: API admin + CLI `myagentd backup|restore`) e il backup
> automatico pre-migrazione (SVC-06) sono implementati (test in directory
> pulita); runbook in [docs/release.md](../release.md). La firma dell'RPM non è
> ancora fatta (RPM non firmato). Le schermate della UI desktop **non chiamano
> ancora** i comandi nativi né il daemon live: finché quel collegamento non è
> mergiato, il primo avvio bootstrap/pairing dalla UI non si completa e il
> guscio resta una finestra con tray e stato del servizio. I comandi da
> terminale qui sotto sono reali e verificati.

## 1. Prerequisiti

- Fedora 42 (o base compatibile con glibc ≥ 2.39 e WebKitGTK 4.1); X11 o
  Wayland con sessione desktop e systemd utente attivo.
- `webkit2gtk4.1`, `libappindicator-gtk3`, `gtk3`, `libsoup3`, `librsvg2`,
  `dbus-libs`, `systemd`, `python3` ≥ 3.12 e `python3-pip`: l'RPM li dichiara
  come dipendenze e `dnf` li installa.
- **Tray su GNOME:** GNOME non mostra le icone tray senza estensione. Installa
  e abilita `gnome-shell-extension-appindicator` (KDE Plasma e XFCE la
  mostrano nativamente).
- **Keyring:** per ricordare la sessione tra riavvii serve un Secret Service
  (`gnome-keyring` su GNOME, KWallet su KDE). Senza, la sessione resta solo in
  memoria e si perde al riavvio del guscio (nessun salvataggio in chiaro).
- **Rete al primo avvio del daemon:** `myagentd-install-daemon` crea un venv
  per-utente e scarica le dipendenze Python da PyPI. L'RPM non contiene un
  sidecar PyInstaller (ADR-0023).
- Per la build dell'RPM (solo sviluppatori): `docker`/`podman` e `pnpm`; non
  serve root sull'host, vedi [`apps/desktop/src-tauri/README.md`](../../apps/desktop/src-tauri/README.md).

## 2. Installazione

```bash
# RPM prodotto da packaging/build-rpm.sh (non firmato in questa build)
sudo dnf install ./myagent-desktop-0.1.0-1.fc42.x86_64.rpm
```

Contenuto del pacchetto (`rpm -ql myagent-desktop`):

- `/usr/bin/myagent-desktop` — guscio Tauri 2 (finestra + tray);
- `/usr/bin/myagentd` — launcher: esegue il daemon dal venv per-utente;
- `/usr/bin/myagentd-install-daemon` — crea/aggiorna il venv;
- `/usr/lib/myagent/daemon/` — sorgenti Python di `myagentd` (per il venv);
- `/usr/lib/systemd/user/myagentd.service` — unità `systemd --user`;
- `/usr/share/applications/dev.myagent.desktop.desktop`, icone hicolor,
  `/usr/share/metainfo/dev.myagent.desktop.metainfo.xml`.

Poi, **come utente normale** (non root), installa il daemon e il servizio:

```bash
myagentd-install-daemon
systemctl --user daemon-reload
systemctl --user enable --now myagentd.service
systemctl --user status myagentd.service
```

`myagentd-install-daemon` crea `~/.local/share/myagent/venv`, installa
`myagentd` e le sue dipendenze da `/usr/lib/myagent/daemon` (serve rete) e
stampa i comandi successivi. È idempotente: rilancialo dopo un upgrade
dell'RPM per aggiornare il venv.

Verifica rapida:

```bash
systemctl --user is-active myagentd.service          # active
myagentd status                                      # salute, lock e stato del servizio
curl -s http://127.0.0.1:8765/api/v1/health           # {"status":"ok",...}
```

`myagentd status/start/stop` (B-14) usano l'unità `myagentd.service` quando
`systemd --user` la vede caricata; altrimenti (container, SSH senza systemd
utente) avviano/fermano un processo in background con log in
`~/.local/state/myagentd/logs/daemon.log` e pidfile in
`$XDG_RUNTIME_DIR/myagentd/myagentd.pid`. Un solo daemon per data directory:
un secondo `myagentd serve` esce con codice 3 e un messaggio chiaro (lock
`<data_dir>/myagentd.lock`).

I due listener sono solo loopback: operatore `127.0.0.1:8765`, admin
`127.0.0.1:8766` (l'admin non è esposto in rete).

## 3. Primo avvio

Avvia **mYagent** dal menu applicazioni (o `myagent-desktop`). Compare la
finestra e l'icona nel tray (su GNOME con l'estensione AppIndicator).

- **Nessun dispositivo (primo avvio):** all'avvio il daemon scrive il segreto
  monouso in `$XDG_RUNTIME_DIR/myagentd/bootstrap.json` (0600, TTL 600 s). Il
  guscio espone `native_bootstrap`: legge il file, chiama
  `POST /auth/bootstrap` sul listener admin e riceve i token. Il segreto non
  entra nella WebView; il refresh token resta nel guscio e, se il keyring è
  disponibile, viene salvato lì; alla UI arriva solo l'access token a breve
  scadenza. Dopo il successo il file viene rimosso dal daemon. La CLI
  `myagentd bootstrap-token` resta per headless/recupero.
- **Esistono già dispositivi (desktop nuovo):** pairing del contratto: un
  admin locale (altro dispositivo admin o CLI sull'host) avvia
  `POST /auth/pairing/start`; il desktop esegue `complete`, l'admin conferma,
  il desktop ritira i token con `claim`. Anche qui nessun token in URL.
- **Riavvii successivi:** il guscio carica la sessione dal keyring
  (`keyring_load_session`, che non restituisce il refresh token) e rinnova
  l'access token con `native_refresh`. Se il keyring non è disponibile la
  sessione non sopravvive al riavvio: `native_bootstrap`/`native_refresh`
  riportano `persisted: false`/`warning` e la UI deve mostrare "Non
  collegato".

> In questa build le schermate non chiamano ancora questi comandi: il flusso
> sopra è il contratto del guscio (vedi
> [`apps/desktop/src-tauri/README.md`](../../apps/desktop/src-tauri/README.md)).
> Fino al collegamento UI, per bootstrap/pairing puoi usare la CLI/HTTP locale
> (`myagentd bootstrap-token`, `curl` sul listener admin) oppure attendere
> l'integrazione F-02.

### Step-up admin (sessione admin non più recente)

Le azioni admin dopo `admin_recent_seconds` (default 30 min) rispondono `403`.
Sull'host, in un terminale dello stesso utente:

```bash
myagentd admin-token
```

Il comando scrive un token monouso in `$XDG_RUNTIME_DIR/myagentd/admin-token.json`
(0600, TTL 120 s). Ripeti l'azione nell'app entro il TTL: il guscio legge il
file con `native_step_up`, chiama `POST /auth/step-up` con l'access token
admin corrente e restituisce alla UI solo `{reauthenticated,
authenticated_at, admin_recent_until}`. Il token monouso non entra nella
WebView. In un browser senza guscio lo step-up non è disponibile.

## 4. Gestione del servizio

Menu del tray: **Mostra finestra**, **Nascondi finestra**, stato
(`Servizio: attivo` / `non attivo` / `errore` / `sconosciuto`), **Avvia
servizio**, **Ferma servizio**, **Riavvia servizio**, **Esci**.

- Lo stato viene letto da `systemctl --user is-active myagentd.service` e, in
  aggiunta, dall'health loopback; le azioni usano solo
  `systemctl --user start|stop|restart myagentd.service` (argomenti fissi,
  nessuna shell generica).
- **Ferma servizio richiede due clic** entro 5 s (conferma esplicita, ADR-0023).
- **Chiudere la finestra non ferma il servizio**: la finestra va nel tray. Solo
  **Esci** termina il guscio; il daemon resta in esecuzione.
- Avvio automatico al login: il guscio supporta il toggle (`autostart_get` /
  `autostart_set`) che registra l'avvio con `--hidden` (parte nel tray). La
  voce nella UI non è ancora collegata in questa build.

Comandi manuali equivalenti:

```bash
systemctl --user status myagentd.service
systemctl --user restart myagentd.service
systemctl --user stop myagentd.service
myagentd status                                 # equivalente onesto (servizio, salute, lock)
myagentd start / myagentd stop                  # mappano su systemctl --user se l'unità è caricata
journalctl --user -u myagentd.service -f        # log del daemon
```

Senza sessione grafica (es. SSH) il servizio utente richiede una sessione
systemd utente attiva; per farlo restare attivo dopo il logout:
`loginctl enable-linger "$USER"`.

## 5. Dati e backup

I dati del daemon restano in directory XDG dell'utente e **non** vengono
rimossi con `dnf remove`:

- database, segreti cifrati: `~/.local/share/myagentd/` (es. `myagentd.sqlite3`,
  `vault.json`);
- configurazione: `~/.config/myagentd/`;
- log: `~/.local/state/myagentd/logs/`;
- runtime (file temporanei 0600: `bootstrap.json`, `admin-token.json`):
  `$XDG_RUNTIME_DIR/myagentd/`;
- venv del daemon (rigenerabile): `~/.local/share/myagent/`.

Backup e ripristino sono disponibili (B-11):

```bash
# backup consistente (DB SQLite online + config non segreta; senza segreti)
myagentd backup --label pre-upgrade
# backup cifrato con segreti (passphrase da file 0600 o MYAGENTD_BACKUP_PASSPHRASE, mai in argv)
myagentd backup --include-secrets --passphrase-file ~/.config/myagentd/backup.pass

# ripristino in una directory pulita (file .myagentbackup o backup_id)
myagentd restore /percorso/backup.myagentbackup --target /tmp/ripristino
# ripristino in-place sul daemon fermo (--force se il target non è vuoto)
systemctl --user stop myagentd.service
myagentd restore <backup_id> --target ~/.local/share/myagentd --force
systemctl --user start myagentd.service
```

I backup finiscono in `~/.local/share/myagentd/backups/` (`0700/0600`); un
backup non cifrato **non** contiene segreti (vault, server identity,
`credential_secrets` esclusi), uno con `--include-secrets` è cifrato
AES-256-GCM con chiave Argon2id. Prima di ogni migrazione Alembic (upgrade)
il daemon crea automaticamente uno snapshot DB completo (non cifrato!) in
`~/.local/share/myagentd/backups/pre-migrations/` (ultimi 5; fail-safe:
se fallisce la migrazione non parte; `MYAGENTD_MIGRATION_BACKUP=0` disabilita).
Runbook di upgrade/rollback in [docs/release.md](../release.md). Manualmente
puoi sempre copiare `~/.local/share/myagentd/` e `~/.config/myagentd/` a
servizio fermo; non copiare la runtime dir (segreti monouso a TTL breve) e non
salvare `vault.json` in chiaro insieme alla passphrase del vault.

## 6. Aggiornamento e rimozione

```bash
sudo dnf upgrade ./myagent-desktop-0.1.0-1.fc42.x86_64.rpm
myagentd-install-daemon                    # aggiorna il venv dai nuovi sorgenti
systemctl --user restart myagentd.service
```

Dopo l'upgrade il venv va riallineato con `myagentd-install-daemon` (i sorgenti
in `/usr/lib/myagent/daemon` cambiano con l'RPM; il venv non viene toccato dal
pacchetto). I dati utente restano.

```bash
sudo dnf remove myagent-desktop
```

La rimozione non cancella `~/.local/share/myagentd`, `~/.config/myagentd`,
`~/.local/share/myagent` né le voci nel keyring. Per revocare la sessione:
logout dall'app oppure, con `libsecret` installato,
`secret-tool clear service dev.myagent.desktop username refresh_token` e
`secret-tool clear service dev.myagent.desktop username device_id`.

## 7. Risoluzione dei problemi

| Sintomo | Causa / rimedio |
|---|---|
| `myagentd: daemon Python non installato` | Esegui `myagentd-install-daemon` (serve rete verso PyPI). |
| Il servizio non parte (`systemctl --user status`) | Controlla `journalctl --user -u myagentd -f`; verifica Python ≥ 3.12 e che `~/.local/share/myagent/venv/bin/myagentd` esista; rilancia `myagentd-install-daemon`. |
| Tray "Servizio: sconosciuto" | `systemctl --user` non raggiunge il bus utente (SSH/sessione senza systemd utente): usa `loginctl enable-linger "$USER"` o avvia dalla sessione desktop. |
| Nessuna icona nel tray (GNOME) | Installa/abilita `gnome-shell-extension-appindicator`. |
| "Non collegato" dopo il riavvio | Keyring non disponibile o sessione mai creatasi: installa `gnome-keyring` (o KWallet), verifica che sia sbloccato e rifai bootstrap/pairing. `native_bootstrap`/`keyring_save_session` riportano `refresh_persisted: false` e un `warning`. |
| Bootstrap fallisce con `bootstrap_file_missing` / `bootstrap_file_insecure` | Il file è assente, scaduto (TTL 600 s) o ha permessi diversi da 0600/proprietario sbagliato. Riavvia il servizio per rigenerarlo (solo se non esistono dispositivi) oppure usa `myagentd bootstrap-token`. Non allentare i permessi: il guscio rifiuta file leggibili da gruppo/altri. |
| `403 reauth_token_invalid` | Esegui `myagentd admin-token` e ripeti l'azione entro 120 s. |
| Finestra bianca / errore WebKit | Verifica le dipendenze: `ldd "$(command -v myagent-desktop)" | grep "not found"`; devono essere installati `webkit2gtk4.1`, `libappindicator-gtk3`, `gtk3`, `libsoup3`. |
| `sudo dnf install` non risolve le dipendenze | Manca un repository Fedora abilitato o la versione di Fedora non è compatibile (glibc < 2.39 / WebKitGTK 4.1 assente). |
| Log del guscio | Avvia `myagent-desktop` da terminale per vedere stderr; i log del daemon sono in `journalctl --user -u myagentd` e in `~/.local/state/myagentd/logs/`. |

## 8. Limiti dichiarati di questa build

- **Firma** dell'RPM assente (`rpm -qpi` mostra "Signature: none").
- **Updater Tauri disattivato**: su Fedora l'aggiornamento è `dnf`; l'updater
  non copre l'RPM.
- **DEB, AppImage, Flatpak** non prodotti; **Windows/macOS** non supportati
  (Fase 9 → 1.0).
- **Sidecar PyInstaller** non usato (ADR-0023): il daemon è un servizio
  `systemd --user` con venv per-utente; il primo `myagentd-install-daemon`
  richiede rete.
- **Collegamento UI** ai comandi nativi (bootstrap, step-up, keyring, refresh,
  notifiche, autostart) e al daemon live non è ancora in questa build; backup e
  ripristino sono disponibili da CLI (B-11).
- Tray/stato/servizio sono verificati in container headless (Xvfb + D-Bus); la
  resa su desktop X11/Wayland reale e con GNOME/KDE va collaudata a mano.
- Il keyring è verificato a livello di codice e con degrado pulito in
  headless; il round-trip su un Secret Service sbloccato va provato su un
  desktop reale.

Riferimenti: [ADR-0024](../adr/0024-tauri-shell-and-packaging.md),
[ADR-0023](../adr/0023-tauri-poc-service-lifecycle.md),
[ADR-0022](../adr/0022-desktop-local-auth.md),
[`apps/desktop/src-tauri/README.md`](../../apps/desktop/src-tauri/README.md).
