import { brand } from "../config/brand";
import { navItems, type NavItem } from "../config/navigation";
import { BrandMark } from "./BrandMark";

interface SidebarProps {
  activeId: string;
  runtime: { status: string };
  onNavigate: (item: NavItem) => void;
}

/**
 * Destinazioni reali delle voci di navigazione. Le voci sono link `<a href>`
 * così restano raggiungibili da tastiera, apribili in una nuova scheda e
 * visibili come link dalla tecnologia assistiva; il click "normale" resta
 * gestito in-app da `onNavigate`.
 */
const navHrefs: Record<string, string> = {
  dashboard: "#/",
  conversations: "#/conversations/usage-client",
  providers: "#/providers",
  settings: "#/settings/usage",
};

export function Sidebar({ activeId, runtime, onNavigate }: SidebarProps) {
  return (
    <aside className="sidebar" aria-label="Navigazione principale">
      <div className="sidebar__brand">
        <BrandMark size={30} className="sidebar__mark" />
        <span className="sidebar__name">{brand.wordmark}</span>
      </div>

      <nav className="sidebar__nav" aria-label="Sezioni">
        {navItems.map((item) => {
          const Icon = item.icon;
          const active = item.id === activeId;
          return (
            <a
              key={item.id}
              href={navHrefs[item.id] ?? "#/"}
              className={`nav-item${active ? " is-active" : ""}`}
              aria-label={item.label}
              aria-current={active ? "page" : undefined}
              onClick={(event) => {
                if (
                  event.defaultPrevented ||
                  event.button !== 0 ||
                  event.metaKey ||
                  event.ctrlKey ||
                  event.shiftKey ||
                  event.altKey
                ) {
                  return;
                }
                event.preventDefault();
                onNavigate(item);
              }}
            >
              <Icon size={17} strokeWidth={1.7} aria-hidden="true" />
              <span className="nav-item__label">{item.label}</span>
            </a>
          );
        })}
      </nav>

      <div className="sidebar__spacer" />

      <div className="runtime-line" role="status" aria-live="polite">
        <span className="status-dot runtime-line__dot" aria-hidden="true" />
        <span>{runtime.status}</span>
        <span className="runtime-line__version">v{brand.versionLabel}</span>
      </div>
    </aside>
  );
}
