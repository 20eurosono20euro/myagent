/**
 * Lettura ad alta voce locale (pattern azioni DeepSeek): il testo della
 * risposta va alla sintesi vocale del sistema, senza backend né rete.
 * Qui solo la preparazione pura del testo: via la formattazione inline
 * (codice, link, enfasi) e frasi spezzate in pezzi brevi, perché alcune
 * sintesi si fermano sulle frasi molto lunghe.
 */

import {
  parseInlineSegments,
  parseMessageBlocks,
  type InlineSegment,
  type ListBlock,
} from "./messageBlocks";

const MAX_CHUNK = 180;

/**
 * Inline per la voce, stesso parser dello schermo: il codice si legge,
 * un link con etichetta si annuncia con il dominio, un URL nudo diventa
 * «link a dominio» invece di una sequenza di slash e parametri.
 */
function speechSegments(segments: InlineSegment[]): string {
  return segments
    .map((segment) => {
      switch (segment.type) {
        case "strong":
        case "emphasis":
        case "strike":
          // Enfasi riconosciuta: si legge il testo, mai i marcatori.
          return speechSegments(segment.children);
        case "link": {
          let host = "";
          try {
            host = new URL(segment.href).hostname;
          } catch {
            host = "";
          }
          if (!host) return speechSegments(segment.children);
          return segment.text === segment.href
            ? `link a ${host}`
            : `${speechSegments(segment.children)} (link a ${host})`;
        }
        case "image": {
          let host = "";
          try {
            host = new URL(segment.src).hostname;
          } catch {
            host = "";
          }
          const alt = segment.alt.replace(/[*_~`]/g, "").trim();
          const what = alt ? `immagine: ${alt}` : "immagine senza descrizione";
          return host ? `${what} (da ${host})` : what;
        }
        default:
          return segment.text;
      }
    })
    .join("");
}

function speechInline(text: string): string {
  return speechSegments(parseInlineSegments(text));
}

/** Elenco anche annidato: voce padre poi sotto-voci, stesso ordine a schermo. */
function speechList(block: ListBlock): string {
  return block.items
    .map((item) =>
      [
        item.checked === null
          ? speechInline(item.text)
          : `${item.checked ? "completata" : "da fare"}: ${speechInline(item.text)}`,
        ...(item.children ?? []).map(speechList),
      ]
        .filter(Boolean)
        .join(". "),
    )
    .join(". ");
}

export function speechText(text: string): string {
  // Stesso parser dei blocchi a schermo: recinzioni ~~~, lunghe o senza
  // chiusura (streaming) sono codice anche per la voce, non testo da
  // leggere per intero con linguaggio incluso.
  const fromBlocks = parseMessageBlocks(text)
    .map((block) =>
      block.type === "code"
        ? " blocco di codice. "
        : block.type === "list"
          ? speechList(block)
          : block.type === "quote"
            ? `citazione: ${block.paragraphs.map(speechInline).join(". ")}.`
            : block.type === "rule"
              ? ""
              : block.type === "table"
                ? `tabella: ${[block.header, ...block.rows]
                    .map((row) => row.map(speechInline).join(", "))
                    .join(". ")}.`
                : speechInline(block.text),
    )
    .join("\n");
  return fromBlocks
    // Separatore orizzontale su riga propria.
    .replace(/^\s*([-*_])(\s*\1){2,}\s*$/gm, " ")
    // Titoli e citazioni Markdown a inizio riga.
    .replace(/^#{1,6}\s+/gm, "")
    .replace(/^>\s?/gm, "")
    // L'enfasi la toglie già il parser inline (stesse regole dello
    // schermo: snake_case e marcatori non chiusi restano letterali).
    // Qui resta solo la moltiplicazione tra cifre, letta «per».
    .replace(/(\d)\s*\*\s*(\d)/g, "$1 per $2")
    .replace(/\s+/g, " ")
    .trim();
}

export function speechChunks(text: string): string[] {
  const clean = speechText(text);
  if (!clean) return [];
  // Il punto dei decimali (3.14) non è fine frase: protetto durante lo
  // spezzamento e ripristinato nei pezzi finali.
  const guarded = clean.replace(/(\d)\.(\d)/g, "$1\u0001$2");
  const sentences =
    guarded.match(/[^.!?…]+[.!?…]+["»)]?\s*|[^.!?…]+$/g) ?? [guarded];
  const chunks: string[] = [];
  let current = "";
  for (const sentence of sentences) {
    const piece = sentence.trim();
    if (!piece) continue;
    if (piece.length > MAX_CHUNK) {
      if (current) chunks.push(current);
      current = "";
      // Frase lunghissima senza punteggiatura: spezza sulle parole.
      let rest = piece;
      while (rest.length > MAX_CHUNK) {
        const cut = rest.lastIndexOf(" ", MAX_CHUNK);
        const at = cut > 40 ? cut : MAX_CHUNK;
        chunks.push(rest.slice(0, at).trim());
        rest = rest.slice(at).trim();
      }
      if (rest) current = rest;
      continue;
    }
    if (current && current.length + 1 + piece.length > MAX_CHUNK) {
      chunks.push(current);
      current = piece;
    } else {
      current = current ? `${current} ${piece}` : piece;
    }
  }
  if (current) chunks.push(current);
  return chunks.map((chunk) => chunk.replace(/\u0001/g, "."));
}
