import { useEffect, useRef, useState } from "react";
import { CommandPalette } from "./components/CommandPalette";
import { ConversationView } from "./components/ConversationView";
import { FrutigerScene } from "./components/FrutigerScene";
import { ProviderView } from "./components/ProviderView";
import { SettingsView } from "./components/SettingsView";
import { Sidebar } from "./components/Sidebar";
import { StartView } from "./components/StartView";
import { StatusBar } from "./components/StatusBar";
import { ViewState } from "./components/ViewState";
import {
  paletteCommands,
  routeForCommand,
  type ViewId,
} from "./config/navigation";
import { conversations } from "./preview/conversations";
import { MessagesSquare } from "lucide-react";
import { DataSourceProvider, useDataSource } from "./state/DataSourceProvider";
import { paletteConversationEntries } from "./state/paletteConversations";
import { loadPinnedIds } from "./state/pinnedConversations";
import {
  applyConversationTitles,
  CONVERSATION_TITLES_EVENT,
  CONVERSATION_TITLES_STORAGE_KEY,
  loadConversationTitles,
  parseConversationTitles,
  syncConversationTitlesCache,
} from "./state/conversationTitles";
import { isElementVisible } from "./state/domVisibility";
import {
  applyDisplayPrefs,
  DISPLAY_PREFS_KEY,
  loadDisplayPrefs,
  parseDisplayPrefs,
  saveDisplayPrefs,
  syncDisplayPrefsCache,
} from "./state/displayPrefs";
import {
  decideRestore,
  loadLastRoute,
  normalizeHashRoute,
  saveLastRoute,
} from "./state/lastRoute";

type RouteView = ViewId | "not-found";

interface RouteState {
  view: RouteView;
  conversationId: string | null;
}

function routeFromHash(exampleMode: boolean): RouteState {
  const { hash } = window.location;
  if (/^#\/conversations(?=$|[/?#])/.test(hash)) {
    const match = /^#\/conversations\/([^/?#]+)(?=$|[?#])/.exec(hash);
    if (hash.startsWith("#/conversations/") && !match) {
      return { view: "not-found", conversationId: null };
    }
    let requested: string | null = null;
    if (match?.[1]) {
      try {
        requested = decodeURIComponent(match[1]);
      } catch {
        requested = match[1];
      }
    }
    // Un id sconosciuto è un indirizzo sbagliato, non la prima conversazione:
    // mostrarla con l'URL inesistente evidenzierebbe un thread mai chiesto.
    if (requested !== null && !conversations.some((item) => item.id === requested)) {
      return { view: "not-found", conversationId: null };
    }
    // Con gli esempi spenti non ci sono thread: la vista mostra lo stato
    // vuoto e la sidebar non evidenzia alcuna conversazione. Con gli esempi
    // attivi la sidebar mostra lo stesso thread che apre ConversationView.
    const conversationId = exampleMode
      ? (conversations.find((item) => item.id === requested)?.id ?? conversations[0].id)
      : null;
    return { view: "conversations", conversationId };
  }
  // Sottorotte solo dove esistono davvero (#/settings/usage): il resto è
  // un indirizzo ignoto, non la vista madre in silenzio.
  if (/^#\/providers(?=$|[?#])/.test(hash)) return { view: "providers", conversationId: null };
  if (/^#\/settings(\/(usage|stato))?(?=$|[?#])/.test(hash)) return { view: "settings", conversationId: null };
  if (hash === "" || hash === "#" || hash === "#/" || hash === "#main-content") {
    return { view: "home", conversationId: null };
  }
  // Hash ignoto (refuso, link vecchio): stato esplicito invece della home
  // silenziosa con URL invariato, che confonde su dove ci si trova.
  return { view: "not-found", conversationId: null };
}

const viewLabels: Record<RouteView, string> = {
  home: "Nuova conversazione",
  conversations: "Conversazioni",
  providers: "Provider e chiavi",
  settings: "Impostazioni",
  "not-found": "Pagina non trovata",
};

const documentTitles: Record<RouteView, string> = {
  home: "mYagent",
  conversations: "mYagent · Conversazioni",
  providers: "mYagent · Provider e chiavi",
  settings: "mYagent · Impostazioni",
  "not-found": "mYagent · Pagina non trovata",
};

function AppContent() {
  const { exampleMode } = useDataSource();
  // Conversazione salvata ma non disponibile a questo avvio (es. esempi
  // spenti dopo la chiusura): il percorso resta salvato finché l'utente
  // non naviga davvero, così un avvio successivo può ancora riaprirla.
  const preserveSavedRouteRef = useRef(false);
  const [route, setRoute] = useState<RouteState>(() => {
    // Riapri dove si era rimasti: solo al riavvio senza indirizzo
    // esplicito e solo verso viste/conversazioni ancora disponibili
    // (le conversazioni di esempio richiedono la modalità attiva).
    if (loadDisplayPrefs().restoreLastView) {
      const restored = decideRestore(
        window.location.hash,
        loadLastRoute(),
        exampleMode ? conversations.map((item) => item.id) : [],
      );
      if (restored) {
        window.history.replaceState(null, "", restored);
      } else if (
        (window.location.hash === "" || window.location.hash === "#") &&
        /^#\/conversations\//.test(loadLastRoute() ?? "")
      ) {
        preserveSavedRouteRef.current = true;
      }
    }
    return routeFromHash(exampleMode);
  });
  const [paletteOpen, setPaletteOpen] = useState(false);
  // Titoli rinominati su questo dispositivo: palette, etichetta main e
  // titolo documento seguono la rinomina fatta in chat o in altre schede.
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
  const titledConversations = applyConversationTitles(
    conversations,
    conversationTitles,
  );
  // Anteprima azione modale (<1100px): sidebar e barra di stato devono
  // restare inert come il resto della chat, scorciatoie globali incluse.
  const [previewModalOpen, setPreviewModalOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(
    () => loadDisplayPrefs().sidebarCollapsed,
  );
  const mainRef = useRef<HTMLElement>(null);
  const overlayOpenerRef = useRef<HTMLElement | null>(null);
  const overlayWasOpen = useRef(false);
  const overlayOpen = paletteOpen;

  useEffect(() => {
    // Attivare o spegnere gli esempi cambia le conversazioni disponibili.
    setRoute(routeFromHash(exampleMode));
  }, [exampleMode]);

  useEffect(() => {
    // Ricorda l'ultima vista valida per la riapertura, se attiva in
    // Impostazioni > Aspetto. Le pagine non trovate non si salvano.
    if (route.view === "not-found" || !loadDisplayPrefs().restoreLastView) return;
    // Hash vuoto o «#» non è una navigazione dichiarata (indirizzo
    // ripulito a mano, link senza hash): non deve cancellare l'ultima
    // vista salvata. La Home esplicita è «#/» e si salva normalmente.
    if (window.location.hash === "" || window.location.hash === "#") {
      return;
    }
    if (preserveSavedRouteRef.current) {
      preserveSavedRouteRef.current = false;
    }
    preserveSavedRouteRef.current = false;
    saveLastRoute(window.location.hash);
  }, [route]);

  const routeViewRef = useRef(route.view);
  useEffect(() => {
    routeViewRef.current = route.view;
  }, [route.view]);

  // Ultimo thread visitato: «Conversazioni» (barra di stato, palette)
  // da un'altra vista deve riaprire quello, non il primo dell'elenco.
  const lastConversationIdRef = useRef<string | null>(route.conversationId);
  useEffect(() => {
    if (route.conversationId) {
      lastConversationIdRef.current = route.conversationId;
    }
  }, [route.conversationId]);

  useEffect(() => {
    function onHashChange() {
      const next = routeFromHash(exampleMode);
      setRoute(next);
      // Indietro/Avanti o hash modificato a mano: se la vista cambia, il
      // focus va su <main> come nella navigazione da link, altrimenti può
      // cadere su <body> quando l'elemento focalizzato si smonta. Stessa
      // vista (es. cambio thread dal select) non ruba il focus.
      if (next.view !== routeViewRef.current) {
        window.requestAnimationFrame(() => {
          if (normalizeHashRoute(window.location.hash) === "#/settings/stato") {
            document.getElementById("doctor-title")?.focus();
            return;
          }
          // Nuova vista dall'inizio: senza, lo scroll della vista
          // precedente lasciava il composer sopra la piega.
          mainRef.current?.scrollTo?.({ top: 0 });
          window.scrollTo(0, 0);
          mainRef.current?.focus({ preventScroll: true });
        });
      } else if (normalizeHashRoute(window.location.hash) !== "#/settings/usage") {
        // Stessa vista ma contenuto cambiato (Indietro/Avanti tra
        // thread): se l'elemento focalizzato si è smontato e il focus
        // è caduto su <body>, va su <main> (annuncio + Tab sensato).
        // Dal select/sidebar il focus resta dov'è: non viene rubato.
        window.requestAnimationFrame(() => {
          if (document.activeElement === document.body) {
            mainRef.current?.focus({ preventScroll: true });
          }
        });
      }
      if (
        next.view === routeViewRef.current &&
        normalizeHashRoute(window.location.hash) === "#/settings/usage"
      ) {
        // Indietro da Stato a Utilizzo, stessa vista: torna in cima.
        // Se il focus era sul titolo Stato (o è caduto su body), va su
        // main: lo scroll da solo non annuncia la sezione.
        window.requestAnimationFrame(() => {
          window.scrollTo(0, 0);
          const active = document.activeElement;
          if (
            active === document.body ||
            active?.id === "doctor-title"
          ) {
            mainRef.current?.focus({ preventScroll: true });
          }
        });
      }
    }
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, [exampleMode]);

  useEffect(() => {
    if (overlayWasOpen.current && !overlayOpen) {
      const target = overlayOpenerRef.current;
      overlayOpenerRef.current = null;
      if (target?.isConnected && isElementVisible(target)) {
        target.focus();
      } else mainRef.current?.focus();
    }
    overlayWasOpen.current = overlayOpen;
  }, [overlayOpen]);

  useEffect(() => {
    // In conversazione il titolo nomina il thread aperto: schede e cronologia
    // restano distinguibili anche con più thread aperti.
    const conversation =
      route.view === "conversations" && route.conversationId
        ? titledConversations.find(
            (item) => item.id === route.conversationId,
          )
        : undefined;
    document.title = conversation
      ? `mYagent · ${conversation.title}`
      : documentTitles[route.view];
    // titledConversations cambia a ogni render: conta solo il titolo
    // della conversazione aperta, già nelle dipendenze via conversationTitles.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [route.view, route.conversationId, conversationTitles]);

  // Palette aperta: la pagina dietro non scorre con la rotella.
  useEffect(() => {
    if (!paletteOpen) return;
    const previous = document.documentElement.style.overflow;
    document.documentElement.style.overflow = "hidden";
    return () => {
      document.documentElement.style.overflow = previous;
    };
  }, [paletteOpen]);

  // Attraversando un breakpoint (resize/zoom) l'elemento con focus può
  // diventare display:none (lista sidebar, Comprimi, barra di stato):
  // il focus cadrebbe su body senza recupero.
  useEffect(() => {
    function onResize() {
      const active = document.activeElement;
      if (
        active instanceof HTMLElement &&
        active !== document.body &&
        active !== mainRef.current &&
        active.getClientRects().length === 0
      ) {
        mainRef.current?.focus({ preventScroll: true });
      }
    }
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);

  // Preferenze aspetto cambiate in un'altra scheda: applica e allinea
  // la sidebar invece di dichiarare uno stato diverso da quello visibile.
  useEffect(() => {
    function onStorage(event: StorageEvent) {
      if (event.key !== DISPLAY_PREFS_KEY && event.key !== null) return;
      // newValue porta il valore nuovo anche quando lo storage non è
      // scrivibile (import backup nella stessa scheda): rileggere
      // storage annullerebbe l'importazione appena applicata.
      // clear() da un'altra scheda (key null): default veri, la cache
      // di sessione non deve resuscitare le preferenze cancellate.
      const prefs =
        event.key === null
          ? parseDisplayPrefs(null)
          : event.newValue !== null
            ? parseDisplayPrefs(event.newValue)
            : loadDisplayPrefs();
      syncDisplayPrefsCache(prefs);
      applyDisplayPrefs(prefs);
      // Come il toggle locale: comprimendo da un'altra scheda, il focus
      // nella lista nascosta va sul pulsante, non su <body>.
      const focusInHiddenList =
        prefs.sidebarCollapsed &&
        document.activeElement instanceof HTMLElement &&
        document.activeElement.closest(".sidebar__group") !== null;
      // Espandendo, il link connessione in barra di stato si smonta:
      // stesso recupero focus del toggle locale.
      const focusInStatusConnection =
        !prefs.sidebarCollapsed &&
        document.activeElement instanceof HTMLElement &&
        document.activeElement.closest(".status-bar__connection") !== null;
      setSidebarCollapsed(prefs.sidebarCollapsed);
      if (focusInHiddenList || focusInStatusConnection) {
        window.requestAnimationFrame(() =>
          document.querySelector<HTMLElement>(".sidebar__collapse")?.focus(),
        );
      }
    }
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, []);

  // File trascinato fuori dal composer: senza guardia il browser
  // naviga via verso il file, perdendo la vista. Solo preventDefault
  // (niente stopPropagation): il composer gestisce il proprio drop.
  useEffect(() => {
    function guardFileDrag(event: DragEvent) {
      if (event.dataTransfer?.types.includes("Files")) {
        event.preventDefault();
      }
    }
    window.addEventListener("dragover", guardFileDrag);
    window.addEventListener("drop", guardFileDrag);
    return () => {
      window.removeEventListener("dragover", guardFileDrag);
      window.removeEventListener("drop", guardFileDrag);
    };
  }, []);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (
        event.key.toLowerCase() === "k" &&
        (event.metaKey || event.ctrlKey) &&
        !event.shiftKey &&
        !event.altKey &&
        // Durante la composizione IME la scorciatoia non ruba il focus.
        !event.isComposing
      ) {
        // Stessa scorciatoia apre e chiude: a palette aperta Ctrl/Cmd+K
        // non deve essere ingoiato senza effetto.
        event.preventDefault();
        if (paletteOpen) setPaletteOpen(false);
        else if (!previewModalOpen) openPalette();
        return;
      }
      if (event.key === "Escape" && paletteOpen && !event.isComposing) setPaletteOpen(false);
      if (
        event.key.toLowerCase() === "b" &&
        (event.metaKey || event.ctrlKey) &&
        !event.shiftKey &&
        !event.altKey &&
        !event.isComposing &&
        // Dietro la palette (modale) la sidebar non si tocca.
        !paletteOpen &&
        !previewModalOpen &&
        // Su mobile la barra è già compatta e il pulsante è nascosto:
        // commutare uno stato invisibile (e persistito) confonde.
        window.matchMedia("(min-width: 761px)").matches
      ) {
        event.preventDefault();
        toggleSidebar();
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [paletteOpen, previewModalOpen, sidebarCollapsed]);

  function toggleSidebar() {
    const next = !sidebarCollapsed;
    // Comprimendo, la lista conversazioni sparisce: se il focus era lì,
    // va sul pulsante di compressione invece di cadere su <body>.
    const focusInHiddenList =
      next &&
      document.activeElement instanceof HTMLElement &&
      document.activeElement.closest(".sidebar__group") !== null;
    // Espandendo, il link connessione in barra di stato si smonta:
    // se il focus era lì, va sul pulsante invece di cadere su <body>.
    const focusInStatusConnection =
      !next &&
      document.activeElement instanceof HTMLElement &&
      document.activeElement.closest(".status-bar__connection") !== null;
    setSidebarCollapsed(next);
    // Rilegge le preferenze salvate: non sovrascrive testo/larghezza
    // cambiati da Impostazioni > Aspetto in questa sessione.
    const merged = { ...loadDisplayPrefs(), sidebarCollapsed: next };
    saveDisplayPrefs(merged);
    // Stessa scheda: l'evento storage non scatta da sé, ma Impostazioni
    // (riepilogo Stato, export backup) deve vedere lo stato vero.
    window.dispatchEvent(
      new StorageEvent("storage", {
        key: DISPLAY_PREFS_KEY,
        newValue: JSON.stringify(merged),
      }),
    );
    if (focusInHiddenList || focusInStatusConnection) {
      window.requestAnimationFrame(() =>
        document.querySelector<HTMLElement>(".sidebar__collapse")?.focus(),
      );
    }
  }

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

  function navigate(requestedHash: string) {
    // «Conversazioni» da dentro un thread resta su quel thread: senza
    // id la rotta ricadrebbe sul primo elenco, un salto non dichiarato.
    const targetConversationId =
      route.conversationId ?? lastConversationIdRef.current;
    const hash =
      requestedHash === "#/conversations" &&
      // Senza esempi i thread di esempio non esistono: niente id
      // nell'URL né salvato come ultima vista.
      exampleMode &&
      targetConversationId &&
      conversations.some((item) => item.id === targetConversationId)
        ? `#/conversations/${encodeURIComponent(targetConversationId)}`
        : requestedHash;
    // La navigazione porta il focus su <main>: evita che il ripristino
    // dell'opener dell'overlay lo riporti indietro.
    overlayOpenerRef.current = null;
    const sameHash =
      window.location.hash === hash ||
      (hash === "#/" && ["", "#", "#/"].includes(window.location.hash));
    // Home esplicita da hash vuoto/cancellato a mano: l'hash va scritto
    // comunque, altrimenti il salvataggio dell'ultima vista salta
    // «»/«#» e alla riapertura torna la vista precedente.
    const needsExplicitHash =
      hash === "#/" && ["", "#"].includes(window.location.hash);
    if (!sameHash || needsExplicitHash) {
      window.location.hash = hash;
    }
    const next = routeFromHash(exampleMode);
    setRoute(next);
    // Stessa vista (altro thread dalla sidebar, sezione corrente): il
    // focus resta dov'è, come per hashchange; cambia vista: va su main.
    // Ri-clic sulla voce corrente: torna in cima senza rubare il focus.
    if (next.view !== route.view && hash !== "#/settings/stato") {
      window.requestAnimationFrame(() => {
        mainRef.current?.scrollTo?.({ top: 0 });
        window.scrollTo(0, 0);
        mainRef.current?.focus({ preventScroll: true });
      });
    } else if (sameHash && hash !== "#/settings/stato") {
      window.requestAnimationFrame(() => {
        mainRef.current?.scrollTo?.({ top: 0 });
        window.scrollTo(0, 0);
      });
    }
    // Sottorotte Impostazioni: «Stato» porta alla sezione anche a hash
    // invariato (nessun hashchange), «Impostazioni» torna in cima.
    if (hash === "#/settings/stato") {
      window.requestAnimationFrame(() =>
        document.getElementById("doctor-title")?.focus(),
      );
    } else if (hash === "#/settings/usage" && route.view === "settings") {
      window.requestAnimationFrame(() => {
        mainRef.current?.scrollTo?.({ top: 0 });
        window.scrollTo(0, 0);
      });
    }
  }

  function handlePaletteSelect(id: string) {
    setPaletteOpen(false);
    navigate(routeForCommand(id));
    if (id.startsWith("conversation:")) {
      // La voce scelta si smonta con la palette: anche a vista invariata
      // (altro thread) il focus va sul contenuto, non su body.
      window.requestAnimationFrame(() => mainRef.current?.focus());
    } else if (id === "settings" && route.view === "settings") {
      // Stessa vista, sezione Utilizzo: lo scroll da solo non annuncia
      // nulla; il focus su main nomina la sezione raggiunta.
      window.requestAnimationFrame(() =>
        mainRef.current?.focus({ preventScroll: true }),
      );
    }
  }

  // Palette: schermate sempre; conversazioni solo con gli esempi attivi
  // (dati inventati e marcati nel gruppo), cercabili anche nel testo dei
  // messaggi caricati. Senza esempi nessuna voce conversazione finta.
  const paletteItems = [
    ...paletteCommands.map((command) => ({
      ...command,
      group: "Schermate",
      ...(command.id === "conversations" && !exampleMode
        ? { hint: "Nessuna conversazione ancora" }
        : {}),
    })),
    ...(exampleMode
      ? paletteConversationEntries(
          titledConversations,
          "Conversazioni di esempio",
          new Date(),
          loadPinnedIds(),
        ).map(
          (entry) => ({ ...entry, icon: MessagesSquare }),
        )
      : []),
  ];

  // Nome annunciato al focus su <main>: thread e sottorotta Stato
  // nominati, non solo la vista generica.
  const mainLabel =
    route.view === "conversations" && route.conversationId
      ? `Conversazione: ${
          titledConversations.find((item) => item.id === route.conversationId)
            ?.title ??
          viewLabels.conversations
        }`
      : route.view === "settings" &&
          typeof window !== "undefined" &&
          normalizeHashRoute(window.location.hash) === "#/settings/stato"
        ? "Impostazioni · Stato"
        : viewLabels[route.view];

  return (
    <>
      {/* Scena decorativa Frutiger Aero (bolle/pesci/onde originali). */}
      <FrutigerScene />
      <div
        className={`app-shell${exampleMode ? " app-shell--example" : ""}${
          sidebarCollapsed ? " app-shell--collapsed" : ""
        }`}
        inert={overlayOpen}
      >
        <a
          className="skip-link"
          href="#main-content"
          inert={previewModalOpen}
          onClick={(event) => {
            event.preventDefault();
            mainRef.current?.focus();
          }}
        >
          Vai al contenuto
        </a>
        <Sidebar
          inert={previewModalOpen}
          activeView={route.view}
          currentHash={window.location.hash}
          conversationId={route.conversationId}
          collapsed={sidebarCollapsed}
          onNavigate={navigate}
          onOpenPalette={openPalette}
          onToggleCollapsed={toggleSidebar}
        />

        <div className="app-main">
          {/* Nome accessibile dinamico: quando la navigazione sposta il
              focus qui, lo screen reader annuncia la vista raggiunta. */}
          <main
            className="workspace"
            id="main-content"
            ref={mainRef}
            tabIndex={-1}
            aria-label={mainLabel}
          >
            {route.view === "home" ? (
              <StartView onNavigate={navigate} />
            ) : route.view === "providers" ? (
              <ProviderView />
            ) : route.view === "settings" ? (
              <SettingsView />
            ) : route.view === "not-found" ? (
              <section aria-labelledby="not-found-title">
                <header className="page-head">
                  <div className="page-head__copy">
                    <h1 id="not-found-title">Pagina non trovata</h1>
                  </div>
                </header>
                <ViewState
                  kind="empty"
                  title="Questo indirizzo non corrisponde a nessuna schermata"
                  cause="Controlla l'indirizzo, oppure torna alla nuova conversazione."
                  action={
                    <button
                      type="button"
                      className="button button--ghost"
                      onClick={() => navigate("#/")}
                    >
                      Vai a Nuova conversazione
                    </button>
                  }
                />
              </section>
            ) : (
              <ConversationView onPreviewModalChange={setPreviewModalOpen} />
            )}
          </main>
          <StatusBar
            inert={previewModalOpen}
            viewLabel={viewLabels[route.view]}
            showConnection={sidebarCollapsed}
            onNavigate={navigate}
            onOpenPalette={openPalette}
          />
        </div>
      </div>

      <CommandPalette
        open={paletteOpen}
        commands={paletteItems}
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
