import { Plus, Search } from "lucide-react";

interface TopbarProps {
  onOpenPalette: () => void;
  onNewTask: () => void;
  currentPage: string;
}

export function Topbar({ onOpenPalette, onNewTask, currentPage }: TopbarProps) {
  return (
    <header className="topbar">
      <nav className="topbar__crumb" aria-label="Percorso">
        <span className="topbar__crumb-muted">Workspace</span>
        <span className="topbar__crumb-sep" aria-hidden="true">
          /
        </span>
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

        <button
          type="button"
          className="icon-button"
          onClick={onNewTask}
          aria-label="Apri il composer per una nuova attività"
          title="Nuova attività"
        >
          <Plus size={18} strokeWidth={1.8} aria-hidden="true" />
        </button>
      </div>
    </header>
  );
}
