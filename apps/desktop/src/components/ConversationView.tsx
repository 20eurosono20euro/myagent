import { useEffect, useMemo, useRef, useState } from "react";
import type { FormEvent, KeyboardEvent, ReactNode } from "react";
import {
  Check,
  ChevronDown,
  Circle,
  Cpu,
  FileText,
  ListTodo,
  LoaderCircle,
  Play,
  Send,
  Square,
  Terminal,
} from "lucide-react";
import {
  conversationModels,
  conversations,
  formatConversationCost,
  formatConversationTokens,
  slashCommands,
  type ConversationTone,
  type LoopPhase,
  type LoopVerification,
  type PlanStep,
  type ToolCallPreview,
} from "../preview/conversations";
import { BrandMark } from "./BrandMark";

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

const toneDots: Record<ConversationTone, string> = {
  active: "active",
  waiting: "waiting",
  queued: "queued",
  done: "done",
};

const loopPhaseLabels: Record<LoopPhase, string> = {
  planning: "pianificazione",
  executing: "esecuzione",
  verifying: "verifica",
  paused: "in pausa",
  done: "completato",
};

function loopVerificationLabel(status: LoopVerification, phase: LoopPhase): string {
  if (status === "verified") return "superata · modello";
  if (status === "failed") return "non superata";
  return phase === "executing" || phase === "verifying" ? "in attesa" : "non verificata";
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
  if (state === "done") return <Check size={12} strokeWidth={2.3} aria-hidden="true" />;
  if (state === "active") {
    return (
      <LoaderCircle className="spin-slow" size={13} strokeWidth={2} aria-hidden="true" />
    );
  }
  return <Circle size={8} strokeWidth={1.5} aria-hidden="true" />;
}

function ToolCallCard({ call }: { call: ToolCallPreview }) {
  const Icon = toolKindIcons[call.kind];
  return (
    <details className={`tool-card tool-card--${call.kind} tool-card--${call.status}`} open={call.open}>
      <summary className="tool-card__summary">
        <span className="tool-card__icon" aria-hidden="true">
          <Icon size={14} strokeWidth={1.8} />
        </span>
        <span className="tool-card__copy">
          <span className="tool-card__title">{call.title}</span>
          <span className="tool-card__meta">{call.meta}</span>
        </span>
        <span className={`tool-card__status tool-card__status--${call.status}`}>
          {toolStatusLabels[call.status]}
        </span>
        <ChevronDown className="tool-card__chevron" size={15} strokeWidth={1.7} aria-hidden="true" />
      </summary>

      <div className="tool-card__content">
        {call.command ? (
          <code className="tool-card__command">
            <Terminal size={12} strokeWidth={1.8} aria-hidden="true" />
            <span>{call.command}</span>
          </code>
        ) : null}
        {call.steps ? (
          <ol className="tool-plan">
            {call.steps.map((step) => (
              <li className={`tool-plan__step tool-plan__step--${step.state}`} key={step.id}>
                <span className="tool-plan__icon" aria-hidden="true">
                  <StepIcon state={step.state} />
                </span>
                <span className="tool-plan__copy">
                  <span className="tool-plan__label">{step.label}</span>
                  <span className="tool-plan__meta">{step.meta}</span>
                </span>
              </li>
            ))}
          </ol>
        ) : null}
        {call.output ? <pre className="tool-card__output">{call.output}</pre> : null}
      </div>
    </details>
  );
}

export function ConversationView({ onNotice }: ConversationViewProps) {
  const [selectedId, setSelectedId] = useState(conversations[0].id);
  const conversation = conversations.find((item) => item.id === selectedId) ?? conversations[0];
  const [modelId, setModelId] = useState(conversation.modelId);
  const [input, setInput] = useState("");
  const [isPaused, setIsPaused] = useState(false);
  const [composerNotice, setComposerNotice] = useState<string | null>(null);
  const [suggestionIndex, setSuggestionIndex] = useState(0);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    setModelId(conversation.modelId);
    setInput("");
    setIsPaused(false);
    setComposerNotice(null);
    setSuggestionIndex(0);
  }, [conversation.id, conversation.modelId]);

  useEffect(() => {
    setSuggestionIndex(0);
  }, [input]);

  const selectedModel =
    conversationModels.find((model) => model.id === modelId) ?? conversationModels[0];
  const isActive = conversation.tone === "active";
  const isPausedNow = isActive && isPaused;
  const isRunning = isActive && !isPaused;
  const statusLabel = isPausedNow ? "In pausa" : conversation.statusLabel;
  const statusTone: ConversationTone = isPausedNow ? "waiting" : conversation.tone;
  const tokenPercent = Math.min(
    100,
    Math.round((conversation.budget.tokensUsed / conversation.budget.tokensLimit) * 100),
  );
  const costPercent = Math.min(
    100,
    Math.round((conversation.budget.costUsd / conversation.budget.costLimitUsd) * 100),
  );
  const callEvents = conversation.messages.flatMap((message) => message.toolCalls ?? []);
  const activeTask = conversation.plan.find((step) => step.state === "active");
  const completedTasks = conversation.plan.filter((step) => step.state === "done").length;
  const taskLoopLabel =
    activeTask && conversation.loop.taskIndex
      ? `${conversation.loop.taskIndex}/${conversation.plan.length} · ${activeTask.label}`
      : `${completedTasks}/${conversation.plan.length} · completati`;
  const suggestions = useMemo(() => {
    if (!input.startsWith("/") || input.includes(" ")) return [];
    const query = input.slice(1).toLowerCase();
    return slashCommands
      .filter((command) => command.command.slice(1).startsWith(query))
      .slice(0, 5);
  }, [input]);
  const activeSuggestion = suggestions[suggestionIndex] ?? suggestions[0];
  const suggestionListId = "conversation-command-menu";

  function applySuggestion(command: string) {
    setInput(`${command} `);
    setComposerNotice(null);
    window.requestAnimationFrame(() => textareaRef.current?.focus());
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!input.trim()) return;
    setComposerNotice(
      "Anteprima locale: nessun messaggio inviato. Il client API sarà collegato in Fase 4.",
    );
  }

  function handleComposerKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.nativeEvent.isComposing) return;
    if (suggestions.length > 0) {
      if (event.key === "ArrowDown") {
        event.preventDefault();
        setSuggestionIndex((index) => (index + 1) % suggestions.length);
        return;
      }
      if (event.key === "ArrowUp") {
        event.preventDefault();
        setSuggestionIndex(
          (index) => (index - 1 + suggestions.length) % suggestions.length,
        );
        return;
      }
      if (event.key === "Enter" && activeSuggestion) {
        event.preventDefault();
        applySuggestion(activeSuggestion.command);
        return;
      }
    }
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      event.currentTarget.form?.requestSubmit();
    }
  }

  function togglePause() {
    if (!isActive) return;
    const next = !isPaused;
    setIsPaused(next);
    onNotice(
      next
        ? "Anteprima locale: run messo in pausa solo nell’interfaccia. Nessun processo è stato fermato."
        : "Anteprima locale: run ripreso solo nell’interfaccia. Nessun processo è stato riavviato.",
    );
  }

  return (
    <div className="conversation-page">
      <header className="conv-toolbar">
        <div className="conv-toolbar__title">
          <span className="panel__eyebrow">Conversazione</span>
          <div className="conv-toolbar__headline">
            <h1>{conversation.title}</h1>
            <span className="conv-project">{conversation.project}</span>
            <span className={`status-chip status-chip--${statusTone}`}>
              {statusTone === "active" || statusTone === "waiting" ? (
                <span className="status-chip__dot" aria-hidden="true" />
              ) : null}
              {statusLabel}
            </span>
          </div>
        </div>

        <div className="conv-toolbar__actions">
          <div className="conv-model">
            <Cpu size={14} strokeWidth={1.8} aria-hidden="true" />
            <span className="conv-model__label">Modello</span>
            <span className="conv-model__control">
              <select
                value={modelId}
                aria-label="Modello attivo"
                onChange={(event) => setModelId(event.target.value)}
              >
                {conversationModels.map((model) => (
                  <option key={model.id} value={model.id}>
                    {model.name}
                  </option>
                ))}
              </select>
              <ChevronDown size={13} strokeWidth={1.8} aria-hidden="true" />
            </span>
            <span className="conv-model__meta">
              {selectedModel.provider} · {selectedModel.meta}
            </span>
          </div>
          <span className="soft-badge">demo</span>
        </div>
      </header>

      <div className="conv-layout">
        <aside className="panel conv-history" aria-label="Cronologia delle conversazioni">
          <header className="panel__head">
            <div>
              <span className="panel__eyebrow">Cronologia</span>
              <h2>Conversazioni</h2>
            </div>
            <span className="panel__meta">{conversations.length} thread</span>
          </header>

          <ul className="conv-history__list">
            {conversations.map((item) => {
              const selected = item.id === conversation.id;
              return (
                <li key={item.id}>
                  <button
                    type="button"
                    className={`conv-history__item${selected ? " is-selected" : ""}`}
                    aria-current={selected ? "true" : undefined}
                    onClick={() => setSelectedId(item.id)}
                  >
                    <span
                      className={`conv-history__dot conv-history__dot--${toneDots[item.tone]}`}
                      aria-hidden="true"
                    />
                    <span className="conv-history__copy">
                      <strong>{item.title}</strong>
                      <span>{item.summary}</span>
                    </span>
                    <span className="conv-history__time">{item.time}</span>
                  </button>
                </li>
              );
            })}
          </ul>

          <footer className="conv-history__foot">
            <span className="status-dot status-dot--amber" aria-hidden="true" />
            Thread dimostrativi · nessun server collegato
          </footer>
        </aside>

        <section className="panel conv-thread" aria-label={`Conversazione: ${conversation.title}`}>
          <div className="conv-thread__scroll">
            {conversation.messages.map((message) => {
              if (message.role === "user") {
                return (
                  <article className="chat-message chat-message--user" key={message.id}>
                    <div className="chat-user-bubble">
                      <p>{renderInline(message.text)}</p>
                      <time>{message.time}</time>
                    </div>
                  </article>
                );
              }
              return (
                <article className="chat-message chat-message--assistant" key={message.id}>
                  <BrandMark size={29} className="chat-avatar" />
                  <div className="chat-message__body">
                    <div className="chat-message__byline">
                      <strong>mYagent</strong>
                      <span>{conversation.agent}</span>
                      <time>{message.time}</time>
                    </div>
                    <p className="chat-message__text">{renderInline(message.text)}</p>
                    {message.toolCalls?.map((call) => (
                      <ToolCallCard call={call} key={call.id} />
                    ))}
                  </div>
                </article>
              );
            })}

            {isRunning ? (
              <div className="chat-typing" role="status">
                <BrandMark size={22} className="chat-typing__avatar" />
                <span className="chat-typing__copy">
                  <LoaderCircle className="spin-slow" size={14} strokeWidth={1.8} aria-hidden="true" />
                  mYagent sta elaborando…
                </span>
              </div>
            ) : null}
          </div>

          <form className="conv-composer" onSubmit={handleSubmit}>
            <div className="conv-composer__box">
              {suggestions.length > 0 ? (
                <div
                  className="conv-command-menu"
                  id={suggestionListId}
                  role="listbox"
                  aria-label="Comandi slash disponibili"
                >
                  {suggestions.map((command, index) => {
                    const active = index === suggestionIndex;
                    return (
                      <button
                        key={command.id}
                        id={`conv-command-${command.id}`}
                        type="button"
                        role="option"
                        aria-selected={active}
                        className={`conv-command-menu__item${active ? " is-active" : ""}`}
                        onMouseEnter={() => setSuggestionIndex(index)}
                        onMouseDown={(event) => event.preventDefault()}
                        onClick={() => applySuggestion(command.command)}
                      >
                        <code>{command.command}</code>
                        <span>{command.description}</span>
                      </button>
                    );
                  })}
                </div>
              ) : null}

              <textarea
                ref={textareaRef}
                value={input}
                onChange={(event) => {
                  setInput(event.target.value);
                  setComposerNotice(null);
                }}
                onKeyDown={handleComposerKeyDown}
                rows={2}
                placeholder="Scrivi un messaggio… digita / per i comandi"
                aria-label="Scrivi un messaggio"
                aria-controls={suggestions.length > 0 ? suggestionListId : undefined}
                aria-expanded={suggestions.length > 0}
                aria-activedescendant={
                  suggestions.length > 0 && activeSuggestion
                    ? `conv-command-${activeSuggestion.id}`
                    : undefined
                }
              />

              <div className="conv-composer__footer">
                <div className="conv-composer__hints">
                  <span>
                    <kbd>/</kbd> comandi
                  </span>
                  <span>
                    <kbd>Shift</kbd> + <kbd>Invio</kbd> nuova riga
                  </span>
                </div>
                <div className="conv-composer__actions">
                  {isActive ? (
                    <button
                      type="button"
                      className="button button--ghost button--sm"
                      onClick={togglePause}
                    >
                      {isPausedNow ? (
                        <Play size={13} strokeWidth={2} aria-hidden="true" />
                      ) : (
                        <Square size={12} strokeWidth={2} aria-hidden="true" />
                      )}
                      {isPausedNow ? "Riprendi" : "Ferma"}
                    </button>
                  ) : null}
                  <button
                    type="submit"
                    className="button button--primary button--sm"
                    disabled={!input.trim()}
                  >
                    <Send size={13} strokeWidth={2} aria-hidden="true" />
                    Invia
                  </button>
                </div>
              </div>
            </div>

            {composerNotice ? (
              <p className="conv-composer__notice" role="status">
                {composerNotice}
              </p>
            ) : null}

            <p className="conv-composer__disclaimer">
              Anteprima locale · i messaggi non vengono inviati al runtime.
            </p>
          </form>
        </section>

        <aside className="panel conv-inspector" aria-label="Dettagli dell'esecuzione">
          <header className="panel__head">
            <div>
              <span className="panel__eyebrow">Esecuzione</span>
              <h2>Dettagli run</h2>
            </div>
            <span className="soft-badge">demo</span>
          </header>

          <div className="conv-run-meta">
            <code>run_demo_{conversation.id.replace(/-/g, "_")}</code>
            <span>
              agente <strong>{conversation.agent}</strong>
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
              aria-label="Budget token utilizzato"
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
              aria-label="Budget costo utilizzato"
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={costPercent}
            >
              <span className="progress__fill" style={{ width: `${costPercent}%` }} />
            </div>
          </section>

          <section className="conv-section conv-loop" aria-labelledby="conv-loop-title">
            <div className="conv-loop__head">
              <h3 id="conv-loop-title">Loop annidati</h3>
              <span className="conv-loop__badge">Auto Prompting</span>
            </div>
            <div className={`conv-loop__round conv-loop__round--${conversation.loop.phase}`}>
              <div className="conv-loop__round-head">
                <span>
                  Round{" "}
                  <strong>
                    {conversation.loop.round}/{conversation.loop.maxRounds}
                  </strong>
                </span>
                <span className="conv-loop__phase">
                  {loopPhaseLabels[conversation.loop.phase]}
                </span>
              </div>

              <div className="conv-loop__branch">
                <div className="conv-loop__line">
                  <ListTodo size={12} strokeWidth={1.8} aria-hidden="true" />
                  <span>Task loop</span>
                  <strong>{taskLoopLabel}</strong>
                </div>
                <ol className="conv-plan">
                  {conversation.plan.map((step) => (
                    <li className={`conv-plan__step conv-plan__step--${step.state}`} key={step.id}>
                      <span className="conv-plan__icon" aria-hidden="true">
                        <StepIcon state={step.state} />
                      </span>
                      <span className="conv-plan__copy">
                        <span className="conv-plan__label">{step.label}</span>
                        <span className="conv-plan__meta">{step.meta}</span>
                      </span>
                    </li>
                  ))}
                </ol>
                <div className="conv-loop__line conv-loop__line--inner">
                  <Terminal size={12} strokeWidth={1.8} aria-hidden="true" />
                  <span>Tool loop</span>
                  <strong>
                    {conversation.loop.innerIteration}/{conversation.loop.maxInnerIterations}{" "}
                    iterazioni
                  </strong>
                </div>
              </div>

              <div className="conv-loop__branch conv-loop__branch--verify">
                <div className="conv-loop__line">
                  <Check size={12} strokeWidth={2} aria-hidden="true" />
                  <span>Verifier</span>
                  <strong>
                    {loopVerificationLabel(
                      conversation.loop.verificationStatus,
                      conversation.loop.phase,
                    )}
                  </strong>
                </div>
                <div className="conv-loop__meta">
                  model_self_review · replan {conversation.loop.replans}
                </div>
              </div>
            </div>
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
              aria-label="Contesto utilizzato"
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

          {callEvents.length > 0 ? (
            <section className="conv-section" aria-labelledby="conv-events-title">
              <h3 id="conv-events-title">Eventi</h3>
              <ul className="conv-events">
                {callEvents.slice(-4).map((call) => (
                  <li className="conv-event" key={call.id}>
                    <span
                      className={`conv-event__dot conv-event__dot--${call.status}`}
                      aria-hidden="true"
                    />
                    <span>{call.title}</span>
                    <span className="conv-event__status">{toolStatusLabels[call.status]}</span>
                  </li>
                ))}
              </ul>
            </section>
          ) : null}
        </aside>
      </div>
    </div>
  );
}
