import { describe, expect, it } from "vitest";
import { paletteConversationEntries } from "./paletteConversations";

const now = new Date("2026-12-22T12:00:00");

describe("paletteConversationEntries", () => {
  it("groups by date, newest first, with the example prefix", () => {
    const entries = paletteConversationEntries(
      [
        {
          id: "vecchia",
          title: "Vecchia",
          updatedAt: "2026-12-10T10:00:00",
          messages: [{ role: "user", text: "Prima richiesta vecchia" }],
        },
        {
          id: "nuova",
          title: "Nuova",
          updatedAt: "2026-12-22T09:00:00",
          messages: [{ role: "user", text: "Prima richiesta nuova" }],
        },
      ],
      "Conversazioni di esempio",
      now,
    );
    expect(entries.map((entry) => entry.id)).toEqual([
      "conversation:nuova",
      "conversation:vecchia",
    ]);
    expect(entries[0]?.group).toBe("Conversazioni di esempio · Oggi");
    expect(entries[1]?.group).toBe("Conversazioni di esempio · Ultimi 30 giorni");
  });

  it("puts pinned conversations first without duplicating them", () => {
    const entries = paletteConversationEntries(
      [
        {
          id: "nuova",
          title: "Nuova",
          updatedAt: "2026-12-22T09:00:00",
          messages: [],
        },
        {
          id: "vecchia",
          title: "Vecchia",
          updatedAt: "2026-12-10T10:00:00",
          messages: [],
        },
      ],
      "Conversazioni di esempio",
      now,
      ["vecchia"],
    );
    expect(entries.map((entry) => entry.id)).toEqual([
      "conversation:vecchia",
      "conversation:nuova",
    ]);
    expect(entries[0]?.group).toBe("Conversazioni di esempio · Fissate");
  });

  it("searches message text and hints at the first user request", () => {
    const [entry] = paletteConversationEntries(
      [
        {
          id: "a",
          title: "Titolo",
          updatedAt: "2026-12-22T09:00:00",
          messages: [
            { role: "assistant", text: "Risposta con parola chiave licenze" },
            { role: "user", text: "  Controlla   le dipendenze  " },
          ],
        },
      ],
      "Conversazioni di esempio",
      now,
    );
    expect(entry?.hint).toBe("Controlla le dipendenze");
    expect(entry?.searchText).toContain("licenze");
  });

  it("truncates long hints and tolerates conversations without user messages", () => {
    const long = "parola ".repeat(30).trim();
    const entries = paletteConversationEntries(
      [
        {
          id: "lunga",
          title: "Lunga",
          updatedAt: "2026-12-22T09:00:00",
          messages: [{ role: "user", text: long }],
        },
        {
          id: "vuota",
          title: "Vuota",
          updatedAt: "2026-12-22T08:00:00",
          messages: [],
        },
      ],
      "Conversazioni di esempio",
      now,
    );
    expect(entries[0]?.hint.endsWith("…")).toBe(true);
    expect(entries[0]?.hint.length).toBeLessThanOrEqual(90);
    expect(entries[1]?.hint).toBe("");
    expect(entries[1]?.searchText).toBe("");
  });
});
