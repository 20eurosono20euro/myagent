import { describe, expect, it } from "vitest";
import { groupConversationsByDate } from "./conversationGroups";

const now = new Date(2026, 11, 22, 20, 15); // 22 dicembre 2026, ora locale
const at = (daysAgo: number, hour = 10) =>
  new Date(2026, 11, 22 - daysAgo, hour).toISOString();

describe("groupConversationsByDate", () => {
  it("raggruppa Oggi/Ieri/Ultimi 7/Ultimi 30 e ordina dal più recente", () => {
    const groups = groupConversationsByDate(
      [
        { id: "vecchia", updatedAt: at(20) },
        { id: "oggi-tardi", updatedAt: at(0, 18) },
        { id: "ieri", updatedAt: at(1) },
        { id: "oggi-presto", updatedAt: at(0, 8) },
        { id: "settimana", updatedAt: at(5) },
      ],
      now,
    );
    expect(groups.map((g) => g.label)).toEqual([
      "Oggi",
      "Ieri",
      "Ultimi 7 giorni",
      "Ultimi 30 giorni",
    ]);
    expect(groups[0]?.items.map((i) => i.id)).toEqual(["oggi-tardi", "oggi-presto"]);
  });

  it("oltre 30 giorni raggruppa per mese, dal più recente", () => {
    const groups = groupConversationsByDate(
      [
        { id: "ottobre", updatedAt: new Date(2026, 9, 3).toISOString() },
        { id: "novembre", updatedAt: new Date(2026, 10, 3).toISOString() },
      ],
      now,
    );
    expect(groups.map((g) => g.label)).toEqual(["Novembre 2026", "Ottobre 2026"]);
  });

  it("date future in Oggi, date non valide in Senza data in fondo", () => {
    const groups = groupConversationsByDate(
      [
        { id: "rotta", updatedAt: "non-una-data" },
        { id: "futura", updatedAt: at(-2) },
      ],
      now,
    );
    expect(groups.map((g) => g.label)).toEqual(["Oggi", "Senza data"]);
  });

  it("elenco vuoto, nessun gruppo", () => {
    expect(groupConversationsByDate([], now)).toEqual([]);
  });
});
