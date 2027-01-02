#!/usr/bin/env node
/**
 * E2E smoke test: desktop UI (built `dist` + `vite preview`) against a real
 * `myagentd` daemon process (operator + admin listeners), plus a real API flow
 * over the fake provider adapter.
 *
 * Usage:
 *   node scripts/e2e-desktop.mjs            # full smoke
 *   E2E_DESKTOP_SKIP_BROWSER=1 node ...     # skip the headless browser step
 *
 * Environment:
 *   E2E_DESKTOP_PYTHON     python used to run `myagentd` (default: services/myagentd/.venv/bin/python
 *                       if present, else `python3`)
 *   CHROMIUM_PATH       Chromium/Chrome binary for the browser step (optional; skipped with a notice)
 *   E2E_DESKTOP_KEEP=1  keep the temp dir (logs/db) instead of deleting it
 *
 * Nothing here touches the developer's data dirs or ports: every path lives in
 * a fresh temp dir, both listeners bind random free loopback ports, the vault
 * uses a throwaway passphrase file (0600), and all secrets are fake.
 * The browser step is optional: without a Chromium binary the HTTP + SSE +
 * preview-serving checks still run and the browser step is reported as skipped.
 */
import { spawn } from "node:child_process";
import { createRequire } from "node:module";
import {
  chmodSync,
  existsSync,
  mkdtempSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import net from "node:net";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, "..");
const backendDir = resolve(root, "services/myagentd");
const desktopDir = resolve(root, "apps/desktop");
const distDir = resolve(desktopDir, "dist");

const PASSPHRASE = "passphrase-e2e-desktop-lunga-abbastanza";
const FAKE_SECRET = "sk-fake-e2e-desktop-0123456789";
const FINAL_TEXT = "Risposta E2E dal provider fake.";
const STEP_TIMEOUT_MS = 120_000;

const results = [];
let tempDir = null;
const children = [];

function log(message) {
  process.stdout.write(`[e2e-desktop] ${message}\n`);
}

function pass(name, detail = "") {
  results.push({ name, status: "ok", detail });
  log(`PASS ${name}${detail ? `: ${detail}` : ""}`);
}

function fail(name, error) {
  results.push({ name, status: "fail", detail: String(error?.message ?? error) });
  log(`FAIL ${name}: ${String(error?.message ?? error)}`);
}

function skip(name, detail) {
  results.push({ name, status: "skip", detail });
  log(`SKIP ${name}: ${detail}`);
}

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

function freePort() {
  return new Promise((resolvePort, reject) => {
    const server = net.createServer();
    server.unref();
    server.on("error", reject);
    server.listen(0, "127.0.0.1", () => {
      const { port } = server.address();
      server.close(() => resolvePort(port));
    });
  });
}

async function freePorts(count) {
  const ports = new Set();
  while (ports.size < count) {
    ports.add(await freePort());
  }
  return [...ports];
}

function cleanEnv(extra = {}) {
  const env = {};
  for (const [key, value] of Object.entries(process.env)) {
    if (!key.toUpperCase().startsWith("MYAGENTD_")) env[key] = value;
  }
  env.PYTHONUNBUFFERED = "1";
  return { ...env, ...extra };
}

function spawnLogged(name, command, args, options = {}) {
  const child = spawn(command, args, {
    cwd: options.cwd ?? root,
    env: options.env ?? cleanEnv(),
    stdio: ["ignore", "pipe", "pipe"],
    detached: true,
  });
  child.e2eName = name;
  child.output = "";
  const collect = (chunk) => {
    child.output += chunk.toString();
    if (child.output.length > 32_000) child.output = child.output.slice(-32_000);
  };
  child.stdout.on("data", collect);
  child.stderr.on("data", collect);
  child.on("error", (error) => {
    child.output += `\n[spawn error] ${error.message}`;
  });
  children.push(child);
  return child;
}

async function waitFor(check, { timeoutMs = 30_000, intervalMs = 150, label = "condition" } = {}) {
  const deadline = Date.now() + timeoutMs;
  let lastError = null;
  while (Date.now() < deadline) {
    try {
      const value = await check();
      if (value) return value;
    } catch (error) {
      lastError = error;
    }
    await new Promise((resolveWait) => setTimeout(resolveWait, intervalMs));
  }
  throw new Error(`timeout waiting for ${label}${lastError ? `: ${lastError.message}` : ""}`);
}

async function stopChild(child, { signal = "SIGTERM", graceMs = 8_000 } = {}) {
  if (!child || child.exitCode !== null || child.signalCode !== null) return;
  try {
    process.kill(-child.pid, signal);
  } catch {
    try {
      child.kill(signal);
    } catch {
      return;
    }
  }
  const exited = await Promise.race([
    new Promise((resolveExit) => child.once("exit", () => resolveExit(true))),
    new Promise((resolveExit) => setTimeout(() => resolveExit(false), graceMs)),
  ]);
  if (!exited) {
    try {
      process.kill(-child.pid, "SIGKILL");
    } catch {
      try {
        child.kill("SIGKILL");
      } catch {
        /* already gone */
      }
    }
  }
}

async function httpJson(url, options = {}) {
  const response = await fetch(url, {
    ...options,
    headers: { ...(options.headers ?? {}) },
    signal: AbortSignal.timeout(options.timeoutMs ?? 30_000),
  });
  const text = await response.text();
  let body = null;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {
    body = text;
  }
  return { response, body, text };
}

async function expectJson(url, options, expectedStatus, label) {
  const { response, body, text } = await httpJson(url, options);
  assert(
    response.status === expectedStatus,
    `${label}: expected HTTP ${expectedStatus}, got ${response.status}: ${text.slice(0, 400)}`,
  );
  return { response, body };
}

/** Read an SSE response until `predicate(frames)` is true, then abort the stream. */
async function readSseUntil(url, headers, predicate, { timeoutMs = 20_000, label = "SSE" } = {}) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  const frames = [];
  try {
    const response = await fetch(url, { headers, signal: controller.signal });
    assert(response.status === 200, `${label}: expected HTTP 200, got ${response.status}`);
    assert(
      (response.headers.get("content-type") ?? "").startsWith("text/event-stream"),
      `${label}: expected text/event-stream, got ${response.headers.get("content-type")}`,
    );
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let index;
      while ((index = buffer.indexOf("\n\n")) !== -1) {
        const block = buffer.slice(0, index).trim();
        buffer = buffer.slice(index + 2);
        if (!block || block.startsWith(":")) continue;
        const frame = {};
        for (const line of block.split("\n")) {
          if (line.startsWith("id: ")) frame.id = line.slice(4);
          else if (line.startsWith("event: ")) frame.event = line.slice(7);
          else if (line.startsWith("data: ")) frame.data = JSON.parse(line.slice(6));
        }
        if (frame.event) frames.push(frame);
        if (predicate(frames, frame)) {
          await reader.cancel().catch(() => {});
          return frames;
        }
      }
    }
    return frames;
  } catch (error) {
    if (controller.signal.aborted && predicate(frames)) return frames;
    throw new Error(`${label} failed: ${error.message}`);
  } finally {
    clearTimeout(timer);
    controller.abort();
  }
}

function resolvePython() {
  if (process.env.E2E_DESKTOP_PYTHON) return process.env.E2E_DESKTOP_PYTHON;
  const venvPython = join(backendDir, ".venv", "bin", "python");
  return existsSync(venvPython) ? venvPython : "python3";
}

function resolveChromium() {
  const candidates = [
    process.env.CHROMIUM_PATH,
    "/usr/bin/chromium-browser",
    "/usr/bin/chromium",
    "/usr/bin/google-chrome",
    "/usr/bin/google-chrome-stable",
    "/opt/google/chrome/chrome",
  ];
  return candidates.find((candidate) => candidate && existsSync(candidate)) ?? null;
}

async function main() {
  const python = resolvePython();
  const [operatorPort, adminPort, previewPort] = await freePorts(3);
  tempDir = mkdtempSync(join(tmpdir(), "myagent-e2e-desktop-"));
  const paths = {
    data: join(tempDir, "data"),
    config: join(tempDir, "config"),
    run: join(tempDir, "run"),
    logs: join(tempDir, "logs"),
    passphrase: join(tempDir, "passphrase.txt"),
  };
  writeFileSync(paths.passphrase, `${PASSPHRASE}\n`, "utf8");
  chmodSync(paths.passphrase, 0o600);

  const previewOrigin = `http://127.0.0.1:${previewPort}`;
  const operatorBase = `http://127.0.0.1:${operatorPort}/api/v1`;
  const adminBase = `http://127.0.0.1:${adminPort}/api/v1`;
  log(`temp dir: ${tempDir}`);
  log(`ports: operator=${operatorPort} admin=${adminPort} preview=${previewPort}`);

  // ------------------------------------------------------------------ daemon
  const daemon = spawnLogged(
    "myagentd",
    python,
    [
      "-m",
      "myagentd",
      "serve",
      "--data-dir",
      paths.data,
      "--config-dir",
      paths.config,
      "--runtime-dir",
      paths.run,
      "--log-dir",
      paths.logs,
      "--operator-port",
      String(operatorPort),
      "--admin-port",
      String(adminPort),
      "--vault-mode",
      "passphrase",
      "--passphrase-file",
      paths.passphrase,
      "--log-level",
      "INFO",
    ],
    {
      cwd: backendDir,
      env: cleanEnv({
        MYAGENTD_ENABLE_FAKE_PROVIDER: "true",
        MYAGENTD_CORS_ALLOW_ORIGINS: JSON.stringify([previewOrigin]),
      }),
    },
  );

  const checkDaemonAlive = () => {
    if (daemon.exitCode !== null || daemon.signalCode !== null) {
      throw new Error(
        `myagentd exited early (code=${daemon.exitCode}, signal=${daemon.signalCode})\n${daemon.output.slice(-2_000)}`,
      );
    }
  };

  try {
    await waitFor(
      async () => {
        checkDaemonAlive();
        const health = await httpJson(`${operatorBase}/health`, { timeoutMs: 2_000 });
        if (health.response.status !== 200) return false;
        const adminHealth = await httpJson(`${adminBase}/health`, { timeoutMs: 2_000 });
        return adminHealth.response.status === 200 ? health.body : false;
      },
      { timeoutMs: 30_000, label: "myagentd /health (operator + admin)" },
    );
    pass("daemon health", "operator + admin listeners on loopback");

    // ---------------------------------------------------------------- auth
    const tokenCmd = await new Promise((resolveCommand, rejectCommand) => {
      const proc = spawn(python, ["-m", "myagentd", "bootstrap-token", "--runtime-dir", paths.run], {
        cwd: backendDir,
        env: cleanEnv(),
        stdio: ["ignore", "pipe", "pipe"],
      });
      let stdout = "";
      let stderr = "";
      proc.stdout.on("data", (chunk) => (stdout += chunk.toString()));
      proc.stderr.on("data", (chunk) => (stderr += chunk.toString()));
      proc.on("error", rejectCommand);
      proc.on("close", (code) => {
        if (code !== 0) rejectCommand(new Error(`bootstrap-token exited ${code}: ${stderr}`));
        else resolveCommand(stdout.trim());
      });
    });
    assert(tokenCmd.startsWith("bts_"), "bootstrap-token output must start with bts_");

    const { body: tokens } = await expectJson(
      `${adminBase}/auth/bootstrap`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json", "Idempotency-Key": "e2e-bootstrap" },
        body: JSON.stringify({
          bootstrap_secret: tokenCmd,
          device: { name: "e2e-desktop", platform: "linux", app_version: "0.1.0" },
        }),
      },
      200,
      "POST /auth/bootstrap",
    );
    assert(typeof tokens.access_token === "string" && tokens.access_token.length > 10, "missing access_token");
    const authHeaders = { Authorization: `Bearer ${tokens.access_token}` };
    pass("auth bootstrap", "admin device token issued from runtime bootstrap secret");

    const { body: me } = await expectJson(`${operatorBase}/auth/me`, { headers: authHeaders }, 200, "GET /auth/me");
    assert(me.audience === "operator", `expected operator audience, got ${me.audience}`);
    assert(Array.isArray(me.scopes) && me.scopes.includes("admin"), "token must carry admin scope");
    pass("token audience", `operator listener, scopes=${me.scopes.length}`);

    // ------------------------------------------------------------- provider
    const { body: provider } = await expectJson(
      `${adminBase}/providers`,
      {
        method: "POST",
        headers: { ...authHeaders, "Content-Type": "application/json" },
        body: JSON.stringify({
          name: "E2E fake provider",
          kind: "fake",
          default_model: "fake-chat",
          adapter_options: { final_text: FINAL_TEXT },
        }),
      },
      201,
      "POST /providers",
    );
    assert(typeof provider.id === "string" && provider.id.startsWith("prov_"), "provider id missing");
    await expectJson(
      `${adminBase}/providers/${provider.id}/credentials`,
      {
        method: "POST",
        headers: { ...authHeaders, "Content-Type": "application/json" },
        body: JSON.stringify({ label: "chiave fittizia e2e", secret: FAKE_SECRET }),
      },
      201,
      "POST /providers/{id}/credentials",
    );
    pass("fake provider", `id=${provider.id}, model=fake-chat, credential stored (secret redacted)`);

    // ----------------------------------------------------------- conversation
    const { body: conversation } = await expectJson(
      `${operatorBase}/conversations`,
      {
        method: "POST",
        headers: { ...authHeaders, "Content-Type": "application/json" },
        body: JSON.stringify({ title: "E2E desktop smoke" }),
      },
      201,
      "POST /conversations",
    );
    assert(conversation.id.startsWith("conv_"), "conversation id missing");

    const clientMessageId = crypto.randomUUID();
    const { body: accepted } = await expectJson(
      `${operatorBase}/conversations/${conversation.id}/messages`,
      {
        method: "POST",
        headers: {
          ...authHeaders,
          "Content-Type": "application/json",
          "Idempotency-Key": `e2e-turn-${clientMessageId}`,
        },
        body: JSON.stringify({
          client_message_id: clientMessageId,
          content: "Ciao dal test E2E",
          mode: "chat",
        }),
      },
      202,
      "POST /conversations/{id}/messages",
    );
    assert(accepted.run_id?.startsWith("run_"), "run_id missing from accepted turn");
    pass("conversation + turn accepted", `conv=${conversation.id} run=${accepted.run_id}`);

    // ------------------------------------------------------------------- run
    const run = await waitFor(
      async () => {
        const { response, body } = await httpJson(`${operatorBase}/runs/${accepted.run_id}`, {
          headers: authHeaders,
        });
        assert(response.status === 200, `GET /runs/${accepted.run_id} returned ${response.status}`);
        if (["queued", "running"].includes(body.status)) return false;
        return body;
      },
      { timeoutMs: 30_000, intervalMs: 200, label: `run ${accepted.run_id} completion` },
    );
    assert(run.status === "completed", `run ended with status=${run.status}: ${JSON.stringify(run.error)}`);
    assert(run.result?.text === FINAL_TEXT, `unexpected run result text: ${JSON.stringify(run.result)}`);
    pass("run completed", `status=completed text="${run.result.text}"`);

    const { body: messages } = await expectJson(
      `${operatorBase}/conversations/${conversation.id}/messages`,
      { headers: authHeaders },
      200,
      "GET /conversations/{id}/messages",
    );
    assert(messages.items.length === 2, `expected 2 messages, got ${messages.items.length}`);
    const [userMessage, assistantMessage] = messages.items;
    assert(userMessage.role === "user" && userMessage.status === "complete", "user message not complete");
    assert(assistantMessage.role === "assistant", "second message must be the assistant");
    assert(assistantMessage.status === "complete", `assistant message status=${assistantMessage.status}`);
    const assistantText = (assistantMessage.content ?? [])
      .filter((block) => block.type === "text")
      .map((block) => block.text)
      .join("");
    assert(assistantText === FINAL_TEXT, `assistant text mismatch: ${assistantText}`);
    pass("messages persisted", "user complete + assistant complete with fake reply");

    // ------------------------------------------------------------------- SSE
    const sseFrames = await readSseUntil(
      `${operatorBase}/events?run_id=${accepted.run_id}`,
      authHeaders,
      (frames, frame) => frame.event === "run.completed",
      { label: "SSE /events (bearer)" },
    );
    const types = new Set(sseFrames.map((frame) => frame.event));
    for (const expected of ["run.status", "message.delta", "usage.updated", "run.completed"]) {
      assert(types.has(expected), `SSE stream missing event ${expected} (got ${[...types].join(",")})`);
    }
    const deltaText = sseFrames
      .filter((frame) => frame.event === "message.delta")
      .map((frame) => frame.data?.data?.delta ?? "")
      .join("");
    assert(deltaText === FINAL_TEXT, `SSE delta text mismatch: ${deltaText}`);
    const seqs = sseFrames.map((frame) => Number(frame.id));
    assert(
      seqs.every((seq, index) => index === 0 || seq > seqs[index - 1]),
      "SSE frame ids must be strictly increasing",
    );
    pass("SSE events", `${sseFrames.length} frames, deltas="${deltaText}"`);

    const { body: ticket } = await expectJson(
      `${operatorBase}/events/ticket`,
      { method: "POST", headers: authHeaders },
      201,
      "POST /events/ticket",
    );
    assert(typeof ticket.ticket === "string" && ticket.ticket.startsWith("tkt_"), "SSE ticket missing");
    const ticketFrames = await readSseUntil(
      `${operatorBase}/events?run_id=${accepted.run_id}&ticket=${encodeURIComponent(ticket.ticket)}`,
      {},
      (frames, frame) => frame.event === "run.completed",
      { label: "SSE /events (ticket, no bearer)" },
    );
    assert(ticketFrames.some((frame) => frame.event === "run.completed"), "ticket stream did not complete");
    pass("SSE ticket", "one-time ticket stream without Authorization header");

    // --------------------------------------------------------- export/import
    const { body: exported } = await expectJson(
      `${operatorBase}/conversations/${conversation.id}/export`,
      {
        method: "POST",
        headers: { ...authHeaders, "Content-Type": "application/json" },
        body: JSON.stringify({ format: "json", include_attachments: false }),
      },
      200,
      "POST /conversations/{id}/export",
    );
    assert(exported.conversation?.id === conversation.id, "export document references wrong conversation");
    assert(exported.messages?.length === 2, "export document must contain 2 messages");

    const { body: imported } = await expectJson(
      `${operatorBase}/conversations/import`,
      {
        method: "POST",
        headers: {
          ...authHeaders,
          "Content-Type": "application/json",
          "Idempotency-Key": "e2e-import-1",
        },
        body: JSON.stringify({ export: exported, title: "E2E desktop smoke (import)" }),
      },
      201,
      "POST /conversations/import",
    );
    assert(imported.conversation?.id !== conversation.id, "import must create a new conversation");
    assert(imported.imported_messages === 2, `imported_messages=${imported.imported_messages}`);
    const { body: reexported } = await expectJson(
      `${operatorBase}/conversations/${imported.conversation.id}/export`,
      {
        method: "POST",
        headers: { ...authHeaders, "Content-Type": "application/json" },
        body: JSON.stringify({ format: "json", include_attachments: false }),
      },
      200,
      "POST /conversations/{imported}/export",
    );
    const shape = (document) =>
      document.messages.map((message) => ({
        role: message.role,
        status: message.status,
        content: message.content,
      }));
    assert(
      JSON.stringify(shape(reexported)) === JSON.stringify(shape(exported)),
      "export -> import -> export roundtrip changed message shape",
    );
    pass("export/import roundtrip", `imported conv=${imported.conversation.id}, 2 messages preserved`);

    // --------------------------------------------------------------- preview
    const indexHtmlPath = join(distDir, "index.html");
    assert(
      existsSync(indexHtmlPath),
      `built UI not found at ${indexHtmlPath}: run \`pnpm build\` before the E2E smoke`,
    );
    const preview = spawnLogged(
      "vite-preview",
      "pnpm",
      [
        "--filter",
        "@myagent/desktop",
        "exec",
        "vite",
        "preview",
        "--host",
        "127.0.0.1",
        "--port",
        String(previewPort),
        "--strictPort",
      ],
      { cwd: root },
    );

    const previewIndex = await waitFor(
      async () => {
        if (preview.exitCode !== null || preview.signalCode !== null) {
          throw new Error(`preview exited early\n${preview.output.slice(-1_500)}`);
        }
        const { response, text } = await httpJson(`${previewOrigin}/`, { timeoutMs: 3_000 });
        if (response.status !== 200) return false;
        assert(text.includes("<title>mYagent</title>"), "preview index.html is missing <title>mYagent</title>");
        assert(text.includes('<div id="root"></div>'), "preview index.html is missing #root");
        return text;
      },
      { timeoutMs: 30_000, label: "vite preview index.html" },
    );
    pass("preview index.html", `${previewOrigin}/ served from built dist`);

    const assets = [...previewIndex.matchAll(/(?:src|href)="(\/assets\/[^"]+)"/g)].map((match) => match[1]);
    assert(assets.length > 0, "preview index.html references no /assets/ files");
    let assetBytes = 0;
    for (const asset of assets) {
      const { response, text } = await httpJson(`${previewOrigin}${asset}`, { timeoutMs: 10_000 });
      assert(response.status === 200, `asset ${asset} returned ${response.status}`);
      assert(text.length > 0, `asset ${asset} is empty`);
      assetBytes += text.length;
    }
    const favicon = await httpJson(`${previewOrigin}/brand/favicon.svg`, { timeoutMs: 5_000 });
    assert(favicon.response.status === 200, `favicon returned ${favicon.response.status}`);
    pass("preview assets", `${assets.length} built assets (${assetBytes} bytes) + favicon`);

    // --------------------------------------------------------------- browser
    if (process.env.E2E_DESKTOP_SKIP_BROWSER === "1") {
      skip("browser smoke", "E2E_DESKTOP_SKIP_BROWSER=1");
      return;
    }
    const chromiumPath = resolveChromium();
    if (!chromiumPath) {
      skip(
        "browser smoke",
        "no Chromium/Chrome binary found (set CHROMIUM_PATH); HTTP/SSE/preview checks still ran",
      );
      return;
    }

    const requireFromDesktop = createRequire(join(desktopDir, "package.json"));
    const { chromium } = requireFromDesktop("playwright-core");
    const browser = await chromium.launch({
      executablePath: chromiumPath,
      headless: true,
      args: ["--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage"],
    });
    try {
      const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
      const page = await context.newPage();
      const pageErrors = [];
      page.on("pageerror", (error) => pageErrors.push(error.message));
      page.on("console", (message) => {
        if (message.type() === "error") pageErrors.push(message.text());
      });

      await page.goto(`${previewOrigin}/`, { waitUntil: "networkidle", timeout: 30_000 });
      await page.waitForTimeout(250);
      const title = await page.title();
      assert(title === "mYagent", `unexpected document title: ${title}`);
      const rootChildren = await page.locator("#root > *").count();
      assert(rootChildren > 0, "#root rendered no children (app shell missing)");
      const navVisible = await page
        .locator('aside[aria-label="Navigazione principale"]')
        .count();
      assert(navVisible > 0, "main navigation landmark not rendered");
      const conversationNav = await page.getByRole("navigation", { name: "Conversazioni" }).count();
      assert(conversationNav > 0, "Conversazioni navigation landmark not rendered");
      const startHeading = await page.locator("#start-title").count();
      assert(startHeading > 0, "start view heading (#start-title) not rendered");
      assert(pageErrors.length === 0, `page errors: ${pageErrors.join(" | ")}`);
      pass("browser shell", `title="${title}", #root children=${rootChildren}, page errors=0`);

      // The real daemon must accept the preview origin (CORS allowlist): a
      // cross-origin fetch from the preview page succeeds only if the Origin is
      // allowed, so a 200 with JSON body proves the allowlist entry works.
      // (`Access-Control-Allow-Origin` is not readable from script, it is not
      // in the daemon's exposed headers list.)
      const browserHealth = await page.evaluate(async (url) => {
        const response = await fetch(url);
        return {
          status: response.status,
          body: await response.json(),
        };
      }, `${operatorBase}/health`);
      assert(browserHealth.status === 200, `browser fetch /health returned ${browserHealth.status}`);
      assert(browserHealth.body?.status === "ok", "browser /health body not ok");
      pass("browser → daemon CORS", `cross-origin fetch /health from ${previewOrigin} allowed`);

      await context.close();
    } finally {
      await browser.close();
    }
  } finally {
    for (const child of children) {
      await stopChild(child);
    }
    if (tempDir && process.env.E2E_DESKTOP_KEEP !== "1") {
      rmSync(tempDir, { recursive: true, force: true });
      log(`temp dir removed: ${tempDir}`);
    } else if (tempDir) {
      log(`temp dir kept (E2E_DESKTOP_KEEP=1): ${tempDir}`);
    }
  }
}

let watchdog = null;
try {
  watchdog = setTimeout(() => {
    log("FAIL watchdog: overall timeout exceeded");
    for (const child of children) {
      try {
        process.kill(-child.pid, "SIGKILL");
      } catch {
        /* ignore */
      }
    }
    process.exit(2);
  }, STEP_TIMEOUT_MS);
  watchdog.unref();
  await main();
} catch (error) {
  fail("e2e-desktop", error);
} finally {
  if (watchdog) clearTimeout(watchdog);
}

const failed = results.filter((result) => result.status === "fail");
const skipped = results.filter((result) => result.status === "skip");
log(
  `summary: ${results.filter((result) => result.status === "ok").length} passed, ${failed.length} failed, ${skipped.length} skipped`,
);
if (failed.length > 0) process.exitCode = 1;
