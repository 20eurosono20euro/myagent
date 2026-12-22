import { useEffect, useState } from "react";
import type { MouseEvent } from "react";
import { FlaskConical, Plus, Search } from "lucide-react";
import { brand } from "../config/brand";
import { routes, secondaryNavItems, type ViewId } from "../config/navigation";
import { listConversations, toLiveError, type Conversation } from "../live";
import { useLive } from "../live/LiveProvider";
import { conversations } from "../preview/conversations";
import { useDataSource } from "../state/DataSourceProvider";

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
  const { exampleMode, toggleExampleMode, connectionLabel, source } = useDataSource();
  const live = useLive();
  const liveMode = source === "live" && live.api !== null;
  const [liveConversations, setLiveConversations] = useState<Conversation[]>([]);
  const [liveLoading, setLiveLoading] = useState(false);
  const [liveError, setLiveError] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);

  // In live l'elenco è reale: `GET /conversations` (nessuna fixture). Si
  // ricarica al cambio di vista/thread e dopo un errore (Riprova).
  useEffect(() => {
    const api = live.api;
    if (!liveMode || api === null) {
      setLiveConversations([]);
      setLiveLoading(false);
      setLiveError(null);
      return;
    }
    const controller = new AbortController();
    setLiveLoading(true);
    setLiveError(null);
    listConversations(api, { signal: controller.signal })
      .then((items) => {
        if (controller.signal.aborted) return;
        setLiveConversations(items);
        setLiveLoading(false);
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        setLiveError(toLiveError(error).cause);
        setLiveLoading(false);
      });
    return () => controller.abort();
  }, [live.api, liveMode, activeView, conversationId, refreshKey]);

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
    <aside
      className={`sidebar${exampleMode ? " sidebar--example" : ""}`}
      aria-label="Navigazione principale"
    >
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

        <div className={`sidebar__group${exampleMode ? " sidebar__group--examples" : ""}`}>
          <p className="sidebar__heading" id="sidebar-recent-title">
            {exampleMode ? "Conversazioni di esempio" : "Conversazioni"}
          </p>
          {exampleMode ? (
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
          ) : liveMode ? (
            liveError !== null && liveConversations.length === 0 ? (
              <div className="sidebar__empty" role="alert">
                <p>{liveError}</p>
                <button
                  type="button"
                  className="button button--ghost"
                  onClick={() => setRefreshKey((key) => key + 1)}
                >
                  Riprova
                </button>
              </div>
            ) : liveLoading && liveConversations.length === 0 ? (
              <p className="sidebar__empty">Caricamento…</p>
            ) : liveConversations.length === 0 ? (
              <p className="sidebar__empty">Nessuna conversazione.</p>
            ) : (
              <ul className="sidebar__recent" aria-labelledby="sidebar-recent-title">
                {liveConversations.map((conversation) => {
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
            )
          ) : (
            <p className="sidebar__empty">Nessuna conversazione.</p>
          )}
        </div>
      </nav>

      <div className="sidebar__spacer" />

      <button
        type="button"
        className="sidebar__search"
        onClick={onOpenPalette}
        aria-label="Cerca o esegui un comando"
        aria-keyshortcuts="Control+K Meta+K"
      >
        <Search size={15} strokeWidth={1.8} aria-hidden="true" />
        <span className="sidebar__search-label">Cerca</span>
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
        {connectionLabel}
      </p>

      {exampleMode ? (
        <p className="sidebar__example-marker" role="note">
          <FlaskConical size={13} strokeWidth={1.8} aria-hidden="true" />
          <span>Modalità esempio: dati inventati.</span>
        </p>
      ) : null}

      <button
        type="button"
        role="switch"
        aria-checked={exampleMode}
        className="example-toggle"
        onClick={toggleExampleMode}
      >
        <span className="example-toggle__label">Mostra esempi</span>
        <span className="example-toggle__track" aria-hidden="true">
          <span className="example-toggle__thumb" />
        </span>
      </button>
    </aside>
  );
}
