import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Plus, Search } from "lucide-react";
import { ActiveRuns } from "./components/ActiveRuns";
import type { ApprovalDecision } from "./components/ApprovalsCard";
import { ApprovalsCard } from "./components/ApprovalsCard";
import { CommandPalette } from "./components/CommandPalette";
import type { PaletteCommand } from "./components/CommandPalette";
import { ConversationView } from "./components/ConversationView";
import { NewTaskDrawer } from "./components/NewTaskDrawer";
import type { AutonomyLevel, NewTaskDraft } from "./components/NewTaskDrawer";
import { ProviderView } from "./components/ProviderView";
import { SettingsView } from "./components/SettingsView";
import { Sidebar } from "./components/Sidebar";
import { Toast } from "./components/Toast";
import type { ToastMessage } from "./components/Toast";
import { Topbar } from "./components/Topbar";
import { navItems, type NavItem } from "./config/navigation";
import {
  approval,
  runs,
  runtime,
} from "./preview/dashboard";

type ViewId = "dashboard" | "conversations" | "providers" | "settings";

function viewFromHash(): ViewId {
  if (window.location.hash.startsWith("#/conversations")) return "conversations";
  if (window.location.hash.startsWith("#/providers")) return "providers";
  return window.location.hash.startsWith("#/settings") ? "settings" : "dashboard";
}

export function App() {
  const [activeView, setActiveView] = useState<ViewId>(() => viewFromHash());
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [drawerFeedback, setDrawerFeedback] = useState<string | null>(null);
  const [goal, setGoal] = useState("");
  const [autonomy, setAutonomy] = useState<AutonomyLevel>("assisted");
  const [autoPrompt, setAutoPrompt] = useState(true);
  const [loopRounds, setLoopRounds] = useState(2);
  const [planReview, setPlanReview] = useState(false);
  const [toast, setToast] = useState<ToastMessage | null>(null);
  const [approvalDecision, setApprovalDecision] = useState<ApprovalDecision>("pending");
  const nextToastId = useRef(0);
  const mainRef = useRef<HTMLElement>(null);
  const overlayOpenerRef = useRef<HTMLElement | null>(null);
  const overlayWasOpen = useRef(false);
  const overlayOpen = paletteOpen || drawerOpen;

  const commands = useMemo<PaletteCommand[]>(
    () => [
      {
        id: "new-task",
        label: "Nuova attività",
        hint: "Componi",
        icon: Plus,
      },
      ...navItems.map((item) => ({
        id: item.id,
        label: item.label,
        hint: "Apri",
        icon: item.icon,
      })),
    ],
    [],
  );

  useEffect(() => {
    function onHashChange() {
      setActiveView(viewFromHash());
    }
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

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
    document.title =
      activeView === "settings"
        ? "mYagent · Impostazioni"
        : activeView === "conversations"
          ? "mYagent · Conversazione"
          : activeView === "providers"
            ? "mYagent · Provider e chiavi"
            : "mYagent";
  }, [activeView]);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.key.toLowerCase() === "k" && (event.metaKey || event.ctrlKey)) {
        if (drawerOpen) return;
        event.preventDefault();
        openPalette();
        return;
      }
      if (event.key === "Escape") {
        if (paletteOpen) setPaletteOpen(false);
        else if (drawerOpen) setDrawerOpen(false);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [drawerOpen, paletteOpen]);

  function showToast(message: string) {
    nextToastId.current += 1;
    setToast({ id: nextToastId.current, message });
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

  function openDrawer() {
    rememberOpener();
    setDrawerFeedback(null);
    setDrawerOpen(true);
  }

  function navigate(view: ViewId) {
    // La navigazione porta il focus su <main>: evita che il ripristino
    // dell'opener dell'overlay lo riporti indietro.
    overlayOpenerRef.current = null;
    const nextHash =
      view === "settings"
        ? "#/settings/usage"
        : view === "conversations"
          ? "#/conversations/usage-client"
          : view === "providers"
            ? "#/providers"
            : "#/";
    if (window.location.hash !== nextHash) {
      window.location.hash = nextHash;
    }
    setActiveView(view);
    window.requestAnimationFrame(() => mainRef.current?.focus());
  }

  function handleNavigate(item: NavItem) {
    if (item.id === "dashboard" || item.id === "conversations" || item.id === "providers" || item.id === "settings") {
      navigate(item.id);
    }
  }

  function handlePaletteSelect(id: string) {
    setPaletteOpen(false);
    if (id === "new-task") {
      openDrawer();
      return;
    }
    const item = navItems.find((candidate) => candidate.id === id);
    if (item) handleNavigate(item);
  }

  function handleApprovalDecision(decision: Exclude<ApprovalDecision, "pending">) {
    setApprovalDecision(decision);
    showToast("Decisione di esempio registrata. Nessun comando eseguito.");
  }

  function handleNewTaskSubmit(draft: NewTaskDraft) {
    const planLabel = draft.autoPrompt ? " Pianificazione automatica attiva." : "";
    setDrawerFeedback(`Anteprima: nessuna attività inviata.${planLabel}`);
    showToast(
      `Anteprima: “${draft.goal.slice(0, 48)}${
        draft.goal.length > 48 ? "…" : ""
      }” non è stata inviata.`,
    );
  }

  const todayLabel = useMemo(
    () =>
      new Intl.DateTimeFormat("it-IT", {
        weekday: "long",
        day: "numeric",
        month: "long",
      }).format(new Date()),
    [],
  );
  const dismissToast = useCallback(() => setToast(null), []);

  return (
    <>
      <div className="app-shell" inert={overlayOpen}>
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
        <Sidebar activeId={activeView} onNavigate={handleNavigate} runtime={runtime} />

        <div className="app-main">
          {activeView !== "dashboard" ? (
            <Topbar
              currentPage={
                activeView === "settings"
                  ? "Impostazioni"
                  : activeView === "conversations"
                    ? "Conversazione"
                    : "Provider & chiavi"
              }
              onOpenPalette={openPalette}
            />
          ) : null}

          <main className="workspace" id="main-content" ref={mainRef} tabIndex={-1}>
            {activeView === "dashboard" ? (
              <>
                <header className="home-head">
                  <div className="home-head__copy">
                    <span className="home-date">{todayLabel}</span>
                    <h1>Bentornato.</h1>
                    <p>Ecco dove eravamo rimasti.</p>
                  </div>
                  <div className="home-head__actions">
                    <button
                      type="button"
                      className="icon-button"
                      onClick={openPalette}
                      aria-label="Cerca o esegui un comando"
                      title="Cerca (Ctrl K)"
                    >
                      <Search size={17} strokeWidth={1.8} aria-hidden="true" />
                    </button>
                    <button
                      type="button"
                      className="button button--primary"
                      onClick={openDrawer}
                    >
                      <Plus size={16} strokeWidth={2.1} aria-hidden="true" />
                      Nuova attività
                    </button>
                  </div>
                </header>

                <div className="home-grid">
                  <ApprovalsCard
                    approval={approval}
                    decision={approvalDecision}
                    onDecision={handleApprovalDecision}
                  />
                  <ActiveRuns runs={runs} />
                </div>

                <p className="home-demo">
                  Dati di esempio · anteprima locale, nessun server collegato.
                </p>
              </>
            ) : activeView === "providers" ? (
              <ProviderView onNotice={showToast} />
            ) : activeView === "settings" ? (
              <SettingsView />
            ) : (
              <ConversationView onNotice={showToast} />
            )}
          </main>
        </div>
      </div>

      {!drawerOpen ? (
        <CommandPalette
          open={paletteOpen}
          commands={commands}
          onClose={() => setPaletteOpen(false)}
          onSelect={handlePaletteSelect}
        />
      ) : null}

      {!paletteOpen ? (
        <NewTaskDrawer
          open={drawerOpen}
          goal={goal}
          autonomy={autonomy}
          autoPrompt={autoPrompt}
          loopRounds={loopRounds}
          planReview={planReview}
          feedback={drawerFeedback}
          onGoalChange={(value) => {
            setGoal(value);
            if (drawerFeedback) setDrawerFeedback(null);
          }}
          onAutonomyChange={setAutonomy}
          onAutoPromptChange={(enabled) => {
            setAutoPrompt(enabled);
            if (!enabled) setPlanReview(false);
          }}
          onLoopRoundsChange={setLoopRounds}
          onPlanReviewChange={setPlanReview}
          onClose={() => {
            setDrawerOpen(false);
            setDrawerFeedback(null);
          }}
          onSubmit={handleNewTaskSubmit}
        />
      ) : null}

      <Toast toast={toast} onDismiss={dismissToast} raised={activeView === "conversations"} />
    </>
  );
}
