#!/usr/bin/env node
/**
 * Genera `SHA256SUMS` per gli artefatti di una release mYagent (Q-06 subset).
 *
 * Uso:
 *   node scripts/release-checksums.mjs --dir <cartella> [--version <VERSION>] [--out <file>]
 *
 *   --dir      cartella con gli artefatti della release (RPM + eventuali
 *              SBOM/license report). Richiesto.
 *   --version  versione attesa (default: contenuto del file `VERSION` alla
 *              radice del repository). Serve a verificare che il nome dell'RPM
 *              corrisponda alla versione (base `X.Y.Z`, senza suffisso).
 *   --out      file di output (default: `<dir>/SHA256SUMS`).
 *
 * Comportamento (volutamente semplice e verificabile):
 *   - considera solo i file regolari di primo livello in `--dir`, ordinati per
 *     nome (ordine byte-wise, indipendente dalla locale);
 *   - ignora `SHA256SUMS`, i file `*.sha256` (prodotti da build-rpm.sh), i
 *     file nascosti e le sottocartelle;
 *   - richiede almeno un RPM `myagent-desktop-<base>-*.rpm` e rifiuta RPM con
 *     una base di versione diversa da `--version`;
 *   - include nel checksum anche eventuali SBOM/license allegati (qualsiasi
 *     altro file regolare in `--dir`);
 *   - scrive righe `<sha256>  <nome-file>` (due spazi), compatibili con
 *     `sha256sum -c SHA256SUMS` eseguito dentro `--dir`.
 *
 * Esce con codice 1 su errore (nessun RPM, versione non valida, RPM di
 * un'altra versione, directory mancante).
 */
import { createHash } from "node:crypto";
import { existsSync, readFileSync, readdirSync, statSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const args = process.argv.slice(2);

function usage() {
  console.log(
    "Uso: node scripts/release-checksums.mjs --dir <cartella> [--version <VERSION>] [--out <file>]",
  );
}

function fail(message) {
  console.error(`release-checksums: ${message}`);
  process.exit(1);
}

/** @type {{dir?: string, version?: string, out?: string}} */
const options = {};
for (let index = 0; index < args.length; index += 1) {
  const arg = args[index];
  if (arg === "--help" || arg === "-h") {
    usage();
    process.exit(0);
  }
  const flag = arg.startsWith("--") ? arg.split("=")[0] : arg;
  if (!["--dir", "--version", "--out"].includes(flag)) {
    fail(`argomento non riconosciuto: ${arg}`);
  }
  let value;
  if (arg.includes("=")) {
    value = arg.slice(arg.indexOf("=") + 1);
  } else {
    value = args[index + 1];
    index += 1;
  }
  if (!value || value.startsWith("--")) {
    fail(`valore mancante per ${flag}`);
  }
  options[flag.slice(2)] = value;
}

if (!options.dir) {
  usage();
  fail("--dir è obbligatorio");
}

const dir = resolve(options.dir);
if (!existsSync(dir) || !statSync(dir).isDirectory()) {
  fail(`directory non trovata: ${dir}`);
}

const versionFile = join(root, "VERSION");
const version = options.version ?? readFileSync(versionFile, "utf8").trim();
if (!/^\d+\.\d+\.\d+(-[0-9A-Za-z.-]+)?$/.test(version)) {
  fail(`versione non valida: ${version}`);
}
const base = version.split("-")[0];
const rpmPrefix = `myagent-desktop-${base}-`;

const ignored = new Set(["SHA256SUMS"]);
const names = readdirSync(dir, { withFileTypes: true })
  .filter((entry) => entry.isFile() && !entry.name.startsWith("."))
  .map((entry) => entry.name)
  .filter((name) => !ignored.has(name) && !name.endsWith(".sha256"))
  .sort((left, right) => (left < right ? -1 : left > right ? 1 : 0));

if (names.length === 0) {
  fail(`nessun artefatto in ${dir}`);
}

const rpms = names.filter((name) => name.endsWith(".rpm"));
if (rpms.length === 0) {
  fail(`nessun RPM in ${dir} (atteso ${rpmPrefix}*.rpm)`);
}
const unexpectedRpms = rpms.filter((name) => !name.startsWith(rpmPrefix));
if (unexpectedRpms.length > 0) {
  fail(
    `RPM non corrispondente alla versione ${version} (base ${base}): ${unexpectedRpms.join(", ")}`,
  );
}

const lines = [];
for (const name of names) {
  const digest = createHash("sha256");
  digest.update(readFileSync(join(dir, name)));
  const line = `${digest.digest("hex")}  ${name}`;
  lines.push(line);
  console.log(line);
}

const out = resolve(options.out ?? join(dir, "SHA256SUMS"));
writeFileSync(out, `${lines.join("\n")}\n`, "utf8");
console.log(
  `release-checksums ok: ${names.length} file (versione ${version}, base RPM ${base}) -> ${out}`,
);
