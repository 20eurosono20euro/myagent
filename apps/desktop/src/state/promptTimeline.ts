/**
 * Timeline dei prompt nelle conversazioni lunghe (pattern Hermes, riscritto
 * da zero): un marker per ogni messaggio utente già caricato, clic per
 * saltare al messaggio. Solo messaggi reali/caricati (o esempi marcati):
 * nessun marker inventato per messaggi non ancora paginati.
 */

import { truncateGraphemes } from "./truncate";
import { parseMessageBlocks, visibleMessageText } from "./messageBlocks";

/** Sotto questa soglia la rail non serve: il thread si legge scorrendo. */
export const PROMPT_TIMELINE_MIN = 3;

const PREVIEW_MAX_LENGTH = 64;

export interface PromptMarker {
  /** Id stabile del messaggio utente a cui il marker salta. */
  id: string;
  /** Posizione tra i prompt utente, da 1. */
  index: number;
  /** Anteprima troncata per tooltip ed etichetta accessibile. */
  preview: string;
}

interface TimelineMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
}

/**
 * Anteprima su una riga come si legge a schermo (niente Markdown
 * grezzo negli aria-label), spazi collassati, troncata con ellissi.
 * Se il visibile è vuoto (solo separatore) ripiega sul testo grezzo.
 */
export function promptPreview(text: string): string {
  const visible = visibleMessageText(parseMessageBlocks(text));
  const singleLine = (visible.trim() ? visible : text)
    .replace(/\s+/g, " ")
    .trim();
  return truncateGraphemes(singleLine, PREVIEW_MAX_LENGTH);
}

export function promptMarkers(messages: TimelineMessage[]): PromptMarker[] {
  return messages
    .filter((message) => message.role === "user")
    .map((message, position) => ({
      id: message.id,
      index: position + 1,
      preview: promptPreview(message.text),
    }));
}

export function showPromptTimeline(messages: TimelineMessage[]): boolean {
  return promptMarkers(messages).length >= PROMPT_TIMELINE_MIN;
}

/**
 * Indice (da 0) del prompt «corrente» in base allo scroll: l'ultimo prompt
 * il cui inizio è sopra la linea di lettura (un terzo del viewport del
 * thread). Prima del primo prompt resta attivo il primo.
 */
export function activePromptIndex(
  offsets: number[],
  scrollTop: number,
  viewportHeight: number,
): number {
  if (offsets.length === 0) return -1;
  const readingLine = scrollTop + viewportHeight / 3;
  let active = 0;
  for (let index = 0; index < offsets.length; index += 1) {
    if ((offsets[index] ?? Infinity) <= readingLine) active = index;
  }
  return active;
}
