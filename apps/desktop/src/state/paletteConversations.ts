import { groupConversationsByDate } from "./conversationGroups";
import { parseMessageBlocks, visibleMessageText } from "./messageBlocks";
import { splitPinned } from "./pinnedConversations";
import { truncateGraphemes } from "./truncate";

/**
 * Voci conversazione per la palette Ctrl/Cmd+K (pattern ricerca sessioni
 * Hermes/DeepSeek, riscritto): titolo cercabile insieme al testo dei
 * messaggi caricati, raggruppate per data come la cronologia in sidebar.
 * Funzione pura: oggi alimenta solo le conversazioni di esempio marcate;
 * con l'elenco reale del backend serviranno gli stessi campi (id, titolo,
 * updated_at, testo o snippet di ricerca lato server).
 */

export interface PaletteConversationSource {
  id: string;
  title: string;
  updatedAt: string;
  messages: ReadonlyArray<{ role: string; text: string }>;
}

export interface PaletteConversationEntry {
  /** Id comando palette: `conversation:<id conversazione>`. */
  id: string;
  label: string;
  /** Prima richiesta dell'utente, troncata: spiega perché la voce è qui. */
  hint: string;
  /** Intestazione gruppo nella palette, es. «Conversazioni di esempio · Oggi». */
  group: string;
  /** Testo cercabile oltre a etichetta e hint: tutti i messaggi caricati. */
  searchText: string;
}

const HINT_MAX = 90;

/** Testo come si vede in chat: marcatori Markdown fuori da hint e ricerca. */
function visibleText(text: string): string {
  return visibleMessageText(parseMessageBlocks(text));
}

function firstUserHint(source: PaletteConversationSource): string {
  const first = source.messages.find((message) => message.role === "user");
  const text = visibleText(first?.text ?? "").replace(/\s+/g, " ").trim();
  return truncateGraphemes(text, HINT_MAX);
}

export function paletteConversationEntries(
  sources: readonly PaletteConversationSource[],
  groupPrefix: string,
  now: Date = new Date(),
  pinnedIds: readonly string[] = [],
): PaletteConversationEntry[] {
  const entry = (
    source: PaletteConversationSource,
    groupLabel: string,
  ): PaletteConversationEntry => ({
    id: `conversation:${source.id}`,
    label: source.title,
    hint: firstUserHint(source),
    group: `${groupPrefix} · ${groupLabel}`,
    searchText: source.messages.map((message) => visibleText(message.text)).join(" "),
  });
  // Stesso ordine della sidebar: fissate in cima, mai duplicate.
  const { pinned, rest } = splitPinned(sources, pinnedIds);
  return [
    ...pinned.map((source) => entry(source, "Fissate")),
    ...groupConversationsByDate(rest, now).flatMap((group) =>
      group.items.map((source) => entry(source, group.label)),
    ),
  ];
}
