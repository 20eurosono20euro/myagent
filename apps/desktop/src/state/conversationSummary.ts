/**
 * Riepilogo vero in intestazione chat (pattern status Hermes,
 * riscritto): conta solo i messaggi caricati e le parole del testo
 * visibile, senza inventare totali lato server. Se la conversazione
 * sarà paginata, il totale dovrà arrivare dal backend: vedi
 * AGENT_COORDINATION.md.
 */

const WORD_PATTERN = /[\p{L}\p{N}]+(?:['’.-][\p{L}\p{N}]+)*/gu;

/** Parole nel testo visibile: punteggiatura e marcatori non contano. */
export function countWords(text: string): number {
  return text.match(WORD_PATTERN)?.length ?? 0;
}

/** Raggruppamento italiano come formatGrouped in Utilizzo: 1.234. */
function grouped(value: number): string {
  return String(Math.trunc(value)).replace(/\B(?=(\d{3})+(?!\d))/g, ".");
}

export interface ConversationSummary {
  messageCount: number;
  wordCount: number;
  actionCount: number;
  example: boolean;
}

/**
 * Etichetta compatta, es. «10 messaggi caricati · circa 320 parole ·
 * 2 azioni · esempio». Le azioni compaiono solo se esistono; il
 * marcatore esempio resta perché i numeri sono dati inventati.
 */
export function conversationSummaryLabel(summary: ConversationSummary): string {
  const parts = [
    summary.messageCount === 1
      ? "1 messaggio caricato"
      : `${grouped(summary.messageCount)} messaggi caricati`,
    summary.wordCount === 1
      ? "circa 1 parola"
      : `circa ${grouped(summary.wordCount)} parole`,
  ];
  if (summary.actionCount > 0) {
    parts.push(
      summary.actionCount === 1
        ? "1 azione"
        : `${grouped(summary.actionCount)} azioni`,
    );
  }
  if (summary.example) parts.push("esempio");
  return parts.join(" · ");
}
