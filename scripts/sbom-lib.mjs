#!/usr/bin/env node
// Helper condivisi dagli script SBOM (sbom-node.mjs, sbom-rust.mjs).
//
// Non e' uno script eseguibile da solo: viene importato dagli altri script
// `sbom-*` per leggere/scrivere JSON, generare gli identificatori CycloneDX e
// normalizzare le licenze. Niente dipendenze npm: funziona in CI senza
// installare pacchetti aggiuntivi.

import { randomUUID } from 'node:crypto';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname } from 'node:path';

/** Legge un file JSON con un messaggio d'errore utile in caso di fallimento. */
export function readJson(path, label) {
  try {
    return JSON.parse(readFileSync(path, 'utf8'));
  } catch (err) {
    throw new Error(
      `${label}: impossibile leggere JSON da ${path}: ${err instanceof Error ? err.message : String(err)}`,
    );
  }
}

/** Scrive JSON indentato, creando la directory di destinazione se manca. */
export function writeJson(path, value) {
  mkdirSync(dirname(path), { recursive: true });
  writeFileSync(path, `${JSON.stringify(value, null, 2)}\n`, 'utf8');
}

export function timestamp() {
  return new Date().toISOString();
}

export function newSerialNumber() {
  return `urn:uuid:${randomUUID()}`;
}

const SPDX_ID_RE = /^[A-Za-z0-9][A-Za-z0-9.+-]*$/;
const OPERATORS = new Set(['AND', 'OR', 'WITH']);
const NOT_IDS = new Set(['AND', 'OR', 'WITH', 'License', 'license', 'UNKNOWN', 'NOASSERTION', 'None']);

function isId(token) {
  return typeof token === 'string' && SPDX_ID_RE.test(token) && !NOT_IDS.has(token) && !/^license$/i.test(token);
}

/**
 * Riporta a forma SPDX le vecchie espressioni con "/" (es. "MIT/Apache-2.0",
 * usata ancora da alcuni crate Cargo) e verifica che il risultato sia una
 * sintassi SPDX plausibile. Restituisce null se il testo non e' un'espressione
 * SPDX valida (in quel caso il chiamante emette la licenza come nome testuale).
 */
export function toSpdxExpression(raw) {
  if (typeof raw !== 'string') return null;
  const normalized = raw.trim().replace(/\s*\/\s*/g, ' OR ').replace(/\s+/g, ' ');
  if (!normalized) return null;
  const tokens = normalized.match(/\(|\)|[^\s()]+/g) ?? [];
  if (tokens.length === 0) return null;
  let pos = 0;

  function parseOr() {
    parseAnd();
    while (tokens[pos] === 'OR') {
      pos += 1;
      parseAnd();
    }
  }
  function parseAnd() {
    parsePrimary();
    while (tokens[pos] === 'AND') {
      pos += 1;
      parsePrimary();
    }
  }
  function parsePrimary() {
    const token = tokens[pos];
    if (token === '(') {
      pos += 1;
      parseOr();
      if (tokens[pos] !== ')') throw new Error('parentesi non bilanciate');
      pos += 1;
      return;
    }
    if (!isId(token)) throw new Error(`token non valido: ${String(token)}`);
    pos += 1;
    if (tokens[pos] === 'WITH') {
      pos += 1;
      if (!isId(tokens[pos])) throw new Error('WITH senza eccezione');
      pos += 1;
    }
  }

  try {
    parseOr();
    if (pos !== tokens.length) return null;
    return normalized;
  } catch {
    return null;
  }
}

/**
 * Converte una stringa di licenza in un oggetto CycloneDX 1.5 `licenses`.
 * Usa `expression` quando la stringa e' SPDX valida, altrimenti `license.name`
 * (campo testuale libero previsto dallo schema per metadati legacy/ambigui).
 */
export function cycloneDxLicense(raw) {
  if (typeof raw !== 'string') return null;
  const value = raw.trim();
  if (!value || /^(unknown|none|noassertion)$/i.test(value)) return null;
  const expression = toSpdxExpression(value);
  if (expression) return { expression };
  return { license: { name: value } };
}

/** Package URL canonico per un pacchetto npm (scope codificato come %40scope). */
export function npmPurl(name, version) {
  const encodedVersion = encodeURIComponent(version);
  if (name.startsWith('@') && name.includes('/')) {
    const [scope, ...rest] = name.split('/');
    return `pkg:npm/${encodeURIComponent(scope)}/${rest.join('/')}@${encodedVersion}`;
  }
  return `pkg:npm/${encodeURIComponent(name)}@${encodedVersion}`;
}

/** Package URL canonico per un crate Cargo. */
export function cargoPurl(name, version) {
  return `pkg:cargo/${encodeURIComponent(name)}@${encodeURIComponent(version)}`;
}

/** Tool descriptor CycloneDX 1.5 per gli script locali. */
export function tool(name) {
  return { vendor: 'mYagent', name, version: '0.1.0' };
}
