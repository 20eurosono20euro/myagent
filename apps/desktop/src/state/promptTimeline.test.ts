import { describe, expect, it } from "vitest";
import {
  activePromptIndex,
  promptMarkers,
  promptPreview,
  showPromptTimeline,
} from "./promptTimeline";

const messages = [
  { id: "u1", role: "user" as const, text: "Primo prompt" },
  { id: "a1", role: "assistant" as const, text: "Risposta" },
  { id: "u2", role: "user" as const, text: "Secondo\nprompt  con   spazi" },
  { id: "a2", role: "assistant" as const, text: "Altra risposta" },
  { id: "u3", role: "user" as const, text: "Terzo prompt" },
];

describe("prompt timeline", () => {
  it("crea un marker per ogni messaggio utente, in ordine", () => {
    expect(promptMarkers(messages)).toEqual([
      { id: "u1", index: 1, preview: "Primo prompt" },
      { id: "u2", index: 2, preview: "Secondo prompt con spazi" },
      { id: "u3", index: 3, preview: "Terzo prompt" },
    ]);
  });

  it("anteprima senza Markdown grezzo", () => {
    expect(
      promptPreview("**Importante** vedi [doc](https://example.com/x)"),
    ).toBe("Importante vedi doc (example.com)");
  });

  it("mostra la rail solo da tre prompt in su", () => {
    expect(showPromptTimeline(messages)).toBe(true);
    expect(showPromptTimeline(messages.slice(0, 3))).toBe(false);
    expect(showPromptTimeline([])).toBe(false);
  });

  it("tronca le anteprime lunghe con ellissi", () => {
    const preview = promptPreview(`  ${"parola ".repeat(30)}`);
    expect(preview.length).toBeLessThanOrEqual(64);
    expect(preview.endsWith("…")).toBe(true);
    expect(promptPreview("  breve  ")).toBe("breve");
  });

  it("sceglie il prompt attivo dalla posizione di scroll", () => {
    const offsets = [0, 400, 900];
    // Linea di lettura a un terzo del viewport (600px -> +200).
    expect(activePromptIndex(offsets, 0, 600)).toBe(0);
    expect(activePromptIndex(offsets, 250, 600)).toBe(1);
    expect(activePromptIndex(offsets, 1000, 600)).toBe(2);
    // Prima del primo prompt resta attivo il primo; nessun prompt -> -1.
    expect(activePromptIndex([300, 800], 0, 600)).toBe(0);
    expect(activePromptIndex([], 0, 600)).toBe(-1);
  });
});
