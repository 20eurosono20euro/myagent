/**
 * Preferenze e bozze di sessione (sessionStorage, nessun segreto).
 * Tutte le letture sono difensive: storage assente o JSON malformato non
 * devono mai rompere la UI.
 */

export const HOME_DRAFT_KEY = "myagent.bozza.home";

export function conversationDraftKey(conversationId: string): string {
  return `myagent.bozza.conversazione.${conversationId}`;
}

function sessionStorageOrNull(): Storage | null {
  try {
    return window.sessionStorage;
  } catch {
    return null;
  }
}

export function readSessionJson(key: string): unknown {
  const storage = sessionStorageOrNull();
  if (!storage) return null;
  try {
    const raw = storage.getItem(key);
    if (!raw) return null;
    return JSON.parse(raw) as unknown;
  } catch {
    return null;
  }
}

export function writeSessionJson(key: string, value: unknown): void {
  const storage = sessionStorageOrNull();
  if (!storage) return;
  try {
    storage.setItem(key, JSON.stringify(value));
  } catch {
    // Quota o storage non disponibile: la bozza resta solo in memoria.
  }
}

export function readSessionText(key: string): string {
  const storage = sessionStorageOrNull();
  if (!storage) return "";
  try {
    return storage.getItem(key) ?? "";
  } catch {
    return "";
  }
}

export function writeSessionText(key: string, value: string): void {
  const storage = sessionStorageOrNull();
  if (!storage) return;
  try {
    if (value) storage.setItem(key, value);
    else storage.removeItem(key);
  } catch {
    // Vedi sopra.
  }
}
