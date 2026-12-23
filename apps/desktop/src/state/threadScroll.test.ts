import { describe, expect, it } from "vitest";
import {
  distanceFromBottom,
  shouldShowScrollToBottom,
} from "./threadScroll";

describe("threadScroll", () => {
  it("misura la distanza dal fondo senza valori negativi", () => {
    expect(
      distanceFromBottom({ scrollTop: 100, clientHeight: 400, scrollHeight: 1000 }),
    ).toBe(500);
    expect(
      distanceFromBottom({ scrollTop: 650, clientHeight: 400, scrollHeight: 1000 }),
    ).toBe(0);
    expect(
      distanceFromBottom({
        scrollTop: Number.NaN,
        clientHeight: 400,
        scrollHeight: 1000,
      }),
    ).toBe(0);
  });

  it("mostra il pulsante solo oltre la soglia dal fondo", () => {
    const base = { clientHeight: 400, scrollHeight: 1000 };
    expect(shouldShowScrollToBottom({ ...base, scrollTop: 600 })).toBe(false);
    expect(shouldShowScrollToBottom({ ...base, scrollTop: 400 })).toBe(false);
    expect(shouldShowScrollToBottom({ ...base, scrollTop: 359 })).toBe(true);
    expect(shouldShowScrollToBottom({ ...base, scrollTop: 0 })).toBe(true);
  });

  it("non mostra il pulsante in un thread visibile troppo basso", () => {
    expect(
      shouldShowScrollToBottom({
        scrollTop: 0,
        clientHeight: 100,
        scrollHeight: 1000,
      }),
    ).toBe(false);
  });

  it("non mostra il pulsante se il thread sta tutto nella vista", () => {
    expect(
      shouldShowScrollToBottom({
        scrollTop: 0,
        clientHeight: 800,
        scrollHeight: 600,
      }),
    ).toBe(false);
  });
});
