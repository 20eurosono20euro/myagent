import { useEffect, useRef, useState } from "react";
import type { FormEvent, KeyboardEvent, ReactNode } from "react";
import {
  Check,
  ChevronDown,
  Circle,
  FileText,
  ListTodo,
  LoaderCircle,
  Pause,
  Play,
  Terminal,
  X,
} from "lucide-react";
import {
  conversations,
  formatConversationCost,
  formatConversationTokens,
  type ConversationTone,
  type LoopPhase,
  type LoopVerification,
  type PlanStep,
  type ToolCallPreview,
} from "../preview/conversations";

interface ConversationViewProps {
  onNotice: (message: string) => void;
}

const toolStatusLabels: Record<ToolCallPreview["status"], string> = {
  done: "Completato",
  running: "In esecuzione",
  queued: "In attesa",
};

const toolKindIcons = {
  plan: ListTodo,
  shell: Terminal,
  file: FileText,
} as const;

const loopPhaseLabels: Record<LoopPhase, string> = {
  planning: "pianificazione",
  executing: "esecuzione",
  verifying: "verifica",
  paused: "in pausa",
  done: "completato",
};

const detailsFocusableSelector =
  'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), summary, [tabindex]:not([tabindex="-1"])';

function loopVerificationLabel(status: LoopVerification, phase: LoopPhase): string {
  if (status === "verified") return "Superato dal modello";
  if (status === "failed") return "Non superato";
  return phase === "executing" || phase === "verifying" ? "In attesa" : "Non eseguito";
}

function renderInline(text: string): ReactNode[] {
  return text.split(/(`[^`]+`)/g).map((part, index) => {
    if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
      return (
        <code className="chat-inline-code" key={index}>
          {part.slice(1, -1)}
        </code>
      );
    }
    return part;
  });
}

function StepIcon({ state }: { state: PlanStep["state"] }) {
  if (state === "done") return <Check size={13} strokeWidth={2.2} aria-hidden="true" />;
  if (state === "active") {
    return (
      <LoaderCircle className="spin-slow" size={13} strokeWidth={2} aria-hidden="true" />
    );
  }
  return <Circle size={8} strokeWidth={1.5} aria-hidden="true" />;
}

function PlanList({ steps }: { steps: PlanStep[] }) {
  return (
    <ol className="plan-list">
      {steps.map((step) => (
        <li className={`plan-list__step plan-list__step--${step.state}`} key={step.id}>
          <span className="plan-list__icon" aria-hidden="true">
            <StepIcon state={step.state} />
          </span>
          <span className="plan-list__copy">
            <span className="plan-list__label">{step.label}</span>
            <span className="plan-list__meta">{step.meta}</span>
          </span>
        </li>
      ))}
    </ol>
  );
}

function ToolCallRow({ call }: { call: ToolCallPreview }) {
  const Icon = toolKindIcons[call.kind];
  return (
    <details className={`tool-card tool-card--${call.status}`} open={call.open}>
      <summary className="tool-card__summary">
        <span className="tool-card__icon" aria-hidden="true">
          <Icon size={14} strokeWidth={1.8} />
        </span>
        <span className="tool-card__title">{call.title}</span>
        <span className="tool-card__meta">{call.meta}</span>
        <span className={`tool-card__status tool-card__status--${call.status}`}>
          {toolStatusLabels[call.status]}
        </span>
        <ChevronDown className="tool-card__chevron" size={14} strokeWidth={1.7} aria-hidden="true" />
      </summary>

      <div className="tool-card__content">
        {call.command ? <code className="tool-card__command">{call.command}</code> : null}
        {call.steps ? <PlanList steps={call.steps} /> : null}
        {call.output ? <pre className="tool-card__output">{call.output}</pre> : null}
      </div>
    </details>
  );
}

function useCompactLayout(): boolean {
  const query = "(max-width: 1100px)";
  const [compact, setCompact] = useState(
    () => typeof window.matchMedia === "function" && window.matchMedia(query).matches,
  );

  useEffect(() => {
    if (typeof window.matchMedia !== "function") return;
    const media = window.matchMedia(query);
    const onChange = () => setCompact(media.matches);
    media.addEventListener?.("change", onChange);
    return () => media.removeEventListener?.("change", onChange);
  }, []);

  return compact;
}

export function ConversationView({ onNotice }: ConversationViewProps) {
  const compact = useCompactLayout();
  const [selectedId, setSelectedId] = useState(conversations[0].id);
  const conversation = conversations.find((item) => item.id === selectedId) ?? conversations[0];
  const [input, setInput] = useState("");
  const [paused, setPaused] = useState(conversations[0].tone === "waiting");
  const [composerNotice, setComposerNotice] = useState<string | null>(null);
  const [detailsOpen, setDetailsOpen] = useState(false);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const detailsButtonRef = useRef<HTMLButtonElement>(null);
  const closeDetailsRef = useRef<HTMLButtonElement>(null);
  const inspectorRef = useRef<HTMLElement>(null);

  useEffect(() => {
    if (!detailsOpen) return;
    function handleKeyDown(event: globalThis.KeyboardEvent) {
      if (event.key !== "Escape" || event.defaultPrevented) return;
      // Se sopra i dettagli c'è la palette o il drawer, Esc chiude prima quelli.
      if (document.querySelector(".palette, .drawer")) return;
      setDetailsOpen(false);
      window.requestAnimationFrame(() => detailsButtonRef.current?.focus());
    }
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [detailsOpen]);

  useEffect(() => {
    if (detailsOpen && compact) {
      window.requestAnimationFrame(() => closeDetailsRef.current?.focus());
    }
  }, [detailsOpen, compact]);

  useEffect(() => {
    if (!detailsOpen || !compact) return;
    // Trap a livello di finestra: copre anche il caso in cui un click su un'area
    // non focalizzabile del pannello sposti il focus fuori dal dialog.
    function handleTab(event: globalThis.KeyboardEvent) {
      if (event.key !== "Tab") return;
      const panel = inspectorRef.current;
      if (!panel) return;
      const focusable = [
        ...panel.querySelectorAll<HTMLElement>(detailsFocusableSelector),
      ].filter((element) => element.getClientRects().length > 0);
      const first = focusable[0];
      const last = focusable.at(-1);
      if (!first || !last) return;
      const activeElement = document.activeElement;
      if (!(activeElement instanceof HTMLElement) || !panel.contains(activeElement)) {
        event.preventDefault();
        (event.shiftKey ? last : first).focus();
        return;
      }
      if (activeElement === panel) {
        event.preventDefault();
        (event.shiftKey ? last : first).focus();
        return;
      }
      if (event.shiftKey && activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    }
    window.addEventListener("keydown", handleTab, true);
    return () => window.removeEventListener("keydown", handleTab, true);
  }, [detailsOpen, compact]);

  const isWaitingThread = conversation.tone === "waiting";
  const canPause = conversation.tone === "active" || isWaitingThread;
  const isRunning = canPause && !paused;
  const statusLabel = paused
    ? "In pausa"
    : isWaitingThread
      ? "In esecuzione"
      : conversation.statusLabel;
  const statusTone: ConversationTone = paused
    ? "waiting"
    : isWaitingThread
      ? "active"
      : conversation.tone;

  const tokenPercent = Math.min(
    100,
    Math.round((conversation.budget.tokensUsed / conversation.budget.tokensLimit) * 100),
  );
  const costPercent = Math.min(
    100,
    Math.round((conversation.budget.costUsd / conversation.budget.costLimitUsd) * 100),
  );
  const activeTask = conversation.plan.find((step) => step.state === "active");
  const completedTasks = conversation.plan.filter((step) => step.state === "done").length;
  const taskLoopLabel =
    activeTask && conversation.loop.taskIndex !== null
      ? `${conversation.loop.taskIndex} di ${conversation.plan.length} · ${activeTask.label}`
      : `${completedTasks} di ${conversation.plan.length} · completati`;

  function selectConversation(id: string) {
    const next = conversations.find((item) => item.id === id) ?? conversations[0];
    setSelectedId(next.id);
    setInput("");
    setPaused(next.tone === "waiting");
    setComposerNotice(null);
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!input.trim()) return;
    setComposerNotice("Non inviato: l'invio non è ancora collegato.");
  }

  function handleComposerKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.nativeEvent.isComposing) return;
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      event.currentTarget.form?.requestSubmit();
    }
  }

  function togglePause() {
    if (!canPause) return;
    const next = !paused;
    setPaused(next);
    onNotice(
      next
        ? "In pausa solo nell’anteprima: nessun processo è stato fermato."
        : "Ripresa solo nell’anteprima: nessun processo è stato riavviato.",
    );
  }

  function closeDetails() {
    setDetailsOpen(false);
    window.requestAnimationFrame(() => detailsButtonRef.current?.focus());
  }

  return (
    <div className="conversation-page">
      <header className="conv-toolbar">
        <div className="conv-toolbar__title">
          <h1>{conversation.title}</h1>
          <span className={`conv-status conv-status--${statusTone}`}>
            {statusTone === "active" || statusTone === "waiting" ? (
              <span className="conv-status__dot" aria-hidden="true" />
            ) : null}
            {statusLabel}
          </span>
        </div>

        <div className="conv-toolbar__controls">
          <label className="conv-select conv-select--thread">
            <span className="sr-only">Conversazione</span>
            <select
              value={selectedId}
              onChange={(event) => selectConversation(event.target.value)}
            >
              {conversations.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.title}
                </option>
              ))}
            </select>
            <ChevronDown size={14} strokeWidth={1.8} aria-hidden="true" />
          </label>

          <button
            ref={detailsButtonRef}
            type="button"
            className="button button--ghost button--sm conv-details-toggle"
            aria-expanded={detailsOpen}
            aria-controls={detailsOpen ? "conv-details" : undefined}
            onClick={() => {
              if (detailsOpen) closeDetails();
              else setDetailsOpen(true);
            }}
          >
            Dettagli
          </button>
        </div>
      </header>

      <div className={`conv-layout${detailsOpen ? " is-details-open" : ""}`}>
        {detailsOpen ? (
          <div className="conv-details-backdrop" aria-hidden="true" onClick={closeDetails} />
        ) : null}

        <section
          className="panel conv-thread"
          aria-label={`Conversazione: ${conversation.title}`}
          inert={detailsOpen && compact ? true : undefined}
        >
          <div className="conv-thread__scroll">
            {conversation.messages.map((message) => {
              if (message.role === "user") {
                return (
                  <article className="chat-message chat-message--user" key={message.id}>
                    <div className="chat-user-message">
                      <header className="chat-message__byline">
                        <strong>Tu</strong>
                        <time>{message.time}</time>
                      </header>
                      <p>{renderInline(message.text)}</p>
                    </div>
                  </article>
                );
              }
              return (
                <article className="chat-message chat-message--assistant" key={message.id}>
                  <div className="chat-message__body">
                    <header className="chat-message__byline">
                      <strong>mYagent</strong>
                      <span>{conversation.agent}</span>
                      <time>{message.time}</time>
                    </header>
                    <p className="chat-message__text">{renderInline(message.text)}</p>
                    {message.toolCalls?.map((call) => (
                      <ToolCallRow call={call} key={call.id} />
                    ))}
                  </div>
                </article>
              );
            })}

            {isRunning ? (
              <div className="chat-typing" role="status">
                <LoaderCircle className="spin-slow" size={14} strokeWidth={1.8} aria-hidden="true" />
                <span>mYagent sta scrivendo…</span>
              </div>
            ) : null}
          </div>

          <form className="conv-composer" onSubmit={handleSubmit}>
            <div className="conv-composer__box">
              <textarea
                ref={textareaRef}
                value={input}
                onChange={(event) => {
                  setInput(event.target.value);
                  setComposerNotice(null);
                }}
                onKeyDown={handleComposerKeyDown}
                rows={2}
                placeholder="Scrivi un messaggio…"
                aria-label="Scrivi un messaggio"
              />
              <div className="conv-composer__actions">
                {canPause ? (
                  <button
                    type="button"
                    className="button button--ghost button--sm"
                    onClick={togglePause}
                  >
                    {paused ? (
                      <Play size={13} strokeWidth={2} aria-hidden="true" />
                    ) : (
                      <Pause size={13} strokeWidth={2} aria-hidden="true" />
                    )}
                    {paused ? "Riprendi" : "Pausa"}
                  </button>
                ) : null}
                <button
                  type="submit"
                  className="button button--primary button--sm"
                  disabled={!input.trim()}
                  aria-describedby={input.trim() ? undefined : "conv-send-hint"}
                >
                  Invia
                </button>
                {!input.trim() ? (
                  <span id="conv-send-hint" className="sr-only">
                    Scrivi prima un messaggio
                  </span>
                ) : null}
              </div>
            </div>

            {composerNotice ? (
              <p className="conv-composer__notice" role="status">
                {composerNotice}
              </p>
            ) : null}
          </form>
        </section>

        {detailsOpen ? (
          <aside
            ref={inspectorRef}
            id="conv-details"
            className="panel conv-inspector"
            aria-labelledby="conv-details-title"
            role={compact ? "dialog" : undefined}
            aria-modal={compact ? true : undefined}
            tabIndex={compact ? -1 : undefined}
          >
            <header className="conv-inspector__head">
              <h2 id="conv-details-title">Dettagli</h2>
              <button
                ref={closeDetailsRef}
                type="button"
                className="conv-icon-button"
                aria-label="Chiudi"
                onClick={closeDetails}
              >
                <X size={16} strokeWidth={1.8} aria-hidden="true" />
              </button>
            </header>

            <div className="conv-run-meta">
              <span className="conv-run-meta__title">Esecuzione di esempio</span>
              <span>
                Agente <strong>{conversation.agent}</strong>
              </span>
            </div>

            <section className="conv-section" aria-labelledby="conv-budget-title">
              <h3 id="conv-budget-title">Budget</h3>
              <div className="conv-budget-row">
                <span>Token</span>
                <strong>
                  {formatConversationTokens(conversation.budget.tokensUsed)} /{" "}
                  {formatConversationTokens(conversation.budget.tokensLimit)}
                </strong>
              </div>
              <div
                className="progress progress--run"
                role="progressbar"
                aria-label="Token usati"
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={tokenPercent}
              >
                <span className="progress__fill" style={{ width: `${tokenPercent}%` }} />
              </div>
              <div className="conv-budget-row">
                <span>Costo stimato</span>
                <strong>
                  {formatConversationCost(conversation.budget.costUsd)} /{" "}
                  {formatConversationCost(conversation.budget.costLimitUsd)}
                </strong>
              </div>
              <div
                className="progress progress--run"
                role="progressbar"
                aria-label="Costo usato"
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={costPercent}
              >
                <span className="progress__fill" style={{ width: `${costPercent}%` }} />
              </div>
            </section>

            <section className="conv-section" aria-labelledby="conv-plan-title">
              <h3 id="conv-plan-title">Piano</h3>
              <PlanList steps={conversation.plan} />
            </section>

            <section className="conv-section" aria-labelledby="conv-context-title">
              <h3 id="conv-context-title">Contesto</h3>
              <div className="conv-context-row">
                <span>Finestra usata</span>
                <strong>{conversation.context.usedPercent}%</strong>
              </div>
              <div
                className="progress progress--run"
                role="progressbar"
                aria-label="Contesto usato"
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={conversation.context.usedPercent}
              >
                <span
                  className="progress__fill"
                  style={{ width: `${conversation.context.usedPercent}%` }}
                />
              </div>
              <div className="conv-context-row">
                <span>Cache attiva</span>
                <strong>{conversation.context.cachePercent}%</strong>
              </div>
            </section>

            <section className="conv-section" aria-labelledby="conv-permissions-title">
              <h3 id="conv-permissions-title">Permessi</h3>
              <div className="conv-chips">
                {conversation.permissions.map((permission) => (
                  <span className="conv-chip" key={permission}>
                    {permission}
                  </span>
                ))}
              </div>
            </section>

            <details className="conv-advanced">
              <summary className="conv-advanced__summary">
                <ChevronDown size={14} strokeWidth={1.8} aria-hidden="true" />
                Avanzate
              </summary>
              <div className="conv-advanced__body">
                <div className="conv-advanced__row">
                  <span>Ciclo automatico</span>
                  <strong>
                    Passaggio {conversation.loop.round} di {conversation.loop.maxRounds} ·{" "}
                    {loopPhaseLabels[conversation.loop.phase]}
                  </strong>
                </div>
                <div className="conv-advanced__row">
                  <span>Compiti</span>
                  <strong>{taskLoopLabel}</strong>
                </div>
                <div className="conv-advanced__row">
                  <span>Strumenti</span>
                  <strong>
                    {conversation.loop.innerIteration} di {conversation.loop.maxInnerIterations}{" "}
                    iterazioni
                  </strong>
                </div>
                <div className="conv-advanced__row">
                  <span>Controllo</span>
                  <strong>
                    {loopVerificationLabel(
                      conversation.loop.verificationStatus,
                      conversation.loop.phase,
                    )}
                  </strong>
                </div>
                <p className="conv-advanced__meta">
                  Controllo del modello · ripianificazioni {conversation.loop.replans}
                </p>
              </div>
            </details>
          </aside>
        ) : null}
      </div>
    </div>
  );
}
