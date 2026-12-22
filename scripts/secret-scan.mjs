#!/usr/bin/env node
/**
 * Scansione leggera dei segreti nei file versionati (Q-01, supplemento locale).
 *
 * Non sostituisce gitleaks/trufflehog: copre pattern ad alta confidenza
 * (chiavi private, AWS, GitHub, Slack, Google, OpenAI/Anthropic-like) sui file
 * tracciati da git ed esclude i segreti sintetici dei test (`sk-fake-*`,
 * `sk-*segreto*`, `sk-conf-*`, `sk-e2e-*`) e i token d'esempio nella
 * documentazione. Uso: node scripts/secret-scan.mjs
 */
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";

const files = execFileSync("git", ["ls-files"], { encoding: "utf8" })
  .split("\n")
  .map((line) => line.trim())
  .filter(Boolean);

const patterns = [
  { name: "private-key", re: /-----BEGIN [A-Z ]*PRIVATE KEY-----/g },
  { name: "aws-access-key", re: /\bAKIA[0-9A-Z]{16}\b/g },
  { name: "github-token", re: /\bgh[pousr]_[A-Za-z0-9]{30,}\b/g },
  { name: "github-pat", re: /\bgithub_pat_[A-Za-z0-9_]{20,}\b/g },
  { name: "slack-token", re: /\bxox[baprs]-[A-Za-z0-9-]{10,}\b/g },
  { name: "google-api-key", re: /\bAIza[0-9A-Za-z_-]{35}\b/g },
  { name: "anthropic-key", re: /\bsk-ant-[A-Za-z0-9_-]{20,}\b/g },
  { name: "openai-like-key", re: /\bsk-[A-Za-z0-9]{20,}\b/g },
];

const synthetic = /(fake|segreto|example|test|conf-|e2e-|fake-)/i;
const isTestFile = (file) => /(^|\/)(tests?|__tests__)\/|\.(test|spec)\.[cm]?[jt]sx?$/.test(file);
const findings = [];
let scanned = 0;

for (const file of files) {
  let buffer;
  try {
    buffer = readFileSync(file);
  } catch {
    continue;
  }
  if (buffer.length > 2_000_000 || buffer.includes(0)) continue;
  const text = buffer.toString("utf8");
  scanned += 1;
  for (const { name, re } of patterns) {
    for (const match of text.matchAll(re)) {
      const value = match[0];
      if (isTestFile(file) && (name === "openai-like-key" || name === "private-key")) continue;
      if (name === "openai-like-key" && synthetic.test(value)) continue;
      findings.push(`${file}: ${name} -> ${value.slice(0, 24)}...`);
    }
  }
}

console.log(`secret-scan: ${scanned} file scansionati`);
if (findings.length) {
  for (const line of findings) console.error(line);
  process.exit(1);
}
console.log("secret-scan ok: nessun segreto ad alta confidenza trovato");
