/**
 * Preferenze e bozze di sessione (sessionStorage, nessun segreto).
 * Tutte le letture sono difensive: storage assente o JSON malformato non
 * devono mai rompere la UI.
 */

export const HOME_DRAFT_KEY = "myagent.bozza.home";

export function conversationDraftKey(conversationId: string): string {
  return `myagent.bozza.conversazione.${conversationId}`;
}

// Cache di sessione: con sessionStorage non scrivibile (quota/blocco)
// bozze e storico restano almeno finché la scheda è aperta, invece di
// sparire al cambio vista. La diagnostica la include nei conteggi.
const sessionCache = new Map<string, string>();

export function readSessionCacheEntries(): Array<[string, string]> {
  return [...sessionCache.entries()];
}

export function setSessionCacheRaw(key: string, raw: string | null): void {
  if (raw === null) sessionCache.delete(key);
  else sessionCache.set(key, raw);
}

function sessionStorageOrNull(): Storage | null {
  try {
    return window.sessionStorage;
  } catch {
    return null;
  }
}

export function readSessionJson(key: string): unknown {
  try {
    const raw = sessionCache.get(key) ?? sessionStorageOrNull()?.getItem(key);
    if (!raw) return null;
    return JSON.parse(raw) as unknown;
  } catch {
    return null;
  }
}

export function writeSessionJson(key: string, value: unknown): void {
  const raw = JSON.stringify(value);
  try {
    const storage = sessionStorageOrNull();
    if (!storage) throw new Error("storage assente");
    storage.setItem(key, raw);
    sessionCache.delete(key);
  } catch {
    // Quota o storage non disponibile: resta la cache di sessione.
    sessionCache.set(key, raw);
  }
}

export function readSessionText(key: string): string {
  const cached = sessionCache.get(key);
  if (cached !== undefined) return cached;
  try {
    return sessionStorageOrNull()?.getItem(key) ?? "";
  } catch {
    return "";
  }
}

export function writeSessionText(key: string, value: string): void {
  try {
    const storage = sessionStorageOrNull();
    if (!storage) throw new Error("storage assente");
    if (value) storage.setItem(key, value);
    else storage.removeItem(key);
    sessionCache.delete(key);
  } catch {
    // Vedi sopra: cache solo quando la scrittura fallisce.
    if (value) sessionCache.set(key, value);
    else sessionCache.delete(key);
  }
}
