#!/usr/bin/env node
// license-check.mjs — gate licenze dipendenze secondo ADR-0011.
//
// Uso:
//   node scripts/license-check.mjs \
//     --python reports/pip-licenses.json \
//     --node reports/node-licenses.json \
//     --rust reports/rust-metadata.json \
//     --report reports/license-report.json
//
// Input (tutti opzionali, ma almeno uno):
//   --python  output di `pip-licenses --format=json --from all` (vedi
//             scripts/license-python.sh); e' accettato anche il formato
//             ridotto con campo "License" (pip-licenses --format=json);
//   --node    output di `pnpm -r licenses list --json` (oggetto
//             licenza -> [{name, versions, ...}]);
//   --rust    output di `cargo metadata --format-version 1 --locked`;
//   --report  file JSON di report (opzionale; in CI e' un artifact).
//
// Policy (ADR-0011, docs/adr/0011-license.md):
//   PASS  licenze permissive ammesse:
//         MIT, MIT-0, BSD-2-Clause, BSD-3-Clause, Apache-2.0, ISC, 0BSD,
//         Unlicense, CC0-1.0, PSF-2.0, Python-2.0
//         + eccezioni permissive riviste esplicitamente (ALLOWED_EXTRA sotto).
//   WARN  copyleft debole che richiede review/approvazione ma non blocca:
//         MPL-*, LGPL-*, EPL-*.
//   FAIL  copyleft forte/network o licenze non riconosciute:
//         GPL-*, AGPL-*, SSPL-*, qualunque licenza non in allowlist (fail
//         chiuso: una licenza sconosciuta va rivista, non ignorata).
//
// Semantica delle espressioni SPDX:
//   - AND: tutte le alternative devono essere ammesse (si prende il livello
//     peggiore: FAIL > WARN > PASS);
//   - OR: basta una alternativa ammessa (si prende il livello migliore: una
//     dipendenza "MIT OR GPL-3.0" e' utilizzabile scegliendo MIT);
//   - WITH: l'eccezione (es. LLVM-exception) non cambia il livello della
//     licenza base; viene riportata nel report;
//   - "/" (sintassi Cargo legacy, es. "MIT/Apache-2.0") equivale a OR.
//
// Exit code: 0 se non ci sono FAIL (i WARN sono stampati e riportati), 1 se
// c'e' almeno un FAIL, 2 per errori di uso/input.

import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname } from 'node:path';

// --- Policy ---------------------------------------------------------------

const ALLOWED = new Set([
  'MIT',
  'MIT-0',
  'BSD-2-Clause',
  'BSD-3-Clause',
  'Apache-2.0',
  'ISC',
  '0BSD',
  'Unlicense',
  'CC0-1.0',
  'PSF-2.0',
  'Python-2.0',
]);

// Licenze permissive non elencate nella policy base ma presenti in dipendenze
// correnti e riviste in questa PR (vedi report): restano ammesse e vengono
// conteggiate a parte in `extraAllows` perche' siano visibili in review.
const ALLOWED_EXTRA = new Map([
  ['Zlib', 'licenza permissiva OSI (crate transitivi Cargo)'],
  ['Unicode-3.0', 'licenza Unicode permissiva stile MIT (crate ICU/unicode via Cargo)'],
  ['BlueOak-1.0.0', 'licenza permissiva OSI (lru-cache via pnpm)'],
  ['OFL-1.1', 'SIL Open Font License, permissiva per font incorporati (@fontsource)'],
]);

const WARN = new Map([
  ['MPL-2.0', 'copyleft debole (file-level): review/approvazione richiesta da ADR-0011'],
  ['MPL-1.1', 'copyleft debole: review/approvazione richiesta da ADR-0011'],
  ['LGPL-2.0-only', 'copyleft debole: review/approvazione richiesta da ADR-0011'],
  ['LGPL-2.1-only', 'copyleft debole: review/approvazione richiesta da ADR-0011'],
  ['LGPL-2.1-or-later', 'copyleft debole: review/approvazione richiesta da ADR-0011'],
  ['LGPL-3.0-only', 'copyleft debole: review/approvazione richiesta da ADR-0011'],
  ['LGPL-3.0-or-later', 'copyleft debole: review/approvazione richiesta da ADR-0011'],
  ['EPL-1.0', 'copyleft debole: review/approvazione richiesta da ADR-0011'],
  ['EPL-2.0', 'copyleft debole: review/approvazione richiesta da ADR-0011'],
]);

const DENIED = new Set([
  'GPL-2.0-only',
  'GPL-2.0-or-later',
  'GPL-3.0-only',
  'GPL-3.0-or-later',
  'AGPL-3.0-only',
  'AGPL-3.0-or-later',
  'SSPL-1.0',
]);

// Alias SPDX/legacy per ID atomici.
const ALIASES = new Map([
  ['GPL-2.0', 'GPL-2.0-only'],
  ['GPL-3.0', 'GPL-3.0-only'],
  ['LGPL-2.0', 'LGPL-2.0-only'],
  ['LGPL-2.1', 'LGPL-2.1-only'],
  ['LGPL-3.0', 'LGPL-3.0-only'],
  ['AGPL-3.0', 'AGPL-3.0-only'],
  ['PSF', 'PSF-2.0'],
  ['PSFL', 'PSF-2.0'],
]);

// Etichette legacy dei classifier/metadati Python (pip-licenses) -> ID SPDX.
const LEGACY = new Map([
  ['mit', 'MIT'],
  ['mit license', 'MIT'],
  ['mit license (mit)', 'MIT'],
  ['apache software license', 'Apache-2.0'],
  ['apache 2.0', 'Apache-2.0'],
  ['apache license', 'Apache-2.0'],
  ['apache license 2.0', 'Apache-2.0'],
  ['bsd license', 'BSD-3-Clause'],
  ['bsd', 'BSD-3-Clause'],
  ['bsd 2-clause license', 'BSD-2-Clause'],
  ['bsd 3-clause license', 'BSD-3-Clause'],
  ['isc license (iscl)', 'ISC'],
  ['isc', 'ISC'],
  ['mozilla public license 2.0 (mpl 2.0)', 'MPL-2.0'],
  ['mozilla public license 2.0', 'MPL-2.0'],
  ['python software foundation license', 'PSF-2.0'],
  ['the unlicense (unlicense)', 'Unlicense'],
  ['unlicense', 'Unlicense'],
  ['gnu general public license v2 (gplv2)', 'GPL-2.0-only'],
  ['gnu general public license v3 (gplv3)', 'GPL-3.0-only'],
  ['gnu lesser general public license v2 (lgplv2)', 'LGPL-2.0-only'],
  ['gnu lesser general public license v2.1 (lgplv2.1)', 'LGPL-2.1-only'],
  ['gnu lesser general public license v3 (lgplv3)', 'LGPL-3.0-only'],
  ['gnu affero general public license v3 (agplv3)', 'AGPL-3.0-only'],
  ['gnu affero general public license v3', 'AGPL-3.0-only'],
  ['server side public license', 'SSPL-1.0'],
  ['server side public license (sspl)', 'SSPL-1.0'],
]);

function legacyId(value) {
  return LEGACY.get(value.trim().replace(/\s+/g, ' ').toLowerCase()) ?? null;
}

// Riconosce il testo completo di una licenza incollato nei metadati (capita in
// alcuni pacchetti Python: es. pip_api ha l'intero testo Apache nel campo
// License-Metadata).
function detectLicenseText(text) {
  if (/apache license/i.test(text) && /version 2\.0/i.test(text)) return 'Apache-2.0';
  if (/gnu affero general public license/i.test(text)) return 'AGPL-3.0-only';
  if (/gnu lesser general public license/i.test(text)) return 'LGPL-2.1-only';
  if (/gnu general public license/i.test(text)) return 'GPL-3.0-only';
  if (/mozilla public license/i.test(text)) return 'MPL-2.0';
  if (/mit license/i.test(text)) return 'MIT';
  if (/redistribution and use in source and binary forms/i.test(text)) return 'BSD-3-Clause';
  return null;
}

/**
 * Normalizza etichette legacy Python e stringhe composite ("MIT; MIT License"
 * prodotte da pip-licenses in modalita' mista). Le espressioni SPDX passano
 * invariate; le stringhe non riconosciute restano tali e falliranno il check.
 */
function mapLegacy(raw) {
  const value = String(raw ?? '').trim();
  if (!value) return value;
  if (value.includes('\n') || value.length > 160) {
    return detectLicenseText(value) ?? value.replace(/\s+/g, ' ');
  }
  const compact = value.replace(/\s+/g, ' ');
  const exact = legacyId(compact);
  if (exact) return exact;
  if (compact.includes(';')) {
    const parts = compact
      .split(';')
      .map((part) => part.trim())
      .filter(Boolean);
    const ids = parts.map((part) => legacyId(part));
    if (parts.length > 0 && ids.every(Boolean)) {
      const unique = [...new Set(ids)];
      // pip-licenses concatena piu' fonti per lo stesso pacchetto: se
      // concordano e' un solo ID, altrimenti si richiede che valgano tutte.
      return unique.length === 1 ? unique[0] : unique.join(' AND ');
    }
  }
  return compact;
}

function classifyId(rawId) {
  const id = ALIASES.get(rawId) ?? rawId;
  if (ALLOWED.has(id)) return { level: 0, id, reason: 'permissive (policy base)' };
  if (ALLOWED_EXTRA.has(id)) {
    return { level: 0, id, reason: ALLOWED_EXTRA.get(id), extra: true };
  }
  if (WARN.has(id)) return { level: 1, id, reason: WARN.get(id) };
  if (DENIED.has(id) || /^(A?GPL-|SSPL-)/i.test(id)) {
    return { level: 2, id, reason: 'copyleft forte/network vietato dalla policy (serve approvazione esplicita ADR-0011)' };
  }
  if (/^(MPL-|LGPL-|EPL-)/i.test(id)) {
    return { level: 1, id, reason: 'copyleft debole: review/approvazione richiesta da ADR-0011' };
  }
  return { level: 2, id, reason: 'licenza non riconosciuta/non riesaminata (fail chiuso)' };
}

const TOKEN_RE = /\(|\)|[^\s()]+/g;

/**
 * Valuta un'espressione SPDX (AND/OR/WITH, parentesi, legacy "/" = OR).
 * Ritorna { level, atoms, reason } dove level 0=PASS, 1=WARN, 2=FAIL.
 */
function evaluateExpression(expression) {
  const normalized = expression.replace(/\s*\/\s*/g, ' OR ').replace(/\s+/g, ' ').trim();
  const tokens = normalized.match(TOKEN_RE) ?? [];
  let pos = 0;

  const isOperator = (token) => token === 'AND' || token === 'OR' || token === 'WITH';

  function combineAnd(left, right) {
    return {
      level: Math.max(left.level, right.level),
      atoms: [...left.atoms, ...right.atoms],
      reason: left.level >= right.level ? left.reason : right.reason,
    };
  }
  function combineOr(left, right) {
    // Si sceglie l'alternativa piu' permissiva: e' quella che si applica.
    if (left.level <= right.level) return left;
    return right;
  }
  function parseOr() {
    let left = parseAnd();
    while (tokens[pos] === 'OR') {
      pos += 1;
      left = combineOr(left, parseAnd());
    }
    return left;
  }
  function parseAnd() {
    let left = parsePrimary();
    while (tokens[pos] === 'AND') {
      pos += 1;
      left = combineAnd(left, parsePrimary());
    }
    return left;
  }
  function parsePrimary() {
    const token = tokens[pos];
    if (token === '(') {
      pos += 1;
      const inner = parseOr();
      if (tokens[pos] !== ')') throw new Error('parentesi non bilanciate');
      pos += 1;
      return inner;
    }
    if (!token || token === ')' || isOperator(token)) {
      throw new Error(`token inatteso: ${String(token)}`);
    }
    pos += 1;
    const classified = classifyId(token);
    let result = {
      level: classified.level,
      atoms: [{ id: classified.id, level: classified.level, reason: classified.reason, extra: Boolean(classified.extra) }],
      reason: classified.reason,
    };
    if (tokens[pos] === 'WITH') {
      pos += 1;
      const exception = tokens[pos];
      if (!exception || exception === ')' || isOperator(exception)) {
        throw new Error('WITH senza identificatore di eccezione');
      }
      pos += 1;
      result = {
        ...result,
        atoms: result.atoms.map((atom) => ({ ...atom, exception })),
        exception,
      };
    }
    return result;
  }

  try {
    const result = parseOr();
    if (pos !== tokens.length) throw new Error(`token inatteso: ${String(tokens[pos])}`);
    return result;
  } catch (err) {
    return {
      level: 2,
      atoms: [],
      reason: `espressione licenza non valida: ${err instanceof Error ? err.message : String(err)}`,
    };
  }
}

function evaluateLicense(rawLicense) {
  const raw = String(rawLicense ?? '').trim();
  if (!raw) {
    return { level: 2, license: 'UNKNOWN', atoms: [], reason: 'licenza mancante nei metadati' };
  }
  const mapped = mapLegacy(raw);
  const result = evaluateExpression(mapped);
  return { ...result, license: mapped, rawLicense: raw };
}

// --- Caricamento input ----------------------------------------------------

function readJson(path, label) {
  try {
    return JSON.parse(readFileSync(path, 'utf8'));
  } catch (err) {
    throw new Error(`${label}: impossibile leggere JSON da ${path}: ${err instanceof Error ? err.message : String(err)}`);
  }
}

function dedupeKey(ecosystem, name, version) {
  return `${ecosystem}::${name}@${version}`;
}

function addUnique(list, seen, ecosystem, name, version, rawLicense) {
  if (!name) return;
  const key = dedupeKey(ecosystem, name, version);
  if (seen.has(key)) return;
  seen.add(key);
  list.push({ ecosystem, name, version: version || '?', rawLicense: rawLicense ?? '' });
}

function nonEmptyField(value) {
  if (typeof value !== 'string') return null;
  const trimmed = value.trim();
  if (!trimmed || /^(unknown|none|n\/a)$/i.test(trimmed)) return null;
  return trimmed;
}

// pip-licenses --from all espone i campi separati; si sceglie il dato piu'
// preciso: License-Expression, poi License-Metadata, poi License-Classifier.
// Il formato ridotto con solo "License" resta supportato.
function pythonLicense(record) {
  const candidates = [
    nonEmptyField(record['License-Expression']),
    nonEmptyField(record['License-Metadata']),
    nonEmptyField(record['License-Classifier']),
    nonEmptyField(record.License),
    nonEmptyField(record.license),
  ].filter(Boolean);
  if (candidates.length === 0) return '';
  return mapLegacy(candidates[0]);
}

export function loadPython(data) {
  if (!Array.isArray(data)) throw new Error('input Python: atteso un array JSON (pip-licenses --format=json)');
  const out = [];
  const seen = new Set();
  for (const record of data) {
    if (!record || typeof record !== 'object') continue;
    const name = record.Name ?? record.name;
    const version = record.Version ?? record.version;
    addUnique(out, seen, 'python', name, String(version ?? ''), pythonLicense(record));
  }
  return out;
}

export function loadNode(data) {
  if (!data || typeof data !== 'object' || Array.isArray(data)) {
    throw new Error('input Node: atteso un oggetto licenza -> pacchetti (pnpm licenses list --json)');
  }
  const out = [];
  const seen = new Set();
  for (const [licenseKey, packages] of Object.entries(data)) {
    if (!Array.isArray(packages)) continue;
    for (const pkg of packages) {
      if (!pkg || typeof pkg.name !== 'string') continue;
      const versions =
        Array.isArray(pkg.versions) && pkg.versions.length > 0
          ? pkg.versions
          : [typeof pkg.version === 'string' ? pkg.version : ''];
      for (const version of versions) {
        addUnique(out, seen, 'node', pkg.name, String(version ?? ''), pkg.license ?? licenseKey);
      }
    }
  }
  return out;
}

export function loadRust(data) {
  if (!data || !Array.isArray(data.packages)) {
    throw new Error('input Rust: atteso output di cargo metadata --format-version 1 (campo packages)');
  }
  const out = [];
  const seen = new Set();
  for (const pkg of data.packages) {
    if (!pkg || typeof pkg.name !== 'string') continue;
    const license = pkg.license ?? (pkg.license_file ? `LicenseRef-file:${pkg.license_file}` : '');
    addUnique(out, seen, 'rust', pkg.name, String(pkg.version ?? ''), license);
  }
  return out;
}

// --- Report ---------------------------------------------------------------

function buildReport(byEcosystem, loadedPaths) {
  const perEcosystem = {};
  const licenses = {};
  const extraAllows = {};
  const warnings = [];
  const failures = [];
  let total = 0;
  let warned = 0;
  let failed = 0;

  for (const [ecosystem, items] of Object.entries(byEcosystem)) {
    const counts = {};
    const extras = {};
    let ecoWarn = 0;
    let ecoFail = 0;
    for (const item of items) {
      const result = evaluateLicense(item.rawLicense);
      counts[result.license] = (counts[result.license] ?? 0) + 1;
      for (const atom of result.atoms) {
        if (atom.extra) extras[atom.id] = (extras[atom.id] ?? 0) + 1;
      }
      if (result.level === 2) {
        ecoFail += 1;
        failures.push({
          ecosystem,
          name: item.name,
          version: item.version,
          license: result.license,
          reason: result.reason,
          details: result.atoms.filter((atom) => atom.level === 2),
        });
      } else if (result.level === 1) {
        ecoWarn += 1;
        warnings.push({
          ecosystem,
          name: item.name,
          version: item.version,
          license: result.license,
          reason: result.reason,
          details: result.atoms.filter((atom) => atom.level === 1),
        });
      }
    }
    const ecoTotal = items.length;
    perEcosystem[ecosystem] = {
      total: ecoTotal,
      allowed: ecoTotal - ecoWarn - ecoFail,
      warned: ecoWarn,
      failed: ecoFail,
    };
    if (Object.keys(counts).length > 0) licenses[ecosystem] = counts;
    if (Object.keys(extras).length > 0) extraAllows[ecosystem] = extras;
    total += ecoTotal;
    warned += ecoWarn;
    failed += ecoFail;
  }

  return {
    policy: 'ADR-0011',
    generatedAt: new Date().toISOString(),
    generatedBy: 'scripts/license-check.mjs',
    inputs: loadedPaths,
    allowlist: {
      base: [...ALLOWED],
      reviewedExtra: Object.fromEntries(ALLOWED_EXTRA),
      warn: [...WARN.keys()],
      deny: [...DENIED],
    },
    summary: {
      total,
      allowed: total - warned - failed,
      warned,
      failed,
      byEcosystem: perEcosystem,
    },
    warnings,
    failures,
    licenseCounts: licenses,
    extraAllows,
  };
}

function parseArgs(argv) {
  const opts = {};
  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    if (arg === '--help' || arg === '-h') {
      opts.help = true;
      continue;
    }
    if (!arg.startsWith('--')) {
      throw new Error(`argomento non riconosciuto: ${arg}`);
    }
    const key = arg.slice(2);
    const value = argv[i + 1];
    if (!['python', 'node', 'rust', 'report'].includes(key)) {
      throw new Error(`opzione non riconosciuta: ${arg}`);
    }
    if (!value || value.startsWith('--')) {
      throw new Error(`opzione ${arg} senza valore`);
    }
    opts[key] = value;
    i += 1;
  }
  return opts;
}

function usage() {
  console.log(`Uso: node scripts/license-check.mjs [--python <file>] [--node <file>] [--rust <file>] [--report <file>]

Applica la policy licenze ADR-0011 a Python (pip-licenses JSON), Node
(pnpm licenses JSON) e Rust (cargo metadata JSON). Almeno un input e' richiesto.
Exit 0 = nessuna violazione (i WARN sono ammessi), 1 = violazioni, 2 = errore.`);
}

function main() {
  let opts;
  try {
    opts = parseArgs(process.argv.slice(2));
  } catch (err) {
    console.error(`license-check: ${err instanceof Error ? err.message : String(err)}`);
    usage();
    process.exit(2);
  }
  if (opts.help) {
    usage();
    return;
  }
  const inputs = ['python', 'node', 'rust'].filter((key) => opts[key]);
  if (inputs.length === 0) {
    console.error('license-check: specificare almeno un input tra --python, --node, --rust');
    usage();
    process.exit(2);
  }

  const byEcosystem = {};
  const loadedPaths = {};
  try {
    if (opts.python) {
      loadedPaths.python = opts.python;
      byEcosystem.python = loadPython(readJson(opts.python, 'input Python'));
    }
    if (opts.node) {
      loadedPaths.node = opts.node;
      byEcosystem.node = loadNode(readJson(opts.node, 'input Node'));
    }
    if (opts.rust) {
      loadedPaths.rust = opts.rust;
      byEcosystem.rust = loadRust(readJson(opts.rust, 'input Rust'));
    }
  } catch (err) {
    console.error(`license-check: ${err instanceof Error ? err.message : String(err)}`);
    process.exit(2);
  }

  const report = buildReport(byEcosystem, loadedPaths);

  if (opts.report) {
    try {
      mkdirSync(dirname(opts.report), { recursive: true });
      writeFileSync(opts.report, `${JSON.stringify(report, null, 2)}\n`, 'utf8');
    } catch (err) {
      console.error(`license-check: scrittura report ${opts.report} fallita: ${err instanceof Error ? err.message : String(err)}`);
      process.exit(2);
    }
  }

  console.log('license-check (ADR-0011)');
  for (const [ecosystem, stats] of Object.entries(report.summary.byEcosystem)) {
    console.log(
      `  ${ecosystem}: ${stats.total} pacchetti, ${stats.allowed} allowed, ${stats.warned} warn, ${stats.failed} fail`,
    );
  }
  if (report.extraAllows && Object.keys(report.extraAllows).length > 0) {
    const extras = Object.entries(report.extraAllows)
      .map(([ecosystem, counts]) =>
        `${ecosystem}: ${Object.entries(counts)
          .map(([id, count]) => `${id}x${count}`)
          .join(', ')}`,
      )
      .join(' | ');
    console.log(`  eccezioni permissive riviste: ${extras}`);
  }
  for (const warning of report.warnings) {
    console.log(`  WARN [${warning.ecosystem}] ${warning.name}@${warning.version} - ${warning.license}: ${warning.reason}`);
  }
  for (const failure of report.failures) {
    console.log(`  FAIL [${failure.ecosystem}] ${failure.name}@${failure.version} - ${failure.license}: ${failure.reason}`);
  }
  const verdict = report.summary.failed > 0 ? 'FAIL' : 'PASS';
  console.log(
    `license-check: ${verdict} - ${report.summary.total} pacchetti, ${report.summary.warned} warning, ${report.summary.failed} violazioni`,
  );
  if (opts.report) console.log(`Report: ${opts.report}`);
  process.exit(report.summary.failed > 0 ? 1 : 0);
}

main();
