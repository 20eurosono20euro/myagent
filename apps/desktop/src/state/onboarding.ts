/**
 * Guida iniziale (pattern onboarding Hermes, riscritto): tre passi con
 * azioni reali in Home finché l'utente non la nasconde. La scelta è
 * salvata su questo dispositivo (localStorage); la sincronizzazione tra
 * dispositivi richiede preferenze lato server: vedi AGENT_COORDINATION.md.
 */

export const GUIDE_STORAGE_KEY = "myagent.guida-iniziale";
const STORAGE_KEY = GUIDE_STORAGE_KEY;

/** Solo il valore esplicito nasconde la guida: chiavi ignote la mostrano. */
export function parseGuideDismissed(raw: string | null): boolean {
  return raw === "nascosta";
}

function localStorageOrNull(): Storage | null {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

// Cache di sessione: con storage non scrivibile la guida nascosta non
// ricompare al cambio vista; resta solo finché la scheda è aperta.
let sessionCache: boolean | null = null;

/** Allinea la cache a un cambiamento da un'altra scheda. */
export function syncGuideDismissedCache(): void {
  sessionCache = null;
}

export function loadGuideDismissed(): boolean {
  if (sessionCache !== null) return sessionCache;
  try {
    return parseGuideDismissed(
      localStorageOrNull()?.getItem(STORAGE_KEY) ?? null,
    );
  } catch {
    return false;
  }
}

/** True se salvato su dispositivo; false = solo questa sessione. */
export function saveGuideDismissed(dismissed: boolean): boolean {
  try {
    const storage = localStorageOrNull();
    if (!storage) throw new Error("storage assente");
    if (dismissed) storage.setItem(STORAGE_KEY, "nascosta");
    else storage.removeItem(STORAGE_KEY);
    sessionCache = null;
    return true;
  } catch {
    sessionCache = dismissed;
    return false;
  }
}
