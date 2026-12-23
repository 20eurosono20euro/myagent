import type { KeyboardEvent } from "react";

/**
 * Tastiera per gruppi a scelta singola (role=radiogroup/radio):
 * frecce spostano selezione e focus con wrap, Home/End agli estremi.
 * I pulsanti del gruppo devono avere role="radio" e roving tabindex
 * (tabIndex 0 solo sull'opzione selezionata).
 */
export function handleRadioGroupKeyDown(
  event: KeyboardEvent<HTMLElement>,
): void {
  const keys = ["ArrowRight", "ArrowDown", "ArrowLeft", "ArrowUp", "Home", "End"];
  if (!keys.includes(event.key)) return;
  // Scorciatoie con modificatori e composizione IME non sono del gruppo.
  if (event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return;
  if (event.nativeEvent.isComposing) return;
  const radios = Array.from(
    event.currentTarget.querySelectorAll<HTMLElement>('[role="radio"]'),
  ).filter((radio) => !radio.hasAttribute("disabled"));
  if (radios.length === 0) return;
  const current = radios.indexOf(document.activeElement as HTMLElement);
  if (current === -1) return;
  event.preventDefault();
  const next =
    event.key === "Home"
      ? 0
      : event.key === "End"
        ? radios.length - 1
        : event.key === "ArrowRight" || event.key === "ArrowDown"
          ? (current + 1) % radios.length
          : (current - 1 + radios.length) % radios.length;
  radios[next]?.focus();
  radios[next]?.click();
}
