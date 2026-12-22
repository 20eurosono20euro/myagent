#!/usr/bin/env node
/**
 * E2E live B2: avvia un vero `myagentd serve` con directory temporanee e porte
 * loopback libere, esegue bootstrap, crea un provider `fake` + credenziale via
 * admin API, crea una conversazione, apre SSE su `/events`, invia un turno
 * `chat` (POST messages con `client_message_id` + `Idempotency-Key`), verifica
 * 202, `message.delta` che ricostruiscono il testo finale, `run.completed`, la
 * persistenza via GET `/messages`, e infine `POST /runs/{id}/cancel` (202) su un
 * run in corso conservando il parziale.
 *
 * Solo Node 22 builtin (`fetch`, `node:child_process`, ecc.): nessuna dipendenza
 * npm. Nessun segreto (token, passphrase, bootstrap secret) viene stampato.
 * Uso: `pnpm e2e:live` dalla radice oppure `node scripts/e2e-live.mjs`.
 */

import { spawn, execFile } from "node:child_process";
import { randomBytes, randomUUID } from "node:crypto";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const repoRoot = resolve(here, "../../..");
const daemonBin = join(repoRoot, "services/myagentd/.venv/bin/myagentd");
const API = "/api/v1";
const FAKE_FINAL_TEXT =
  "Risposta di esempio dall'adapter fake: streaming SSE completo e persistito.";

class E2EError extends Error {}

function assert(condition, message) {
  if (!condition) throw new E2EError(message);
}

function log(message) {
  console.log(`[e2e-live] ${message}`);
}

function freePort() {
  return new Promise((resolvePort, reject) => {
    const server = createServer();
    server.unref();
    server.on("error", reject);
    server.listen(0, "127.0.0.1", () => {
      const address = server.address();
      const port = typeof address === "object" && address !== null ? address.port : 0;
      server.close(() => {
        if (port > 0) resolvePort(port);
        else reject(new Error("porta libera non assegnata"));
      });
    });
  });
}

function delay(ms) {
  return new Promise((resolveDelay) => setTimeout(resolveDelay, ms));
}

async function waitFor(label, check, { timeoutMs = 20_000, intervalMs = 80 } = {}) {
  const deadline = Date.now() + timeoutMs;
  let lastError = null;
  for (;;) {
    try {
      const result = await check();
      if (result) return result;
    } catch (error) {
      lastError = error;
    }
    if (Date.now() >= deadline) {
      const suffix = lastError instanceof Error ? ` (ultimo errore: ${lastError.message})` : "";
      throw new E2EError(`timeout in attesa di: ${label}${suffix}`);
    }
    await delay(intervalMs);
  }
}

function authHeaders(token, extra = {}) {
  return { Authorization: `Bearer ${token}`, ...extra };
}

/**
 * Richiesta JSON: restituisce `{status, body, headers}`. Non lancia sui non-2xx:
 * il chiamante decide cosa asserire; il corpo Problem viene riassunto senza
 * segreti.
 */
async function requestJson(url, { method = "GET", token, body, headers = {} } = {}) {
  const response = await fetch(url, {
    method,
    headers: {
      Accept: "application/json",
      ...(body !== undefined ? { "Content-Type": "application/json" } : {}),
      ...(token !== undefined ? { Authorization: `Bearer ${token}` } : {}),
      ...headers,
    },
    ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
  });
  const text = await response.text();
  let parsed = null;
  if (text.length > 0) {
    try {
      parsed = JSON.parse(text);
    } catch {
      parsed = text;
    }
  }
  return { status: response.status, body: parsed, headers: response.headers };
}

function failureSummary(result) {
  const body = result.body;
  if (body !== null && typeof body === "object") {
    return `status=${result.status} code=${String(body.code ?? "?")} detail=${String(body.detail ?? body.title ?? "")}`;
  }
  return `status=${result.status} body=${String(body ?? "").slice(0, 200)}`;
}

async function expectStatus(result, expected, label) {
  if (result.status !== expected) {
    throw new E2EError(`${label}: atteso ${expected}, ricevuto ${failureSummary(result)}`);
  }
  return result;
}

// --------------------------------------------------------------------------
// Bootstrap del daemon
// --------------------------------------------------------------------------

async function startDaemon(dirs, operatorPort, adminPort, passphrase) {
  const args = [
    "serve",
    "--operator-host",
    "127.0.0.1",
    "--operator-port",
    String(operatorPort),
    "--admin-host",
    "127.0.0.1",
    "--admin-port",
    String(adminPort),
    "--data-dir",
    dirs.data,
    "--config-dir",
    dirs.config,
    "--runtime-dir",
    dirs.runtime,
    "--log-dir",
    dirs.logs,
    "--vault-mode",
    "passphrase",
    "--log-level",
    "WARNING",
  ];
  const child = spawn(daemonBin, args, {
    cwd: repoRoot,
    env: {
      ...process.env,
      MYAGENTD_VAULT_PASSPHRASE: passphrase,
      // Argon2id leggero: ambiente di test locale, nessuna chiave reale.
      MYAGENTD_VAULT_ARGON2_TIME_COST: "1",
      MYAGENTD_VAULT_ARGON2_MEMORY_KIB: "8192",
      MYAGENTD_VAULT_ARGON2_PARALLELISM: "1",
      // Adapter `fake` deterministico: abilitato solo in questo E2E locale.
      MYAGENTD_ENABLE_FAKE_PROVIDER: "true",
    },
    stdio: ["ignore", "pipe", "pipe"],
  });
  let output = "";
  child.stdout.setEncoding("utf8");
  child.stderr.setEncoding("utf8");
  child.stdout.on("data", (chunk) => {
    output = (output + String(chunk)).slice(-8000);
  });
  child.stderr.on("data", (chunk) => {
    output = (output + String(chunk)).slice(-8000);
  });
  return { child, output: () => output };
}

async function stopDaemon(daemon) {
  if (daemon === undefined || daemon === null) return;
  const { child } = daemon;
  if (child.exitCode !== null || child.signalCode !== null) return;
  child.kill("SIGTERM");
  const exited = await Promise.race([
    new Promise((resolveExit) => child.once("exit", () => resolveExit(true))),
    delay(5000).then(() => false),
  ]);
  if (!exited) {
    child.kill("SIGKILL");
    await Promise.race([
      new Promise((resolveExit) => child.once("exit", () => resolveExit(true))),
      delay(2000),
    ]);
  }
}

function execDaemon(args, env) {
  return new Promise((resolveExec, reject) => {
    execFile(daemonBin, args, { cwd: repoRoot, env, timeout: 15_000 }, (error, stdout, stderr) => {
      if (error !== null) {
        reject(new E2EError(`myagentd ${args.join(" ")} fallito: ${String(stderr).trim().slice(0, 300)}`));
        return;
      }
      resolveExec({ stdout: String(stdout), stderr: String(stderr) });
    });
  });
}

async function readBootstrapSecret(dirs, env) {
  // Preferisce il file runtime (0600, stessa directory passata al daemon); in
  // fallback usa la CLI `myagentd bootstrap-token`.
  try {
    const raw = await readFile(join(dirs.runtime, "bootstrap.json"), "utf8");
    const parsed = JSON.parse(raw);
    const secret = parsed.secret ?? parsed.bootstrap_secret ?? parsed.token;
    if (typeof secret === "string" && secret.length > 0) return secret;
  } catch {
    // fallback CLI
  }
  const result = await execDaemon(
    ["bootstrap-token", "--runtime-dir", dirs.runtime, "--data-dir", dirs.data],
    env,
  );
  const secret = result.stdout.split(/\r?\n/).map((line) => line.trim()).find((line) => line.length > 0);
  if (secret === undefined) throw new E2EError("segreto di bootstrap non trovato (file runtime e CLI)");
  return secret;
}

// --------------------------------------------------------------------------
// SSE minimale (stesso formato del contratto §7.2)
// --------------------------------------------------------------------------

function createSseCollector() {
  const events = [];
  const waiters = new Set();
  let streamError = null;
  let closed = false;

  function notify() {
    for (const waiter of [...waiters]) {
      const found = events.find(waiter.predicate);
      if (found !== undefined) {
        waiters.delete(waiter);
        clearTimeout(waiter.timer);
        waiter.resolve(found);
      }
    }
  }

  return {
    events,
    push(event) {
      events.push(event);
      notify();
    },
    fail(error) {
      streamError = error;
      closed = true;
      for (const waiter of [...waiters]) {
        waiters.delete(waiter);
        clearTimeout(waiter.timer);
        waiter.reject(error);
      }
    },
    end() {
      closed = true;
    },
    waitFor(predicate, { label = "evento SSE", timeoutMs = 20_000 } = {}) {
      if (streamError !== null) return Promise.reject(streamError);
      const existing = events.find(predicate);
      if (existing !== undefined) return Promise.resolve(existing);
      if (closed) return Promise.reject(new E2EError(`stream SSE chiuso prima di: ${label}`));
      return new Promise((resolveWait, rejectWait) => {
        const waiter = {
          predicate,
          resolve: resolveWait,
          reject: rejectWait,
          timer: undefined,
        };
        waiter.timer = setTimeout(() => {
          waiters.delete(waiter);
          rejectWait(new E2EError(`timeout in attesa di: ${label}`));
        }, timeoutMs);
        waiters.add(waiter);
      });
    },
  };
}

/** Legge un flusso `text/event-stream` e inoltra gli envelope JSON al collector. */
async function readSse(body, collector, signal) {
  if (body === null) throw new E2EError("risposta SSE senza corpo");
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let dataLines = [];
  let eventName = null;

  function dispatch() {
    if (dataLines.length === 0) {
      eventName = null;
      return;
    }
    const data = dataLines.join("\n");
    const name = eventName;
    dataLines = [];
    eventName = null;
    try {
      const parsed = JSON.parse(data);
      if (parsed !== null && typeof parsed === "object") {
        collector.push({ ...parsed, __sseEvent: name });
      }
    } catch {
      // frame non JSON: ignorato, come fa il client reale
    }
  }

  function processLine(line) {
    if (line === "") {
      dispatch();
      return;
    }
    if (line.startsWith(":")) return; // heartbeat/commento
    const colon = line.indexOf(":");
    const field = colon === -1 ? line : line.slice(0, colon);
    let value = colon === -1 ? "" : line.slice(colon + 1);
    if (value.startsWith(" ")) value = value.slice(1);
    if (field === "data") dataLines.push(value);
    else if (field === "event") eventName = value;
  }

  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      for (;;) {
        const index = buffer.indexOf("\n");
        if (index === -1) break;
        const line = buffer.slice(0, index).replace(/\r$/, "");
        buffer = buffer.slice(index + 1);
        processLine(line);
      }
    }
    collector.end();
  } catch (error) {
    if (signal !== undefined && signal.aborted) {
      collector.end();
      return;
    }
    collector.fail(error instanceof Error ? error : new Error(String(error)));
  } finally {
    try {
      await reader.cancel();
    } catch {
      // già chiuso
    }
  }
}

async function openEventStream(url, token, collector) {
  const controller = new AbortController();
  const response = await fetch(url, {
    method: "GET",
    headers: { Accept: "text/event-stream", Authorization: `Bearer ${token}` },
    signal: controller.signal,
  });
  if (response.status !== 200) {
    const text = await response.text();
    throw new E2EError(`apertura SSE fallita: status=${response.status} ${text.slice(0, 200)}`);
  }
  const done = readSse(response.body, collector, controller.signal);
  return { controller, done };
}

// --------------------------------------------------------------------------
// Flusso E2E
// --------------------------------------------------------------------------

function isTerminalEvent(event) {
  return (
    event.type === "run.completed" ||
    event.type === "run.error" ||
    (event.type === "run.status" &&
      ["completed", "failed", "cancelled", "budget_exhausted"].includes(event.data?.status))
  );
}

function textFromMessage(message) {
  const content = message?.content;
  if (typeof content === "string") return content;
  if (!Array.isArray(content)) return "";
  return content
    .filter((block) => block !== null && typeof block === "object" && block.type === "text")
    .map((block) => block.text)
    .join("");
}

async function main() {
  log(`repo: ${repoRoot}`);
  const dirs = {
    data: await mkdtemp(join(tmpdir(), "myagent-live-e2e-data-")),
    config: await mkdtemp(join(tmpdir(), "myagent-live-e2e-config-")),
    runtime: await mkdtemp(join(tmpdir(), "myagent-live-e2e-runtime-")),
    logs: await mkdtemp(join(tmpdir(), "myagent-live-e2e-logs-")),
  };
  const passphrase = `e2e-${randomBytes(18).toString("hex")}`;
  const [operatorPort, adminPort] = await Promise.all([freePort(), freePort()]);
  if (operatorPort === adminPort) throw new E2EError("porte operatore/admin coincidenti");
  const operatorBase = `http://127.0.0.1:${operatorPort}${API}`;
  const adminBase = `http://127.0.0.1:${adminPort}${API}`;

  let daemon = null;
  let stream = null;
  let exitCode = 0;
  try {
    log(`avvio myagentd serve (operator :${operatorPort}, admin :${adminPort})`);
    daemon = await startDaemon(dirs, operatorPort, adminPort, passphrase);

    await waitFor(
      "GET /health",
      async () => {
        if (daemon.child.exitCode !== null) {
          throw new E2EError(`myagentd terminato prima dell'health check (exit ${daemon.child.exitCode}): ${daemon.output().slice(-600)}`);
        }
        try {
          const response = await fetch(`${operatorBase}/health`);
          return response.status === 200;
        } catch {
          return false;
        }
      },
      { timeoutMs: 30_000, intervalMs: 150 },
    );
    log("daemon pronto: /health 200");

    // ---- bootstrap admin locale -----------------------------------------
    const bootstrapSecret = await readBootstrapSecret(dirs, {
      ...process.env,
      MYAGENTD_VAULT_PASSPHRASE: passphrase,
    });
    const bootstrap = await requestJson(`${adminBase}/auth/bootstrap`, {
      method: "POST",
      headers: { "Idempotency-Key": randomUUID() },
      body: {
        bootstrap_secret: bootstrapSecret,
        device: { name: "e2e-live", platform: "linux", app_version: "0.1.0" },
      },
    });
    await expectStatus(bootstrap, 200, "POST /auth/bootstrap");
    const token = bootstrap.body?.access_token;
    assert(typeof token === "string" && token.length > 0, "bootstrap senza access_token");
    assert(typeof bootstrap.body?.refresh_token === "string", "bootstrap senza refresh_token");
    log("bootstrap admin/operator completato (token in memoria, non stampati)");

    // ---- provider fake + credenziale via admin API ----------------------
    const provider = await requestJson(`${adminBase}/providers`, {
      method: "POST",
      token,
      headers: { "Idempotency-Key": randomUUID() },
      body: {
        name: "E2E live fake",
        kind: "fake",
        default_model: "fake-chat",
        adapter_options: {
          final_text: FAKE_FINAL_TEXT,
          stream_chunk_size: 3,
          stream_delay_seconds: 0.06,
        },
      },
    });
    await expectStatus(provider, 201, "POST /providers");
    const providerId = provider.body?.id;
    assert(typeof providerId === "string" && providerId.length > 0, "provider senza id");
    const credential = await requestJson(
      `${adminBase}/providers/${encodeURIComponent(providerId)}/credentials`,
      {
        method: "POST",
        token,
        headers: { "Idempotency-Key": randomUUID() },
        body: { label: "chiave e2e", secret: `sk-fake-e2e-${randomBytes(8).toString("hex")}` },
      },
    );
    await expectStatus(credential, 201, "POST /providers/{id}/credentials");
    log(`provider fake creato: ${providerId} + credenziale mascherata`);

    // ---- conversazione + stream SSE -------------------------------------
    const conversation = await requestJson(`${operatorBase}/conversations`, {
      method: "POST",
      token,
      headers: { "Idempotency-Key": randomUUID() },
      body: { title: "E2E live" },
    });
    await expectStatus(conversation, 201, "POST /conversations");
    const conversationId = conversation.body?.id;
    assert(typeof conversationId === "string" && conversationId.length > 0, "conversazione senza id");
    log(`conversazione creata: ${conversationId}`);

    const collector = createSseCollector();
    stream = await openEventStream(
      `${operatorBase}/events?conversation_id=${encodeURIComponent(conversationId)}`,
      token,
      collector,
    );
    log("SSE aperto su /events?conversation_id=…");

    // ---- turno chat 1: streaming completo -------------------------------
    const clientMessageId = randomUUID();
    const idempotencyKey = randomUUID();
    const accepted = await requestJson(
      `${operatorBase}/conversations/${encodeURIComponent(conversationId)}/messages`,
      {
        method: "POST",
        token,
        headers: { "Idempotency-Key": idempotencyKey },
        body: { client_message_id: clientMessageId, content: "Ciao, rispondi in streaming.", mode: "chat" },
      },
    );
    await expectStatus(accepted, 202, "POST /conversations/{id}/messages");
    assert(typeof accepted.body?.run_id === "string", "202 senza run_id");
    assert(typeof accepted.body?.user_message_id === "string", "202 senza user_message_id");
    assert(typeof accepted.body?.assistant_message_id === "string", "202 senza assistant_message_id");
    const runId = accepted.body.run_id;
    const assistantMessageId = accepted.body.assistant_message_id;
    assert(accepted.body.user_message_id !== assistantMessageId, "user/assistant message id coincidenti");
    log(`turno accettato 202: run=${runId}`);

    const completed = await collector.waitFor(
      (event) => event.run_id === runId && isTerminalEvent(event),
      { label: `run ${runId} terminale`, timeoutMs: 30_000 },
    );
    assert(
      completed.type === "run.completed" ||
        (completed.type === "run.status" && completed.data?.status === "completed"),
      `run non completato: ${completed.type} ${JSON.stringify(completed.data ?? {}).slice(0, 200)}`,
    );

    const deltas = collector.events
      .filter(
        (event) =>
          event.type === "message.delta" &&
          event.run_id === runId &&
          event.data?.message_id === assistantMessageId &&
          event.data?.kind === "text",
      )
      .map((event) => String(event.data?.delta ?? ""));
    assert(deltas.length >= 2, `attesi più message.delta, ricevuti ${deltas.length}`);
    const streamedText = deltas.join("");
    assert(
      streamedText === FAKE_FINAL_TEXT,
      `testo ricostruito dai delta diverso dal final_text: ${JSON.stringify(streamedText).slice(0, 200)}`,
    );
    assert(
      collector.events.some((event) => event.type === "run.status" && event.run_id === runId && event.data?.status === "completed"),
      "nessun evento run.status completed",
    );
    log(`streaming verificato: ${deltas.length} message.delta → testo finale ricostruito (${streamedText.length} caratteri)`);

    // ---- persistenza via GET /messages ----------------------------------
    const persisted = await waitFor(
      "messaggio assistente persistito complete",
      async () => {
        const page = await requestJson(
          `${operatorBase}/conversations/${encodeURIComponent(conversationId)}/messages`,
          { token },
        );
        if (page.status !== 200) return false;
        const items = Array.isArray(page.body?.items) ? page.body.items : [];
        const assistant = items.find((message) => message.id === assistantMessageId);
        if (assistant?.status !== "complete") return false;
        return { items, assistant };
      },
      { timeoutMs: 15_000 },
    );
    assert(textFromMessage(persisted.assistant) === FAKE_FINAL_TEXT, "testo persistito diverso dal testo streamato");
    const userMessage = persisted.items.find((message) => message.id === accepted.body.user_message_id);
    assert(userMessage?.role === "user", "messaggio utente non persistito");
    assert(textFromMessage(userMessage) === "Ciao, rispondi in streaming.", "contenuto utente persistito errato");
    assert(userMessage.client_message_id === clientMessageId, "client_message_id non eco del valore inviato");
    const history = await requestJson(`${operatorBase}/conversations/${encodeURIComponent(conversationId)}`, { token });
    await expectStatus(history, 200, "GET /conversations/{id}");
    assert(history.body.active_run_id === null || history.body.active_run_id === undefined, "active_run_id non azzerato dopo il completamento");
    log("persistenza verificata: GET /messages restituisce utente + assistente con testo finale");

    // ---- turno chat 2: cancel su run in corso ---------------------------
    const second = await requestJson(
      `${operatorBase}/conversations/${encodeURIComponent(conversationId)}/messages`,
      {
        method: "POST",
        token,
        headers: { "Idempotency-Key": randomUUID() },
        body: { client_message_id: randomUUID(), content: "Secondo turno da annullare.", mode: "chat" },
      },
    );
    await expectStatus(second, 202, "POST /conversations/{id}/messages (2)");
    const secondRunId = second.body.run_id;
    const secondAssistantId = second.body.assistant_message_id;
    const secondDelta = await collector.waitFor(
      (event) =>
        event.type === "message.delta" &&
        event.run_id === secondRunId &&
        event.data?.message_id === secondAssistantId,
      { label: "primo delta del secondo turno", timeoutMs: 15_000 },
    );
    assert(typeof secondDelta.data?.delta === "string", "delta senza testo");
    // Attende qualche delta in più: il parziale deve essere non vuoto e più
    // corto del finale, così il cancel conserva davvero del testo.
    await waitFor(
      "più delta prima del cancel",
      () =>
        collector.events.filter(
          (event) => event.type === "message.delta" && event.run_id === secondRunId && event.data?.message_id === secondAssistantId,
        ).length >= 4,
      { timeoutMs: 10_000, intervalMs: 30 },
    );
    const cancel = await requestJson(`${operatorBase}/runs/${encodeURIComponent(secondRunId)}/cancel`, {
      method: "POST",
      token,
      headers: { "Idempotency-Key": randomUUID() },
      body: { reason: "e2e stop" },
    });
    await expectStatus(cancel, 202, "POST /runs/{id}/cancel");
    log(`cancel accettato 202 per run=${secondRunId}`);

    await collector.waitFor(
      (event) =>
        event.run_id === secondRunId &&
        ((event.type === "run.status" && event.data?.status === "cancelled") ||
          (event.type === "run.completed" && event.data?.status === "cancelled")),
      { label: "run annullato terminale", timeoutMs: 15_000 },
    );
    const cancelled = await waitFor(
      "messaggio assistente annullato persistito",
      async () => {
        const page = await requestJson(
          `${operatorBase}/conversations/${encodeURIComponent(conversationId)}/messages`,
          { token },
        );
        if (page.status !== 200) return false;
        const items = Array.isArray(page.body?.items) ? page.body.items : [];
        const assistant = items.find((message) => message.id === secondAssistantId);
        if (assistant?.status !== "cancelled") return false;
        return { assistant };
      },
      { timeoutMs: 15_000 },
    );
    const partialText = textFromMessage(cancelled.assistant);
    assert(partialText.length > 0, "testo parziale perso dopo il cancel");
    assert(FAKE_FINAL_TEXT.startsWith(partialText), "il testo parziale non è un prefisso del finale");
    assert(partialText.length < FAKE_FINAL_TEXT.length, "il cancel è arrivato a stream già completato");
    const runAfterCancel = await requestJson(`${operatorBase}/runs/${encodeURIComponent(secondRunId)}`, { token });
    await expectStatus(runAfterCancel, 200, "GET /runs/{id}");
    assert(runAfterCancel.body?.status === "cancelled", `run non cancelled: ${String(runAfterCancel.body?.status)}`);
    log(`cancel verificato: run cancelled, parziale persistito (${partialText.length}/${FAKE_FINAL_TEXT.length} caratteri)`);

    log("PASS: flusso live completo (202 + delta + completed + persistenza + cancel 202)");
  } catch (error) {
    exitCode = 1;
    const message = error instanceof Error ? error.message : String(error);
    console.error(`[e2e-live] FAIL: ${message}`);
    if (daemon !== null) {
      const tail = daemon.output().trim();
      if (tail.length > 0) {
        console.error(`[e2e-live] log myagentd (coda, senza segreti attesi):\n${tail.slice(-1500)}`);
      }
    }
  } finally {
    if (stream !== null) {
      stream.controller.abort();
      await stream.done;
    }
    await stopDaemon(daemon);
    await Promise.all(
      Object.values(dirs).map((dir) =>
        rm(dir, { recursive: true, force: true }).catch(() => undefined),
      ),
    );
  }
  if (exitCode !== 0) process.exit(exitCode);
}

await main();
