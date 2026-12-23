import { useEffect, useState, type MouseEvent } from "react";
import {
  FlaskConical,
  PanelLeftClose,
  PanelLeftOpen,
  Pin,
  Plus,
  Search,
} from "lucide-react";
import { brand } from "../config/brand";
import { routes, secondaryNavItems, type ViewId } from "../config/navigation";
import {
  conversations,
  type ConversationPreview,
} from "../preview/conversations";
import { groupConversationsByDate } from "../state/conversationGroups";
import { normalizeHashRoute } from "../state/lastRoute";
import { useDataSource } from "../state/DataSourceProvider";
import {
  PINNED_STORAGE_KEY,
  loadPinnedIds,
  parsePinnedIds,
  rememberPinnedIds,
  savePinnedIds,
  splitPinned,
  togglePinnedId,
} from "../state/pinnedConversations";
import {
  applyConversationTitles,
  CONVERSATION_TITLES_EVENT,
  CONVERSATION_TITLES_STORAGE_KEY,
  loadConversationTitles,
  parseConversationTitles,
  syncConversationTitlesCache,
} from "../state/conversationTitles";

interface SidebarProps {
  /** "not-found": nessuna voce corrente evidenziata. */
  activeView: ViewId | "not-found";
  /** Hash corrente: aria-current="page" solo sulla pagina esatta. */
  currentHash: string;
  conversationId: string | null;
  /** Compressa a icone (pattern personalizzazione ClawUI, solo desktop). */
  collapsed: boolean;
  /** Anteprima modale aperta: navigazione inerte come il resto. */
  inert?: boolean;
  onNavigate: (hash: string) => void;
  onOpenPalette: () => void;
  onToggleCollapsed: () => void;
}

export function Sidebar({
  activeView,
  currentHash,
  conversationId,
  collapsed,
  inert = false,
  onNavigate,
  onOpenPalette,
  onToggleCollapsed,
}: SidebarProps) {
  const { exampleMode, toggleExampleMode, connection, connectionLabel } =
    useDataSource();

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

  // Conversazioni fissate su questo dispositivo (pattern cronologia):
  // gruppo «Fissate» sopra le date, senza duplicare le voci.
  const [pinnedIds, setPinnedIds] = useState<string[]>(loadPinnedIds);
  const [pinAnnouncement, setPinAnnouncement] = useState("");
  useEffect(() => {
    function onStorage(event: StorageEvent) {
      if (event.key === PINNED_STORAGE_KEY || event.key === null) {
        const next = parsePinnedIds(event.newValue);
        rememberPinnedIds(next);
        setPinnedIds(next);
      }
    }
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, []);

  function handleTogglePin(conversation: ConversationPreview) {
    const wasPinned = pinnedIds.includes(conversation.id);
    const next = togglePinnedId(pinnedIds, conversation.id);
    setPinnedIds(next);
    const persisted = savePinnedIds(next);
    setPinAnnouncement(
      (wasPinned
        ? `«${conversation.title}» rimossa dalle fissate.`
        : `«${conversation.title}» fissata in cima all'elenco.`) +
        (persisted
          ? ""
          : " Salvataggio non disponibile: vale solo in questa sessione."),
    );
    // La voce cambia gruppo (altra lista): senza intervento il focus
    // cadrebbe sul body. Lo si riporta sul pulsante appena usato.
    window.requestAnimationFrame(() => {
      document
        .querySelector<HTMLElement>(
          `[data-pin-conversation="${CSS.escape(conversation.id)}"]`,
        )
        ?.focus();
    });
  }

  // Titoli rinominati su questo dispositivo: la sidebar segue subito
  // la rinomina fatta in chat (evento) e quella di altre schede.
  const [conversationTitles, setConversationTitles] = useState(
    loadConversationTitles,
  );
  useEffect(() => {
    function refreshTitles() {
      setConversationTitles(loadConversationTitles());
    }
    function onStorage(event: StorageEvent) {
      if (event.key === CONVERSATION_TITLES_STORAGE_KEY || event.key === null) {
        syncConversationTitlesCache();
        setConversationTitles(parseConversationTitles(event.newValue));
      }
    }
    window.addEventListener(CONVERSATION_TITLES_EVENT, refreshTitles);
    window.addEventListener("storage", onStorage);
    return () => {
      window.removeEventListener(CONVERSATION_TITLES_EVENT, refreshTitles);
      window.removeEventListener("storage", onStorage);
    };
  }, []);

  const { pinned: pinnedConversations, rest: unpinnedConversations } =
    splitPinned(
      applyConversationTitles(conversations, conversationTitles),
      pinnedIds,
    );

  function renderConversationItem(conversation: ConversationPreview) {
    const href = routes.conversation(conversation.id);
    const active =
      activeView === "conversations" && conversationId === conversation.id;
    const pinned = pinnedIds.includes(conversation.id);
    // Anteprima vera: primo messaggio utente caricato, ripulito dal
    // Markdown grezzo. Decorativa per gli screen reader (il titolo è
    // già il nome del link), utile a colpo d'occhio per distinguere
    // conversazioni con titoli simili.
    const preview = conversation.messages
      .find((message) => message.role === "user")
      ?.text.replace(/[`*_>#[\]()~]/g, "")
      .replace(/\s+/g, " ")
      .trim()
      // Il prefisso fixture è uguale per tutti: l'anteprima utile è il resto.
      .replace(/^Esempio di richiesta:\s*/i, "");
    return (
      <li key={conversation.id} className="sidebar__recent-item">
        <a
          href={href}
          className={`recent-link${active ? " is-active" : ""}`}
          aria-current={active ? "page" : undefined}
          aria-label={conversation.title}
          title={conversation.title}
          onClick={(event) => handleNavClick(event, href)}
        >
          <span className="recent-link__title">{conversation.title}</span>
          {preview ? (
            <span className="recent-link__preview" aria-hidden="true">
              {preview}
            </span>
          ) : null}
        </a>
        <button
          type="button"
          className={`recent-pin${pinned ? " is-pinned" : ""}`}
          data-pin-conversation={conversation.id}
          aria-pressed={pinned}
          aria-label={
            pinned
              ? `Rimuovi «${conversation.title}» dalle fissate`
              : `Fissa «${conversation.title}» in cima all'elenco`
          }
          title={pinned ? "Rimuovi dalle fissate" : "Fissa in cima"}
          onClick={() => handleTogglePin(conversation)}
        >
          <Pin size={14} strokeWidth={1.8} aria-hidden="true" />
        </button>
      </li>
    );
  }

  const homeActive = activeView === "home";
  // La scorciatoia accetta Ctrl+K e Cmd+K ovunque; l'etichetta mostra
  // quella della piattaforma in uso, così non promette un tasto assente.
  const isApplePlatform = /Mac|iPhone|iPad|iPod/.test(navigator.platform ?? "");

  return (
    <aside
      inert={inert}
      className={`sidebar${exampleMode ? " sidebar--example" : ""}${
        collapsed ? " sidebar--collapsed" : ""
      }`}
      aria-label="Navigazione principale"
    >
      <div className="sidebar__brand">
        <span className="sidebar__name">{brand.wordmark}</span>
        <button
          type="button"
          className="sidebar__collapse"
          aria-expanded={!collapsed}
          aria-label={
            collapsed ? "Espandi barra laterale" : "Comprimi barra laterale"
          }
          aria-keyshortcuts="Control+B Meta+B"
          title={
            collapsed ? "Espandi barra laterale" : "Comprimi barra laterale"
          }
          onClick={onToggleCollapsed}
        >
          {collapsed ? (
            <PanelLeftOpen size={16} strokeWidth={1.8} aria-hidden="true" />
          ) : (
            <PanelLeftClose size={16} strokeWidth={1.8} aria-hidden="true" />
          )}
        </button>
      </div>

      <nav className="sidebar__nav" aria-label="Conversazioni">
        <a
          href={routes.home}
          className="button button--ghost sidebar__new"
          aria-label="Nuova conversazione"
          title="Nuova conversazione"
          aria-current={homeActive ? "page" : undefined}
          onClick={(event) => handleNavClick(event, routes.home)}
        >
          <Plus size={15} strokeWidth={1.9} aria-hidden="true" />
          {/* Su barra mobile stretta resta «Nuova»: il nome accessibile
              completo è nell'aria-label, niente ellissi a metà parola. */}
          <span>
            Nuova<span className="sidebar__new-more"> conversazione</span>
          </span>
        </a>

        <button
          type="button"
          className="sidebar__search"
          onClick={onOpenPalette}
          aria-label="Cerca o esegui un comando"
          title="Cerca o esegui un comando"
          aria-keyshortcuts="Control+K Meta+K"
        >
          <Search size={15} strokeWidth={1.8} aria-hidden="true" />
          <span className="sidebar__search-label">Cerca</span>
          <kbd>{isApplePlatform ? "⌘ K" : "Ctrl K"}</kbd>
        </button>

        <div className={`sidebar__group${exampleMode ? " sidebar__group--examples" : ""}`}>
          <p className="sidebar__heading" id="sidebar-recent-title">
            {exampleMode ? "Conversazioni di esempio" : "Conversazioni"}
          </p>
          {exampleMode ? (
            <>
              {pinnedConversations.length > 0 ? (
                <div className="sidebar__date-group">
                  <p className="sidebar__date-heading" id="sidebar-date-fissate">
                    Fissate
                  </p>
                  <ul
                    className="sidebar__recent"
                    aria-labelledby="sidebar-date-fissate"
                  >
                    {pinnedConversations.map(renderConversationItem)}
                  </ul>
                </div>
              ) : null}
              {groupConversationsByDate(unpinnedConversations).map((group) => (
                <div key={group.id} className="sidebar__date-group">
                  <p
                    className="sidebar__date-heading"
                    id={`sidebar-date-${group.id}`}
                  >
                    {group.label}
                  </p>
                  <ul
                    className="sidebar__recent"
                    aria-labelledby={`sidebar-date-${group.id}`}
                  >
                    {group.items.map(renderConversationItem)}
                  </ul>
                </div>
              ))}
              <span className="sr-only sidebar__pin-status" role="status">
                {pinAnnouncement}
              </span>
            </>
          ) : (
            <p className="sidebar__empty">Nessuna conversazione.</p>
          )}
        </div>
      </nav>

      <div className="sidebar__spacer" />

      <nav className="sidebar__secondary" aria-label="Sezioni">
        {secondaryNavItems.map((item) => {
          const Icon = item.icon;
          const active = activeView === item.id;
          const href = routes[item.id];
          // Sezione attiva (es. Impostazioni > Stato) evidenziata, ma
          // aria-current="page" solo se il link porta alla pagina
          // corrente esatta: su #/settings/stato il link a
          // #/settings/usage non è la pagina corrente.
          // Query/frammento secondario non cambiano pagina:
          // #/settings/usage?x=1 è comunque la pagina corrente.
          const normalizedHash = normalizeHashRoute(currentHash);
          const isCurrentPage =
            normalizedHash === href ||
            (href === routes.settings && normalizedHash === "#/settings");
          return (
            <a
              key={item.id}
              href={href}
              className={`sidebar__link${active ? " is-active" : ""}`}
              aria-label={item.label}
              aria-current={isCurrentPage ? "page" : undefined}
              title={item.label}
              onClick={(event) => handleNavClick(event, href)}
            >
              <Icon size={15} strokeWidth={1.8} aria-hidden="true" />
              <span className="sidebar__link-label">{item.label}</span>
            </a>
          );
        })}
      </nav>

      <div className="sidebar__foot">
      <p className="sidebar__status" role="status" title={connectionLabel}>
        <span
          className={`sidebar__status-dot sidebar__status-dot--${connection}`}
          aria-hidden="true"
        />
        <span className="sidebar__status-label" title={connectionLabel}>
          {connectionLabel}
        </span>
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
        aria-label="Mostra esempi"
        title="Mostra esempi"
        aria-checked={exampleMode}
        className="example-toggle"
        onClick={toggleExampleMode}
      >
        <span className="example-toggle__label">
          <span className="example-toggle__verb">Mostra </span>esempi
        </span>
        <span className="example-toggle__track" aria-hidden="true">
          <span className="example-toggle__thumb" />
        </span>
      </button>
      </div>
    </aside>
  );
}
