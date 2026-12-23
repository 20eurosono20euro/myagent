import { describe, expect, it } from "vitest";
import {
  decideRestore,
  isKnownRoute,
  normalizeHashRoute,
  parseSavedRoute,
  saveLastRoute,
} from "./lastRoute";

describe("parseSavedRoute", () => {
  it("accetta le rotte esistenti", () => {
    for (const hash of [
      "#/",
      "#/providers",
      "#/settings",
      "#/settings/usage",
      "#/settings/stato",
      "#/conversations",
      "#/conversations/usage-client",
    ]) {
      expect(parseSavedRoute(hash)).toBe(hash);
    }
  });

  it("scarta valori ignoti o manomessi", () => {
    for (const raw of [
      null,
      "",
      "#/providersXYZ",
      "#/settings/altro",
      "#/conversations/a/b",
      "https://esempio.invalid/",
    ]) {
      expect(parseSavedRoute(raw)).toBeNull();
    }
  });
});

describe("decideRestore", () => {
  it("ripristina l'ultima vista senza indirizzo esplicito", () => {
    expect(decideRestore("", "#/providers", [])).toBe("#/providers");
    expect(decideRestore("#", "#/settings/stato", [])).toBe("#/settings/stato");
    expect(decideRestore("#main-content", "#/conversations", [])).toBe(
      "#/conversations",
    );
  });

  it("non sovrascrive un indirizzo esplicito", () => {
    expect(decideRestore("#/settings", "#/providers", [])).toBeNull();
    expect(decideRestore("#/", "#/providers", [])).toBeNull();
  });

  it("la Home salvata non richiede ripristino", () => {
    expect(decideRestore("", "#/", [])).toBeNull();
    expect(decideRestore("", null, [])).toBeNull();
  });

  it("riapre una conversazione solo se ancora disponibile", () => {
    expect(
      decideRestore("", "#/conversations/usage-client", ["usage-client"]),
    ).toBe("#/conversations/usage-client");
    expect(decideRestore("", "#/conversations/usage-client", [])).toBeNull();
    expect(
      decideRestore("", "#/conversations/usage-client", ["altra"]),
    ).toBeNull();
  });
});

describe("id conversazione codificati", () => {
  it("salva e riapre id non-slug codificati nell'hash", () => {
    expect(isKnownRoute("#/conversations/a%3Ab")).toBe(true);
    expect(decideRestore("", "#/conversations/a%3Ab", ["a:b"])).toBe(
      "#/conversations/a%3Ab",
    );
    expect(decideRestore("", "#/conversations/a%3Ab", ["a%3Ab"])).toBeNull();
    expect(decideRestore("", "#/conversations/%E0%A4%A", ["x"])).toBeNull();
    // Id codificato ben formato ma non disponibile: mai ripristinato.
    expect(
      decideRestore("", "#/conversations/%3Cscript%3E", ["usage-client"]),
    ).toBeNull();
  });
});

describe("isKnownRoute", () => {
  it("distingue rotte vere e refusi", () => {
    expect(isKnownRoute("#/providers")).toBe(true);
    expect(isKnownRoute("#/provider")).toBe(false);
    expect(isKnownRoute("")).toBe(false);
  });
});

describe("normalizeHashRoute", () => {
  it("toglie query e frammento secondario", () => {
    expect(normalizeHashRoute("#/settings/stato?x=1")).toBe("#/settings/stato");
    expect(normalizeHashRoute("#/providers#frag")).toBe("#/providers");
    expect(normalizeHashRoute("#/providers")).toBe("#/providers");
    expect(normalizeHashRoute("")).toBe("");
    expect(normalizeHashRoute("#")).toBe("#");
  });

  it("salva la rotta normalizzata, query esclusa", () => {
    saveLastRoute("#/settings/stato?x=1");
    expect(window.localStorage.getItem("myagent.ultima-vista")).toBe(
      "#/settings/stato",
    );
  });
});
