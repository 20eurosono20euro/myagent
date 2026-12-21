#!/usr/bin/env node
/**
 * Capture a real, running UI preview into a PNG.
 *
 * Usage:
 *   pnpm --filter @myagent/desktop preview     # one terminal
 *   pnpm screenshot                            # dashboard
 *   pnpm screenshot:usage                      # Settings > Usage
 *   pnpm screenshot:conversation               # Conversation
 *   pnpm screenshot:providers                  # Provider & keys
 *   node scripts/screenshot.mjs --screen usage [output.png]
 *
 * Environment:
 *   MYAGENT_PREVIEW_URL   default http://127.0.0.1:4173/
 *   CHROMIUM_PATH         default /usr/bin/chromium-browser (Fedora)
 */
import { existsSync, mkdirSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright-core";

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, "../../..");
const args = process.argv.slice(2);

let screen = process.env.MYAGENT_SCREEN ?? "dashboard";
let explicitOutput = null;

for (let index = 0; index < args.length; index += 1) {
  const arg = args[index];
  if (arg === "--screen") {
    screen = args[index + 1] ?? "dashboard";
    index += 1;
  } else if (!arg?.startsWith("--") && !explicitOutput) {
    explicitOutput = arg;
  }
}

const isSettings = screen === "settings" || screen === "usage";
const isConversation = screen === "conversation" || screen === "conversations";
const isProviders = screen === "providers" || screen === "provider";
const hash = isSettings
  ? "#/settings/usage"
  : isConversation
    ? "#/conversations/usage-client"
    : isProviders
      ? "#/providers"
      : "";
const url =
  process.env.MYAGENT_PREVIEW_URL ??
  `http://127.0.0.1:4173/${hash}`;
const output = explicitOutput
  ? resolve(process.cwd(), explicitOutput)
  : resolve(
      root,
      isSettings
        ? "docs/screenshots/02-settings-usage-preview.png"
        : isConversation
          ? "docs/screenshots/03-conversation-preview.png"
          : isProviders
            ? "docs/screenshots/04-providers-preview.png"
            : "docs/screenshots/01-dashboard-preview.png",
    );
const viewport = isSettings
  ? { width: 1600, height: 1200 }
  : isConversation || isProviders
    ? { width: 1600, height: 1000 }
    : { width: 1600, height: 900 };
const executablePath = process.env.CHROMIUM_PATH ?? "/usr/bin/chromium-browser";

if (!existsSync(executablePath)) {
  console.error(`Chromium non trovato in ${executablePath}. Imposta CHROMIUM_PATH.`);
  process.exit(1);
}

mkdirSync(dirname(output), { recursive: true });

const browser = await chromium.launch({
  executablePath,
  headless: true,
  args: ["--no-sandbox", "--disable-gpu"],
});

try {
  const page = await browser.newPage({
    viewport,
    deviceScaleFactor: 1,
    colorScheme: "dark",
    reducedMotion: "reduce",
  });

  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });

  await page.goto(url, { waitUntil: "networkidle", timeout: 30_000 });
  await page.evaluate(() => document.fonts.ready);
  await page.waitForTimeout(250);

  if (isSettings) {
    const usageHeading = await page.getByRole("heading", { name: "Utilizzo e costi" }).count();
    if (usageHeading === 0) errors.push("La schermata Impostazioni > Usage non è visibile.");
  }
  if (isConversation) {
    const conversationHeading = await page
      .getByRole("heading", { name: "Collega Utilizzo al backend" })
      .count();
    if (conversationHeading === 0) {
      errors.push("La schermata Conversazione non è visibile.");
    }
  }
  if (isProviders) {
    const providersHeading = await page
      .getByRole("heading", { name: "Provider & chiavi" })
      .count();
    if (providersHeading === 0) {
      errors.push("La schermata Provider & chiavi non è visibile.");
    }
    // The provider cards need more room than 1000px: grow the viewport to the
    // real content height so the PNG shows the whole screen without scrolling.
    const neededHeight = await page.evaluate(() =>
      Math.ceil(document.documentElement.scrollHeight),
    );
    if (neededHeight > viewport.height) {
      await page.setViewportSize({ width: viewport.width, height: neededHeight });
      await page.waitForTimeout(150);
    }
  }

  const metrics = await page.evaluate(() => ({
    viewport: { width: window.innerWidth, height: window.innerHeight },
    document: {
      width: document.documentElement.scrollWidth,
      height: document.documentElement.scrollHeight,
    },
    title: document.title,
  }));

  await page.screenshot({ path: output, fullPage: false });
  console.log(`Screenshot: ${output}`);
  console.log(`Schermata: ${screen}`);
  console.log(`Pagina: ${metrics.title}`);
  console.log(
    `Viewport ${metrics.viewport.width}x${metrics.viewport.height}, documento ${metrics.document.width}x${metrics.document.height}`,
  );

  if (metrics.document.width > metrics.viewport.width) {
    console.warn("Attenzione: overflow orizzontale nella pagina.");
  }
  if (metrics.document.height > metrics.viewport.height) {
    console.warn("Attenzione: la pagina supera l'altezza del viewport.");
  }
  if (errors.length > 0) {
    console.error("Errori nel browser:");
    for (const error of errors) console.error(`- ${error}`);
    process.exitCode = 1;
  }
} finally {
  await browser.close();
}
