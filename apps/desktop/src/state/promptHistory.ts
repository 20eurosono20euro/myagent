import { useRef, useState } from "react";
import type { KeyboardEvent } from "react";
import { readSessionJson, writeSessionJson } from "./sessionDraft";

/**
 * Storico prompt di sessione (pattern Hermes: frecce su/giù a composer
 * vuoto). Solo sessionStorage, mai localStorage: i prompt tentati in questa
 * sessione non sopravvivono alla chiusura e non toccano il server. Quando
 * l'invio sarà collegato, lo storico lato server dovrà sostituire questo.
 */
export const PROMPT_HISTORY_KEY = "myagent.storico-prompt";
export const PROMPT_HISTORY_MAX = 50;
const PROMPT_MAX_LENGTH = 4000;

/** Tronca al limite senza spezzare una coppia surrogata (emoji a cavallo). */
function truncatePrompt(text: string): string {
  const sliced = text.slice(0, PROMPT_MAX_LENGTH);
  const last = sliced.charCodeAt(sliced.length - 1);
  return last >= 0xd800 && last <= 0xdbff ? sliced.slice(0, -1) : sliced;
}

export function readPromptHistory(): string[] {
  const stored = readSessionJson(PROMPT_HISTORY_KEY);
  if (!Array.isArray(stored)) return [];
  return stored
    .filter((item): item is string => typeof item === "string" && item.trim().length > 0)
    .map((item) => truncatePrompt(item))
    .slice(-PROMPT_HISTORY_MAX);
}

/** Aggiunge in fondo (più recente ultimo); niente vuoti né doppioni consecutivi. */
export function appendPromptHistory(entries: string[], text: string): string[] {
  // Senza spazi ai bordi: il richiamo non deve reinserire indentazione
  // accidentale, e «ciao» / « ciao » sono lo stesso prompt.
  const value = truncatePrompt(text.trim());
  if (!value || entries[entries.length - 1]?.trim() === value) return entries;
  return [...entries, value].slice(-PROMPT_HISTORY_MAX);
}

export function recordPrompt(text: string): string[] {
  const next = appendPromptHistory(readPromptHistory(), text);
  writeSessionJson(PROMPT_HISTORY_KEY, next);
  return next;
}

export interface PromptHistoryNav {
  /** true se la freccia è stata consumata dallo storico. */
  handleKeyDown: (event: KeyboardEvent<HTMLTextAreaElement>) => boolean;
  /** Da chiamare a ogni modifica manuale e al cambio conversazione. */
  reset: () => void;
}

/**
 * Navigazione storico senza sequestrare l'editing: si entra solo con
 * freccia su a composer vuoto; finché si naviga, su/giù scorrono le voci
 * (giù oltre la più recente torna al campo vuoto). Qualsiasi modifica
 * manuale chiama reset() e le frecce tornano al caret, anche su più righe.
 */
export function usePromptHistory(
  entries: string[],
  value: string,
  apply: (next: string) => void,
  // Forma che il campo mostra davvero dopo apply (es. troncata al
  // limite composer): la navigazione resta valida su quella forma.
  appliedForm: (text: string) => string = (text) => text,
): PromptHistoryNav {
  const [index, setIndex] = useState<number | null>(null);
  const entriesRef = useRef(entries);
  entriesRef.current = entries;

  function show(event: KeyboardEvent<HTMLTextAreaElement>, nextIndex: number | null) {
    setIndex(nextIndex);
    const text = nextIndex === null ? "" : (entriesRef.current[nextIndex] ?? "");
    apply(text);
    const shown = appliedForm(text);
    const target = event.currentTarget;
    // Caret in fondo al testo richiamato, dopo il re-render controllato.
    requestAnimationFrame(() => {
      try {
        target.setSelectionRange(shown.length, shown.length);
      } catch {
        // Campo smontato nel frattempo: niente da posizionare.
      }
    });
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>): boolean {
    if (event.nativeEvent.isComposing) return false;
    if (event.metaKey || event.ctrlKey || event.altKey || event.shiftKey) return false;
    const list = entriesRef.current;
    // Indice valido solo se il campo mostra ancora quella voce: cambio
    // conversazione, comando slash o modifica manuale lo invalidano anche
    // senza reset() esplicito.
    const current =
      index !== null && list[index] !== undefined && appliedForm(list[index]) === value
        ? index
        : null;
    if (event.key === "ArrowUp") {
      if (list.length === 0) return false;
      if (current === null && value !== "") return false;
      event.preventDefault();
      show(event, current === null ? list.length - 1 : Math.max(0, current - 1));
      return true;
    }
    if (event.key === "ArrowDown") {
      if (current === null) return false;
      event.preventDefault();
      show(event, current >= list.length - 1 ? null : current + 1);
      return true;
    }
    return false;
  }

  return { handleKeyDown, reset: () => setIndex(null) };
}
