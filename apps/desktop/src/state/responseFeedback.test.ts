import { describe, expect, it } from "vitest";
import {
  parseResponseFeedback,
  toggleResponseFeedback,
} from "./responseFeedback";

describe("parseResponseFeedback", () => {
  it("accetta solo utile/non-utile con id plausibili", () => {
    expect(
      parseResponseFeedback(
        JSON.stringify({ a: "utile", b: "non-utile", c: "boh", "": "utile" }),
      ),
    ).toEqual({ a: "utile", b: "non-utile" });
  });

  it("scarta JSON rotto e forme non mappa", () => {
    expect(parseResponseFeedback("{rotto")).toEqual({});
    expect(parseResponseFeedback('["utile"]')).toEqual({});
    expect(parseResponseFeedback(null)).toEqual({});
  });
});

describe("toggleResponseFeedback", () => {
  it("imposta, sostituisce con l'opposto e rimuove ricliccando", () => {
    const one = toggleResponseFeedback({}, "m1", "utile");
    expect(one).toEqual({ m1: "utile" });
    const two = toggleResponseFeedback(one, "m1", "non-utile");
    expect(two).toEqual({ m1: "non-utile" });
    expect(toggleResponseFeedback(two, "m1", "non-utile")).toEqual({});
  });

  it("id «__proto__» salvabile come gli altri", () => {
    const parsed = parseResponseFeedback('{"__proto__":"utile"}');
    expect(parsed["__proto__"]).toBe("utile");
    expect(toggleResponseFeedback({}, "__proto__", "utile")["__proto__"]).toBe("utile");
    expect(toggleResponseFeedback(parsed, "__proto__", "utile")["__proto__"]).toBeUndefined();
  });

  it("non muta la mappa originale", () => {
    const before = { m1: "utile" as const };
    toggleResponseFeedback(before, "m2", "utile");
    expect(before).toEqual({ m1: "utile" });
  });
});
