/**
 * Funzioni conversazione della UI live (B2), costruite sul client generato e
 * sui tipi di `src/api/schema.d.ts`.
 *
 * - `sendMessage` genera sempre un `client_message_id` UUID v4; l'`Idempotency-Key`
 *   viene aggiunta automaticamente da `ApiClient` su ogni POST (riusata sul
 *   retry dopo refresh 401).
 * - Nessuna funzione finge successo: ogni errore HTTP/rete viene propagato e
 *   tradotto in `LiveError` (causa + azione in italiano) da `toLiveError`.
 * - Nessun token o segreto viene loggato o restituito.
 */

import {
  ApiAbortError,
  ApiNetworkError,
  ApiProblemError,
  ApiTimeoutError,
  generateIdempotencyKey,
  isApiProblemError,
  type DesktopApi,
} from "../api";
import type { components } from "../api";

type Schemas = components["schemas"];

export type Conversation = Schemas["Conversation"];
export type ConversationPage = Schemas["ConversationPage"];
export type ConversationCreate = Schemas["ConversationCreate"];
export type Message = Schemas["Message"];
export type MessagePage = Schemas["MessagePage"];
export type MessageTurnAccepted = Schemas["MessageTurnAccepted"];
export type Run = Schemas["Run"];
export type RunMode = Schemas["RunMode"];
export type ContentBlock = Schemas["ContentBlock"];
export type ToolCallContentBlock = Schemas["ToolCallContentBlock"];
export type ToolResultContentBlock = Schemas["ToolResultContentBlock"];

export interface LiveCallOptions {
  signal?: AbortSignal;
}

// ---------------------------------------------------------------------------
// Errori
// ---------------------------------------------------------------------------

export type LiveErrorKind =
  | "offline"
  | "permission"
  | "not-found"
  | "conflict"
  | "rate-limited"
  | "validation"
  | "server"
  | "aborted"
  | "unknown";

/** Errore pronto per la UI: causa e prossima azione, in italiano. */
export interface LiveError {
  kind: LiveErrorKind;
  status: number | null;
  code: string | null;
  cause: string;
  action: string;
  retryable: boolean;
  traceId: string | null;
}

const RETRY_ACTION = "Riprova.";

function problemAction(action: string | undefined, fallback: string): string {
  return action !== undefined && action.trim().length > 0 ? action : fallback;
}

function fromProblem(error: ApiProblemError): LiveError {
  const base = {
    status: error.status,
    code: error.code,
    traceId: error.traceId.length > 0 ? error.traceId : null,
  };

  if (error.status === 401 || error.code === "unauthenticated") {
    return {
      ...base,
      kind: "permission",
      cause: error.detail.length > 0 ? error.detail : "La sessione non è valida o è scaduta.",
      action: problemAction(
        error.action,
        "Riapri l'app desktop e accedi di nuovo: la sessione in memoria è stata azzerata.",
      ),
      retryable: false,
    };
  }
  if (error.status === 403 || error.code === "forbidden") {
    return {
      ...base,
      kind: "permission",
      cause:
        error.detail.length > 0
          ? error.detail
          : "Questa sessione non ha i permessi necessari per questa operazione.",
      action: problemAction(
        error.action,
        "Verifica i permessi della sessione o ripeti l'accesso dall'app desktop locale.",
      ),
      retryable: false,
    };
  }
  if (error.status === 404 || error.code === "not_found") {
    return {
      ...base,
      kind: "not-found",
      cause: error.detail.length > 0 ? error.detail : "La risorsa richiesta non esiste.",
      action: problemAction(
        error.action,
        "Torna alla Home e crea una nuova conversazione, oppure ricarica l'elenco.",
      ),
      retryable: false,
    };
  }
  if (error.code === "event_cursor_expired") {
    return {
      ...base,
      kind: "conflict",
      cause:
        error.detail.length > 0
          ? error.detail
          : "Il cursore degli eventi è troppo vecchio: lo stream non può riprendere da lì.",
      action: problemAction(
        error.action,
        "Ricarica la conversazione: la cronologia persistita viene riletta dal server.",
      ),
      retryable: true,
    };
  }
  if (error.status === 429 || error.code === "rate_limited") {
    return {
      ...base,
      kind: "rate-limited",
      cause: error.detail.length > 0 ? error.detail : "Troppe richieste in poco tempo.",
      action: problemAction(error.action, "Aspetta qualche secondo e riprova."),
      retryable: true,
    };
  }
  if (error.status === 400 || error.status === 422 || error.code === "validation_error") {
    return {
      ...base,
      kind: "validation",
      cause: error.detail.length > 0 ? error.detail : "La richiesta non è valida.",
      action: problemAction(error.action, "Controlla il testo del messaggio e riprova."),
      retryable: false,
    };
  }
  if (error.status === 409) {
    const fallbackAction =
      error.code === "invalid_state"
        ? "Ricarica lo stato del run o della conversazione e riprova."
        : error.code === "idempotency_conflict"
          ? "Ricarica la conversazione: la richiesta precedente era diversa da questa."
          : "Ricarica lo stato e riprova.";
    const fallbackCause =
      error.code === "invalid_state"
        ? "L'operazione non è possibile nello stato attuale."
        : "La richiesta è in conflitto con lo stato del server.";
    return {
      ...base,
      kind: "conflict",
      cause: error.detail.length > 0 ? error.detail : fallbackCause,
      action: problemAction(error.action, fallbackAction),
      retryable: false,
    };
  }
  if (error.status >= 500) {
    return {
      ...base,
      kind: "server",
      cause:
        error.detail.length > 0
          ? error.detail
          : "Il server locale ha avuto un errore interno.",
      action: problemAction(error.action, "Riprova tra qualche secondo; se persiste controlla i log del server."),
      retryable: true,
    };
  }
  return {
    ...base,
    kind: "unknown",
    cause: error.detail.length > 0 ? error.detail : error.title,
    action: problemAction(error.action, RETRY_ACTION),
    retryable: error.status >= 500,
  };
}

/**
 * Traduce un errore del client API/rete in `LiveError` (causa + azione).
 * Non perde il `traceId` del server per la diagnostica e non include segreti.
 */
export function toLiveError(error: unknown): LiveError {
  if (isApiProblemError(error)) {
    return fromProblem(error);
  }
  if (error instanceof ApiTimeoutError) {
    return {
      kind: "offline",
      status: null,
      code: null,
      cause: "Il server locale non ha risposto in tempo.",
      action: "Controlla che myagentd sia avviato e riprova.",
      retryable: true,
      traceId: null,
    };
  }
  if (error instanceof ApiNetworkError) {
    return {
      kind: "offline",
      status: null,
      code: null,
      cause: "Il server locale non è raggiungibile.",
      action: "Controlla che myagentd sia avviato e riprova.",
      retryable: true,
      traceId: null,
    };
  }
  if (error instanceof ApiAbortError) {
    return {
      kind: "aborted",
      status: null,
      code: null,
      cause: "Richiesta annullata.",
      action: RETRY_ACTION,
      retryable: false,
      traceId: null,
    };
  }
  return {
    kind: "unknown",
    status: null,
    code: null,
    cause: "Errore imprevisto durante la richiesta.",
    action: "Riprova; se il problema persiste controlla i log del server locale.",
    retryable: true,
    traceId: null,
  };
}

/** Testo unico per la UI: causa + azione consigliata. */
export function formatLiveError(error: LiveError): string {
  const cause = error.cause.trim();
  const action = error.action.trim();
  if (cause.length === 0) return action;
  if (action.length === 0 || cause === action) return cause;
  return `${cause} ${action}`;
}

/** True se l'errore è una cancellazione volontaria (es. cambio vista). */
export function isAbortError(error: unknown): boolean {
  return error instanceof ApiAbortError || (error instanceof Error && error.name === "AbortError");
}

// ---------------------------------------------------------------------------
// Conversazioni
// ---------------------------------------------------------------------------

/** `GET /conversations`: elenco paginato (prima pagina, fino a 200 voci). */
export async function listConversations(
  api: DesktopApi,
  options: LiveCallOptions = {},
): Promise<Conversation[]> {
  const page = await api.client.operator.get<ConversationPage>("/conversations", {
    query: { limit: 200 },
    signal: options.signal,
  });
  return page.items;
}

/** `POST /conversations`: crea una conversazione (201). */
export async function createConversation(
  api: DesktopApi,
  input: ConversationCreate = {},
  options: LiveCallOptions & { idempotencyKey?: string } = {},
): Promise<Conversation> {
  const body: ConversationCreate = {};
  if (input.title !== undefined && input.title !== null) body.title = input.title;
  if (input.project_id !== undefined && input.project_id !== null) body.project_id = input.project_id;
  if (input.default_model !== undefined && input.default_model !== null) {
    body.default_model = input.default_model;
  }
  return api.client.operator.post<Conversation>("/conversations", body, {
    idempotencyKey: options.idempotencyKey,
    signal: options.signal,
  });
}

/** `GET /conversations/{id}`. */
export async function getConversation(
  api: DesktopApi,
  conversationId: string,
  options: LiveCallOptions = {},
): Promise<Conversation> {
  return api.client.operator.get<Conversation>(
    `/conversations/${encodeURIComponent(conversationId)}`,
    { signal: options.signal },
  );
}

/**
 * `GET /conversations/{id}/messages`: scarica la cronologia persistita
 * scorrendo i cursori finché il server non segnala `next_cursor: null`.
 * Ordine cronologico crescente (come restituito dal server).
 */
export async function listMessages(
  api: DesktopApi,
  conversationId: string,
  options: LiveCallOptions & { limit?: number } = {},
): Promise<Message[]> {
  const limit = options.limit ?? 200;
  const items: Message[] = [];
  let after: string | null = null;
  // Tetto di sicurezza: 20 pagine × 200 = 4000 messaggi; oltre si mostra il
  // primo blocco e la UI resta onesta (nessun caricamento infinito).
  for (let page = 0; page < 20; page += 1) {
    const query: { limit: number; after?: string } = { limit };
    if (after !== null) query.after = after;
    const result = await api.client.operator.get<MessagePage>(
      `/conversations/${encodeURIComponent(conversationId)}/messages`,
      { query, signal: options.signal },
    );
    items.push(...result.items);
    if (result.next_cursor === null || result.next_cursor.length === 0) break;
    after = result.next_cursor;
  }
  return items;
}

export interface SendMessageInput {
  /** Testo del turno (stringa) oppure blocchi già nella forma dell'API. */
  content: string | ContentBlock[];
  mode?: RunMode;
  /** UUID v4 del client; se assente ne viene generato uno nuovo. */
  clientMessageId?: string;
  idempotencyKey?: string;
  signal?: AbortSignal;
}

/** `POST /conversations/{id}/messages`: 202 `{run_id, user_message_id, assistant_message_id}`. */
export async function sendMessage(
  api: DesktopApi,
  conversationId: string,
  input: SendMessageInput,
  options: LiveCallOptions = {},
): Promise<MessageTurnAccepted> {
  const clientMessageId = input.clientMessageId ?? generateIdempotencyKey();
  const mode: RunMode = input.mode ?? "chat";
  const body = {
    client_message_id: clientMessageId,
    content: input.content,
    mode,
    // In `chat` il backend rifiuta auto_prompt/plan_review true: espliciti a
    // false per rispettare il tipo generato (default del contratto).
    auto_prompt: false,
    plan_review: false,
  };
  return api.client.operator.post<MessageTurnAccepted>(
    `/conversations/${encodeURIComponent(conversationId)}/messages`,
    body,
    {
      idempotencyKey: input.idempotencyKey,
      signal: input.signal ?? options.signal,
    },
  );
}

/** `POST /runs/{id}/cancel`: 202 con il run aggiornato (stop cooperativo). */
export async function cancelRun(
  api: DesktopApi,
  runId: string,
  options: LiveCallOptions & { reason?: string } = {},
): Promise<Run> {
  const body = options.reason !== undefined ? { reason: options.reason } : undefined;
  return api.client.operator.post<Run>(
    `/runs/${encodeURIComponent(runId)}/cancel`,
    body,
    { signal: options.signal },
  );
}

/** `GET /runs/{id}`. */
export async function getRun(
  api: DesktopApi,
  runId: string,
  options: LiveCallOptions = {},
): Promise<Run> {
  return api.client.operator.get<Run>(`/runs/${encodeURIComponent(runId)}`, {
    signal: options.signal,
  });
}

// ---------------------------------------------------------------------------
// Contenuto messaggi
// ---------------------------------------------------------------------------

/** Testo semplice di un messaggio (stringa o concatenazione dei blocchi `text`). */
export function messageText(message: Message): string {
  const content = message.content;
  if (typeof content === "string") return content;
  return content
    .filter((block): block is Schemas["TextContentBlock"] => block.type === "text")
    .map((block) => block.text)
    .join("");
}

/** Etichette italiane per lo stato di un tool call nella cronologia. */
export const toolCallStatusLabels: Readonly<Record<string, string>> = {
  pending: "In attesa",
  running: "In corso",
  completed: "Completato",
  failed: "Non riuscito",
  denied: "Negato",
  cancelled: "Annullato",
};

/** Etichette italiane per lo stato di un tool result. */
export const toolResultStatusLabels: Readonly<Record<string, string>> = {
  ok: "Riuscito",
  error: "Errore",
  denied: "Negato",
  cancelled: "Annullato",
};

/** Etichette italiane per lo stato di un run. */
export const runStatusLabels: Readonly<Record<string, string>> = {
  queued: "In coda",
  planning: "Pianificazione",
  running: "In esecuzione",
  waiting_approval: "In attesa di approvazione",
  waiting_input: "In attesa di chiarimento",
  paused: "In pausa",
  verifying: "Verifica",
  interrupted: "Interrotto",
  completed: "Completato",
  failed: "Non riuscito",
  cancelled: "Annullato",
  budget_exhausted: "Budget esaurito",
};

/** Stati terminali del run (stesse soglie del backend). */
export const TERMINAL_RUN_STATUSES: ReadonlySet<string> = new Set([
  "completed",
  "failed",
  "cancelled",
  "budget_exhausted",
]);
