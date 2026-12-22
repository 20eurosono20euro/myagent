/**
 * Vista Conversazione in modalità live (B2).
 *
 * Flusso reale, niente fixture né successi simulati:
 * - carica conversazione + cronologia persistita (`GET /conversations/{id}`,
 *   `GET .../messages`, tutte le pagine) e l'elenco per il selettore mobile;
 * - se la conversazione ha un run attivo (`active_run_id`) riapre lo stream
 *   SSE filtrato per `run_id`, ripartendo dall'inizio del run: i delta
 *   ricostruiscono il messaggio assistente in streaming; a fine run ricarica
 *   la cronologia persistita (verità del server);
 * - invio: `POST .../messages` con `client_message_id` UUID v4 e
 *   `Idempotency-Key` automatica; il messaggio utente e il placeholder
 *   assistente compaiono subito; il testo è conservato su errore;
 * - Stop: `POST /runs/{id}/cancel` (202), conserva il testo parziale e
 *   riallinea allo stato persistito;
 * - `409 event_cursor_expired`: ricarica i messaggi e riapre una volta; se lo
 *   stream resta non disponibile lo dichiara con un avviso e un pulsante
 *   Ricarica (mai dati finti);
 * - stati loading/errore/offline/permesso con causa, azione e Riprova.
 */

import { useEffect, useLayoutEffect, useRef, useState } from "react";
import type { FormEvent, KeyboardEvent, ReactNode } from "react";
import { ChevronDown, FileText, Terminal } from "lucide-react";
import { isApiProblemError, type DesktopApi, type FetchLike } from "../api";
import { routes } from "../config/navigation";
import {
  conversationDraftKey,
  readSessionText,
  writeSessionText,
} from "../state/sessionDraft";
import { ViewState } from "../components/ViewState";
import {
  TERMINAL_RUN_STATUSES,
  cancelRun,
  formatLiveError,
  getConversation,
  getRun,
  listConversations,
  listMessages,
  messageText,
  runStatusLabels,
  sendMessage,
  toLiveError,
  toolCallStatusLabels,
  toolResultStatusLabels,
  type ContentBlock,
  type Conversation,
  type LiveError,
  type Message,
  type Run,
  type ToolCallContentBlock,
  type ToolResultContentBlock,
} from "./conversations";
import { EventCursorExpiredError, consumeEventStream } from "./sse";

const COMPOSER_MAX_HEIGHT = 160;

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

function toolStatusTone(status: string): "done" | "failed" | "muted" {
  if (status === "failed" || status === "error" || status === "denied" || status === "cancelled") {
    return "failed";
  }
  if (status === "completed" || status === "ok") return "done";
  return "muted";
}

interface ToolBlockProps {
  call: ToolCallContentBlock | null;
  result: ToolResultContentBlock | null;
}

function LiveToolBlock({ call, result }: ToolBlockProps) {
  const status = call?.status ?? result?.status ?? "running";
  const label = call
    ? (toolCallStatusLabels[status] ?? status)
    : (toolResultStatusLabels[result?.status ?? ""] ?? result?.status ?? "");
  const tone = toolStatusTone(status);
  const title = call !== null ? call.tool_name : `Risultato ${result?.tool_call_id ?? ""}`;
  let args: string | null = null;
  if (call?.arguments !== undefined) {
    try {
      args = JSON.stringify(call.arguments, null, 2);
    } catch {
      args = null;
    }
  }
  const summary = call?.result_preview ?? result?.summary ?? null;
  const Icon = call !== null ? Terminal : FileText;
  return (
    <details className="chat-tool">
      <summary className="chat-tool__summary" aria-label={`${title}: ${label}`}>
        <Icon className="chat-tool__icon" size={15} strokeWidth={1.75} aria-hidden="true" />
        <span className="chat-tool__title">{title}</span>
        <span className={`chat-tool__status chat-tool__status--${tone}`}>{label}</span>
        <ChevronDown
          className="chat-tool__chevron"
          size={14}
          strokeWidth={1.75}
          aria-hidden="true"
        />
      </summary>
      <div className="chat-tool__body">
        {args !== null ? <pre className="chat-tool__output">{args}</pre> : null}
        {call?.result_artifact ? (
          <code className="chat-tool__command">Artefatto: {call.result_artifact}</code>
        ) : null}
        {summary !== null && summary.length > 0 ? (
          <pre className="chat-tool__output">{summary}</pre>
        ) : null}
        {args === null && (summary === null || summary.length === 0) && !call?.result_artifact ? (
          <p className="chat-tool__output">Nessun dettaglio disponibile.</p>
        ) : null}
      </div>
    </details>
  );
}

/** Blocchi read-only del messaggio: testo, tool call/result, ragionamento, artefatti. */
function messageBlocks(message: Message): ReactNode[] {
  const content = message.content;
  if (typeof content === "string") {
    return content.length > 0
      ? [
          <p className="chat-msg__text" key={`${message.id}-text`}>
            {renderInline(content)}
          </p>,
        ]
      : [];
  }
  const resultsById = new Map<string, ToolResultContentBlock[]>();
  for (const block of content) {
    if (block.type === "tool_result") {
      const list = resultsById.get(block.tool_call_id) ?? [];
      list.push(block);
      resultsById.set(block.tool_call_id, list);
    }
  }
  const consumed = new Set<ToolResultContentBlock>();
  const nodes: ReactNode[] = [];
  content.forEach((block: ContentBlock, blockIndex: number) => {
    const key = `${message.id}-${blockIndex}`;
    if (block.type === "text") {
      if (block.text.length > 0) {
        nodes.push(
          <p className="chat-msg__text" key={key}>
            {renderInline(block.text)}
          </p>,
        );
      }
      return;
    }
    if (block.type === "tool_call") {
      const candidates = resultsById.get(block.tool_call_id) ?? [];
      const result = candidates.find((item) => !consumed.has(item)) ?? null;
      if (result !== null) consumed.add(result);
      nodes.push(<LiveToolBlock call={block} result={result} key={key} />);
      return;
    }
    if (block.type === "tool_result") {
      if (!consumed.has(block)) {
        nodes.push(<LiveToolBlock call={null} result={block} key={key} />);
      }
      return;
    }
    if (block.type === "reasoning" && typeof block.text === "string" && block.text.length > 0) {
      nodes.push(
        <p className="chat-msg__text" key={key}>
          {block.text}
        </p>,
      );
      return;
    }
    if (block.type === "artifact") {
      nodes.push(
        <p className="chat-msg__text" key={key}>
          {`Artefatto: ${block.name ?? block.artifact_id}`}
        </p>,
      );
    }
    // image/file: non visualizzati in questa fase (nessun caricamento allegati).
  });
  return nodes;
}

function stateKindFor(error: LiveError): "offline" | "permission" | "error" {
  if (error.kind === "offline") return "offline";
  if (error.kind === "permission") return "permission";
  return "error";
}

function stateTitleFor(error: LiveError): string {
  switch (error.kind) {
    case "offline":
      return "Server non raggiungibile";
    case "permission":
      return "Permesso negato";
    case "not-found":
      return "Conversazione non trovata";
    default:
      return "Non è stato possibile caricare la conversazione";
  }
}

export interface LiveConversationProps {
  api: DesktopApi;
  /** `fetch` condiviso con il client API (test/E2E); default `globalThis.fetch`. */
  fetchImpl?: FetchLike;
}

export function LiveConversation({ api, fetchImpl }: LiveConversationProps) {
  const resolvedFetch: FetchLike = fetchImpl ?? globalThis.fetch;

  const [conversationId, setConversationId] = useState<string | null>(() =>
    conversationIdFromHash(),
  );
  const [conversation, setConversation] = useState<Conversation | null>(null);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [messages, setMessages] = useState<Message[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<LiveError | null>(null);
  const [input, setInput] = useState(() => {
    const id = conversationIdFromHash();
    return id !== null ? readSessionText(conversationDraftKey(id)) : "";
  });
  const [sending, setSending] = useState(false);
  const [sendError, setSendError] = useState<LiveError | null>(null);
  const [streamError, setStreamError] = useState<LiveError | null>(null);
  const [streamNotice, setStreamNotice] = useState<string | null>(null);
  const [activeRunId, setActiveRunId] = useState<string | null>(null);
  const [runStatus, setRunStatus] = useState<string | null>(null);
  const [cancelling, setCancelling] = useState(false);

  const mountedRef = useRef(false);
  const conversationIdRef = useRef<string | null>(conversationId);
  const loadAbortRef = useRef<AbortController | null>(null);
  const streamAbortRef = useRef<AbortController | null>(null);
  const streamTextsRef = useRef<Map<string, string>>(new Map());
  const activeRunRef = useRef<string | null>(null);
  const sendingRef = useRef(false);
  const cancellingRef = useRef(false);
  const cursorRetriedRef = useRef<Set<string>>(new Set());
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const threadScrollRef = useRef<HTMLDivElement>(null);

  function setActiveRun(runId: string | null): void {
    activeRunRef.current = runId;
    setActiveRunId(runId);
  }

  function abortStream(): void {
    const controller = streamAbortRef.current;
    streamAbortRef.current = null;
    controller?.abort();
  }

  async function refreshConversationList(): Promise<void> {
    try {
      const items = await listConversations(api);
      if (mountedRef.current) setConversations(items);
    } catch {
      // Elenco secondario (selettore mobile): il thread resta utilizzabile.
    }
  }

  async function reloadMessagesForCurrent(): Promise<void> {
    const id = conversationIdRef.current;
    if (id === null) return;
    try {
      const items = await listMessages(api, id);
      if (mountedRef.current && conversationIdRef.current === id) {
        setMessages(items);
      }
    } catch {
      // La vista manterrà i dati già mostrati; l'errore di stream resta visibile.
    }
  }

  async function syncAfterRun(runId: string): Promise<void> {
    const id = conversationIdRef.current;
    if (id === null) return;
    try {
      const [run, items] = await Promise.all([getRun(api, runId), listMessages(api, id)]);
      if (!mountedRef.current || conversationIdRef.current !== id) return;
      setMessages(items);
      setRunStatus(run.status);
      if (TERMINAL_RUN_STATUSES.has(run.status)) {
        setActiveRun(null);
        setStreamNotice(null);
        setStreamError(null);
        setConversation((prev) => (prev === null ? prev : { ...prev, active_run_id: null }));
      } else {
        setStreamNotice(
          "Lo stream eventi si è interrotto prima della fine del run. Ricarica per riprendere.",
        );
      }
    } catch {
      if (mountedRef.current) {
        setStreamNotice("Non è stato possibile aggiornare lo stato del run. Ricarica la conversazione.");
      }
    }
  }

  async function startRunStream(runId: string): Promise<void> {
    if (!mountedRef.current) return;
    abortStream();
    const controller = new AbortController();
    streamAbortRef.current = controller;
    streamTextsRef.current.clear();
    setMessages((prev) =>
      prev.map((message) =>
        message.run_id === runId && message.role === "assistant"
          ? {
              ...message,
              content: [{ type: "text", text: "" }] satisfies ContentBlock[],
              status: "streaming",
            }
          : message,
      ),
    );
    setRunStatus((current) => current ?? "running");
    setStreamError(null);

    try {
      const result = await consumeEventStream(
        {
          baseUrl: api.client.getBaseUrl("operator"),
          getAccessToken: () => api.tokens.getAccessToken(),
          fetch: resolvedFetch,
          filters: { runId },
          after: null,
          signal: controller.signal,
          reconnect: { attempts: 1, delayMs: 600 },
          onReconnect: () => {
            if (mountedRef.current) setStreamNotice("Riconnessione allo stream eventi…");
          },
          refreshAuth: async () => {
            try {
              await api.auth.refresh();
              return true;
            } catch {
              return false;
            }
          },
        },
        (event) => {
          if (event.run_id !== undefined && event.run_id !== null && event.run_id !== runId) {
            return false;
          }
          if (event.type === "message.delta") {
            const messageId = event.data.message_id;
            const delta = event.data.delta;
            if (
              typeof messageId !== "string" ||
              typeof delta !== "string" ||
              event.data.kind === "reasoning"
            ) {
              return false;
            }
            const next = (streamTextsRef.current.get(messageId) ?? "") + delta;
            streamTextsRef.current.set(messageId, next);
            setMessages((prev) => {
              const exists = prev.some((message) => message.id === messageId);
              if (!exists) {
                const placeholder: Message = {
                  id: messageId,
                  conversation_id: conversationIdRef.current ?? "",
                  role: "assistant",
                  content: [{ type: "text", text: next }],
                  status: "streaming",
                  created_at: new Date().toISOString(),
                  run_id: runId,
                };
                return [...prev, placeholder];
              }
              return prev.map((message) =>
                message.id === messageId
                  ? {
                      ...message,
                      content: [{ type: "text", text: next }] satisfies ContentBlock[],
                      status: "streaming",
                    }
                  : message,
              );
            });
            return false;
          }
          if (event.type === "run.status") {
            const status = event.data.status;
            if (typeof status === "string") {
              setRunStatus(status);
              if (TERMINAL_RUN_STATUSES.has(status)) return true;
            }
            return false;
          }
          if (event.type === "run.completed") {
            setRunStatus(typeof event.data.status === "string" ? event.data.status : "completed");
            return true;
          }
          if (event.type === "run.error") {
            setRunStatus("failed");
            return true;
          }
          return false;
        },
      );

      if (controller.signal.aborted || !mountedRef.current) return;
      if (result.stopped === "complete" || result.stopped === "closed") {
        setStreamNotice((current) => (current === "Riconnessione allo stream eventi…" ? null : current));
        await syncAfterRun(runId);
      }
    } catch (error) {
      if (controller.signal.aborted || !mountedRef.current) return;
      if (error instanceof EventCursorExpiredError) {
        await reloadMessagesForCurrent();
        if (!cursorRetriedRef.current.has(runId)) {
          cursorRetriedRef.current.add(runId);
          if (!controller.signal.aborted) {
            void startRunStream(runId);
          }
          return;
        }
        setStreamNotice(
          "Lo stream eventi è scaduto: la cronologia è stata ricaricata. Ricarica la conversazione per continuare.",
        );
        return;
      }
      const liveError = toLiveError(error);
      if (liveError.kind === "aborted") return;
      setStreamError(liveError);
      if (liveError.kind === "offline") {
        void api.connection.check();
      } else {
        void syncAfterRun(runId);
      }
    }
  }

  async function load(id: string): Promise<void> {
    conversationIdRef.current = id;
    loadAbortRef.current?.abort();
    abortStream();
    const controller = new AbortController();
    loadAbortRef.current = controller;
    cursorRetriedRef.current.clear();
    setLoading(true);
    setLoadError(null);
    setSendError(null);
    setStreamError(null);
    setStreamNotice(null);
    setConversation(null);
    setActiveRun(null);
    setRunStatus(null);
    try {
      const [loadedConversation, loadedMessages] = await Promise.all([
        getConversation(api, id, { signal: controller.signal }),
        listMessages(api, id, { signal: controller.signal }),
      ]);
      if (controller.signal.aborted || !mountedRef.current) return;
      setConversation(loadedConversation);
      setMessages(loadedMessages);
      setInput(readSessionText(conversationDraftKey(id)));
      void refreshConversationList();
      const runId = loadedConversation.active_run_id ?? null;
      setActiveRun(runId);
      if (runId !== null) {
        setRunStatus("running");
        void startRunStream(runId);
      }
    } catch (error) {
      if (controller.signal.aborted || !mountedRef.current) return;
      const liveError = toLiveError(error);
      if (liveError.kind === "aborted") return;
      setLoadError(liveError);
      if (liveError.kind === "offline") {
        void api.connection.check();
      }
    } finally {
      if (!controller.signal.aborted && mountedRef.current) {
        setLoading(false);
      }
    }
  }

  async function handleSend(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    const id = conversationIdRef.current;
    const text = input.trim();
    if (
      id === null ||
      text.length === 0 ||
      sendingRef.current ||
      activeRunRef.current !== null
    ) {
      return;
    }
    sendingRef.current = true;
    setSending(true);
    setSendError(null);
    setStreamError(null);
    setStreamNotice(null);
    try {
      const accepted = await sendMessage(api, id, { content: text, mode: "chat" });
      if (!mountedRef.current || conversationIdRef.current !== id) return;
      const now = new Date().toISOString();
      const userMessage: Message = {
        id: accepted.user_message_id,
        conversation_id: id,
        role: "user",
        content: [{ type: "text", text }],
        status: "complete",
        created_at: now,
        completed_at: now,
        run_id: accepted.run_id,
        client_message_id: null,
      };
      const assistantMessage: Message = {
        id: accepted.assistant_message_id,
        conversation_id: id,
        role: "assistant",
        content: [{ type: "text", text: "" }],
        status: "pending",
        created_at: now,
        run_id: accepted.run_id,
        client_message_id: null,
      };
      setMessages((prev) => [...prev, userMessage, assistantMessage]);
      setInput("");
      writeSessionText(conversationDraftKey(id), "");
      setConversation((prev) => (prev === null ? prev : { ...prev, active_run_id: accepted.run_id }));
      setRunStatus("queued");
      setActiveRun(accepted.run_id);
      sendingRef.current = false;
      setSending(false);
      void startRunStream(accepted.run_id);
    } catch (error) {
      if (!mountedRef.current) return;
      const liveError = toLiveError(error);
      if (liveError.kind === "aborted") return;
      setSendError(liveError);
      if (liveError.kind === "offline") {
        void api.connection.check();
      }
    } finally {
      sendingRef.current = false;
      if (mountedRef.current) setSending(false);
    }
  }

  async function handleStop(): Promise<void> {
    const runId = activeRunRef.current;
    if (runId === null || cancellingRef.current) return;
    cancellingRef.current = true;
    setCancelling(true);
    setSendError(null);
    setStreamError(null);
    try {
      const run: Run = await cancelRun(api, runId, { reason: "user_requested" });
      if (!mountedRef.current) return;
      abortStream();
      setRunStatus(run.status);
      // Il backend conserva il parziale e finalizza il messaggio: si rilegge la
      // verità persistita invece di inventare un contenuto locale.
      await syncAfterRun(runId);
    } catch (error) {
      if (!mountedRef.current) return;
      if (isApiProblemError(error) && error.status === 409) {
        // Run già terminale: allinea allo stato persistito senza errore fittizio.
        await syncAfterRun(runId);
        return;
      }
      const liveError = toLiveError(error);
      if (liveError.kind === "aborted") return;
      setSendError(liveError);
      if (liveError.kind === "offline") {
        void api.connection.check();
      }
    } finally {
      cancellingRef.current = false;
      if (mountedRef.current) setCancelling(false);
    }
  }

  function handleComposerKeyDown(event: KeyboardEvent<HTMLTextAreaElement>): void {
    if (event.nativeEvent.isComposing) return;
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      event.currentTarget.form?.requestSubmit();
    }
  }

  function selectConversation(id: string): void {
    const nextHash = routes.conversation(id);
    if (window.location.hash !== nextHash) {
      window.location.hash = nextHash;
    }
  }

  // Selezione del thread dall'hash (#/conversations/<id>).
  useEffect(() => {
    function onHashChange(): void {
      setConversationId(conversationIdFromHash());
    }
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      loadAbortRef.current?.abort();
      abortStream();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (conversationId === null) {
      conversationIdRef.current = null;
      loadAbortRef.current?.abort();
      abortStream();
      setLoading(false);
      setConversation(null);
      setMessages([]);
      setLoadError(null);
      setActiveRun(null);
      setRunStatus(null);
      return;
    }
    if (conversationIdRef.current !== conversationId || loading) {
      void load(conversationId);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [conversationId]);

  useLayoutEffect(() => {
    const textarea = textareaRef.current;
    if (!textarea) return;
    textarea.style.height = "auto";
    const nextHeight = Math.min(textarea.scrollHeight, COMPOSER_MAX_HEIGHT);
    textarea.style.height = nextHeight > 0 ? `${nextHeight}px` : "";
  }, [input]);

  useEffect(() => {
    const scroller = threadScrollRef.current;
    if (scroller) scroller.scrollTop = scroller.scrollHeight;
  }, [messages]);

  const title = conversation !== null ? conversation.title : "Conversazioni";
  const options: Conversation[] = [];
  if (conversation !== null && !conversations.some((item) => item.id === conversation.id)) {
    options.push(conversation);
  }
  for (const item of conversations) {
    if (!options.some((existing) => existing.id === item.id)) options.push(item);
  }
  const hasInput = input.trim().length > 0;
  const errorNotice = sendError ?? streamError;
  const showEmptyConversation = !loading && loadError === null && conversation === null;

  function renderComposer(): ReactNode {
    return (
      <form className="chat-composer" onSubmit={(event) => void handleSend(event)}>
        <div className="chat-composer__field">
          <textarea
            ref={textareaRef}
            value={input}
            onChange={(event) => {
              const value = event.target.value;
              setInput(value);
              if (conversationIdRef.current !== null) {
                writeSessionText(conversationDraftKey(conversationIdRef.current), value);
              }
              setSendError(null);
            }}
            onKeyDown={handleComposerKeyDown}
            rows={1}
            placeholder="Scrivi un messaggio…"
            aria-label="Scrivi un messaggio"
            disabled={sending}
          />
        </div>
        <div className="chat-composer__actions">
          {activeRunId !== null ? (
            <button
              type="button"
              className="button button--ghost"
              onClick={() => void handleStop()}
              disabled={cancelling}
            >
              {cancelling ? "Fermo…" : "Ferma"}
            </button>
          ) : null}
          <button
            type="submit"
            className="chat-composer__send"
            disabled={!hasInput || sending || activeRunId !== null}
            aria-describedby={!hasInput ? "conv-send-hint" : undefined}
          >
            Invia
          </button>
          {!hasInput ? (
            <span id="conv-send-hint" className="chat-visually-hidden">
              Scrivi prima un messaggio
            </span>
          ) : null}
        </div>
        {errorNotice !== null ? (
          <p className="chat-composer__notice" role="alert">
            {formatLiveError(errorNotice)}
          </p>
        ) : null}
        {streamNotice !== null ? (
          <p className="chat-composer__notice" role="status">
            {streamNotice}{" "}
            <button
              type="button"
              className="button button--ghost"
              onClick={() => {
                if (conversationIdRef.current !== null) {
                  void load(conversationIdRef.current);
                }
              }}
            >
              Ricarica
            </button>
          </p>
        ) : null}
      </form>
    );
  }

  function renderBody(): ReactNode {
    if (conversationId === null) {
      return (
        <ViewState
          kind="empty"
          title="Nessuna conversazione selezionata"
          cause="Apri una conversazione dalla sidebar oppure creane una nuova dalla Home."
          action={
            <a className="button button--ghost" href={routes.home}>
              Nuova conversazione
            </a>
          }
        />
      );
    }
    if (loading) {
      return (
        <ViewState
          kind="loading"
          title="Caricamento conversazione"
          cause="Sto chiedendo conversazione e messaggi al server locale."
        />
      );
    }
    if (loadError !== null) {
      const retryable = loadError.retryable;
      return (
        <ViewState
          kind={stateKindFor(loadError)}
          title={stateTitleFor(loadError)}
          cause={loadError.cause}
          hint={loadError.action}
          action={
            retryable ? (
              <button
                type="button"
                className="button button--ghost"
                onClick={() => {
                  if (conversationIdRef.current !== null) {
                    void load(conversationIdRef.current);
                  }
                }}
              >
                Riprova
              </button>
            ) : (
              <a className="button button--ghost" href={routes.home}>
                Nuova conversazione
              </a>
            )
          }
        />
      );
    }
    if (showEmptyConversation || conversation === null) {
      return (
        <ViewState
          kind="empty"
          title="Nessuna conversazione selezionata"
          cause="Apri una conversazione dalla sidebar oppure creane una nuova dalla Home."
          action={
            <a className="button button--ghost" href={routes.home}>
              Nuova conversazione
            </a>
          }
        />
      );
    }
    return (
      <>
        {messages.length === 0 ? (
          <ViewState
            kind="empty"
            title="Nessun messaggio ancora"
            cause="Questa conversazione non contiene messaggi. Scrivi il primo messaggio qui sotto: il turno parte sul server locale."
          />
        ) : (
          <section className="chat-thread" aria-label={`Conversazione: ${conversation.title}`}>
            <div className="chat-thread__scroll" ref={threadScrollRef}>
              {messages.map((message) => {
                const blocks = messageBlocks(message);
                const text = messageText(message);
                const isAssistant = message.role === "assistant";
                const pending =
                  isAssistant &&
                  (message.status === "pending" || message.status === "streaming") &&
                  text.length === 0;
                return (
                  <article className={`chat-msg chat-msg--${message.role}`} key={message.id}>
                    <header className="chat-msg__byline">
                      <span className="chat-msg__author">
                        {message.role === "user" ? "Tu" : "mYagent"}
                      </span>
                    </header>
                    {pending ? <p className="chat-msg__text">Sto scrivendo…</p> : blocks}
                    {isAssistant && message.status === "cancelled" ? (
                      <p className="chat-composer__notice" role="status">
                        Risposta interrotta: il testo parziale è conservato.
                      </p>
                    ) : null}
                    {isAssistant && message.status === "failed" ? (
                      <p className="chat-composer__notice" role="alert">
                        {typeof message.error?.message === "string" && message.error.message.length > 0
                          ? message.error.message
                          : "La risposta non è riuscita."}
                      </p>
                    ) : null}
                  </article>
                );
              })}
            </div>
          </section>
        )}
        {renderComposer()}
      </>
    );
  }

  return (
    <div className="chat-view">
      <header className="chat-head">
        <div className="chat-head__copy">
          <h1 className="chat-head__title">{title}</h1>
        </div>
        <div className="chat-head__controls">
          {runStatus !== null ? (
            <span className="chat-run-status" aria-live="polite">
              {runStatusLabels[runStatus] ?? runStatus}
            </span>
          ) : null}
          {options.length > 1 ? (
            <label className="chat-select">
              <span className="chat-visually-hidden">Conversazione</span>
              <select
                value={conversationId ?? ""}
                onChange={(event) => selectConversation(event.target.value)}
              >
                {options.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.title}
                  </option>
                ))}
              </select>
              <ChevronDown size={14} strokeWidth={1.8} aria-hidden="true" />
            </label>
          ) : null}
        </div>
      </header>
      {renderBody()}
    </div>
  );
}
