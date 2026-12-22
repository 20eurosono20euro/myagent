#!/usr/bin/env node
/**
 * Controllo dei link relativi nei file Markdown versionati.
 *
 * Uso: node scripts/docs-link-check.mjs [file...]   (default: tutti i .md di git)
 * Esce con codice 1 se un link relativo (file o immagine) non esiste.
 * Ignora URL http(s), mailto, ancore pure (#...), blocchi di codice e file
 * dentro node_modules/apicluster (non versionati).
 */
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";

const explicit = process.argv.slice(2);
const files = explicit.length
  ? explicit
  : execFileSync("git", ["ls-files", "--", "*.md"], { encoding: "utf8" })
      .split("\n")
      .map((line) => line.trim())
      .filter(Boolean);

const linkPattern = /!?\[[^\]]*\]\(\s*([^)\s]+)(?:\s+"[^"]*")?\s*\)/g;
const broken = [];
let checked = 0;

for (const file of files) {
  const content = readFileSync(file, "utf8");
  const withoutFences = content.replace(/```[\s\S]*?```/g, "").replace(/`[^`\n]*`/g, "");
  for (const match of withoutFences.matchAll(linkPattern)) {
    const target = match[1];
    if (!target || target.startsWith("#") || /^(https?:|mailto:|tel:|data:)/i.test(target)) {
      continue;
    }
    const clean = target.split("#")[0]?.split("?")[0] ?? "";
    if (!clean) continue;
    let decoded = clean;
    try {
      decoded = decodeURIComponent(clean);
    } catch {
      // path non percent-encoded: si usa cosi' com'e'
    }
    checked += 1;
    const targetPath = decoded.startsWith("/")
      ? resolve(process.cwd(), decoded.slice(1))
      : resolve(dirname(file), decoded);
    if (!existsSync(targetPath)) {
      broken.push(`${file}: link rotto -> ${target}`);
    }
  }
}

console.log(`docs-link-check: ${checked} link relativi controllati in ${files.length} file`);
if (broken.length) {
  for (const line of broken) console.error(line);
  process.exit(1);
}
console.log("docs-link-check ok: nessun link relativo rotto");
