# ADR-0004 — Client Android nativo in Kotlin + Jetpack Compose

- **Stato:** Accettato (Fase 2, 2026-12-20)
- **Contesto:** Android deve essere un client mobile essenziale ma completo, non un desktop compresso. Non è il backend e non conserva provider key. Servono Keystore, notifiche affidabili, background corretto, pairing e streaming.
- **Decisione:** **Kotlin + Jetpack Compose + Material 3**; client HTTP Ktor/OkHttp, SSE, Keystore per la credenziale di sessione, cache locale cifrata, notifiche via **UnifiedPush/ntfy** per la build F-Droid e **FCM** come flavor Play opzionale; APK firmato come canale diretto e AAB per Play. Target API corrente (36 al 2026-12-20), minSdk 26.
- **Motivazione:** migliore integrazione con le API Android, UX nativa, accesso diretto a Keystore/notifiche/background, nessuna dipendenza da un secondo runtime UI. Il contratto API OpenAPI è condiviso con il desktop.
- **Conseguenze:** due codebase UI (React desktop e Compose Android) ma stessa specifica di design e contratto; test su emulatori/dispositivi e due flavor di notifica; niente backend su Android.
- **Alternative scartate:** Flutter (UI unica ma integrazione Android e backend ancora da mantenere; valutare solo se iOS diventa requisito), Kotlin Multiplatform (utile con iOS; non necessario per APK Android-first).
- **Riferimenti:** `docs/research/technology-and-platforms.md`, `docs/04-design-system.md`, `docs/01-requirements.md`.
