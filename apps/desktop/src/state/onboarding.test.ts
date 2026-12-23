import { describe, expect, it } from "vitest";
import { parseGuideDismissed } from "./onboarding";

describe("parseGuideDismissed", () => {
  it("nasconde la guida solo con il valore esplicito", () => {
    expect(parseGuideDismissed("nascosta")).toBe(true);
  });

  it("mostra la guida senza chiave o con valori ignoti", () => {
    expect(parseGuideDismissed(null)).toBe(false);
    expect(parseGuideDismissed("")).toBe(false);
    expect(parseGuideDismissed("vista")).toBe(false);
    expect(parseGuideDismissed('{"dismissed":true}')).toBe(false);
  });
});
