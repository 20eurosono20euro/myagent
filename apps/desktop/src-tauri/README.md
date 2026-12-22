# mYagent desktop shell (`apps/desktop/src-tauri`)

Guscio Tauri 2 dell'MVP: tray con stato e controllo di `myagentd.service`
(`systemd --user`), comandi nativi di autenticazione (bootstrap/step-up/refresh
e keyring OS), notifiche native, autostart, single-instance.

Riferimenti: ADR-0001, ADR-0012, ADR-0022, ADR-0023, [ADR-0024](../../../docs/adr/0024-tauri-shell-and-packaging.md),
[`docs/user/fedora-install.md`](../../../docs/user/fedora-install.md).

## Struttura

| File | Contenuto |
|---|---|
| `src/main.rs` | Builder Tauri: plugin, setup, tray, chiusura finestra → tray, `invoke_handler`. |
| `src/tray.rs` | Tray icon/menu, polling stato ogni 5 s, conferma stop, evento `myagent:service-status`. |
| `src/service.rs` | Adapter allowlist `systemctl --user start\|stop\|restart myagentd.service`, `is-active`, health loopback, comandi `service_status`/`service_action`. |
| `src/auth.rs` | Lettura file 0600 (`bootstrap.json`, `admin-token.json`), HTTP verso i listener, vault in memoria, keyring Secret Service, comandi `native_bootstrap`/`native_step_up`/`native_refresh`/`keyring_*`. |
| `src/commands.rs` | `native_notify` (kind allowlistati) e `autostart_get`/`autostart_set`. |
| `src/config.rs` | Base URL (default `127.0.0.1:8765/8766`), override da env, validazione admin loopback, runtime dir. |
| `src/state.rs` | `AppState` (client HTTP + `SessionVault`), `QuitRequested`. |
| `src/error.rs` | `NativeError { code, message, backend_code?, status? }` serializzato al JS. |
| `capabilities/default.json` | Solo `core:default`: nessun plugin fs/shell/http esposto al JS. |
| `tauri.conf.json` | `frontendDist: ../dist`, CSP (self + `127.0.0.1:8765/8766` + IPC), `withGlobalTauri: true`, bundle rpm. |
| `packaging/` | Spec RPM reale, unità, desktop file, AppStream, wrapper/installer daemon, script di build. |

## Build

Il frontend è il `dist` già prodotto da Vite (non si tocca `apps/desktop/src`):

```bash
pnpm --filter @myagent/desktop build     # apps/desktop/dist (ignorata da git)
```

Build + RPM in container Fedora (l'host non ha bisogno dei pacchetti `-devel`):

```bash
cd apps/desktop/src-tauri
./packaging/build-rpm.sh                  # RPM + sha256 in /tmp/myagent-rpm-out
RUN_TESTS=1 ./packaging/build-rpm.sh      # anche cargo test --locked
SKIP_FRONTEND_BUILD=1 ./packaging/build-rpm.sh
```

Il container `fedora:42` viene rimosso sempre; `CARGO_TARGET_DIR=/tmp/target` e
`CARGO_HOME=/tmp/cargo-home` restano fuori dal repository. Comandi manuali
equivalenti (dentro il container, in `apps/desktop/src-tauri`):

```bash
dnf -y install webkit2gtk4.1-devel libsoup3-devel gtk3-devel \
  libappindicator-gtk3-devel librsvg2-devel libxdo-devel openssl-devel \
  rpm-build rpmdevtools desktop-file-utils libappstream-glib appstream \
  pkgconf-pkg-config gcc gcc-c++ make cargo rust rustfmt clippy
export CARGO_HOME=/tmp/cargo-home CARGO_TARGET_DIR=/tmp/target
cargo fmt --check && cargo clippy --all-targets -- -D warnings
cargo test --locked
cargo build --release --locked
```

Dipendenze Rust aggiunte rispetto al POC: `tauri` feature `tray-icon` +
`image-png`, `tauri-plugin-notification`, `tauri-plugin-autostart`, `keyring`
3 (`sync-secret-service`, `crypto-rust`), `reqwest` 0.13 (`json`, senza TLS:
solo loopback HTTP), `url`, `serde`, `serde_json`, `libc`. `Cargo.lock` è
committato.

## API nativa per la WebView

`withGlobalTauri: true` espone `window.__TAURI__.core.invoke` (e
`window.__TAURI__.event.listen`) senza aggiungere dipendenze npm. I comandi
dell'app sono gli unici raggiungibili: i plugin notification/autostart **non**
hanno permessi JS.

Gli argomenti sono incapsulati in `request` (snake_case) per evitare
ambiguità; un errore arriva come reject `{ code, message, backend_code?, status? }`.

| Comando | `invoke` JS | Risultato |
|---|---|---|
| `native_bootstrap` | `invoke("native_bootstrap", { request: { device: { name, platform, app_version } } })` (`device` opzionale) | `{ device_id, access_token, token_type, expires_in, server_version?, refresh_persisted, warning? }` |
| `native_step_up` | `invoke("native_step_up", { request: { access_token } })` | `{ reauthenticated, authenticated_at, admin_recent_until }` |
| `native_refresh` | `invoke("native_refresh")` | `{ access_token, token_type, expires_in, device_id?, server_version?, refresh_persisted, warning? }` |
| `keyring_save_session` | `invoke("keyring_save_session", { request: { refresh_token, device_id? } })` | `{ persisted, warning? }` |
| `keyring_load_session` | `invoke("keyring_load_session")` | `{ has_session, device_id?, warning? }` (il refresh token **non** torna) |
| `keyring_clear_session` | `invoke("keyring_clear_session")` | `{ cleared, warning? }` |
| `native_notify` | `invoke("native_notify", { request: { kind, title, body } })`, `kind` ∈ `approval\|completion\|info\|error` | `{ delivered, kind }` |
| `autostart_get` | `invoke("autostart_get")` | `boolean` |
| `autostart_set` | `invoke("autostart_set", { enabled })` | `{ enabled }` |
| `service_status` | `invoke("service_status")` | `{ state, active, available, backend_reachable, unit, detail? }` |
| `service_action` | `invoke("service_action", { request: { action, confirm? } })`, `action` ∈ `start\|stop\|restart`; per `stop` serve `confirm: true` | `ServiceStatus` (stessa forma di `service_status`) |

Eventi emessi dal guscio (`window.__TAURI__.event.listen("...", cb)`):

| Evento | Payload | Quando |
|---|---|---|
| `myagent:service-status` | `ServiceStatus` | Cambia lo stato del servizio (systemd o health loopback), incluso dal polling ogni 5 s. |
| `myagent:service-error` | `{ code, message, ... }` | Un'azione da tray (`start/stop/restart`) fallisce. |
| `myagent:notification` | `{ kind, delivered }` | Dopo una notifica recapitata (`native_notify`). |

Esempio (integrazione futura nella UI):

```ts
const invoke = window.__TAURI__?.core.invoke;
const status = await invoke("service_status");

// Dopo un 403 per sessione admin non recente:
const accessToken = tokens.getSnapshot().accessToken;
if (accessToken) {
  const result = await invoke("native_step_up", { request: { access_token: accessToken } });
  // result = { reauthenticated, authenticated_at, admin_recent_until }
}

// Primo avvio (nessun dispositivo): bootstrap letto dal guscio.
const session = await invoke("native_bootstrap", { request: {} });
// session.access_token → TokenStore; il refresh token resta nel guscio.

// Refresh automatico: sostituire l'access token in memoria col risultato.
const renewed = await invoke("native_refresh");

// Notifica di approvazione/completamento.
await invoke("native_notify", {
  request: { kind: "approval", title: "Approvazione richiesta", body: "Un tool attende conferma." },
});
```

**Nota integrazione (stato della slice C4):** le schermate in
`apps/desktop/src` sono di B2/F-02 e in questa slice non chiamano ancora i
comandi nativi. Il contratto qui sopra è quello da collegare; in particolare
`native_step_up` sostituisce il `stepUpTokenProvider` di B1 (che richiede il
token in chiaro nel JS) e `native_refresh` va usato come handler di refresh
quando la sessione nasce da `native_bootstrap`/keyring. Dettagli e motivazioni
in ADR-0024.

## Comportamento del guscio

- **Chiusura finestra**: nasconde nel tray (`prevent_close` + `hide`), non
  ferma il servizio. Solo "Esci" nel tray termina il guscio; il daemon resta
  gestito da `systemd --user`.
- **Seconda istanza**: il plugin single-instance porta in primo piano la
  finestra esistente e termina.
- **Autostart**: plugin autostart con argomento `--hidden`; con `--hidden` la
  finestra parte nascosta nel tray.
- **Tray**: "Mostra/Nascondi finestra", stato (`Servizio: attivo/non attivo/
  errore/sconosciuto`), "Avvia/Ferma/Riavvia servizio", "Esci". "Ferma
  servizio" richiede due clic entro 5 s (ADR-0023).
- **CSP**: `default-src 'self'`, `script-src 'self'`, niente CDN/rete esterna;
  `connect-src` solo self + IPC + `http://127.0.0.1:8765` e
  `http://127.0.0.1:8766`. Se si sovrascrive `MYAGENT_DESKTOP_OPERATOR_URL`
  verso un'altra origine, la CSP va estesa di conseguenza (i comandi nativi
  usano `reqwest` e non sono toccati dalla CSP).
- **Override configurazione** (non segreti): `MYAGENT_DESKTOP_OPERATOR_URL`,
  `MYAGENT_DESKTOP_ADMIN_URL` (l'admin deve restare loopback, altrimenti i
  comandi nativi rifiutano con `invalid_admin_url`).

## Test

```bash
cargo test --locked       # 27 test: validazione URL/allowlist/notify, file 0600, bootstrap/step-up/refresh con server HTTP finto, keyring (ignorato)
cargo test --locked -- --ignored keyring_store_load_clear_roundtrip   # richiede Secret Service sbloccato
cargo clippy --all-targets -- -D warnings
```

I test non richiedono root né GUI: avviano un server HTTP finto su
`127.0.0.1:0`, scrivono file 0600 in una runtime dir temporanea e verificano
che segreto/refresh token non compaiano mai nei risultati serializzati.
