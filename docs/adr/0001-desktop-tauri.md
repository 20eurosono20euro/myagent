# ADR-0001 — Tauri 2 come guscio desktop multipiattaforma

- **Stato:** Accettato (Fase 2, 2026-12-20)
- **Contesto:** mYagent deve essere un'applicazione desktop vera su Fedora (poi Ubuntu, Debian, Windows, macOS), con tray, notifiche, autostart, aggiornamenti e finestre. Il backend è un servizio separato e persistente; la UI deve poter essere condivisa tra desktop.
- **Decisione:** usare **Tauri 2 + React 19 + TypeScript + Vite** per il guscio desktop e la UI. Il backend `myagentd` è un servizio autonomo; il guscio non esegue tool né detiene provider key. Fedora RPM è il canale primario; AppImage il fallback; Flatpak è un thin client verso un backend host. Electron è il piano B se WebKitGTK non raggiunge qualità/performance accettabili su Fedora.
- **Motivazione:** WebView di sistema (footprint inferiore a Electron), plugin ufficiali per autostart/notifiche/single-instance/updater/deep-link, core Rust e capability minime, UI web riusabile con il design system. La ricerca completa è in `docs/research/technology-and-platforms.md`.
- **Conseguenze:**
  - Serve `webkit2gtk4.1-devel` e toolchain Rust su Fedora; la build va fatta su base compatibile con i target supportati.
  - La resa dipende dalla WebView dell'OS: test visivi e funzionali per piattaforma sono obbligatori.
  - Flatpak non può eseguire l'agente locale completo senza permessi espliciti: non è il canale primario.
  - Il guscio va aggiornato separatamente dal backend; i contratti API devono essere compatibili.
- **Alternative scartate:** Electron (più memoria/download, aggiornamenti Chromium frequenti; piano B), Qt 6 (UI non condivisa, licenze LGPL/commerciali, integrazioni da costruire), Flutter desktop (packaging desktop e plugin nativi meno diretti; UI Android separata).
- **Riferimenti:** `docs/research/technology-and-platforms.md`, `docs/02-architecture.md`, `docs/05-roadmap.md`.
