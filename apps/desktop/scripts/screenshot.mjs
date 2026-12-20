#!/usr/bin/env node
/**
 * Capture the real, running UI preview into a PNG.
 *
 * Usage:
 *   pnpm --filter @myagent/desktop preview   # one terminal
 *   pnpm screenshot                         # another terminal
 *
 * Environment:
 *   MYAGENT_PREVIEW_URL  default http://127.0.0.1:4173/
 *   CHROMIUM_PATH        default /usr/bin/chromium-browser (Fedora)
 */
import { existsSync, mkdirSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright-core";

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, "../../..");
const url = process.env.MYAGENT_PREVIEW_URL ?? "http://127.0.0.1:4173/";
const output = process.argv[2]
  ? resolve(process.cwd(), process.argv[2])
  : resolve(root, "docs/screenshots/01-dashboard-preview.png");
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
    viewport: { width: 1600, height: 900 },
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
