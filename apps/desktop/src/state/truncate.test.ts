import { describe, expect, it } from "vitest";
import { capTextUnits, truncateGraphemes } from "./truncate";

describe("truncateGraphemes", () => {
  it("lascia intatto il testo entro il limite", () => {
    expect(truncateGraphemes("ciao", 10)).toBe("ciao");
  });

  it("non spezza emoji, sequenze ZWJ né bandiere", () => {
    const family = "👨‍👩‍👧‍👦";
    const flag = "🇮🇹";
    const text = `${"a".repeat(9)}${family}${flag}fine`;
    const cut = truncateGraphemes(text, 11);
    expect(cut).toBe(`${"a".repeat(9)}${family}…`);
    expect(cut).not.toContain("�");
    expect(truncateGraphemes(`${flag}${flag}${flag}`, 2)).toBe(`${flag}…`);
  });
  it("capTextUnits non lascia mezze coppie surrogate", () => {
    const text = `${"a".repeat(3999)}😀fine`;
    expect(capTextUnits(text, 4000)).toBe("a".repeat(3999));
    expect(capTextUnits(text, 4001)).toBe(`${"a".repeat(3999)}😀`);
    expect(capTextUnits("ciao", 4000)).toBe("ciao");
  });
});
