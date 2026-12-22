import type { components } from "./schema";

/** Corpo Problem Details RFC 9457 generato dal contratto OpenAPI. */
export type Problem = components["schemas"]["Problem"];
export type ProblemError = components["schemas"]["ProblemError"];
export type ProblemCode = Problem["code"];

/**
 * Corpo del problema con `code` come stringa: il contratto impone di trattare
 * un codice sconosciuto come errore generico, senza perdere il valore ricevuto.
 */
export type ApiProblemBody = Omit<Problem, "code" | "errors"> & {
  code: string;
  errors: ProblemError[];
};

/**
 * Errore HTTP dell'API: status, codice applicativo stabile e corpo Problem.
 * `detail` è pensato per l'utente; `action` è l'azione consigliata dal server.
 */
export class ApiProblemError extends Error {
  readonly status: number;
  readonly code: string;
  readonly title: string;
  readonly detail: string;
  readonly action: string | undefined;
  readonly traceId: string;
  readonly errors: ProblemError[];
  readonly problem: ApiProblemBody;

  constructor(problem: ApiProblemBody) {
    super(problem.detail !== undefined && problem.detail.length > 0 ? problem.detail : problem.title);
    this.name = "ApiProblemError";
    this.problem = problem;
    this.status = problem.status;
    this.code = problem.code;
    this.title = problem.title;
    this.detail = problem.detail ?? problem.title;
    this.action = problem.action;
    this.traceId = problem.trace_id;
    this.errors = problem.errors;
    Object.setPrototypeOf(this, new.target.prototype);
  }
}

/** Sorgente minima per ricostruire un errore senza dipendere da `Response`. */
export interface ProblemSource {
  status: number;
  headers: Headers;
  text: string;
  url?: string;
}

const MAX_FALLBACK_DETAIL = 2000;

const PROBLEM_TITLES: Readonly<Record<number, string>> = {
  400: "Richiesta non valida",
  401: "Autenticazione richiesta",
  403: "Operazione non consentita",
  404: "Risorsa non trovata",
  405: "Metodo non consentito",
  409: "Conflitto",
  410: "Risorsa scaduta",
  412: "Precondizione non soddisfatta",
  413: "Payload troppo grande",
  415: "Tipo di contenuto non supportato",
  429: "Troppe richieste",
  500: "Errore interno",
  502: "Servizio non disponibile",
  503: "Servizio non disponibile",
  504: "Timeout del servizio",
};

function codeForStatus(status: number): ProblemCode {
  switch (status) {
    case 400:
      return "validation_error";
    case 401:
      return "unauthenticated";
    case 403:
      return "forbidden";
    case 404:
      return "not_found";
    case 405:
      return "method_not_allowed";
    case 409:
      return "conflict";
    case 410:
      return "pairing_expired";
    case 412:
      return "precondition_failed";
    case 413:
      // Il contratto cita `payload_too_large`, ma l'enum OpenAPI espone
      // `artifact_too_large` per il 413: si usa il codice presente nello schema.
      return "artifact_too_large";
    case 415:
      return "validation_error";
    case 429:
      return "rate_limited";
    default:
      return "internal_error";
  }
}

function titleForStatus(status: number): string {
  return PROBLEM_TITLES[status] ?? `Errore HTTP ${status}`;
}

function asRecord(value: unknown): Record<string, unknown> | null {
  if (typeof value === "object" && value !== null && !Array.isArray(value)) {
    return value as Record<string, unknown>;
  }
  return null;
}

function truncate(text: string, maxLength = MAX_FALLBACK_DETAIL): string {
  return text.length > maxLength ? `${text.slice(0, maxLength)}…` : text;
}

function pathFromUrl(url: string | undefined): string | undefined {
  if (url === undefined) {
    return undefined;
  }
  try {
    return new URL(url).pathname;
  } catch {
    return undefined;
  }
}

function toProblemError(value: unknown): ProblemError | null {
  const record = asRecord(value);
  if (record === null || typeof record.message !== "string") {
    return null;
  }
  const error: ProblemError = { message: record.message };
  if (typeof record.field === "string") {
    error.field = record.field;
  }
  if (typeof record.code === "string") {
    error.code = record.code;
  }
  return error;
}

function normalizeProblem(
  raw: Record<string, unknown>,
  source: ProblemSource,
  fallbackInstance: string | undefined,
): ApiProblemBody {
  const rawStatus = raw.status;
  const status =
    typeof rawStatus === "number" && Number.isInteger(rawStatus) && rawStatus >= 400 && rawStatus <= 599
      ? rawStatus
      : source.status;
  const code = typeof raw.code === "string" && raw.code.length > 0 ? raw.code : codeForStatus(status);
  const title =
    typeof raw.title === "string" && raw.title.length > 0 ? raw.title : titleForStatus(status);
  const detail =
    typeof raw.detail === "string" && raw.detail.length > 0 ? raw.detail : titleForStatus(status);
  const traceId =
    typeof raw.trace_id === "string" ? raw.trace_id : (source.headers.get("x-request-id") ?? "");
  const rawErrors = Array.isArray(raw.errors) ? raw.errors : [];
  const errors: ProblemError[] = [];
  for (const item of rawErrors) {
    const error = toProblemError(item);
    if (error !== null) {
      errors.push(error);
    }
  }
  const instance =
    typeof raw.instance === "string" ? raw.instance : (fallbackInstance ?? pathFromUrl(source.url));

  const body: ApiProblemBody = {
    type: typeof raw.type === "string" && raw.type.length > 0 ? raw.type : "about:blank",
    title,
    status,
    detail,
    code,
    trace_id: traceId,
    errors,
  };
  if (instance !== undefined) {
    body.instance = instance;
  }
  if (typeof raw.action === "string") {
    body.action = raw.action;
  }
  if (typeof raw.cause === "string") {
    body.cause = raw.cause;
  }
  if (typeof raw.technical_detail === "string") {
    body.technical_detail = raw.technical_detail;
  }
  if (
    Array.isArray(raw.conflicting_files) &&
    raw.conflicting_files.every((item): item is string => typeof item === "string")
  ) {
    body.conflicting_files = raw.conflicting_files;
  }
  return body;
}

function buildFallback(
  source: ProblemSource,
  detail: string,
  fallbackInstance: string | undefined,
): ApiProblemBody {
  const status = source.status;
  const instance = fallbackInstance ?? pathFromUrl(source.url);
  const body: ApiProblemBody = {
    type: "about:blank",
    title: titleForStatus(status),
    status,
    detail,
    code: codeForStatus(status),
    trace_id: source.headers.get("x-request-id") ?? "",
    errors: [],
  };
  if (instance !== undefined) {
    body.instance = instance;
  }
  return body;
}

/**
 * Converte una risposta HTTP non-2xx in `ApiProblemError`.
 *
 * Gestisce `application/problem+json` (anche senza content-type, se il corpo è
 * un oggetto JSON) e ricade su testo/status quando il corpo non è JSON o manca
 * il campo `code`. `trace_id`/`code`/`action` del server vengono preservati;
 * per fallback si usa `X-Request-Id` come traccia e un codice stabile per status.
 */
export function parseProblemError(
  source: ProblemSource,
  fallbackInstance?: string,
): ApiProblemError {
  const text = source.text.trim();
  const contentType = (source.headers.get("content-type") ?? "").toLowerCase();
  const looksLikeJson =
    contentType.includes("json") || text.startsWith("{") || text.startsWith("[");
  if (text.length > 0 && looksLikeJson) {
    try {
      const parsed: unknown = JSON.parse(text);
      const record = asRecord(parsed);
      if (record !== null) {
        return new ApiProblemError(normalizeProblem(record, source, fallbackInstance));
      }
    } catch {
      // corpo non JSON: si usa il fallback testuale/status qui sotto.
    }
  }
  const detail = text.length > 0 ? truncate(text) : titleForStatus(source.status);
  return new ApiProblemError(buildFallback(source, detail, fallbackInstance));
}

/** Legge il corpo di una `Response` non-2xx e lo converte in `ApiProblemError`. */
export async function readProblemError(
  response: Response,
  fallbackInstance?: string,
): Promise<ApiProblemError> {
  let text = "";
  try {
    text = await response.text();
  } catch {
    text = "";
  }
  return parseProblemError(
    {
      status: response.status,
      headers: response.headers,
      text,
      url: response.url,
    },
    fallbackInstance,
  );
}

export function isApiProblemError(value: unknown): value is ApiProblemError {
  return value instanceof ApiProblemError;
}
