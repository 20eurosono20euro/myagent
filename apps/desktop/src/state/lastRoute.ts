/**
 * Riapertura dove si era rimasti (pattern sessioni ripristinabili
 * Hermes/Claw Code, riscritto): l'ultima vista valida resta salvata su
 * questo dispositivo e al riavvio senza indirizzo esplicito si torna lì.
 * Solo il percorso, nessun contenuto; una conversazione si riapre solo se
 * è ancora tra quelle disponibili, altrimenti si parte dalla Home invece
 * di mostrare una pagina non trovata per un dato stantio.
 */

const STORAGE_KEY = "myagent.ultima-vista";

/** Solo rotte che esistono davvero, come in App.routeFromHash. */
const KNOWN_ROUTE =
  /^#\/(providers|settings(\/(usage|stato))?|conversations(\/([A-Za-z0-9._~%-]+))?)?$/;

/** Toglie query e frammento secondario: #/settings/stato?x=1 è Stato. */
export function normalizeHashRoute(hash: string): string {
  if (!hash.startsWith("#")) return hash.split(/[?#]/)[0] ?? "";
  return `#${hash.slice(1).split(/[?#]/)[0] ?? ""}`;
}

export function isKnownRoute(hash: string): boolean {
  return KNOWN_ROUTE.test(hash);
}

/** Valida un valore salvato: percorsi ignoti o manomessi si scartano. */
export function parseSavedRoute(raw: string | null): string | null {
  if (!raw || !isKnownRoute(raw)) return null;
  return raw;
}

/**
 * Decide se ripristinare: mai sopra un indirizzo esplicito (link aperto,
 * ricarica su una vista), mai verso la Home (è già il punto di partenza),
 * mai verso una conversazione non più disponibile.
 */
export function decideRestore(
  currentHash: string,
  savedRaw: string | null,
  availableConversationIds: readonly string[],
): string | null {
  if (currentHash !== "" && currentHash !== "#" && currentHash !== "#main-content") {
    return null;
  }
  const saved = parseSavedRoute(savedRaw);
  if (!saved || saved === "#/") return null;
  const encodedId = /^#\/conversations\/([A-Za-z0-9._~%-]+)$/.exec(saved)?.[1];
  let conversationId = encodedId;
  if (encodedId) {
    try {
      conversationId = decodeURIComponent(encodedId);
    } catch {
      return null;
    }
  }
  if (conversationId && !availableConversationIds.includes(conversationId)) {
    return null;
  }
  return saved;
}

function localStorageOrNull(): Storage | null {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

export function loadLastRoute(): string | null {
  try {
    return parseSavedRoute(localStorageOrNull()?.getItem(STORAGE_KEY) ?? null);
  } catch {
    return null;
  }
}

export function saveLastRoute(hash: string): void {
  const normalized = hash === "" || hash === "#" ? "#/" : normalizeHashRoute(hash);
  if (!isKnownRoute(normalized)) return;
  try {
    localStorageOrNull()?.setItem(STORAGE_KEY, normalized);
  } catch {
    // Storage non disponibile: al riavvio si parte dalla Home.
  }
}

export function clearLastRoute(): void {
  try {
    localStorageOrNull()?.removeItem(STORAGE_KEY);
  } catch {
    // Niente da cancellare se lo storage non è accessibile.
  }
}
