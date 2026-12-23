#!/usr/bin/env node
/**
 * Fonte unica di versione del prodotto (Q-06): file `VERSION` alla radice.
 *
 * Uso:
 *   node scripts/version-sync.mjs                 # check: exit 1 se i file divergono
 *   node scripts/version-sync.mjs --write         # propaga VERSION nei file
 *   node scripts/version-sync.mjs --write 0.2.0-preview
 *
 * Mappatura (onesta e verificabile):
 *   - `VERSION` (display, desktop/npm/Android): es. "0.1.0-preview"
 *   - base numerica (Rust/Tauri, RPM Version, Cargo): "0.1.0"
 *   - Python/PEP 440 (pyproject): "0.1.0.dev0" per "-preview", altrimenti base
 * Il file VERSION e' la fonte; gli altri file devono corrispondere.
 */
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const args = process.argv.slice(2);
const write = args.includes("--write");
const explicit = args.find((arg) => /^\d+\.\d+\.\d+/.test(arg));
const versionFile = resolve(root, "VERSION");

const current = explicit ?? readFileSync(versionFile, "utf8").trim();
if (!/^\d+\.\d+\.\d+(-[0-9A-Za-z.-]+)?$/.test(current)) {
  console.error(`version-sync: versione non valida: ${current}`);
  process.exit(1);
}
const base = current.split("-")[0];
const pythonVersion = current.endsWith("-preview") ? `${base}.dev0` : current;

/** @type {Array<{path: string, pattern: RegExp, replacement: string, label: string}>} */
const targets = [
  {
    path: "package.json",
    pattern: /("version":\s*")[^"]+(")/,
    replacement: `$1${current}$2`,
    label: "npm root",
  },
  {
    path: "apps/desktop/package.json",
    pattern: /("version":\s*")[^"]+(")/,
    replacement: `$1${current}$2`,
    label: "npm desktop",
  },
  {
    path: "apps/android/app/build.gradle.kts",
    pattern: /(versionName\s*=\s*")[^"]+(")/,
    replacement: `$1${current}$2`,
    label: "Android versionName",
  },
  {
    path: "services/myagentd/pyproject.toml",
    pattern: /(^version\s*=\s*")[^"]+(")/m,
    replacement: `$1${pythonVersion}$2`,
    label: "pyproject (PEP 440)",
  },
  {
    path: "apps/desktop/src-tauri/Cargo.toml",
    pattern: /(^version\s*=\s*")[^"]+(")/m,
    replacement: `$1${base}$2`,
    label: "Cargo/Tauri",
  },
  {
    path: "apps/desktop/src-tauri/tauri.conf.json",
    pattern: /("version":\s*")[^"]+(")/,
    replacement: `$1${base}$2`,
    label: "tauri.conf.json",
  },
  {
    path: "apps/desktop/src-tauri/packaging/myagent-desktop.spec",
    pattern: /(^Version:\s*)\S+/m,
    replacement: `$1${base}`,
    label: "RPM spec Version",
  },
  {
    path: "apps/desktop/src-tauri/Cargo.lock",
    pattern: /(name = "myagent-desktop"\nversion = ")[^"]+(")/,
    replacement: `$1${base}$2`,
    label: "Cargo.lock",
  },
];

let failures = 0;
if (write) {
  writeFileSync(versionFile, `${current}\n`, "utf8");
  console.log(`version-sync: VERSION -> ${current}`);
}
for (const target of targets) {
  const full = resolve(root, target.path);
  let content;
  try {
    content = readFileSync(full, "utf8");
  } catch (error) {
    console.error(`version-sync: ${target.path} non leggibile: ${String(error)}`);
    failures += 1;
    continue;
  }
  if (!target.pattern.test(content)) {
    console.error(`version-sync: ${target.path} (${target.label}): formato non trovato`);
    failures += 1;
    continue;
  }
  const expected = content.replace(target.pattern, target.replacement);
  if (write && expected !== content) {
    writeFileSync(full, expected, "utf8");
    console.log(`version-sync: aggiornato ${target.path}`);
  } else if (!write && expected !== content) {
    // Verifica che il valore attuale corrisponda a quello atteso.
    const actual = content.match(target.pattern)?.[0] ?? "";
    const wanted = expected.match(target.pattern)?.[0] ?? "";
    console.error(`version-sync: ${target.path} (${target.label}): "${actual}" != "${wanted}"`);
    failures += 1;
  }
}
if (failures > 0) {
  console.error(`version-sync: ${failures} file non allineati a VERSION=${current}`);
  process.exit(1);
}
console.log(`version-sync ok: tutti i file allineati a VERSION=${current}`);
