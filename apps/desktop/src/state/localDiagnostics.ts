/**
 * Diagnostica locale (pattern doctor Claw Code, riscritto): conteggi reali
 * dei dati che l'interfaccia tiene in sessione (bozze e storico prompt in
 * sessionStorage) e loro cancellazione esplicita. Nessun controllo finto:
 * i controlli sul server arriveranno con l'endpoint dedicato (vedi
 * AGENT_COORDINATION.md).
 */

import { PROMPT_HISTORY_KEY } from "./promptHistory";
import {
  readSessionCacheEntries,
  setSessionCacheRaw,
} from "./sessionDraft";
import { truncateGraphemes } from "./truncate";

const HOME_DRAFT_KEY = "myagent.bozza.home";
const CONVERSATION_DRAFT_PREFIX = "myagent.bozza.conversazione.";

export interface SessionDataSummary {
  /** Bozze salvate (Home + conversazioni). */
  drafts: number;
  /** Voci nello storico prompt di sessione. */
  historyEntries: number;
}

/**
 * Chiavi di sessione che appartengono a bozze/storico (mai altre).
 * Solo le forme note (Home, conversazione.<id>): una chiave futura
 * sotto lo stesso prefisso non deve essere contata né cancellata
 * senza mai comparire nell'elenco visto prima della conferma.
 */
export function isSessionDataKey(key: string): boolean {
  return (
    key === HOME_DRAFT_KEY ||
    (key.startsWith(CONVERSATION_DRAFT_PREFIX) &&
      key.length > CONVERSATION_DRAFT_PREFIX.length) ||
    key === PROMPT_HISTORY_KEY
  );
}

/** Una bozza conta solo se ha testo: la chiave Home esiste anche a
 * campo svuotato (opzioni persistite), ma non è una bozza da cancellare. */
export function draftHasContent(key: string, value: string): boolean {
  if (key === HOME_DRAFT_KEY) {
    try {
      const parsed = JSON.parse(value) as { goal?: unknown };
      return typeof parsed.goal === "string" && parsed.goal.trim().length > 0;
    } catch {
      return false;
    }
  }
  if (
    key.startsWith(CONVERSATION_DRAFT_PREFIX) &&
    key.length > CONVERSATION_DRAFT_PREFIX.length
  ) {
    return value.trim().length > 0;
  }
  return false;
}

export function summarizeSessionData(
  entries: Array<[string, string]>,
  historyEntries: number,
): SessionDataSummary {
  return {
    drafts: entries.filter(([key, value]) => draftHasContent(key, value)).length,
    historyEntries,
  };
}

function sessionStorageOrNull(): Storage | null {
  try {
    return window.sessionStorage;
  } catch {
    return null;
  }
}

export function readSessionDataEntries(): Array<[string, string]> {
  // Storage + cache di sessione (storage non scrivibile): la cache è
  // il valore corrente e vince su quello salvato.
  const entries = new Map<string, string>();
  const storage = sessionStorageOrNull();
  if (storage) {
    try {
      for (const key of Object.keys(storage).filter(isSessionDataKey)) {
        entries.set(key, storage.getItem(key) ?? "");
      }
    } catch {
      // Solo cache.
    }
  }
  for (const [key, value] of readSessionCacheEntries()) {
    if (isSessionDataKey(key)) entries.set(key, value);
  }
  return [...entries.entries()];
}

export function readSessionDataKeys(): string[] {
  return readSessionDataEntries().map(([key]) => key);
}

/**
 * Cancella solo ciò che il conteggio dichiara: bozze con testo e storico.
 * La chiave Home conserva permessi/opzioni: si svuota solo il testo
 * (`goal`), mai l'intera chiave in silenzio.
 */
export function clearSessionData(): number {
  const storage = sessionStorageOrNull();
  let removed = 0;
  for (const [key, raw] of readSessionDataEntries()) {
    if (key === "myagent.bozza.home") {
      if (!draftHasContent(key, raw)) continue;
      try {
        const parsed = JSON.parse(raw) as Record<string, unknown>;
        const cleared = JSON.stringify({ ...parsed, goal: "" });
        try {
          if (!storage) throw new Error("storage assente");
          storage.setItem(key, cleared);
          setSessionCacheRaw(key, null);
        } catch {
          // Cache svuotata: la bozza non ricompare.
          setSessionCacheRaw(key, cleared);
        }
        removed += 1;
      } catch {
        // JSON illeggibile: non dichiarato, non toccato.
      }
      continue;
    }
    if (key === PROMPT_HISTORY_KEY ? !raw.trim() : !draftHasContent(key, raw)) continue;
    try {
      if (!storage) throw new Error("storage assente");
      storage.removeItem(key);
      setSessionCacheRaw(key, null);
    } catch {
      // Tombstone: il valore salvato non deve risorgere.
      setSessionCacheRaw(key, "");
    }
    removed += 1;
  }
  return removed;
}

/** Una bozza di sessione con testo, per l'elenco in Impostazioni > Stato. */
export interface SessionDraft {
  key: string;
  kind: "home" | "conversazione";
  /** Id conversazione (solo kind conversazione), come salvato nella chiave. */
  conversationId?: string;
  text: string;
  /** Prima riga non vuota, spazi compattati, troncata a 120 caratteri. */
  preview: string;
  chars: number;
}

function draftText(key: string, value: string): string | null {
  if (key === HOME_DRAFT_KEY) {
    try {
      const parsed = JSON.parse(value) as { goal?: unknown };
      return typeof parsed.goal === "string" ? parsed.goal : null;
    } catch {
      return null;
    }
  }
  if (
    key.startsWith(CONVERSATION_DRAFT_PREFIX) &&
    key.length > CONVERSATION_DRAFT_PREFIX.length
  ) {
    return value;
  }
  return null;
}

function draftPreview(text: string): string {
  const firstLine =
    text
      .split("\n")
      .map((line) => line.trim().replace(/\s+/g, " "))
      .find((line) => line.length > 0) ?? "";
  return truncateGraphemes(firstLine, 120);
}

/**
 * Elenco bozze con testo (pattern sessioni ripristinabili Hermes/Claw
 * Code, riscritto): Home prima, poi le conversazioni nell'ordine delle
 * chiavi. Bozze vuote o chiavi ignote non compaiono.
 */
export function listSessionDrafts(
  entries: Array<[string, string]>,
): SessionDraft[] {
  const drafts: SessionDraft[] = [];
  for (const [key, value] of entries) {
    const text = draftText(key, value);
    if (text === null || text.trim().length === 0) continue;
    const base = { key, text, preview: draftPreview(text), chars: text.length };
    if (key === HOME_DRAFT_KEY) {
      drafts.unshift({ ...base, kind: "home" });
    } else {
      drafts.push({
        ...base,
        kind: "conversazione",
        conversationId: key.slice(CONVERSATION_DRAFT_PREFIX.length),
      });
    }
  }
  return drafts;
}

/**
 * Elimina una singola bozza: per la Home svuota solo il testo e conserva
 * permessi/opzioni, come la cancellazione totale. Ritorna vero solo se
 * la bozza non è più presente dopo l'operazione.
 */
export function deleteSessionDraft(key: string): boolean {
  // Stessa fonte dell'elenco: storage + cache di sessione (la cache
  // vince). Una bozza solo in cache deve sparire davvero, e una
  // rimozione che lo storage rifiuta resta mascherata dalla cache.
  const raw = new Map(readSessionDataEntries()).get(key);
  if (raw === undefined || !draftHasContent(key, raw)) return false;
  const storage = sessionStorageOrNull();
  try {
    if (key === HOME_DRAFT_KEY) {
      const parsed = JSON.parse(raw) as Record<string, unknown>;
      const cleared = JSON.stringify({ ...parsed, goal: "" });
      try {
        if (!storage) throw new Error("storage assente");
        storage.setItem(key, cleared);
        setSessionCacheRaw(key, null);
      } catch {
        setSessionCacheRaw(key, cleared);
      }
    } else if (
      key.startsWith(CONVERSATION_DRAFT_PREFIX) &&
      key.length > CONVERSATION_DRAFT_PREFIX.length
    ) {
      try {
        if (!storage) throw new Error("storage assente");
        storage.removeItem(key);
        setSessionCacheRaw(key, null);
      } catch {
        // Tombstone in cache: il valore salvato non deve risorgere
        // nell'elenco unificato.
        setSessionCacheRaw(key, "");
      }
    } else {
      return false;
    }
  } catch {
    return false;
  }
  const after = new Map(readSessionDataEntries()).get(key);
  return after === undefined || !draftHasContent(key, after);
}
