/**
 * Sessione live del desktop (B2): composizione `createDesktopApi` + token in
 * memoria + sorgente di connessione per la UI.
 *
 * Regole di sicurezza (ADR-0022 §4):
 * - i token vivono solo in memoria (`TokenStore`); questo modulo non tocca
 *   localStorage/sessionStorage/cookie e non scrive token in URL o log;
 * - l'unico ingresso esterno è `window.__MYAGENT_LIVE__`, un hook in memoria
 *   per test/E2E e per il guscio locale: viene letto una volta al mount e non
 *   viene mai persistito. In produzione (C4) sarà il guscio Tauri a fornire la
 *   sessione dopo bootstrap/pairing nativo;
 * - nessun segreto viene mai serializzato negli errori restituiti alla UI.
 */

import {
  createDesktopApi,
  type ConnectionStatus as ApiConnectionStatus,
  type DesktopApi,
  type FetchLike,
} from "../api";
import type { ConnectionStatus as UiConnectionStatus } from "../config/dataSource";

/** Token iniettabili in memoria (forma `AuthTokens` dell'API). */
export interface LiveTokenInjection {
  access_token: string;
  refresh_token?: string;
  device_id?: string | null;
  token_type?: string;
  expires_in?: number;
  scopes?: string[];
  server_version?: string;
}

/**
 * Contratto di `window.__MYAGENT_LIVE__` (solo memoria, mai storage):
 * base URL opzionali e token già emessi da bootstrap/pairing/refresh.
 * Documentato in `src/live/README.md`.
 */
export interface LiveInjection {
  operatorBaseUrl?: string;
  adminBaseUrl?: string;
  tokens?: LiveTokenInjection;
  /** `false` evita il check automatico `/health`+`/status` al mount (test). */
  autoConnect?: boolean;
}

declare global {
  interface Window {
    __MYAGENT_LIVE__?: LiveInjection;
  }
}

export interface LiveSessionOptions extends LiveInjection {
  accessToken?: string;
  refreshToken?: string;
  deviceId?: string | null;
  tokenType?: string;
  expiresIn?: number;
  scopes?: string[];
  serverVersion?: string;
  /** `fetch` iniettabile: lo stesso usato dal client API e dallo stream SSE. */
  fetch?: FetchLike;
  timeoutMs?: number;
  connectionTimeoutMs?: number;
}

export interface LiveSession {
  api: DesktopApi;
  /** Implementazione di `fetch` condivisa da richieste JSON e stream SSE. */
  fetch: FetchLike;
  autoConnect: boolean;
  dispose: () => void;
}

function readTokens(injection: LiveInjection): LiveTokenInjection | null {
  const tokens = injection.tokens;
  if (tokens === undefined || tokens === null || typeof tokens !== "object") {
    return null;
  }
  if (typeof tokens.access_token !== "string" || tokens.access_token.length === 0) {
    return null;
  }
  return tokens;
}

/** Crea la sessione live: API client, store token in memoria e SSE `fetch`. */
export function createLiveSession(options: LiveSessionOptions = {}): LiveSession {
  const fetchImpl: FetchLike = options.fetch ?? globalThis.fetch;
  const tokens = options.tokens ?? null;
  const accessToken = options.accessToken ?? tokens?.access_token ?? null;
  const refreshToken = options.refreshToken ?? tokens?.refresh_token ?? "";
  const tokenType = options.tokenType ?? tokens?.token_type ?? "Bearer";
  const expiresIn = options.expiresIn ?? tokens?.expires_in ?? 0;
  const deviceId = options.deviceId ?? tokens?.device_id ?? null;
  const scopes = options.scopes ?? tokens?.scopes;
  const serverVersion = options.serverVersion ?? tokens?.server_version;

  const api = createDesktopApi({
    operatorBaseUrl: options.operatorBaseUrl,
    adminBaseUrl: options.adminBaseUrl,
    fetch: fetchImpl,
    ...(options.timeoutMs !== undefined ? { timeoutMs: options.timeoutMs } : {}),
    ...(options.connectionTimeoutMs !== undefined
      ? { connectionTimeoutMs: options.connectionTimeoutMs }
      : {}),
  });

  if (accessToken !== null && accessToken.length > 0) {
    api.tokens.set({
      access_token: accessToken,
      refresh_token: refreshToken,
      token_type: tokenType,
      expires_in: expiresIn,
      device_id: deviceId,
      ...(scopes !== undefined ? { scopes: [...scopes] } : {}),
      ...(serverVersion !== undefined ? { server_version: serverVersion } : {}),
    });
  }

  let disposed = false;
  const session: LiveSession = {
    api,
    fetch: fetchImpl,
    autoConnect: options.autoConnect ?? true,
    dispose: () => {
      if (disposed) return;
      disposed = true;
      if (activeSession === session) {
        activeSession = null;
      }
    },
  };
  return session;
}

let activeSession: LiveSession | null = null;

/** Sessione live attiva (singleton di processo), se presente. */
export function getLiveSession(): LiveSession | null {
  return activeSession;
}

/** Installa/sostituisce la sessione attiva (usato dal provider e dai test). */
export function installLiveSession(session: LiveSession | null): void {
  activeSession = session;
}

/** Chiamata dai test: installa una sessione con token in memoria. */
export function configureLiveSession(options: LiveSessionOptions = {}): LiveSession {
  const session = createLiveSession(options);
  installLiveSession(session);
  return session;
}

/** Rimuove la sessione attiva (i token in memoria cadono con lei). */
export function clearLiveSession(): void {
  if (activeSession !== null) {
    activeSession.dispose();
  }
  activeSession = null;
}

function nonEmptyString(value: unknown): string | undefined {
  return typeof value === "string" && value.length > 0 ? value : undefined;
}

/**
 * Legge e valida l'hook in memoria `window.__MYAGENT_LIVE__`.
 * Restituisce `null` se assente o senza token: senza sessione la UI resta
 * onestamente "Non collegato". Non lancia mai.
 */
export function readLiveInjection(): LiveInjection | null {
  if (typeof window === "undefined") return null;
  const raw: unknown = window.__MYAGENT_LIVE__;
  if (raw === null || typeof raw !== "object") return null;
  const record = raw as Record<string, unknown>;
  const tokensRaw = record.tokens;
  let tokens: LiveTokenInjection | null = null;
  if (tokensRaw !== null && typeof tokensRaw === "object") {
    const candidate = tokensRaw as Record<string, unknown>;
    const accessToken = nonEmptyString(candidate.access_token);
    if (accessToken !== undefined) {
      const refreshToken = nonEmptyString(candidate.refresh_token);
      const tokenType = nonEmptyString(candidate.token_type);
      const deviceId = nonEmptyString(candidate.device_id);
      const serverVersion = nonEmptyString(candidate.server_version);
      const expiresIn = typeof candidate.expires_in === "number" ? candidate.expires_in : undefined;
      const scopes = Array.isArray(candidate.scopes)
        ? candidate.scopes.filter((scope): scope is string => typeof scope === "string")
        : undefined;
      tokens = {
        access_token: accessToken,
        ...(refreshToken !== undefined ? { refresh_token: refreshToken } : {}),
        ...(deviceId !== undefined ? { device_id: deviceId } : {}),
        ...(tokenType !== undefined ? { token_type: tokenType } : {}),
        ...(expiresIn !== undefined ? { expires_in: expiresIn } : {}),
        ...(scopes !== undefined ? { scopes } : {}),
        ...(serverVersion !== undefined ? { server_version: serverVersion } : {}),
      };
    }
  }
  if (tokens === null) return null;
  const operatorBaseUrl = nonEmptyString(record.operatorBaseUrl);
  const adminBaseUrl = nonEmptyString(record.adminBaseUrl);
  const autoConnect = typeof record.autoConnect === "boolean" ? record.autoConnect : undefined;
  return {
    tokens,
    ...(operatorBaseUrl !== undefined ? { operatorBaseUrl } : {}),
    ...(adminBaseUrl !== undefined ? { adminBaseUrl } : {}),
    ...(autoConnect !== undefined ? { autoConnect } : {}),
  };
}

/** Crea una sessione dall'hook in memoria (o `null` se manca l'iniezione). */
export function sessionFromInjection(injection: LiveInjection | null): LiveSession | null {
  if (injection === null) return null;
  const tokens = readTokens(injection);
  if (tokens === null) return null;
  return createLiveSession({
    operatorBaseUrl: injection.operatorBaseUrl,
    adminBaseUrl: injection.adminBaseUrl,
    tokens,
    autoConnect: injection.autoConnect,
  });
}

/** Mappa lo stato del `ConnectionMonitor` sulle etichette UI (`dataSource.ts`). */
export function connectionStatusToUi(status: ApiConnectionStatus): UiConnectionStatus {
  switch (status) {
    case "disconnected":
      return "non-collegato";
    case "connecting":
      return "collegamento";
    case "connected":
      return "collegato";
    case "reconnecting":
      return "riconnessione";
    case "error":
      return "errore";
  }
}
