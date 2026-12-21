# mYagent Android — onboarding con verifica di rete (Fase 8, N-01)

Scheletro **reale ma parziale** dell'app Android di mYagent: Kotlin + Jetpack
Compose, Material 3, tema scuro caldo. Contiene l'onboarding in 3 passi, un
layer di rete Ktor per health/pairing e un riepilogo che resta "Anteprima
locale" finché non arriva un token reale dal server.

> **Stato:** l'onboarding è collegato al backend **solo** per le chiamate di
> verifica e pairing, e solo su richiesta esplicita dell'utente ("Verifica
> connessione" al passo 3): `GET /api/v1/health`,
> `POST /api/v1/auth/pairing/complete`,
> `POST /api/v1/auth/pairings/{pairing_id}/claim`,
> `POST /api/v1/auth/pairings/{pairing_id}/cancel` (e `refresh` nel layer, non
> ancora usato dalla UI). "Continua" resta locale e non apre socket.
> `complete` senza conferma admin restituisce `pending_confirmation` e **nessun
> token**: la UI mostra "In attesa di conferma dall'admin". I token eventualmente
> ricevuti restano **solo in memoria** (niente Keystore, niente persistenza,
> niente refresh automatico, niente logout) e non compaiono mai nello stato UI
> né nei log. Il manifest dichiara solo `INTERNET` (niente `CAMERA` né
> `POST_NOTIFICATIONS`); il traffico in chiaro è consentito solo verso
> `127.0.0.1`, `localhost` e `::1`, HTTPS per il resto. Non esistono ancora QR,
> fotocamera, Home, Chat, Attività o Approvazioni.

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
     `https://…`; validazione locale condivisa con il layer API (`http://` solo
     per loopback).
  2. **Pairing** — nome dispositivo (default `Android · <modello>`), codice
     monouso e **ID sessione di pairing** (`pair_…`, dal QR del desktop;
     facoltativo in questa build: senza ID si può verificare solo `/health`).
     Nota esplicita che il QR/fotocamera arriveranno in una fase successiva.
  3. **Verifica** — riepilogo onesto di cosa è stato fatto davvero. "Continua"
     porta al riepilogo; i pulsanti **"Verifica connessione"**,
     **"Controlla conferma e richiedi token"** e **"Annulla pairing"** eseguono
     le chiamate reali tramite `MyagentApi` iniettabile.
- **Layer `api/`** (`com.myagent.android.api`):
  - `ServerUrlValidator` + `ApiConfig`: stessa validazione del ViewModel, base
    URL con prefisso `/api/v1`.
  - `MyagentApi` (interfaccia) e `HttpMyagentApi` (Ktor Client 3.6.3, engine
    OkHttp, JSON kotlinx.serialization). Le chiamate sono funzioni `suspend`
    che restituiscono `ApiResult<T>` (`Success` / `Failure(ApiError)`); nessuna
    eccezione di rete arriva al ViewModel.
  - DTO `@Serializable` allineati a OpenAPI: `HealthResponse`,
    `PairingCompleteRequestDto`/`PairingCompleteResultDto`,
    `PairingClaimRequestDto`, `PairingCancelRequestDto`, `RefreshRequestDto`,
    `AuthTokensDto`, `ProblemDetails`. `toString` redige token, codice e
    `client_nonce`.
  - `ApiError`: `Problem` (Problem Details RFC 9457 con `status`, `code`,
    `title`, `detail`, `action`, `trace_id`, `Retry-After`), `Network`
    (`OFFLINE`/`TIMEOUT`/`TLS`/`CLEARTEXT_BLOCKED`/`UNKNOWN`),
    `InvalidResponse`, `InvalidConfiguration`. Un corpo non Problem (es. proxy
    502 HTML) degrada a `Problem` con il solo stato HTTP.
  - Timeout: 5 s connessione, 15 s richiesta/socket. Nessun retry automatico:
    i retry sono espliciti e riusano la stessa `Idempotency-Key`.
  - Nessun logging installato, nessun header `Authorization` su questi
    endpoint pubblici, nessuna chiave provider.
- **Endpoint reali usati** (prefisso `/api/v1`, verificati su
  [`docs/api/contract.md`](../../docs/api/contract.md) §2–3,
  [`docs/api/openapi.yaml`](../../docs/api/openapi.yaml) e
  `services/myagentd/myagentd/api/routers/auth.py`):

  | Metodo e path | Quando | Auth / header | Body | Risposta |
  |---|---|---|---|---|
  | `GET /api/v1/health` | "Verifica connessione" | pubblico | — | `{status, version, api_version, uptime_s}` |
  | `POST /api/v1/auth/pairing/complete` | "Verifica connessione" (con ID sessione) | pubblico + `Idempotency-Key` obbligatoria | `{pairing_id, code, device:{name,platform,app_version}, client_nonce}` | `{status: "pending_confirmation" \| "paired", pairing_id, expires_at, …token solo se paired}` |
  | `POST /api/v1/auth/pairings/{pairing_id}/claim` | "Controlla conferma e richiedi token" | pubblico + `Idempotency-Key` obbligatoria | `{code, client_nonce}` | `AuthTokens` (access + refresh, `server_version`, `scopes`) |
  | `POST /api/v1/auth/pairings/{pairing_id}/cancel` | "Annulla pairing" | pubblico + `code`/`client_nonce` nel body; `Idempotency-Key` opzionale | `{code, client_nonce}` | `204` |
  | `POST /api/v1/auth/refresh` | nel layer, non ancora dalla UI | pubblico + `Idempotency-Key` opzionale | `{refresh_token}` | `AuthTokens` (rotazione monouso) |

  Nota di contratto: `complete` e `claim` richiedono `pairing_id` nel path/body
  e `Idempotency-Key`; il nome dispositivo viaggia in `complete`
  (`device.name`), non in `claim`. Per questo `MyagentApi.pairingClaim` prende
  `(pairingId, code, clientNonce, idempotencyKey)` e non `deviceName`.
- **Pairing**: `client_nonce` da 32 byte `SecureRandom` (256 bit, 64 hex),
  generato per attempt e riusato tra `complete` e `claim`; `Idempotency-Key`
  UUID stabili per attempt (una per `complete`, una per `claim`). Modificare
  codice, ID sessione o nome dispositivo invalida l'attempt e ne crea uno
  nuovo; le risposte di richieste superate vengono ignorate (cancellazione job
  + generation). `claim` senza conferma admin (`409 pairing_not_confirmed`)
  lascia lo stato in attesa; errori di rete/rate limit durante il controllo
  lasciano lo stato in attesa con l'errore visibile; `pairing_expired` o
  `conflict` portano a "non completato".
- **Riepilogo**:
  - con token reali → "Pairing completato", stato "Collegato · token solo in
    memoria", avviso che Keystore/persistenza/Home non esistono ancora;
  - senza token → resta **"Anteprima locale"**, con esito onesto: "Nessun
    pairing è stato completato" / "In attesa di conferma dall'admin" / "Pairing
    non completato" / "Pairing annullato: nessun token", e l'eventuale ultimo
    errore. "Ricomincia dall'inizio" azzera URL, codice, ID, attempt e token.
- `OnboardingViewModel` + `StateFlow<OnboardingUiState>`; stato immutabile,
  validatori puri in `onboarding/OnboardingValidation.kt` e
  `api/ServerUrlValidator.kt`. Lo stato UI non contiene token; la coppia
  ricevuta vive in un campo privato del ViewModel.
- Stringhe italiane in `res/values/strings.xml`; le schermate runtime non
  contengono testi utente hardcoded (le preview usano un nome dispositivo di
  esempio).
- Accessibilità di base: `contentDescription` sul pulsante Indietro (icona
  autonoma), icone decorative con `contentDescription = null` perché seguite da
  testo; target ≥ 48 dp (pulsante principale 52 dp, azioni secondarie 48 dp,
  `IconButton` 48 dp); testi ≥ 12 sp; errori e stati di verifica con
  `liveRegion`; titoli con semantics `heading`; barre del passo escluse da
  TalkBack; stato mai comunicato solo con il colore.
- **84 test JVM** (20 di validazione + 4 sull'ID sessione + 16 sul ViewModel
  anteprima + 20 sul ViewModel con API fake + 8 su `ApiConfig`/segreti + 16 su
  `HttpMyagentApi` con `MockEngine` Ktor), senza Robolectric né strumentazione;
  l'esecuzione via Gradle richiede comunque l'Android SDK per il modulo `app`.

## Cosa non c'è

| Area | Stato |
|---|---|
| Networking | **Parziale.** Client Ktor/OkHttp e i 5 endpoint in tabella. Niente SSE `/events`, niente `/auth/me`, `/status`, `/openapi.json`, niente endpoint autenticati (Chat/Run/Approvazioni). Nessun polling automatico della conferma admin. |
| Pairing reale | `complete` + `claim` + `cancel` reali via interfaccia iniettabile, ma con codice e `pairing_id` incollati a mano. QR/fotocamera e verifica del fingerprint TLS **assenti**; la conferma admin si fa dal desktop. |
| Token | Solo in memoria (campi privati del ViewModel). **Niente Keystore, DataStore, Room o SharedPreferences**, nessuna cifratura, nessun refresh schedulato/single-flight, nessun logout, nessun wipe su `401`. |
| Notifiche push/locali | **Assenti.** Nessun permesso `POST_NOTIFICATIONS`, nessun canale. |
| Cache, Home, Chat, Attività, Approvazioni, Impostazioni, deep link | **Assenti.** Dopo il pairing non c'è navigazione: solo il riepilogo. |
| Font Newsreader / Inter / JetBrains Mono | **Non inclusi**; si usano serif, sans e monospace di sistema. |
| Firma release e minificazione | **Assenti.** La build release non è firmata né minificata. |
| Test strumentati / UI / TalkBack | **Assenti.** Solo test JVM; nessuna esecuzione su dispositivo/emulatore verificata qui. |

### Onestà del flusso

- **Continua** esegue solo validazioni locali. Non crea sessioni, non invia il
  codice, non apre socket. La rete parte **solo** dai pulsanti della schermata
  di verifica.
- **Verifica connessione** chiama `GET /health`. Se c'è un ID sessione invia
  anche `complete` con nome dispositivo, piattaforma `android`, versione app
  (`BuildConfig.VERSION_NAME`) e `client_nonce`. Non chiama mai `claim`
  automaticamente: senza conferma admin mostra "In attesa di conferma
  dall'admin" con la scadenza restituita dal server.
- **Controlla conferma e richiedi token** chiama `claim` solo su richiesta. Se
  l'admin non ha confermato, `409 pairing_not_confirmed` lascia lo stato in
  attesa e nessun token. **Annulla pairing** chiama `cancel` con codice e nonce
  e mostra "nessun token emesso".
- La schermata di verifica distingue per ogni voce: locale / non eseguito / in
  corso / OK / fallito / in attesa di conferma admin / annullato. Le righe
  "server" e "codice" sono sempre marcate come validazione locale; la riga
  codice dice esplicitamente se l'invio al server è avvenuto.
- Il riepilogo non mostra mai il codice né i token. Resta "Anteprima locale"
  finché non arriva una coppia di token reale; anche in caso di successo
  dichiara che i token sono solo in memoria e che Home/Chat non esistono.
- Errori mostrati all'utente: offline, timeout, TLS, cleartext bloccato,
  risposta non valida, `pairing_expired`, `pairing_rate_limited`/`rate_limited`
  (con `Retry-After` quando presente), `idempotency_conflict`, `unauthenticated`,
  `forbidden`, `validation_error`, e per gli altri Problem il `detail`/`title`
  del server (o "Errore del server (HTTP n)"). Nessun crash e nessun dettaglio
  tecnico sensibile in UI; `trace_id` è parsato in `ApiError.Problem` ma non
  ancora mostrato/copiabile.

## Requisiti e come compilare

- JDK 17 o superiore **con `javac`** (un JRE non basta).
- Android SDK con **Platform 37.2** (API 37 minor 2) e **Build-Tools 36.0.0**.
  Compose 1.13.x richiede `compileSdk` ≥ 37.1: il progetto usa
  `compileSdk = 37` + `compileSdkMinor = 2`. Se usi una BOM Compose più vecchia,
  allinea `compileSdkMinor` di conseguenza.
- Gradle: il wrapper incluso (9.9.4) scarica la distribuzione; in alternativa
  Gradle 9.6+ (minimo richiesto da AGP 9.5).
- Rete verso Maven Central/Google Maven al primo build per Ktor 3.6.3 e
  kotlinx.serialization 1.11.0 (dipendenza transitiva OkHttp 5.5.1). Non serve
  un backend vivo per compilare o testare.

Con Android Studio: apri la cartella `apps/android`, installa SDK Platform 37.2
e Build-Tools 36.0.0 dal SDK Manager, sincronizza e avvia la configurazione
`app`. Non è necessario creare `local.properties` a mano.

Da terminale (esporta `JAVA_HOME` e `ANDROID_HOME` se non sono già configurati):

```bash
cd apps/android
./gradlew testDebugUnitTest    # 84 test JVM
./gradlew assembleDebug        # APK di debug
./gradlew lintDebug            # lint Android
```

APK: `app/build/outputs/apk/debug/app-debug.apk`. Installazione su dispositivo
o emulatore con `adb install -r app/build/outputs/apk/debug/app-debug.apk`.
Per provare `http://127.0.0.1:8765` da un emulatore Android, il loopback
dell'emulatore è il dispositivo stesso: usa `adb reverse tcp:8765 tcp:8765`
oppure un URL `https://…` tailnet. `10.0.2.2` in http **non** è ammesso (non è
loopback per il validator e non è nella network security config).
Non è stato possibile verificare l'esecuzione su un dispositivo/emulatore in
questo ambiente (vedi "Verifiche").

### Versioni (verificate il 2026-12-21)

| Componente | Versione | Verifica |
|---|---|---|
| Android Gradle Plugin | 9.5.3 | metadata Google Maven + release notes ufficiali AGP 9.5 |
| Gradle | 9.9.4 | wrapper; AGP 9.5 richiede ≥ 9.6.0 |
| Kotlin (KGP / plugin Compose / serialization) | 2.5.0 | metadata Maven Central; AGP 9.5 usa Kotlin integrato e accetta KGP ≥ 2.2.10 |
| Compose BOM | 2026.12.00 | metadata Google Maven; mappa UI 1.13.1 e Material3 1.5.0 |
| activity-compose | 1.13.1 | metadata Google Maven |
| lifecycle | 2.11.1 | metadata Google Maven |
| Ktor Client (`core`, `okhttp`, `mock`) | 3.6.3 | metadata Maven Central (ultima stabile); compilata con Kotlin 2.3.21, compatibile con KGP 2.5.0; `ktor-client-okhttp` richiede OkHttp 5.5.1 |
| kotlinx.serialization-json | 1.11.0 | allineata alla versione dichiarata da Ktor 3.6.3; su Maven Central è disponibile anche 1.13.0 (lint segnala il newer version come warning, non usata per restare sulla versione testata da Ktor) |
| kotlinx-coroutines-test | 1.11.0 | allineata a coroutines-core di Ktor; solo test |
| compileSdk / targetSdk / minSdk | 37.2 / 37 / 26 | build eseguita con Platform 37.2 e Build-Tools 36.0.0 |
| JDK | 17 (Temurin 17.0.21.1) | build eseguita con questo JDK |

AGP 9 ha il supporto Kotlin integrato: **non** viene applicato
`org.jetbrains.kotlin.android`; vengono applicati il plugin Compose e
`org.jetbrains.kotlin.plugin.serialization`, che allineano KGP alla versione
dichiarata.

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
        │   ├── AndroidManifest.xml              # INTERNET + networkSecurityConfig
        │   ├── kotlin/com/myagent/android/
        │   │   ├── MainActivity.kt              # passa BuildConfig.VERSION_NAME
        │   │   ├── api/
        │   │   │   ├── ServerUrlValidator.kt    # URL valido + ApiConfig (/api/v1)
        │   │   │   ├── ApiModels.kt             # ApiResult, ApiError, DTO @Serializable
        │   │   │   ├── MyagentApi.kt            # interfaccia suspend + KDoc endpoint
        │   │   │   ├── HttpMyagentApi.kt        # Ktor/OkHttp, Problem Details, timeout
        │   │   │   └── PairingSecrets.kt        # client_nonce, Idempotency-Key
        │   │   ├── onboarding/
        │   │   │   ├── OnboardingModels.kt       # stato, passi, errori, Health/PairingState
        │   │   │   ├── OnboardingValidation.kt   # codice, nome dispositivo, ID sessione
        │   │   │   └── OnboardingViewModel.kt    # StateFlow, verifica, claim, cancel, token privati
        │   │   └── ui/
        │   │       ├── theme/{Color,Type,Theme}.kt
        │   │       └── onboarding/OnboardingScreen.kt  # schermate, azioni, preview
        │   └── res/
        │       ├── values/{strings,colors,themes}.xml
        │       ├── xml/{backup_rules,data_extraction_rules,network_security_config}.xml
        │       ├── drawable/ic_launcher_foreground.xml
        │       └── mipmap-anydpi/ic_launcher*.xml
        └── test/kotlin/com/myagent/android/
            ├── api/
            │   ├── ApiConfigTest.kt
            │   └── HttpMyagentApiTest.kt        # MockEngine Ktor, nessuna rete
            └── onboarding/
                ├── OnboardingValidationTest.kt
                ├── OnboardingViewModelTest.kt
                ├── OnboardingViewModelApiTest.kt # MyagentApi fake + MainDispatcherRule
                └── MainDispatcherRule.kt
```

## Rete e sicurezza

- **Permessi:** solo `android.permission.INTERNET` (più il permesso generato da
  AndroidX `DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION`). Niente `CAMERA`,
  `POST_NOTIFICATIONS`, storage, contatti o posizione.
- **Network security config** (`res/xml/network_security_config.xml`):
  `base-config cleartextTrafficPermitted="false"` con anchor di sistema;
  `domain-config cleartextTrafficPermitted="true"` solo per `127.0.0.1`,
  `localhost` e `::1` (`includeSubdomains="false"`). Nessun cleartext globale,
  nessun TrustManager custom, nessun bypass debug. Gli URL `http://` remoti
  sono già rifiutati dal validator prima di costruire il client.
- **Base URL:** `ApiConfig.apiBaseUrl` riusa `ServerUrlValidator` (stessa
  validazione del ViewModel) e aggiunge `/api/v1`; `HttpMyagentApi.create`
  rifiuta un URL non valido.
- **Segreti:** nessuna provider key; `code`, `client_nonce`, `Idempotency-Key`
  e token non vengono loggati. I DTO con segreti redigono `toString`. I token
  non entrano in `OnboardingUiState` e non vengono salvati su disco.
- **Timeout:** connessione 5 s, richiesta/socket 15 s. Retry espliciti con la
  stessa `Idempotency-Key` (importante per `complete`/`claim`, che consumano il
  codice).
- **Limite noto:** la verifica del fingerprint TLS del QR e il pinning non
  esistono; la fiducia è quella di sistema. In questa build l'URL e l'ID
  sessione si incollano a mano.

## Regole di validazione locali

- **URL** (`api/ServerUrlValidator.kt`, riusato da `ApiConfig`): `https://` per
  qualsiasi host remoto; `http://` accettato **solo** per `127.0.0.1`,
  `localhost` e `[::1]`, perché lo sviluppo locale parte da
  `http://127.0.0.1:8765`. Rifiutati: scheme diversi, host mancante, credenziali
  nell'URL, query/frammento, porta fuori da 1–65535. Normalizzazione: scheme e
  host in minuscolo, niente slash finale, porta di default omessa.
- **Codice pairing**: 8 caratteri dall'alfabeto del backend
  `ABCDEFGHJKLMNPQRSTUVWXYZ23456789` (niente `0`, `O`, `1`, `I`), mostrati come
  `XXXX-XXXX`; il trattino è facoltativo. Allineato a
  `services/myagentd/myagentd/auth/service.py`; nel body HTTP viaggia senza
  trattino.
- **ID sessione di pairing**: facoltativo; se presente, al massimo 80 caratteri
  (limite del path param backend) e solo `[A-Za-z0-9_.:-]`, per non iniettare
  path/query. `pair_…` è il valore reale generato da `new_id("pair")` nel
  backend.
- **Nome dispositivo**: non vuoto, massimo 64 caratteri (limite di questa
  anteprima; il contratto OpenAPI ammette fino a 100, il backend tronca a 100).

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

Ambiente di build: JDK 17 Temurin (`/tmp/tools/jdk-17.0.21.1+2`), Android SDK
con Platform 37.2 e Build-Tools 36.0.0 (`/tmp/android-sdk`), Gradle wrapper
9.9.4. Comando:

```bash
JAVA_HOME=/tmp/tools/jdk-17.0.21.1+2 ANDROID_HOME=/tmp/android-sdk \
  ./gradlew testDebugUnitTest assembleDebug lintDebug
```

Esito reale (2026-12-21): `BUILD SUCCESSFUL`; **84 test JVM passati**
(0 falliti, 0 errori, 0 saltati):
`OnboardingValidationTest` 24, `OnboardingViewModelTest` 16,
`OnboardingViewModelApiTest` 20, `ApiConfigTest` 8,
`HttpMyagentApiTest` 16. `lintDebug`: **0 errori, 1 warning**
(`NewerVersionAvailable` per kotlinx-serialization-json 1.11.0 vs 1.13.0,
scelta consapevole per restare sulla versione dichiarata da Ktor 3.6.3).
APK debug generato (16.017.735 byte, ≈ 15,3 MiB).

`aapt2 dump badging` conferma `minSdkVersion 26`, `targetSdkVersion 37`, label
`mYagent` e permessi `android.permission.INTERNET` +
`com.myagent.android.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION` (nessun
`CAMERA`/`POST_NOTIFICATIONS`). `aapt2 dump xmltree` sull'APK conferma
`android:networkSecurityConfig` e, dentro la config, `cleartextTrafficPermitted
= false` di base con `domain-config cleartextTrafficPermitted = true` limitata a
`127.0.0.1`, `localhost`, `::1`.

**Non verificato / limiti di questa verifica:**

- Nessun backend vivo: health/complete/claim/cancel/refresh sono testati con
  `MockEngine` Ktor e un `MyagentApi` fake. Il flusso completo con
  `myagentd` reale (avvio pairing, conferma admin dal desktop, claim) non è
  stato eseguito end-to-end.
- Esecuzione su dispositivo/emulatore reale, aspetto visivo e screenshot,
  TalkBack, font scale 200%, rotazione/landscape, comportamento su API 26 reali,
  Android Studio: non verificati. In particolare non è stato possibile
  osservare a runtime il blocco cleartext di Android per `localhost`/`::1`; è
  verificata solo la configurazione compilata nell'APK.
- Build release firmata, minificazione, `assembleRelease` con le nuove
  dipendenze: non rieseguite in questa fetta.

## Prossimi passi (fuori da questa fetta)

1. QR reale (CameraX + ZXing) con payload firmato dal backend e verifica del
   fingerprint TLS prima di inviare il codice; l'ID sessione arriverebbe dal QR
   invece di essere incollato a mano.
2. Polling controllato di `claim` (backoff + rispetto di `Retry-After`), oppure
   evento push, per l'attesa della conferma admin.
3. Keystore per refresh token (access token solo in memoria), persistenza
   atomica, refresh single-flight con rotazione, logout e wipe su `401`.
4. `GET /auth/me` e `GET /status` per la diagnostica; verifica compatibilità
   `api_version`; SSE `/events` e client autenticato.
5. Navigazione post-onboarding (Home, Chat, Attività, Approvazioni) e
   notifiche.
