import { describe, expect, it } from "vitest";
import {
  applyConversationTitles,
  CONVERSATION_TITLE_MAX_LENGTH,
  normalizeConversationTitle,
  parseConversationTitles,
  renameConversation,
} from "./conversationTitles";

describe("normalizeConversationTitle", () => {
  it("compatta gli spazi e rimuove i caratteri di controllo", () => {
    expect(normalizeConversationTitle("  Budget\t\n mensile  ")).toBe(
      "Budget mensile",
    );
    expect(normalizeConversationTitle("a\u0000b")).toBe("a b");
  });

  it("vuoto o solo spazi non è un titolo", () => {
    expect(normalizeConversationTitle("")).toBeNull();
    expect(normalizeConversationTitle("   \n\t ")).toBeNull();
  });

  it("tronca al tetto in punti di codice, senza spezzare le emoji", () => {
    const long = "😀".repeat(CONVERSATION_TITLE_MAX_LENGTH + 10);
    const normalized = normalizeConversationTitle(long);
    expect([...(normalized ?? "")]).toHaveLength(
      CONVERSATION_TITLE_MAX_LENGTH,
    );
  });
});

describe("parseConversationTitles", () => {
  it("accetta solo mappe id -> titolo plausibile", () => {
    expect(parseConversationTitles(null)).toEqual({});
    expect(parseConversationTitles("non json")).toEqual({});
    expect(parseConversationTitles("[1,2]")).toEqual({});
    expect(
      parseConversationTitles(
        JSON.stringify({ a: " Titolo ", b: 42, c: "  ", "": "x" }),
      ),
    ).toEqual({ a: "Titolo" });
  });

  it("un id __proto__ resta una voce normale", () => {
    const titles = parseConversationTitles('{"__proto__":"Titolo"}');
    expect(titles["__proto__"]).toBe("Titolo");
    expect(Object.getPrototypeOf(titles)).toBeNull();
  });
});

describe("renameConversation", () => {
  it("applica, sostituisce e rimuove con titolo originale o vuoto", () => {
    const renamed = renameConversation({}, "a", " Nuovo ", "Originale");
    expect(renamed).toEqual({ a: "Nuovo" });
    expect(renameConversation(renamed, "a", "Altro", "Originale")).toEqual({
      a: "Altro",
    });
    expect(renameConversation(renamed, "a", "Originale", "Originale")).toEqual(
      {},
    );
    expect(renameConversation(renamed, "a", "   ", "Originale")).toEqual({});
  });

  it("oltre il tetto cadono le voci più vecchie, la nuova resta", () => {
    let titles = {};
    for (let i = 0; i < 105; i += 1) {
      titles = renameConversation(titles, `id-${i}`, `Titolo ${i}`, "Orig");
    }
    expect(Object.keys(titles)).toHaveLength(100);
    expect(titles["id-104" as keyof typeof titles]).toBe("Titolo 104");
    expect(titles["id-0" as keyof typeof titles]).toBeUndefined();
  });
});

describe("applyConversationTitles", () => {
  it("applica gli override senza mutare gli originali", () => {
    const items = [
      { id: "a", title: "Originale A" },
      { id: "b", title: "Originale B" },
    ];
    const applied = applyConversationTitles(items, { a: "Nuovo A" });
    expect(applied.map((item) => item.title)).toEqual([
      "Nuovo A",
      "Originale B",
    ]);
    expect(items[0]?.title).toBe("Originale A");
    expect(applied[1]).toBe(items[1]);
  });
});
