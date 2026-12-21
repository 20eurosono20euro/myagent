import type { MouseEvent } from "react";
import { Plus, Search } from "lucide-react";
import { brand } from "../config/brand";
import { routes, secondaryNavItems, type ViewId } from "../config/navigation";
import { conversations } from "../preview/conversations";

interface SidebarProps {
  activeView: ViewId;
  conversationId: string | null;
  onNavigate: (hash: string) => void;
  onOpenPalette: () => void;
}

export function Sidebar({
  activeView,
  conversationId,
  onNavigate,
  onOpenPalette,
}: SidebarProps) {
  function handleNavClick(event: MouseEvent<HTMLAnchorElement>, hash: string) {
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
    onNavigate(hash);
  }

  const homeActive = activeView === "home";

  return (
    <aside className="sidebar" aria-label="Navigazione principale">
      <div className="sidebar__brand">
        <span className="sidebar__name">{brand.wordmark}</span>
      </div>

      <nav className="sidebar__nav" aria-label="Conversazioni">
        <a
          href={routes.home}
          className="button button--ghost sidebar__new"
          aria-current={homeActive ? "page" : undefined}
          onClick={(event) => handleNavClick(event, routes.home)}
        >
          <Plus size={15} strokeWidth={1.9} aria-hidden="true" />
          <span>Nuova conversazione</span>
        </a>

        <div className="sidebar__group">
          <p className="sidebar__heading" id="sidebar-recent-title">
            Conversazioni di esempio
          </p>
          <ul className="sidebar__recent" aria-labelledby="sidebar-recent-title">
            {conversations.map((conversation) => {
              const href = routes.conversation(conversation.id);
              const active =
                activeView === "conversations" && conversationId === conversation.id;
              return (
                <li key={conversation.id}>
                  <a
                    href={href}
                    className={`recent-link${active ? " is-active" : ""}`}
                    aria-current={active ? "page" : undefined}
                    title={conversation.title}
                    onClick={(event) => handleNavClick(event, href)}
                  >
                    {conversation.title}
                  </a>
                </li>
              );
            })}
          </ul>
        </div>
      </nav>

      <div className="sidebar__spacer" />

      <div className="sidebar__footer">
        <button
          type="button"
          className="sidebar__search"
          onClick={onOpenPalette}
          aria-label="Cerca o esegui un comando"
          aria-keyshortcuts="Control+K Meta+K"
        >
          <Search size={15} strokeWidth={1.8} aria-hidden="true" />
          <span>Cerca</span>
          <kbd>Ctrl K</kbd>
        </button>

        <nav className="sidebar__secondary" aria-label="Sezioni">
          {secondaryNavItems.map((item) => {
            const Icon = item.icon;
            const active = activeView === item.id;
            const href = routes[item.id];
            return (
              <a
                key={item.id}
                href={href}
                className="sidebar__link"
                aria-label={item.label}
                aria-current={active ? "page" : undefined}
                title={item.label}
                onClick={(event) => handleNavClick(event, href)}
              >
                <Icon size={15} strokeWidth={1.8} aria-hidden="true" />
                <span className="sidebar__link-label">{item.label}</span>
              </a>
            );
          })}
        </nav>

        <p className="sidebar__status" role="status">
          {brand.previewStatus}
        </p>
      </div>
    </aside>
  );
}
