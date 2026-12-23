import { describe, expect, it } from "vitest";
import {
  countOccurrences,
  findOccurrences,
  splitByQuery,
} from "./findInConversation";

describe("findInConversation", () => {
  it("finds occurrences ignoring case and accents", () => {
    expect(findOccurrences("Utilizzo e utilizzo", "utilizzo")).toEqual([0, 11]);
    expect(countOccurrences("perché Perché", "perche")).toBe(2);
  });

  it("returns nothing for a blank query or no match", () => {
    expect(findOccurrences("testo", "  ")).toEqual([]);
    expect(countOccurrences("testo", "altro")).toBe(0);
  });

  it("trova accenti decomposti in query e testo", () => {
    // Query con accento combinante U+0301, testo precomposto e viceversa.
    expect(countOccurrences("perché", "perche\u0301")).toBe(1);
    expect(countOccurrences("perche\u0301", "perché")).toBe(1);
    expect(splitByQuery("perché sì", "perche\u0301")).toEqual([
      { text: "perché", match: true },
      { text: " sì", match: false },
    ]);
  });

  it("evidenzia giusto dopo emoji e cercando l'emoji stessa", () => {
    // Coppie surrogate: gli indici UTF-16 non devono spostare il match.
    expect(splitByQuery("😀 utilizzo ok", "utilizzo")).toEqual([
      { text: "😀 ", match: false },
      { text: "utilizzo", match: true },
      { text: " ok", match: false },
    ]);
    expect(splitByQuery("😀 ok", "😀")).toEqual([
      { text: "😀", match: true },
      { text: " ok", match: false },
    ]);
  });

  it("include l'accento decomposto nel segmento evidenziato", () => {
    // «perché» con accento combinante: il mark deve coprirlo, senza
    // lasciare un carattere combinante orfano nel segmento dopo.
    expect(splitByQuery("perché ok", "perche")).toEqual([
      { text: "perché", match: true },
      { text: " ok", match: false },
    ]);
  });

  it("does not overlap occurrences", () => {
    expect(findOccurrences("aaa", "aa")).toEqual([0]);
  });

  it("splits text into plain and matching segments", () => {
    expect(splitByQuery("uno due uno", "uno")).toEqual([
      { text: "uno", match: true },
      { text: " due ", match: false },
      { text: "uno", match: true },
    ]);
    expect(splitByQuery("uno", "")).toEqual([{ text: "uno", match: false }]);
  });
});
