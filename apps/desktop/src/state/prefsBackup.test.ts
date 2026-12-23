import { describe, expect, it } from "vitest";
import { DEFAULT_DISPLAY_PREFS } from "./displayPrefs";
import {
  buildPrefsBackup,
  parsePrefsBackup,
  prefsBackupFilename,
  serializePrefsBackup,
} from "./prefsBackup";

const prefs = {
  ...DEFAULT_DISPLAY_PREFS,
  textSize: "grande" as const,
  sidebarCollapsed: true,
};

describe("backup preferenze locali", () => {
  it("andata e ritorno conserva aspetto, fissate e guida", () => {
    const backup = buildPrefsBackup(prefs, ["a", "b"], true, new Date("2026-12-23T04:30:00Z"));
    const parsed = parsePrefsBackup(serializePrefsBackup(backup));
    expect(parsed.ok).toBe(true);
    if (parsed.ok) {
      expect(parsed.backup.prefs).toEqual(prefs);
      expect(parsed.backup.pinnedIds).toEqual(["a", "b"]);
      expect(parsed.backup.guideDismissed).toBe(true);
    }
  });

  it("conserva i titoli rinominati e accetta i backup senza il campo", () => {
    const backup = buildPrefsBackup(prefs, [], false, new Date(), {
      a: "Budget mensile",
    });
    const parsed = parsePrefsBackup(serializePrefsBackup(backup));
    expect(parsed.ok).toBe(true);
    if (parsed.ok) {
      expect(parsed.backup.conversationTitles).toEqual({
        a: "Budget mensile",
      });
    }
    const { conversationTitles: _t, ...vecchio } = backup;
    const parsedVecchio = parsePrefsBackup(JSON.stringify(vecchio));
    expect(parsedVecchio.ok).toBe(true);
    if (parsedVecchio.ok) {
      expect(parsedVecchio.backup.conversationTitles).toEqual({});
    }
    expect(
      parsePrefsBackup(
        JSON.stringify({ ...backup, conversationTitles: "a" }),
      ).ok,
    ).toBe(false);
  });

  it("rifiuta JSON rotto, file estranei e versioni ignote", () => {
    expect(parsePrefsBackup("{non json").ok).toBe(false);
    expect(parsePrefsBackup(JSON.stringify({ app: "altro" })).ok).toBe(false);
    const backup = buildPrefsBackup(prefs, [], false, new Date());
    expect(
      parsePrefsBackup(JSON.stringify({ ...backup, version: 2 })).ok,
    ).toBe(false);
    expect(parsePrefsBackup(JSON.stringify([1, 2])).ok).toBe(false);
  });

  it("rifiuta backup senza sezioni obbligatorie", () => {
    const backup = buildPrefsBackup(prefs, [], false, new Date());
    const { prefs: _p, ...senzaPrefs } = backup;
    expect(parsePrefsBackup(JSON.stringify(senzaPrefs)).ok).toBe(false);
    expect(
      parsePrefsBackup(JSON.stringify({ ...backup, pinnedIds: "a" })).ok,
    ).toBe(false);
    expect(
      parsePrefsBackup(JSON.stringify({ ...backup, guideDismissed: "sì" })).ok,
    ).toBe(false);
  });

  it("valori ignoti di aspetto e fissate sporche vengono ripuliti", () => {
    const backup = buildPrefsBackup(prefs, [], false, new Date());
    const parsed = parsePrefsBackup(
      JSON.stringify({
        ...backup,
        prefs: { textSize: "enorme", density: "comoda" },
        pinnedIds: ["a", "a", 42, ""],
      }),
    );
    expect(parsed.ok).toBe(true);
    if (parsed.ok) {
      expect(parsed.backup.prefs.textSize).toBe("standard");
      expect(parsed.backup.prefs.density).toBe("comoda");
      expect(parsed.backup.pinnedIds).toEqual(["a"]);
    }
  });

  it("tronca la versione citata nel motivo di rifiuto", () => {
    const backup = buildPrefsBackup(prefs, [], false, new Date());
    const parsed = parsePrefsBackup(
      JSON.stringify({ ...backup, version: "v".repeat(5000) }),
    );
    expect(parsed.ok).toBe(false);
    if (!parsed.ok) {
      expect(parsed.reason.length).toBeLessThan(80);
      expect(parsed.reason).toContain("…");
    }
  });

  it("rifiuta file troppo grandi e nomina il file con la data", () => {
    expect(parsePrefsBackup(" ".repeat(70 * 1024)).ok).toBe(false);
    expect(prefsBackupFilename(new Date(2026, 11, 23))).toBe(
      "myagent-preferenze-2026-12-23.json",
    );
  });
});
