import { Plus, Radio, Search } from "lucide-react";
import { brand } from "../config/brand";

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
          <span className="command-trigger__label">Cerca o esegui un comando</span>
          <kbd className="command-trigger__kbd">Ctrl K</kbd>
        </button>

        <span className="preview-pill" title="Questa build mostra solo dati dimostrativi">
          <Radio size={13} strokeWidth={2} aria-hidden="true" />
          {brand.previewLabel}
          <span className="preview-pill__dot" aria-hidden="true" />
          dati demo
        </span>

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
