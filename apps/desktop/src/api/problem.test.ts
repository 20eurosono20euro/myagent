import { describe, expect, it } from "vitest";
import {
  ApiProblemError,
  isApiProblemError,
  parseProblemError,
  readProblemError,
} from "./problem";
import { makeProblem, problemResponse, textResponse } from "./test-helpers";

describe("ApiProblemError / Problem RFC 9457", () => {
  it("parses application/problem+json preserving status, code, trace_id, action and errors", async () => {
    const body = makeProblem({
      type: "https://myagent.dev/problems/idempotency-conflict",
      status: 409,
      code: "idempotency_conflict",
      title: "Conflitto di idempotenza",
      detail: "Stessa chiave con body diverso.",
      action: "Riusa la chiave con lo stesso body o generane una nuova.",
      instance: "/api/v1/runs",
      trace_id: "tr_abc123",
      errors: [
        { field: "header.Idempotency-Key", code: "conflict", message: "body diverso" },
      ],
    });
    const response = problemResponse(body, 409);

    const error = await readProblemError(response);

    expect(error).toBeInstanceOf(ApiProblemError);
    expect(error).toBeInstanceOf(Error);
    expect(isApiProblemError(error)).toBe(true);
    expect(error.name).toBe("ApiProblemError");
    expect(error.status).toBe(409);
    expect(error.code).toBe("idempotency_conflict");
    expect(error.title).toBe("Conflitto di idempotenza");
    expect(error.detail).toBe("Stessa chiave con body diverso.");
    expect(error.message).toBe("Stessa chiave con body diverso.");
    expect(error.action).toBe("Riusa la chiave con lo stesso body o generane una nuova.");
    expect(error.traceId).toBe("tr_abc123");
    expect(error.errors).toEqual([
      { field: "header.Idempotency-Key", code: "conflict", message: "body diverso" },
    ]);
    expect(error.problem).toEqual(body);
    expect(error.problem.instance).toBe("/api/v1/runs");
  });

  it("keeps an unknown application code instead of dropping it", async () => {
    const body = makeProblem({
      status: 400,
      code: "brand_new_code" as never,
      title: "Errore nuovo",
      detail: "Codice non ancora nel contratto.",
      trace_id: "tr_new",
    });

    const error = await readProblemError(problemResponse(body, 400));

    expect(error.status).toBe(400);
    expect(error.code).toBe("brand_new_code");
    expect(error.traceId).toBe("tr_new");
  });

  it("falls back to JSON parsing without application/problem+json and uses X-Request-Id", async () => {
    const response = new Response(
      JSON.stringify({
        type: "https://myagent.dev/problems/rate-limited",
        title: "Troppe richieste",
        status: 429,
        detail: "Riprova tra poco.",
        code: "rate_limited",
      }),
      {
        status: 429,
        headers: { "Content-Type": "text/plain", "X-Request-Id": "tr_header_429" },
      },
    );

    const error = await readProblemError(response, "/api/v1/conversations");

    expect(error.status).toBe(429);
    expect(error.code).toBe("rate_limited");
    expect(error.traceId).toBe("tr_header_429");
    expect(error.problem.instance).toBe("/api/v1/conversations");
    expect(error.errors).toEqual([]);
  });

  it("falls back to text/status for non-JSON responses (5xx)", async () => {
    const response = textResponse("upstream non disponibile", 502, {
      "X-Request-Id": "tr_header_502",
    });

    const error = await readProblemError(response, "/api/v1/health");

    expect(error).toBeInstanceOf(ApiProblemError);
    expect(error.status).toBe(502);
    expect(error.code).toBe("internal_error");
    expect(error.title).toBe("Servizio non disponibile");
    expect(error.detail).toBe("upstream non disponibile");
    expect(error.action).toBeUndefined();
    expect(error.traceId).toBe("tr_header_502");
    expect(error.problem.type).toBe("about:blank");
    expect(error.problem.instance).toBe("/api/v1/health");
    expect(error.errors).toEqual([]);
  });

  it("falls back to status/title for empty bodies", async () => {
    const response = new Response("", { status: 404 });

    const error = await readProblemError(response, "/api/v1/missing");

    expect(error.status).toBe(404);
    expect(error.code).toBe("not_found");
    expect(error.title).toBe("Risorsa non trovata");
    expect(error.detail).toBe("Risorsa non trovata");
    expect(error.traceId).toBe("");
    expect(error.problem.instance).toBe("/api/v1/missing");
  });

  it("does not lose the status when invalid JSON is returned with a JSON content-type", async () => {
    const response = new Response("{not-json", {
      status: 400,
      headers: { "Content-Type": "application/json" },
    });
    const error = parseProblemError({
      status: 400,
      headers: response.headers,
      text: "{not-json",
    });

    expect(error.status).toBe(400);
    expect(error.code).toBe("validation_error");
    expect(error.detail).toBe("{not-json");
    expect(error.traceId).toBe("");
  });

  it("truncates huge non-JSON fallback bodies", async () => {
    const response = textResponse("x".repeat(5000), 500);
    const error = await readProblemError(response);
    expect(error.detail.length).toBeLessThanOrEqual(2001);
    expect(error.detail.endsWith("…")).toBe(true);
    expect(error.code).toBe("internal_error");
  });

  it("isApiProblemError is false for other errors", () => {
    expect(isApiProblemError(new Error("boom"))).toBe(false);
    expect(isApiProblemError(null)).toBe(false);
  });
});
