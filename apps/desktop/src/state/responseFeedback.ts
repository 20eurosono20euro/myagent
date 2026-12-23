/**
 * Feedback sulle risposte (pattern azioni DeepSeek, riscritto):
 * «Utile» / «Non utile» sotto ogni risposta, salvato solo su questo
 * dispositivo (localStorage) finché il backend non espone un endpoint:
 * la UI lo dichiara, niente invio finto. Vedi AGENT_COORDINATION.md.
 */

export type ResponseRating = "utile" | "non-utile";
export type ResponseFeedback = Record<string, ResponseRating>;

export const RESPONSE_FEEDBACK_STORAGE_KEY = "myagent.feedback-risposte";
const MAX_ENTRIES = 200;
const MAX_ID_LENGTH = 200;

/** Solo una mappa id -> utile/non-utile: valori manomessi scartati. */
export function parseResponseFeedback(raw: string | null): ResponseFeedback {
  if (!raw) return {};
  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    return {};
  }
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) return {};
  // Senza prototipo: un id «__proto__» resta una voce normale.
  const feedback: ResponseFeedback = Object.create(null);
  for (const [id, value] of Object.entries(parsed)) {
    if (
      id.length > 0 &&
      id.length <= MAX_ID_LENGTH &&
      (value === "utile" || value === "non-utile")
    ) {
      feedback[id] = value;
      if (Object.keys(feedback).length >= MAX_ENTRIES) break;
    }
  }
  return feedback;
}

/**
 * Imposta il voto; ricliccare lo stesso lo rimuove, l'opposto lo
 * sostituisce. Oltre il tetto le voci più vecchie cadono (ordine di
 * inserimento), la nuova resta sempre.
 */
export function toggleResponseFeedback(
  feedback: ResponseFeedback,
  id: string,
  rating: ResponseRating,
): ResponseFeedback {
  const next: ResponseFeedback = Object.assign(Object.create(null), feedback);
  delete next[id];
  if (feedback[id] === rating) return next;
  next[id] = rating;
  const ids = Object.keys(next);
  for (const old of ids.slice(0, Math.max(0, ids.length - MAX_ENTRIES))) {
    delete next[old];
  }
  return next;
}

function localStorageOrNull(): Storage | null {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

// Cache di sessione: con storage non scrivibile il voto resta almeno
// finché la scheda è aperta, invece di sparire al cambio vista.
let sessionCache: ResponseFeedback | null = null;

/** Allinea la cache a un cambiamento da un'altra scheda. */
export function syncResponseFeedbackCache(): void {
  // Il valore nuovo è già nello storage: la cache non deve mascherarlo.
  sessionCache = null;
}

export function loadResponseFeedback(): ResponseFeedback {
  if (sessionCache) return sessionCache;
  try {
    return parseResponseFeedback(
      localStorageOrNull()?.getItem(RESPONSE_FEEDBACK_STORAGE_KEY) ?? null,
    );
  } catch {
    return {};
  }
}

/** True se salvato su dispositivo; false = solo questa sessione. */
export function saveResponseFeedback(feedback: ResponseFeedback): boolean {
  try {
    const storage = localStorageOrNull();
    if (!storage) throw new Error("storage assente");
    if (Object.keys(feedback).length === 0) {
      storage.removeItem(RESPONSE_FEEDBACK_STORAGE_KEY);
    } else {
      storage.setItem(RESPONSE_FEEDBACK_STORAGE_KEY, JSON.stringify(feedback));
    }
    sessionCache = null;
    return true;
  } catch {
    sessionCache = feedback;
    return false;
  }
}
