import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Plus, Sparkles } from "lucide-react";
import { ActiveRuns } from "./components/ActiveRuns";
import type { ApprovalDecision } from "./components/ApprovalsCard";
import { ApprovalsCard } from "./components/ApprovalsCard";
import { CommandPalette } from "./components/CommandPalette";
import type { PaletteCommand } from "./components/CommandPalette";
import { ConversationView } from "./components/ConversationView";
import { MetricsRow } from "./components/MetricsRow";
import { NewTaskDrawer } from "./components/NewTaskDrawer";
import type { AutonomyLevel, NewTaskDraft } from "./components/NewTaskDrawer";
import { ProviderPool } from "./components/ProviderPool";
import { SettingsView } from "./components/SettingsView";
import { Sidebar } from "./components/Sidebar";
import { TeamOrbit } from "./components/TeamOrbit";
import { Toast } from "./components/Toast";
import type { ToastMessage } from "./components/Toast";
import { Topbar } from "./components/Topbar";
import { WorkflowCard } from "./components/WorkflowCard";
import { navItems, type NavItem } from "./config/navigation";
import {
  agents,
  approval,
  metrics,
  providers,
  runs,
  runtime,
  workflow,
} from "./preview/dashboard";

type ViewId = "dashboard" | "conversations" | "settings";

function viewFromHash(): ViewId {
  if (window.location.hash.startsWith("#/conversations")) return "conversations";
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
        : "mYagent · Centro di orchestrazione";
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
    showToast(
      `“${item.label}” è pianificata per una fase successiva. In questa anteprima sono disponibili Panoramica, Conversazioni e Impostazioni > Usage.`,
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

  const activeAgents = agents.filter((agent) => agent.state === "active").length;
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
                <header className="page-head">
                  <div className="page-head__copy">
                    <span className="page-head__eyebrow">
                      <span className="eyebrow-spark" aria-hidden="true">
                        <Sparkles size={13} strokeWidth={1.8} />
                      </span>
                      Centro operativo
                    </span>
                    <h1>Centro di orchestrazione</h1>
                    <p>Progetti, agenti e workflow in un unico spazio operativo.</p>
                  </div>
                  <div className="page-head__actions">
                    <span className="workforce-note">
                      <span className="status-dot status-dot--mint" aria-hidden="true" />
                      {activeAgents} agenti al lavoro
                    </span>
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
                  </div>
                </header>

                <MetricsRow metrics={metrics} />

                <div className="content-grid">
                  <ActiveRuns runs={runs} />
                  <ApprovalsCard
                    approval={approval}
                    decision={approvalDecision}
                    onDecision={handleApprovalDecision}
                  />
                  <TeamOrbit agents={agents} />
                  <WorkflowCard
                    name={workflow.name}
                    meta={workflow.meta}
                    progress={workflow.progress}
                    steps={workflow.steps}
                  />
                  <ProviderPool providers={providers} />
                </div>
              </>
            ) : activeView === "settings" ? (
              <SettingsView onPlanned={handleSettingsPlanned} />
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
