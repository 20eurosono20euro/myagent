/**
 * Titoli personalizzati delle conversazioni (pattern cronologia
 * DeepSeek/Hermes, riscritto): la rinomina è salvata solo su questo
 * dispositivo (localStorage) e applicata ovunque il titolo compare —
 * intestazione chat, sidebar, palette, titolo documento, export.
 * La sincronizzazione tra dispositivi richiede il campo `title`
 * modificabile lato server: vedi AGENT_COORDINATION.md.
 */

export type ConversationTitles = Record<string, string>;

export const CONVERSATION_TITLES_STORAGE_KEY =
  "myagent.titoli-conversazioni";
/** Evento nella stessa scheda: sidebar e palette si riallineano subito. */
export const CONVERSATION_TITLES_EVENT = "myagent:titoli-conversazioni";
export const CONVERSATION_TITLE_MAX_LENGTH = 80;
const MAX_ENTRIES = 100;
const MAX_ID_LENGTH = 200;

/**
 * Normalizza un titolo digitato: spazi compattati, niente caratteri di
 * controllo, tetto in punti di codice. Vuoto dopo la pulizia = null
 * (la rinomina non si applica, il titolo originale resta).
 */
export function normalizeConversationTitle(raw: string): string | null {
  const cleaned = raw
    .replace(/[\u0000-\u001f\u007f]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
  if (!cleaned) return null;
  const capped = [...cleaned]
    .slice(0, CONVERSATION_TITLE_MAX_LENGTH)
    .join("")
    .trim();
  return capped || null;
}

/** Solo una mappa id -> titolo plausibile: valori manomessi scartati. */
export function parseConversationTitles(
  raw: string | null,
): ConversationTitles {
  if (!raw) return {};
  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    return {};
  }
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    return {};
  }
  // Senza prototipo: un id «__proto__» resta una voce normale.
  const titles: ConversationTitles = Object.create(null);
  for (const [id, value] of Object.entries(parsed)) {
    if (id.length === 0 || id.length > MAX_ID_LENGTH) continue;
    if (typeof value !== "string") continue;
    const title = normalizeConversationTitle(value);
    if (!title) continue;
    titles[id] = title;
    if (Object.keys(titles).length >= MAX_ENTRIES) break;
  }
  return titles;
}

/**
 * Applica una rinomina: titolo invalido/vuoto o uguale all'originale
 * rimuove la voce (niente override ridondanti salvati). Oltre il tetto
 * le voci più vecchie cadono, la nuova resta sempre.
 */
export function renameConversation(
  titles: ConversationTitles,
  id: string,
  rawTitle: string,
  originalTitle: string,
): ConversationTitles {
  const next: ConversationTitles = Object.assign(Object.create(null), titles);
  delete next[id];
  const title = normalizeConversationTitle(rawTitle);
  if (title && title !== originalTitle) {
    next[id] = title;
    const ids = Object.keys(next);
    for (const old of ids.slice(0, Math.max(0, ids.length - MAX_ENTRIES))) {
      delete next[old];
    }
  }
  return next;
}

/** Copie con titolo personalizzato applicato; originali intatti. */
export function applyConversationTitles<T extends { id: string; title: string }>(
  items: readonly T[],
  titles: ConversationTitles,
): T[] {
  return items.map((item) => {
    const title = titles[item.id];
    return title && title !== item.title ? { ...item, title } : item;
  });
}

function localStorageOrNull(): Storage | null {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

// Cache di sessione: con storage non scrivibile la rinomina resta
// almeno finché la scheda è aperta, invece di sparire al cambio vista.
let sessionCache: ConversationTitles | null = null;

/** Allinea la cache a un cambiamento da un'altra scheda. */
export function syncConversationTitlesCache(): void {
  sessionCache = null;
}

export function loadConversationTitles(): ConversationTitles {
  if (sessionCache) return sessionCache;
  try {
    return parseConversationTitles(
      localStorageOrNull()?.getItem(CONVERSATION_TITLES_STORAGE_KEY) ?? null,
    );
  } catch {
    return {};
  }
}

/**
 * True se salvato su dispositivo; false = solo questa sessione.
 * Notifica comunque la stessa scheda (sidebar, palette, titolo).
 */
export function saveConversationTitles(titles: ConversationTitles): boolean {
  let persisted = true;
  try {
    const storage = localStorageOrNull();
    if (!storage) throw new Error("storage assente");
    if (Object.keys(titles).length === 0) {
      storage.removeItem(CONVERSATION_TITLES_STORAGE_KEY);
    } else {
      storage.setItem(
        CONVERSATION_TITLES_STORAGE_KEY,
        JSON.stringify(titles),
      );
    }
    sessionCache = null;
  } catch {
    sessionCache = titles;
    persisted = false;
  }
  try {
    window.dispatchEvent(new CustomEvent(CONVERSATION_TITLES_EVENT));
  } catch {
    // Ambiente senza window (test): la notifica è solo per la UI.
  }
  return persisted;
}
