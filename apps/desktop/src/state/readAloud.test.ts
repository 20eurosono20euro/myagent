import { describe, expect, it } from "vitest";
import { speechChunks, speechText } from "./readAloud";

describe("speechText", () => {
  it("annuncia lo stato delle liste di controllo", () => {
    expect(speechText("- [x] fatto\n- [ ] da fare\n- normale")).toBe(
      "completata: fatto. da fare: da fare. normale",
    );
  });

  it("legge le sotto-voci dopo la voce padre, con il loro stato", () => {
    expect(speechText("- padre\n  - [ ] figlio\n- secondo")).toBe(
      "padre. da fare: figlio. secondo",
    );
  });

  it("toglie formattazione inline e annuncia i link col dominio", () => {
    expect(speechText("Vedi `pnpm verify` e [la guida](https://example.it).")).toBe(
      "Vedi pnpm verify e la guida (link a example.it).",
    );
    expect(speechText("Ecco ![il grafico](https://example.it/a.png) qui.")).toBe(
      "Ecco immagine: il grafico (da example.it) qui.",
    );
    expect(speechText("Fonte https://example.it/a?x=1, fine.")).toBe(
      "Fonte link a example.it, fine.",
    );
    // Dentro il codice inline l'URL resta letterale anche per la voce.
    expect(speechText("Usa `https://example.it` così.")).toBe(
      "Usa https://example.it così.",
    );
  });

  it("preserva identificatori, moltiplicazioni ed enfasi", () => {
    expect(
      speechText("Apri file_name.py, calcola 2*3 e leggi **questo** e _quello_."),
    ).toBe("Apri file_name.py, calcola 2 per 3 e leggi questo e quello.");
    expect(speechText("## Titolo\n> testo citato")).toBe(
      "Titolo citazione: testo citato.",
    );
    // Il separatore orizzontale non si legge.
    expect(speechText("Prima.\n\n---\n\nDopo.")).toBe("Prima. Dopo.");
  });

  it("enfasi annidata e barrato senza marcatori, non chiusi letterali", () => {
    expect(
      speechText("**grassetto con *corsivo*** e ~~barrato~~, ma **aperto resta."),
    ).toBe("grassetto con corsivo e barrato, ma **aperto resta.");
  });

  it("non legge recinzioni ~~~ o senza chiusura", () => {
    expect(speechText("Prima.\n~~~py\nprint(1)\n~~~\nDopo.")).toBe(
      "Prima. blocco di codice. Dopo.",
    );
    expect(speechText("Prima.\n```ts\nconst x = 1;")).toBe(
      "Prima. blocco di codice.",
    );
  });

  it("non legge i blocchi di codice", () => {
    expect(speechText("Prima.\n```ts\nconst x = 1;\n```\nDopo.")).toBe(
      "Prima. blocco di codice. Dopo.",
    );
  });
});

describe("speechChunks", () => {
  it("testo vuoto o solo formattazione: nessun pezzo", () => {
    expect(speechChunks("")).toEqual([]);
    expect(speechChunks("***")).toEqual([]);
  });

  it("non spezza i decimali a fine frase", () => {
    expect(speechChunks("Vale 3.14 circa. Poi si vedrà.")).toEqual([
      "Vale 3.14 circa. Poi si vedrà.",
    ]);
  });

  it("raggruppa le frasi corte in un pezzo solo", () => {
    expect(speechChunks("Uno. Due! Tre?")).toEqual(["Uno. Due! Tre?"]);
  });

  it("spezza i testi lunghi restando sotto il limite", () => {
    const long = Array.from({ length: 30 }, (_, i) => `Frase numero ${i} con qualche parola in più.`).join(" ");
    const chunks = speechChunks(long);
    expect(chunks.length).toBeGreaterThan(1);
    for (const chunk of chunks) expect(chunk.length).toBeLessThanOrEqual(180);
    expect(chunks.join(" ")).toBe(long);
  });

  it("spezza anche una frase senza punteggiatura", () => {
    const long = Array.from({ length: 80 }, () => "parola").join(" ");
    const chunks = speechChunks(long);
    expect(chunks.length).toBeGreaterThan(1);
    for (const chunk of chunks) expect(chunk.length).toBeLessThanOrEqual(180);
  });
});
