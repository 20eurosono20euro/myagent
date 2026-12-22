import { describe, expect, it, vi } from "vitest";
import { ApiNetworkError, createApiClient } from "./client";
import {
  CONNECTION_LABELS,
  connectionLabel,
  createConnectionMonitor,
  type ConnectionHealth,
  type ConnectionServerStatus,
  type ConnectionStatus,
} from "./connection";
import { ApiProblemError } from "./problem";
import {
  OPERATOR_BASE_URL,
  headerValue,
  jsonResponse,
  makeFetchHarness,
  makeProblem,
  problemResponse,
  requestAt,
  type FetchHandler,
} from "./test-helpers";

const healthBody: ConnectionHealth = {
  status: "ok",
  version: "0.1.0-preview",
  api_version: "1",
  uptime_s: 42,
};

const statusBody: ConnectionServerStatus = {
  status: "ok",
  version: "0.1.0-preview",
  api_version: "1",
  uptime_s: 42,
  database: { ok: true, schema_version: "1" },
  service: { state: "running" },
  demo_mode: false,
  providers: [],
  queues: [],
  scheduler: { running: true, next_run_at: null },
};

function setupConnection(
  handler: FetchHandler,
  options: { authenticated?: boolean } = {},
) {
  const harness = makeFetchHarness(handler);
  const client = createApiClient({
    fetch: harness.fetchMock,
    tokenProvider: options.authenticated === true ? { getAccessToken: () => "at_ok" } : undefined,
  });
  const connection = createConnectionMonitor({ client });
  return { ...harness, client, connection };
}

function healthyHandler(): FetchHandler {
  return (request) => {
    if (request.url === `${OPERATOR_BASE_URL}/health`) {
      return jsonResponse(healthBody);
    }
    if (request.url === `${OPERATOR_BASE_URL}/status`) {
      return jsonResponse(statusBody);
    }
    return problemResponse(makeProblem({ status: 404, code: "not_found" }), 404);
  };
}

describe("ConnectionMonitor", () => {
  it("starts disconnected and transitions connecting → connected after /health then /status", async () => {
    const { connection, requests } = setupConnection(healthyHandler(), { authenticated: true });

    expect(connection.state.status).toBe("disconnected");
    expect(connection.state.label).toBe("Non collegato");
    expect(connection.getState().health).toBeNull();
    expect(connectionLabel("disconnected")).toBe("Non collegato");
    expect(CONNECTION_LABELS.connected).toBe("Collegato");

    const seen: ConnectionStatus[] = [];
    const snapshots: string[] = [];
    const unsubscribe = connection.subscribe((snapshot) => {
      seen.push(snapshot.status);
      snapshots.push(snapshot.label);
    });
    const result = await connection.check();

    expect(result).toBe(connection.state);
    expect(result.status).toBe("connected");
    expect(result.label).toBe("Collegato");
    expect(result.authenticated).toBe(true);
    expect(result.health).toEqual(healthBody);
    expect(result.server).toEqual(statusBody);
    expect(result.error).toBeNull();
    expect(typeof result.lastCheckedAt).toBe("number");
    expect(seen).toEqual(["connecting", "connected"]);
    expect(snapshots).toEqual(["Collegamento…", "Collegato"]);
    expect(requests.map((request) => `${request.method} ${request.url}`)).toEqual([
      `GET ${OPERATOR_BASE_URL}/health`,
      `GET ${OPERATOR_BASE_URL}/status`,
    ]);
    const healthRequest = requestAt(requests, 0);
    const statusRequest = requestAt(requests, 1);
    expect(headerValue(healthRequest, "Authorization")).toBeUndefined();
    expect(headerValue(healthRequest, "Idempotency-Key")).toBeUndefined();
    expect(headerValue(statusRequest, "Authorization")).toBe("Bearer at_ok");
    unsubscribe();
  });

  it("uses reconnecting on re-check and goes to error when health fails after connected", async () => {
    let healthy = true;
    const handler: FetchHandler = (request) => {
      if (request.url === `${OPERATOR_BASE_URL}/health`) {
        if (!healthy) {
          throw new TypeError("Failed to fetch");
        }
        return jsonResponse(healthBody);
      }
      if (request.url === `${OPERATOR_BASE_URL}/status`) {
        return jsonResponse(statusBody);
      }
      return problemResponse(makeProblem({ status: 404, code: "not_found" }), 404);
    };
    const { connection, requests } = setupConnection(handler, { authenticated: true });
    await connection.check();

    const secondTransitions: ConnectionStatus[] = [];
    connection.subscribe((snapshot) => secondTransitions.push(snapshot.status));
    const second = await connection.check();
    expect(secondTransitions).toEqual(["reconnecting", "connected"]);
    expect(second.status).toBe("connected");
    expect(requests).toHaveLength(4);

    healthy = false;
    const thirdTransitions: ConnectionStatus[] = [];
    connection.subscribe((snapshot) => thirdTransitions.push(snapshot.status));
    const third = await connection.check();
    expect(thirdTransitions).toEqual(["reconnecting", "error"]);
    expect(third.status).toBe("error");
    expect(third.label).toBe("Errore di connessione");
    expect(third.error).toBeInstanceOf(ApiNetworkError);
    expect(third.health).toBeNull();
    expect(third.server).toBeNull();
    expect(third.authenticated).toBe(false);
    // Solo /health: dopo il fallimento non si chiama /status.
    expect(requests).toHaveLength(5);
  });

  it("goes to error on health failure and returns to connecting on a later successful check", async () => {
    let healthy = false;
    const handler: FetchHandler = (request) => {
      if (request.url === `${OPERATOR_BASE_URL}/health`) {
        if (!healthy) {
          throw new TypeError("ECONNREFUSED");
        }
        return jsonResponse(healthBody);
      }
      if (request.url === `${OPERATOR_BASE_URL}/status`) {
        return jsonResponse(statusBody);
      }
      return problemResponse(makeProblem({ status: 404, code: "not_found" }), 404);
    };
    const { connection, requests } = setupConnection(handler, { authenticated: true });
    const seen: ConnectionStatus[] = [];
    connection.subscribe((snapshot) => seen.push(snapshot.status));

    const failed = await connection.check();
    expect(failed.status).toBe("error");
    expect(failed.label).toBe("Errore di connessione");
    expect(failed.error).toBeInstanceOf(ApiNetworkError);
    expect(failed.health).toBeNull();
    expect(failed.server).toBeNull();
    expect(failed.authenticated).toBe(false);
    expect(seen).toEqual(["connecting", "error"]);
    expect(requests).toHaveLength(1);

    healthy = true;
    seen.length = 0;
    const recovered = await connection.check();
    expect(recovered.status).toBe("connected");
    expect(recovered.authenticated).toBe(true);
    expect(seen).toEqual(["connecting", "connected"]);
    expect(requests.map((request) => request.url)).toEqual([
      `${OPERATOR_BASE_URL}/health`,
      `${OPERATOR_BASE_URL}/health`,
      `${OPERATOR_BASE_URL}/status`,
    ]);
  });

  it("maps a 401 on /status (no valid session) to disconnected with health kept", async () => {
    const { connection, requests } = setupConnection((request) => {
      if (request.url === `${OPERATOR_BASE_URL}/health`) {
        return jsonResponse(healthBody);
      }
      if (request.url === `${OPERATOR_BASE_URL}/status`) {
        return problemResponse(
          makeProblem({
            status: 401,
            code: "unauthenticated",
            title: "Autenticazione richiesta",
            detail: "Credenziale mancante o non valida.",
            trace_id: "tr_401",
          }),
          401,
        );
      }
      return problemResponse(makeProblem({ status: 404, code: "not_found" }), 404);
    });
    const seen: ConnectionStatus[] = [];
    connection.subscribe((snapshot) => seen.push(snapshot.status));

    const result = await connection.check();

    expect(result.status).toBe("disconnected");
    expect(result.label).toBe("Non collegato");
    expect(result.health).toEqual(healthBody);
    expect(result.server).toBeNull();
    expect(result.error).toBeNull();
    expect(result.authenticated).toBe(false);
    expect(typeof result.lastCheckedAt).toBe("number");
    expect(seen).toEqual(["connecting", "disconnected"]);
    expect(requests.map((request) => `${request.method} ${request.url}`)).toEqual([
      `GET ${OPERATOR_BASE_URL}/health`,
      `GET ${OPERATOR_BASE_URL}/status`,
    ]);
    for (const request of requests) {
      expect(headerValue(request, "Authorization")).toBeUndefined();
    }
  });

  it("goes to error with ApiProblemError when /status returns 403, keeping health", async () => {
    const { connection } = setupConnection((request) => {
      if (request.url === `${OPERATOR_BASE_URL}/health`) {
        return jsonResponse(healthBody);
      }
      if (request.url === `${OPERATOR_BASE_URL}/status`) {
        return problemResponse(
          makeProblem({
            status: 403,
            code: "forbidden",
            title: "Operazione non consentita",
            detail: "Scope mancante.",
            action: "Usa un dispositivo con lo scope richiesto.",
            trace_id: "tr_403",
          }),
          403,
        );
      }
      return problemResponse(makeProblem({ status: 404, code: "not_found" }), 404);
    }, { authenticated: true });

    const result = await connection.check();

    expect(result.status).toBe("error");
    expect(result.label).toBe("Errore di connessione");
    expect(result.error).toBeInstanceOf(ApiProblemError);
    const problemError = result.error as ApiProblemError;
    expect(problemError.status).toBe(403);
    expect(problemError.code).toBe("forbidden");
    expect(problemError.traceId).toBe("tr_403");
    expect(result.health).toEqual(healthBody);
    expect(result.server).toBeNull();
    expect(result.authenticated).toBe(false);
  });

  it("single-flights concurrent checks and ignores stale results after markDisconnected", async () => {
    let releaseHealth: ((response: Response) => void) | undefined;
    let healthCalls = 0;
    const { connection, requests } = setupConnection((request) => {
      if (request.url.endsWith("/health")) {
        healthCalls += 1;
        return new Promise<Response>((resolve) => {
          releaseHealth = resolve;
        });
      }
      if (request.url.endsWith("/status")) {
        return jsonResponse(statusBody);
      }
      return problemResponse(makeProblem({ status: 404, code: "not_found" }), 404);
    }, { authenticated: true });

    const first = connection.check();
    const second = connection.check();
    expect(second).toBe(first);
    await vi.waitFor(() => {
      expect(healthCalls).toBe(1);
    });
    await Promise.resolve();
    expect(releaseHealth).toBeTypeOf("function");
    releaseHealth!(jsonResponse(healthBody));
    const result = await first;
    expect(result.status).toBe("connected");
    expect(healthCalls).toBe(1);
    expect(requests.filter((request) => request.url.endsWith("/status"))).toHaveLength(1);

    // Un check in volo reso stantio da markDisconnected non tocca lo stato.
    let releaseSecondHealth: ((response: Response) => void) | undefined;
    const harness = makeFetchHarness((request) => {
      if (request.url.endsWith("/health")) {
        return new Promise<Response>((resolve) => {
          releaseSecondHealth = resolve;
        });
      }
      if (request.url.endsWith("/status")) {
        return jsonResponse(statusBody);
      }
      return problemResponse(makeProblem({ status: 404, code: "not_found" }), 404);
    });
    const otherClient = createApiClient({
      fetch: harness.fetchMock,
      tokenProvider: { getAccessToken: () => "at_ok" },
    });
    const otherConnection = createConnectionMonitor({ client: otherClient });
    const inFlight = otherConnection.check();
    await vi.waitFor(() => {
      expect(releaseSecondHealth).toBeTypeOf("function");
    });
    otherConnection.markDisconnected();
    expect(otherConnection.state.status).toBe("disconnected");
    expect(otherConnection.state.health).toBeNull();
    releaseSecondHealth!(jsonResponse(healthBody));
    const stale = await inFlight;
    expect(stale.status).toBe("disconnected");
    expect(otherConnection.state.status).toBe("disconnected");
    expect(harness.requests.filter((request) => request.url.endsWith("/status"))).toHaveLength(0);
  });
});
