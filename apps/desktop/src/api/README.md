# Client API desktop (`apps/desktop/src/api`)

Layer API del desktop (B1): tipi generati dal contratto OpenAPI, trasporto HTTP
verso i due listener, autenticazione in memoria, stato di connessione reale.
Nessun DOM/storage: funziona in browser, jsdom e test Node con `fetch` mockato.

Riferimenti: [`docs/api/contract.md`](../../../../docs/api/contract.md),
[`docs/adr/0022-desktop-local-auth.md`](../../../../docs/adr/0022-desktop-local-auth.md),
[`docs/planning/04-ui.md`](../../../../docs/planning/04-ui.md) §5 righe 2–3.

## File

| File | Contenuto |
|---|---|
| `schema.d.ts` | Tipi TypeScript **generati** da `docs/api/openapi.yaml` (non modificare a mano). |
| `problem.ts` | `ApiProblemError` e parsing RFC 9457 (`application/problem+json`, fallback JSON/testo). |
| `client.ts` | `ApiClient` / `createApiClient`: due listener, JSON, 204, timeout/abort, `Idempotency-Key`, 401→refresh→retry, step-up. |
| `auth.ts` | `TokenStore` in memoria e `AuthService`: bootstrap, pairing, refresh single-flight, logout, `me`, step-up. |
| `connection.ts` | `ConnectionMonitor`: `disconnected | connecting | connected | reconnecting | error` da `/health` + `/status`. |
| `stack.ts` | `createDesktopApi()`: composizione pronta per la UI. |
| `index.ts` | Barrel export. |
| `*.test.ts` | Test unitari con `fetch` mockato (`vi.fn`); Vedi `pnpm test`. |

## Generazione e drift

`apps/desktop/scripts/api-check.mjs` (Node puro, nessuna shell) rigenera lo
schema in memoria e confronta `src/api/schema.d.ts` con il risultato:

```bash
pnpm api:generate   # riscrive apps/desktop/src/api/schema.d.ts
pnpm api:check      # exit 1 se schema.d.ts diverge da docs/api/openapi.yaml
```

La CI esegue `pnpm api:check` nel job frontend. Il repository usa TypeScript 7
(compilatore nativo, senza API compiler JS) mentre `openapi-typescript` 7.x
richiede l'API `typescript` 5.x: TypeScript 5 è installato come alias
`typescript5` in `devDependencies` e lo script redirige solo l'import
`"typescript"` di `openapi-typescript`. `tsc`/typecheck restano su TS 7.

## Base URL e listener

| Listener | Default | Uso |
|---|---|---|
| operatore | `http://127.0.0.1:8765/api/v1` | Chat, run, approvazioni, `/health`, `/status`, `/auth/me`, refresh/logout, pairing `complete`/`claim`. |
| admin | `http://127.0.0.1:8766/api/v1` | Solo loopback: bootstrap, pairing `start`/`confirm`, step-up, provider/chiavi/quota, dispositivi, ecc. |

Entrambi sono sovrascrivibili (`operatorBaseUrl`, `adminBaseUrl`); l'admin non
va mai esposto in rete/tailnet. Le route admin sul listener operatore
rispondono `404`.

```ts
const api = createDesktopApi({
  operatorBaseUrl: "http://127.0.0.1:8765/api/v1",
  adminBaseUrl: "http://127.0.0.1:8766/api/v1",
});

// listener operatore (default) o admin tramite client.request(..., { listener: "admin" })
const health = await api.client.operator.get<ConnectionHealth>("/health");
const devices = await api.client.admin.get("/devices");
```

## Token policy (ADR-0022 §4)

- Access e refresh token vivono **solo in memoria** in `TokenStore`; mai
  `localStorage`/`sessionStorage`, file in chiaro, cookie o log.
  `AuthService` collega lo store al client (`Authorization: Bearer …`) e
  azzera i token su logout, refresh riusato/invalido (401) e sessione chiusa.
- All'avvio di B1/POC la sessione non viene ripristinata (nessun token
  persistito): dopo un riavvio si riparte da "Non collegato". La persistenza
  nel keyring OS e il refresh automatico all'avvio sono **deferiti a C4**.
- `bootstrap` e `step-up` sono esposti dal client per test e ambienti locali;
  in produzione il guscio Tauri (C4) legge i file nativi `bootstrap.json` /
  `admin-token.json` (0600) e chiama lui stesso gli endpoint admin: segreto e
  token monouso non devono entrare nella WebView né nei log (ADR-0022 §2/§5).
  Il client TS accetta un `stepUpTokenProvider` iniettabile e in un browser
  senza guscio `stepUp()` solleva `StepUpUnavailableError` senza chiamare la rete.

## API surface

Da `./api` (`index.ts`):

- **Trasporto** — `createApiClient(options)`, `ApiClient`:
  - `client.operator.get/post/put/patch/delete`, `client.admin.*`
    (oppure `client.request<T>(method, path, { listener, body, headers, query,
    idempotencyKey, signal, timeoutMs, auth })`);
  - `getBaseUrl(listener)`, `hasAccessToken()`, `configureAuth(binding)`,
    `setStepUpTokenProvider(provider)`, `stepUp(providerOverride?)`;
  - default: `DEFAULT_OPERATOR_BASE_URL`, `DEFAULT_ADMIN_BASE_URL`,
    `DEFAULT_TIMEOUT_MS` (30s).
  - `Idempotency-Key`: generata automaticamente su ogni `POST` (UUID v4, con
    fallback senza WebCrypto) se non fornita via `idempotencyKey` o header; la
    stessa chiave viene riusata sul retry dopo refresh. GET/PATCH/PUT/DELETE
    non la ricevono automaticamente.
  - `204`/body vuoto → `undefined`; body JSON non valido su 2xx →
    `ApiInvalidResponseError`.
  - 401 (con `auth !== false`): chiama una sola volta `refreshHandler`, poi
    ritenta **una** volta con lo stesso body e la stessa chiave di idempotenza.
  - Errori: `ApiProblemError` (HTTP non-2xx), `ApiNetworkError` (rete),
    `ApiTimeoutError` (timeout, default 30s), `ApiAbortError` (AbortSignal del
    chiamante), `ApiInvalidResponseError`, `StepUpUnavailableError`.
- **Problem** — `ApiProblemError` con `status`, `code`, `title`, `detail`,
  `action?`, `traceId`, `errors`, `problem` (corpo RFC 9457; `instance`,
  `type`, `cause`, `technical_detail`, `conflicting_files`); `message` = `detail`.
  `isApiProblemError(error)`, `readProblemError(response)`, `parseProblemError(source)`.
  Un `code` sconosciuto viene preservato come stringa; per risposte non JSON si
  ricade su status/title, `detail` testuale (troncato) e `X-Request-Id` come traccia.
- **Auth** — `TokenStore`, `AuthService`:
  - `bootstrap(secret, device?, { idempotencyKey?, signal? })` → `POST /auth/bootstrap` sul listener admin (senza auth), salva i token; risposta `AuthTokens`.
  - `pairingStart({ ttl_seconds, label?, require_confirmation? }, options?)` → `POST /auth/pairing/start` sul listener admin (serve sessione admin; `Idempotency-Key` auto o esplicita; `require_confirmation` default `true`).
  - `pairingComplete(request, options?)` → `POST /auth/pairing/complete` sul listener operatore (senza auth, `Idempotency-Key`); con `status: "pending_confirmation"` non emette token; con `require_confirmation=false` e `status: "paired"` salva la sessione.
  - `pairingConfirm(pairingId, options?)` → `POST /auth/pairings/{id}/confirm` sul listener admin (sessione admin, 204).
  - `pairingClaim(pairingId, { code, client_nonce }, options?)` → `POST /auth/pairings/{id}/claim` sul listener operatore (senza auth, `Idempotency-Key`), salva i token.
  - `refresh()` → `POST /auth/refresh` sul listener operatore (single-flight, rotazione); un 401 (refresh riuso/invalido) azzera i token e la sessione risulta non autenticata.
  - `logout()` → `POST /auth/logout` sul listener operatore (204) e azzera sempre i token; un 401 (sessione già revocata) è trattato come logout riuscito.
  - `me(listener = "operator")` → `GET /auth/me`; `auth.tokens` è lo `TokenStore` con `accessToken`, `refreshToken`, `deviceId`, `scopes`, `isAuthenticated`, `getSnapshot()`, `subscribe()`.
  - `stepUp()` → `POST /auth/step-up` sul listener admin con il token del provider; senza provider/token → `StepUpUnavailableError`; restituisce solo `StepUpResult`.
- **Connessione** — `createConnectionMonitor({ client, timeoutMs? })`,
  `ConnectionMonitor`: `state`/`getState()`, `subscribe(listener)`, `check()`,
  `markDisconnected()`. Etichette: `disconnected` "Non collegato", `connecting`
  "Collegamento…", `connected` "Collegato", `reconnecting` "Riconnessione…",
  `error` "Errore di connessione" (`CONNECTION_LABELS`/`connectionLabel`).
  `check()` chiama `GET /health` (senza auth) poi `GET /status` (con auth) sul
  listener operatore e non lancia mai: `/health`+`/status` ok → `connected`;
  `/status` 401 → `disconnected` (health conservato, nessuna sessione);
  altro errore → `error` con `ApiProblemError`/`ApiNetworkError`. Da
  `connected`/`reconnecting` passa da `reconnecting` durante il check.
- **Composizione** — `createDesktopApi(options)` → `{ client, tokens, auth, connection }`.

## Come collegare la UI

```ts
import {
  ApiProblemError,
  StepUpUnavailableError,
  createDesktopApi,
  isApiProblemError,
} from "./api";

const api = createDesktopApi({
  // In C4: provider del comando nativo Tauri che legge admin-token.json (0600).
  // stepUpTokenProvider: { getStepUpToken: () => invoke<string | null>("read_admin_token") },
});

// 1) Stato di connessione reale (mai simulato): /health poi /status.
const unsubscribe = api.connection.subscribe((snapshot) => {
  // snapshot.status / snapshot.label / snapshot.health / snapshot.server / snapshot.error
});
await api.connection.check();

// 2) Sessione: bootstrap (primo avvio) oppure pairing sul dispositivo nuovo.
const tokens = await api.auth.bootstrap(secret, {
  name: "desktop-locale",
  platform: "linux",
  app_version: "0.1.0",
});

// 3) Richieste operator (default) e admin.
const me = await api.auth.me();
const devices = await api.client.admin.get<{ items: unknown[] }>("/devices");

// 4) Azione admin dopo 403 "sessione non recente": step-up locale e retry.
try {
  await api.client.admin.post("/providers", { name: "esempio" });
} catch (error) {
  if (isApiProblemError(error) && error.status === 403) {
    try {
      await api.auth.stepUp();
      // rieseguire l'azione (o mostrare l'action consigliata)
    } catch (stepUpError) {
      if (stepUpError instanceof StepUpUnavailableError) {
        // Browser senza guscio: indicare "amministra dall'app desktop locale o dalla CLI".
      }
    }
  }
}

// 5) Logout: revoca la sessione e riporta la UI a "Non collegato".
await api.auth.logout();
api.connection.markDisconnected();
unsubscribe();
```

Errori e messaggi per l'utente: usare `error.detail` (già redatto dal server)
e `error.action` se presente; `error.traceId` per la diagnostica. Un problema
di rete/timeout non è un problema del server: mostrare stato offline/riprova.

## Test

I test (`problem.test.ts`, `client.test.ts`, `auth.test.ts`,
`connection.test.ts`) usano un `fetch` finto e coprono: 2xx/204, Problem
4xx/5xx con `trace_id`/`code`/`action`, fallback JSON/testo, 401→refresh→retry
una volta, refresh concorrenti single-flight, riuso refresh→token azzerati,
403 step-up assente vs provider, 409 `idempotency_conflict`/429, errori di
rete/timeout/abort, `Idempotency-Key` solo su POST, base URL operatore/admin,
sequenza bootstrap/pairing su listener corretti, transizioni di connessione.

## Deferito a C4 (non in B1)

- Persistenza del refresh token nel keyring OS (es. Secret Service) e refresh
  automatico all'avvio; oggi i token muoiono col riavvio della WebView.
- Comando nativo Tauri `step_up` (lettura `$XDG_RUNTIME_DIR/myagentd/admin-token.json`
  con permessi 0600 e chiamata a `POST /auth/step-up`) e wiring del
  `stepUpTokenProvider` al comando; in B1 il provider è solo iniettabile.
- Bootstrap nativo nel guscio Tauri (lettura `bootstrap.json` e chiamata admin
  senza segreto nella WebView); `AuthService.bootstrap` resta per test/ambienti
  locali e non va usato per mettere segreti in storage/log.
- Polling/backoff automatico del `ConnectionMonitor` (la UI chiama `check()` al
  mount e dopo azioni rilevanti) e pannello diagnostico con `/status` completo.
- Metodi dedicati per `GET /auth/pairings` e `POST /auth/pairings/{id}/cancel`
  (non richiesti da B1): si possono già chiamare con
  `api.client.admin.get`/`post`, con tipi generati `PairingRequestPage`/`PairingCancelRequest`.
- Streaming SSE/eventi (riga 5 del piano UI), provider/chiavi reali (riga 6) e
  integrazione nelle schermate: fuori dallo scope di B1.
