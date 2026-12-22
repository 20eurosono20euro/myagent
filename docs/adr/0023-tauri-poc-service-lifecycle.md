# ADR-0023 — POC Tauri 2 e ciclo di vita del servizio: unità `systemd --user`

- **Stato:** Accettato (gate T-03/T-06, Fase 4, 2026-12-22)
- **Contesto:** ADR-0001 ha scelto Tauri 2 con Electron come piano B, ma il
  gate T-03/T-06 richiedeva una prova reale su Fedora (WebKitGTK, build,
  avvio, RPM) e ADR-0002 ha lasciato aperta la scelta tra sidecar PyInstaller e
  unità `systemd --user` per il daemon. L'host di sviluppo Fedora non ha i
  pacchetti `-devel` di WebKitGTK/GTK e non c'è root/sudo; docker 29.10.0 è
  disponibile, quindi il POC è stato costruito in un container senza toccare
  l'host. Il frontend è il `dist` già prodotto da Vite, senza modifiche a
  `package.json`/lockfile.
- **Decisione:**
  1. **Gate superato: si procede con Tauri 2**, Electron non viene attivato.
     La build e il packaging POC funzionano su Fedora 42; il fallback Electron
     resta solo per un eventuale fallimento di qualità/performance della
     WebView su desktop reali, non per la compilazione.
  2. **Linux/Fedora-first: il servizio locale è l'unità `systemd --user`
     `myagentd.service`.** L'RPM spedisce daemon e unità; il guscio desktop/
     tray controlla il servizio tramite un adapter ristretto verso systemd
     (D-Bus, azioni allowlist: stato, avvio, arresto, riavvio), mai con una
     shell generica. L'unità è registrata dall'RPM ma l'utente decide se
     abilitarla; chiusura finestra ≠ arresto del servizio e l'arresto esplicito
     richiede conferma. Lock/single-writer e hardening del daemon restano di
     B-14; lo spec POC di questo ADR è sostituito dal pacchetto reale di Q-03.
  3. **Sidecar PyInstaller rimandato.** Non viene spedito nell'RPM 0.1 né usato
     come modalità locale su Linux. Resta l'opzione per Windows/macOS (Fase 9 →
     1.0) o per piattaforme senza systemd, e va rivalutato con un nuovo ADR se
     B-14 non consegna il ciclo di vita o se il servizio non è gestibile
     dall'utente. AppImage/DEB/Flatpak fuori 0.1 non cambiano la decisione:
     Flatpak resta thin client; chi installa il daemon come pacchetto/unità usa
     systemd, il sidecar è l'ultima risorsa.
  4. **Perimetro del POC.** Finestra + single-instance + capability minima
     `core:default`; CSP `null` nel POC (hardening in F-01). Tray, notifiche,
     autostart, updater, deep-link e keyring non sono implementati qui e
     restano F-01/C4.
- **Evidenza del gate (misurata il 22/12/2026):**
  - **Ambiente:** container `fedora:42` (`sha256:99e203b80b1c3d8f7e161ec10a68fd02b081ef83a3963553e513c82846b97814`), glibc 2.41, 16 vCPU/14 GB; `rustc`/`cargo` 1.95.0 (Fedora), `webkit2gtk4.1-devel` 2.52.3, `libsoup3-devel` 3.6.6, `gtk3-devel` 3.24.52, `libappindicator-gtk3-devel` 12.10.1, `librsvg2-devel` 2.60.0, `libxdo-devel` 3.20211022.1, `openssl-devel` 3.2.6, `rpm-build` 4.20.1, `gcc` 15.2.1.
  - **Comandi:** container avviato con
    `docker run -d --name myagent-tauri-poc -v /home/neokov/MyAgent:/workspace:rw -w /workspace fedora:42 sleep infinity`;
    dipendenze con `dnf -y install webkit2gtk4.1-devel libsoup3-devel gtk3-devel libappindicator-gtk3-devel librsvg2-devel libxdo-devel openssl-devel rpm-build pkgconf-pkg-config gcc gcc-c++ make rust cargo`;
    build con `CARGO_TARGET_DIR=/tmp/target CARGO_HOME=/tmp/cargo-home cargo build --release` in `apps/desktop/src-tauri`.
  - **Crate risolte:** `tauri` 2.13.1, `tauri-build` 2.8.1, `tauri-plugin-single-instance` 2.5.5, `tao` 0.38.0, `wry` 0.58.2, `webkit2gtk` 3.1.0; 295 crate scaricate da crates.io, cache registry 245 MB. `Cargo.lock` è committato.
  - **Build:** `cargo build --release` riuscita, **0 warning**, 125 s a freddo (2m04 di cargo, download+compilazione inclusi); rebuild dopo modifica di `tauri.conf.json` 67 s (solo crate applicativa + LTO). Nessuna modifica a npm/package.json.
  - **Binario:** `myagent-desktop` 4.463.768 byte (4,26 MiB), ELF 64-bit PIE strippato, sha256 `fa7b5de7af13b391d91bbe7ad259b7a7da488c23976609444a136e7a803b73c4`. Dinamico verso `libwebkit2gtk-4.1.so.0`, `libjavascriptcoregtk-4.1.so.0`, `libsoup-3.0.so.0`, `libgtk-3.so.0`, `libgdk-3`, `libgio`, `libglib`, `libgobject`, `libcairo`, `libgdk_pixbuf`, `libdbus-1`; `ldd` senza librerie mancanti. Simboli GLIBC richiesti fino a **2.39**: il binario girato su Fedora 42 (glibc 2.41) ma non su basi più vecchie di glibc 2.39 (Fedora ≥ 40/Ubuntu 24.04); per target più vecchi serve una base di build più vecchia. `webkit2gtk` 2.54.2 dell'host non è stato usato: il runtime del container è 2.52.3.
  - **Smoke headless:** `dbus-run-session -- xvfb-run -a -s "-screen 0 1280x820x24"` sul binario: finestra `mYagent` 1280×820, **208 ms** da exec a finestra mappata; RSS totale del processo + WebKitNetworkProcess + WebKitWebProcess ≈ **304 MB** (≈118 MB main, 57 MB network, 128 MB web). Secondo avvio: esce con codice 0 in 46 ms e la prima istanza resta viva → single-instance funziona. Questi numeri sono headless/software rendering, non una misura di desktop reale.
  - **RPM POC:** `rpmbuild -bb --define "_topdir /tmp/rpmbuild"` sullo spec `apps/desktop/src-tauri/packaging/myagent-desktop.spec` → `myagent-desktop-0.1.0-1.fc42.x86_64.rpm`, 1.469.220 byte, 4 file: `/usr/bin/myagent-desktop` (4.463.328 byte), `/usr/lib/systemd/user/myagentd.service`, `/usr/share/applications/myagent.desktop`, `/usr/share/icons/hicolor/128x128/apps/myagent.png`; dimensione installata 4.483.293 byte; 43 `Requires` generati automaticamente (soname WebKitGTK/GTK/soup/dbus); firma assente. `desktop-file-validate` ok. Installazione in un container `fedora:42` pulito con `dnf install` riuscita, dipendenze runtime risolte, `ldd` senza mancanti. Lo sha256 dell'RPM varia a ogni build per i timestamp (ultimo: `31688de2695716a688632afc1de9169b8c29465e7ebffe6d0e66d97192ec73d1`).
  - **Non verificato:** tray/notifiche/autostart/updater (non implementati), resa su desktop X11/Wayland reale, avvio a freddo e RSS su Fedora host, `systemd-analyze verify` dell'unità (segnala solo `/usr/bin/myagentd` mancante: il daemon non è nel POC), `myagentd` come unità reale, firma RPM, aggiornamento. Il gate copre build, link, avvio finestra, single-instance e packaging, non l'intera UX desktop.
- **Conseguenze:**
  - Il guscio pesa pochi MiB e usa la WebView di sistema; il costo maggiore è il runtime WebKitGTK (già presente su Fedora/Ubuntu/Debian), non il binario. Un solo `myagentd` serve UI locale, CLI e client remoti via tailnet; niente doppio runtime Python, niente falsi positivi AV da PyInstaller, aggiornamenti di daemon e unità con lo stesso `dnf upgrade`.
  - Le build richiedono i pacchetti `-devel` (host o CI): vanno aggiunti al job Tauri di Q-02 e la base di build va scelta per la glibc minima supportata. Tray/notifiche dipendono da `libappindicator`/`libayatana-appindicator` e vanno validati in F-01; la resa WebKitGTK va collaudata con test visivi per piattaforma (ADR-0001).
  - Il desktop non può avviare il daemon se l'unità non è installata/abilitata: deve mostrare stato e istruzioni chiare (come già previsto da `docs/02-architecture.md` §3.2), non simulare il collegamento. L'updater Tauri non copre l'RPM: su Fedora l'aggiornamento resta `dnf`.
  - B-14 deve consegnare `status/start/stop/doctor`, lock single-writer e unità con hardening; Q-03 deve pacchettizzare il daemon Python nell'RPM (dipendenze di sistema o venv dedicata) e firmare il pacchetto.
- **Alternative scartate:**
  - **Electron:** build più semplice ma download, RAM e ciclo di aggiornamento Chromium maggiori; il gate non lo richiede (ADR-0001 lo tiene come piano B).
  - **PyInstaller onedir ovunque:** peso, doppio runtime e drift di versione, falsi positivi AV, aggiornamento separato dalla unità; su Linux duplicherebbe il ciclo di vita già fornito da systemd. Rimandato a non-Linux/later.
  - **Daemon embedded o figlio del guscio:** legherebbe il servizio alla finestra, non partirebbe al login, non sarebbe condivisibile con CLI/Android e romperebbe il single-writer; contrario ad ADR-0002.
  - **Servizio D-Bus attivabile su richiesta:** duplicherebbe restart/logging/lifecycle di systemd; l'adapter allowlist del guscio è più semplice e verificabile.
- **Riferimenti:** ADR-0001, ADR-0002, ADR-0012, ADR-0022; `docs/planning/06-platform-release.md` §2/§4/§5; `docs/02-architecture.md` §3.2 e §12.3; `RIPRESA-PROGETTO.txt` §4.0; sorgenti POC in `apps/desktop/src-tauri/` (`Cargo.toml`, `build.rs`, `tauri.conf.json`, `src/main.rs`, `capabilities/default.json`, `icons/`, `packaging/`).
