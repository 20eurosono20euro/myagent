import { useEffect, useRef, useState } from "react";
import { CommandPalette } from "./components/CommandPalette";
import { ConversationView } from "./components/ConversationView";
import { ProviderView } from "./components/ProviderView";
import { SettingsView } from "./components/SettingsView";
import { Sidebar } from "./components/Sidebar";
import { StartView } from "./components/StartView";
import {
  paletteCommands,
  routeForCommand,
  type ViewId,
} from "./config/navigation";
import { conversations } from "./preview/conversations";
import { DataSourceProvider, useDataSource } from "./state/DataSourceProvider";

interface RouteState {
  view: ViewId;
  conversationId: string | null;
}

function routeFromHash(exampleMode: boolean): RouteState {
  const { hash } = window.location;
  if (hash.startsWith("#/conversations")) {
    const match = /^#\/conversations\/([^/?#]+)/.exec(hash);
    let requested: string | null = null;
    if (match?.[1]) {
      try {
        requested = decodeURIComponent(match[1]);
      } catch {
        requested = match[1];
      }
    }
    // Con gli esempi spenti non ci sono thread: la vista mostra lo stato
    // vuoto e la sidebar non evidenzia alcuna conversazione. Con gli esempi
    // attivi la sidebar mostra lo stesso thread che apre ConversationView.
    const conversationId = exampleMode
      ? (conversations.find((item) => item.id === requested)?.id ?? conversations[0].id)
      : null;
    return { view: "conversations", conversationId };
  }
  if (hash.startsWith("#/providers")) return { view: "providers", conversationId: null };
  if (hash.startsWith("#/settings")) return { view: "settings", conversationId: null };
  return { view: "home", conversationId: null };
}

const documentTitles: Record<ViewId, string> = {
  home: "mYagent",
  conversations: "mYagent · Conversazioni",
  providers: "mYagent · Provider e chiavi",
  settings: "mYagent · Impostazioni",
};

function AppContent() {
  const { exampleMode } = useDataSource();
  const [route, setRoute] = useState<RouteState>(() => routeFromHash(exampleMode));
  const [paletteOpen, setPaletteOpen] = useState(false);
  const mainRef = useRef<HTMLElement>(null);
  const overlayOpenerRef = useRef<HTMLElement | null>(null);
  const overlayWasOpen = useRef(false);
  const overlayOpen = paletteOpen;

  useEffect(() => {
    // Attivare o spegnere gli esempi cambia le conversazioni disponibili.
    setRoute(routeFromHash(exampleMode));
  }, [exampleMode]);

  useEffect(() => {
    function onHashChange() {
      setRoute(routeFromHash(exampleMode));
    }
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, [exampleMode]);

  useEffect(() => {
    if (overlayWasOpen.current && !overlayOpen) {
      const target = overlayOpenerRef.current;
      overlayOpenerRef.current = null;
      if (target?.isConnected) target.focus();
      else mainRef.current?.focus();
    }
    overlayWasOpen.current = overlayOpen;
  }, [overlayOpen]);

  useEffect(() => {
    document.title = documentTitles[route.view];
  }, [route.view]);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.key.toLowerCase() === "k" && (event.metaKey || event.ctrlKey)) {
        event.preventDefault();
        if (!paletteOpen) openPalette();
        return;
      }
      if (event.key === "Escape" && paletteOpen) setPaletteOpen(false);
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [paletteOpen]);

  function rememberOpener() {
    if (overlayOpenerRef.current) return;
    const active = document.activeElement;
    if (active instanceof HTMLElement && active !== document.body) {
      overlayOpenerRef.current = active;
    }
  }

  function openPalette() {
    rememberOpener();
    setPaletteOpen(true);
  }

  function navigate(hash: string) {
    // La navigazione porta il focus su <main>: evita che il ripristino
    // dell'opener dell'overlay lo riporti indietro.
    overlayOpenerRef.current = null;
    if (window.location.hash !== hash) {
      window.location.hash = hash;
    }
    setRoute(routeFromHash(exampleMode));
    window.requestAnimationFrame(() => mainRef.current?.focus());
  }

  function handlePaletteSelect(id: string) {
    setPaletteOpen(false);
    navigate(routeForCommand(id));
  }

  return (
    <>
      <div
        className={`app-shell${exampleMode ? " app-shell--example" : ""}`}
        inert={overlayOpen}
      >
        <a
          className="skip-link"
          href="#main-content"
          onClick={(event) => {
            event.preventDefault();
            mainRef.current?.focus();
          }}
        >
          Vai al contenuto
        </a>
        <Sidebar
          activeView={route.view}
          conversationId={route.conversationId}
          onNavigate={navigate}
          onOpenPalette={openPalette}
        />

        <div className="app-main">
          <main className="workspace" id="main-content" ref={mainRef} tabIndex={-1}>
            {route.view === "home" ? (
              <StartView onNavigate={navigate} />
            ) : route.view === "providers" ? (
              <ProviderView />
            ) : route.view === "settings" ? (
              <SettingsView />
            ) : (
              <ConversationView />
            )}
          </main>
        </div>
      </div>

      <CommandPalette
        open={paletteOpen}
        commands={paletteCommands}
        onClose={() => setPaletteOpen(false)}
        onSelect={handlePaletteSelect}
      />
    </>
  );
}

/**
 * La sorgente dati è decisa da DataSourceProvider: finché non esiste un client
 * API la connessione resta "non-collegato" e la vista è vuota, a meno che
 * l'utente non attivi esplicitamente «Mostra esempi».
 */
export function App() {
  return (
    <DataSourceProvider>
      <AppContent />
    </DataSourceProvider>
  );
}
