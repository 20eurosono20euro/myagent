import { afterEach, describe, expect, it, vi } from "vitest";
import {
  ApiAbortError,
  ApiInvalidResponseError,
  ApiNetworkError,
  ApiTimeoutError,
  DEFAULT_ADMIN_BASE_URL,
  DEFAULT_OPERATOR_BASE_URL,
  StepUpUnavailableError,
  createApiClient,
  generateIdempotencyKey,
  type FetchLike,
} from "./client";
import {
  captureError,
  captureProblem,
  emptyResponse,
  headerValue,
  jsonResponse,
  makeFetchHarness,
  makeProblem,
  problemResponse,
  requestAt,
  textResponse,
} from "./test-helpers";

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("ApiClient", () => {
  it("uses default operator/admin base URLs and listener helpers", async () => {
    const harness = makeFetchHarness((request) => {
      if (request.url === `${DEFAULT_OPERATOR_BASE_URL}/health`) {
        return jsonResponse({ status: "ok", version: "0.1.0", api_version: "1", uptime_s: 1 });
      }
      if (request.url === `${DEFAULT_ADMIN_BASE_URL}/auth/me`) {
        return jsonResponse({ audience: "admin" });
      }
      return problemResponse(makeProblem({ status: 404, code: "not_found" }), 404);
    });
    const client = createApiClient({ fetch: harness.fetchMock });

    expect(client.getBaseUrl()).toBe(DEFAULT_OPERATOR_BASE_URL);
    expect(client.getBaseUrl("operator")).toBe(DEFAULT_OPERATOR_BASE_URL);
    expect(client.getBaseUrl("admin")).toBe(DEFAULT_ADMIN_BASE_URL);

    const health = await client.operator.get<{ status: string }>("/health");
    const me = await client.admin.get<{ audience: string }>("/auth/me");
    const diagnostics = await client.request<{ audience: string }>("GET", "/auth/me", {
      listener: "admin",
    });

    expect(health.status).toBe("ok");
    expect(me.audience).toBe("admin");
    expect(diagnostics.audience).toBe("admin");
    expect(harness.requests.map((request) => request.url)).toEqual([
      `${DEFAULT_OPERATOR_BASE_URL}/health`,
      `${DEFAULT_ADMIN_BASE_URL}/auth/me`,
      `${DEFAULT_ADMIN_BASE_URL}/auth/me`,
    ]);
    for (const request of harness.requests) {
      expect(request.method).toBe("GET");
      expect(request.headers.Accept).toBe("application/json");
      expect(headerValue(request, "Idempotency-Key")).toBeUndefined();
      expect(headerValue(request, "Authorization")).toBeUndefined();
      expect(request.body).toBeUndefined();
    }
  });

  it("supports custom base URLs, normalized slashes and query parameters", async () => {
    const harness = makeFetchHarness(() => jsonResponse({ items: [], next_cursor: null }));
    const client = createApiClient({
      fetch: harness.fetchMock,
      operatorBaseUrl: "http://127.0.0.1:9999/api/v1/",
      adminBaseUrl: "http://127.0.0.1:8888/api/v1///",
    });

    expect(client.getBaseUrl()).toBe("http://127.0.0.1:9999/api/v1");
    expect(client.getBaseUrl("admin")).toBe("http://127.0.0.1:8888/api/v1");

    await client.operator.get("/runs", {
      query: {
        limit: 50,
        after: undefined,
        cursor: null,
        flag: true,
        since: "2026-12-21T10:00:00Z",
      },
    });
    await client.admin.get("/devices");

    const firstUrl = new URL(requestAt(harness.requests, 0).url);
    expect(firstUrl.origin).toBe("http://127.0.0.1:9999");
    expect(firstUrl.pathname).toBe("/api/v1/runs");
    expect(firstUrl.searchParams.get("limit")).toBe("50");
    expect(firstUrl.searchParams.get("flag")).toBe("true");
    expect(firstUrl.searchParams.get("since")).toBe("2026-12-21T10:00:00Z");
    expect(firstUrl.searchParams.has("after")).toBe(false);
    expect(firstUrl.searchParams.has("cursor")).toBe(false);
    expect(requestAt(harness.requests, 1).url).toBe("http://127.0.0.1:8888/api/v1/devices");
  });

  it("adds Idempotency-Key only to POST, unless the caller supplies one", async () => {
    const harness = makeFetchHarness(() => jsonResponse({ ok: true }, 201));
    const client = createApiClient({ fetch: harness.fetchMock });

    await client.operator.post("/runs", { prompt: "ciao" });
    await client.operator.post("/runs", { prompt: "ciao" });
    await client.operator.post("/runs", { prompt: "esplicita" }, { idempotencyKey: "fixed-key" });
    await client.operator.post(
      "/runs",
      { prompt: "header" },
      { headers: { "idempotency-key": "caller-key" } },
    );
    await client.operator.get("/runs");
    await client.operator.patch("/runs/run_1", { title: "x" });
    await client.operator.delete("/runs/run_1");

    const [first, second, explicit, headerCall, getCall, patchCall, deleteCall] = [0, 1, 2, 3, 4, 5, 6].map(
      (index) => requestAt(harness.requests, index),
    );
    const firstKey = headerValue(first!, "Idempotency-Key");
    const secondKey = headerValue(second!, "Idempotency-Key");
    expect(firstKey).toBeTruthy();
    expect(secondKey).toBeTruthy();
    expect(firstKey).not.toBe(secondKey);
    expect(headerValue(explicit!, "Idempotency-Key")).toBe("fixed-key");
    expect(headerValue(headerCall!, "Idempotency-Key")).toBe("caller-key");
    expect(headerValue(getCall!, "Idempotency-Key")).toBeUndefined();
    expect(headerValue(patchCall!, "Idempotency-Key")).toBeUndefined();
    expect(headerValue(deleteCall!, "Idempotency-Key")).toBeUndefined();

    expect(first!.method).toBe("POST");
    expect(first!.headers["Content-Type"]).toBe("application/json");
    expect(first!.body).toEqual({ prompt: "ciao" });
    expect(getCall!.headers["Content-Type"]).toBeUndefined();
    expect(getCall!.body).toBeUndefined();
    expect(patchCall!.body).toEqual({ title: "x" });
    expect(headerValue(patchCall!, "Content-Type")).toBe("application/json");
  });

  it("returns undefined on 204 without trying to parse a body", async () => {
    const harness = makeFetchHarness(() => emptyResponse(204));
    const client = createApiClient({ fetch: harness.fetchMock });

    const result = await client.operator.post<void>("/auth/logout");

    expect(result).toBeUndefined();
    const request = requestAt(harness.requests, 0);
    expect(request.method).toBe("POST");
    expect(request.headers.Accept).toBe("application/json");
    expect(request.headers["Content-Type"]).toBeUndefined();
    expect(request.body).toBeUndefined();
    expect(headerValue(request, "Idempotency-Key")).toBeTruthy();
  });

  it("throws ApiProblemError with trace_id/code/action for 4xx and 5xx", async () => {
    const conflict = makeProblem({
      status: 409,
      code: "idempotency_conflict",
      title: "Conflitto di idempotenza",
      detail: "Stessa chiave con body diverso.",
      action: "Usa una nuova chiave.",
      trace_id: "tr_409",
    });
    const limited = makeProblem({
      status: 429,
      code: "rate_limited",
      title: "Troppe richieste",
      detail: "Riprova tra poco.",
      action: "Rispetta Retry-After.",
      trace_id: "tr_429",
    });
    const serverError = makeProblem({
      status: 500,
      code: "internal_error",
      title: "Errore interno",
      detail: "Errore imprevisto.",
      trace_id: "tr_500",
    });
    const responses = [
      problemResponse(conflict, 409),
      problemResponse(limited, 429),
      problemResponse(serverError, 500),
    ];
    const harness = makeFetchHarness(() => {
      const next = responses.shift();
      if (next === undefined) {
        throw new Error("Nessuna risposta mock rimasta.");
      }
      return next;
    });
    const client = createApiClient({ fetch: harness.fetchMock });

    const conflictError = await captureProblem(
      client.operator.post("/runs", { prompt: "x" }),
    );
    expect(conflictError.status).toBe(409);
    expect(conflictError.code).toBe("idempotency_conflict");
    expect(conflictError.traceId).toBe("tr_409");
    expect(conflictError.action).toBe("Usa una nuova chiave.");
    expect(conflictError.problem.instance).toBe("/runs");

    const rateLimitError = await captureProblem(client.operator.get("/runs"));
    expect(rateLimitError.status).toBe(429);
    expect(rateLimitError.code).toBe("rate_limited");
    expect(rateLimitError.traceId).toBe("tr_429");
    expect(rateLimitError.action).toBe("Rispetta Retry-After.");
    expect(rateLimitError.problem.instance).toBe("/runs");

    const serverProblem = await captureProblem(client.operator.get("/runs"));
    expect(serverProblem.status).toBe(500);
    expect(serverProblem.code).toBe("internal_error");
    expect(serverProblem.traceId).toBe("tr_500");
    expect(serverProblem.problem.instance).toBe("/runs");
  });

  it("wraps fetch failures in ApiNetworkError and invalid 2xx JSON in ApiInvalidResponseError", async () => {
    const networkHarness = makeFetchHarness(() => {
      throw new TypeError("Failed to fetch");
    });
    const networkClient = createApiClient({ fetch: networkHarness.fetchMock });
    const networkError = await captureError(networkClient.operator.get("/health"));
    expect(networkError).toBeInstanceOf(ApiNetworkError);
    expect((networkError as ApiNetworkError).message).toContain(
      `${DEFAULT_OPERATOR_BASE_URL}/health`,
    );
    expect((networkError as ApiNetworkError).cause).toBeInstanceOf(TypeError);

    const invalidHarness = makeFetchHarness(() => textResponse("non-json", 200));
    const invalidClient = createApiClient({ fetch: invalidHarness.fetchMock });
    const invalidError = await captureError(invalidClient.operator.get("/health"));
    expect(invalidError).toBeInstanceOf(ApiInvalidResponseError);
    expect((invalidError as ApiInvalidResponseError).status).toBe(200);
  });

  it("aborts a request after timeout and reports ApiTimeoutError", async () => {
    vi.useFakeTimers();
    let capturedSignal: AbortSignal | undefined;
    const fetchMock = vi.fn<FetchLike>((_input, init) => {
      capturedSignal = init?.signal ?? undefined;
      return new Promise<Response>(() => undefined);
    });
    const client = createApiClient({ fetch: fetchMock, timeoutMs: 50 });

    const request = client.operator.get("/slow");
    const assertion = expect(request).rejects.toBeInstanceOf(ApiTimeoutError);
    await vi.advanceTimersByTimeAsync(50);
    await assertion;
    expect(capturedSignal?.aborted).toBe(true);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("honours a pre-aborted AbortSignal without calling fetch", async () => {
    const harness = makeFetchHarness(() => jsonResponse({}));
    const client = createApiClient({ fetch: harness.fetchMock });
    const controller = new AbortController();
    controller.abort();

    await expect(
      client.operator.get("/runs", { signal: controller.signal }),
    ).rejects.toBeInstanceOf(ApiAbortError);
    expect(harness.requests).toHaveLength(0);
  });

  it("on 401 refreshes once and retries keeping the same POST body and Idempotency-Key", async () => {
    const state: { token: string | null } = { token: "at_old" };
    const refreshHandler = vi.fn(async (rejected: string | null) => {
      expect(rejected).toBe("at_old");
      state.token = "at_new";
      return true;
    });
    let firstCall = true;
    const harness = makeFetchHarness(() => {
      if (firstCall) {
        firstCall = false;
        return problemResponse(
          makeProblem({
            status: 401,
            code: "unauthenticated",
            title: "Autenticazione richiesta",
            detail: "Access token scaduto.",
            trace_id: "tr_401",
          }),
          401,
        );
      }
      return jsonResponse({ id: "run_1" }, 201);
    });
    const client = createApiClient({
      fetch: harness.fetchMock,
      tokenProvider: { getAccessToken: () => state.token },
      refreshHandler,
    });

    const result = await client.operator.post<{ id: string }>("/runs", { prompt: "ciao" });

    expect(result).toEqual({ id: "run_1" });
    expect(refreshHandler).toHaveBeenCalledTimes(1);
    expect(harness.requests).toHaveLength(2);
    const first = requestAt(harness.requests, 0);
    const second = requestAt(harness.requests, 1);
    expect(headerValue(first, "Authorization")).toBe("Bearer at_old");
    expect(headerValue(second, "Authorization")).toBe("Bearer at_new");
    const key = headerValue(first, "Idempotency-Key");
    expect(key).toBeTruthy();
    expect(headerValue(second, "Idempotency-Key")).toBe(key);
    expect(first.body).toEqual({ prompt: "ciao" });
    expect(second.body).toEqual({ prompt: "ciao" });
  });

  it("does not refresh on a second 401, on failed refresh, or with auth disabled", async () => {
    const unauthorized = problemResponse(
      makeProblem({
        status: 401,
        code: "unauthenticated",
        title: "Autenticazione richiesta",
        detail: "Access scaduto.",
        trace_id: "tr_401",
      }),
      401,
    );

    // Refresh riuscito ma il retry resta 401: il refresh avviene una sola volta.
    const state: { token: string | null } = { token: "at_old" };
    const retryHarness = makeFetchHarness(() => unauthorized.clone());
    const retryRefresh = vi.fn(async () => {
      state.token = "at_new";
      return true;
    });
    const retryClient = createApiClient({
      fetch: retryHarness.fetchMock,
      tokenProvider: { getAccessToken: () => state.token },
      refreshHandler: retryRefresh,
    });
    const retryError = await captureProblem(retryClient.operator.get("/runs"));
    expect(retryError.status).toBe(401);
    expect(retryError.traceId).toBe("tr_401");
    expect(retryRefresh).toHaveBeenCalledTimes(1);
    expect(retryHarness.requests).toHaveLength(2);

    // Refresh fallito (handler false): nessun retry, errore 401 originale.
    const failHarness = makeFetchHarness(() => unauthorized.clone());
    const failRefresh = vi.fn(async () => false);
    const failClient = createApiClient({
      fetch: failHarness.fetchMock,
      tokenProvider: { getAccessToken: () => "at_old" },
      refreshHandler: failRefresh,
    });
    const failError = await captureProblem(failClient.operator.get("/runs"));
    expect(failError.status).toBe(401);
    expect(failRefresh).toHaveBeenCalledTimes(1);
    expect(failHarness.requests).toHaveLength(1);

    // auth: false (es. /auth/refresh) non tenta il refresh.
    const publicHarness = makeFetchHarness(() => unauthorized.clone());
    const publicRefresh = vi.fn(async () => true);
    const publicClient = createApiClient({
      fetch: publicHarness.fetchMock,
      tokenProvider: { getAccessToken: () => "at_old" },
      refreshHandler: publicRefresh,
    });
    const publicError = await captureProblem(
      publicClient.operator.post("/auth/refresh", { refresh_token: "rt_old" }, { auth: false }),
    );
    expect(publicError.status).toBe(401);
    expect(publicRefresh).not.toHaveBeenCalled();
    expect(publicHarness.requests).toHaveLength(1);
    expect(headerValue(requestAt(publicHarness.requests, 0), "Authorization")).toBeUndefined();
  });

  it("step-up throws StepUpUnavailableError without a provider and posts the token with one", async () => {
    const stepUpBody = {
      reauthenticated: true,
      authenticated_at: "2026-12-21T10:00:00Z",
      admin_recent_until: "2026-12-21T10:10:00Z",
    };
    const harness = makeFetchHarness(() => jsonResponse(stepUpBody));
    const withoutProvider = createApiClient({ fetch: harness.fetchMock });
    await expect(withoutProvider.stepUp()).rejects.toBeInstanceOf(StepUpUnavailableError);
    expect(harness.requests).toHaveLength(0);

    const nullProvider = createApiClient({
      fetch: harness.fetchMock,
      stepUpTokenProvider: { getStepUpToken: () => null },
    });
    await expect(nullProvider.stepUp()).rejects.toBeInstanceOf(StepUpUnavailableError);
    expect(harness.requests).toHaveLength(0);

    const withProvider = createApiClient({
      fetch: harness.fetchMock,
      tokenProvider: { getAccessToken: () => "at_admin" },
      stepUpTokenProvider: { getStepUpToken: () => "reauth_monouso" },
    });
    const result = await withProvider.stepUp();

    expect(result).toEqual(stepUpBody);
    const request = requestAt(harness.requests, 0);
    expect(request.url).toBe(`${DEFAULT_ADMIN_BASE_URL}/auth/step-up`);
    expect(request.method).toBe("POST");
    expect(headerValue(request, "Authorization")).toBe("Bearer at_admin");
    expect(request.body).toEqual({ reauth_token: "reauth_monouso" });
    expect(JSON.stringify(result)).not.toContain("reauth_monouso");
  });

  it("generateIdempotencyKey returns UUIDv4 and has a fallback without WebCrypto", () => {
    const uuidPattern =
      /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
    expect(generateIdempotencyKey()).toMatch(uuidPattern);

    vi.stubGlobal("crypto", {});
    expect(generateIdempotencyKey()).toMatch(uuidPattern);
  });
});
