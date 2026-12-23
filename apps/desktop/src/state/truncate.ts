/**
 * Troncamento per grafemi: tagliare per unità UTF-16 spezza emoji e
 * sequenze ZWJ/bandiere, mostrando «�» nelle anteprime e negli
 * aria-label. Intl.Segmenter è disponibile nei browser moderni; senza,
 * si ripiega sui code point (mai metà coppia surrogata).
 */

interface GraphemeSegmenter {
  segment(input: string): Iterable<{ segment: string }>;
}

const segmenter: GraphemeSegmenter | null = (() => {
  const Segmenter = (
    Intl as unknown as {
      Segmenter?: new (
        locale: string,
        options: { granularity: string },
      ) => GraphemeSegmenter;
    }
  ).Segmenter;
  return Segmenter ? new Segmenter("it", { granularity: "grapheme" }) : null;
})();

export function graphemes(text: string): string[] {
  if (segmenter) return [...segmenter.segment(text)].map((part) => part.segment);
  return [...text];
}

/** Tronca a `max` grafemi aggiungendo ellissi se il testo è più lungo. */
export function truncateGraphemes(text: string, max: number): string {
  const parts = graphemes(text);
  if (parts.length <= max) return text;
  return `${parts.slice(0, Math.max(max - 1, 0)).join("").trimEnd()}…`;
}

/**
 * Tetto in unità UTF-16 (limite composer) senza spezzare una coppia
 * surrogata a cavallo del limite: l'emoji tagliata sparisce invece di
 * diventare «�» nella bozza.
 */
export function capTextUnits(text: string, max: number): string {
  if (text.length <= max) return text;
  const sliced = text.slice(0, max);
  const last = sliced.charCodeAt(sliced.length - 1);
  return last >= 0xd800 && last <= 0xdbff ? sliced.slice(0, -1) : sliced;
}
