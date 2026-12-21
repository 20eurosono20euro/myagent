#!/usr/bin/env node
/**
 * CSS usage audit for the desktop app.
 *
 * Estrae le classi CSS usate dai sorgenti TS/TSX (stringhe, template literal e
 * classi dinamiche con prefisso `--`/`__`) e segnala:
 *   - regole CSS i cui selettori usano solo classi che non compaiono altrove;
 *   - classi CSS non referenziate;
 *   - @keyframes mai richiamati.
 *
 * Solo Node builtin, nessuna dipendenza. Uso:
 *   node scripts/audit-css.mjs            # report + exit 1 se trova problemi
 *   node scripts/audit-css.mjs --json     # output JSON
 *   node scripts/audit-css.mjs --verbose  # elenca ogni regola/classa trovata
 *   node scripts/audit-css.mjs --no-fail  # solo report (exit 0)
 *
 * Eccezioni note: vedi KNOWN_DYNAMIC_CLASSES qui sotto. Una classe può essere
 * aggiunta a runtime da JS (es. `classList.add`) o essere voluta anche se non
 * appare in TSX (es. agganciata da test/strumentazione): va elencata lì.
 */
import { readFileSync, readdirSync, statSync } from "node:fs";
import { dirname, extname, join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const desktopRoot = resolve(here, "..");
const srcRoot = join(desktopRoot, "src");
const stylesRoot = join(srcRoot, "styles");
const indexHtml = join(desktopRoot, "index.html");

/**
 * Classi che devono restare anche se il controllo statico non le vede
 * (agganciate a runtime, da test o da tool esterni). Chiave = classe,
 * valore = motivo. Tenere minimale: è la lista dei falsi positivi noti.
 */
const KNOWN_DYNAMIC_CLASSES = new Map([
  // es. ["is-dragging", "aggiunta da drag handler futuro"],
]);

const args = new Set(process.argv.slice(2));
const asJson = args.has("--json");
const verbose = args.has("--verbose");
const noFail = args.has("--no-fail");

/* ------------------------------------------------------------------ */
/* 1. Classi referenziate nei sorgenti TS/TSX                          */
/* ------------------------------------------------------------------ */

/** Lexer minimale: estrae il contenuto di stringhe e template literal. */
function extractLiteralFragments(source) {
  const fragments = [];
  const stack = [{ type: "code", braceDepth: 0, fromTemplateExpr: false }];
  const regexPrefixChars = new Set("(,=:[!&|?{};+-*%^~<>".split(""));
  const regexPrefixWords = new Set([
    "return", "typeof", "case", "in", "of", "new", "delete", "void",
    "instanceof", "yield", "await", "else", "do", "throw",
  ]);
  let prevChar = "";
  let prevWord = "";
  let i = 0;

  const isIdentStart = (ch) => /[A-Za-z_$]/.test(ch);
  const isIdentPart = (ch) => /[\w$]/.test(ch);

  function readString(quote) {
    let content = "";
    i += 1;
    while (i < source.length) {
      const ch = source[i];
      if (ch === "\\") {
        content += ch + (source[i + 1] ?? "");
        i += 2;
        continue;
      }
      if (ch === quote) {
        i += 1;
        break;
      }
      if (ch === "\n") break; // stringa malformata: ci si ferma
      content += ch;
      i += 1;
    }
    return content;
  }

  function readRegex() {
    i += 1; // salta '/'
    let inClass = false;
    while (i < source.length) {
      const ch = source[i];
      if (ch === "\\") {
        i += 2;
        continue;
      }
      if (ch === "[") inClass = true;
      else if (ch === "]") inClass = false;
      else if (ch === "/" && !inClass) {
        i += 1;
        while (i < source.length && /[a-z]/i.test(source[i])) i += 1; // flags
        return;
      } else if (ch === "\n") return;
      i += 1;
    }
  }

  while (i < source.length) {
    const top = stack[stack.length - 1];

    if (top.type === "template") {
      let content = "";
      while (i < source.length && source[i] !== "`" && !(source[i] === "$" && source[i + 1] === "{")) {
        if (source[i] === "\\") {
          content += source[i] + (source[i + 1] ?? "");
          i += 2;
        } else {
          content += source[i];
          i += 1;
        }
      }
      fragments.push({ text: content, kind: "template" });
      if (i >= source.length) break;
      if (source[i] === "`") {
        i += 1;
        stack.pop();
        prevChar = "x";
        prevWord = "";
      } else {
        i += 2; // ${
        stack.push({ type: "code", braceDepth: 0, fromTemplateExpr: true });
        prevChar = "";
        prevWord = "";
      }
      continue;
    }

    const ch = source[i];
    if (ch === "/" && source[i + 1] === "/") {
      const nl = source.indexOf("\n", i + 2);
      i = nl < 0 ? source.length : nl + 1;
      continue;
    }
    if (ch === "/" && source[i + 1] === "*") {
      const close = source.indexOf("*/", i + 2);
      i = close < 0 ? source.length : close + 2;
      continue;
    }
    if (ch === '"' || ch === "'") {
      fragments.push({ text: readString(ch), kind: "string" });
      prevChar = "x";
      prevWord = "";
      continue;
    }
    if (ch === "`") {
      i += 1;
      stack.push({ type: "template" });
      continue;
    }
    if (ch === "/" && (prevChar === "" || regexPrefixChars.has(prevChar) || regexPrefixWords.has(prevWord))) {
      readRegex();
      prevChar = "x";
      prevWord = "";
      continue;
    }
    if (ch === "{") {
      top.braceDepth += 1;
      prevChar = "{";
      prevWord = "";
      i += 1;
      continue;
    }
    if (ch === "}") {
      if (top.braceDepth === 0 && top.fromTemplateExpr) {
        stack.pop();
        prevChar = "x";
        prevWord = "";
        i += 1;
        continue;
      }
      top.braceDepth = Math.max(0, top.braceDepth - 1);
      prevChar = "}";
      prevWord = "";
      i += 1;
      continue;
    }
    if (isIdentStart(ch)) {
      let j = i + 1;
      while (j < source.length && isIdentPart(source[j])) j += 1;
      prevWord = source.slice(i, j);
      prevChar = source[j - 1];
      i = j;
      continue;
    }
    if (!/\s/.test(ch)) {
      prevChar = ch;
      prevWord = "";
    }
    i += 1;
  }
  return fragments;
}

// Un nome affacciato in una stringa: lettere, cifre, underscore e trattini.
const TOKEN_RE = /[A-Za-z_][A-Za-z0-9_-]*/g;

function collectSourceUsage() {
  const exact = new Set();
  const prefixes = new Map(); // prefisso -> file che lo introduce
  const files = [];

  function walk(dir) {
    for (const entry of readdirSync(dir, { withFileTypes: true })) {
      const full = join(dir, entry.name);
      if (entry.isDirectory()) {
        if (entry.name === "node_modules" || entry.name === "dist") continue;
        walk(full);
      } else if ([".ts", ".tsx"].includes(extname(entry.name))) {
        files.push(full);
      }
    }
  }
  walk(srcRoot);

  for (const file of files) {
    const rel = relative(desktopRoot, file).split("\\").join("/");
    const source = readFileSync(file, "utf8");
    for (const fragment of extractLiteralFragments(source)) {
      const text = fragment.text;
      const tokens = text.match(TOKEN_RE) ?? [];
      for (const token of tokens) {
        // I modificatori BEM dinamici arrivano da un pezzo di template che
        // termina con "--" o "__" (es. `run-row--${tone}`): vale il prefisso.
        if (/(--|__)$/.test(token)) {
          if (!prefixes.has(token)) prefixes.set(token, new Set());
          prefixes.get(token).add(rel);
        } else {
          exact.add(token);
        }
      }
    }
  }

  // index.html può referenziare classi via attributo class="...".
  try {
    const html = readFileSync(indexHtml, "utf8");
    for (const match of html.matchAll(/class(?:Name)?\s*=\s*["']([^"']+)["']/g)) {
      for (const token of match[1].match(TOKEN_RE) ?? []) exact.add(token);
    }
  } catch {
    // index.html opzionale
  }

  return { exact, prefixes, files: files.map((f) => relative(desktopRoot, f).split("\\").join("/")) };
}

function isUsedClass(className, usage) {
  if (usage.exact.has(className) || KNOWN_DYNAMIC_CLASSES.has(className)) return true;
  for (const prefix of usage.prefixes.keys()) {
    if (className.startsWith(prefix)) return true;
  }
  return false;
}

/* ------------------------------------------------------------------ */
/* 2. Parser CSS minimale (regole, contesti @media, @keyframes)        */
/* ------------------------------------------------------------------ */

function stripComments(css) {
  let out = "";
  let i = 0;
  while (i < css.length) {
    const ch = css[i];
    if (ch === "/" && css[i + 1] === "*") {
      const close = css.indexOf("*/", i + 2);
      const end = close < 0 ? css.length : close + 2;
      out += css.slice(i, end).replace(/[^\n]/g, " ");
      i = end;
    } else if (ch === '"' || ch === "'") {
      const quote = ch;
      out += ch;
      i += 1;
      while (i < css.length && css[i] !== quote) {
        if (css[i] === "\\") {
          out += css[i] + (css[i + 1] ?? "");
          i += 2;
        } else {
          out += css[i];
          i += 1;
        }
      }
      if (i < css.length) {
        out += css[i];
        i += 1;
      }
    } else {
      out += ch;
      i += 1;
    }
  }
  return out;
}

function lineAt(text, index) {
  let line = 1;
  for (let i = 0; i < index && i < text.length; i += 1) if (text[i] === "\n") line += 1;
  return line;
}

const NESTED_AT_RULES = new Set(["media", "supports", "layer", "container", "document", "scope"]);

function parseCss(file, raw) {
  const css = stripComments(raw);
  const rules = [];
  const keyframes = [];
  const animationRefs = new Set();

  function findBlockEnd(openIndex) {
    // openIndex punta a '{'; ritorna l'indice di '}' corrispondente.
    let depth = 1;
    let i = openIndex + 1;
    while (i < css.length && depth > 0) {
      const ch = css[i];
      if (ch === '"' || ch === "'") {
        const quote = ch;
        i += 1;
        while (i < css.length && css[i] !== quote) {
          i += css[i] === "\\" ? 2 : 1;
        }
        i += 1;
        continue;
      }
      if (ch === "{") depth += 1;
      else if (ch === "}") depth -= 1;
      i += 1;
    }
    return i - 1;
  }

  function parseRange(start, end, context) {
    let i = start;
    while (i < end) {
      while (i < end && /\s/.test(css[i])) i += 1;
      if (i >= end) break;
      if (css[i] === "}") {
        i += 1;
        continue;
      }
      const ruleStart = i;
      let j = i;
      let parens = 0;
      let brackets = 0;
      while (j < end) {
        const ch = css[j];
        if (ch === '"' || ch === "'") {
          const quote = ch;
          j += 1;
          while (j < end && css[j] !== quote) j += css[j] === "\\" ? 2 : 1;
          j += 1;
          continue;
        }
        if (ch === "(") parens += 1;
        else if (ch === ")") parens -= 1;
        else if (ch === "[") brackets += 1;
        else if (ch === "]") brackets -= 1;
        else if (parens === 0 && brackets === 0 && (ch === ";" || ch === "{")) break;
        j += 1;
      }
      if (j >= end) break;
      if (css[j] === ";") {
        i = j + 1;
        continue;
      }
      const prelude = css.slice(ruleStart, j).trim().replace(/\s+/g, " ");
      const close = findBlockEnd(j);
      const bodyStart = j + 1;
      const bodyEnd = close;
      const startLine = lineAt(css, ruleStart);
      const endLine = lineAt(css, close);

      if (prelude.startsWith("@")) {
        const atName = (/^@([\w-]+)/.exec(prelude)?.[1] ?? "").toLowerCase();
        if (NESTED_AT_RULES.has(atName)) {
          parseRange(bodyStart, bodyEnd, [...context, prelude]);
        } else if (atName === "keyframes" || atName.endsWith("-keyframes")) {
          const name = prelude.replace(/^@[\w-]+\s+/, "").trim();
          keyframes.push({ file, name, line: startLine, context });
        } else {
          // @font-face, @property, @page: raccogli comunque eventuali animation.
          collectAnimations(css.slice(bodyStart, bodyEnd));
        }
      } else {
        const body = css.slice(bodyStart, bodyEnd);
        collectAnimations(body);
        rules.push({
          file,
          selector: prelude,
          startLine,
          endLine,
          context,
          decls: body,
        });
      }
      i = close + 1;
    }
  }

  function collectAnimations(decls) {
    for (const match of decls.matchAll(/animation(?:-name)?\s*:\s*([^;]+)/gi)) {
      for (const token of match[1].match(/[A-Za-z_][\w-]*/g) ?? []) animationRefs.add(token);
    }
  }

  parseRange(0, css.length, []);
  return { rules, keyframes, animationRefs };
}

/* ------------------------------------------------------------------ */
/* 3. Analisi selettori                                                */
/* ------------------------------------------------------------------ */

/** Rimuove il contenuto di :not(...) (bilanciato) per la liveness. */
function stripNot(selector) {
  let out = "";
  let i = 0;
  while (i < selector.length) {
    if (selector[i] === ":" && selector.slice(i, i + 4).toLowerCase() === ":not") {
      let j = i + 4;
      while (j < selector.length && /\s/.test(selector[j])) j += 1;
      if (selector[j] === "(") {
        let depth = 1;
        j += 1;
        while (j < selector.length && depth > 0) {
          if (selector[j] === "(") depth += 1;
          else if (selector[j] === ")") depth -= 1;
          j += 1;
        }
        i = j;
        continue;
      }
    }
    out += selector[i];
    i += 1;
  }
  return out;
}

/** Estrae le classi da un selettore (fuori da stringhe/attributi). */
function classesInSelector(selector) {
  const classes = [];
  let i = 0;
  while (i < selector.length) {
    const ch = selector[i];
    if (ch === '"' || ch === "'") {
      const quote = ch;
      i += 1;
      while (i < selector.length && selector[i] !== quote) i += selector[i] === "\\" ? 2 : 1;
      i += 1;
      continue;
    }
    if (ch === "[") {
      let depth = 1;
      i += 1;
      while (i < selector.length && depth > 0) {
        if (selector[i] === "[") depth += 1;
        else if (selector[i] === "]") depth -= 1;
        i += 1;
      }
      continue;
    }
    if (ch === "\\") {
      i += 2;
      continue;
    }
    if (ch === ".") {
      const match = /^-?[_A-Za-z][\w-]*/.exec(selector.slice(i + 1));
      if (match) {
        classes.push(match[0]);
        i += 1 + match[0].length;
        continue;
      }
    }
    i += 1;
  }
  return classes;
}

/** Split di una lista di selettori sulle virgole di primo livello. */
function splitSelectors(selectorList) {
  const parts = [];
  let depthParen = 0;
  let depthBracket = 0;
  let quote = null;
  let start = 0;
  for (let i = 0; i < selectorList.length; i += 1) {
    const ch = selectorList[i];
    if (quote) {
      if (ch === "\\") i += 1;
      else if (ch === quote) quote = null;
      continue;
    }
    if (ch === '"' || ch === "'") quote = ch;
    else if (ch === "(") depthParen += 1;
    else if (ch === ")") depthParen -= 1;
    else if (ch === "[") depthBracket += 1;
    else if (ch === "]") depthBracket -= 1;
    else if (ch === "," && depthParen === 0 && depthBracket === 0) {
      parts.push(selectorList.slice(start, i).trim());
      start = i + 1;
    }
  }
  parts.push(selectorList.slice(start).trim());
  return parts.filter(Boolean);
}

/* ------------------------------------------------------------------ */
/* 4. Main                                                             */
/* ------------------------------------------------------------------ */

const usage = collectSourceUsage();
const cssFiles = readdirSync(stylesRoot)
  .filter((name) => name.endsWith(".css"))
  .sort()
  .map((name) => join(stylesRoot, name));

const allRules = [];
const allKeyframes = [];
const animationRefs = new Set();

for (const file of cssFiles) {
  const rel = relative(desktopRoot, file).split("\\").join("/");
  const parsed = parseCss(rel, readFileSync(file, "utf8"));
  for (const rule of parsed.rules) allRules.push(rule);
  for (const kf of parsed.keyframes) allKeyframes.push(kf);
  for (const ref of parsed.animationRefs) animationRefs.add(ref);
}

const classesInCss = new Map(); // classe -> { rules:Set, selectors:Set }
const deadRules = [];
const unusedClasses = new Map();
const partialSelectors = [];

for (const rule of allRules) {
  const selectors = splitSelectors(rule.selector);
  const selectorInfo = selectors.map((selector) => {
    // Per la liveness i :not(...) non richiedono che la classe esista.
    const required = [...new Set(classesInSelector(stripNot(selector)))];
    const all = [...new Set(classesInSelector(selector))];
    for (const cls of all) {
      if (!classesInCss.has(cls)) classesInCss.set(cls, { rules: new Set(), selectors: new Set() });
      const entry = classesInCss.get(cls);
      entry.rules.add(`${rule.file}:${rule.startLine}`);
      entry.selectors.add(selector);
    }
    const live = required.length === 0 || required.every((cls) => isUsedClass(cls, usage));
    return { selector, required, live };
  });

  const ruleDead = selectorInfo.length > 0 && selectorInfo.every((info) => !info.live);
  if (ruleDead) {
    deadRules.push({
      file: rule.file,
      line: rule.startLine,
      endLine: rule.endLine,
      selector: rule.selector,
      context: rule.context,
      classes: [...new Set(selectorInfo.flatMap((info) => info.required))],
    });
  } else {
    for (const info of selectorInfo) {
      if (!info.live) {
        partialSelectors.push({
          file: rule.file,
          line: rule.startLine,
          selector: info.selector,
          classes: info.required,
          ruleSelector: rule.selector,
        });
      }
    }
  }
}

for (const [cls, info] of classesInCss) {
  if (!isUsedClass(cls, usage)) {
    unusedClasses.set(cls, {
      className: cls,
      rules: [...info.rules].sort(),
      selectors: [...info.selectors].sort(),
      allowlisted: false,
    });
  }
}

const keyframes = allKeyframes
  .filter((kf) => !animationRefs.has(kf.name))
  .map((kf) => ({ ...kf }));

const result = {
  sourceFiles: usage.files.length,
  cssFiles: cssFiles.map((f) => relative(desktopRoot, f).split("\\").join("/")),
  totals: {
    rules: allRules.length,
    classesInCss: classesInCss.size,
    deadRules: deadRules.length,
    deadLines: deadRules.reduce((sum, rule) => sum + (rule.endLine - rule.line + 1), 0),
    unusedClasses: unusedClasses.size,
    partialSelectors: partialSelectors.length,
    keyframes: allKeyframes.length,
    unusedKeyframes: keyframes.length,
  },
  deadRules,
  unusedClasses: [...unusedClasses.values()],
  partialSelectors,
  unusedKeyframes: keyframes,
  prefixes: [...usage.prefixes.entries()].map(([prefix, files]) => ({ prefix, files: [...files] })),
  knownDynamicClasses: [...KNOWN_DYNAMIC_CLASSES.entries()].map(([className, reason]) => ({ className, reason })),
};

if (asJson) {
  console.log(JSON.stringify(result, null, 2));
} else {
  const { totals } = result;
  console.log(
    `CSS audit: ${totals.rules} regole, ${totals.classesInCss} classi, ${result.sourceFiles} file sorgente TS/TSX`,
  );
  console.log(
    `  regole morte: ${totals.deadRules} (${totals.deadLines} righe) · classi non usate: ${totals.unusedClasses} · selettori parzialmente morti: ${totals.partialSelectors} · keyframes non usati: ${totals.unusedKeyframes}`,
  );
  if (result.deadRules.length > 0) {
    console.log("\nRegole morte:");
    for (const rule of result.deadRules) {
      const where = rule.context.length > 0 ? ` [${rule.context.join(" / ")}]` : "";
      console.log(`  ${rule.file}:${rule.line}  ${rule.selector}${where}`);
    }
  }
  if (result.unusedClasses.length > 0) {
    console.log("\nClassi non referenziate:");
    for (const entry of result.unusedClasses) {
      if (!verbose && entry.rules.length > 4) {
        console.log(`  .${entry.className}  (${entry.rules.length} regole: ${entry.rules.slice(0, 4).join(", ")}, …)`);
      } else {
        console.log(`  .${entry.className}  ${entry.rules.join(", ")}`);
      }
    }
  }
  if (verbose && result.partialSelectors.length > 0) {
    console.log("\nSelettori parzialmente morti:");
    for (const entry of result.partialSelectors) {
      console.log(`  ${entry.file}:${entry.line}  ${entry.selector}  (in: ${entry.ruleSelector})`);
    }
  }
  if (result.unusedKeyframes.length > 0) {
    console.log("\n@keyframes non richiamati:");
    for (const kf of result.unusedKeyframes) console.log(`  ${kf.file}:${kf.line}  ${kf.name}`);
  }
  if (result.prefixes.length > 0) {
    console.log("\nPrefissi dinamici riconosciuti:");
    for (const entry of result.prefixes) console.log(`  ${entry.prefix}*  (${entry.files.join(", ")})`);
  }
}

const failed =
  result.deadRules.length > 0 ||
  result.unusedClasses.length > 0 ||
  result.unusedKeyframes.length > 0;
if (failed) {
  if (asJson) console.error("audit:css: trovate regole/classi morte");
  process.exitCode = noFail ? 0 : 1;
}
