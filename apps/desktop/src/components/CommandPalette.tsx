import { useEffect, useMemo, useRef, useState } from "react";
import type { KeyboardEvent } from "react";
import type { LucideIcon } from "lucide-react";
import { ArrowDown, ArrowUp, CornerDownLeft, Search } from "lucide-react";
import { isElementVisible } from "../state/domVisibility";

export interface PaletteCommand {
  id: string;
  label: string;
  hint: string;
  icon: LucideIcon;
  /** Intestazione di gruppo (es. «Schermate», «Conversazioni di esempio · Oggi»). */
  group?: string;
  /** Testo cercabile oltre a etichetta e hint (es. messaggi di una conversazione). */
  searchText?: string;
}

function normalizeForSearch(text: string): string {
  return text
    .toLocaleLowerCase("it")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "");
}

interface PaletteGroup {
  label: string | null;
  items: Array<{ command: PaletteCommand; index: number }>;
}

/** Raggruppa le voci filtrate per intestazione, conservando l'indice globale
 * usato da frecce e aria-activedescendant. */
function groupedFiltered(filtered: PaletteCommand[]): PaletteGroup[] {
  const groups: PaletteGroup[] = [];
  filtered.forEach((command, index) => {
    const label = command.group ?? null;
    const last = groups[groups.length - 1];
    if (last && last.label === label) {
      last.items.push({ command, index });
    } else {
      groups.push({ label, items: [{ command, index }] });
    }
  });
  return groups;
}

interface CommandPaletteProps {
  open: boolean;
  commands: PaletteCommand[];
  onClose: () => void;
  onSelect: (id: string) => void;
}

export function CommandPalette({ open, commands, onClose, onSelect }: CommandPaletteProps) {
  const [query, setQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  // Lo scroll della voce attiva serve alla navigazione da tastiera:
  // da mouse farebbe scorrere la lista sotto il cursore, attivando
  // a catena la voce successiva.
  const activeFromKeyboardRef = useRef(true);
  // Dopo la digitazione la lista si riordina sotto il mouse fermo:
  // l'hover sintetico non deve rubare la voce attiva alla tastiera
  // finché il mouse non si muove davvero.
  const suppressHoverRef = useRef(false);

  const filtered = useMemo(() => {
    // Ricerca per parole, senza accenti: «utilizzo costi» trova
    // Impostazioni («Utilizzo e costi») e «chiavi provider» trova Provider,
    // anche se le parole non sono adiacenti o nell'ordine dell'etichetta.
    const words = normalizeForSearch(query).split(/\s+/).filter(Boolean);
    if (words.length === 0) return commands;
    return commands.filter((command) => {
      const haystack = normalizeForSearch(
        `${command.label} ${command.hint} ${command.group ?? ""} ${command.searchText ?? ""}`,
      );
      return words.every((word) => haystack.includes(word));
    });
  }, [commands, query]);

  useEffect(() => {
    if (!open) {
      // Azzeramento alla chiusura: alla riapertura niente frame con la
      // ricerca e i risultati della volta precedente.
      setQuery("");
      setActiveIndex(0);
      return;
    }
    const opener = document.activeElement as HTMLElement | null;
    const timer = window.setTimeout(() => inputRef.current?.focus(), 0);
    return () => {
      window.clearTimeout(timer);
      // L'opener può essere diventato nascosto (resize): focus a main.
      if (opener?.isConnected && isElementVisible(opener)) {
        opener.focus();
      } else {
        document.getElementById("main-content")?.focus();
      }
    };
  }, [open]);

  useEffect(() => {
    setActiveIndex((current) => Math.min(current, Math.max(filtered.length - 1, 0)));
  }, [filtered.length]);

  // Intestazioni solo quando distinguono davvero qualcosa: con le sole
  // schermate (esempi spenti) sarebbero rumore.
  // Il marcatore «di esempio» non deve sparire filtrando a un solo
  // gruppo: dati inventati vanno dichiarati anche da soli.
  const showGroupLabels =
    new Set(filtered.map((command) => command.group ?? "")).size > 1 ||
    filtered.some((command) => (command.group ?? "").includes("esempio"));
  // Senza esempi non ci sono conversazioni cercabili: l'etichetta non
  // deve promettere risultati che la palette non può dare.
  const hasConversations = commands.some((command) =>
    command.id.startsWith("conversation:"),
  );
  const activeCommand = filtered[activeIndex];
  const activeOptionId = activeCommand ? `palette-option-${activeCommand.id}` : undefined;

  useEffect(() => {
    if (!activeOptionId || !activeFromKeyboardRef.current) return;
    document.getElementById(activeOptionId)?.scrollIntoView?.({ block: "nearest" });
  }, [activeOptionId]);

  if (!open) return null;

  function handleKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    // Durante la composizione IME (es. accenti, CJK) Invio e frecce servono
    // a confermare/scegliere il candidato: non devono aprire voci né
    // spostare la selezione della palette.
    if (event.nativeEvent.isComposing) return;
    // Ctrl/Cmd/Alt+Invio o frecce non aprono né spostano la selezione
    // (Ctrl+K resta gestito dalla shell per chiudere).
    if ((event.ctrlKey || event.metaKey || event.altKey) && event.key !== "Escape") return;
    if (event.key === "Tab") {
      event.preventDefault();
      inputRef.current?.focus();
      return;
    }
    if (event.key === "Escape") {
      event.preventDefault();
      onClose();
      return;
    }
    if (filtered.length === 0) return;
    activeFromKeyboardRef.current = true;
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActiveIndex((index) => (index + 1) % filtered.length);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActiveIndex((index) => (index - 1 + filtered.length) % filtered.length);
    } else if (event.key === "PageDown") {
      event.preventDefault();
      setActiveIndex((index) => Math.min(index + 5, filtered.length - 1));
    } else if (event.key === "PageUp") {
      event.preventDefault();
      setActiveIndex((index) => Math.max(index - 5, 0));
    } else if (event.key === "Home" && query === "") {
      // Con testo nella ricerca Home/End restano del campo (caret a
      // inizio/fine); a query vuota saltano alla prima/ultima voce.
      event.preventDefault();
      setActiveIndex(0);
    } else if (event.key === "End" && query === "") {
      event.preventDefault();
      setActiveIndex(filtered.length - 1);
    } else if (event.key === "Enter") {
      event.preventDefault();
      const command = filtered[activeIndex];
      if (command) onSelect(command.id);
    }
  }

  return (
    <div
      className="overlay overlay--palette"
      role="presentation"
      onMouseDown={(event) => {
        // Solo il backdrop: dentro la palette il mousedown deve poter
        // posizionare il cursore e selezionare il testo cercato.
        if (event.target === event.currentTarget) {
          event.preventDefault();
          onClose();
          return;
        }
        // Clic dentro la modale fuori dal campo (footer, intestazioni):
        // senza, il focus cade su <body> e la tastiera muore. Niente
        // preventDefault: la scrollbar della lista deve funzionare.
        const target = event.target as HTMLElement;
        if (!target.closest("button, input")) {
          window.requestAnimationFrame(() => inputRef.current?.focus());
        }
      }}
    >
      <div
        className="palette"
        role="dialog"
        aria-modal="true"
        aria-label="Menu dei comandi"
        onKeyDown={handleKeyDown}
        onMouseMove={() => {
          suppressHoverRef.current = false;
        }}
      >
        <div className="palette__search">
          <Search size={16} strokeWidth={1.8} aria-hidden="true" />
          <input
            ref={inputRef}
            value={query}
            onChange={(event) => {
              // Digitare è tastiera: la prima voce attiva deve
              // tornare in vista anche dopo un hover in fondo.
              activeFromKeyboardRef.current = true;
              suppressHoverRef.current = true;
              setQuery(event.target.value);
              setActiveIndex(0);
            }}
            placeholder={
              hasConversations
                ? "Cerca una schermata, un comando o una conversazione…"
                : "Cerca una schermata o un comando…"
            }
            aria-label={
              hasConversations
                ? "Cerca schermate, comandi e conversazioni"
                : "Cerca schermate e comandi"
            }
            role="combobox"
            aria-expanded={filtered.length > 0}
            aria-controls={filtered.length > 0 ? "palette-listbox" : undefined}
            aria-autocomplete="list"
            aria-activedescendant={activeOptionId}
            autoComplete="off"
            spellCheck={false}
          />
          <kbd>Esc</kbd>
        </div>

        {/* Live region sempre montata (vuota): montarla già piena
            rende l'annuncio inaffidabile con diversi screen reader. */}
        <span className="sr-only" role="status">
          {filtered.length === 0
            ? `Nessun risultato per «${query.trim()}».`
            : ""}
        </span>
        {filtered.length === 0 ? (
          <p className="palette__empty" aria-hidden="true">
            Nessun risultato per «{query.trim()}».
          </p>
        ) : (
          <div
            className="palette__list"
            id="palette-listbox"
            role="listbox"
            aria-label="Comandi disponibili"
          >
            {groupedFiltered(filtered).map((group) => (
              <div
                key={group.label ?? "senza-gruppo"}
                role={group.label && showGroupLabels ? "group" : undefined}
                aria-label={group.label && showGroupLabels ? group.label : undefined}
                className="palette__group"
              >
                {group.label && showGroupLabels ? (
                  <p className="palette__group-label" aria-hidden="true">
                    {group.label}
                  </p>
                ) : null}
                {group.items.map(({ command, index }) => {
                  const Icon = command.icon;
                  const active = index === activeIndex;
                  return (
                    <button
                      key={command.id}
                      id={`palette-option-${command.id}`}
                      type="button"
                      role="option"
                      aria-selected={active}
                      tabIndex={-1}
                      className={`palette__item${active ? " is-active" : ""}`}
                      onMouseEnter={() => {
                        if (suppressHoverRef.current) return;
                        activeFromKeyboardRef.current = false;
                        setActiveIndex(index);
                      }}
                      onMouseDown={(event) => event.preventDefault()}
                      onClick={() => onSelect(command.id)}
                    >
                      <span className="palette__icon">
                        <Icon size={16} strokeWidth={1.8} aria-hidden="true" />
                      </span>
                      <span className="palette__label">{command.label}</span>
                      <span className="palette__hint">{command.hint}</span>
                    </button>
                  );
                })}
              </div>
            ))}
          </div>
        )}

        <div className="palette__footer">
          <span>
            <ArrowUp size={12} strokeWidth={1.8} aria-hidden="true" />
            <ArrowDown size={12} strokeWidth={1.8} aria-hidden="true" />
            naviga
          </span>
          <span>
            <CornerDownLeft size={12} strokeWidth={1.8} aria-hidden="true" />
            apri
          </span>
          <span>
            <kbd>Esc</kbd>
            chiudi
          </span>
        </div>
      </div>
    </div>
  );
}
