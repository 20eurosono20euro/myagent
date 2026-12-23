import { describe, expect, it } from "vitest";
import {
  parsePinnedIds,
  splitPinned,
  togglePinnedId,
} from "./pinnedConversations";

describe("parsePinnedIds", () => {
  it("accetta un array di id e scarta duplicati e valori non stringa", () => {
    expect(parsePinnedIds('["a","b","a",3,null,""]')).toEqual(["a", "b"]);
  });

  it("rifiuta JSON invalido o non array", () => {
    expect(parsePinnedIds(null)).toEqual([]);
    expect(parsePinnedIds("non-json")).toEqual([]);
    expect(parsePinnedIds('{"a":1}')).toEqual([]);
    expect(parsePinnedIds('"a"')).toEqual([]);
  });

  it("scarta id troppo lunghi", () => {
    expect(parsePinnedIds(JSON.stringify(["x".repeat(201), "ok"]))).toEqual([
      "ok",
    ]);
  });
});

describe("togglePinnedId", () => {
  it("fissa in testa e sfissa senza toccare gli altri", () => {
    expect(togglePinnedId(["b"], "a")).toEqual(["a", "b"]);
    expect(togglePinnedId(["a", "b"], "a")).toEqual(["b"]);
  });
});

describe("splitPinned", () => {
  const items = [{ id: "a" }, { id: "b" }, { id: "c" }];

  it("fissate nell'ordine di fissaggio, resto senza duplicati", () => {
    const { pinned, rest } = splitPinned(items, ["c", "a"]);
    expect(pinned.map((item) => item.id)).toEqual(["c", "a"]);
    expect(rest.map((item) => item.id)).toEqual(["b"]);
  });

  it("ignora id fissati senza conversazione", () => {
    const { pinned, rest } = splitPinned(items, ["fantasma"]);
    expect(pinned).toEqual([]);
    expect(rest).toHaveLength(3);
  });
});
