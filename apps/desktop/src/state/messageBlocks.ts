/**
 * Blocchi sicuri dei messaggi (pattern risposte Hermes/DeepSeek, riscritto
 * da zero): le risposte dell'agent arrivano in Markdown, ma qui si
 * riconosce solo un sottoinsieme strutturale — paragrafi, titoli, elenchi
 * (comprese le liste di controllo «- [ ]»/«- [x]», stato di sola lettura,
 * e gli elenchi annidati fino a tre livelli),
 * citazioni, separatori, tabelle e blocchi di codice recintati; inline
 * codice, link http/https verificati, immagini http/https (segnaposto:
 * il caricamento parte solo su clic, vedi ConversationView) ed enfasi
 * prudente (grassetto, corsivo, barrato: vedi parseInlineSegments).
 * Niente HTML: tutto il
 * resto resta testo, così un contenuto ostile non diventa markup.
 */

export type TableAlignment = "left" | "center" | "right" | null;

/** Voce di elenco: `checked` non null solo per le liste di controllo. */
export interface ListItem {
  text: string;
  checked: boolean | null;
  /** Elenchi annidati sotto questa voce (rientro di almeno 2 spazi). */
  children?: ListBlock[];
}

export interface ListBlock {
  type: "list";
  ordered: boolean;
  items: ListItem[];
  start?: number;
}

export type MessageBlock =
  | { type: "paragraph"; text: string }
  | { type: "heading"; level: 1 | 2 | 3; text: string }
  | ListBlock
  | { type: "quote"; paragraphs: string[] }
  | { type: "rule" }
  | { type: "code"; language: string | null; code: string }
  | {
      type: "table";
      header: string[];
      alignments: TableAlignment[];
      rows: string[][];
    };

// Info-string con attributi (```js title=x, ```{js}): il primo token
// è il linguaggio candidato, il resto è attributo e non distrugge il
// blocco. La chiusura resta la recinzione nuda (gruppo 2 vuoto).
const FENCE = /^\s{0,3}(`{3,}|~{3,})[ \t]*([^\s`~]*)[^\n]*$/;
// Chiusura ATX solo con spazio prima dei # finali: «# C#» è C#, non C.
const HEADING = /^(#{1,3})\s+(.+?)(?:\s+#+\s*)?$/;
const MAX_LIST_DEPTH = 3;

interface ListItemMatch {
  indent: number;
  ordered: boolean;
  number: number;
  raw: string;
}

/** Voce di elenco con rientro: spazi (tab = 4), marcatore, testo. */
function matchListItem(line: string): ListItemMatch | null {
  const match = /^([ \t]*)([-*+]|\d{1,3}[.)])\s+(.+)$/.exec(line);
  if (!match) return null;
  const indent = [...(match[1] ?? "")].reduce(
    (total, char) => total + (char === "\t" ? 4 : 1),
    0,
  );
  const marker = match[2] ?? "-";
  const ordered = /\d/.test(marker[0] ?? "");
  return {
    indent,
    ordered,
    number: ordered ? Number(marker.slice(0, -1)) : 1,
    raw: (match[3] ?? "").trim(),
  };
}

function makeListItem(match: ListItemMatch): ListItem {
  const task = match.ordered ? null : TASK.exec(match.raw);
  return task
    ? { text: (task[2] ?? "").trim(), checked: task[1] !== " " }
    : { text: match.raw, checked: null };
}

/**
 * Elenco a partire da `startIndex`: voci sorelle allo stesso rientro
 * (±1 spazio), sotto-elenchi con rientro di almeno 2 spazi in più
 * (puntati/numerati/di controllo, fino a tre livelli: oltre, la riga
 * resta continuazione testuale della voce), righe rientrate come
 * continuazione, riga vuota «loose» solo se l'elenco prosegue davvero.
 */
function parseList(
  lines: string[],
  startIndex: number,
  depth: number,
): { block: ListBlock; nextIndex: number } {
  const first = matchListItem(lines[startIndex] ?? "") as ListItemMatch;
  const baseIndent = first.indent;
  const start = first.number;
  const items: ListItem[] = [makeListItem(first)];
  let i = startIndex + 1;
  const deepestLast = (): ListItem => {
    let item = items[items.length - 1] as ListItem;
    while (item.children?.length) {
      const child = item.children[item.children.length - 1] as ListBlock;
      item = child.items[child.items.length - 1] as ListItem;
    }
    return item;
  };
  while (i < lines.length) {
    const line = lines[i] ?? "";
    if (!line.trim()) {
      // Loose: continua solo se la riga dopo è una voce sorella (per le
      // numerate, il numero successivo atteso) o un sotto-elenco.
      const after = matchListItem(lines[i + 1] ?? "");
      const continues =
        after !== null &&
        !RULE.test(lines[i + 1] ?? "") &&
        ((after.ordered === first.ordered &&
          Math.abs(after.indent - baseIndent) <= 1 &&
          (!first.ordered || after.number === start + items.length)) ||
          (depth < MAX_LIST_DEPTH && after.indent >= baseIndent + 2));
      if (!continues) break;
      i += 1;
      continue;
    }
    if (RULE.test(line) || FENCE.test(line)) break;
    const match = matchListItem(line);
    if (match && match.indent >= baseIndent + 2 && depth < MAX_LIST_DEPTH) {
      const child = parseList(lines, i, depth + 1);
      const parent = items[items.length - 1] as ListItem;
      parent.children = [...(parent.children ?? []), child.block];
      i = child.nextIndex;
      continue;
    }
    if (
      match &&
      match.ordered === first.ordered &&
      Math.abs(match.indent - baseIndent) <= 1
    ) {
      items.push(makeListItem(match));
      i += 1;
      continue;
    }
    // Rientro a un livello superiore (voce di un antenato o tipo diverso
    // allo stesso livello): chiude questo elenco, non è continuazione.
    if (match && match.indent < baseIndent + 2) break;
    const lineIndent = [...(line.match(/^[ \t]*/)?.[0] ?? "")].reduce(
      (total, char) => total + (char === "\t" ? 4 : 1),
      0,
    );
    if (lineIndent >= Math.max(2, baseIndent + 2) && line.trim()) {
      const last = deepestLast();
      last.text = `${last.text}\n${line.trim()}`;
      i += 1;
      continue;
    }
    break;
  }
  return {
    block: {
      type: "list",
      ordered: first.ordered,
      items,
      ...(first.ordered && start !== 1 ? { start } : {}),
    },
    nextIndex: i,
  };
}
// Separatore orizzontale: tre o più -, * o _ uguali, spazi ammessi.
// Va riconosciuto prima degli elenchi («- - -» non è una voce).
const RULE = /^\s{0,3}([-*_])(?:\s*\1){2,}\s*$/;
// Citazione: marcatore > a inizio riga; i livelli annidati (>>) si
// appiattiscono in una citazione sola, sottoinsieme dichiarato.
const QUOTE = /^\s{0,3}(?:>\s?)+(.*)$/;
// Lista di controllo: «- [ ] voce» / «- [x] voce» (solo elenchi
// puntati). Serve testo dopo la casella: «- [ ]» da solo resta testo,
// e «- [y]» non è uno stato noto.
const TASK = /^\[( |x|X)\]\s+(\S.*)$/;

const MAX_TABLE_COLUMNS = 12;

/**
 * Celle di una riga tabella: barre verticali ai bordi facoltative,
 * `\|` è una barra nel testo. Niente altro Markdown viene toccato.
 */
function splitTableRow(line: string): string[] {
  let body = line.trim();
  if (body.startsWith("|")) body = body.slice(1);
  if (body.endsWith("|") && !body.endsWith("\\|")) body = body.slice(0, -1);
  // Barra dentro codice inline (`x|y`) non è un separatore; \\| fuori
  // dal codice è una barra nel testo.
  const cells: string[] = [];
  let current = "";
  let inCode = false;
  for (let i = 0; i < body.length; i += 1) {
    const char = body[i] ?? "";
    if (char === "\\" && body[i + 1] === "|" && !inCode) {
      current += "|";
      i += 1;
    } else if (char === "`") {
      inCode = !inCode;
      current += char;
    } else if (char === "|" && !inCode) {
      cells.push(current);
      current = "";
    } else {
      current += char;
    }
  }
  cells.push(current);
  return cells.map((cell) => cell.trim());
}

/**
 * Allineamenti dalla riga separatrice (`| :--- | ---: |`), oppure null
 * se la riga non è un separatore valido per quel numero di colonne.
 */
function tableAlignments(
  line: string,
  columns: number,
): TableAlignment[] | null {
  if (!line.includes("-")) return null;
  const cells = splitTableRow(line);
  if (cells.length !== columns) return null;
  const alignments: TableAlignment[] = [];
  for (const cell of cells) {
    if (!/^:?-{1,}:?$/.test(cell)) return null;
    alignments.push(
      cell.startsWith(":") && cell.endsWith(":")
        ? "center"
        : cell.endsWith(":")
          ? "right"
          : cell.startsWith(":")
            ? "left"
            : null,
    );
  }
  return alignments;
}

/** Solo nomi linguaggio plausibili: il resto della riga non è un'etichetta. */
function sanitizeLanguage(raw: string): string | null {
  if (!raw) return null;
  return /^[A-Za-z0-9+#._-]{1,24}$/.test(raw) ? raw.toLowerCase() : null;
}

const blocksCache = new Map<string, MessageBlock[]>();

export function parseMessageBlocks(text: string): MessageBlock[] {
  const cached = blocksCache.get(text);
  if (cached) return cached;
  const blocks = parseMessageBlocksUncached(text);
  if (blocksCache.size >= 128) {
    const oldest = blocksCache.keys().next().value;
    if (oldest !== undefined) blocksCache.delete(oldest);
  }
  blocksCache.set(text, blocks);
  return blocks;
}

function parseMessageBlocksUncached(text: string): MessageBlock[] {
  const lines = text.replace(/\r\n?/g, "\n").split("\n");
  const blocks: MessageBlock[] = [];
  let paragraph: string[] = [];

  const flushParagraph = () => {
    const joined = paragraph.join("\n").trim();
    paragraph = [];
    if (joined) blocks.push({ type: "paragraph", text: joined });
  };

  for (let i = 0; i < lines.length; i += 1) {
    const line = lines[i] ?? "";

    const fence = FENCE.exec(line);
    if (fence) {
      flushParagraph();
      const marker = fence[1] ?? "```";
      const language = sanitizeLanguage(fence[2] ?? "");
      const codeLines: string[] = [];
      i += 1;
      // Chiusura: stessa famiglia di recinzione, almeno altrettanto lunga.
      // Senza chiusura (streaming in corso) il blocco arriva a fine testo.
      while (i < lines.length) {
        const close = FENCE.exec(lines[i] ?? "");
        if (
          close &&
          (close[1] ?? "")[0] === marker[0] &&
          (close[1] ?? "").length >= marker.length &&
          !close[2]
        ) {
          break;
        }
        codeLines.push(lines[i] ?? "");
        i += 1;
      }
      blocks.push({
        type: "code",
        language,
        code: codeLines.join("\n").replace(/\n+$/, ""),
      });
      continue;
    }

    if (!line.trim()) {
      flushParagraph();
      continue;
    }

    const heading = HEADING.exec(line);
    if (heading) {
      flushParagraph();
      blocks.push({
        type: "heading",
        level: (heading[1] ?? "#").length as 1 | 2 | 3,
        text: heading[2] ?? "",
      });
      continue;
    }

    if (RULE.test(line)) {
      flushParagraph();
      blocks.push({ type: "rule" });
      continue;
    }

    if (QUOTE.test(line)) {
      flushParagraph();
      const paragraphs: string[] = [];
      let current: string[] = [];
      const flushQuoteParagraph = () => {
        const joined = current.join("\n").trim();
        current = [];
        if (joined) paragraphs.push(joined);
      };
      // Solo righe con marcatore: una riga senza > chiude la citazione
      // (niente continuazione pigra che ingoia il paragrafo dopo).
      // Dentro, solo paragrafi: elenchi/titoli citati restano testo.
      while (i < lines.length) {
        const quoted = QUOTE.exec(lines[i] ?? "");
        if (!quoted) break;
        const inner = (quoted[1] ?? "").trimEnd();
        if (inner.trim()) current.push(inner);
        else flushQuoteParagraph();
        i += 1;
      }
      i -= 1;
      flushQuoteParagraph();
      // Citazione vuota (streaming appena iniziato): niente da mostrare.
      if (paragraphs.length) blocks.push({ type: "quote", paragraphs });
      continue;
    }

    const listMatch = matchListItem(line);
    if (listMatch && listMatch.indent <= 3) {
      flushParagraph();
      const parsed = parseList(lines, i, 1);
      blocks.push(parsed.block);
      i = parsed.nextIndex - 1;
      continue;
    }

    // Tabella: intestazione con barre + riga separatrice coerente.
    // Senza separatore la riga resta testo (niente tabelle inventate
    // da una frase con una barra verticale).
    if (line.includes("|") && i + 1 < lines.length) {
      const header = splitTableRow(line);
      const alignments =
        header.length <= MAX_TABLE_COLUMNS &&
        header.some((cell) => cell.length > 0)
          ? tableAlignments(lines[i + 1] ?? "", header.length)
          : null;
      if (alignments) {
        flushParagraph();
        const rows: string[][] = [];
        i += 2;
        while (i < lines.length) {
          const rowLine = lines[i] ?? "";
          // Una riga senza barre è una riga a una cella (anche parziale,
          // in streaming): la tabella finisce a riga vuota o altro blocco.
          if (
            !rowLine.trim() ||
            FENCE.test(rowLine) ||
            HEADING.test(rowLine) ||
            RULE.test(rowLine) ||
            QUOTE.test(rowLine) ||
            (matchListItem(rowLine)?.indent ?? 99) <= 3
          ) {
            break;
          }
          const cells = splitTableRow(rowLine);
          // Righe irregolari: celle mancanti vuote, in eccesso scartate,
          // come dichiara il sottoinsieme Markdown del contratto.
          rows.push(
            Array.from({ length: header.length }, (_, c) => cells[c] ?? ""),
          );
          i += 1;
        }
        i -= 1;
        blocks.push({ type: "table", header, alignments, rows });
        continue;
      }
    }

    paragraph.push(line);
  }
  flushParagraph();
  return blocks;
}

export type InlineSegment =
  | { type: "text"; text: string }
  | { type: "code"; text: string }
  | { type: "link"; text: string; href: string; children: InlineSegment[] }
  | { type: "image"; alt: string; src: string }
  | { type: "strong" | "emphasis" | "strike"; children: InlineSegment[] };

/**
 * URL accettabile come destinazione di un link in una risposta: solo
 * http/https con host, senza credenziali incorporate (un
 * `https://sito-fidato@altro.example` inganna a colpo d'occhio).
 * Restituisce l'href normalizzato o null: nel dubbio resta testo.
 */
function safeHref(raw: string): string | null {
  let url: URL;
  try {
    url = new URL(raw);
  } catch {
    return null;
  }
  if (url.protocol !== "http:" && url.protocol !== "https:") return null;
  if (!url.hostname || url.username || url.password) return null;
  return url.href;
}

/** Punteggiatura finale di frase che non fa parte di un URL nudo. */
function trimBareUrl(raw: string): string {
  let url = raw;
  for (;;) {
    const last = url.at(-1) ?? "";
    // Anche i marcatori di enfasi: «*https://example.com*» chiude il
    // corsivo fuori dall'URL, non dentro.
    if (".,;:!?*_~".includes(last)) {
      url = url.slice(0, -1);
      continue;
    }
    // Parentesi/virgoletta di chiusura: parte dell'URL solo se bilanciata.
    const pairs: Record<string, string> = { ")": "(", "]": "[", "}": "{" };
    const open = pairs[last];
    if (open && url.split(last).length > url.split(open).length) {
      url = url.slice(0, -1);
      continue;
    }
    if ((last === "'" || last === '"' || last === "»") && url.length > 1) {
      url = url.slice(0, -1);
      continue;
    }
    return url;
  }
}

// URL Markdown con un livello di parentesi bilanciate (disambiguazioni
// tipo /wiki/Voce_(test)): senza, la forma [etichetta](url) non
// matchava e ricadeva sull'URL nudo, etichetta non cliccabile.
// Titolo Markdown facoltativo ([doc](url "Titolo")): riconosciuto e
// non mostrato, l'etichetta resta il testo visibile.
const MD_LINK =
  /^(!?)\[([^\]\n]*)\]\(\s*([^\s()<>]+(?:\([^\s()<>]*\)[^\s()<>]*)*)(?:\s+(?:"[^"\n]*"|'[^'\n]*'|\([^()\n]*\)))?\s*\)/;
const BARE_URL = /^https?:\/\/[^\s<>]+/i;
/**
 * Codice inline con run di backtick: apertura di N apici, chiusura
 * con run di esattamente N (`` ``a `b` c`` `` è un codice solo).
 * Regola CommonMark: a capo → spazio; uno spazio iniziale e finale
 * si toglie se il contenuto non è tutto spazi. Ricerca limitata,
 * oltre resta testo letterale.
 */
function matchInlineCode(
  text: string,
): { text: string; length: number } | null {
  let open = 0;
  while (text[open] === "`") open += 1;
  if (open === 0) return null;
  const limit = Math.min(text.length, open + 8000);
  let i = open;
  while (i < limit) {
    if (text[i] !== "`") { i += 1; continue; }
    let run = 0;
    while (text[i + run] === "`") run += 1;
    if (run === open) {
      let content = text.slice(open, i).replace(/\n/g, " ");
      if (!content) return null;
      if (
        content.length > 1 &&
        content.startsWith(" ") &&
        content.endsWith(" ") &&
        content.trim()
      ) {
        content = content.slice(1, -1);
      }
      return { text: content, length: i + run };
    }
    i += run;
  }
  return null;
}

/** Entità HTML comuni decodificate nel testo (mai nel codice). */
const NAMED_ENTITIES: Record<string, string> = {
  amp: "&", lt: "<", gt: ">", quot: '"', apos: "'", nbsp: "\u00a0",
  copy: "©", reg: "®", trade: "™", hellip: "…", mdash: "—",
  ndash: "–", lsquo: "‘", rsquo: "’", ldquo: "“", rdquo: "”",
  laquo: "«", raquo: "»", deg: "°", plusmn: "±", times: "×",
  divide: "÷", euro: "€", pound: "£", cent: "¢", middot: "·",
  bull: "•", dagger: "†", permil: "‰", prime: "′", Prime: "″",
  agrave: "à", egrave: "è", igrave: "ì", ograve: "ò", ugrave: "ù",
  aacute: "á", eacute: "é", iacute: "í", oacute: "ó", uacute: "ú",
  Agrave: "À", Egrave: "È", Eacute: "É", ccedil: "ç", ntilde: "ñ",
};
const ENTITY = /^&(#\d{1,7}|#[xX][0-9a-fA-F]{1,6}|[a-zA-Z][a-zA-Z0-9]{1,31});/;

function decodeEntity(raw: string): string | null {
  if (raw.startsWith("#")) {
    const code = raw[1] === "x" || raw[1] === "X"
      ? Number.parseInt(raw.slice(2), 16)
      : Number.parseInt(raw.slice(1), 10);
    if (
      !Number.isFinite(code) || code <= 0 || code > 0x10ffff ||
      (code >= 0xd800 && code <= 0xdfff)
    ) return null;
    return String.fromCodePoint(code);
  }
  return Object.hasOwn(NAMED_ENTITIES, raw) ? NAMED_ENTITIES[raw] ?? null : null;
}

/** Oltre questa profondità i marcatori restano testo (niente ricorsione libera). */
const MAX_INLINE_DEPTH = 4;
/** Enfasi più lunga di così resta testo: bound anche per lo streaming. */
const MAX_EMPHASIS_LENGTH = 4000;

type EmphasisKind = "strong" | "emphasis" | "strike" | "strong-emphasis";
interface EmphasisMarker {
  raw: string;
  kind: EmphasisKind;
}
// Dal più lungo al più corto: *** è grassetto+corsivo, non ** con un * libero.
const EMPHASIS_MARKERS: EmphasisMarker[] = [
  { raw: "***", kind: "strong-emphasis" },
  { raw: "___", kind: "strong-emphasis" },
  { raw: "**", kind: "strong" },
  { raw: "__", kind: "strong" },
  { raw: "~~", kind: "strike" },
  { raw: "*", kind: "emphasis" },
  { raw: "_", kind: "emphasis" },
];

const isWordChar = (char: string | undefined): boolean =>
  char !== undefined && /[\p{L}\p{N}_]/u.test(char);
const isDigit = (char: string | undefined): boolean =>
  char !== undefined && char >= "0" && char <= "9";

/**
 * Un marcatore può aprire enfasi solo se il contenuto inizia subito
 * (niente spazio: «2 * 3 * 4» e le voci «* testo» restano testo), se
 * non è dentro una parola con trattino basso (snake_case intatto) e
 * se un asterisco singolo non è una moltiplicazione tra cifre (2*3).
 */
function canOpenEmphasis(
  text: string,
  index: number,
  marker: EmphasisMarker,
): boolean {
  const next = text[index + marker.raw.length];
  if (next === undefined || /\s/.test(next)) return false;
  if (next === marker.raw[0]) return false;
  const prev = text[index - 1];
  if (marker.raw.startsWith("_") && isWordChar(prev)) return false;
  if (marker.raw === "*" && isDigit(prev) && isDigit(next)) return false;
  if (marker.raw === "~~" && prev === "~") return false;
  return true;
}

/**
 * Chiusura valida: contenuto non vuoto che non finisce con spazio,
 * trattino basso mai dentro una parola, asterisco singolo mai tra
 * cifre. `shifted` è la chiusura in una sequenza di tre marcatori
 * («**a *b***»): il contenuto finisce col marcatore interno.
 */
function canCloseEmphasis(
  text: string,
  closerStart: number,
  marker: EmphasisMarker,
  shifted: boolean,
): boolean {
  const prev = text[closerStart - 1];
  if (prev === undefined || /\s/.test(prev)) return false;
  if (!shifted && prev === marker.raw[0]) return false;
  const next = text[closerStart + marker.raw.length];
  if (marker.raw.startsWith("_") && isWordChar(next)) return false;
  if (marker.raw === "*" && isDigit(prev) && isDigit(next)) return false;
  return true;
}

/**
 * Indice dove inizia il marcatore di chiusura, o -1. La ricerca salta
 * codice inline, link e URL nudi (un marcatore lì dentro non chiude
 * l'enfasi fuori) e si ferma a riga vuota: l'enfasi non attraversa i
 * paragrafi. Sequenze di marcatori: una doppia dentro un corsivo
 * singolo è un grassetto annidato da saltare, una tripla chiude
 * entrambi («*a **b***», «**a *b***»).
 */
function findEmphasisCloser(
  text: string,
  contentStart: number,
  marker: EmphasisMarker,
  scanFrom = contentStart,
): number {
  const limit = Math.min(text.length, contentStart + MAX_EMPHASIS_LENGTH);
  // Ripresa da una scansione precedente senza chiusura: i candidati
  // prima di scanFrom sono già stati giudicati non validi per questo
  // marcatore (canClose non dipende dall'apertura). -3 per le sequenze
  // a cavallo del confine.
  let i = Math.max(contentStart, scanFrom - 3);
  while (i < limit) {
    const char = text[i] ?? "";
    if (char === "\n" && text[i + 1] === "\n") return -1;
    if (char === "\\" && i + 1 < text.length) {
      i += 2;
      continue;
    }
    if (char === "`") {
      const code = matchInlineCode(text.slice(i, limit));
      if (code) {
        i += code.length;
        continue;
      }
    }
    if (char === "[" || (char === "!" && text[i + 1] === "[")) {
      const link = MD_LINK.exec(text.slice(i, limit));
      if (link) {
        i += link[0].length;
        continue;
      }
    }
    if (char === "h" || char === "H") {
      const bare = BARE_URL.exec(text.slice(i, limit));
      if (bare) {
        i += trimBareUrl(bare[0]).length;
        continue;
      }
    }
    if (char !== marker.raw[0]) {
      i += 1;
      continue;
    }
    // Sequenza di marcatori uguali: la lunghezza decide il ruolo.
    let run = 1;
    while (text[i + run] === char) run += 1;
    const wanted = marker.raw.length;
    let closerStart = -1;
    let shifted = false;
    if (run === wanted) {
      closerStart = i;
    } else if (run === 3 && wanted < 3) {
      // Tripla: chiude prima l'enfasi interna, poi questa.
      closerStart = i + (3 - wanted);
      shifted = true;
    }
    if (
      closerStart > contentStart &&
      canCloseEmphasis(text, closerStart, marker, shifted)
    ) {
      return closerStart;
    }
    i += run;
  }
  return -1;
}

function parseInline(
  text: string,
  depth: number,
  allowLinks: boolean,
): InlineSegment[] {
  const segments: InlineSegment[] = [];
  let plain = "";
  const flushPlain = () => {
    if (plain) segments.push({ type: "text", text: plain });
    plain = "";
  };
  let i = 0;
  // Marcatori già risultati senza chiusura fino a fine paragrafo:
  // ricercarli a ogni occorrenza è quadratico («*x *x *x…»).
  const scannedUntil = new Map<string, number>();
  while (i < text.length) {
    const char = text[i] ?? "";
    // slice solo dove serve un regex ancorato: su testo piano lungo
    // costava O(n^2) a ogni render.
    const rest = "\\`[!hH*_~&".includes(char) ? text.slice(i) : "";

    // Sfuggita Markdown della punteggiatura ASCII: \* è un asterisco
    // letterale, \# non è un titolo, 1\. non è un elenco.
    if (
      char === "\\" &&
      "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~".includes(text[i + 1] ?? "")
    ) {
      // \![alt](url): letterale per intero, altrimenti il resto
      // diventerebbe un link cliccabile con etichetta alt.
      if (text[i + 1] === "!") {
        const image = MD_LINK.exec(text.slice(i + 1));
        if (image) {
          plain += image[0];
          i += 1 + image[0].length;
          continue;
        }
      }
      plain += text[i + 1];
      i += 2;
      continue;
    }

    if (char === "&") {
      const entity = ENTITY.exec(rest);
      const decoded = entity ? decodeEntity(entity[1] ?? "") : null;
      if (entity && decoded !== null) {
        plain += decoded;
        i += entity[0].length;
        continue;
      }
    }

    if (char === "`") {
      const code = matchInlineCode(rest);
      if (code) {
        flushPlain();
        segments.push({ type: "code", text: code.text });
        i += code.length;
        continue;
      }
    }

    if (allowLinks && (char === "[" || (char === "!" && text[i + 1] === "["))) {
      const link = MD_LINK.exec(rest);
      if (link) {
        const [whole, bang, label, mdUrl] = link;
        if (bang && mdUrl) {
          // Immagine: solo http/https verificati come i link; il
          // segnaposto mostra descrizione e dominio e la rete parte
          // solo al clic (niente caricamento automatico da host terzi).
          const src = safeHref(mdUrl);
          if (src) {
            flushPlain();
            segments.push({ type: "image", alt: (label ?? "").trim(), src });
            i += whole.length;
            continue;
          }
        }
        const href =
          !bang && label?.trim() && mdUrl ? safeHref(mdUrl) : null;
        if (href && label) {
          // L'etichetta può contenere enfasi/codice, mai altri link.
          const children = parseInline(label, depth + 1, false);
          const visible = children.map(inlineSegmentVisibleText).join("");
          if (visible.trim()) {
            flushPlain();
            segments.push({ type: "link", text: visible, href, children });
            i += whole.length;
            continue;
          }
        }
        // Destinazione non sicura: letterale per intero,
        // così l'URL dentro non diventa cliccabile da solo.
        plain += whole;
        i += whole.length;
        continue;
      }
    }

    if (allowLinks && (char === "h" || char === "H")) {
      const bare = BARE_URL.exec(rest);
      if (bare) {
        const trimmed = trimBareUrl(bare[0]);
        const href =
          trimmed.length > "https://".length ? safeHref(trimmed) : null;
        if (href) {
          flushPlain();
          segments.push({
            type: "link",
            text: trimmed,
            href,
            children: [{ type: "text", text: trimmed }],
          });
          i += trimmed.length;
          continue;
        }
      }
    }

    if (depth < MAX_INLINE_DEPTH && "*_~".includes(char)) {
      const marker = EMPHASIS_MARKERS.find((candidate) =>
        rest.startsWith(candidate.raw),
      );
      if (marker && canOpenEmphasis(text, i, marker)) {
        const contentStart = i + marker.raw.length;
        const closer = findEmphasisCloser(
          text,
          contentStart,
          marker,
          scannedUntil.get(marker.raw) ?? contentStart,
        );
        if (closer < 0) {
          const paragraphEnd = text.indexOf("\n\n", contentStart);
          const scanned = Math.min(
            paragraphEnd === -1 ? text.length : paragraphEnd,
            contentStart + MAX_EMPHASIS_LENGTH,
          );
          if (scanned > (scannedUntil.get(marker.raw) ?? -1)) {
            scannedUntil.set(marker.raw, scanned);
          }
        }
        if (closer > contentStart) {
          const children = parseInline(
            text.slice(contentStart, closer),
            depth + 1,
            allowLinks,
          );
          flushPlain();
          if (marker.kind === "strong-emphasis") {
            segments.push({
              type: "strong",
              children: [{ type: "emphasis", children }],
            });
          } else {
            segments.push({ type: marker.kind, children });
          }
          i = closer + marker.raw.length;
          continue;
        }
        // Aperto ma non chiuso (anche in streaming parziale): letterale
        // per intero, così «**aperto e *corsivo*» non si reinterpreta
        // come corsivo dal secondo asterisco.
        plain += marker.raw;
        i += marker.raw.length;
        continue;
      }
      // Marcatore non valido qui (spazio dopo, snake_case, moltiplicazione):
      // letterale un carattere alla volta.
      plain += char;
      i += 1;
      continue;
    }

    plain += char;
    i += 1;
  }
  flushPlain();
  return segments;
}

/**
 * Segmenti inline sicuri (pattern risposte Hermes/DeepSeek, riscritto
 * da zero): codice inline, link Markdown `[etichetta](url)`, URL nudi
 * http/https ed enfasi prudente — `**grassetto**`/`__grassetto__`,
 * `*corsivo*`/`_corsivo_`, `~~barrato~~`, annidabile
 * (`**grassetto con *corsivo***`, link dentro enfasi ed enfasi
 * nell'etichetta link) e immagini Markdown `![descrizione](url)`
 * http/https come segnaposto da caricare su clic. Regole: marcatori
 * non chiusi o vuoti restano testo letterale, niente enfasi dentro
 * parole con trattino basso (snake_case), asterischi di
 * moltiplicazione («2 * 3 * 4», 2*3) intatti, niente enfasi dentro il
 * codice inline, profondità e lunghezza massime dichiarate. Schemi
 * diversi (javascript:, data:, file:), URL relativi o con credenziali
 * restano testo letterale, così a schermo, in «Trova» e nella lettura
 * vocale si vede la stessa cosa.
 */
const inlineCache = new Map<string, InlineSegment[]>();

export function parseInlineSegments(text: string): InlineSegment[] {
  const cached = inlineCache.get(text);
  if (cached) return cached;
  const segments = parseInline(text, 0, true);
  if (inlineCache.size >= 256) {
    const oldest = inlineCache.keys().next().value;
    if (oldest !== undefined) inlineCache.delete(oldest);
  }
  inlineCache.set(text, segments);
  return segments;
}

/**
 * Suffisso visibile di un link con etichetta: il dominio tra parentesi,
 * così la destinazione si giudica prima del clic. Vuoto per gli URL nudi
 * (il dominio è già nel testo) e per le etichette uguali all'href.
 */
export function linkHostSuffix(
  segment: Extract<InlineSegment, { type: "link" }>,
): string {
  // URL nudo: href normalizzato con «/» finale, testo senza.
  if (
    segment.text === segment.href ||
    `${segment.text}/` === segment.href
  )
    return "";
  try {
    const host = new URL(segment.href).hostname;
    return host ? ` (${host})` : "";
  } catch {
    return "";
  }
}

/** Descrizione mostrata nel segnaposto immagine (alt, o dichiarato assente). */
export function imageDescription(
  segment: Extract<InlineSegment, { type: "image" }>,
): string {
  return segment.alt || "Immagine senza descrizione";
}

/** Dominio dell'immagine tra parentesi: si giudica prima del caricamento. */
export function imageHostSuffix(
  segment: Extract<InlineSegment, { type: "image" }>,
): string {
  try {
    const host = new URL(segment.src).hostname;
    return host ? ` (${host})` : "";
  } catch {
    return "";
  }
}

/** Testo di un segmento come si vede a schermo (link: etichetta+dominio). */
export function inlineSegmentVisibleText(segment: InlineSegment): string {
  switch (segment.type) {
    case "link":
      return segment.text + linkHostSuffix(segment);
    case "image":
      return imageDescription(segment) + imageHostSuffix(segment);
    case "strong":
    case "emphasis":
    case "strike":
      return segment.children.map(inlineSegmentVisibleText).join("");
    default:
      return segment.text;
  }
}

/** Testo inline effettivamente visibile: etichette link, non gli URL. */
export function visibleInlineText(text: string): string {
  return parseInlineSegments(text).map(inlineSegmentVisibleText).join("");
}

function visibleListText(block: ListBlock): string {
  return block.items
    .map((item) =>
      [
        visibleInlineText(item.text),
        ...(item.children ?? []).map(visibleListText),
      ].join("\n"),
    )
    .join("\n");
}

export function visibleMessageText(blocks: MessageBlock[]): string {
  return blocks
    .map((block) => {
      switch (block.type) {
        case "code":
          // L'etichetta linguaggio (o «Codice») si vede a schermo:
          // Trova e ricerca palette devono trovarla.
          return `${block.language ?? "Codice"}\n${block.code}`;
        case "list":
          return visibleListText(block);
        case "quote":
          return block.paragraphs.map(visibleInlineText).join("\n");
        case "rule":
          return "";
        case "table":
          return [block.header, ...block.rows]
            .map((row) => row.map(visibleInlineText).join(" "))
            .join("\n");
        default:
          return visibleInlineText(block.text);
      }
    })
    .join("\n");
}
