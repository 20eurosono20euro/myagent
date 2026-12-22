import { describe, expect, it, vi } from "vitest";
import {
  AuthService,
  TokenStore,
  type AuthMe,
  type AuthTokens,
  type PairingCompleteRequest,
  type PairingCompleteResult,
  type PairingSession,
  type StepUpResult,
  type TokenSnapshot,
} from "./auth";
import {
  StepUpUnavailableError,
  createApiClient,
  type StepUpTokenProvider,
} from "./client";
import {
  ADMIN_BASE_URL,
  OPERATOR_BASE_URL,
  captureProblem,
  emptyResponse,
  headerValue,
  jsonResponse,
  makeFetchHarness,
  makeProblem,
  problemResponse,
  requestAt,
  type FetchHandler,
} from "./test-helpers";

const adminTokens: AuthTokens = {
  device_id: "dev_admin",
  access_token: "at_admin",
  refresh_token: "rt_admin",
  token_type: "Bearer",
  expires_in: 900,
  server_version: "0.1.0-preview",
  scopes: ["read", "write", "approve", "admin"],
};

const operatorTokens: AuthTokens = {
  device_id: "dev_op",
  access_token: "at_op",
  refresh_token: "rt_op",
  token_type: "Bearer",
  expires_in: 900,
  server_version: "0.1.0-preview",
  scopes: ["read", "write", "approve"],
};

const tokensOne: AuthTokens = {
  ...operatorTokens,
  device_id: "dev_1",
  access_token: "at_1",
  refresh_token: "rt_1",
};

const tokensTwo: AuthTokens = {
  ...operatorTokens,
  device_id: "dev_1",
  access_token: "at_2",
  refresh_token: "rt_2",
};

const meBody: AuthMe = {
  device_id: "dev_1",
  session_id: "sess_1",
  device_name: "desktop-locale",
  platform: "linux",
  scopes: ["read", "write", "approve"],
  audience: "operator",
  workspace: { id: "ws_local", name: "Workspace locale" },
  session: { expires_at: "2026-12-21T10:15:00Z", interactive_recent: true },
  server_version: "0.1.0-preview",
};

function setupAuth(handler: FetchHandler, options: { stepUpTokenProvider?: StepUpTokenProvider } = {}) {
  const harness = makeFetchHarness(handler);
  const client = createApiClient({
    fetch: harness.fetchMock,
    stepUpTokenProvider: options.stepUpTokenProvider,
  });
  const auth = new AuthService({ client, stepUpTokenProvider: options.stepUpTokenProvider });
  return { ...harness, client, auth };
}

function unauthorizedProblem(traceId = "tr_401") {
  return problemResponse(
    makeProblem({
      status: 401,
      code: "unauthenticated",
      title: "Autenticazione richiesta",
      detail: "Access token scaduto.",
      trace_id: traceId,
    }),
    401,
  );
}

describe("AuthService", () => {
  it("bootstraps on the admin listener, stores tokens in memory only and never persists them", async () => {
    const { auth, client, requests } = setupAuth((request) => {
      if (request.url === `${ADMIN_BASE_URL}/auth/bootstrap`) {
        return jsonResponse(adminTokens);
      }
      return problemResponse(makeProblem({ status: 404, code: "not_found" }), 404);
    });
    const seen: TokenSnapshot[] = [];
    auth.tokens.subscribe((snapshot) => seen.push(snapshot));

    const result = await auth.bootstrap("bts_segreto", {
      name: "desktop-locale",
      platform: "linux",
      app_version: "0.1.0",
    });

    expect(result).toEqual(adminTokens);
    expect(auth.isAuthenticated).toBe(true);
    expect(auth.tokens.accessToken).toBe("at_admin");
    expect(auth.tokens.refreshToken).toBe("rt_admin");
    expect(auth.tokens.deviceId).toBe("dev_admin");
    expect(auth.tokens.scopes).toEqual(["read", "write", "approve", "admin"]);
    expect(client.hasAccessToken()).toBe(true);
    expect(seen).toHaveLength(1);
    expect(seen[0]?.authenticated).toBe(true);
    expect(seen[0]?.deviceId).toBe("dev_admin");

    const request = requestAt(requests, 0);
    expect(request.url).toBe(`${ADMIN_BASE_URL}/auth/bootstrap`);
    expect(request.method).toBe("POST");
    expect(headerValue(request, "Authorization")).toBeUndefined();
    expect(headerValue(request, "Idempotency-Key")).toBeTruthy();
    expect(request.body).toEqual({
      bootstrap_secret: "bts_segreto",
      device: { name: "desktop-locale", platform: "linux", app_version: "0.1.0" },
    });

    // Token policy ADR-0022 §4: nessuna persistenza nel browser.
    expect(localStorage.length).toBe(0);
    expect(sessionStorage.length).toBe(0);
    expect(localStorage.getItem("at_admin")).toBeNull();
    expect(sessionStorage.getItem("rt_admin")).toBeNull();
  });

  it("runs the whole pairing sequence on the correct listeners with the right auth", async () => {
    const pairingSession: PairingSession = {
      pairing_id: "pair_1",
      code: "K7M2-Q9XD",
      qr_payload: {
        v: 1,
        server_url: "http://127.0.0.1:8765",
        pairing_id: "pair_1",
        code: "K7M2-Q9XD",
        fingerprint: "sha256:test",
        expires_at: "2026-12-21T10:05:00Z",
      },
      expires_at: "2026-12-21T10:05:00Z",
      server: { url: "http://127.0.0.1:8765", fingerprint: "sha256:test" },
      require_confirmation: true,
      status: "pending",
      pending_device: null,
    };
    const completeRequest: PairingCompleteRequest = {
      pairing_id: "pair_1",
      code: "K7M2-Q9XD",
      device: { name: "telefono", platform: "android", app_version: "1.0" },
      client_nonce: "nonce-di-prova-1234567890",
    };
    const pendingResult: PairingCompleteResult = {
      status: "pending_confirmation",
      pairing_id: "pair_1",
      expires_at: "2026-12-21T10:05:00Z",
      device_id: null,
      access_token: null,
      refresh_token: null,
      token_type: null,
      expires_in: null,
    };
    const responses = [
      jsonResponse(adminTokens),
      jsonResponse(pairingSession, 201),
      jsonResponse(pendingResult),
      emptyResponse(204),
      jsonResponse(operatorTokens),
      jsonResponse(meBody),
    ];
    const { auth, requests } = setupAuth(() => {
      const next = responses.shift();
      if (next === undefined) {
        throw new Error("Nessuna risposta mock rimasta.");
      }
      return next;
    });

    await auth.bootstrap("bts_segreto");
    const session = await auth.pairingStart(
      { ttl_seconds: 120, label: "telefono" },
      { idempotencyKey: "start-key-1" },
    );
    const complete = await auth.pairingComplete(completeRequest);
    // Complete con conferma richiesta: nessun token nuovo, resta la sessione admin.
    expect(complete.status).toBe("pending_confirmation");
    expect(auth.tokens.accessToken).toBe("at_admin");

    await auth.pairingConfirm(session.pairing_id);
    expect(auth.tokens.accessToken).toBe("at_admin");

    const claimed = await auth.pairingClaim(session.pairing_id, {
      code: session.code,
      client_nonce: completeRequest.client_nonce,
    });
    expect(claimed).toEqual(operatorTokens);
    expect(auth.tokens.accessToken).toBe("at_op");
    expect(auth.tokens.deviceId).toBe("dev_op");

    const me = await auth.me();
    expect(me.audience).toBe("operator");

    expect(requests.map((request) => `${request.method} ${request.url}`)).toEqual([
      `POST ${ADMIN_BASE_URL}/auth/bootstrap`,
      `POST ${ADMIN_BASE_URL}/auth/pairing/start`,
      `POST ${OPERATOR_BASE_URL}/auth/pairing/complete`,
      `POST ${ADMIN_BASE_URL}/auth/pairings/pair_1/confirm`,
      `POST ${OPERATOR_BASE_URL}/auth/pairings/pair_1/claim`,
      `GET ${OPERATOR_BASE_URL}/auth/me`,
    ]);

    const [bootstrap, start, completeCall, confirm, claim, meCall] = [0, 1, 2, 3, 4, 5].map(
      (index) => requestAt(requests, index),
    );
    expect(headerValue(bootstrap!, "Authorization")).toBeUndefined();
    expect(headerValue(start!, "Authorization")).toBe("Bearer at_admin");
    expect(headerValue(start!, "Idempotency-Key")).toBe("start-key-1");
    expect(start!.body).toEqual({
      ttl_seconds: 120,
      label: "telefono",
      require_confirmation: true,
    });
    expect(headerValue(completeCall!, "Authorization")).toBeUndefined();
    expect(headerValue(completeCall!, "Idempotency-Key")).toBeTruthy();
    expect(completeCall!.body).toEqual(completeRequest);
    expect(headerValue(confirm!, "Authorization")).toBe("Bearer at_admin");
    expect(headerValue(confirm!, "Idempotency-Key")).toBeTruthy();
    expect(confirm!.body).toBeUndefined();
    expect(headerValue(claim!, "Authorization")).toBeUndefined();
    expect(headerValue(claim!, "Idempotency-Key")).toBeTruthy();
    expect(claim!.body).toEqual({
      code: "K7M2-Q9XD",
      client_nonce: "nonce-di-prova-1234567890",
    });
    expect(headerValue(meCall!, "Authorization")).toBe("Bearer at_op");
  });

  it("stores the session directly when pairing completes with require_confirmation=false", async () => {
    const direct: PairingCompleteResult = {
      status: "paired",
      pairing_id: "pair_2",
      expires_at: "2026-12-21T10:05:00Z",
      device_id: "dev_direct",
      access_token: "at_direct",
      refresh_token: "rt_direct",
      token_type: "Bearer",
      expires_in: 900,
    };
    const { auth, requests } = setupAuth(() => jsonResponse(direct));

    const result = await auth.pairingComplete({
      pairing_id: "pair_2",
      code: "ABCD-1234",
      device: { name: "tablet", platform: "android", app_version: "1.0" },
      client_nonce: "nonce-direct-1234567890",
    });

    expect(result).toEqual(direct);
    expect(auth.isAuthenticated).toBe(true);
    expect(auth.tokens.accessToken).toBe("at_direct");
    expect(auth.tokens.refreshToken).toBe("rt_direct");
    expect(auth.tokens.deviceId).toBe("dev_direct");
    const request = requestAt(requests, 0);
    expect(request.url).toBe(`${OPERATOR_BASE_URL}/auth/pairing/complete`);
    expect(headerValue(request, "Authorization")).toBeUndefined();
    expect(headerValue(request, "Idempotency-Key")).toBeTruthy();
  });

  it("requires an admin session for pairingStart (no Authorization without tokens) and surfaces 401", async () => {
    const harness = makeFetchHarness((request) => {
      if (request.url === `${ADMIN_BASE_URL}/auth/pairing/start`) {
        return problemResponse(
          makeProblem({
            status: 401,
            code: "unauthenticated",
            title: "Autenticazione richiesta",
            detail: "Serve una sessione admin.",
            trace_id: "tr_pair_401",
          }),
          401,
        );
      }
      return problemResponse(makeProblem({ status: 404, code: "not_found" }), 404);
    });
    const client = createApiClient({ fetch: harness.fetchMock });
    const auth = new AuthService({ client });

    const error = await captureProblem(auth.pairingStart({ ttl_seconds: 120 }));

    expect(error.status).toBe(401);
    expect(error.code).toBe("unauthenticated");
    expect(auth.isAuthenticated).toBe(false);
    expect(harness.requests).toHaveLength(1);
    const request = requestAt(harness.requests, 0);
    expect(request.url).toBe(`${ADMIN_BASE_URL}/auth/pairing/start`);
    expect(headerValue(request, "Authorization")).toBeUndefined();
    expect(headerValue(request, "Idempotency-Key")).toBeTruthy();
    expect(request.body).toEqual({ ttl_seconds: 120, require_confirmation: true });
  });

  it("on 401 refreshes on the operator listener and retries once with the rotated token", async () => {
    let meCalls = 0;
    const { auth, requests } = setupAuth((request) => {
      if (request.url === `${OPERATOR_BASE_URL}/auth/me`) {
        meCalls += 1;
        return meCalls === 1 ? unauthorizedProblem("tr_expired") : jsonResponse(meBody);
      }
      if (request.url === `${OPERATOR_BASE_URL}/auth/refresh`) {
        return jsonResponse(operatorTokens);
      }
      return problemResponse(makeProblem({ status: 404, code: "not_found" }), 404);
    });
    auth.tokens.set(adminTokens);

    const me = await auth.me();

    expect(me).toEqual(meBody);
    expect(auth.tokens.accessToken).toBe("at_op");
    expect(auth.tokens.refreshToken).toBe("rt_op");
    expect(requests.map((request) => `${request.method} ${request.url}`)).toEqual([
      `GET ${OPERATOR_BASE_URL}/auth/me`,
      `POST ${OPERATOR_BASE_URL}/auth/refresh`,
      `GET ${OPERATOR_BASE_URL}/auth/me`,
    ]);
    const [first, refreshRequest, retry] = [0, 1, 2].map((index) => requestAt(requests, index));
    expect(headerValue(first!, "Authorization")).toBe("Bearer at_admin");
    expect(headerValue(refreshRequest!, "Authorization")).toBeUndefined();
    expect(refreshRequest!.body).toEqual({ refresh_token: "rt_admin" });
    expect(headerValue(refreshRequest!, "Idempotency-Key")).toBeTruthy();
    expect(headerValue(retry!, "Authorization")).toBe("Bearer at_op");
  });

  it("single-flights concurrent 401 refreshes and retries both requests", async () => {
    let refreshCalls = 0;
    let resolveRefresh: ((response: Response) => void) | undefined;
    const harness = makeFetchHarness((request) => {
      if (request.url === `${OPERATOR_BASE_URL}/auth/refresh`) {
        refreshCalls += 1;
        return new Promise<Response>((resolve) => {
          resolveRefresh = resolve;
        });
      }
      if (request.url === `${OPERATOR_BASE_URL}/auth/me`) {
        const authorization = headerValue(request, "Authorization");
        if (authorization === "Bearer at_1") {
          return unauthorizedProblem("tr_expired");
        }
        if (authorization === "Bearer at_2") {
          return jsonResponse(meBody);
        }
        return unauthorizedProblem("tr_unexpected");
      }
      return problemResponse(makeProblem({ status: 404, code: "not_found" }), 404);
    });
    const client = createApiClient({ fetch: harness.fetchMock });
    const auth = new AuthService({ client });
    auth.tokens.set(tokensOne);

    const first = auth.me();
    const second = auth.me();
    await vi.waitFor(() => {
      expect(refreshCalls).toBe(1);
    });
    // Lascia processare entrambi i 401 prima di rilasciare il refresh.
    await Promise.resolve();
    await Promise.resolve();
    expect(resolveRefresh).toBeTypeOf("function");
    resolveRefresh!(jsonResponse(tokensTwo));

    const [firstResult, secondResult] = await Promise.all([first, second]);

    expect(firstResult).toEqual(meBody);
    expect(secondResult).toEqual(meBody);
    expect(refreshCalls).toBe(1);
    expect(auth.tokens.accessToken).toBe("at_2");
    expect(auth.tokens.refreshToken).toBe("rt_2");
    const refreshRequests = harness.requests.filter((request) =>
      request.url.endsWith("/auth/refresh"),
    );
    expect(refreshRequests).toHaveLength(1);
    expect(refreshRequests[0]?.body).toEqual({ refresh_token: "rt_1" });
    const meRequests = harness.requests.filter((request) => request.url.endsWith("/auth/me"));
    expect(meRequests).toHaveLength(4);
    expect(
      meRequests.filter((request) => headerValue(request, "Authorization") === "Bearer at_2"),
    ).toHaveLength(2);
  });

  it("clears the session when refresh reuse returns 401", async () => {
    const { auth, requests } = setupAuth((request) => {
      if (request.url === `${OPERATOR_BASE_URL}/auth/me`) {
        return unauthorizedProblem("tr_expired");
      }
      if (request.url === `${OPERATOR_BASE_URL}/auth/refresh`) {
        return problemResponse(
          makeProblem({
            status: 401,
            code: "unauthenticated",
            title: "Autenticazione richiesta",
            detail: "Refresh token riusato: famiglia revocata.",
            trace_id: "tr_reuse",
          }),
          401,
        );
      }
      return problemResponse(makeProblem({ status: 404, code: "not_found" }), 404);
    });
    auth.tokens.set(tokensOne);

    const error = await captureProblem(auth.me());

    expect(error.status).toBe(401);
    expect(error.code).toBe("unauthenticated");
    expect(error.traceId).toBe("tr_expired");
    expect(auth.tokens.accessToken).toBeNull();
    expect(auth.tokens.refreshToken).toBeNull();
    expect(auth.isAuthenticated).toBe(false);
    expect(requests.map((request) => `${request.method} ${request.url}`)).toEqual([
      `GET ${OPERATOR_BASE_URL}/auth/me`,
      `POST ${OPERATOR_BASE_URL}/auth/refresh`,
    ]);
  });

  it("refresh rotates tokens directly, and without a refresh token fails without network", async () => {
    const { auth, requests } = setupAuth(() => jsonResponse(tokensTwo));
    auth.tokens.set(tokensOne);

    const rotated = await auth.refresh();

    expect(rotated).toEqual(tokensTwo);
    expect(auth.tokens.accessToken).toBe("at_2");
    expect(auth.tokens.refreshToken).toBe("rt_2");
    const request = requestAt(requests, 0);
    expect(request.url).toBe(`${OPERATOR_BASE_URL}/auth/refresh`);
    expect(request.method).toBe("POST");
    expect(headerValue(request, "Authorization")).toBeUndefined();
    expect(request.body).toEqual({ refresh_token: "rt_1" });
    expect(headerValue(request, "Idempotency-Key")).toBeTruthy();

    const emptyHarness = makeFetchHarness(() => jsonResponse({}));
    const emptyClient = createApiClient({ fetch: emptyHarness.fetchMock });
    const emptyAuth = new AuthService({ client: emptyClient });
    const error = await captureProblem(emptyAuth.refresh());
    expect(error.status).toBe(401);
    expect(error.code).toBe("unauthenticated");
    expect(emptyHarness.requests).toHaveLength(0);
  });

  it("logout revokes the session and clears tokens, treating a 401 as already logged out", async () => {
    const { auth, requests } = setupAuth(() => emptyResponse(204));
    auth.tokens.set(tokensOne);

    await auth.logout();

    expect(auth.tokens.accessToken).toBeNull();
    expect(auth.tokens.refreshToken).toBeNull();
    expect(auth.isAuthenticated).toBe(false);
    const request = requestAt(requests, 0);
    expect(request.url).toBe(`${OPERATOR_BASE_URL}/auth/logout`);
    expect(request.method).toBe("POST");
    expect(headerValue(request, "Authorization")).toBe("Bearer at_1");
    expect(request.body).toBeUndefined();

    const rejected = unauthorizedProblem("tr_revoked");
    const expiredHarness = makeFetchHarness((fetchRequest) => {
      if (fetchRequest.url.endsWith("/auth/logout")) {
        return rejected.clone();
      }
      if (fetchRequest.url.endsWith("/auth/refresh")) {
        return rejected.clone();
      }
      return problemResponse(makeProblem({ status: 404, code: "not_found" }), 404);
    });
    const expiredClient = createApiClient({ fetch: expiredHarness.fetchMock });
    const expiredAuth = new AuthService({ client: expiredClient });
    expiredAuth.tokens.set(tokensOne);
    await expect(expiredAuth.logout()).resolves.toBeUndefined();
    expect(expiredAuth.tokens.accessToken).toBeNull();
    expect(expiredAuth.isAuthenticated).toBe(false);
  });

  it("me uses the operator listener by default and the admin listener on request", async () => {
    const { auth, requests } = setupAuth((request) => {
      if (request.url === `${OPERATOR_BASE_URL}/auth/me`) {
        return jsonResponse({ ...meBody, audience: "operator" });
      }
      if (request.url === `${ADMIN_BASE_URL}/auth/me`) {
        return jsonResponse({ ...meBody, audience: "admin" });
      }
      return problemResponse(makeProblem({ status: 404, code: "not_found" }), 404);
    });
    auth.tokens.set(adminTokens);

    const operatorMe = await auth.me();
    const adminMe = await auth.me("admin");

    expect(operatorMe.audience).toBe("operator");
    expect(adminMe.audience).toBe("admin");
    expect(requests.map((request) => `${request.method} ${request.url}`)).toEqual([
      `GET ${OPERATOR_BASE_URL}/auth/me`,
      `GET ${ADMIN_BASE_URL}/auth/me`,
    ]);
    for (const request of requests) {
      expect(headerValue(request, "Authorization")).toBe("Bearer at_admin");
    }
  });

  it("step-up is unavailable without provider and works with one after a stale-admin 403", async () => {
    const stepUpBody: StepUpResult = {
      reauthenticated: true,
      authenticated_at: "2026-12-21T10:00:00Z",
      admin_recent_until: "2026-12-21T10:10:00Z",
    };
    let deviceCalls = 0;
    const handler: FetchHandler = (request) => {
      if (request.url === `${ADMIN_BASE_URL}/devices`) {
        deviceCalls += 1;
        if (deviceCalls === 1) {
          return problemResponse(
            makeProblem({
              status: 403,
              code: "forbidden",
              title: "Operazione non consentita",
              detail: "La sessione admin non è più recente.",
              action: "Esegui lo step-up locale con myagentd admin-token.",
              trace_id: "tr_stale",
            }),
            403,
          );
        }
        return jsonResponse({ items: [], next_cursor: null });
      }
      if (request.url === `${ADMIN_BASE_URL}/auth/step-up`) {
        return jsonResponse(stepUpBody);
      }
      return problemResponse(makeProblem({ status: 404, code: "not_found" }), 404);
    };

    // Senza provider (browser senza guscio): capacità assente, nessuna rete.
    const plainHarness = makeFetchHarness(handler);
    const plainClient = createApiClient({ fetch: plainHarness.fetchMock });
    const plainAuth = new AuthService({ client: plainClient });
    plainAuth.tokens.set(adminTokens);
    await expect(plainAuth.stepUp()).rejects.toBeInstanceOf(StepUpUnavailableError);
    expect(plainHarness.requests).toHaveLength(0);

    // Provider che non riesce a leggere il token: stessa capacità assente.
    const nullHarness = makeFetchHarness(handler);
    const nullClient = createApiClient({
      fetch: nullHarness.fetchMock,
      stepUpTokenProvider: { getStepUpToken: () => null },
    });
    const nullAuth = new AuthService({
      client: nullClient,
      stepUpTokenProvider: { getStepUpToken: () => null },
    });
    nullAuth.tokens.set(adminTokens);
    await expect(nullAuth.stepUp()).rejects.toBeInstanceOf(StepUpUnavailableError);
    expect(nullHarness.requests).toHaveLength(0);

    // Con provider: 403 → step-up sul listener admin → azione admin ok.
    const provider: StepUpTokenProvider = { getStepUpToken: () => "reauth_locale_monouso" };
    const { auth, client, requests } = setupAuth(handler, { stepUpTokenProvider: provider });
    auth.tokens.set(adminTokens);

    const stale = await captureProblem(client.admin.get("/devices"));
    expect(stale.status).toBe(403);
    expect(stale.code).toBe("forbidden");
    expect(stale.traceId).toBe("tr_stale");
    expect(stale.action).toContain("step-up");
    expect(auth.tokens.accessToken).toBe("at_admin");

    const stepUp = await auth.stepUp();
    expect(stepUp).toEqual(stepUpBody);
    expect(JSON.stringify(stepUp)).not.toContain("reauth_locale_monouso");
    expect(JSON.stringify(stepUp)).not.toContain("at_admin");

    const devices = await client.admin.get<{ items: unknown[] }>("/devices");
    expect(devices.items).toEqual([]);
    expect(requests.map((request) => `${request.method} ${request.url}`)).toEqual([
      `GET ${ADMIN_BASE_URL}/devices`,
      `POST ${ADMIN_BASE_URL}/auth/step-up`,
      `GET ${ADMIN_BASE_URL}/devices`,
    ]);
    const stepUpRequest = requestAt(requests, 1);
    expect(headerValue(stepUpRequest, "Authorization")).toBe("Bearer at_admin");
    expect(headerValue(stepUpRequest, "Idempotency-Key")).toBeTruthy();
    expect(stepUpRequest.body).toEqual({ reauth_token: "reauth_locale_monouso" });
    expect(headerValue(requestAt(requests, 2), "Authorization")).toBe("Bearer at_admin");
  });

  it("TokenStore notifies subscribers on set/clear and stops after unsubscribe", () => {
    const store = new TokenStore();
    const seen: TokenSnapshot[] = [];
    const unsubscribe = store.subscribe((snapshot) => seen.push(snapshot));

    store.set(adminTokens);
    store.clear();
    store.clear();
    unsubscribe();
    store.set(tokensOne);

    expect(seen.map((snapshot) => snapshot.authenticated)).toEqual([true, false]);
    expect(seen[0]?.deviceId).toBe("dev_admin");
    expect(seen[0]?.scopes).toEqual(["read", "write", "approve", "admin"]);
    expect(seen[1]?.accessToken).toBeNull();
    expect(store.getSnapshot().accessToken).toBe("at_1");
    expect(store.getAccessToken()).toBe("at_1");
    expect(store.isAuthenticated).toBe(true);
  });
});
