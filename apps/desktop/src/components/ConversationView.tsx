import { useEffect, useLayoutEffect, useRef, useState } from "react";
import type { FormEvent, KeyboardEvent, ReactNode } from "react";
import { ChevronDown, FileText, Terminal } from "lucide-react";
import { LiveConversation } from "../live/LiveConversation";
import { useLive } from "../live/LiveProvider";
import {
  conversations,
  type ToolCallPreview,
} from "../preview/conversations";
import { useDataSource } from "../state/DataSourceProvider";
import {
  conversationDraftKey,
  readSessionText,
  writeSessionText,
} from "../state/sessionDraft";
import { PreparedViewState, ViewState, type ViewStatus } from "./ViewState";

const COMPOSER_MAX_HEIGHT = 160;

const toolStatusLabels: Record<ToolCallPreview["status"], string> = {
  done: "Completato",
  failed: "Non riuscito",
};

const toolKindIcons = {
  file: FileText,
  shell: Terminal,
} as const;

function conversationIdFromHash(): string | null {
  const prefix = "#/conversations/";
  const { hash } = window.location;
  if (!hash.startsWith(prefix)) return null;
  const raw = hash.slice(prefix.length).split(/[/?#]/)[0];
  if (!raw) return null;
  try {
    return decodeURIComponent(raw);
  } catch {
    return raw;
  }
}

function resolveConversationId(id: string | null): string {
  return conversations.find((item) => item.id === id)?.id ?? conversations[0].id;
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

function ToolCallRow({ call }: { call: ToolCallPreview }) {
  const Icon = toolKindIcons[call.kind];
  return (
    <details className="chat-tool">
      <summary
        className="chat-tool__summary"
        aria-label={`${call.title}: ${toolStatusLabels[call.status]}`}
      >
        <Icon className="chat-tool__icon" size={15} strokeWidth={1.75} aria-hidden="true" />
        <span className="chat-tool__title">{call.title}</span>
        <span className={`chat-tool__status chat-tool__status--${call.status}`}>
          {toolStatusLabels[call.status]}
        </span>
        <ChevronDown
          className="chat-tool__chevron"
          size={14}
          strokeWidth={1.75}
          aria-hidden="true"
        />
      </summary>
      <div className="chat-tool__body">
        {call.command ? <code className="chat-tool__command">{call.command}</code> : null}
        {call.output ? <pre className="chat-tool__output">{call.output}</pre> : null}
      </div>
    </details>
  );
}

export interface ConversationViewProps {
  status?: ViewStatus;
  onRetry?: () => void;
}

export function ConversationView({ status = "ready", onRetry }: ConversationViewProps = {}) {
  const { exampleMode, setExampleMode, source } = useDataSource();
  const live = useLive();
  const [selectedId, setSelectedId] = useState(() =>
    resolveConversationId(conversationIdFromHash()),
  );
  const conversation =
    conversations.find((item) => item.id === selectedId) ?? conversations[0];
  const [input, setInput] = useState(() =>
    readSessionText(conversationDraftKey(selectedId)),
  );
  const [composerNotice, setComposerNotice] = useState<string | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  // La selezione del thread segue l'hash (#/conversations/<id>): così sidebar,
  // link diretti e select restano coerenti.
  useEffect(() => {
    function handleHashChange() {
      const nextId = resolveConversationId(conversationIdFromHash());
      setSelectedId(nextId);
      setInput(readSessionText(conversationDraftKey(nextId)));
      setComposerNotice(null);
    }
    window.addEventListener("hashchange", handleHashChange);
    return () => window.removeEventListener("hashchange", handleHashChange);
  }, []);

  // Il composer cresce con il testo fino a ~160px, poi scorre.
  useLayoutEffect(() => {
    const textarea = textareaRef.current;
    if (!textarea) return;
    textarea.style.height = "auto";
    const nextHeight = Math.min(textarea.scrollHeight, COMPOSER_MAX_HEIGHT);
    textarea.style.height = nextHeight > 0 ? `${nextHeight}px` : "";
  }, [input]);

  function selectConversation(id: string) {
    const nextId = resolveConversationId(id);
    setSelectedId(nextId);
    setInput(readSessionText(conversationDraftKey(nextId)));
    setComposerNotice(null);
    const nextHash = `#/conversations/${encodeURIComponent(nextId)}`;
    if (window.location.hash !== nextHash) {
      window.location.hash = nextHash;
    }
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

  if (status !== "ready") {
    return (
      <div className="chat-view">
        <header className="chat-head">
          <div className="chat-head__copy">
            <h1 className="chat-head__title">Conversazioni</h1>
          </div>
        </header>
        <PreparedViewState status={status} onRetry={onRetry} />
      </div>
    );
  }

  // Sorgente live: dati reali dal server locale, niente fixture. La vista live
  // gestisce caricamento, stream SSE, invio, stop e stati di errore.
  if (source === "live" && live.api !== null) {
    return <LiveConversation api={live.api} fetchImpl={live.session?.fetch} />;
  }

  if (!exampleMode) {
    return (
      <div className="chat-view">
        <header className="chat-head">
          <div className="chat-head__copy">
            <h1 className="chat-head__title">Conversazioni</h1>
          </div>
        </header>
        <ViewState
          kind="empty"
          title="Nessuna conversazione ancora"
          cause="mYagent non è ancora collegato a un server e non ci sono conversazioni salvate in locale."
          action={
            <button
              type="button"
              className="button button--ghost"
              onClick={() => setExampleMode(true)}
            >
              Apri gli esempi
            </button>
          }
        />
      </div>
    );
  }

  return (
    <div className="chat-view">
      <header className="chat-head">
        <div className="chat-head__copy">
          <h1 className="chat-head__title">{conversation.title}</h1>
        </div>
        <div className="chat-head__controls">
          <label className="chat-select">
            <span className="chat-visually-hidden">Conversazione</span>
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
        </div>
      </header>

      <section className="chat-thread" aria-label={`Conversazione: ${conversation.title}`}>
        <div className="chat-thread__scroll">
          {conversation.messages.map((message) => (
            <article className={`chat-msg chat-msg--${message.role}`} key={message.id}>
              <header className="chat-msg__byline">
                <span className="chat-msg__author">
                  {message.role === "user" ? "Tu" : "mYagent"}
                </span>
              </header>
              <p className="chat-msg__text">{renderInline(message.text)}</p>
              {message.toolCalls?.length ? (
                <div className="chat-msg__tools">
                  {message.toolCalls.map((call) => (
                    <ToolCallRow call={call} key={call.id} />
                  ))}
                </div>
              ) : null}
            </article>
          ))}
        </div>
      </section>

      <form className="chat-composer" onSubmit={handleSubmit}>
        <div className="chat-composer__field">
          <textarea
            ref={textareaRef}
            value={input}
            onChange={(event) => {
              const value = event.target.value;
              setInput(value);
              writeSessionText(conversationDraftKey(selectedId), value);
              setComposerNotice(null);
            }}
            onKeyDown={handleComposerKeyDown}
            rows={1}
            placeholder="Scrivi un messaggio…"
            aria-label="Scrivi un messaggio"
          />
        </div>
        <div className="chat-composer__actions">
          <button
            type="submit"
            className="chat-composer__send"
            disabled={!input.trim()}
            aria-describedby={!input.trim() ? "conv-send-hint" : undefined}
          >
            Invia
          </button>
          {!input.trim() ? (
            <span id="conv-send-hint" className="chat-visually-hidden">
              Scrivi prima un messaggio
            </span>
          ) : null}
        </div>
        {composerNotice ? (
          <p className="chat-composer__notice" role="status">
            {composerNotice}
          </p>
        ) : null}
      </form>
    </div>
  );
}
