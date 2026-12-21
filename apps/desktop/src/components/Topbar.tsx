import { Search } from "lucide-react";

interface TopbarProps {
  onOpenPalette: () => void;
  currentPage: string;
}

export function Topbar({ onOpenPalette, currentPage }: TopbarProps) {
  return (
    <header className="topbar">
      <nav className="topbar__crumb" aria-label="Percorso">
        <span className="topbar__crumb-current">{currentPage}</span>
      </nav>

      <div className="topbar__actions">
        <button
          type="button"
          className="command-trigger"
          onClick={onOpenPalette}
          aria-label="Cerca o esegui un comando"
        >
          <Search size={15} strokeWidth={1.8} aria-hidden="true" />
          <span className="command-trigger__label">Cerca</span>
          <kbd className="command-trigger__kbd">Ctrl K</kbd>
        </button>
      </div>
    </header>
  );
}
