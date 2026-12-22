/**
 * Client SSE per `GET /events` basato su `fetch` streaming (B2).
 *
 * - Parser incrementale conforme al formato `text/event-stream`: frame
 *   `id`/`event`/`data` (anche multi-riga), commenti/heartbeat `: ...`,
 *   gestione CRLF/LF/CR e chunk spezzati a metà riga/frame.
 * - Nessuna dipendenza da `EventSource`: l'`Authorization: Bearer` viaggia
 *   nell'header (i token restano in memoria, mai in URL o log).
 * - Cursore: `after=<seq>` (e `Last-Event-ID`) per riprendere dopo l'ultimo
 *   evento ricevuto; riconnessione una volta con attesa breve su EOF/errore di
 *   rete; `409 event_cursor_expired` diventa `EventCursorExpiredError` tipizzato
 *   così il chiamante ricarica lo stato e riapre.
 * - `AbortSignal` del chiamante: chiusura immediata, nessuna eccezione.
 */

import {
  ApiNetworkError,
  readProblemError,
  type FetchLike,
} from "../api";
import type { components } from "../api";

type EventEnvelope = components["schemas"]["EventEnvelope"];
export type LiveEventType = EventEnvelope["type"];

/** Frame SSE grezzo dopo il parsing. `data` è già l'unione delle righe `data:`. */
export interface SseFrame {
  id: string | null;
  event: string | null;
  data: string;
  retry: number | null;
}

/**
 * Parser incrementale di un flusso SSE. Alimentarlo con chunk di testo
 * (`TextDecoder` in modalità `stream: true`), ottenere i frame completi.
 */
export class SseParser {
  private buffer = "";
  private eventName: string | null = null;
  private dataLines: string[] = [];
  private lastEventId: string | null = null;
  private retry: number | null = null;

  /** Elabora un chunk di testo e restituisce i frame completati. */
  feed(chunk: string): SseFrame[] {
    if (chunk.length > 0) {
      this.buffer += chunk;
    }
    const frames: SseFrame[] = [];
    for (;;) {
      const line = this.extractLine();
      if (line === null) break;
      const frame = this.processLine(line);
      if (frame !== null) frames.push(frame);
    }
    return frames;
  }

  /**
   * Fine flusso: un evento senza riga vuota finale è incompleto e viene
   * scartato (come da specifica SSE). Restituisce gli eventuali frame pendenti
   * solo se già completati (qui sempre vuoto).
   */
  end(): SseFrame[] {
    this.buffer = "";
    this.eventName = null;
    this.dataLines = [];
    this.retry = null;
    return [];
  }

  private extractLine(): string | null {
    for (let index = 0; index < this.buffer.length; index += 1) {
      const char = this.buffer[index];
      if (char === "\n") {
        const line = this.buffer.slice(0, index);
        this.buffer = this.buffer.slice(index + 1);
        return line;
      }
      if (char === "\r") {
        // Un CR a fine buffer potrebbe essere l'inizio di un CRLF spezzato:
        // si aspetta il chunk successivo.
        if (index === this.buffer.length - 1) return null;
        const line = this.buffer.slice(0, index);
        const skip = this.buffer[index + 1] === "\n" ? 2 : 1;
        this.buffer = this.buffer.slice(index + skip);
        return line;
      }
    }
    return null;
  }

  private processLine(line: string): SseFrame | null {
    if (line === "") {
      return this.dispatch();
    }
    if (line.startsWith(":")) {
      // Commento/heartbeat (`: heartbeat`): non altera lo stato dell'evento.
      return null;
    }
    const colon = line.indexOf(":");
    const field = colon === -1 ? line : line.slice(0, colon);
    let value = colon === -1 ? "" : line.slice(colon + 1);
    if (value.startsWith(" ")) {
      value = value.slice(1);
    }
    switch (field) {
      case "data":
        this.dataLines.push(value);
        break;
      case "event":
        this.eventName = value;
        break;
      case "id":
        if (!value.includes("\0")) {
          this.lastEventId = value;
        }
        break;
      case "retry": {
        if (/^\d+$/.test(value)) {
          this.retry = Number.parseInt(value, 10);
        }
        break;
      }
      default:
        // Campo sconosciuto: ignorato (compatibilità in avanti).
        break;
    }
    return null;
  }

  private dispatch(): SseFrame | null {
    if (this.dataLines.length === 0) {
      this.eventName = null;
      this.retry = null;
      return null;
    }
    const frame: SseFrame = {
      id: this.lastEventId,
      event: this.eventName,
      data: this.dataLines.join("\n"),
      retry: this.retry,
    };
    this.eventName = null;
    this.dataLines = [];
    this.retry = null;
    return frame;
  }
}

/** Evento tipizzato dell'envelope (`docs/api/contract.md` §7.2). */
export interface LiveEvent {
  id: string;
  seq: number;
  ts: string;
  type: LiveEventType;
  workspace_id: string;
  conversation_id?: string | null;
  run_id?: string | null;
  step_id?: string | null;
  project_id?: string | null;
  data: Record<string, unknown>;
  schema_version: number;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function optionalString(value: unknown): string | null | undefined {
  if (value === undefined) return undefined;
  if (value === null) return null;
  return typeof value === "string" ? value : undefined;
}

/**
 * Converte un frame SSE in `LiveEvent`. Restituisce `null` per frame non
 * riconoscibili (JSON malformato, envelope minimo mancante): un frame rotto non
 * deve abbattere lo stream.
 */
export function parseLiveEvent(frame: SseFrame): LiveEvent | null {
  const text = frame.data.trim();
  if (text.length === 0) return null;
  let parsed: unknown;
  try {
    parsed = JSON.parse(text) as unknown;
  } catch {
    return null;
  }
  if (!isRecord(parsed)) return null;
  const { id, seq, ts, type, workspace_id: workspaceId, data, schema_version: schemaVersion } = parsed;
  if (typeof id !== "string" || typeof type !== "string" || !isRecord(data)) return null;
  let seqNumber: number;
  if (typeof seq === "number" && Number.isFinite(seq)) {
    seqNumber = seq;
  } else if (frame.id !== null && /^\d+$/.test(frame.id)) {
    seqNumber = Number.parseInt(frame.id, 10);
  } else {
    return null;
  }
  const event: LiveEvent = {
    id,
    seq: seqNumber,
    ts: typeof ts === "string" ? ts : "",
    type: type as LiveEventType,
    workspace_id: typeof workspaceId === "string" ? workspaceId : "",
    data,
    schema_version: typeof schemaVersion === "number" ? schemaVersion : 1,
  };
  const conversationId = optionalString(parsed.conversation_id);
  if (conversationId !== undefined) event.conversation_id = conversationId;
  const runId = optionalString(parsed.run_id);
  if (runId !== undefined) event.run_id = runId;
  const stepId = optionalString(parsed.step_id);
  if (stepId !== undefined) event.step_id = stepId;
  const projectId = optionalString(parsed.project_id);
  if (projectId !== undefined) event.project_id = projectId;
  return event;
}

/**
 * Cursore eventi rifiutato dal server (`409 event_cursor_expired`): il
 * chiamante deve ricaricare lo stato persistito (`GET /messages`, `GET /runs`)
 * e riaprire lo stream senza cursore.
 */
export class EventCursorExpiredError extends Error {
  readonly code = "event_cursor_expired" as const;
  readonly status = 409;
  readonly problem: unknown;

  constructor(detail: string, problem?: unknown) {
    super(detail.length > 0 ? detail : "Il cursore eventi è scaduto: ricarica lo stato.");
    this.name = "EventCursorExpiredError";
    this.problem = problem;
    Object.setPrototypeOf(this, new.target.prototype);
  }
}

export interface EventStreamFilters {
  runId?: string;
  conversationId?: string;
  projectId?: string;
}

export interface EventStreamOptions {
  /** Base URL del listener operatore, es. `http://127.0.0.1:8765/api/v1`. */
  baseUrl: string;
  /** Token Bearer corrente (letto a ogni apertura/riconnessione). */
  getAccessToken: () => string | null;
  fetch: FetchLike;
  filters?: EventStreamFilters;
  /** Cursore di partenza (`after`/`Last-Event-ID`); `null`/assente = dall'inizio. */
  after?: number | null;
  signal?: AbortSignal;
  reconnect?: { attempts?: number; delayMs?: number };
  onReconnect?: (info: { attempt: number; after: number | null; error: unknown }) => void;
  /** Rinnova la sessione su 401 e restituisce `true` se esiste un nuovo token. */
  refreshAuth?: () => Promise<boolean>;
}

export interface EventStreamResult {
  lastSeq: number | null;
  stopped: "complete" | "aborted" | "closed";
}

function buildEventsUrl(baseUrl: string, filters: EventStreamFilters, after: number | null): string {
  const params = new URLSearchParams();
  if (filters.runId !== undefined) params.set("run_id", filters.runId);
  if (filters.conversationId !== undefined) params.set("conversation_id", filters.conversationId);
  if (filters.projectId !== undefined) params.set("project_id", filters.projectId);
  if (after !== null) params.set("after", String(after));
  const query = params.toString();
  return `${baseUrl.replace(/\/+$/, "")}/events${query.length > 0 ? `?${query}` : ""}`;
}

function isAborted(signal: AbortSignal | undefined): boolean {
  return signal !== undefined && signal.aborted;
}

function abortableDelay(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve) => {
    if (isAborted(signal)) {
      resolve();
      return;
    }
    let timer: ReturnType<typeof setTimeout> | undefined;
    const cleanup = (): void => {
      if (timer !== undefined) clearTimeout(timer);
      signal?.removeEventListener("abort", onAbort);
    };
    const onAbort = (): void => {
      cleanup();
      resolve();
    };
    timer = setTimeout(() => {
      cleanup();
      resolve();
    }, ms);
    signal?.addEventListener("abort", onAbort, { once: true });
  });
}

async function cancelReader(reader: ReadableStreamDefaultReader<Uint8Array>): Promise<void> {
  try {
    await reader.cancel();
  } catch {
    // Lo stream è già chiuso/errored: niente da fare.
  }
}

/**
 * Apre e consuma lo stream SSE, invocando `onEvent` per ogni evento valido.
 * `onEvent` restituisce `true` per chiudere lo stream (es. run terminale).
 *
 * Riconnessione: su errore di rete o EOF inatteso riapre una volta (default)
 * con `after`/`Last-Event-ID` uguale all'ultimo `seq` ricevuto. `409
 * event_cursor_expired` NON viene ritentato qui: lancia
 * `EventCursorExpiredError` al chiamante. `AbortSignal` → `stopped: "aborted"`.
 */
export async function consumeEventStream(
  options: EventStreamOptions,
  onEvent: (event: LiveEvent) => boolean | void,
): Promise<EventStreamResult> {
  const maxAttempts = Math.max(0, options.reconnect?.attempts ?? 1);
  const delayMs = Math.max(0, options.reconnect?.delayMs ?? 500);
  let remaining = maxAttempts;
  let cursor: number | null = options.after ?? null;
  let refreshedOnce = false;
  let attempt = 0;

  for (;;) {
    if (isAborted(options.signal)) {
      return { lastSeq: cursor, stopped: "aborted" };
    }
    const url = buildEventsUrl(options.baseUrl, options.filters ?? {}, cursor);
    const headers: Record<string, string> = { Accept: "text/event-stream" };
    const token = options.getAccessToken();
    if (token !== null && token.length > 0) {
      headers.Authorization = `Bearer ${token}`;
    }
    if (cursor !== null) {
      headers["Last-Event-ID"] = String(cursor);
    }

    let response: Response;
    try {
      response = await options.fetch(url, {
        method: "GET",
        headers,
        signal: options.signal,
      });
    } catch (error) {
      if (isAborted(options.signal)) {
        return { lastSeq: cursor, stopped: "aborted" };
      }
      if (remaining > 0) {
        remaining -= 1;
        attempt += 1;
        options.onReconnect?.({ attempt, after: cursor, error });
        await abortableDelay(delayMs, options.signal);
        continue;
      }
      throw new ApiNetworkError("Impossibile aprire lo stream eventi dal server locale.", {
        cause: error,
      });
    }

    if (response.status === 401 && options.refreshAuth !== undefined && !refreshedOnce) {
      refreshedOnce = true;
      void response.body?.cancel();
      let refreshed = false;
      try {
        refreshed = await options.refreshAuth();
      } catch {
        refreshed = false;
      }
      if (refreshed) continue;
    }

    if (!response.ok) {
      const problem = await readProblemError(response, "/events");
      if (problem.code === "event_cursor_expired") {
        throw new EventCursorExpiredError(problem.detail, problem);
      }
      throw problem;
    }
    if (response.body === null) {
      throw new ApiNetworkError("Lo stream eventi non ha un corpo leggibile.");
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    const parser = new SseParser();
    let stopRequested = false;
    try {
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        if (value === undefined) continue;
        const chunk = decoder.decode(value, { stream: true });
        for (const frame of parser.feed(chunk)) {
          const event = parseLiveEvent(frame);
          if (event === null) continue;
          cursor = event.seq;
          if (onEvent(event) === true) {
            stopRequested = true;
            break;
          }
        }
        if (stopRequested) break;
      }
    } catch (error) {
      await cancelReader(reader);
      if (isAborted(options.signal)) {
        return { lastSeq: cursor, stopped: "aborted" };
      }
      if (remaining > 0) {
        remaining -= 1;
        attempt += 1;
        options.onReconnect?.({ attempt, after: cursor, error });
        await abortableDelay(delayMs, options.signal);
        continue;
      }
      throw new ApiNetworkError("Lo stream eventi si è interrotto.", { cause: error });
    }

    await cancelReader(reader);
    if (stopRequested) {
      return { lastSeq: cursor, stopped: "complete" };
    }
    if (isAborted(options.signal)) {
      return { lastSeq: cursor, stopped: "aborted" };
    }
    if (remaining > 0) {
      remaining -= 1;
      attempt += 1;
      options.onReconnect?.({
        attempt,
        after: cursor,
        error: new Error("Lo stream eventi è stato chiuso dal server."),
      });
      await abortableDelay(delayMs, options.signal);
      continue;
    }
    return { lastSeq: cursor, stopped: "closed" };
  }
}
