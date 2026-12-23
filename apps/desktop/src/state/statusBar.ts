import type { DataSource } from "../config/dataSource";

/**
 * Etichette della barra di stato inferiore (pattern Hermes): solo stato
 * vero e verificabile in locale. Modello, contesto, costi e approvazioni
 * non compaiono finché il backend non li dichiara: niente numeri inventati.
 */
export function conversationsStatusLabel(
  source: DataSource,
  // null: conteggio non noto (sorgente live non ancora letta dal
  // server): dichiararlo, mai mostrarlo come zero.
  conversationCount: number | null,
): string {
  if (source === "esempio") {
    return conversationCount === 1
      ? "1 conversazione di esempio"
      : `${conversationCount ?? 0} conversazioni di esempio`;
  }
  if (source === "live") {
    if (conversationCount === null) {
      return "Conversazioni: conteggio non disponibile";
    }
    return conversationCount === 1
      ? "1 conversazione"
      : `${conversationCount} conversazioni`;
  }
  return "Nessuna conversazione";
}
