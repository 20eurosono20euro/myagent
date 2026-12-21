import { useEffect, useMemo, useRef, useState } from "react";
import type { KeyboardEvent } from "react";
import type { LucideIcon } from "lucide-react";
import { ArrowDown, ArrowUp, CornerDownLeft, Search } from "lucide-react";

export interface PaletteCommand {
  id: string;
  label: string;
  group: string;
  hint: string;
  icon: LucideIcon;
  available: boolean;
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

  const filtered = useMemo(() => {
    const needle = query.trim().toLocaleLowerCase("it");
    if (!needle) return commands;
    return commands.filter((command) =>
      `${command.label} ${command.group} ${command.hint}`
        .toLocaleLowerCase("it")
        .includes(needle),
    );
  }, [commands, query]);

  useEffect(() => {
    if (!open) return;
    const opener = document.activeElement as HTMLElement | null;
    setQuery("");
    setActiveIndex(0);
    const timer = window.setTimeout(() => inputRef.current?.focus(), 0);
    return () => {
      window.clearTimeout(timer);
      if (opener?.isConnected) opener.focus();
    };
  }, [open]);

  useEffect(() => {
    setActiveIndex((current) => Math.min(current, Math.max(filtered.length - 1, 0)));
  }, [filtered.length]);

  const activeCommand = filtered[activeIndex];
  const activeOptionId = activeCommand
    ? `palette-option-${activeCommand.id}`
    : undefined;

  useEffect(() => {
    if (!activeOptionId) return;
    document
      .getElementById(activeOptionId)
      ?.scrollIntoView({ block: "nearest" });
  }, [activeOptionId]);

  if (!open) return null;

  function handleKeyDown(event: KeyboardEvent<HTMLDivElement>) {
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
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActiveIndex((index) => (index + 1) % filtered.length);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActiveIndex((index) => (index - 1 + filtered.length) % filtered.length);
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
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div
        className="palette"
        role="dialog"
        aria-modal="true"
        aria-label="Menu dei comandi"
        onKeyDown={handleKeyDown}
      >
        <div className="palette__search">
          <Search size={17} strokeWidth={1.8} aria-hidden="true" />
          <input
            ref={inputRef}
            value={query}
            onChange={(event) => {
              setQuery(event.target.value);
              setActiveIndex(0);
            }}
            placeholder="Cerca schermate e comandi…"
            aria-label="Cerca schermate e comandi"
            role="combobox"
            aria-expanded="true"
            aria-controls="palette-listbox"
            aria-autocomplete="list"
            aria-activedescendant={activeOptionId}
            autoComplete="off"
            spellCheck={false}
          />
          <kbd>Esc</kbd>
        </div>

        <div
          className="palette__list"
          id="palette-listbox"
          role="listbox"
          aria-label="Comandi disponibili"
        >
          {filtered.length === 0 ? (
            <p className="palette__empty">Nessun comando corrisponde alla ricerca.</p>
          ) : (
            filtered.map((command, index) => {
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
                  onMouseEnter={() => setActiveIndex(index)}
                  onMouseDown={(event) => event.preventDefault()}
                  onClick={() => onSelect(command.id)}
                >
                  <span className="palette__icon">
                    <Icon size={16} strokeWidth={1.8} aria-hidden="true" />
                  </span>
                  <span className="palette__copy">
                    <span className="palette__label">{command.label}</span>
                    <span className="palette__group">{command.group}</span>
                  </span>
                  <span className={`palette__hint${command.available ? "" : " is-planned"}`}>
                    {command.hint}
                  </span>
                </button>
              );
            })
          )}
        </div>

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
          <span className="palette__footer-note">
            In questa anteprima sono attive Panoramica, Conversazioni, Provider &amp; chiavi e Impostazioni &gt; Usage
          </span>
        </div>
      </div>
    </div>
  );
}
