/**
 * Provider React della sessione live (B2).
 *
 * Al mount:
 * 1. riusa la sessione attiva (singleton) oppure ne crea una dall'hook in
 *    memoria `window.__MYAGENT_LIVE__` (solo test/E2E/guscio locale);
 * 2. si iscrive al `ConnectionMonitor` e chiama `check()` (`/health` poi
 *    `/status`): lo stato reale viene mappato sulle etichette UI
 *    (non-collegato / collegamento / collegato / riconnessione / errore) e
 *    passato a `DataSourceProvider`, quindi a Sidebar e viste;
 * 3. senza sessione iniettata non crea client e non fa richieste di rete: la
 *    UI resta "Non collegato" (comportamento A4 invariato).
 */

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import type { ReactNode } from "react";
import type { ConnectionStatus as ApiConnectionStatus, DesktopApi } from "../api";
import type { ConnectionStatus as UiConnectionStatus } from "../config/dataSource";
import {
  connectionStatusToUi,
  getLiveSession,
  installLiveSession,
  readLiveInjection,
  sessionFromInjection,
  type LiveSession,
} from "./session";

export interface LiveContextValue {
  /** Client API quando esiste una sessione live; `null` altrimenti. */
  api: DesktopApi | null;
  session: LiveSession | null;
  /** Stato connessione già mappato sulle etichette UI. */
  connection: UiConnectionStatus;
  /** Rinnova `/health`+`/status` (es. pulsante Riprova). */
  checkConnection: () => Promise<void>;
}

const FALLBACK: LiveContextValue = {
  api: null,
  session: null,
  connection: "non-collegato",
  checkConnection: async () => undefined,
};

const LiveContext = createContext<LiveContextValue | null>(null);

export interface LiveProviderProps {
  children: ReactNode;
  /** Sessione esplicita (test); `null` disattiva l'hook in memoria. */
  session?: LiveSession | null;
}

function resolveInitialSession(sessionProp: LiveSession | null | undefined): LiveSession | null {
  if (sessionProp !== undefined) return sessionProp;
  const existing = getLiveSession();
  if (existing !== null) return existing;
  const created = sessionFromInjection(readLiveInjection());
  if (created !== null) installLiveSession(created);
  return created;
}

export function LiveProvider({ children, session: sessionProp }: LiveProviderProps) {
  const [session] = useState<LiveSession | null>(() => resolveInitialSession(sessionProp));
  const [apiStatus, setApiStatus] = useState<ApiConnectionStatus>(
    () => session?.api.connection.getState().status ?? "disconnected",
  );

  useEffect(() => {
    if (session === null) {
      setApiStatus("disconnected");
      return;
    }
    setApiStatus(session.api.connection.getState().status);
    const unsubscribe = session.api.connection.subscribe((snapshot) => {
      setApiStatus(snapshot.status);
    });
    if (session.autoConnect) {
      void session.api.connection.check();
    }
    return unsubscribe;
  }, [session]);

  const checkConnection = useCallback(async () => {
    if (session === null) return;
    await session.api.connection.check();
  }, [session]);

  const connection: UiConnectionStatus =
    session === null ? "non-collegato" : connectionStatusToUi(apiStatus);

  const value = useMemo<LiveContextValue>(
    () => ({
      api: session?.api ?? null,
      session,
      connection,
      checkConnection,
    }),
    [checkConnection, connection, session],
  );

  return <LiveContext.Provider value={value}>{children}</LiveContext.Provider>;
}

/**
 * Accesso alla sessione live. Fuori dal provider (test di singole viste)
 * restituisce uno stato onesto senza client: nessuna richiesta, nessun dato.
 */
export function useLive(): LiveContextValue {
  const value = useContext(LiveContext);
  return value ?? FALLBACK;
}
