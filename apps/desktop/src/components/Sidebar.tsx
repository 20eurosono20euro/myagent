import { brand } from "../config/brand";
import { navItems, type NavItem } from "../config/navigation";
import type { RuntimePreview } from "../preview/dashboard";
import { BrandMark } from "./BrandMark";

interface SidebarProps {
  activeId: string;
  runtime: RuntimePreview;
  onNavigate: (item: NavItem) => void;
}

export function Sidebar({ activeId, runtime, onNavigate }: SidebarProps) {
  const availableItems = navItems.filter((item) => item.available);

  return (
    <aside className="sidebar" aria-label="Navigazione principale">
      <div className="sidebar__brand">
        <BrandMark size={30} className="sidebar__mark" />
        <span className="sidebar__name">{brand.wordmark}</span>
      </div>

      <nav className="sidebar__nav" aria-label="Sezioni">
        {availableItems.map((item) => {
          const Icon = item.icon;
          const active = item.id === activeId;
          return (
            <button
              key={item.id}
              type="button"
              className={`nav-item${active ? " is-active" : ""}`}
              aria-label={item.label}
              aria-current={active ? "page" : undefined}
              onClick={() => onNavigate(item)}
            >
              <Icon size={17} strokeWidth={1.7} aria-hidden="true" />
              <span className="nav-item__label">{item.label}</span>
            </button>
          );
        })}
      </nav>

      <div className="sidebar__spacer" />

      <div
        className="runtime-line"
        role="status"
        aria-label="Stato del runtime (dati di anteprima)"
      >
        <span className="status-dot status-dot--mint" aria-hidden="true" />
        <span>{runtime.status}</span>
        <span className="runtime-line__version">v{brand.versionLabel}</span>
      </div>
    </aside>
  );
}
