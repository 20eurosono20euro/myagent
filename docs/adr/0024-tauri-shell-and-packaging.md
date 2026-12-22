# ADR-0024 — Guscio Tauri 2 MVP, auth nativa e packaging Fedora

- **Stato:** Accettato (C4 / Q-03, Fase 4, 2026-12-22)
- **Contesto:** ADR-0023 ha superato il gate Tauri 2 con un POC (finestra,
  single-instance, RPM minimale) e ha deciso che il servizio locale è l'unità
  `systemd --user` `myagentd.service`, con adapter ristretto verso systemd e
  niente sidecar PyInstaller. ADR-0022 ha fissato il flusso desktop senza
  terminale: il guscio legge `bootstrap.json` / `admin-token.json` (0600) e
  chiama l'admin listener; segreto e token monouso non entrano nella WebView;
  la persistenza del refresh nel keyring OS e il refresh automatico sono di C4.
  Il POC non aveva tray, notifiche, autostart, keyring, comandi nativi, CSP né
  un pacchetto reale; il client TS B1 espone `bootstrap` e
  `stepUpTokenProvider` pensati per test/browser. C4 doveva trasformare il POC
  nel guscio MVP e produrre un RPM Fedora installabile, senza toccare
  `apps/desktop/src/**`, `services/myagentd/**` né aggiungere dipendenze npm.
- **Decisione:**
  1. **Guscio unico (`apps/desktop/src-tauri`).** Tauri 2.13.1 con feature
     `tray-icon` e `image-png`, plugin `single-instance`, `notification`,
     `autostart`, crate `keyring` 3 (`sync-secret-service`, `crypto-rust`),
     `reqwest` 0.13 (`json`, senza TLS: solo loopback HTTP). `Cargo.lock`
     aggiornato e committato; nessun pacchetto npm nuovo.
  2. **Tray e ciclo di vita del servizio.** Il tray (icona `icons/32x32.png`)
     ha: Mostra/Nascondi finestra, voce di stato non cliccabile, Avvia/Ferma/
     Riavvia servizio, Esci. Lo stato è `systemctl --user is-active
     myagentd.service` unito al probe TCP/health loopback (`GET /health`
     risponde `{"status":"ok"}`); il polling è ogni 5 s e pubblica l'evento
     `myagent:service-status` solo al cambio. Le azioni usano **solo**
     `systemctl --user start|stop|restart myagentd.service` con argomenti
     fissi e nessuna shell (`ServiceAction::parse` è un'allowlist chiusa; test
     su stringhe ostili). "Ferma servizio" richiede due clic entro 5 s
     (conferma esplicita, ADR-0023); il comando `service_action` richiede
     `confirm: true` per `stop`. La chiusura della finestra nasconde nel tray
     (`prevent_close` + `hide`) e non ferma il servizio; solo "Esci" termina
     il guscio, il daemon resta a systemd. Una seconda istanza porta in primo
     piano la finestra ed esce (single-instance mantenuto). Il plugin
     autostart registra `myagent-desktop --hidden`; con `--hidden` la finestra
     parte nascosta nel tray.
     - *Perché la CLI `systemctl` e non D-Bus:* è l'interfaccia stabile di
       systemd, non richiede un client D-Bus nativo nel guscio (zbus non è
       aggiunto), l'allowlist è verificabile con test puri e l'errore utente
       resta leggibile. Gli argomenti non sono mai composti da input utente.
  3. **Notifiche e autostart.** `tauri-plugin-notification` e
     `tauri-plugin-autostart` sono inizializzati nel guscio ma **non** hanno
     permessi nella capability: il JS chiama solo `native_notify` (kind
     allowlistati `approval|completion|info|error`, titolo/body validati e
     limitati) e `autostart_get` / `autostart_set`. Una notifica recapitata
     emette `myagent:notification` `{kind, delivered}`. Nessuna notifica
     simulata: se il sistema non ha un notification daemon il comando
     fallisce con `notification_failed`.
  4. **Auth nativa (ADR-0022, più stretta del client B1).**
     - `native_bootstrap({device?})`: legge `bootstrap.json` 0600 con
       validazione (proprietario = euid, nessun bit di gruppo/altri, no
       symlink, `O_NOFOLLOW`, fstat, max 8 KiB, campo `secret` ASCII
       stampabile ≤ 512), chiama `POST /auth/bootstrap` sul listener admin
       (default `http://127.0.0.1:8766/api/v1`, override solo loopback) e
       restituisce alla WebView **solo** `{device_id, access_token, token_type,
       expires_in, server_version?, refresh_persisted, warning?}`. Il refresh
       token resta nel guscio (`SessionVault` in memoria + keyring OS); il
       segreto di bootstrap non esce mai dal processo e non viene loggato.
     - `native_refresh()`: usa il refresh token del vault (o lo carica dal
       keyring), chiama `POST /auth/refresh` sul listener operatore, ruota il
       refresh token nel vault/keyring e restituisce solo il nuovo access
       token. Un 401/403 azzera vault e keyring.
     - `native_step_up({access_token})`: legge `admin-token.json` 0600 (stessa
       validazione, campo `token` ≤ 256), chiama `POST /auth/step-up` sul
       listener admin con `Authorization: Bearer <access_token admin corrente
       fornito dal JS>` e `{"reauth_token": ...}`, e restituisce solo
       `{reauthenticated, authenticated_at, admin_recent_until}`. Il token
       monouso non torna alla WebView; il TTL (120 s) e il monouso restano
       applicati dal backend.
     - `keyring_save_session({refresh_token, device_id?})`: accetta il refresh
       token dal JS (es. dopo `pairing/claim` fatto dal client TS), lo salva
       nel keyring (Secret Service) e nel vault; restituisce `{persisted,
       warning?}`. `keyring_load_session()` indica solo `{has_session,
       device_id?}` e carica il refresh nel vault, **senza** restituirlo.
       `keyring_clear_session()` svuota vault e keyring. Il keyring non ha
       fallback in chiaro: se non disponibile si degrada a sessione in memoria
       (`persisted: false`/`warning`), mai file.
     - *Rispetto ad ADR-0022 §4:* l'access token resta in memoria nella
       WebView (serve per le chiamate API del client TS), il refresh token non
       entra più nella WebView ed è persistito nel keyring dal guscio. Il
       contratto HTTP non cambia. Il `stepUpTokenProvider` di B1 (che
       restituisce il token monouso al JS) **non** va collegato a un comando
       nativo: in Tauri si usa `native_step_up`. `AuthService.bootstrap`/
       `stepUp` restano per browser e test.
     - *Vincolo di sicurezza:* la base URL admin è validata loopback
       (`127.0.0.1`, `localhost`, `::1`, senza credenziali/query); un override
       non loopback viene rifiutato con `invalid_admin_url`. I redirect HTTP
       sono disabilitati; i segreti non compaiono in messaggi d'errore,
       `Debug` o eventi. Gli errori arrivano al JS come
       `{code, message, backend_code?, status?}`.
  5. **Capability e CSP.** Capability unica `core:default` (nessun permesso
     fs/shell/http/notification/autostart al JS); i comandi dell'app sono
     l'unica superficie. CSP produzione: `default-src 'self'; script-src
     'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:;
     font-src 'self' data:; connect-src 'self' ipc: http://ipc.localhost
     http://127.0.0.1:8765 http://127.0.0.1:8766; object-src 'none'; base-uri
     'self'; frame-ancestors 'none'; form-action 'self'`. `devCsp` rilassa
     solo per Vite `127.0.0.1:5173`/`ws://127.0.0.1:5173`. `withGlobalTauri:
     true` espone `window.__TAURI__.core.invoke` senza aggiungere
     `@tauri-apps/api` alle dipendenze npm. Se si sovrascrive
     `MYAGENT_DESKTOP_OPERATOR_URL` verso un'altra origine, la CSP va estesa
     per le chiamate `fetch` della WebView (i comandi nativi, che usano
     `reqwest`, non sono toccati).
  6. **Updater spento.** Nessun plugin updater: su Fedora l'aggiornamento è
     `dnf`; `bundle.targets` resta `rpm`. Firma dell'RPM non inclusa in C4.
  7. **RPM Fedora reale (`packaging/myagent-desktop.spec`).** Un pacchetto
     `myagent-desktop` 0.1.0 con: `/usr/bin/myagent-desktop` (guscio),
     `/usr/bin/myagentd` (wrapper), `/usr/bin/myagentd-install-daemon`
     (installer), `/usr/lib/myagent/daemon/` (sorgenti Python del daemon),
     `/usr/lib/systemd/user/myagentd.service`, desktop file
     `dev.myagent.desktop.desktop`, icone hicolor 32/128/256/512, metainfo
     AppStream `dev.myagent.desktop.metainfo.xml`, licenza. `Requires`
     espliciti: webkit2gtk4.1, libappindicator-gtk3 (dlopen: non compare nei
     soname automatici), gtk3, libsoup3, librsvg2, dbus-libs, systemd,
     python3 ≥ 3.12, python3-pip; `Recommends`: gnome-keyring,
     xdg-desktop-portal.
     - *Daemon senza sidecar (ADR-0023):* l'RPM spedisce i sorgenti e un
       installer per-utente. `myagentd-install-daemon` crea
       `~/.local/share/myagent/venv` con `python3 -m venv` e installa il
       pacchetto (dipendenze da PyPI, serve rete; nessun root). Il wrapper
       `/usr/bin/myagentd` esegue `$VENV/bin/myagentd` e, se manca, stampa le
       istruzioni. L'unità `ExecStart=/usr/bin/myagentd serve`; l'utente
       abilita il servizio (`systemctl --user enable --now`), come da
       ADR-0023. Il venv è per-utente e separato dai dati del daemon
       (`~/.local/share/myagentd`), così `dnf remove` e il backup dei dati non
       lo toccano.
       - *Perché non un venv di sistema in `/usr/lib/myagent`:* richiederebbe
         root e accesso di rete in `%post`, oppure il vendoring di tutte le
         wheel nel RPM; il venv per-utente è installabile senza privilegi e
         aggiornabile con `myagentd-install-daemon` dopo l'upgrade. Il
         percorso è sovrascrivibile con `MYAGENT_DAEMON_VENV` (utile ai test).
       - *Nota dipendenze:* al momento della build il daemon importa `httpx`
         a runtime (`providers/adapters.py`, `tools/http_fetch.py`) mentre
         `services/myagentd/pyproject.toml` lo dichiara solo in `[dev]`.
         L'installer RPM installa esplicitamente `httpx>=0.27,<1`; va rimosso
         quando il daemon lo sposta tra le dipendenze runtime (fuori scope
         C4). Senza questa riga il servizio non parte in un venv pulito.
  8. **Build riproducibile in container.** `packaging/build-rpm.sh` (host:
     docker + pnpm) costruisce il frontend (`apps/desktop/dist`, gitignored),
     avvia `fedora:42`, installa `-devel`/`rpm-build`/`cargo`/`rustfmt`/
     `clippy`, esegue `cargo build --release --locked` (e `cargo test` se
     `RUN_TESTS=1`), prepara i sorgenti in `/tmp/rpmbuild/SOURCES` (binario,
     desktop/AppStream/unità/script/icone, tarball dei sorgenti daemon senza
     test/cache/`.venv`, `LICENSE`), esegue `rpmbuild -bb` e copia RPM +
     sha256 in `/tmp/myagent-rpm-out` (fuori dal repo). Container e cache
     (`CARGO_HOME`/`CARGO_TARGET_DIR` in `/tmp`) vengono sempre rimossi.
- **Evidenza (misurata il 22/12/2026 in container `fedora:42`,
  `sha256:99e203b80b1c3d8f7e161ec10a68fd02b081ef83a3963553e513c82846b97814`):**
  - **Ambiente build:** `rustc`/`cargo` 1.95.0, `webkit2gtk4.1-devel` 2.52.3,
    `rpm-build` 4.20.1; `dnf install` delle dipendenze ADR-0023 più
    `rustfmt`/`clippy`/`rpmdevtools`/`desktop-file-utils`/`libappstream-glib`/
    `appstream`. Comando: `SKIP_FRONTEND_BUILD=1 RUN_TESTS=1
    ./packaging/build-rpm.sh` → exit 0; `cargo build --release` 2m29s in
    container fresco; lock `--locked` rispettato.
  - **Crate nuove risolte:** `tauri-plugin-notification` 2.8.1,
    `tauri-plugin-autostart` 2.7.0, `keyring` 3.6.3 (con
    `dbus-secret-service` 4.2.1), `reqwest` 0.13.5 (già dipendenza di tauri:
    nessun TLS aggiunto), `image` (per `image-png`). `Cargo.lock` aggiornato
    (compatibile con Tauri 2.13.1).
  - **Test qualita:** `cargo test --locked` → **26 passati, 0 falliti, 1
    ignorato** (round-trip keyring, richiede Secret Service);
    `cargo fmt --check` pulito; `cargo clippy --all-targets -- -D warnings`
    pulito. I test avviano un server HTTP finto su `127.0.0.1:0` e verificano:
    bootstrap non restituisce né segreto né refresh token; step-up invia
    `Authorization: Bearer <access>` + token monouso e restituisce solo i tre
    campi; 403 `reauth_token_invalid` mappato senza leak; refresh ruota e
    restituisce solo l'access token; file 0644/mancante/symlink rifiutati;
    allowlist systemd (`start|stop|restart` sì, `enable`, `start; rm -rf /`,
    `stop `, `--user` no); validazione URL admin loopback; validazione
    notifiche.
  - **Binario:** build `myagent-desktop` 6.544.880 byte (6,24 MiB), ELF 64-bit
    PIE strippato, sha256 `220b4a630dc4cecc1f0b145b806f310c7e77a827261a98f27bf3e37254272802`;
    installato dall'RPM 6.544.440 byte, sha256
    `0143037d9b6403fdc3ef396ca648ca771381ba1c569ee2aa5e4e6819d4990cf4`
    (rpmbuild applica il post-processing). Dinamico verso WebKitGTK 4.1, GTK3,
    soup3, dbus; simboli GLIBC fino a **2.39** (come il POC); `ldd` senza
    librerie mancanti nel container pulito; `libappindicator3` è caricata a
    runtime (dlopen) per il tray.
  - **Smoke headless (Xvfb + `dbus-run-session`, con Openbox):** finestra
    `mYagent` 1280×820 (client 1278×793 con decorazioni), finestra X del tray
    `tray-icon tray app myagent-tray` 16×16 presente; chiusura via
    `wmctrl -i -c` (WM_DELETE_WINDOW) → processo ancora vivo, finestra
    `IsUnMapped`, tray ancora presente; seconda istanza → esce con 0, prima
    viva; `--hidden` → finestra `IsUnMapped`, seconda istanza la riporta
    `IsViewable`. Ripetuto con il binario **installato dall'RPM** in container
    pulito, con il daemon avviato dal venv dell'RPM (`/health` 200). Log del
    guscio: solo warning EGL/DRI3 del rendering software headless.
  - **RPM:** `myagent-desktop-0.1.0-1.fc42.x86_64.rpm`, **2.610.881 byte**
    (2,49 MiB), sha256
    `d9f9e3f4594d091d499c3715835f3d358e2b630f3cc8a591f1cb636257e91a52`;
    **129 file**, 8.090.074 byte installati; **firma assente**; `rpm -qpR`
    include i Requires espliciti + soname GLIBC fino a 2.39. Installazione in
    container `fedora:42` pulito: `dnf -y install /rpms/...rpm` exit 0
    (OpenPGP check saltato perché non firmato), `ldd` senza mancanti,
    `systemd-analyze verify` dell'unità exit 0; `desktop-file-validate` ok
    (nessun hint dopo `Categories=Development;`); `appstream-util
    validate-relax` ok; `appstreamcli validate --no-net`: 1 warning
    `url-homepage-missing` + 1 info (il repository non ha ancora un URL
    pubblico: non è stato inventato un link).
  - **Daemon dal pacchetto (container pulito):** `myagentd-install-daemon`
    exit 0 in ~7 s (venv nuovo, dipendenze da PyPI, `httpx` 0.29.0 incluso);
    `myagentd 0.1.0.dev0 (API v1)`; `myagentd serve` → `/health`
    `{"status":"ok",...}`; `bootstrap.json` 0600 (146 byte) in
    `$XDG_RUNTIME_DIR/myagentd/`; `POST /auth/bootstrap` con quel segreto →
    200 con `access_token`, `refresh_token`, `device_id`, `expires_in` 900 e
    il file rimosso; `myagentd admin-token` → `admin-token.json` 0600.
  - **Keyring:** test ignorato eseguito in container con
    `gnome-keyring-daemon`: il Secret Service esiste ma in headless non ha la
    collection di default (serve un prompter grafico) → `keyring_store`
    restituisce errore pulito senza il token, il test salta e il guscio
    degrada a sessione in memoria (`persisted: false`/`warning`); nessun
    fallback in chiaro nel codice. Il round-trip reale su un keyring sbloccato
    resta da provare su un desktop.
  - **Non verificato:** sessione `systemd --user` reale (nel container non
    c'è un bus utente: l'unità è verificata solo con `systemd-analyze
    verify`); clic sul menu del tray e azioni start/stop/restart reali da
    tray/`service_action` contro systemd; consegna notifiche (nessun
    notification daemon headless); scrittura del file di autostart XDG;
    resa su desktop X11/Wayland con GNOME (estensione AppIndicator) o KDE;
    collegamento delle schermate UI ai comandi nativi; firma RPM; updater;
    DEB/AppImage/Flatpak.
- **Conseguenze:**
  - Il guscio è pronto per il collegamento F-02/B2: `native_step_up`,
    `native_bootstrap`, `native_refresh`, `keyring_*`, `native_notify`,
    `autostart_*`, `service_status`/`service_action` e gli eventi
    `myagent:service-status`/`myagent:service-error`/`myagent:notification`
    sono documentati in `apps/desktop/src-tauri/README.md`. In questa slice la
    UI non li chiama ancora: bootstrap/pairing "senza terminale" si completano
    solo dopo quel wiring; la guida utente lo dichiara.
  - Su Fedora l'aggiornamento resta `dnf` + `myagentd-install-daemon` per il
    venv; niente updater Tauri. La firma RPM e un repo (o COPR) restano
    lavoro successivo (Q-06).
  - L'unità spedita è funzionante ma minimale (`NoNewPrivileges=true`,
    `Restart=on-failure`): lock single-writer e hardening aggiuntivo restano
    di B-14. Se B-14 cambia `ExecStart` o aggiunge sottocomandi (`status`,
    `start`, `stop`), il wrapper `/usr/bin/myagentd` li inoltra già.
  - Il tray su GNOME richiede l'estensione AppIndicator; documentato nella
    guida. Il guscio non simula mai il collegamento: stato del servizio e
    capacità mancanti sono esposti con errori/codici reali.
  - Se in futuro si vuole il refresh token del tutto fuori anche dal confine
    `keyring_save_session`, il pairing `claim` va spostato in un comando
    nativo (`native_pairing_claim`): oggi il flusso pairing di B1 è nel client
    TS e il comando è un sink unidirezionale verso il keyring.
- **Alternative scartate:**
  - **D-Bus systemd (zbus) per lo stato/azioni:** più tipizzato ma aggiunge un
    client D-Bus e dipendenza zbus al guscio; la CLI allowlistata copre gli
    stessi bisogni ed è testabile senza bus.
  - **Restituire il refresh token alla WebView (come B1 in memoria):** più
    semplice per il client esistente ma contrario ad ADR-0022 §2 ("i token non
    transitano mai nel JavaScript della WebView") e alla postura XSS; il
    prezzo è `native_refresh` e il wiring UI.
  - **Permessi JS per i plugin notification/autostart o un plugin HTTP/shell
    generico:** superficie inutile; i comandi nativi validati bastano.
  - **Sidecar PyInstaller o daemon embedded:** già scartati da ADR-0023
    (doppio runtime, ciclo di vita legato alla finestra, upgrade separato).
  - **Venv di sistema `/usr/lib/myagent` creato in `%post`:** root + rete in
    fase di installazione RPM, oppure wheel vendute nel pacchetto; rimandato
    a un pacchetto daemon dedicato con wheel/lock (fuori 0.1).
  - **Tauri bundler (`tauri build`/`cargo tauri`) per l'RPM:** richiede la
    Tauri CLI (non presente) e non copre l'unità, il wrapper e i sorgenti del
    daemon; lo spec rpmbuild esplicito è verificabile e riproducibile in
    container. La configurazione `bundle` resta nel `tauri.conf.json` per il
    futuro.
- **Riferimenti:** ADR-0001, ADR-0002, ADR-0012, ADR-0022, ADR-0023;
  `docs/02-architecture.md` §3.2/§12; `docs/03-security.md` §3.1–3.2.1;
  `docs/api/contract.md` §3/§3.1; `docs/user/fedora-install.md`;
  `apps/desktop/src-tauri/` (`src/*.rs`, `tauri.conf.json`,
  `capabilities/default.json`, `packaging/`, `README.md`);
  `services/myagentd/myagentd/auth/service.py`.
