import { describe, expect, it } from "vitest";
import {
  CONTENT_WIDTHS,
  DENSITY_SCALES,
  DEFAULT_DISPLAY_PREFS,
  TEXT_SCALES,
  parseDisplayPrefs,
} from "./displayPrefs";

describe("parseDisplayPrefs", () => {
  it("usa i valori predefiniti senza dato salvato", () => {
    expect(parseDisplayPrefs(null)).toEqual(DEFAULT_DISPLAY_PREFS);
  });

  it("rifiuta chiavi ereditate da Object.prototype", () => {
    expect(
      parseDisplayPrefs('{"textSize":"toString","contentWidth":"constructor","density":"hasOwnProperty"}'),
    ).toEqual(DEFAULT_DISPLAY_PREFS);
  });

  it("legge scelte valide", () => {
    expect(
      parseDisplayPrefs(
        '{"textSize":"grande","contentWidth":"larga","density":"compatta","motion":"ridotto","contrast":"elevato","sidebarCollapsed":true,"restoreLastView":false}',
      ),
    ).toEqual({
      textSize: "grande",
      contentWidth: "larga",
      density: "compatta",
      motion: "ridotto",
      contrast: "elevato",
      sidebarCollapsed: true,
      restoreLastView: false,
    });
  });

  it("scarta valori sconosciuti campo per campo", () => {
    expect(
      parseDisplayPrefs(
        '{"textSize":"enorme","contentWidth":"stretta","density":"stretta","sidebarCollapsed":"si"}',
      ),
    ).toEqual({
      textSize: "standard",
      contentWidth: "stretta",
      density: "standard",
      motion: "sistema",
      contrast: "sistema",
      sidebarCollapsed: false,
      restoreLastView: true,
    });
  });

  it("sopravvive a JSON corrotto", () => {
    expect(parseDisplayPrefs("{non json")).toEqual(DEFAULT_DISPLAY_PREFS);
  });
});

describe("scale e larghezze", () => {
  it("la scala testo non scende mai sotto la base", () => {
    for (const scale of Object.values(TEXT_SCALES)) {
      expect(scale).toBeGreaterThanOrEqual(1);
    }
    expect(TEXT_SCALES.standard).toBe(1);
  });

  it("la densità cresce in ordine compatta < standard < comoda", () => {
    expect(DENSITY_SCALES.compatta).toBeLessThan(DENSITY_SCALES.standard);
    expect(DENSITY_SCALES.standard).toBe(1);
    expect(DENSITY_SCALES.standard).toBeLessThan(DENSITY_SCALES.comoda);
  });

  it("le larghezze crescono in ordine stretta < standard < larga", () => {
    const doc = (w: keyof typeof CONTENT_WIDTHS) =>
      Number.parseInt(CONTENT_WIDTHS[w].doc, 10);
    const chat = (w: keyof typeof CONTENT_WIDTHS) =>
      Number.parseInt(CONTENT_WIDTHS[w].chat, 10);
    expect(doc("stretta")).toBeLessThan(doc("standard"));
    expect(doc("standard")).toBeLessThan(doc("larga"));
    expect(chat("stretta")).toBeLessThan(chat("standard"));
    expect(chat("standard")).toBeLessThan(chat("larga"));
  });
});

describe("contrasto", () => {
  it("valori sconosciuti ricadono su sistema, mai sotto la scelta del sistema", () => {
    expect(parseDisplayPrefs('{"contrast":"basso"}').contrast).toBe("sistema");
    expect(parseDisplayPrefs('{"contrast":true}').contrast).toBe("sistema");
    expect(parseDisplayPrefs('{"contrast":"elevato"}').contrast).toBe("elevato");
  });
});

describe("movimento", () => {
  it("valori sconosciuti ricadono su sistema, mai su animazioni forzate", () => {
    expect(parseDisplayPrefs('{"motion":"pieno"}').motion).toBe("sistema");
    expect(parseDisplayPrefs('{"motion":true}').motion).toBe("sistema");
    expect(parseDisplayPrefs('{"motion":"ridotto"}').motion).toBe("ridotto");
  });
});
