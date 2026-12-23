/**
 * Trova nella conversazione: ricerca locale nel testo dei messaggi già
 * caricati (nessun backend coinvolto). Confronto senza distinzione di
 * maiuscole e accenti, come la ricerca della palette: «utilizzo» trova
 * «Utilizzo», «perche» trova «perché» (anche con accento decomposto
 * nella query o nel testo).
 */

export interface TextSegment {
  text: string;
  match: boolean;
}

interface Normalized {
  text: string;
  /** Per ogni carattere normalizzato: inizio/fine nel testo originale. */
  starts: number[];
  ends: number[];
}

function normalizeWithMap(value: string): Normalized {
  let text = "";
  const starts: number[] = [];
  const ends: number[] = [];
  let offset = 0;
  for (const char of value) {
    const stripped = char
      .normalize("NFD")
      .replace(/[̀-ͯ]/g, "")
      .toLowerCase();
    if (!stripped && ends.length > 0) {
      // Carattere combinante (accento decomposto): appartiene alla
      // lettera precedente, quindi allunga la sua fine invece di
      // restare fuori dall'evidenziazione come orfano.
      ends[ends.length - 1] = offset + char.length;
    }
    for (const piece of stripped) {
      text += piece;
      // Una voce per unità UTF-16: indexOf lavora su quelle, e con
      // emoji/caratteri astrali (coppie surrogate) una voce per code
      // point disallineava l'evidenziazione.
      for (let unit = 0; unit < piece.length; unit += 1) {
        starts.push(offset);
        ends.push(offset + char.length);
      }
    }
    offset += char.length;
  }
  return { text, starts, ends };
}

function normalizeQuery(query: string): string {
  return normalizeWithMap(query.trim()).text;
}

/** Intervalli [inizio, fine) non sovrapposti nel testo originale. */
function findRanges(text: string, query: string): Array<[number, number]> {
  const needle = normalizeQuery(query);
  if (!needle) return [];
  const haystack = normalizeWithMap(text);
  const ranges: Array<[number, number]> = [];
  let from = 0;
  for (;;) {
    const index = haystack.text.indexOf(needle, from);
    if (index === -1) return ranges;
    ranges.push([
      haystack.starts[index] ?? index,
      haystack.ends[index + needle.length - 1] ?? index + needle.length,
    ]);
    from = index + needle.length;
  }
}

/** Indici di inizio di ogni occorrenza non sovrapposta della query. */
export function findOccurrences(text: string, query: string): number[] {
  return findRanges(text, query).map(([start]) => start);
}

export function countOccurrences(text: string, query: string): number {
  return findRanges(text, query).length;
}

/** Spezza il testo in segmenti, marcando quelli che corrispondono. */
export function splitByQuery(text: string, query: string): TextSegment[] {
  const ranges = findRanges(text, query);
  if (ranges.length === 0) return [{ text, match: false }];
  const segments: TextSegment[] = [];
  let cursor = 0;
  for (const [start, end] of ranges) {
    if (start > cursor) {
      segments.push({ text: text.slice(cursor, start), match: false });
    }
    segments.push({ text: text.slice(start, end), match: true });
    cursor = end;
  }
  if (cursor < text.length) {
    segments.push({ text: text.slice(cursor), match: false });
  }
  return segments;
}
