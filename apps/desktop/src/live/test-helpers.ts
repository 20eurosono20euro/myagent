/**
 * Fake backend live per i test Vitest (B2): `fetch` mockato con stato reale
 * (conversazioni, messaggi, run, eventi SSE con replay/cursore), autenticazione
 * Bearer, refresh token e iniezione di errori. Nessuna rete, nessun timer
 * interno: i test pilotano esplicitamente delta, completamento e cancel.
 */

import type { FetchLike } from "../api";
import type { ContentBlock, Conversation, Message } from "./conversations";

export const TEST_OPERATOR_BASE_URL = "http://127.0.0.1:8765/api/v1";
export const TEST_ADMIN_BASE_URL = "http://127.0.0.1:8766/api/v1";
export const TEST_ACCESS_TOKEN = "at_live_test";
export const TEST_REFRESH_TOKEN = "rt_live_test";

const UUID_V4 = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

export interface FakeRequest {
  method: string;
  url: string;
  path: string;
  query: URLSearchParams;
  headers: Record<string, string>;
  body: unknown;
}

export interface FakeConversationState {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
  active_run_id: string | null;
  messages: Message[];
}

export interface FakeRunState {
  id: string;
  conversationId: string;
  status: string;
  assistantMessageId: string;
  userMessageId: string;
}

interface StoredEvent {
  seq: number;
  runId: string | null;
  conversationId: string | null;
  type: string;
  data: Record<string, unknown>;
  text: string;
}

interface SseSubscriber {
  runId: string | null;
  conversationId: string | null;
  lastSeq: number;
  enqueue: (event: StoredEvent) => void;
  cleanup: () => void;
}

export interface SseFilter {
  runId?: string;
  conversationId?: string;
}

export interface FailureRule {
  match: (request: FakeRequest) => boolean;
  response: (request: FakeRequest) => Response;
}

export interface FakeLiveServer {
  fetch: FetchLike;
  requests: FakeRequest[];
  sseRequests: string[];
  conversations: Map<string, FakeConversationState>;
  runs: Map<string, FakeRunState>;
  events: StoredEvent[];
  /** Aggiunge una risposta d'errore/eccezione valida una sola volta. */
  addFailure: (match: (request: FakeRequest) => boolean, response: (request: FakeRequest) => Response) => void;
  createConversationRecord: (input?: { id?: string; title?: string }) => FakeConversationState;
  addCompletedConversation: (input: {
    id?: string;
    title: string;
    userText: string;
    assistantContent: ContentBlock[];
    runId?: string;
  }) => FakeConversationState;
  addActiveConversation: (input: {
    id?: string;
    title: string;
    userText: string;
    priorDeltas: string[];
    runId?: string;
  }) => { conversation: FakeConversationState; runId: string; assistantMessageId: string };
  emitDelta: (runId: string, delta: string) => void;
  completeRun: (runId: string) => void;
  failRun: (runId: string, message: string) => void;
  cancelRun: (runId: string) => void;
  waitForSse: (filter?: SseFilter, timeoutMs?: number) => Promise<void>;
  requestsOf: (method: string, pathPrefix: string) => FakeRequest[];
}

function headersToRecord(headers: RequestInit["headers"]): Record<string, string> {
  const result: Record<string, string> = {};
  if (headers === undefined) return result;
  if (headers instanceof Headers) {
    headers.forEach((value, key) => {
      result[key.toLowerCase()] = value;
    });
    return result;
  }
  if (Array.isArray(headers)) {
    for (const entry of headers) {
      const [key, value] = entry;
      if (key !== undefined && value !== undefined) result[key.toLowerCase()] = value;
    }
    return result;
  }
  for (const [key, value] of Object.entries(headers)) {
    result[key.toLowerCase()] = value;
  }
  return result;
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function problemResponse(status: number, code: string, detail: string, action?: string): Response {
  const body: Record<string, unknown> = {
    type: `https://myagent.dev/problems/${code}`,
    title: detail,
    status,
    detail,
    code,
    trace_id: "tr_fake_live",
    errors: [],
  };
  if (action !== undefined) body.action = action;
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/problem+json", "X-Request-Id": "tr_fake_live" },
  });
}

function textBlocks(text: string): ContentBlock[] {
  return [{ type: "text", text }];
}

function messageText(content: Message["content"]): string {
  if (typeof content === "string") return content;
  return content
    .filter((block): block is Extract<ContentBlock, { type: "text" }> => block.type === "text")
    .map((block) => block.text)
    .join("");
}

export function createFakeLiveServer(): FakeLiveServer {
  let conversationCounter = 0;
  let runCounter = 0;
  let messageCounter = 0;
  let eventCounter = 0;
  let expectedAccessToken = TEST_ACCESS_TOKEN;
  let expectedRefreshToken = TEST_REFRESH_TOKEN;
  let refreshCounter = 0;

  const conversations = new Map<string, FakeConversationState>();
  const runs = new Map<string, FakeRunState>();
  const events: StoredEvent[] = [];
  const requests: FakeRequest[] = [];
  const sseRequests: string[] = [];
  const failures: FailureRule[] = [];
  const subscribers = new Set<SseSubscriber>();
  const sseWaiters: Array<{ filter: SseFilter; resolve: () => void; timer: ReturnType<typeof setTimeout> }> = [];

  function nowIso(): string {
    return "2026-12-22T10:00:00.000Z";
  }

  function conversationJson(state: FakeConversationState): Conversation {
    return {
      id: state.id,
      project_id: null,
      title: state.title,
      default_model: null,
      status: "active",
      last_message_at: null,
      last_message_preview: null,
      active_run_id: state.active_run_id,
      message_count: state.messages.length,
      created_at: state.created_at,
      updated_at: state.updated_at,
    };
  }

  function runJson(run: FakeRunState): Record<string, unknown> {
    return {
      id: run.id,
      kind: "chat",
      status: run.status,
      mode: "chat",
      conversation_id: run.conversationId,
      project_id: null,
      created_at: nowIso(),
    };
  }

  function matchesFilter(event: StoredEvent, filter: SseFilter): boolean {
    if (filter.runId !== undefined && event.runId !== filter.runId) return false;
    if (filter.conversationId !== undefined && event.conversationId !== filter.conversationId) {
      return false;
    }
    return true;
  }

  function emitEvent(
    type: string,
    runId: string | null,
    conversationId: string | null,
    data: Record<string, unknown>,
  ): StoredEvent {
    eventCounter += 1;
    const seq = eventCounter;
    const envelope = {
      id: `evt_${seq}`,
      seq,
      ts: nowIso(),
      type,
      workspace_id: "ws_test",
      ...(runId !== null ? { run_id: runId } : {}),
      ...(conversationId !== null ? { conversation_id: conversationId } : {}),
      data,
      schema_version: 1,
    };
    const text = `id: ${seq}\nevent: ${type}\ndata: ${JSON.stringify(envelope)}\n\n`;
    const event: StoredEvent = { seq, runId, conversationId, type, data, text };
    events.push(event);
    for (const subscriber of [...subscribers]) {
      if (event.seq <= subscriber.lastSeq) continue;
      if (!matchesFilter(event, { ...(subscriber.runId !== null ? { runId: subscriber.runId } : {}), ...(subscriber.conversationId !== null ? { conversationId: subscriber.conversationId } : {}) })) {
        continue;
      }
      subscriber.lastSeq = event.seq;
      subscriber.enqueue(event);
    }
    return event;
  }

  function findConversation(id: string): FakeConversationState | undefined {
    return conversations.get(id);
  }

  function findMessage(conversation: FakeConversationState, id: string): Message | undefined {
    return conversation.messages.find((message) => message.id === id);
  }

  function addMessage(
    conversation: FakeConversationState,
    input: {
      id?: string;
      role: Message["role"];
      content: Message["content"];
      status?: Message["status"];
      runId?: string | null;
      error?: Message["error"];
    },
  ): Message {
    messageCounter += 1;
    const created: Message = {
      id: input.id ?? `msg_${messageCounter}`,
      conversation_id: conversation.id,
      run_id: input.runId ?? null,
      role: input.role,
      content: input.content,
      status: input.status ?? "complete",
      created_at: nowIso(),
      completed_at: input.status === "complete" || input.status === undefined ? nowIso() : null,
      model: null,
      usage: null,
      error: input.error ?? null,
      client_message_id: null,
    };
    conversation.messages.push(created);
    conversation.updated_at = nowIso();
    return created;
  }

  function createConversationRecord(input: { id?: string; title?: string } = {}): FakeConversationState {
    conversationCounter += 1;
    const state: FakeConversationState = {
      id: input.id ?? `conv_${conversationCounter}`,
      title: input.title ?? "Nuova conversazione",
      created_at: nowIso(),
      updated_at: nowIso(),
      active_run_id: null,
      messages: [],
    };
    conversations.set(state.id, state);
    return state;
  }

  function addCompletedConversation(input: {
    id?: string;
    title: string;
    userText: string;
    assistantContent: ContentBlock[];
    runId?: string;
  }): FakeConversationState {
    const conversation = createConversationRecord({ id: input.id, title: input.title });
    runCounter += 1;
    const runId = input.runId ?? `run_${runCounter}`;
    addMessage(conversation, { role: "user", content: textBlocks(input.userText), runId });
    addMessage(conversation, {
      role: "assistant",
      content: input.assistantContent,
      status: "complete",
      runId,
    });
    runs.set(runId, {
      id: runId,
      conversationId: conversation.id,
      status: "completed",
      assistantMessageId: conversation.messages[1]?.id ?? "",
      userMessageId: conversation.messages[0]?.id ?? "",
    });
    return conversation;
  }

  function addActiveConversation(input: {
    id?: string;
    title: string;
    userText: string;
    priorDeltas: string[];
    runId?: string;
  }): { conversation: FakeConversationState; runId: string; assistantMessageId: string } {
    const conversation = createConversationRecord({ id: input.id, title: input.title });
    runCounter += 1;
    const runId = input.runId ?? `run_${runCounter}`;
    const userMessage = addMessage(conversation, {
      role: "user",
      content: textBlocks(input.userText),
      runId,
    });
    const assistantMessage = addMessage(conversation, {
      role: "assistant",
      content: textBlocks(""),
      status: "pending",
      runId,
    });
    conversation.active_run_id = runId;
    runs.set(runId, {
      id: runId,
      conversationId: conversation.id,
      status: "queued",
      assistantMessageId: assistantMessage.id,
      userMessageId: userMessage.id,
    });
    for (const delta of input.priorDeltas) {
      emitDelta(runId, delta);
    }
    return { conversation, runId, assistantMessageId: assistantMessage.id };
  }

  function emitDelta(runId: string, delta: string): void {
    const run = runs.get(runId);
    if (run === undefined) throw new Error(`run inesistente: ${runId}`);
    const conversation = findConversation(run.conversationId);
    if (conversation === undefined) throw new Error(`conversazione inesistente: ${run.conversationId}`);
    const assistant = findMessage(conversation, run.assistantMessageId);
    if (assistant === undefined) throw new Error(`messaggio assistente inesistente: ${run.assistantMessageId}`);
    const current = messageText(assistant.content);
    assistant.content = textBlocks(current + delta);
    assistant.status = "streaming";
    if (run.status === "queued") {
      const previous = run.status;
      run.status = "running";
      emitEvent("run.status", runId, conversation.id, {
        status: "running",
        previous_status: previous,
        reason: null,
      });
    }
    emitEvent("message.delta", runId, conversation.id, {
      message_id: assistant.id,
      delta,
      kind: "text",
    });
  }

  function completeRun(runId: string): void {
    const run = runs.get(runId);
    if (run === undefined) throw new Error(`run inesistente: ${runId}`);
    const conversation = findConversation(run.conversationId);
    if (conversation === undefined) throw new Error(`conversazione inesistente: ${run.conversationId}`);
    const assistant = findMessage(conversation, run.assistantMessageId);
    const previous = run.status;
    run.status = "completed";
    if (assistant !== undefined) {
      assistant.status = "complete";
      assistant.completed_at = nowIso();
    }
    conversation.active_run_id = null;
    emitEvent("run.status", runId, conversation.id, {
      status: "completed",
      previous_status: previous,
      reason: null,
    });
    emitEvent("run.completed", runId, conversation.id, {
      status: "completed",
      summary: assistant !== undefined ? messageText(assistant.content) : "",
      artifacts: [],
      usage: {},
    });
  }

  function failRun(runId: string, message: string): void {
    const run = runs.get(runId);
    if (run === undefined) throw new Error(`run inesistente: ${runId}`);
    const conversation = findConversation(run.conversationId);
    if (conversation === undefined) throw new Error(`conversazione inesistente: ${run.conversationId}`);
    const assistant = findMessage(conversation, run.assistantMessageId);
    const previous = run.status;
    run.status = "failed";
    if (assistant !== undefined) {
      assistant.status = "failed";
      assistant.error = { code: "provider_error", message, retryable: true, trace_id: "tr_fake_live" };
    }
    conversation.active_run_id = null;
    emitEvent("run.status", runId, conversation.id, {
      status: "failed",
      previous_status: previous,
      reason: "provider_error",
    });
    emitEvent("run.error", runId, conversation.id, {
      code: "provider_error",
      message,
      retryable: true,
      trace_id: "tr_fake_live",
    });
  }

  function cancelRun(runId: string): void {
    const run = runs.get(runId);
    if (run === undefined) throw new Error(`run inesistente: ${runId}`);
    if (["completed", "failed", "cancelled", "budget_exhausted"].includes(run.status)) {
      throw new Error(`run già terminale: ${run.status}`);
    }
    const conversation = findConversation(run.conversationId);
    if (conversation === undefined) throw new Error(`conversazione inesistente: ${run.conversationId}`);
    const assistant = findMessage(conversation, run.assistantMessageId);
    const previous = run.status;
    run.status = "cancelled";
    if (assistant !== undefined) {
      assistant.status = "cancelled";
      assistant.completed_at = nowIso();
    }
    conversation.active_run_id = null;
    emitEvent("run.status", runId, conversation.id, {
      status: "cancelled",
      previous_status: previous,
      reason: "user_requested",
    });
  }

  function openSse(url: URL, signal: AbortSignal | null | undefined): Response {
    const runId = url.searchParams.get("run_id");
    const conversationId = url.searchParams.get("conversation_id");
    const afterRaw = url.searchParams.get("after");
    const after = afterRaw !== null && /^\d+$/.test(afterRaw) ? Number.parseInt(afterRaw, 10) : 0;
    let closed = false;
    let cleanup = (): void => undefined;
    const stream = new ReadableStream<Uint8Array>({
      start(controller) {
        const encoder = new TextEncoder();
        let lastSeq = after;
        const subscriber: SseSubscriber = {
          runId,
          conversationId,
          lastSeq: after,
          enqueue: (event) => {
            lastSeq = event.seq;
            subscriber.lastSeq = lastSeq;
            if (!closed) controller.enqueue(encoder.encode(event.text));
          },
          cleanup: () => undefined,
        };
        cleanup = () => {
          if (closed) return;
          closed = true;
          subscribers.delete(subscriber);
          signal?.removeEventListener("abort", onAbort);
          try {
            controller.close();
          } catch {
            // già chiuso
          }
        };
        subscriber.cleanup = cleanup;
        const onAbort = (): void => cleanup();
        if (signal !== null && signal !== undefined) {
          if (signal.aborted) {
            cleanup();
            return;
          }
          signal.addEventListener("abort", onAbort, { once: true });
        }
        const initial = events.filter(
          (event) =>
            event.seq > after &&
            matchesFilter(event, {
              ...(runId !== null ? { runId } : {}),
              ...(conversationId !== null ? { conversationId } : {}),
            }),
        );
        for (const event of initial) {
          subscriber.enqueue(event);
        }
        subscriber.lastSeq = lastSeq;
        subscribers.add(subscriber);
        for (const waiter of [...sseWaiters]) {
          const saved = waiter.filter;
          if (
            (saved.runId === undefined || saved.runId === runId) &&
            (saved.conversationId === undefined || saved.conversationId === conversationId)
          ) {
            clearTimeout(waiter.timer);
            sseWaiters.splice(sseWaiters.indexOf(waiter), 1);
            waiter.resolve();
          }
        }
      },
      cancel() {
        cleanup();
      },
    });
    return new Response(stream, {
      status: 200,
      headers: { "Content-Type": "text/event-stream", "Cache-Control": "no-cache" },
    });
  }

  const fetchImpl: FetchLike = async (input, init) => {
    const method = (init?.method ?? "GET").toUpperCase();
    const url = new URL(input);
    const path = url.pathname.replace(/^\/api\/v1/, "");
    const headers = headersToRecord(init?.headers);
    let body: unknown;
    if (typeof init?.body === "string") {
      try {
        body = JSON.parse(init.body);
      } catch {
        body = init.body;
      }
    }
    const request: FakeRequest = { method, url: input, path, query: url.searchParams, headers, body };
    requests.push(request);

    for (let index = 0; index < failures.length; index += 1) {
      const rule = failures[index];
      if (rule !== undefined && rule.match(request)) {
        failures.splice(index, 1);
        return rule.response(request);
      }
    }

    // --- pubblici ---------------------------------------------------------
    if (path === "/health" && method === "GET") {
      return jsonResponse({
        status: "ok",
        version: "0.1.0-test",
        api_version: "1",
        uptime_s: 1,
      });
    }
    if (path === "/auth/refresh" && method === "POST") {
      const refreshToken =
        body !== null && typeof body === "object"
          ? (body as Record<string, unknown>).refresh_token
          : undefined;
      if (refreshToken !== expectedRefreshToken) {
        return problemResponse(401, "unauthenticated", "Refresh token non valido.");
      }
      refreshCounter += 1;
      expectedAccessToken = `${TEST_ACCESS_TOKEN}_${refreshCounter}`;
      expectedRefreshToken = `${TEST_REFRESH_TOKEN}_${refreshCounter}`;
      return jsonResponse({
        access_token: expectedAccessToken,
        refresh_token: expectedRefreshToken,
        token_type: "Bearer",
        expires_in: 900,
        device_id: "dev_test",
        scopes: ["read", "write"],
        server_version: "0.1.0-test",
      });
    }

    // --- autenticazione ---------------------------------------------------
    const authorization = headers.authorization ?? "";
    const bearer = authorization.startsWith("Bearer ") ? authorization.slice(7) : null;
    if (bearer !== expectedAccessToken) {
      return problemResponse(401, "unauthenticated", "Autenticazione richiesta.");
    }

    if (path === "/status" && method === "GET") {
      return jsonResponse({
        status: "ok",
        version: "0.1.0-test",
        api_version: "1",
        uptime_s: 1,
        database: { ok: true, schema_version: "1" },
        service: { state: "running" },
        demo_mode: false,
        providers: [],
        queues: [],
        scheduler: { running: true, next_run_at: null },
      });
    }

    if (path === "/events" && method === "GET") {
      sseRequests.push(input);
      return openSse(url, init?.signal);
    }

    // --- conversazioni ----------------------------------------------------
    if (path === "/conversations") {
      if (method === "GET") {
        return jsonResponse({
          items: [...conversations.values()].map(conversationJson),
          next_cursor: null,
        });
      }
      if (method === "POST") {
        const payload = body !== null && typeof body === "object" ? (body as Record<string, unknown>) : {};
        const title = typeof payload.title === "string" && payload.title.trim().length > 0 ? payload.title.trim() : undefined;
        const created = createConversationRecord({ ...(title !== undefined ? { title } : {}) });
        return jsonResponse(conversationJson(created), 201);
      }
    }

    const messagesMatch = /^\/conversations\/([^/]+)\/messages$/.exec(path);
    if (messagesMatch !== null) {
      const conversationId = decodeURIComponent(messagesMatch[1] ?? "");
      const conversation = findConversation(conversationId);
      if (conversation === undefined) {
        return problemResponse(404, "not_found", "Conversazione non trovata.");
      }
      if (method === "GET") {
        return jsonResponse({ items: conversation.messages, next_cursor: null });
      }
      if (method === "POST") {
        if (headers["idempotency-key"] === undefined) {
          return problemResponse(400, "validation_error", "Idempotency-Key obbligatorio.");
        }
        const payload = body !== null && typeof body === "object" ? (body as Record<string, unknown>) : {};
        const clientMessageId = payload.client_message_id;
        if (typeof clientMessageId !== "string" || !UUID_V4.test(clientMessageId)) {
          return problemResponse(400, "validation_error", "`client_message_id` deve essere un UUID v4 valido.");
        }
        if (payload.mode !== "chat" && payload.mode !== "agent") {
          return problemResponse(400, "validation_error", "`mode` deve essere `chat` o `agent`.");
        }
        if (conversation.active_run_id !== null) {
          return problemResponse(
            409,
            "invalid_state",
            "La conversazione ha già un run attivo.",
            "Ferma il run attivo e riprova.",
          );
        }
        const content = payload.content;
        const userText =
          typeof content === "string"
            ? content
            : Array.isArray(content)
              ? content
                  .filter(
                    (block): block is { type: "text"; text: string } =>
                      block !== null &&
                      typeof block === "object" &&
                      (block as Record<string, unknown>).type === "text" &&
                      typeof (block as Record<string, unknown>).text === "string",
                  )
                  .map((block) => block.text)
                  .join("")
              : "";
        if (userText.trim().length === 0) {
          return problemResponse(400, "validation_error", "`content` non può essere vuoto.");
        }
        runCounter += 1;
        const runId = `run_${runCounter}`;
        const userMessage = addMessage(conversation, {
          role: "user",
          content: textBlocks(userText),
          runId,
          status: "complete",
        });
        userMessage.client_message_id = clientMessageId;
        const assistantMessage = addMessage(conversation, {
          role: "assistant",
          content: textBlocks(""),
          status: "pending",
          runId,
        });
        conversation.active_run_id = runId;
        runs.set(runId, {
          id: runId,
          conversationId: conversation.id,
          status: "queued",
          assistantMessageId: assistantMessage.id,
          userMessageId: userMessage.id,
        });
        return jsonResponse(
          {
            run_id: runId,
            user_message_id: userMessage.id,
            assistant_message_id: assistantMessage.id,
          },
          202,
        );
      }
    }

    const conversationMatch = /^\/conversations\/([^/]+)$/.exec(path);
    if (conversationMatch !== null && method === "GET") {
      const conversation = findConversation(decodeURIComponent(conversationMatch[1] ?? ""));
      if (conversation === undefined) {
        return problemResponse(404, "not_found", "Conversazione non trovata.");
      }
      return jsonResponse(conversationJson(conversation));
    }

    // --- run --------------------------------------------------------------
    const cancelMatch = /^\/runs\/([^/]+)\/cancel$/.exec(path);
    if (cancelMatch !== null && method === "POST") {
      const runId = decodeURIComponent(cancelMatch[1] ?? "");
      const run = runs.get(runId);
      if (run === undefined) return problemResponse(404, "not_found", "Run non trovato.");
      if (["completed", "failed", "cancelled", "budget_exhausted"].includes(run.status)) {
        return problemResponse(409, "invalid_state", `Il run è già in stato terminale (${run.status}).`);
      }
      cancelRun(runId);
      return jsonResponse(runJson(run), 202);
    }

    const runMatch = /^\/runs\/([^/]+)$/.exec(path);
    if (runMatch !== null && method === "GET") {
      const run = runs.get(decodeURIComponent(runMatch[1] ?? ""));
      if (run === undefined) return problemResponse(404, "not_found", "Run non trovato.");
      return jsonResponse(runJson(run));
    }

    return problemResponse(404, "not_found", `Rotta fake non gestita: ${method} ${path}`);
  };

  return {
    fetch: fetchImpl,
    requests,
    sseRequests,
    conversations,
    runs,
    events,
    addFailure(match, response) {
      failures.push({ match, response });
    },
    createConversationRecord,
    addCompletedConversation,
    addActiveConversation,
    emitDelta,
    completeRun,
    failRun,
    cancelRun,
    waitForSse(filter = {}, timeoutMs = 5000) {
      const matchesExisting = [...subscribers].some(
        (subscriber) =>
          (filter.runId === undefined || subscriber.runId === filter.runId) &&
          (filter.conversationId === undefined || subscriber.conversationId === filter.conversationId),
      );
      if (matchesExisting) return Promise.resolve();
      return new Promise((resolve, reject) => {
        const waiter = {
          filter,
          resolve: () => resolve(),
          timer: setTimeout(() => {
            const index = sseWaiters.indexOf(waiter);
            if (index !== -1) sseWaiters.splice(index, 1);
            reject(
              new Error(
                `timeout in attesa della sottoscrizione SSE ${JSON.stringify(filter)} (richieste: ${sseRequests.length})`,
              ),
            );
          }, timeoutMs),
        };
        sseWaiters.push(waiter);
      });
    },
    requestsOf(method, pathPrefix) {
      return requests.filter((request) => request.method === method && request.path.startsWith(pathPrefix));
    },
  };
}

/** Helper per i test: content assistant con blocchi tool call/result. */
export function toolHistoryContent(): ContentBlock[] {
  return [
    { type: "text", text: "Ho letto il file." },
    {
      type: "tool_call",
      tool_call_id: "call_1",
      tool_name: "fs.read",
      arguments: { path: "README.md" },
      risk_class: "R0_read",
      status: "completed",
      result_preview: "contenuto di prova",
      result_artifact: null,
    },
    {
      type: "tool_result",
      tool_call_id: "call_1",
      status: "ok",
      summary: "contenuto di prova",
      truncated: false,
    },
  ];
}
