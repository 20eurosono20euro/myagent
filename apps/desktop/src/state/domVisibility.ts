/**
 * Un elemento è visibile se né lui né un antenato sono nascosti da CSS
 * (display/visibility). Serve al ripristino del focus: un opener
 * diventato nascosto dopo un resize non deve ricevere il focus.
 * Niente getClientRects: senza layout (test) darebbe sempre vuoto.
 */
export function isElementVisible(element: HTMLElement): boolean {
  let current: HTMLElement | null = element;
  while (current) {
    const style = window.getComputedStyle(current);
    if (style.display === "none" || style.visibility === "hidden") {
      return false;
    }
    current = current.parentElement;
  }
  return true;
}
