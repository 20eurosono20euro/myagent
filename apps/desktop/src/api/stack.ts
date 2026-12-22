import {
  ApiClient,
  createApiClient,
  type ApiClientOptions,
} from "./client";
import { AuthService, TokenStore } from "./auth";
import { ConnectionMonitor, createConnectionMonitor } from "./connection";

export interface DesktopApiOptions extends Omit<ApiClientOptions, "tokenProvider" | "refreshHandler"> {
  /** Store dei token in memoria (default: nuovo `TokenStore`). */
  tokenStore?: TokenStore;
  /** Timeout di `/health` e `/status` nel monitor di connessione. */
  connectionTimeoutMs?: number;
}

export interface DesktopApi {
  client: ApiClient;
  tokens: TokenStore;
  auth: AuthService;
  connection: ConnectionMonitor;
}

/**
 * Composizione pronta per la UI: crea `ApiClient`, `TokenStore`,
 * `AuthService` (che collega Authorization + refresh sul client) e
 * `ConnectionMonitor`. Nessun token è persistito; base URL e provider step-up
 * restano iniettabili dal guscio Tauri o dai test.
 */
export function createDesktopApi(options: DesktopApiOptions = {}): DesktopApi {
  const { tokenStore, connectionTimeoutMs, stepUpTokenProvider, ...clientOptions } = options;
  const store = tokenStore ?? new TokenStore();
  const client = createApiClient({
    ...clientOptions,
    tokenProvider: store,
    stepUpTokenProvider,
  });
  const auth = new AuthService({ client, tokenStore: store, stepUpTokenProvider });
  const connection = createConnectionMonitor({ client, timeoutMs: connectionTimeoutMs });
  return { client, tokens: store, auth, connection };
}
