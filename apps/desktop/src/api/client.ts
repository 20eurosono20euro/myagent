import { parseProblemError } from "./problem";
import type { components } from "./schema";

type Schemas = components["schemas"];
type StepUpResultBody = Schemas["StepUpResult"];

/** Base URL di default del listener operatore (ADR-0022). */
export const DEFAULT_OPERATOR_BASE_URL = "http://127.0.0.1:8765/api/v1";
/** Base URL di default del listener admin, solo loopback (ADR-0022/ADR-0012). */
export const DEFAULT_ADMIN_BASE_URL = "http://127.0.0.1:8766/api/v1";
/** Timeout delle richieste normali (contratto §1: 30s). */
export const DEFAULT_TIMEOUT_MS = 30_000;

/** Implementazione iniettabile di `fetch` (nei test si passa `vi.fn()`). */
export type FetchLike = (input: string, init?: RequestInit) => Promise<Response>;

export type ListenerName = "operator" | "admin";
export type HttpMethod = "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
export type QueryValue = string | number | boolean | null | undefined;

/** Errore di rete: il server non è raggiungibile o la connessione è caduta. */
export class ApiNetworkError extends Error {
  constructor(message: string, options?: { cause?: unknown }) {
    super(message, options?.cause !== undefined ? { cause: options.cause } : undefined);
    this.name = "ApiNetworkError";
    Object.setPrototypeOf(this, new.target.prototype);
  }
}

/** Timeout della richiesta (default 30s, sovrascrivibile per chiamata). */
export class ApiTimeoutError extends ApiNetworkError {
  readonly timeoutMs: number;

  constructor(timeoutMs: number) {
    super(`La richiesta ha superato il timeout di ${timeoutMs} ms.`);
    this.name = "ApiTimeoutError";
    this.timeoutMs = timeoutMs;
    Object.setPrototypeOf(this, new.target.prototype);
  }
}

/** Richiesta annullata dal chiamante tramite `AbortSignal`. */
export class ApiAbortError extends Error {
  constructor(message = "Richiesta annullata.") {
    super(message);
    this.name = "ApiAbortError";
    Object.setPrototypeOf(this, new.target.prototype);
  }
}

/** Risposta 2xx con un corpo che non è JSON valido (contratto violato). */
export class ApiInvalidResponseError extends Error {
  readonly status: number;

  constructor(status: number, detail: string) {
    super(`Risposta ${status} non valida: ${detail}`);
    this.name = "ApiInvalidResponseError";
    this.status = status;
    Object.setPrototypeOf(this, new.target.prototype);
  }
}

/**
 * Step-up non disponibile: manca il provider nativo (guscio Tauri) o il
 * provider non riesce a leggere il token monouso locale. In un browser normale
 * l'azione admin va ripetuta dall'app desktop locale o dalla CLI.
 */
export class StepUpUnavailableError extends Error {
  readonly code = "step_up_unavailable" as const;

  constructor(
    message = "Step-up non disponibile: serve il guscio desktop locale (Tauri) o la CLI `myagentd admin-token`.",
  ) {
    super(message);
    this.name = "StepUpUnavailableError";
    Object.setPrototypeOf(this, new.target.prototype);
  }
}

/** Sorgente del token Bearer; `TokenStore` la implementa. */
export interface AccessTokenProvider {
  getAccessToken(): string | null;
}

/**
 * Handler del 401: rinnova la sessione (single-flight) e restituisce `true`
 * se esiste un nuovo access token con cui ritentare la richiesta una volta.
 */
export type UnauthorizedRefreshHandler = (rejectedAccessToken: string | null) => Promise<boolean>;

/**
 * Provider del token di ri-autenticazione monouso (ADR-0022 §5): in produzione
 * è il comando nativo del guscio Tauri; nei test è iniettabile. `null` indica
 * che il token non è disponibile (capacità assente).
 */
export interface StepUpTokenProvider {
  getStepUpToken(): Promise<string | null> | string | null;
}

/** Legame auth iniettato nel client: provider del token e rinnovo su 401. */
export interface AuthBinding {
  tokenProvider?: AccessTokenProvider;
  refreshHandler?: UnauthorizedRefreshHandler;
}

export interface ApiClientOptions {
  operatorBaseUrl?: string;
  adminBaseUrl?: string;
  fetch?: FetchLike;
  timeoutMs?: number;
  tokenProvider?: AccessTokenProvider;
  refreshHandler?: UnauthorizedRefreshHandler;
  stepUpTokenProvider?: StepUpTokenProvider;
}

export interface RequestOptions {
  listener?: ListenerName;
  headers?: Record<string, string>;
  query?: Record<string, QueryValue>;
  idempotencyKey?: string;
  signal?: AbortSignal;
  timeoutMs?: number;
  /** Default `true`: inietta `Authorization` e gestisce 401→refresh→retry. */
  auth?: boolean;
}

export interface RequestOptionsWithBody extends RequestOptions {
  body?: unknown;
}

export type ListenerRequestOptions = Omit<RequestOptions, "listener">;

/** Metodi HTTP legati a un listener (operatore o admin). */
export interface ListenerApi {
  get<T>(path: string, options?: Omit<ListenerRequestOptions, "idempotencyKey">): Promise<T>;
  post<T>(path: string, body?: unknown, options?: ListenerRequestOptions): Promise<T>;
  put<T>(path: string, body?: unknown, options?: ListenerRequestOptions): Promise<T>;
  patch<T>(path: string, body?: unknown, options?: ListenerRequestOptions): Promise<T>;
  delete<T>(path: string, options?: Omit<ListenerRequestOptions, "idempotencyKey">): Promise<T>;
}

interface RawResponse {
  status: number;
  headers: Headers;
  text: string;
}

function normalizeBaseUrl(url: string): string {
  const trimmed = url.trim();
  if (trimmed.length === 0) {
    throw new Error("Base URL API vuota.");
  }
  return trimmed.replace(/\/+$/, "");
}

function buildUrl(baseUrl: string, path: string, query?: Record<string, QueryValue>): string {
  const suffix = path.startsWith("/") ? path : `/${path}`;
  const separator = suffix.includes("?") ? "&" : "?";
  const params = new URLSearchParams();
  if (query !== undefined) {
    for (const [key, value] of Object.entries(query)) {
      if (value !== undefined && value !== null) {
        params.set(key, String(value));
      }
    }
  }
  const queryString = params.toString();
  return `${baseUrl}${suffix}${queryString.length > 0 ? `${separator}${queryString}` : ""}`;
}

function hasHeader(headers: Record<string, string>, name: string): boolean {
  const lower = name.toLowerCase();
  return Object.keys(headers).some((key) => key.toLowerCase() === lower);
}

function describeError(error: unknown): string {
  if (error instanceof Error && error.message.length > 0) {
    return error.message;
  }
  return String(error);
}

function isSignalAborted(signal: AbortSignal | undefined): boolean {
  return signal !== undefined && signal.aborted;
}

/**
 * Genera una `Idempotency-Key` (UUID v4) con `crypto.randomUUID` e fallback
 * su `crypto.getRandomValues`/`Math.random` per ambienti senza WebCrypto.
 */
export function generateIdempotencyKey(): string {
  const cryptoApi = globalThis.crypto;
  if (cryptoApi !== undefined && typeof cryptoApi.randomUUID === "function") {
    return cryptoApi.randomUUID();
  }
  const bytes = new Uint8Array(16);
  if (cryptoApi !== undefined && typeof cryptoApi.getRandomValues === "function") {
    cryptoApi.getRandomValues(bytes);
  } else {
    for (let index = 0; index < bytes.length; index += 1) {
      bytes[index] = Math.floor(Math.random() * 256);
    }
  }
  bytes[6] = ((bytes[6] ?? 0) & 0x0f) | 0x40;
  bytes[8] = ((bytes[8] ?? 0) & 0x3f) | 0x80;
  const hex = Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

function createListenerApi(client: ApiClient, listener: ListenerName): ListenerApi {
  return {
    get: <T>(path: string, options?: Omit<ListenerRequestOptions, "idempotencyKey">) =>
      client.request<T>("GET", path, { ...options, listener }),
    post: <T>(path: string, body?: unknown, options?: ListenerRequestOptions) =>
      client.request<T>("POST", path, { ...options, listener, body }),
    put: <T>(path: string, body?: unknown, options?: ListenerRequestOptions) =>
      client.request<T>("PUT", path, { ...options, listener, body }),
    patch: <T>(path: string, body?: unknown, options?: ListenerRequestOptions) =>
      client.request<T>("PATCH", path, { ...options, listener, body }),
    delete: <T>(path: string, options?: Omit<ListenerRequestOptions, "idempotencyKey">) =>
      client.request<T>("DELETE", path, { ...options, listener }),
  };
}

/**
 * Client HTTP puro dell'API mYagent: due listener (operatore/admin), JSON,
 * Problem RFC 9457, `Idempotency-Key` automatica sulle POST, timeout/abort e
 * 401→refresh→retry singolo tramite `refreshHandler` iniettato.
 * Non tocca DOM, storage o cookie: i token vivono solo in memoria.
 */
export class ApiClient {
  readonly operator: ListenerApi;
  readonly admin: ListenerApi;

  private readonly operatorBaseUrl: string;
  private readonly adminBaseUrl: string;
  private readonly fetchImpl: FetchLike;
  private readonly timeoutMs: number;
  private tokenProvider: AccessTokenProvider | null;
  private refreshHandler: UnauthorizedRefreshHandler | null;
  private stepUpTokenProvider: StepUpTokenProvider | null;

  constructor(options: ApiClientOptions = {}) {
    this.operatorBaseUrl = normalizeBaseUrl(options.operatorBaseUrl ?? DEFAULT_OPERATOR_BASE_URL);
    this.adminBaseUrl = normalizeBaseUrl(options.adminBaseUrl ?? DEFAULT_ADMIN_BASE_URL);
    this.fetchImpl = options.fetch ?? globalThis.fetch;
    const timeout = options.timeoutMs ?? DEFAULT_TIMEOUT_MS;
    this.timeoutMs = Number.isFinite(timeout) && timeout > 0 ? timeout : DEFAULT_TIMEOUT_MS;
    this.tokenProvider = options.tokenProvider ?? null;
    this.refreshHandler = options.refreshHandler ?? null;
    this.stepUpTokenProvider = options.stepUpTokenProvider ?? null;
    this.operator = createListenerApi(this, "operator");
    this.admin = createListenerApi(this, "admin");
  }

  /** Base URL effettiva del listener (dopo normalizzazione). */
  getBaseUrl(listener: ListenerName = "operator"): string {
    return listener === "admin" ? this.adminBaseUrl : this.operatorBaseUrl;
  }

  /** Collega token provider e refresh handler (usato da `AuthService`). */
  configureAuth(binding: AuthBinding | null): void {
    this.tokenProvider = binding?.tokenProvider ?? null;
    this.refreshHandler = binding?.refreshHandler ?? null;
  }

  setStepUpTokenProvider(provider: StepUpTokenProvider | null | undefined): void {
    this.stepUpTokenProvider = provider ?? null;
  }

  hasAccessToken(): boolean {
    const token = this.tokenProvider?.getAccessToken() ?? null;
    return token !== null && token.length > 0;
  }

  /**
   * Invia una richiesta al listener scelto.
   *
   * - Le POST ricevono automaticamente `Idempotency-Key` se non fornita
   *   (`options.idempotencyKey` o header esplicito); la stessa chiave viene
   *   riusata sul retry dopo refresh.
   * - Su 401 (con `auth !== false`) chiama `refreshHandler` una sola volta e,
   *   se la sessione è stata rinnovata, ritenta la richiesta con lo stesso
   *   body e la stessa chiave di idempotenza.
   * - Le risposte non-2xx diventano `ApiProblemError`; 204/body vuoto → `undefined`.
   */
  async request<T>(
    method: HttpMethod,
    path: string,
    options: RequestOptionsWithBody = {},
  ): Promise<T> {
    const listener = options.listener ?? "operator";
    const url = buildUrl(this.getBaseUrl(listener), path, options.query);
    const timeoutMs = options.timeoutMs ?? this.timeoutMs;
    const headers: Record<string, string> = { Accept: "application/json", ...(options.headers ?? {}) };
    let bodyText: string | undefined;
    if (options.body !== undefined) {
      bodyText = JSON.stringify(options.body);
      if (!hasHeader(headers, "content-type")) {
        headers["Content-Type"] = "application/json";
      }
    }
    if (!hasHeader(headers, "idempotency-key")) {
      if (method === "POST") {
        const suppliedKey = options.idempotencyKey;
        headers["Idempotency-Key"] =
          suppliedKey !== undefined && suppliedKey.length > 0 ? suppliedKey : generateIdempotencyKey();
      } else if (options.idempotencyKey !== undefined) {
        headers["Idempotency-Key"] = options.idempotencyKey;
      }
    }

    const authEnabled = options.auth !== false;
    const explicitAuthorization = hasHeader(headers, "authorization");
    let accessToken: string | null = authEnabled ? (this.tokenProvider?.getAccessToken() ?? null) : null;
    let refreshedOnce = false;

    for (;;) {
      const attemptHeaders: Record<string, string> = { ...headers };
      if (authEnabled && !explicitAuthorization && accessToken !== null && accessToken.length > 0) {
        attemptHeaders.Authorization = `Bearer ${accessToken}`;
      }
      const init: RequestInit = { method, headers: attemptHeaders };
      if (bodyText !== undefined) {
        init.body = bodyText;
      }
      const raw = await this.performFetch(url, init, timeoutMs, options.signal);

      if (raw.status >= 200 && raw.status < 300) {
        return parseSuccess<T>(raw.status, raw.text);
      }
      if (
        raw.status === 401 &&
        authEnabled &&
        !explicitAuthorization &&
        !refreshedOnce &&
        this.refreshHandler !== null
      ) {
        refreshedOnce = true;
        const refreshed = await this.refreshHandler(accessToken);
        if (refreshed) {
          const nextToken = this.tokenProvider?.getAccessToken() ?? null;
          if (nextToken !== null && nextToken.length > 0) {
            accessToken = nextToken;
            continue;
          }
          // Il retry userebbe ancora il vecchio token: meglio l'errore 401 originale.
        }
      }
      throw parseProblemError(
        {
          status: raw.status,
          headers: raw.headers,
          text: raw.text,
          url,
        },
        path,
      );
    }
  }

  /**
   * Esegue lo step-up admin sul listener admin usando il provider iniettato.
   * Senza provider (o con token non disponibile) solleva `StepUpUnavailableError`
   * senza contattare il server; con provider invia `POST /auth/step-up` e
   * restituisce solo l'esito (mai il token monouso).
   */
  async stepUp(providerOverride?: StepUpTokenProvider): Promise<StepUpResultBody> {
    const provider = providerOverride ?? this.stepUpTokenProvider;
    if (provider === null || provider === undefined) {
      throw new StepUpUnavailableError();
    }
    const reauthToken = await provider.getStepUpToken();
    if (reauthToken === null || reauthToken.length === 0) {
      throw new StepUpUnavailableError();
    }
    return this.admin.post<StepUpResultBody>(
      "/auth/step-up",
      { reauth_token: reauthToken },
      { auth: true },
    );
  }

  private async performFetch(
    url: string,
    init: RequestInit,
    timeoutMs: number,
    externalSignal: AbortSignal | undefined,
  ): Promise<RawResponse> {
    if (isSignalAborted(externalSignal)) {
      throw new ApiAbortError();
    }
    const controller = new AbortController();
    let timedOut = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const onExternalAbort = (): void => {
      controller.abort();
    };
    externalSignal?.addEventListener("abort", onExternalAbort, { once: true });

    const work = (async (): Promise<RawResponse> => {
      const response = await this.fetchImpl(url, { ...init, signal: controller.signal });
      const text = response.status === 204 ? "" : await response.text();
      return { status: response.status, headers: response.headers, text };
    })();
    // Evita unhandled rejection se vince il timeout mentre fetch si chiude dopo.
    work.catch(() => undefined);

    try {
      if (timeoutMs <= 0) {
        return await work;
      }
      const timeout = new Promise<never>((_, reject) => {
        timer = setTimeout(() => {
          timedOut = true;
          controller.abort();
          reject(new ApiTimeoutError(timeoutMs));
        }, timeoutMs);
      });
      return await Promise.race([work, timeout]);
    } catch (error) {
      if (error instanceof ApiTimeoutError || error instanceof ApiAbortError) {
        throw error;
      }
      if (timedOut) {
        throw new ApiTimeoutError(timeoutMs);
      }
      if (isSignalAborted(externalSignal)) {
        throw new ApiAbortError();
      }
      throw new ApiNetworkError(`Impossibile contattare ${url}: ${describeError(error)}`, {
        cause: error,
      });
    } finally {
      if (timer !== undefined) {
        clearTimeout(timer);
      }
      externalSignal?.removeEventListener("abort", onExternalAbort);
    }
  }
}

function parseSuccess<T>(status: number, text: string): T {
  if (status === 204 || text.trim().length === 0) {
    return undefined as T;
  }
  try {
    return JSON.parse(text) as T;
  } catch (error) {
    throw new ApiInvalidResponseError(status, describeError(error));
  }
}

/** Crea un `ApiClient` con base URL operatore/admin sovrascrivibili. */
export function createApiClient(options: ApiClientOptions = {}): ApiClient {
  return new ApiClient(options);
}
