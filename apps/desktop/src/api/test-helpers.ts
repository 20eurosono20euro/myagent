import { vi, type Mock } from "vitest";
import type { FetchLike } from "./client";
import { ApiProblemError, type Problem } from "./problem";

export const OPERATOR_BASE_URL = "http://127.0.0.1:8765/api/v1";
export const ADMIN_BASE_URL = "http://127.0.0.1:8766/api/v1";

export interface RecordedRequest {
  url: string;
  method: string;
  headers: Record<string, string>;
  body: unknown;
}

export type FetchHandler = (request: RecordedRequest) => Response | Promise<Response>;

export interface FetchHarness {
  fetchMock: Mock<FetchLike>;
  requests: RecordedRequest[];
}

export function headerValue(request: RecordedRequest, name: string): string | undefined {
  const lower = name.toLowerCase();
  for (const [key, value] of Object.entries(request.headers)) {
    if (key.toLowerCase() === lower) {
      return value;
    }
  }
  return undefined;
}

export function requestAt(requests: readonly RecordedRequest[], index: number): RecordedRequest {
  const request = requests[index];
  if (request === undefined) {
    throw new Error(`Richiesta ${index} mancante (registrate: ${requests.length}).`);
  }
  return request;
}

function toHeaderRecord(headers: RequestInit["headers"]): Record<string, string> {
  const result: Record<string, string> = {};
  if (headers === undefined) {
    return result;
  }
  if (headers instanceof Headers) {
    headers.forEach((value, key) => {
      result[key] = value;
    });
    return result;
  }
  if (Array.isArray(headers)) {
    for (const entry of headers) {
      const [key, value] = entry;
      if (key !== undefined && value !== undefined) {
        result[key] = value;
      }
    }
    return result;
  }
  return { ...headers };
}

/** Crea un `fetch` finto che registra URL, metodo, header e body JSON. */
export function makeFetchHarness(handler: FetchHandler): FetchHarness {
  const requests: RecordedRequest[] = [];
  const fetchMock = vi.fn<FetchLike>();
  fetchMock.mockImplementation(async (input, init) => {
    const headers = toHeaderRecord(init?.headers);
    let body: unknown;
    if (typeof init?.body === "string") {
      try {
        body = JSON.parse(init.body);
      } catch {
        body = init.body;
      }
    } else if (init?.body !== undefined && init?.body !== null) {
      body = init.body;
    }
    const request: RecordedRequest = {
      url: input,
      method: init?.method ?? "GET",
      headers,
      body,
    };
    requests.push(request);
    return await handler(request);
  });
  return { fetchMock, requests };
}

export function jsonResponse(
  body: unknown,
  status = 200,
  headers: Record<string, string> = {},
): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json", ...headers },
  });
}

export function problemResponse(
  problem: unknown,
  status: number,
  headers: Record<string, string> = {},
): Response {
  return new Response(JSON.stringify(problem), {
    status,
    headers: { "Content-Type": "application/problem+json", ...headers },
  });
}

export function emptyResponse(status = 204): Response {
  return new Response(null, { status });
}

export function textResponse(
  text: string,
  status: number,
  headers: Record<string, string> = {},
): Response {
  return new Response(text, {
    status,
    headers: { "Content-Type": "text/plain; charset=utf-8", ...headers },
  });
}

export function makeProblem(overrides: Partial<Problem> = {}): Problem {
  return {
    type: "https://myagent.dev/problems/forbidden",
    title: "Operazione non consentita",
    status: 403,
    detail: "Operazione non consentita.",
    code: "forbidden",
    trace_id: "tr_test",
    errors: [],
    ...overrides,
  };
}

export async function captureError(promise: Promise<unknown>): Promise<unknown> {
  try {
    await promise;
  } catch (error) {
    return error;
  }
  throw new Error("Atteso un errore, ma la promise è stata risolta.");
}

export async function captureProblem(promise: Promise<unknown>): Promise<ApiProblemError> {
  const error = await captureError(promise);
  if (!(error instanceof ApiProblemError)) {
    throw error;
  }
  return error;
}
