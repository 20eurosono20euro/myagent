# mYagent — Tecnologie e piattaforme

> Ricerca tecnica per **mYagent**: prodotto open source, backend locale persistente, client desktop (prima Fedora, poi Ubuntu/Debian, Windows, macOS) e client Android.
> **Data di riferimento: 2026-12-20.** Tutte le fonti in fondo sono state consultate il 2026-12-20.
> Le prestazioni e la memoria sono valutate qualitativamente: non esistono benchmark ufficiali comparabili tra questi stack. I numeri vanno misurati su una POC mYagent, non dedotti da questa nota.

## 1. Sintesi decisionale

| Area | Scelta consigliata per mYagent | Alternativa di riserva | Perché |
|---|---|---|---|
| Desktop | **Tauri 2** (2.13.1) + UI web (React/Svelte + TypeScript) | Electron 45 | WebView di sistema, plugin desktop ufficiali, footprint inferiore; Electron se serve rendering Chromium identico |
| Backend | **Python + FastAPI** (0.168.x), servizio autonomo e sidecar | Rust/Axum 0.8 | Ecosistema agenti/Pydantic/OpenAPI e velocità; Axum se il team è Rust-first o il sidecar Python pesa troppo |
| Persistenza | **SQLite in WAL** per l'utente singolo | PostgreSQL per multi-utente/server | Zero configurazione, backup semplice, un solo writer; Postgres quando servono scritture concorrenti e RBAC |
| Comunicazione | **REST/JSON + SSE**; WebSocket solo per sessioni bidirezionali | WebSocket per tutto | SSE è semplice, riconnette e attraversa meglio proxy; REST è stabile per codegen |
| Contratto API | **OpenAPI 3.1** + client generati TypeScript e Kotlin | Client scritti a mano | Un solo contratto per desktop e Android; test di compatibilità in CI |
| Android | **Kotlin + Jetpack Compose** nativo | Flutter; KMP | Migliore integrazione con notifiche, Keystore, background e distribuzione |
| Notifiche | **UnifiedPush/ntfy** di default; **FCM** come flavor Play opzionale | Solo FCM o solo WebSocket | Nessuna dipendenza da Google per la build F-Droid; FCM resta comodo su Play |
| Accesso remoto | **Tailscale + Serve** (tailnet, niente Funnel) con pairing applicativo | Headscale; WireGuard self-hosted | Zero port forwarding, TLS automatico, ACL per dispositivo; l'auth applicativa resta obbligatoria |
| CI/CD | **GitHub Actions** matrix + firma + SBOM + attestazioni | Forgejo/GitLab CI self-hosted | Runner Linux/Windows/macOS; pipeline Tauri ufficiale; riproducibilità e provenance |

**Tesi:** mYagent deve essere un **prodotto API-first con backend autonomo**; il desktop è un guscio Tauri che in modalità locale avvia il backend come sidecar, mentre in modalità server lo stesso backend gira come servizio systemd/launchd/Windows service/Docker ed è raggiunto da desktop e Android via tailnet. Questa separazione evita di legare i dati al PC, rende possibile l'Android self-hosted e prepara il multi-utente senza riscrivere il core.

## 2. Metodo, criteri e assunzioni

- **Fonti**: solo documentazione ufficiale dei progetti/vendor, specifiche IETF/W3C/WHATWG, testi UE/USA e repository ufficiali; URL e data di consultazione in fondo. Le versioni sono quelle osservate il 2026-12-20 e sono soggette a rapido aggiornamento (Electron, Flutter e Tauri rilasciano di frequente).
- **Criteri**: sicurezza e modello di minaccia; integrazione nativa (notifiche, tray, autostart, single instance, deep link, updater); packaging e firma; prestazioni/memoria; licenze e compliance; maturità; costo di manutenzione e contribuzione open source.
- **Assunzioni su mYagent**: team piccolo; priorità Fedora; single-user in v1; backend locale con dati persistenti e capacità di eseguire strumenti/agenti; Android come client remoto, non come host del backend; backend mai esposto a Internet; multi-utente/team solo in una fase successiva.
- **Non obiettivi v1**: iOS, App Store/Mac App Store, Windows Store, clustering, SSO enterprise, sincronizzazione multi-dispositivo in tempo reale. Sono trattati come estensioni con punti di attacco già previsti.
- **Cosa cambierebbe la raccomandazione**: se il team fosse già esperto di Rust e il core non dipendesse da librerie Python, **Tauri + Axum** sarebbe la scelta tecnicamente più lineare (un solo runtime, binario piccolo, nessun sidecar Python); se il requisito fosse “una sola UI per desktop e Android”, **Flutter** diventerebbe competitivo; se servisse una resa Chromium identica su tutti gli OS, **Electron** sarebbe la scelta prudente.

## 3. Client desktop

### 3.1 Confronto

| Opzione | Modello e punti di forza | Limiti per mYagent | Licenza / stato |
|---|---|---|---|
| **Tauri 2** | Core Rust + WebView di sistema (WebView2, WKWebView, WebKitGTK); app minima <600 KB; tray integrato e plugin ufficiali per autostart, single-instance, deep link, notifiche, updater; sidecar per binari Python/Node [F1][F3] | Rendering e sicurezza dipendono dalla WebView dell'OS (WebKitGTK su Linux); niente Chromium incorporato; flatpak sandbox da progettare; sidecar Python aggiunge peso e firma [F1][F2] | MIT o Apache-2.0 (dual); 2.13.1 (12 dic 2026) [F1] |
| **Electron 45** | Chromium + Node incorporati: resa e DevTools identici ovunque; ecosistema maturo; Forge con maker per DEB, RPM, Flatpak, Snap, DMG, Squirrel, WiX MSI, AppX/MSIX [F4] | Impronta maggiore (Chromium + Node); aggiornamenti automatici integrati solo macOS/Windows; aggiornamenti di sicurezza Chromium frequenti; più superficie da irrobustire [F4] | MIT; 45.8.2 (Chromium 156, Node 24.24, 18 dic 2026) [F4] |
| **Qt 6** | C++/QML o PySide6; prestazioni native; integrazione desktop e Android molto matura; Qt Installer Framework; LTS 6.12 [F5] | LGPLv3 con obblighi di relicensing/dynamic linking, moduli GPL-only, alternativa commerciale; C++/QML da mantenere; se si usa WebEngine si incorpora Chromium; UI da scrivere due volte rispetto al web [F5] | LGPLv3/GPLv3/commerciale; 6.12 LTS (30 set 2026) [F5] |
| **Flutter desktop** | UI unica con Android; motore di rendering proprio; supporto desktop stabile; buon ecosistema Android [F6] | Guide ufficiali di rilascio desktop centrate su Snap Store, Microsoft Store e App Store; RPM/DEB/Flatpak, MSI/NSIS, DMG/notarizzazione richiedono tooling aggiuntivo; tray/autostart/single-instance/deep-link/updater via plugin, non first-party [F6] | BSD-3-Clause; 3.50.3 stable (10 dic 2026) [F6] |
| **Altre** (Avalonia, Slint, egui/iced/Dioxus) | Nicchie con buoni motori grafici; alcune molto leggere | Integrazioni OS, updater, notifiche, packaging e codegen vanno costruiti o verificati caso per caso; rischio di restare soli su Fedora | Varie; non raccomandate per v1 |

### 3.2 Tauri 2 — valutazione

- **Architettura e sicurezza**: un core Rust con accesso completo all'OS e WebView separate; le WebView non includono il motore browser e usano WebView2 (Windows), WKWebView (macOS), WebKitGTK (Linux) [F1]. La sicurezza non è automatica: le capability decidono quali comandi/plugin la UI può invocare, la CSP va configurata esplicitamente e l'isolamento è opzionale; un XSS nella UI può comunque chiamare i comandi consentiti [F1]. Regola: capability minime, nessun segreto nella UI, CSP restrittiva, nessun contenuto remoto non fidato.
- **Superficie desktop**: tray integrato e plugin ufficiali con supporto verificato: `autostart` (Windows/Linux/macOS), `single-instance` (desktop), `deep-link` (desktop + mobile; su macOS registrazione solo in config), `notification` (tutti; su Windows solo app installate), `updater` (solo desktop), `window-state` (desktop) [F1]. Per mYagent sono esattamente i bisogni di v1; single-instance va registrato per primo e integrato con deep-link.
- **Sidecar**: `externalBin` accetta binari di qualsiasi linguaggio, con suffisso target-triple; la documentazione cita esplicitamente server API Python impacchettati con PyInstaller; l'esecuzione da JS richiede permessi `shell:allow-execute` con scope puntuale [F3]. È il ponte previsto per FastAPI, ma il sidecar va firmato, aggiornato e supervisionato come parte dell'app.
- **Updater**: la firma degli aggiornamenti non è disabilitabile; TLS è imposto in produzione; gli artefatti sono AppImage, bundle `.app` macOS, MSI/NSIS Windows; non DEB/RPM/Flatpak, che restano al gestore pacchetti [F3]. La perdita della chiave privata impedisce aggiornamenti futuri: backup offline e procedura di custodia sono requisiti, non nice-to-have [F3].
- **Linux e Fedora**: richiede WebKitGTK 4.1; la build va fatta sulla base più vecchia da supportare (Ubuntu 22.04/Debian 12) per non alzare la glibc minima; l'AppImage può passare da 2–6 MB a 70+ MB per le librerie incluse; multimedia via GStreamer è opzionale [F1][F2]. Su Fedora le dipendenze di build sono `webkit2gtk4.1-devel`, `libappindicator-gtk3-devel`, `librsvg2-devel`, `libxdo-devel` [F1].
- **Flatpak**: Tauri documenta la pubblicazione su Flathub con manifest `flatpak-builder` (non con il bundler Tauri) [F2]. Flatpak isola di default: niente rete, niente file host, niente processi esterni; i permessi vanno dichiarati [F14]. Per un agente locale che deve leggere file e lanciare strumenti, il sandbox è un vincolo di prodotto: **RPM/AppImage** sono il canale “full local mode”; **Flatpak** va trattato come thin client verso un backend host (o con permessi espliciti e testati).
- **Packaging**: RPM firmabile GPG con `TAURI_SIGNING_RPM_KEY`; DEB con dipendenze `libwebkit2gtk-4.1-0`, `libgtk-3-0` e `libappindicator3-1` se c'è il tray; AppImage firmabile con GPG incorporato; Windows MSI (WiX v3, solo su Windows) o NSIS (cross-compile sconsigliato); macOS DMG/app bundle con Developer ID e notarizzazione [F2][F14]. Per DEB la firma va gestita a livello di repository APT (`InRelease`), non dal bundler [F2][F14].

### 3.3 Electron 45 — valutazione

- **Punti forti**: processo main Node + renderer Chromium; sandbox dei renderer abilitato di default dalla versione 20, `contextIsolation`, `nodeIntegration: false`, CSP e fuses sono le difese documentate [F4]. La resa è identica su tutti gli OS e il debug è quello di Chrome: utile se la UI è complessa o si vogliono test E2E più semplici.
- **Integrazione**: tray, notifiche, single-instance (`requestSingleInstanceLock`), deep link (`setAsDefaultProtocolClient`), login item (`setLoginItemSettings` solo macOS/Windows) sono API del processo main [F4]; su Linux l'autostart richiede XDG/terze parti. `autoUpdater` integrato supporta solo macOS e Windows; su Linux si raccomanda il gestore pacchetti, quindi per Fedora “prima” l'updater in-app non è coperto senza `electron-updater`/terze parti [F4].
- **Packaging**: Forge copre i formati richiesti con maker dedicati (deb, rpm, flatpak, snap, dmg, squirrel.windows, wix-msi, appx/msix); la firma Authenticode/notarizzazione resta a carico della pipeline [F4][F14]. La notifica macOS richiede app firmata [F4].
- **Verdetto**: è il fallback solido se WebKitGTK causa problemi di resa o performance su Fedora, o se il team è solo TypeScript. Non è la prima scelta per un prodotto Fedora-first attento al footprint: si paga Chromium in download, RAM e aggiornamenti di sicurezza.

### 3.4 Qt 6 — valutazione

- **Punti forti**: 6.12 è LTS (30 set 2026); supporta Linux, Windows, macOS e Android 9–17; QML nativo, ottimo per UI desktop dense e integrazione con il sistema; Qt Installer Framework per installer [F5]. Se mYagent avesse requisiti grafici/industriali o un team C++, è una scelta rispettabile.
- **Licenze**: LGPLv3 consente di collegare dinamicamente e tenere chiuso il proprio codice, ma impone sorgenti Qt, notice, possibilità di re-link e nessuna restrizione contraria; alcuni moduli (es. Qt Graphs, Qt HTTP Server, Qt MQTT, Qt Network Authorization) sono GPL-only; in alternativa licenza commerciale [F5]. Per un progetto open source la compliance è gestibile, ma va presidiata modulo per modulo.
- **Limiti per mYagent**: UI da scrivere in QML/C++ (o Python) e non riusabile sul web; se si sceglie Qt WebEngine si incorpora Chromium e si perde il vantaggio “webview di sistema”; updater, deep-link e autostart non hanno una suite first-party equivalente ai plugin Tauri e vanno implementati/integrati. **Non consigliata per v1**, salvo requisiti C++/QML o supporto commerciale LTS.

### 3.5 Flutter desktop — valutazione

- **Punti forti**: un solo codice UI per desktop e Android; motore di rendering proprio, quindi resa consistente; supporto desktop stabile [F6]. Se “una UI sola” fosse un requisito assoluto, Flutter sarebbe la scelta più diretta.
- **Limiti**: le guide ufficiali di deployment desktop descrivono Snap Store per Linux, Microsoft Store per Windows e App Store per macOS; per RPM/DEB/Flatpak, MSI/NSIS e DMG/notarizzazione serve tooling aggiuntivo [F6]. Tray, autostart, single-instance, deep link, updater e notifiche sono coperti da plugin (spesso di terze parti) e da test per OS; non sono funzionalità first-party del desktop. Inoltre, se Flutter fosse solo per Android, si aggiungerebbe un secondo stack (Dart) accanto a Tauri/TS; se fosse anche desktop, Tauri uscirebbe dalla scelta.
- **Verdetto**: buona opzione solo se si sceglie Flutter anche per il desktop e si accetta di costruire la pipeline di packaging e integrazione; non è la scelta migliore per Fedora-first con requisiti di integrazione nativa e sidecar backend.

### 3.6 Packaging per OS

| OS | Formati consigliati | Firma / trust | Note |
|---|---|---|---|
| Fedora | **RPM** (primario) + **AppImage** (fallback) + **Flatpak** (thin client) | RPM GPG; AppImage GPG incorporata; build Flatpak pubblicata da Flathub [F2] | Dipendenze WebKitGTK 4.1; testare Fedora corrente e precedente; Flatpak sandbox richiede rete/permessi [F1][F14] |
| Ubuntu/Debian | **DEB** + Flatpak + AppImage | Repo APT firmato (`InRelease`); AppImage GPG; Flatpak [F2][F14] | Base consigliata Ubuntu 22.04/Debian 12; DEB non include la firma GPG del pacchetto |
| Windows | **MSI** o **NSIS** | Authenticode + timestamp; Azure Artifact Signing (ex Trusted Signing) o certificato OV/EV; SmartScreen e Smart App Control [F2][F14] | MSI solo su Windows; cross-compile NSIS solo come ultima risorsa; firmare anche il sidecar [F2] |
| macOS | **DMG** + app bundle | Developer ID Application, hardened runtime, notarizzazione e stapling; Apple Developer a pagamento [F2][F14] | Richiede un Mac per firma/notarizzazione; app bundle per updater; Mac App Store non adatto a sidecar/servizi locali |
| Android | **APK** diretto + **AAB** Play + **F-Droid** | Upload key/Play App Signing; APK v2/v3; firma F-Droid [F11] | Vedi §5; due flavor per FCM vs UnifiedPush |

### 3.7 Verdetto desktop

**Tauri 2 + UI web** è il miglior compromesso per mYagent: copre con plugin ufficiali tutte le integrazioni richieste, produce RPM/DEB/AppImage/MSI/NSIS/DMG e mantiene il footprint inferiore a Electron. **Electron** è il piano B se WebKitGTK rende male o se la priorità è la resa Chromium; **Qt** il piano C per contesti C++/enterprise; **Flutter** il piano C se la UI unica desktop+Android diventa più importante dei plugin nativi. La POC deve misurare avvio a freddo, RSS a riposo e con una sessione agente, resa WebKitGTK su Fedora e tempi di build, prima di bloccare la scelta.

**Prestazioni e memoria (lettura qualitativa):** Tauri non incorpora un browser, ma WebKitGTK resta un processo con la sua impronta; Electron aggiunge Chromium e Node e quindi un costo maggiore per finestra/processo; Qt con QML nativo è la via più leggera, mentre Qt WebEngine riporta Chromium; Flutter paga il proprio motore di rendering. Nessuna di queste affermazioni sostituisce una misura: la POC deve registrare RSS a riposo, RSS durante streaming SSE, tempo di avvio a freddo e dimensione dell'installer per ogni OS [F1][F4][F5][F6].

## 4. Backend

### 4.1 Confronto

| Stack | Punti di forza | Limiti per mYagent | Licenza / versione |
|---|---|---|---|
| **Python/FastAPI** | Ecosistema agenti/LLM il più ampio; Pydantic; OpenAPI/JSON Schema automatici; WebSocket nativo; SSE via StreamingResponse; SQLAlchemy/Alembic | Due runtime (Rust + Python); sidecar PyInstaller da firmare e testare; GIL per carichi CPU-bound; startup/peso maggiori; CVE Python da presidiare [F3][F7] | MIT; 0.168.3; Python ≥3.11 [F7] |
| **Rust/Axum** | Un solo linguaggio con Tauri; binario singolo; memoria/avvio ottimi; SSE e WebSocket first-party; Tower/Tokio; sqlx | OpenAPI/codegen non first-party (es. utoipa); tempi di compilazione; curva Rust; ecosistema agenti più povero | MIT; 0.8.9 [F7] |
| **Go** | Binario statico, deploy semplice, basso consumo, net/http maturo; SSE via `http.Flusher` | WebSocket e OpenAPI via librerie terze; ecosistema agenti limitato; meno riuso con Tauri | BSD-3; 1.27.5 [F7] |
| **Node/Nest** | Stesso linguaggio del frontend; OpenAPI via `@nestjs/swagger`; SSE/WebSocket; team JS | Node + Python se si vuole ecosistema agenti; footprint e dipendenze npm; packaging runtime | MIT; Nest 12.7.3; Node ≥20 [F7] |

**Lettura:** FastAPI è la scelta con il miglior rapporto velocità di sviluppo/ecosistema per un prodotto agentico; Axum è tecnicamente superiore se il core è Rust e non servono librerie Python. **Non** consiglio Nest solo per “avere TypeScript anche sul backend”: aggiunge un runtime e non risolve il problema agenti. Go è una buona scelta solo se il team è Go-first e il core è soprattutto orchestrazione HTTP.

### 4.2 Packaging del backend: servizio, sidecar, Docker

Il backend deve avere **due modalità di esecuzione dallo stesso codice**:

1. **Local mode (desktop)**: Tauri avvia il backend come sidecar su `127.0.0.1` con porta effimera e token di sessione; il ciclo di vita è legato all'app. È il default per l'utente singolo.
2. **Server mode (sempre attivo)**: backend come servizio autonomo su un host Linux/macOS/Windows o in container, raggiungibile solo via tailnet. È la modalità necessaria per Android quando il PC è spento e per il multi-utente.

| Piattaforma | Meccanismo | Note operative |
|---|---|---|
| Linux | **systemd user unit** (`systemctl --user`, `loginctl enable-linger` per restare attivo senza login) oppure unit di sistema | Hardening: `User=`, `NoNewPrivileges=yes`, `ProtectSystem=strict`, `ReadWritePaths=`, `PrivateTmp=yes`, `RestrictAddressFamilies=`; bind solo loopback/tailnet [F9] |
| macOS | **launchd**: LaunchAgent per-utente (`~/Library/LaunchAgents`) o LaunchDaemon di sistema (`/Library/LaunchDaemons`) | `KeepAlive`, `RunAtLoad`, label; non fare daemonize/fork; log via `StandardOutPath`/`StandardErrorPath`; firmare/notarizzare il binario [F9] |
| Windows | **Servizio SCM** (registrazione con `sc.exe`/installer o wrapper) | Gira anche senza utente connesso; nessuna UI: il client desktop resta separato; il servizio non va usato per il tray [F9] |
| Sidecar | Tauri `externalBin`; Python con PyInstaller (preferire onedir a onefile per avvio/AV) | Nome con target-triple; firma del binario; health-check, porta/token, log, shutdown pulito; aggiornamento atomico con l'app [F3][F7] |
| Docker | Immagine Linux + volume per SQLite/Postgres; solo server/self-host | Non usare Docker per il desktop locale; Docker Desktop è pesante e aggiunge un daemon; il container non risolve auth/TLS, che restano a carico del reverse proxy/tailnet [F7] |

**Scelta consigliata:** FastAPI come servizio autonomo; in local mode Tauri lo impacchetta come sidecar (PyInstaller) e lo avvia; in server mode lo stesso pacchetto gira sotto systemd/launchd/Windows service/Docker. **Rischio sidecar**: peso (decine di MB), falsi positivi AV, tempi di avvio, firma per OS. Mitigazioni: onedir, firma Authenticode/notarizzazione, SBOM, health-check con timeout, log strutturati, fallback “collega a backend già in esecuzione” e test su Fedora/Ubuntu/Windows/macOS. Se il sidecar diventa il collo di bottiglia, il gate di passaggio ad Axum è la presenza di un core agent in Rust o l'assenza di dipendenze Python.

### 4.3 Persistenza: SQLite vs PostgreSQL

- **SQLite** è embedded, senza server, un file (più WAL/SHM), transazioni ACID; è adatto a single-user e a un solo processo backend. In WAL i lettori non bloccano il writer e il writer non blocca i lettori, ma **resta un solo writer alla volta**; il DB non va messo su filesystem di rete [F8]. Backup: API di backup online o `VACUUM INTO`; migrazioni versionate (Alembic o sqlx); backup automatico prima di ogni migrazione; cifratura del disco/OS (o SQLCipher, da valutare a parte).
- **PostgreSQL** è client/server, MVCC, scritture concorrenti, ruoli/RLS, estensioni, backup/PITR; giusto per server multi-utente/team, non per il desktop [F8]. Licenza PostgreSQL, permissiva [F8].
- **Decisione**: **SQLite WAL in v1**, con schema che include già `user_id`/`owner_id` e un repository layer; **PostgreSQL** solo quando esiste un server multi-utente o più writer concorrenti. Non introdurre Postgres “per il futuro”: aggiunge servizio, backup e upgrade al desktop. Non usare mai il DB direttamente da Android o dal frontend: solo il backend vi accede.

### 4.4 Comunicazione e OpenAPI

- **REST/JSON** per comandi, CRUD, configurazione, pairing e health; **SSE** per stream unidirezionali server→client (token dell'agente, eventi, stato job); **WebSocket** solo per sessioni bidirezionali (voce, interruzioni, controllo live). SSE è uno standard WHATWG con riconnessione e `Last-Event-ID`; WebSocket è RFC 6455, stateful e richiede attenzione a proxy/timeout [F10].
- **SSE vs WebSocket**: SSE è più semplice e robusto dietro proxy e Tailscale Serve; WebSocket serve quando il client deve inviare messaggi fuori dal ciclo request/response. Evitare di costruire tutto su WebSocket: più difficile da testare, autenticare e scalare. Con `EventSource` non si possono impostare header arbitrari: usare cookie `HttpOnly` same-site o un token effimero, oppure `fetch` in streaming/WebSocket; non mettere token lunghi in query string o log [F10].
- **OpenAPI**: FastAPI genera OpenAPI e JSON Schema; usare **OpenAPI 3.1** come contratto versionato (`/api/v1`) e generare i client con **OpenAPI Generator** (Kotlin, TypeScript) o **openapi-typescript** per i tipi [F7][F10]. SSE/WebSocket non sono descritti nativamente da OpenAPI: documentare a parte lo schema degli eventi e testarlo. In CI: lint del contratto, diff contro la versione pubblicata, test consumer con i client generati. Se si sceglie Axum, aggiungere `utoipa` (o equivalente) e lo stesso pipeline; Nest ha `@nestjs/swagger`; Go richiede tooling esterno [F7].
- **Sicurezza del canale locale**: il backend in local mode ascolta solo `127.0.0.1`/Unix socket, rifiuta `Origin` non dell'app, richiede un token per-launch e non logga token; il webview non deve poter raggiungere porta pubblica. In server mode: bind su IP tailnet o `127.0.0.1` dietro Tailscale Serve, firewall in deny, TLS 1.3 (o HTTPS di Serve) [F12].

## 5. Android

### 5.1 Framework

| Opzione | Pro | Contro per mYagent | Licenza / stato |
|---|---|---|---|
| **Kotlin + Jetpack Compose** | UI nativa raccomandata da Android; accesso diretto a notifiche, Keystore, foreground service, WorkManager, deep link, Play/F-Droid; nessun bridge | UI da mantenere separata dal desktop; team Kotlin | Apache-2.0 (Kotlin, Compose) [F11] |
| **Flutter** | Una UI per Android e (se scelto) desktop; ottimo per prototipazione; ecosistema plugin ampio | Se il desktop è Tauri, non c'è riuso UI; notifiche/background/Keystore via plugin; APK più grande del nativo | BSD-3 [F6] |
| **KMP** | Condivide logica/API client tra Android/iOS/desktop; Compose Multiplatform condivide la UI | Non necessario in v1 (desktop Tauri/Web); aggiunge build e complessità; utile solo se si aggiunge iOS o si sceglie Compose anche su desktop | Apache-2.0 [F11] |

**Scelta:** **Kotlin + Compose** per v1. L'API client può essere generato da OpenAPI in Kotlin, così il contratto resta condiviso con il desktop. KMP/Compose Multiplatform è un'opzione per il futuro iOS, non un requisito architetturale ora [F11].

### 5.2 Notifiche: FCM vs UnifiedPush/ntfy vs WebSocket

- **FCM** è il canale più affidabile su dispositivi con Google Play Services: la documentazione richiede Android 7.0+ e l'app Google Play Store installata [F11]. È gratuito ma introduce una dipendenza da Google (Firebase, Play Services), non è disponibile su dispositivi de-Googled e **F-Droid vieta Google Play Services/Firebase** nella repository principale; serve una flavor FLOSS separata [F11]. I payload passano dall'infrastruttura Google: inviare solo un “wake” senza contenuto sensibile e scaricare i dati via API.
- **UnifiedPush** è uno standard aperto e decentralizzato: l'app si registra presso un distributor scelto dall'utente (ntfy, NextPush, Conversations, ecc.), che consegna il messaggio; funziona su Android de-Googled e su ROM custom; il server è self-hostable [F11]. **ntfy** è un server/distributor Apache-2.0 con app Play/App Store/F-Droid; attenzione: i nomi dei topic sono pubblici, quindi usare topic casuali lunghi e autenticazione, e non mettere segreti nei messaggi [F11].
- **WebSocket diretto** è adatto solo con app in foreground o foreground service (FGS): da Android 8 ci sono limiti alle esecuzioni in background; Doze/App Standby differiscono CPU e rete; Android 14 richiede un tipo dichiarato per ogni FGS e il relativo permesso [F11]. Non è un canale di wake affidabile né un sostituto di push.
- **Raccomandazione**: definire un'interfaccia `Notifier` e due flavor:
  - **F-Droid/self-host**: UnifiedPush con ntfy self-hosted (o altro distributor); notifica “wake” + fetch via Tailscale; nessuna dipendenza Google.
  - **Play (opzionale)**: FCM per la massima consegna; stesso payload minimale; registrazione token presso il backend.
  - **In-app**: SSE/WebSocket per lo streaming live; FGS con notifica visibile solo durante una sessione attiva; WorkManager per retry differiti. Richiedere `POST_NOTIFICATIONS` su Android 13+ con spiegazione [F11].

### 5.3 Sicurezza, background, networking

- **Keystore**: generare una chiave di dispositivo non esportabile nel Keystore (hardware-backed dove disponibile, es. StrongBox/TEE), usarla per autenticare il dispositivo e cifrare segreti; autenticazione utente per l'uso; non salvare refresh token in chiaro [F11]. Il pairing desktop/Android produce un segreto breve; il token a lungo termine resta nel Keystore e può essere revocato dal desktop.
- **Rete**: solo HTTPS/TLS 1.3; niente cleartext; `network_security_config` per trust anchor e pinning solo se c'è un piano di rotazione; con Tailscale Serve usare i certificati di sistema e evitare pinning rigido che rompe il rinnovo; non accettare certificati self-signed arbitrari [F11][F12].
- **Background**: Doze e App Standby limitano rete/CPU; usare FCM/UnifiedPush per il wake, WorkManager per job differibili, FGS solo per attività visibili e con tipo corretto; non promettere “sempre connesso” [F11]. Test su OEM con risparmio energetico aggressivo.
- **Auth futura**: per il multi-utente usare OAuth 2.0 Authorization Code + PKCE con browser esterno/Custom Tabs (RFC 8252, RFC 7636), non una WebView incorporata; legare il token al Keystore [F12].

### 5.4 Distribuzione APK

- **Play**: Android App Bundle (AAB) con Play App Signing; da **31 agosto 2026** nuove app e aggiornamenti devono avere come target **Android 16 (API 36)** o superiore [F11]. La build Play può includere FCM; è la via per l'utente mainstream.
- **APK diretto**: APK firmato (schema v2/v3) pubblicato su GitHub Releases; l'utente aggiorna manualmente (nessun aggiornamento automatico Play); un updater in-app richiede `REQUEST_INSTALL_PACKAGES` e va evitato in v1 per superficie d'attacco e friction [F11].
- **F-Droid**: richiede FLOSS, build riproducibile e toolchain libera; vieta Google Play Services/Firebase e pubblica la build senza FCM (flavor UnifiedPush) [F11]. F-Droid ricompila dai sorgenti: niente dipendenze proprietarie.
- **Raccomandazione**: due flavor con stesso codice ma dipendenze diverse: `fdroid` (UnifiedPush/ntfy) e `play` (FCM); APK firmato su GitHub Releases per chi non usa store. Non condividere la stessa `applicationId` tra flavor con chiavi diverse.

## 6. Accesso remoto

| Opzione | Modello | Pro | Limiti / rischi per mYagent |
|---|---|---|---|
| **Tailscale** | Mesh WireGuard + control plane SaaS; NAT traversal; MagicDNS; ACL/grant; Serve/Funnel [F12] | Zero port forwarding; identità dispositivo; ACL per porta; Serve con TLS automatico; client Android/desktop | Control plane di terzi; ACL default allow-all se non definite; Funnel è pubblico (beta, porte 443/8443/10000, banda limitata); dipendenza dall'account [F12] |
| **Headscale** | Control server self-hosted compatibile Tailscale; un solo tailnet [F12] | Controllo pieno, open source BSD-3; si usano client Tailscale | Funzionalità/parità da verificare; operatività (VPS, DB, TLS, aggiornamenti); non è un SaaS |
| **WireGuard self-hosted** | Tunnel punto-punto; server con IP pubblico/UDP o relay; chiavi statiche [F12] | Protocollo minimale e veloce; nessun control plane di terzi; client ufficiali Android | Gestione chiavi/peer, firewall, NAT keepalive, endpoint pubblico; niente identità/ACL/SSO integrate; più lavoro operativo |
| **Cloudflare Tunnel** | `cloudflared` outbound-only verso edge Cloudflare; hostname pubblico; Access per policy [F12] | Nessuna porta in ingresso; Access con IdP; utile per UI web | Traffico instradato via Cloudflare; terminazione/policy al edge; dipendenza da terzi; hostname pubblico da proteggere; non è un modello E2E come WireGuard; solo se serve una UI web |
| **VPN classica** (OpenVPN/IPsec) | Full tunnel o site-to-site | Matura in contesti aziendali | Server/apparato, configurazione, split tunneling, nessuna auth applicativa; non necessaria per mYagent |

**Raccomandazione**: **Tailscale + `tailscale serve`**, tailnet dedicata, **niente Funnel**. Il backend ascolta su `127.0.0.1` o sull'IP tailnet; `tailscale serve --https=443 localhost:<porta>` espone solo la UI/API alla tailnet con certificato valido; un grant limita l'accesso alla porta del backend ai soli dispositivi dell'utente [F12]. In alternativa per chi non accetta un control plane SaaS: **Headscale**; per chi vuole solo protocollo: **WireGuard** su VPS/router. **Cloudflare Tunnel** non è il default: valutarlo solo per una futura UI web, con Access e auth applicativa, mai per API senza autenticazione.

**Pairing e auth (obbligatori anche con Tailscale)**:
- Il desktop mostra un QR/codice monouso (scadenza breve, rate limit); Android genera una chiave nel Keystore, la registra usando il codice e riceve token di sessione brevi + refresh revocabile. Il pairing va registrato negli audit log e revocabile per dispositivo.
- Tailscale ACL/grant sono un controllo di rete, non un'autorizzazione utente: ogni richiesta API deve autenticare e autorizzare (ownership, ruolo). NIST SP 800-207: nessuna fiducia implicita per posizione di rete, verifica per richiesta, least privilege [F12].
- TLS: con Serve usare HTTPS e CA di sistema; per accessi fuori tailnet usare TLS 1.3 e certificati validi, mai HTTP in chiaro; per il multi-utente OIDC + PKCE con browser esterno, RBAC e, se serve, Postgres con RLS [F12].
- **Mai esporre il backend**: niente port forwarding, niente bind `0.0.0.0`, niente Funnel; firewall in deny; il backend non risponde su interfacce pubbliche. Tailscale non è un sostituto dell'auth applicativa, e un tailnet compromesso non deve dare accesso illimitato ai dati.

## 7. CI/CD, firma, aggiornamenti, SBOM e licenze

### 7.1 Pipeline multi-OS

- **GitHub Actions** con matrix: Linux (container Ubuntu 22.04 per DEB/AppImage, container Fedora per RPM), Windows (MSI/NSIS), macOS (arm64 + x64 per DMG/app), Android (Gradle). Runner hosted Linux/Windows/macOS; per ARM usare runner ARM o QEMU con cautela [F13][F3].
- **Tauri**: usare `tauri-action`/pipeline ufficiale; macOS richiede un Mac per firma/notarizzazione; Windows MSI richiede Windows; Linux va costruito sulla base più vecchia supportata [F2][F3]. Separare job di build, firma e pubblicazione; ambienti protetti con reviewer per i segreti; `permissions` minime; pin delle action a SHA; OIDC verso cloud invece di chiavi long-lived; cache di Cargo/npm/pip.
- **Artefatti**: versioning SemVer allineato tra app, backend, sidecar e contratto API; note di rilascio generate; checksum SHA-256; canali `stable`/`beta`; niente build “locali” pubblicate.

### 7.2 Firma

| Piattaforma | Cosa firmare | Come |
|---|---|---|
| Linux | RPM, AppImage, metadati repo APT; Flatpak | GPG per RPM (`TAURI_SIGNING_RPM_KEY`), GPG incorporata AppImage, `InRelease` per APT; Flatpak: build e pubblicazione su Flathub [F2][F14] |
| Windows | `.exe`/`.dll`, installer MSI/NSIS, sidecar | Authenticode con `signtool`/Azure Artifact Signing o certificato OV/EV; timestamp RFC 3161; SmartScreen/Smart App Control [F2][F14] |
| macOS | app bundle, sidecar, DMG | Developer ID Application + hardened runtime + notarizzazione + stapling; firmare anche il sidecar; universale arm64+x86_64 [F2][F14] |
| Android | APK/AAB | Upload key + Play App Signing; firma APK v2/v3; chiave F-Droid separata; backup offline [F11] |
| Update | artefatti updater | Firma separata Tauri (chiave dedicata, non disabilitabile); conservare la chiave privata offline [F3] |

### 7.3 Aggiornamenti

- **Tauri updater**: per AppImage, bundle macOS (`.app.tar.gz`), MSI/NSIS; endpoint HTTPS, versione SemVer, firma obbligatoria; supporta server dinamico o JSON statico e `installMode` Windows; non copre DEB/RPM/Flatpak [F3]. Per questi ultimi lasciare l'aggiornamento a `dnf`/`apt`/Flathub e **disabilitare** l'updater in-app per evitare doppio aggiornamento.
- **Electron**: `autoUpdater` integrato solo macOS/Windows; su Linux usare il gestore pacchetti; eventuale `electron-updater` è una dipendenza aggiuntiva da valutare [F4].
- **Android**: Play aggiorna AAB; F-Droid aggiorna la build FLOSS; APK diretto resta manuale. Non introdurre un updater APK in v1.
- **Backend/sidecar**: in local mode il backend è versionato con l'app e aggiornato atomicamente; in server mode si aggiorna col pacchetto/servizio. Migrazioni DB forward-only, backup pre-migrazione, compatibilità API `N-1` con i client, finestra di manutenzione e rollback del pacchetto (non del DB).
- **Chiavi**: perdere la chiave updater Tauri o l'upload key Android blocca la distribuzione; custodire in vault/HSM o backup offline cifrato, con procedura di rotazione documentata [F3][F11].

### 7.4 SBOM, supply chain e CRA

- Generare **SBOM per ogni release** in **CycloneDX** o **SPDX 3.0**, per desktop, backend, sidecar e Android; includere dipendenze dirette/transitive e, separatamente, librerie di sistema dinamiche (WebKitGTK, GTK, runtime) [F13]. Conservare SBOM e checksum con l'artefatto; firmare l'SBOM o attestarla.
- **Provenance**: SLSA v1.1 e GitHub Artifact Attestations per collegare artefatto → workflow → commit; NIST SSDF come framework di processo; scansione vulnerabilità e licenze in CI, aggiornamenti automatici delle dipendenze [F13].
- **CRA**: il Cyber Resilience Act è in vigore dal 10 dic 2024; gli obblighi di segnalazione si applicano dall'**11 settembre 2026**, gli obblighi principali dall'**11 dicembre 2027**; verificare con il legale se mYagent ricade come “open-source steward” o “manufacturer” e predisporre vulnerability handling, aggiornamenti di sicurezza e documentazione [F13].
- **Licenze**: Tauri MIT/Apache-2.0; Electron MIT; Flutter BSD-3; Qt LGPLv3/GPLv3/commerciale; FastAPI/Axum/Nest MIT; Go BSD-3; SQLite public domain; PostgreSQL license; Tailscale/Headscale BSD-3; cloudflared/ntfy Apache-2.0; WireGuard GPL-2.0 (kernel); Kotlin, Jetpack Compose e KMP Apache-2.0 [F4][F5][F6][F7][F8][F12][F11]. FCM/Play Services sono proprietari: tenerli fuori dalla build F-Droid [F11]. Generare `THIRD_PARTY_NOTICES`, verificare compatibilità e includere il testo LGPL se si sceglie Qt.

## 8. Architettura raccomandata e matrice componenti

```
Desktop (Tauri 2 / Web UI) ──REST+SSE──┐
                                        ├── Backend FastAPI (agenti, auth, SQLite WAL)
Android (Kotlin/Compose) ──Tailscale───┘        │
                                        ├── FCM (flavor Play) / ntfy (flavor F-Droid)
Server mode: systemd / launchd / SCM / Docker ──┘  (stesso backend, Postgres opzionale)
```

**Modalità**: (a) **Local**: Tauri avvia il backend sidecar su loopback, DB in directory utente, nessuna esposizione; (b) **Server**: backend come servizio su host sempre acceso, DB in directory dati, accesso solo tailnet; (c) **Flatpak**: thin client che parla con il backend host, non sidecar con privilegi pieni.

| Componente | Condiviso | Adattato | Specifico OS |
|---|---|---|---|
| UI desktop | Componenti web, design system, i18n, stato | Bridge Tauri, capability, CSP, realtime | WebView/WebKitGTK, convenzioni menu/tray, DPI |
| Contratto/API | OpenAPI, eventi SSE, error model, versioning | Client TS/Kotlin generati, auth header | Configurazione TLS/CA, deep link |
| Backend | FastAPI, agent runtime, auth, billing/quota | Modalità sidecar/servizio, path dati, log | systemd/launchd/SCM, firewall |
| Dati | Schema, migrazioni, backup, cifratura | Percorsi XDG/`Application Support`/`%APPDATA%` | Permessi filesystem, disco cifrato |
| Integrazione OS | Tray, notifiche, autostart, single-instance, deep link (Tauri) | Capability e lifecycle | LaunchAgent, XDG autostart, registry, WebKitGTK |
| Aggiornamenti | Manifest, canali, firma, note | Strategia per formato | AppImage/Windows/macOS via Tauri; RPM/DEB/Flatpak via repo; Play/F-Droid |
| Android | Client API generato, protocollo pairing, design | Compose UI, notifiche, foreground | Keystore, FCM/UnifiedPush, FGS/Doze, intent filter |
| Accesso remoto | Pairing, token, audit, RBAC futuro | Config Tailscale/WireGuard, Serve | Client Tailscale/WireGuard Android/desktop |
| CI/CD | Workflow, SBOM, firma, test contratto | Runner e packaging per OS | Certificati Apple/Windows, GPG RPM, Play/F-Droid |

## 9. Rischi e mitigazioni

| Rischio | Impatto | Mitigazione |
|---|---|---|
| Resa/performance WebKitGTK su Fedora | Alto: blocca la scelta Tauri | POC con UI reale su Fedora e Ubuntu 22.04/24.04; evitare CSS/API esotiche; fallback Electron |
| Flatpak vs agente locale | Alto: sandbox blocca file/processi | RPM/AppImage per full local; Flatpak thin client verso backend host; test permessi/portali |
| Sidecar Python: peso, AV, firma, update | Medio-alto | onedir, firma per OS, health-check, log, versione bloccata; fallback Axum o backend servizio |
| Perdita chiave updater/upload | Alto: nessun update | Vault, backup offline, doppia custodia, procedura di rotazione e test di ripristino |
| Tailscale/ACL mal configurate | Alto: esposizione dati | Grant espliciti, deny-by-default, audit, nessun Funnel; test di penetrazione; fallback Headscale/WireGuard |
| FCM vs F-Droid / de-Googled | Medio: funzionalità mancante | Flavor separate, `Notifier` astratto, UnifiedPush/ntfy per F-Droid, test senza Play Services |
| Background Android/Doze | Medio: notifiche perse | Push per wake, FGS solo per sessioni attive, WorkManager, test OEM; non usare socket persistente |
| Supply chain Python/npm/Cargo | Alto | lockfile, SBOM, scansione CVE, dipendenze minime, attestazioni, revisione aggiornamenti |
| Doppio aggiornamento (updater + repo) | Medio | Disabilitare updater in-app per RPM/DEB/Flatpak; canali separati |
| Scope creep (iOS/KMP/Qt/Electron) | Medio | Gate decisionali espliciti; v1 Tauri+FastAPI+Compose; KMP solo con iOS |
| CRA / licenze Qt / FCM | Medio-alto | Revisione legale, SBOM, notice, flavor FLOSS, niente moduli GPL se non compatibili |

## 10. Decisioni raccomandate e alternative di riserva

**Decisioni (ADR sintetiche):**

1. **Desktop**: Tauri 2 + UI web; Fedora RPM come primo canale, AppImage come fallback, Flatpak come thin client; Electron come piano B.
2. **Backend**: FastAPI come servizio autonomo + sidecar in local mode; Axum come alternativa se il team è Rust-first; Nest/Go non prioritari per v1.
3. **Dati**: SQLite WAL in v1; PostgreSQL dietro repository layer per multi-utente; backup e migrazioni versionate.
4. **API**: REST/JSON + SSE; WebSocket solo per sessioni live; OpenAPI 3.1 come contratto, client TS/Kotlin generati, test di compatibilità.
5. **Android**: Kotlin + Compose; UnifiedPush/ntfy per F-Droid/self-host, FCM opzionale per Play; Keystore, HTTPS, push per wake; APK firmato + AAB Play.
6. **Accesso remoto**: Tailscale + Serve + pairing applicativo; niente Funnel, niente porte pubbliche; Headscale o WireGuard come fallback; Cloudflare Tunnel solo per UI web con Access.
7. **CI/CD**: GitHub Actions matrix, firma su ogni piattaforma, SBOM CycloneDX/SPDX, attestazioni SLSA, presidio CRA.

**Alternative di riserva e trigger:**

- **Electron** se WebKitGTK non raggiunge qualità/performance accettabili su Fedora o se la resa Chromium è un requisito di prodotto; costo: più RAM/download e updater Linux da costruire.
- **Rust/Axum** se il sidecar Python supera i limiti di peso/avvio o se il team è Rust-first; costo: OpenAPI/codegen e ecosistema agenti da integrare.
- **Flutter** se “una sola UI desktop+Android” diventa il vincolo dominante; costo: packaging nativo e plugin di integrazione da mantenere.
- **Qt 6.12 LTS** se servono C++/QML, supporto commerciale o requisiti grafici/industriali; costo: licenze e UI non condivisa col web.
- **Headscale** se non si accetta il control plane Tailscale; **WireGuard** se non si vuole alcun control plane di terzi; costo: operatività e gestione chiavi.
- **PostgreSQL** solo con multi-utente reale o più writer; **OIDC + PKCE** quando arriva il login multi-utente.

**Gate prima di bloccare lo stack (POC misurabile):** avvio a freddo e RSS a riposo e con sessione agente; tempo di build e dimensione pacchetti per OS; resa WebKitGTK su Fedora; notifiche/tray/single-instance/deep-link/autostart; updater firmato e rollback; pairing + Tailscale Serve da Android; migrazione SQLite + backup; SBOM e firma in CI. Senza questi dati, ogni confronto di “prestazioni” è un'opinione.

## 11. Fonti

**Data di consultazione di tutte le URL: 2026-12-20.** Le versioni citate sono quelle osservate a tale data.

- **[F1] Tauri — core, sicurezza, plugin, release, prerequisiti**: https://v2.tauri.app/start/ · https://v2.tauri.app/concept/process-model/ · https://v2.tauri.app/security/ · https://v2.tauri.app/security/capabilities/ · https://v2.tauri.app/security/csp/ · https://v2.tauri.app/plugin/ · https://v2.tauri.app/release/ · https://v2.tauri.app/start/prerequisites/ · https://github.com/tauri-apps/tauri
- **[F2] Tauri — distribuzione e firma**: https://v2.tauri.app/distribute/rpm/ · https://v2.tauri.app/distribute/debian/ · https://v2.tauri.app/distribute/appimage/ · https://v2.tauri.app/distribute/flatpak/ · https://v2.tauri.app/distribute/windows-installer/ · https://v2.tauri.app/distribute/dmg/ · https://v2.tauri.app/distribute/macos-application-bundle/ · https://v2.tauri.app/distribute/sign/macos/ · https://v2.tauri.app/distribute/sign/windows/ · https://v2.tauri.app/distribute/sign/linux/
- **[F3] Tauri — sidecar, updater, pipeline GitHub**: https://v2.tauri.app/develop/sidecar/ · https://v2.tauri.app/plugin/updater/ · https://v2.tauri.app/distribute/pipelines/github/
- **[F4] Electron**: https://www.electronjs.org/docs/latest/tutorial/process-model · https://www.electronjs.org/docs/latest/tutorial/security · https://www.electronjs.org/docs/latest/api/auto-updater · https://www.electronjs.org/docs/latest/api/app · https://www.electronjs.org/docs/latest/api/tray · https://www.electronjs.org/docs/latest/api/notification · https://www.electronforge.io/config/makers · https://releases.electronjs.org/ · https://github.com/electron/electron/blob/main/LICENSE
- **[F5] Qt**: https://www.qt.io/blog/qt-6.12-released · https://doc.qt.io/qt-6/licensing.html · https://www.qt.io/development/open-source-lgpl-obligations · https://doc.qt.io/qt-6/supported-platforms.html · https://doc.qt.io/qt-6/android.html · https://doc.qt.io/qtinstallerframework/
- **[F6] Flutter**: https://docs.flutter.dev/platform-integration/desktop · https://docs.flutter.dev/deployment/linux · https://docs.flutter.dev/deployment/windows · https://docs.flutter.dev/deployment/macos · https://docs.flutter.dev/platform-integration/android · https://github.com/flutter/flutter/blob/master/LICENSE · https://storage.googleapis.com/flutter_infra_release/releases/releases_linux.json
- **[F7] Backend**: https://fastapi.tiangolo.com/features/ · https://fastapi.tiangolo.com/advanced/websockets/ · https://github.com/fastapi/fastapi/blob/master/LICENSE · https://pypi.org/project/fastapi/ · https://docs.rs/axum/latest/axum/response/sse/index.html · https://docs.rs/axum/latest/axum/extract/ws/index.html · https://github.com/tokio-rs/axum · https://crates.io/api/v1/crates/axum · https://pkg.go.dev/net/http · https://go.dev/LICENSE · https://go.dev/VERSION?m=text · https://docs.nestjs.com/openapi/introduction · https://github.com/nestjs/nest/blob/master/LICENSE · https://registry.npmjs.org/@nestjs/core/latest · https://pyinstaller.org/en/stable/usage.html · https://docs.docker.com/get-started/docker-overview/
- **[F8] Persistenza**: https://www.sqlite.org/whentouse.html · https://www.sqlite.org/wal.html · https://www.sqlite.org/copyright.html · https://www.postgresql.org/about/licence/ · https://www.postgresql.org/docs/current/
- **[F9] Servizi**: https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html · https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html · https://www.freedesktop.org/software/systemd/man/latest/loginctl.html · https://developer.apple.com/library/archive/documentation/MacOSX/Conceptual/BPSystemStartup/Chapters/CreatingLaunchdJobs.html · https://learn.microsoft.com/en-us/windows/win32/services/services · https://learn.microsoft.com/en-us/dotnet/core/extensions/windows-service
- **[F10] API**: https://spec.openapis.org/oas/v3.1.1.html · https://html.spec.whatwg.org/multipage/server-sent-events.html · https://www.rfc-editor.org/rfc/rfc6455.html · https://openapi-generator.tech/docs/generators/ · https://openapi-ts.dev/introduction
- **[F11] Android**: https://developer.android.com/develop/ui/compose · https://developer.android.com/privacy-and-security/keystore · https://developer.android.com/privacy-and-security/security-config · https://developer.android.com/about/versions/oreo/background · https://developer.android.com/develop/background-work/services/fgs · https://developer.android.com/develop/background-work/services/fgs/service-types · https://developer.android.com/develop/ui/views/notifications/notification-permission · https://developer.android.com/training/monitoring-device-state/doze-standby · https://developer.android.com/guide/app-bundle · https://developer.android.com/google/play/requirements/target-sdk · https://developer.android.com/studio/publish/app-signing · https://f-droid.org/en/docs/Inclusion_Policy/ · https://firebase.google.com/docs/cloud-messaging/android/client · https://unifiedpush.org/ · https://docs.ntfy.sh/ · https://github.com/JetBrains/kotlin/blob/master/license/LICENSE.txt · https://github.com/JetBrains/compose-multiplatform · https://kotlinlang.org/docs/multiplatform/get-started.html
- **[F12] Accesso remoto, identità, licenze**: https://tailscale.com/kb/1151/what-is-tailscale · https://tailscale.com/kb/1242/tailscale-serve · https://tailscale.com/kb/1223/funnel · https://tailscale.com/kb/1018/acls · https://headscale.net/stable/ · https://www.wireguard.com/quickstart/ · https://www.wireguard.com/install/ · https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/ · https://developers.cloudflare.com/cloudflare-one/access-controls/policies/ · https://csrc.nist.gov/pubs/sp/800/207/final · https://www.rfc-editor.org/rfc/rfc8252.html · https://www.rfc-editor.org/rfc/rfc7636.html · https://www.rfc-editor.org/rfc/rfc8446.html · https://github.com/tailscale/tailscale · https://github.com/juanfont/headscale · https://github.com/cloudflare/cloudflared · https://github.com/binwiederhier/ntfy · https://git.zx2c4.com/wireguard-linux/plain/COPYING
- **[F13] CI/CD, supply chain, compliance**: https://docs.github.com/en/actions/concepts/runners/about-github-hosted-runners · https://docs.github.com/en/actions/how-tos/secure-your-work/use-artifact-attestations/use-artifact-attestations · https://cyclonedx.org/specification/overview/ · https://spdx.dev/use/specifications/ · https://slsa.dev/spec/v1.1/ · https://digital-strategy.ec.europa.eu/en/policies/cyber-resilience-act · https://csrc.nist.gov/pubs/sp/800/218/final
- **[F14] Packaging e firma (OS/standard)**: https://docs.flatpak.org/en/latest/sandbox-permissions.html · https://docs.flathub.org/docs/for-app-authors/submission · https://learn.microsoft.com/en-us/azure/trusted-signing/overview · https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution · https://wiki.debian.org/SecureApt
