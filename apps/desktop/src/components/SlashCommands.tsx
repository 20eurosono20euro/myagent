import { useEffect, useId, useMemo, useState } from "react";
import type { KeyboardEvent } from "react";
import { routes } from "../config/navigation";

/**
 * Comandi rapidi «/» nel composer (pattern slash palette, riscritto da zero).
 * Solo destinazioni reali dell'app: nessun comando che richieda il backend
 * (costo, compatta, esporta…) finché il contratto non lo supporta davvero.
 */
export interface SlashCommand {
  name: string;
  label: string;
  hint: string;
  route: string;
}

export const slashCommands: SlashCommand[] = [
  { name: "nuova", label: "Nuova conversazione", hint: "Inizia da zero", route: routes.home },
  { name: "conversazioni", label: "Conversazioni", hint: "Riprendi una conversazione", route: routes.conversations },
  { name: "provider", label: "Provider e chiavi", hint: "Chiavi e spesa", route: routes.providers },
  { name: "utilizzo", label: "Utilizzo e costi", hint: "Impostazioni", route: routes.settings },
  { name: "stato", label: "Stato e diagnostica", hint: "Impostazioni", route: routes.settingsStatus },
];

function normalize(text: string): string {
  return text
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "");
}

/** Query slash valida: «/» a inizio campo, senza spazi (un percorso o una
 * frazione nel testo non devono aprire la palette). */
export function slashQuery(value: string): string | null {
  const match = /^\/([\p{L}-]*)$/u.exec(value);
  return match ? normalize(match[1] ?? "") : null;
}

export function filterSlashCommands(query: string): SlashCommand[] {
  if (!query) return slashCommands;
  // Ranking: prima il prefisso del nome («/u» -> /utilizzo, non
  // «Nuova conversazione» che contiene una u), poi inizio parola
  // nell'etichetta, infine semplice contenimento. Senza, Invio
  // eseguiva la prima voce per semplice ordine di elenco.
  const rank = (command: SlashCommand): number => {
    if (command.name.startsWith(query)) return 0;
    const label = normalize(command.label);
    if (label.split(/\s+/).some((word) => word.startsWith(query))) return 1;
    return label.includes(query) ? 2 : 3;
  };
  return slashCommands
    .map((command, index) => ({ command, index, rank: rank(command) }))
    .filter((entry) => entry.rank < 3)
    .sort((a, b) => a.rank - b.rank || a.index - b.index)
    .map((entry) => entry.command);
}

export interface SlashPalette {
  open: boolean;
  /** true solo con opzioni da scegliere: a vuoto il composer non è espanso. */
  expanded: boolean;
  items: SlashCommand[];
  activeIndex: number;
  listId: string;
  activeDescendant: string | undefined;
  /** true se il tasto è stato consumato dalla palette. */
  handleKeyDown: (event: KeyboardEvent<HTMLTextAreaElement>) => boolean;
  /** La lista vive solo col focus nel composer: collegare alla textarea. */
  onFocus: () => void;
  onBlur: () => void;
  run: (command: SlashCommand) => void;
  setActiveIndex: (index: number) => void;
  /** true se l'ultima selezione è da tastiera: solo allora si scrolla. */
  activeFromKeyboard: boolean;
}

export function useSlashPalette(
  value: string,
  onRun: (command: SlashCommand) => void,
): SlashPalette {
  const listId = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const query = slashQuery(value);
  const items = useMemo(
    () => (query === null ? [] : filterSlashCommands(query)),
    [query],
  );
  const [activeIndex, setActiveIndex] = useState(0);
  const [activeFromKeyboard, setActiveFromKeyboard] = useState(true);
  const [dismissedFor, setDismissedFor] = useState<string | null>(null);
  const [focused, setFocused] = useState(false);

  // Cambiando query la selezione riparte dal primo risultato; Esc chiude
  // solo per il testo corrente, digitando ancora la palette riappare.
  useEffect(() => {
    setActiveIndex(0);
  }, [query]);

  // Esc chiude per il testo corrente; appena il testo cambia (anche
  // tornando poi allo stesso valore) la chiusura è dimenticata.
  useEffect(() => {
    setDismissedFor((current) => (current !== null && current !== value ? null : current));
  }, [value]);

  // Senza focus nel composer (altra vista, Trova aperta, bozza
  // ripristinata) la lista non deve restare appesa sopra la chat.
  const open = focused && query !== null && dismissedFor !== value;
  const clampedIndex = items.length === 0 ? 0 : Math.min(activeIndex, items.length - 1);

  function run(command: SlashCommand) {
    setDismissedFor(null);
    onRun(command);
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>): boolean {
    if (!open || event.nativeEvent.isComposing) return false;
    setActiveFromKeyboard(true);
    // Con Ctrl/Cmd/Alt frecce e Invio non sono della slash palette.
    if (event.ctrlKey || event.metaKey || event.altKey) return false;
    if (event.key === "Escape") {
      event.preventDefault();
      setDismissedFor(value);
      return true;
    }
    if (items.length === 0) return false;
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActiveIndex((clampedIndex + 1) % items.length);
      return true;
    }
    if (event.key === "ArrowUp") {
      event.preventDefault();
      setActiveIndex((clampedIndex - 1 + items.length) % items.length);
      return true;
    }
    if (event.key === "PageDown") {
      event.preventDefault();
      setActiveIndex(Math.min(clampedIndex + 5, items.length - 1));
      return true;
    }
    if (event.key === "PageUp") {
      event.preventDefault();
      setActiveIndex(Math.max(clampedIndex - 5, 0));
      return true;
    }
    // Solo Invio esegue: Tab sposta il focus al controllo successivo
    // (eseguirlo da Tab navigava e cancellava la bozza a sorpresa).
    if (event.key === "Enter" && !event.shiftKey) {
      const command = items[clampedIndex];
      if (!command) return false;
      event.preventDefault();
      run(command);
      return true;
    }
    return false;
  }

  return {
    open,
    expanded: open && items.length > 0,
    items,
    activeIndex: clampedIndex,
    listId: `slash-${listId}`,
    activeDescendant:
      open && items.length > 0 ? `slash-${listId}-${clampedIndex}` : undefined,
    handleKeyDown,
    onFocus: () => setFocused(true),
    onBlur: () => setFocused(false),
    run,
    // Da mouse niente scroll automatico: la lista scorrerebbe sotto
    // il cursore attivando a catena la voce successiva.
    setActiveIndex: (index: number) => {
      setActiveFromKeyboard(false);
      setActiveIndex(index);
    },
    activeFromKeyboard,
  };
}

export function SlashCommandList({ palette }: { palette: SlashPalette }) {
  // Con altezza limitata (landscape basso) la voce attiva deve restare
  // visibile mentre si naviga con le frecce.
  useEffect(() => {
    if (!palette.open || !palette.activeDescendant || !palette.activeFromKeyboard) return;
    document
      .getElementById(palette.activeDescendant)
      ?.scrollIntoView?.({ block: "nearest" });
  }, [palette.open, palette.activeDescendant, palette.activeFromKeyboard]);

  // Live region sempre montata (vuota a lista chiusa o con risultati):
  // montarla già piena rende l'annuncio inaffidabile. A vuoto niente
  // listbox con figlio non-option e il composer non risulta espanso.
  const empty = palette.open && palette.items.length === 0;
  return (
    <>
      <span className="sr-only" role="status">
        {empty ? "Nessun comando con questo nome." : ""}
      </span>
      {empty ? (
        <div className="slash-list">
          <p className="slash-list__empty" aria-hidden="true">
            Nessun comando con questo nome.
          </p>
        </div>
      ) : palette.open ? (
        <div className="slash-list" id={palette.listId} role="listbox" aria-label="Comandi rapidi">
          {palette.items.map((command, index) => (
          <button
            type="button"
            key={command.name}
            id={`${palette.listId}-${index}`}
            role="option"
            tabIndex={-1}
            aria-selected={index === palette.activeIndex}
            className={`slash-list__item${index === palette.activeIndex ? " is-active" : ""}`}
            // Pointer/mousedown non devono rubare il focus al composer:
            // su touch il blur precederebbe il click e la voce sparirebbe.
            onPointerDown={(event) => event.preventDefault()}
            onMouseDown={(event) => event.preventDefault()}
            onMouseEnter={() => palette.setActiveIndex(index)}
            onClick={() => palette.run(command)}
          >
            <span className="slash-list__name">/{command.name}</span>
            <span className="slash-list__label">{command.label}</span>
            <span className="slash-list__hint">{command.hint}</span>
          </button>
          ))}
        </div>
      ) : null}
    </>
  );
}
