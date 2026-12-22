import { ApiProblemError } from "./problem";
import {
  ApiClient,
  type ListenerName,
  type StepUpTokenProvider,
} from "./client";
import type { components } from "./schema";

type Schemas = components["schemas"];

export type AuthTokens = Schemas["AuthTokens"];
export type DeviceRegistration = Schemas["DeviceRegistration"];
export type PairingStartRequest = Schemas["PairingStartRequest"];
export type PairingSession = Schemas["PairingSession"];
export type PairingCompleteRequest = Schemas["PairingCompleteRequest"];
export type PairingCompleteResult = Schemas["PairingCompleteResult"];
export type PairingClaimRequest = Schemas["PairingClaimRequest"];
export type AuthMe = Schemas["AuthMe"];
export type StepUpResult = Schemas["StepUpResult"];

/**
 * Input di `POST /auth/pairing/start`: nel contratto `require_confirmation`
 * ha default `true` ed è omissibile (il generatore lo rende obbligatorio per
 * via del `default`), quindi qui torna opzionale.
 */
export type PairingStartInput = Omit<PairingStartRequest, "require_confirmation"> & {
  require_confirmation?: boolean;
};

/** Token di sessione accettati dallo store (coppia completa o parziale). */
export interface SessionTokens {
  device_id?: string | null;
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  scopes?: string[];
  server_version?: string;
}

export interface TokenSnapshot {
  deviceId: string | null;
  accessToken: string | null;
  refreshToken: string | null;
  tokenType: string | null;
  expiresIn: number | null;
  scopes: readonly string[];
  serverVersion: string | null;
  authenticated: boolean;
}

/**
 * Store dei token **solo in memoria** (ADR-0022 §4): access e refresh non
 * vengono mai scritti in localStorage/sessionStorage/file né loggati. La
 * persistenza nel keyring OS e il refresh all'avvio sono di C4.
 */
export class TokenStore {
  private tokens: SessionTokens | null = null;
  private readonly listeners = new Set<(snapshot: TokenSnapshot) => void>();

  get accessToken(): string | null {
    return this.tokens?.access_token ?? null;
  }

  get refreshToken(): string | null {
    return this.tokens?.refresh_token ?? null;
  }

  get deviceId(): string | null {
    return this.tokens?.device_id ?? null;
  }

  get scopes(): readonly string[] {
    return this.tokens?.scopes ?? [];
  }

  get isAuthenticated(): boolean {
    return this.tokens !== null && this.tokens.access_token.length > 0;
  }

  /** Implementa `AccessTokenProvider` per `ApiClient`. */
  getAccessToken(): string | null {
    return this.accessToken;
  }

  getSnapshot(): TokenSnapshot {
    const tokens = this.tokens;
    return {
      deviceId: tokens?.device_id ?? null,
      accessToken: tokens?.access_token ?? null,
      refreshToken: tokens?.refresh_token ?? null,
      tokenType: tokens?.token_type ?? null,
      expiresIn: tokens?.expires_in ?? null,
      scopes: tokens?.scopes ?? [],
      serverVersion: tokens?.server_version ?? null,
      authenticated: this.isAuthenticated,
    };
  }

  set(tokens: SessionTokens): void {
    this.tokens = { ...tokens, ...(tokens.scopes !== undefined ? { scopes: [...tokens.scopes] } : {}) };
    this.emit();
  }

  clear(): void {
    if (this.tokens === null) {
      return;
    }
    this.tokens = null;
    this.emit();
  }

  subscribe(listener: (snapshot: TokenSnapshot) => void): () => void {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  }

  private emit(): void {
    const snapshot = this.getSnapshot();
    for (const listener of [...this.listeners]) {
      listener(snapshot);
    }
  }
}

export interface AuthRequestOptions {
  /** Chiave esplicita per ritentare in sicurezza la stessa POST. */
  idempotencyKey?: string;
  signal?: AbortSignal;
}

export interface AuthServiceOptions {
  client: ApiClient;
  tokenStore?: TokenStore;
  /** Provider del token monouso di step-up (guscio Tauri; iniettabile nei test). */
  stepUpTokenProvider?: StepUpTokenProvider;
}

function unauthenticatedError(detail: string): ApiProblemError {
  return new ApiProblemError({
    type: "about:blank",
    title: "Autenticazione richiesta",
    status: 401,
    detail,
    code: "unauthenticated",
    trace_id: "",
    errors: [],
  });
}

/**
 * Servizio di autenticazione del desktop: bootstrap, pairing, refresh
 * single-flight, logout, `/auth/me` e step-up admin.
 *
 * Alla costruzione collega il proprio `TokenStore` al client (Authorization)
 * e registra l'handler 401→refresh→retry; nessun token lascia la memoria.
 */
export class AuthService {
  readonly client: ApiClient;
  readonly tokens: TokenStore;

  private readonly stepUpTokenProvider: StepUpTokenProvider | null;
  private refreshInFlight: Promise<AuthTokens> | null = null;

  constructor(options: AuthServiceOptions) {
    this.client = options.client;
    this.tokens = options.tokenStore ?? new TokenStore();
    this.stepUpTokenProvider = options.stepUpTokenProvider ?? null;
    this.client.configureAuth({
      tokenProvider: this.tokens,
      refreshHandler: (rejectedAccessToken) => this.handleUnauthorized(rejectedAccessToken),
    });
    if (this.stepUpTokenProvider !== null) {
      this.client.setStepUpTokenProvider(this.stepUpTokenProvider);
    }
  }

  get isAuthenticated(): boolean {
    return this.tokens.isAuthenticated;
  }

  /**
   * Primo avvio: `POST /auth/bootstrap` sul listener admin. Il segreto è
   * monouso; la risposta contiene subito la sessione admin locale e viene
   * salvata in memoria. In produzione il guscio Tauri può chiamare questo
   * endpoint nativamente (ADR-0022 §2); il client lo supporta per test e
   * browser locali.
   */
  async bootstrap(
    secret: string,
    device?: DeviceRegistration,
    options: AuthRequestOptions = {},
  ): Promise<AuthTokens> {
    const body: { bootstrap_secret: string; device?: DeviceRegistration } = {
      bootstrap_secret: secret,
    };
    if (device !== undefined) {
      body.device = device;
    }
    const tokens = await this.client.admin.post<AuthTokens>("/auth/bootstrap", body, {
      auth: false,
      idempotencyKey: options.idempotencyKey,
      signal: options.signal,
    });
    this.tokens.set(tokens);
    return tokens;
  }

  /**
   * Avvia un pairing sul listener admin (serve una sessione admin già in
   * memoria). `Idempotency-Key` è obbligatoria per il backend: viene
   * auto-generata se non fornita e riusata sul retry dopo refresh.
   */
  async pairingStart(
    request: PairingStartInput,
    options: AuthRequestOptions = {},
  ): Promise<PairingSession> {
    const body: PairingStartRequest = {
      ...request,
      require_confirmation: request.require_confirmation ?? true,
    };
    return this.client.admin.post<PairingSession>("/auth/pairing/start", body, {
      auth: true,
      idempotencyKey: options.idempotencyKey,
      signal: options.signal,
    });
  }

  /**
   * Presenta il nuovo dispositivo sul listener operatore (senza token).
   * Con `require_confirmation=true` (default) restituisce
   * `pending_confirmation` e non emette credenziali; con `false` salva la
   * sessione direttamente se il server restituisce `paired`.
   */
  async pairingComplete(
    request: PairingCompleteRequest,
    options: AuthRequestOptions = {},
  ): Promise<PairingCompleteResult> {
    const result = await this.client.operator.post<PairingCompleteResult>(
      "/auth/pairing/complete",
      request,
      {
        auth: false,
        idempotencyKey: options.idempotencyKey,
        signal: options.signal,
      },
    );
    if (result.status === "paired") {
      const {
        device_id: deviceId,
        access_token: accessToken,
        refresh_token: refreshToken,
        token_type: tokenType,
        expires_in: expiresIn,
      } = result;
      if (
        typeof accessToken === "string" &&
        accessToken.length > 0 &&
        typeof refreshToken === "string" &&
        refreshToken.length > 0 &&
        typeof tokenType === "string" &&
        typeof expiresIn === "number"
      ) {
        this.tokens.set({
          device_id: deviceId ?? null,
          access_token: accessToken,
          refresh_token: refreshToken,
          token_type: tokenType,
          expires_in: expiresIn,
        });
      }
    }
    return result;
  }

  /** Conferma la richiesta di pairing sul listener admin (204). */
  async pairingConfirm(pairingId: string, options: AuthRequestOptions = {}): Promise<void> {
    await this.client.admin.post<void>(
      `/auth/pairings/${encodeURIComponent(pairingId)}/confirm`,
      undefined,
      {
        auth: true,
        idempotencyKey: options.idempotencyKey,
        signal: options.signal,
      },
    );
  }

  /** Ritira i token del nuovo dispositivo sul listener operatore (senza auth). */
  async pairingClaim(
    pairingId: string,
    request: PairingClaimRequest,
    options: AuthRequestOptions = {},
  ): Promise<AuthTokens> {
    const tokens = await this.client.operator.post<AuthTokens>(
      `/auth/pairings/${encodeURIComponent(pairingId)}/claim`,
      request,
      {
        auth: false,
        idempotencyKey: options.idempotencyKey,
        signal: options.signal,
      },
    );
    this.tokens.set(tokens);
    return tokens;
  }

  /**
   * Ruota la sessione (refresh monouso) sul listener operatore.
   * Single-flight: chiamate concorrenti condividono la stessa promise.
   * Un 401 (refresh invalido/riusato) azzera i token: sessione non autenticata.
   */
  refresh(): Promise<AuthTokens> {
    if (this.refreshInFlight !== null) {
      return this.refreshInFlight;
    }
    const run = this.performRefresh();
    this.refreshInFlight = run;
    void run.then(
      () => {
        if (this.refreshInFlight === run) {
          this.refreshInFlight = null;
        }
      },
      () => {
        if (this.refreshInFlight === run) {
          this.refreshInFlight = null;
        }
      },
    );
    return run;
  }

  /**
   * Revoca la sessione corrente (204) e azzera sempre i token in memoria.
   * Un 401 (sessione già revocata/scaduta) viene trattato come logout riuscito.
   */
  async logout(): Promise<void> {
    try {
      if (this.tokens.accessToken !== null) {
        await this.client.operator.post<void>("/auth/logout", undefined, { auth: true });
      }
    } catch (error) {
      if (!(error instanceof ApiProblemError && error.status === 401)) {
        throw error;
      }
    } finally {
      this.tokens.clear();
      this.refreshInFlight = null;
    }
  }

  /**
   * Identità della sessione (`GET /auth/me`). Default listener operatore;
   * `listener: "admin"` restituisce l'audience admin sul listener admin.
   */
  async me(listener: ListenerName = "operator"): Promise<AuthMe> {
    return listener === "admin"
      ? this.client.admin.get<AuthMe>("/auth/me", { auth: true })
      : this.client.operator.get<AuthMe>("/auth/me", { auth: true });
  }

  /**
   * Step-up admin locale (ADR-0022 §5): richiede il provider del token
   * monouso; senza provider solleva `StepUpUnavailableError` senza chiamare
   * la rete. Il token monouso non viene restituito al chiamante.
   */
  async stepUp(): Promise<StepUpResult> {
    // Se il provider è stato configurato solo sul client (o su nessuno dei due)
    // `client.stepUp` applica la stessa regola: assente → StepUpUnavailableError.
    return this.client.stepUp(this.stepUpTokenProvider ?? undefined);
  }

  private async performRefresh(): Promise<AuthTokens> {
    const refreshToken = this.tokens.refreshToken;
    if (refreshToken === null || refreshToken.length === 0) {
      this.tokens.clear();
      throw unauthenticatedError("Nessun refresh token disponibile: esegui di nuovo l'accesso.");
    }
    try {
      const tokens = await this.client.operator.post<AuthTokens>(
        "/auth/refresh",
        { refresh_token: refreshToken },
        { auth: false },
      );
      // Se nel frattempo la sessione è stata chiusa o sostituita (logout/nuovo
      // login), non resuscitare la vecchia famiglia di token.
      if (this.tokens.refreshToken === refreshToken) {
        this.tokens.set(tokens);
      }
      return tokens;
    } catch (error) {
      if (error instanceof ApiProblemError && error.status === 401) {
        this.tokens.clear();
      }
      throw error;
    }
  }

  private async handleUnauthorized(rejectedAccessToken: string | null): Promise<boolean> {
    const current = this.tokens.accessToken;
    // Un'altra richiesta ha già ruotato la sessione mentre questa era in volo:
    // basta ritentare con il token nuovo, senza un secondo refresh.
    if (rejectedAccessToken !== null && current !== null && current !== rejectedAccessToken) {
      return true;
    }
    if (this.tokens.refreshToken === null) {
      return false;
    }
    try {
      await this.refresh();
      return this.tokens.accessToken !== null;
    } catch {
      return false;
    }
  }
}
