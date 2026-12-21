# mYagent Android — scheletro onboarding (Fase 8)

Scheletro **reale ma non collegato** dell'app Android di mYagent: Kotlin +
Jetpack Compose, Material 3, tema scuro caldo. Contiene l'onboarding in 3 passi
e un riepilogo "Anteprima locale".

> **Stato:** anteprima UI. Nessuna chiamata di rete, nessun pairing reale,
> nessun token, nessuna persistenza. Il manifest **non dichiara** `INTERNET`,
> `CAMERA` né `POST_NOTIFICATIONS`. Il ViewModel non ha campi per token o esito
> del pairing: "Continua" non può dichiarare un collegamento riuscito.

## Cosa c'è

- Progetto Gradle Kotlin DSL (`settings.gradle.kts`, `build.gradle.kts`,
  `app/build.gradle.kts`, version catalog in `gradle/libs.versions.toml`,
  wrapper Gradle 9.9.4).
- Tema Compose Material 3 solo scuro, senza dynamic color, gradienti o glow:
  fondo `#15120f`, superfici `#1b1713`, testo `#f2eadf`, accento lilla spento
  `#c9b7d5`, stati mint `#a4bd9b` e ambra `#d4b07a`. Titoli in serif di sistema,
  testo in sans di sistema, URL in monospace.
- Onboarding in 3 passi:
  1. **Server** — indirizzo con default `http://127.0.0.1:8765` o URL tailnet
     `https://…`; validazione locale.
  2. **Pairing** — nome dispositivo (default `Android · <modello>`) e codice
     monouso; nota esplicita che il QR arriverà dal backend e che non c'è
     fotocamera.
  3. **Verifica** — riepilogo di cosa succederebbe davvero, con le voci di rete
     marcate "Non eseguito"; "Continua" porta al riepilogo, non a una Home.
- Riepilogo **"Anteprima locale"**: nessun pairing eseguito, nessuna connessione
  aperta, nessun token ricevuto o salvato; elenco di ciò che manca.
- `OnboardingViewModel` + `StateFlow<OnboardingUiState>`; stato immutabile,
  validatori puri in `onboarding/OnboardingValidation.kt`.
- Stringhe italiane in `res/values/strings.xml`; le schermate runtime non
  contengono testi utente hardcoded (le preview usano un nome dispositivo di
  esempio).
- Accessibilità di base: `contentDescription` sul pulsante Indietro (icona
  autonoma), icone decorative con `contentDescription = null` perché seguite da
  testo; target ≥ 48 dp (pulsante principale 52 dp, `IconButton` 48 dp); testi
  ≥ 12 sp; errori con `liveRegion`; titoli con semantics `heading`; barre del
  passo escluse da TalkBack; stato mai comunicato solo con il colore.
- 36 test JVM (20 di validazione + 16 sul ViewModel), senza Robolectric né
  strumentazione; l'esecuzione via Gradle richiede comunque l'Android SDK per
  il modulo `app`.

## Cosa non c'è

| Area | Stato |
|---|---|
| Networking, TLS, `GET /health`, SSE | **Assenti.** Nessuna libreria HTTP, nessun permesso `INTERNET`. |
| Pairing reale, `complete`/`claim`, conferma admin | **Assenti.** Nessun token, nessun `client_nonce`, nessun polling. |
| QR e fotocamera | **Assenti.** Nessun permesso `CAMERA`, nessuna scansione finta. |
| Keystore / cifratura / persistenza | **Assenti.** Nessun `DataStore`, Room o SharedPreferences. |
| Notifiche push/locali | **Assenti.** Nessun permesso `POST_NOTIFICATIONS`, nessun canale. |
| Cache, Home, Chat, Attività, Approvazioni, Impostazioni, deep link | **Assenti.** |
| Font Newsreader / Inter / JetBrains Mono | **Non inclusi**; si usano serif, sans e monospace di sistema. |
| Firma release e minificazione | **Assenti.** La build release non è firmata né minificata. |
| Test strumentati / UI / TalkBack | **Assenti.** Solo test JVM. |

### Onestà del flusso

- Il pulsante **Continua** esegue solo validazioni locali. Non crea sessioni,
  non salva il codice, non apre socket.
- Il passo 3 non mostra un successo: la verifica `/health`, l'invio del codice,
  l'attesa della conferma sul desktop e il `claim` sono elencati come **non
  eseguiti**. Non c'è un countdown del codice perché non esiste un `expires_at`
  dal backend in questa fetta.
- Il riepilogo non mostra il codice inserito e dichiara "Nessun pairing è stato
  eseguito". "Ricomincia dall'inizio" azzera URL e codice e ripristina il nome
  dispositivo iniziale.
- Il campo codice esiste solo per l'input; dopo il passo 2 non viene più
  mostrato. Il codice non viene loggato né copiato negli appunti.

## Requisiti e come compilare

- JDK 17 o superiore **con `javac`** (un JRE non basta).
- Android SDK con **Platform 37.2** (API 37 minor 2) e **Build-Tools 36.0.0**.
  Compose 1.13.x richiede `compileSdk` ≥ 37.1: il progetto usa
  `compileSdk = 37` + `compileSdkMinor = 2`. Se usi una BOM Compose più vecchia,
  allinea `compileSdkMinor` di conseguenza.
- Gradle: il wrapper incluso (9.9.4) scarica la distribuzione; in alternativa
  Gradle 9.6+ (minimo richiesto da AGP 9.5).

Con Android Studio: apri la cartella `apps/android`, installa SDK Platform 37.2
e Build-Tools 36.0.0 dal SDK Manager, sincronizza e avvia la configurazione
`app`. Non è necessario creare `local.properties` a mano.

Da terminale (esporta `JAVA_HOME` e `ANDROID_HOME` se non sono già configurati):

```bash
cd apps/android
./gradlew testDebugUnitTest    # 36 test JVM
./gradlew assembleDebug        # APK di debug
./gradlew lintDebug            # lint Android
```

APK: `app/build/outputs/apk/debug/app-debug.apk`. Installazione su dispositivo
o emulatore con `adb install -r app/build/outputs/apk/debug/app-debug.apk`.
Non è stato possibile verificare l'esecuzione su un dispositivo/emulatore in
questo ambiente (vedi "Verifiche").

### Versioni (verificate il 2026-12-21)

| Componente | Versione | Verifica |
|---|---|---|
| Android Gradle Plugin | 9.5.3 | metadata Google Maven + release notes ufficiali AGP 9.5 |
| Gradle | 9.9.4 | wrapper; AGP 9.5 richiede ≥ 9.6.0 |
| Kotlin (KGP / plugin Compose) | 2.5.0 | metadata Maven Central; AGP 9.5 usa Kotlin integrato e accetta KGP ≥ 2.2.10 |
| Compose BOM | 2026.12.00 | metadata Google Maven; mappa UI 1.13.1 e Material3 1.5.0 |
| activity-compose | 1.13.1 | metadata Google Maven |
| lifecycle | 2.11.1 | metadata Google Maven |
| compileSdk / targetSdk / minSdk | 37.2 / 37 / 26 | build eseguita con Platform 37.2 e Build-Tools 36.0.0 |
| JDK | 17 (Temurin 17.0.21.1) | build eseguita con questo JDK |

AGP 9 ha il supporto Kotlin integrato: **non** viene applicato
`org.jetbrains.kotlin.android`; viene applicato solo il plugin Compose, che
allinea KGP alla versione dichiarata.

## Struttura

```text
apps/android/
├── settings.gradle.kts
├── build.gradle.kts
├── gradle.properties
├── gradle/libs.versions.toml
├── gradle/wrapper/…            # wrapper Gradle 9.9.4
├── gradlew / gradlew.bat
└── app/
    ├── build.gradle.kts
    ├── proguard-rules.pro
    └── src/
        ├── main/
        │   ├── AndroidManifest.xml
        │   ├── kotlin/com/myagent/android/
        │   │   ├── MainActivity.kt
        │   │   ├── onboarding/
        │   │   │   ├── OnboardingModels.kt       # stato, passi, errori, costanti
        │   │   │   ├── OnboardingValidation.kt   # URL, codice, nome dispositivo
        │   │   │   └── OnboardingViewModel.kt    # StateFlow, transizioni, factory
        │   │   └── ui/
        │   │       ├── theme/{Color,Type,Theme}.kt
        │   │       └── onboarding/OnboardingScreen.kt  # schermate + preview
        │   └── res/
        │       ├── values/{strings,colors,themes}.xml
        │       ├── drawable/ic_launcher_foreground.xml
        │       ├── mipmap-anydpi/ic_launcher*.xml
        │       └── xml/{backup_rules,data_extraction_rules}.xml
        └── test/kotlin/com/myagent/android/onboarding/
            ├── OnboardingValidationTest.kt
            └── OnboardingViewModelTest.kt
```

## Regole di validazione locali

- **URL**: `https://` per qualsiasi host remoto; `http://` accettato **solo**
  per `127.0.0.1`, `localhost` e `[::1]`, perché l'anteprima parte da
  `http://127.0.0.1:8765`. Rifiutati: scheme diversi, host mancante, credenziali
  nell'URL, query/frammento, porta fuori da 1–65535. Normalizzazione: scheme e
  host in minuscolo, niente slash finale, porta di default omessa. Il manifest
  non abilita il traffico in chiaro: quando arriverà il networking andrà
  aggiunta una `networkSecurityConfig` (HTTPS per il server; loopback solo dove
  previsto) e il permesso `INTERNET`.
- **Codice pairing**: 8 caratteri dall'alfabeto del backend
  `ABCDEFGHJKLMNPQRSTUVWXYZ23456789` (niente `0`, `O`, `1`, `I`), mostrati come
  `XXXX-XXXX`; il trattino è facoltativo. Allineato a
  `services/myagentd/myagentd/auth/service.py`.
- **Nome dispositivo**: non vuoto, massimo 64 caratteri (limite solo di questa
  anteprima; il contratto non fissa un limite).

## Design e token

Palette da [design system](../../docs/04-design-system.md) §3.1. In Material 3:
`primary` è il crema (`#f2eadf`, CTA piene con testo scuro), `secondary` è
l'accento lilla (`#c9b7d5`, focus e stato attivo), `tertiary` è il mint; ambra e
rosa sono usati per anteprima/avvisi ed errori con icona + etichetta. Contrasto
verificato per le coppie principali (testo su fondo ≈ 15,6:1; secondario su
superficie ≈ 10,2:1; lilla su fondo ≈ 10:1; mint/ambra su superficie ≈ 8,7:1).

La specifica [design Android](../../docs/design/android.md) §2.1 usa ancora una
palette viola (più fredda) diversa da quella del design system: lo scheletro
segue i token caldi del design system. La tabella va allineata quando si
aggiornerà quella specifica.

## Verifiche eseguite

Ambiente di build: JDK 17 Temurin, Android SDK con Platform 37.2 e
Build-Tools 36.0.0, Gradle wrapper 9.9.4. Comando:

```bash
./gradlew clean testDebugUnitTest assembleDebug lintDebug
```

Esito reale: `BUILD SUCCESSFUL`; 36 test JVM passati (0 falliti, 0 saltati);
`lintDebug` senza problemi; APK debug generato (≈ 13,3 MB). `aapt2 dump badging`
conferma `minSdkVersion 26`, `targetSdkVersion 37`, label `mYagent` e nessun
permesso `INTERNET`, `CAMERA` o `POST_NOTIFICATIONS` (l'unico permesso presente
è `com.myagent.android.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION`, aggiunto da
AndroidX). Anche `./gradlew assembleRelease` riesce e produce
`app/build/outputs/apk/release/app-release-unsigned.apk` (≈ 9,3 MB), **non
firmato**: non è installabile come build di release.

**Non verificato:** esecuzione su dispositivo/emulatore reale, aspetto visivo e
screenshot, TalkBack, font scale 200%, rotazione/landscape, comportamento su
API 26 reali, build release firmata, Android Studio. Le preview Compose sono
incluse per l'ispezione in Android Studio ma non sono state renderizzate qui.

## Prossimi passi (fuori da questa fetta)

1. Client HTTP (Ktor/OkHttp) con TLS, `GET /health` e gestione errori
   rete/TLS/versione distinti.
2. QR reale (CameraX + ZXing) e payload firmato dal backend; niente fotocamera
   finché il payload non esiste.
3. `complete` con `client_nonce` e `Idempotency-Key`, attesa conferma admin,
   `claim`; token solo in Keystore.
4. Navigazione post-onboarding (Home, Chat, Attività, Approvazioni) e
   notifiche.
