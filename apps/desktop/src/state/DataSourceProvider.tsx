import { createContext, useCallback, useContext, useMemo, useState } from "react";
import type { ReactNode } from "react";
import {
  connectionLabels,
  readExamplePreference,
  resolveDataSource,
  writeExamplePreference,
  type ConnectionStatus,
  type DataSource,
} from "../config/dataSource";

export interface DataSourceContextValue {
  /** Preferenza esplicita dell'utente ("Mostra esempi"). */
  exampleMode: boolean;
  /** Sorgente effettiva: esempio | live | vuoto. */
  source: DataSource;
  /** Stato del server locale; finché non c'è un client API resta "non-collegato". */
  connection: ConnectionStatus;
  /** Etichetta leggibile dello stato connessione. */
  connectionLabel: string;
  setExampleMode: (enabled: boolean) => void;
  toggleExampleMode: () => void;
  /**
   * Accende gli esempi dagli stati vuoti («Apri gli esempi»): il pulsante si
   * smonta, quindi il focus va portato sul contenuto principale invece di
   * cadere su <body> senza annuncio del cambio.
   */
  openExamples: () => void;
}

const DataSourceContext = createContext<DataSourceContextValue | null>(null);

export interface DataSourceProviderProps {
  children: ReactNode;
  /** Iniettato dai test o dal futuro client API; default onesto: non collegato. */
  connection?: ConnectionStatus;
}

export function DataSourceProvider({
  children,
  connection = "non-collegato",
}: DataSourceProviderProps) {
  const [exampleMode, setExampleModeState] = useState<boolean>(() => readExamplePreference());

  const setExampleMode = useCallback((enabled: boolean) => {
    setExampleModeState(enabled);
    writeExamplePreference(enabled);
  }, []);

  const toggleExampleMode = useCallback(() => {
    setExampleModeState((current) => {
      const next = !current;
      writeExamplePreference(next);
      return next;
    });
  }, []);

  const openExamples = useCallback(() => {
    setExampleMode(true);
    window.requestAnimationFrame(() => {
      document.getElementById("main-content")?.focus();
    });
  }, [setExampleMode]);

  const source = resolveDataSource(exampleMode, connection);

  const value = useMemo<DataSourceContextValue>(
    () => ({
      exampleMode,
      source,
      connection,
      connectionLabel: connectionLabels[connection],
      setExampleMode,
      toggleExampleMode,
      openExamples,
    }),
    [connection, exampleMode, openExamples, setExampleMode, source, toggleExampleMode],
  );

  return <DataSourceContext.Provider value={value}>{children}</DataSourceContext.Provider>;
}

export function useDataSource(): DataSourceContextValue {
  const value = useContext(DataSourceContext);
  if (!value) {
    throw new Error("useDataSource deve essere usato dentro <DataSourceProvider>.");
  }
  return value;
}
