/**
 * Conversazioni fissate (pattern cronologia DeepSeek/Hermes, riscritto):
 * gli id fissati sono salvati su questo dispositivo (localStorage) e la
 * sidebar li mostra in un gruppo «Fissate» sopra i gruppi per data,
 * senza duplicarli. La sincronizzazione tra dispositivi richiede il
 * campo `pinned` lato server: vedi AGENT_COORDINATION.md.
 */

export const PINNED_STORAGE_KEY = "myagent.conversazioni-fissate";
const STORAGE_KEY = PINNED_STORAGE_KEY;
const MAX_PINNED = 100;
const MAX_ID_LENGTH = 200;

/** Solo un array JSON di id stringa plausibili: valori manomessi scartati. */
export function parsePinnedIds(raw: string | null): string[] {
  if (!raw) return [];
  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    return [];
  }
  if (!Array.isArray(parsed)) return [];
  const ids: string[] = [];
  for (const value of parsed) {
    if (
      typeof value === "string" &&
      value.length > 0 &&
      value.length <= MAX_ID_LENGTH &&
      !ids.includes(value)
    ) {
      ids.push(value);
      if (ids.length >= MAX_PINNED) break;
    }
  }
  return ids;
}

/** Fissa in testa (più recente per prima) o sfissa; lista nuova, pura. */
export function togglePinnedId(ids: readonly string[], id: string): string[] {
  if (ids.includes(id)) return ids.filter((pinned) => pinned !== id);
  return [id, ...ids].slice(0, MAX_PINNED);
}

/**
 * Divide le conversazioni in fissate (nell'ordine in cui sono state
 * fissate, la più recente per prima) e resto (ordine originale).
 * Id fissati senza conversazione corrispondente sono ignorati.
 */
export function splitPinned<T extends { id: string }>(
  items: readonly T[],
  pinnedIds: readonly string[],
): { pinned: T[]; rest: T[] } {
  const byId = new Map(items.map((item) => [item.id, item]));
  const pinned: T[] = [];
  for (const id of pinnedIds) {
    const item = byId.get(id);
    if (item) pinned.push(item);
  }
  const pinnedSet = new Set(pinned.map((item) => item.id));
  return { pinned, rest: items.filter((item) => !pinnedSet.has(item.id)) };
}

function localStorageOrNull(): Storage | null {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

// Ultime fissate note in questa sessione: se lo storage non è
// scrivibile valgono solo in sessione, ma restano la verità per
// sidebar, palette ed export backup (leggere solo storage le
// perderebbe in silenzio).
let sessionPinnedIds: string[] | null = null;

export function rememberPinnedIds(ids: readonly string[]): void {
  sessionPinnedIds = [...ids];
}

export function loadPinnedIds(): string[] {
  if (sessionPinnedIds !== null) return [...sessionPinnedIds];
  try {
    return parsePinnedIds(localStorageOrNull()?.getItem(STORAGE_KEY) ?? null);
  } catch {
    return [];
  }
}

/** True se persistito; false = vale solo per questa sessione. */
export function savePinnedIds(ids: readonly string[]): boolean {
  rememberPinnedIds(ids);
  try {
    const storage = localStorageOrNull();
    if (!storage) return false;
    if (ids.length === 0) storage.removeItem(STORAGE_KEY);
    else storage.setItem(STORAGE_KEY, JSON.stringify(ids));
    return true;
  } catch {
    // Storage non disponibile: la scelta vale per questa sessione.
    return false;
  }
}
