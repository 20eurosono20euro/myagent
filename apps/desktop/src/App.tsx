import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Plus } from "lucide-react";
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

  const commands = useMemo<PaletteCommand[]>(
    () => [
      {
        id: "new-task",
        label: "Nuova attività",
        group: "Azioni",
        hint: "Apri composer",
        icon: Plus,
        available: true,
      },
      ...navItems.map((item) => ({
        id: item.id,
        label: item.label,
        group: item.group,
        hint: item.available ? "Apri" : "Pianificato",
        icon: item.icon,
        available: item.available,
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
    document.title =
      activeView === "settings"
        ? "mYagent · Impostazioni"
        : activeView === "conversations"
          ? "mYagent · Conversazione"
          : activeView === "providers"
            ? "mYagent · Provider & chiavi"
            : "mYagent · Panoramica";
  }, [activeView]);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.key.toLowerCase() === "k" && (event.metaKey || event.ctrlKey)) {
        if (drawerOpen) return;
        event.preventDefault();
        setPaletteOpen(true);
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

  function navigate(view: ViewId) {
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
  }

  function handleNavigate(item: NavItem) {
    if (item.id === "dashboard") {
      navigate("dashboard");
      return;
    }
    if (item.id === "settings") {
      navigate("settings");
      return;
    }
    if (item.id === "conversations") {
      navigate("conversations");
      return;
    }
    if (item.id === "providers") {
      navigate("providers");
      return;
    }
    showToast(
      `“${item.label}” è pianificata per una fase successiva. In questa anteprima sono disponibili Panoramica, Conversazioni, Provider & chiavi e Impostazioni > Usage.`,
    );
  }

  function handlePaletteSelect(id: string) {
    setPaletteOpen(false);
    if (id === "new-task") {
      setDrawerFeedback(null);
      setDrawerOpen(true);
      return;
    }
    const item = navItems.find((candidate) => candidate.id === id);
    if (item) handleNavigate(item);
  }

  function handleSettingsPlanned(label: string) {
    showToast(
      `“${label}” è pianificata per una fase successiva. In questa anteprima è attiva solo la sezione Usage.`,
    );
  }

  function handleApprovalDecision(decision: Exclude<ApprovalDecision, "pending">) {
    setApprovalDecision(decision);
    showToast(
      "Anteprima locale: la decisione è stata registrata solo nell’interfaccia. Nessun comando è stato eseguito.",
    );
  }

  function handleNewTaskSubmit(draft: NewTaskDraft) {
    const loopLabel = draft.autoPrompt
      ? `Auto Prompting attivo, ${draft.loopRounds} round massimi`
      : "Auto Prompting disattivato";
    const planLabel = draft.planReview ? " · Plan Review attivo" : "";
    const feedback = `Anteprima: nessuna attività è stata inviata. ${loopLabel}${planLabel}. Il runtime sarà collegato in Fase 4.`;
    setDrawerFeedback(feedback);
    showToast(
      `Anteprima: “${draft.goal.slice(0, 48)}${
        draft.goal.length > 48 ? "…" : ""
      }” non è stata inviata. Il runtime sarà collegato in Fase 4.`,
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
  const overlayOpen = paletteOpen || drawerOpen;
  const dismissToast = useCallback(() => setToast(null), []);

  return (
    <>
      <div className="app-shell" inert={overlayOpen}>
        <a className="skip-link" href="#main-content">
          Vai al contenuto
        </a>
        <Sidebar activeId={activeView} onNavigate={handleNavigate} runtime={runtime} />

        <div className="app-main">
          <Topbar
            currentPage={
              activeView === "settings"
                ? "Impostazioni"
                : activeView === "conversations"
                  ? "Conversazione"
                  : activeView === "providers"
                    ? "Provider & chiavi"
                    : "Panoramica"
            }
            onOpenPalette={() => setPaletteOpen(true)}
            onNewTask={() => {
              setDrawerFeedback(null);
              setDrawerOpen(true);
            }}
          />

          <main className="workspace" id="main-content">
            {activeView === "dashboard" ? (
              <>
                <header className="home-head">
                  <div className="home-head__copy">
                    <span className="home-date">{todayLabel}</span>
                    <h1>Bentornato.</h1>
                    <p>Ecco dove eravamo rimasti.</p>
                  </div>
                  <button
                    type="button"
                    className="button button--primary"
                    onClick={() => {
                      setDrawerFeedback(null);
                      setDrawerOpen(true);
                    }}
                  >
                    <Plus size={16} strokeWidth={2.1} aria-hidden="true" />
                    Nuova attività
                  </button>
                </header>

                <div className="home-grid">
                  <ActiveRuns runs={runs} />
                  <ApprovalsCard
                    approval={approval}
                    decision={approvalDecision}
                    onDecision={handleApprovalDecision}
                  />
                </div>

                <p className="home-demo">
                  Dati demo · questa è un’anteprima locale, nessun server è collegato.
                </p>
              </>
            ) : activeView === "providers" ? (
              <ProviderView onNotice={showToast} />
            ) : activeView === "settings" ? (
              <SettingsView
                onPlanned={handleSettingsPlanned}
                onOpenProviders={() => navigate("providers")}
              />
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
