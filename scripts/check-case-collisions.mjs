#!/usr/bin/env node
/**
 * Blocca i path tracciati che collidono ignorando maiuscole/minuscole.
 *
 * Linux e' case-sensitive; Windows e macOS (di default) non lo sono. Due path
 * come `README.md` e `readme.md` convivono in un checkout Linux ma su un
 * filesystem case-insensitive sono lo stesso file: il checkout fallisce o
 * uno dei due sovrascrive l'altro. Git non impedisce alla coppia di entrare
 * nell'index, quindi l'unico punto di enforcement e' la CI (su Linux) contro
 * `git ls-files`.
 *
 * Uso: node scripts/check-case-collisions.mjs
 *
 * Exit status:
 *   0 - nessuna collisione (oppure directory non versionata: controllo saltato)
 *   1 - almeno una collisione (gruppi stampati su stderr)
 */
import { execFileSync } from "node:child_process";

const MAX_BUFFER = 64 * 1024 * 1024;

function repoRoot() {
  try {
    return execFileSync("git", ["rev-parse", "--show-toplevel"], {
      encoding: "utf8",
      stdio: ["ignore", "pipe", "ignore"],
    }).trim();
  } catch {
    return null;
  }
}

function listTrackedFiles(root) {
  const output = execFileSync("git", ["-C", root, "ls-files", "-z"], {
    encoding: "utf8",
    maxBuffer: MAX_BUFFER,
  });
  return output.split("\0").filter(Boolean);
}

const root = repoRoot();
if (root === null) {
  // Non e' un errore di collisione: fuori da un repository git il controllo
  // viene saltato con un avviso invece di far fallire il comando.
  console.error(
    "check-case-collisions: controllo saltato (directory non versionata o git non disponibile).",
  );
  process.exit(0);
}

let paths;
try {
  paths = listTrackedFiles(root);
} catch (error) {
  console.error(
    `check-case-collisions: controllo saltato (git ls-files non riuscito in ${root}: ${error.message}).`,
  );
  process.exit(0);
}

// La chiave e' il path COMPLETO minuscolo: su un filesystem case-insensitive
// l'intero path e' case-insensitive, quindi `dir/Foo.txt` e `DIR/foo.txt`
// collidono esattamente come due file nella stessa directory.
const groups = new Map();
for (const path of paths) {
  const key = path.toLowerCase();
  const group = groups.get(key);
  if (group) {
    group.push(path);
  } else {
    groups.set(key, [path]);
  }
}

const collisions = [...groups.values()].filter((group) => group.length > 1);

if (collisions.length === 0) {
  console.log(
    `check-case-collisions: ${paths.length} file tracciati, nessuna collisione di maiuscole/minuscole.`,
  );
  process.exit(0);
}

console.error(
  `check-case-collisions: trovate ${collisions.length} collisioni di case tra ${paths.length} file tracciati.`,
);
console.error(
  "I path seguenti diventano uguali ignorando maiuscole/minuscole: su Windows/macOS sono lo stesso file e il checkout si rompe.",
);
for (const group of collisions) {
  console.error(`  ${group.slice().sort().join("  |  ")}`);
}
console.error(
  "Rinomina i file in collisione con `git mv` in modo che i path differiscano anche per maiuscole/minuscole.",
);
process.exit(1);
