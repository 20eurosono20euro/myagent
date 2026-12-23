import { beforeEach, describe, expect, it } from "vitest";
import {
  PROMPT_HISTORY_KEY,
  PROMPT_HISTORY_MAX,
  appendPromptHistory,
  readPromptHistory,
  recordPrompt,
} from "./promptHistory";

describe("promptHistory", () => {
  beforeEach(() => {
    window.sessionStorage.clear();
  });

  it("appends newest last, skipping blanks and consecutive duplicates", () => {
    expect(appendPromptHistory([], "  ")).toEqual([]);
    expect(appendPromptHistory(["a"], "a")).toEqual(["a"]);
    expect(appendPromptHistory(["a", "b"], "a")).toEqual(["a", "b", "a"]);
    // Spazi ai bordi via, e doppione riconosciuto anche con spazi.
    expect(appendPromptHistory([], "  ciao  ")).toEqual(["ciao"]);
    expect(appendPromptHistory(["ciao"], " ciao ")).toEqual(["ciao"]);
  });

  it("caps the history and each entry", () => {
    const many = Array.from({ length: PROMPT_HISTORY_MAX + 5 }, (_, i) => `p${i}`);
    const next = appendPromptHistory(many, "ultimo");
    expect(next).toHaveLength(PROMPT_HISTORY_MAX);
    expect(next[next.length - 1]).toBe("ultimo");
    expect(appendPromptHistory([], "x".repeat(5000))[0]).toHaveLength(4000);
    // Emoji a cavallo del limite: niente surrogato solitario persistito.
    const entry = appendPromptHistory([], `${"a".repeat(3999)}😀`)[0] ?? "";
    expect(entry).toHaveLength(3999);
    expect(entry.endsWith("a")).toBe(true);
  });

  it("records and reads back through sessionStorage, defensively", () => {
    expect(readPromptHistory()).toEqual([]);
    recordPrompt("primo");
    recordPrompt("secondo");
    expect(readPromptHistory()).toEqual(["primo", "secondo"]);
    window.sessionStorage.setItem(PROMPT_HISTORY_KEY, JSON.stringify([1, "", "ok", null]));
    expect(readPromptHistory()).toEqual(["ok"]);
    window.sessionStorage.setItem(PROMPT_HISTORY_KEY, "{non-json");
    expect(readPromptHistory()).toEqual([]);
  });
});
