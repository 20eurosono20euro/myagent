/**
 * Backup locale delle preferenze (pattern export/import Claw Code,
 * riscritto): un file JSON con le sole scelte salvate su questo
 * dispositivo — aspetto, conversazioni fissate, titoli rinominati,
 * guida iniziale nascosta.
 * Nessun dato personale, nessuna chiave, nessuna bozza: bozze e storico
 * restano di sessione e non entrano nel file. L'importazione valida tutto
 * prima di applicare alcunché: un file rotto o estraneo non cambia nulla.
 * La sincronizzazione tra dispositivi richiede preferenze lato server:
 * vedi AGENT_COORDINATION.md.
 */

import {
  parseDisplayPrefs,
  type DisplayPrefs,
} from "./displayPrefs";
import { parsePinnedIds } from "./pinnedConversations";
import {
  parseConversationTitles,
  type ConversationTitles,
} from "./conversationTitles";

export const PREFS_BACKUP_KIND = "preferenze-locali";
export const PREFS_BACKUP_VERSION = 1;
/** Oltre questa taglia il file non è un backup di preferenze: rifiutato. */
export const PREFS_BACKUP_MAX_BYTES = 64 * 1024;

export interface PrefsBackup {
  app: "myagent";
  kind: typeof PREFS_BACKUP_KIND;
  version: typeof PREFS_BACKUP_VERSION;
  exportedAt: string;
  prefs: DisplayPrefs;
  pinnedIds: string[];
  conversationTitles: ConversationTitles;
  guideDismissed: boolean;
}

export type PrefsBackupParse =
  | { ok: true; backup: PrefsBackup }
  | { ok: false; reason: string };

export function buildPrefsBackup(
  prefs: DisplayPrefs,
  pinnedIds: string[],
  guideDismissed: boolean,
  now: Date,
  conversationTitles: ConversationTitles = {},
): PrefsBackup {
  return {
    app: "myagent",
    kind: PREFS_BACKUP_KIND,
    version: PREFS_BACKUP_VERSION,
    exportedAt: now.toISOString(),
    prefs: { ...prefs },
    pinnedIds: [...pinnedIds],
    conversationTitles: { ...conversationTitles },
    guideDismissed,
  };
}

export function serializePrefsBackup(backup: PrefsBackup): string {
  return `${JSON.stringify(backup, null, 2)}\n`;
}

export function prefsBackupFilename(now: Date): string {
  const pad = (value: number) => String(value).padStart(2, "0");
  const date = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
  return `myagent-preferenze-${date}.json`;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/**
 * Valida un file di backup senza applicarlo. I valori di aspetto e le
 * fissate passano dai parser esistenti (valori ignoti scartati verso i
 * predefiniti), ma struttura, tipo e versione devono essere esatti:
 * un JSON qualunque non deve azzerare le preferenze in silenzio.
 */
export function parsePrefsBackup(raw: string): PrefsBackupParse {
  if (raw.length > PREFS_BACKUP_MAX_BYTES) {
    return { ok: false, reason: "il file è troppo grande per essere un backup di preferenze" };
  }
  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    return { ok: false, reason: "il file non è JSON valido" };
  }
  if (!isRecord(parsed)) {
    return { ok: false, reason: "il file non contiene un backup di preferenze" };
  }
  if (parsed.app !== "myagent" || parsed.kind !== PREFS_BACKUP_KIND) {
    return { ok: false, reason: "il file non è un backup di preferenze di Myagent" };
  }
  if (parsed.version !== PREFS_BACKUP_VERSION) {
    // Versione citata troncata: una stringa enorme nel file non deve
    // finire intera nel feedback (overflow, lettura impossibile).
    const shown = [...String(parsed.version)].slice(0, 20).join("");
    const truncated =
      String(parsed.version).length > shown.length ? `${shown}…` : shown;
    return {
      ok: false,
      reason: `versione del backup non supportata (${truncated})`,
    };
  }
  if (!isRecord(parsed.prefs)) {
    return { ok: false, reason: "nel backup mancano le preferenze di aspetto" };
  }
  if (!Array.isArray(parsed.pinnedIds)) {
    return { ok: false, reason: "nel backup manca l'elenco delle conversazioni fissate" };
  }
  // Campo aggiunto dopo la prima versione: i backup vecchi non lo
  // hanno (titoli vuoti), ma se c'è deve essere una mappa.
  if (
    parsed.conversationTitles !== undefined &&
    !isRecord(parsed.conversationTitles)
  ) {
    return { ok: false, reason: "nel backup i titoli rinominati non sono validi" };
  }
  if (typeof parsed.guideDismissed !== "boolean") {
    return { ok: false, reason: "nel backup manca lo stato della guida iniziale" };
  }
  return {
    ok: true,
    backup: {
      app: "myagent",
      kind: PREFS_BACKUP_KIND,
      version: PREFS_BACKUP_VERSION,
      exportedAt:
        typeof parsed.exportedAt === "string" ? parsed.exportedAt : "",
      prefs: parseDisplayPrefs(JSON.stringify(parsed.prefs)),
      pinnedIds: parsePinnedIds(JSON.stringify(parsed.pinnedIds)),
      conversationTitles: parseConversationTitles(
        JSON.stringify(parsed.conversationTitles ?? {}),
      ),
      guideDismissed: parsed.guideDismissed,
    },
  };
}
