import { describe, expect, it } from "vitest";
import {
  conversationSummaryLabel,
  countWords,
} from "./conversationSummary";

describe("countWords", () => {
  it("conta le parole del testo visibile, non la punteggiatura", () => {
    expect(countWords("Collega Utilizzo al server.")).toBe(4);
    expect(countWords("l'endpoint /usage/summary — 200 OK!")).toBe(5);
    expect(countWords("")).toBe(0);
    expect(countWords("… — ·")).toBe(0);
  });
});

describe("conversationSummaryLabel", () => {
  it("dichiara messaggi caricati, parole e azioni con raggruppamento", () => {
    expect(
      conversationSummaryLabel({
        messageCount: 10,
        wordCount: 1234,
        actionCount: 2,
        example: true,
      }),
    ).toBe("10 messaggi caricati · circa 1.234 parole · 2 azioni · esempio");
  });

  it("singolari corretti e azioni assenti omesse", () => {
    expect(
      conversationSummaryLabel({
        messageCount: 1,
        wordCount: 1,
        actionCount: 0,
        example: false,
      }),
    ).toBe("1 messaggio caricato · circa 1 parola");
    expect(
      conversationSummaryLabel({
        messageCount: 0,
        wordCount: 0,
        actionCount: 1,
        example: false,
      }),
    ).toBe("0 messaggi caricati · circa 0 parole · 1 azione");
  });
});
