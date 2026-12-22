/**
 * Sorgente dei dati della UI desktop.
 *
 * Tre stati possibili:
 *   - "vuoto": nessun backend collegato e modalità esempio spenta (default);
 *   - "esempio": fixture locali attivate esplicitamente dall'utente;
 *   - "live": dati reali dal server locale (non ancora disponibile: il client
 *     API arriverà in B1/B2).
 *
 * La preferenza della modalità esempio è solo di sessione (sessionStorage):
 * non contiene segreti e non deve sopravvivere alla chiusura dell'app.
 */

export type DataSource = "esempio" | "live" | "vuoto";

export type ConnectionStatus =
  | "non-collegato"
  | "collegamento"
  | "collegato"
  | "riconnessione"
  | "errore";

export const EXAMPLE_MODE_STORAGE_KEY = "myagent.esempio";

export const connectionLabels: Record<ConnectionStatus, string> = {
  "non-collegato": "Non collegato",
  collegamento: "Collegamento…",
  collegato: "Collegato · locale",
  riconnessione: "Riconnessione…",
  errore: "Errore di connessione",
};

/** Finché non esiste un backend collegato la sorgente è "vuoto" o "esempio". */
export function resolveDataSource(
  exampleMode: boolean,
  connection: ConnectionStatus,
): DataSource {
  if (exampleMode) return "esempio";
  return connection === "collegato" ? "live" : "vuoto";
}

function sessionStorageOrNull(): Storage | null {
  try {
    return window.sessionStorage;
  } catch {
    return null;
  }
}

export function readExamplePreference(): boolean {
  const storage = sessionStorageOrNull();
  if (!storage) return false;
  try {
    return storage.getItem(EXAMPLE_MODE_STORAGE_KEY) === "1";
  } catch {
    return false;
  }
}

export function writeExamplePreference(enabled: boolean): void {
  const storage = sessionStorageOrNull();
  if (!storage) return;
  try {
    if (enabled) storage.setItem(EXAMPLE_MODE_STORAGE_KEY, "1");
    else storage.removeItem(EXAMPLE_MODE_STORAGE_KEY);
  } catch {
    // Storage non disponibile (es. privacy mode): la preferenza vale per la
    // sessione React corrente e si perde al reload.
  }
}
