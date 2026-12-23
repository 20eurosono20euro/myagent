import { describe, expect, it } from "vitest";
import { conversationsStatusLabel } from "./statusBar";

describe("conversationsStatusLabel", () => {
  it("marca sempre gli esempi come tali, singolare e plurale", () => {
    expect(conversationsStatusLabel("esempio", 1)).toBe(
      "1 conversazione di esempio",
    );
    expect(conversationsStatusLabel("esempio", 3)).toBe(
      "3 conversazioni di esempio",
    );
  });

  it("con dati reali conta senza marcatore esempio", () => {
    expect(conversationsStatusLabel("live", 1)).toBe("1 conversazione");
    expect(conversationsStatusLabel("live", 12)).toBe("12 conversazioni");
    // Conteggio ignoto (live non ancora letto): dichiarato, non zero.
    expect(conversationsStatusLabel("live", null)).toBe(
      "Conversazioni: conteggio non disponibile",
    );
  });

  it("senza sorgente dichiara il vuoto invece di un conteggio", () => {
    expect(conversationsStatusLabel("vuoto", 0)).toBe("Nessuna conversazione");
    // Anche se un conteggio residuo arrivasse, senza sorgente non si mostra.
    expect(conversationsStatusLabel("vuoto", 5)).toBe("Nessuna conversazione");
  });
});
