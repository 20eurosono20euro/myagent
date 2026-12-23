import { describe, expect, it } from "vitest";
import {
  decodeTextAttachment,
  isTextAttachment,
  mergeTextAttachment,
} from "./textAttachment";

describe("isTextAttachment", () => {
  it("accetta tipi testo e json, rifiuta immagini", () => {
    expect(isTextAttachment("note.md", "text/markdown")).toBe(true);
    expect(isTextAttachment("dati.json", "application/json")).toBe(true);
    expect(isTextAttachment("foto.png", "image/png")).toBe(false);
  });
  it("accetta nomi di testo noti senza estensione", () => {
    expect(isTextAttachment("README", "")).toBe(true);
    expect(isTextAttachment("Makefile", "")).toBe(true);
    expect(isTextAttachment("Dockerfile", "")).toBe(true);
    expect(isTextAttachment(".gitignore", "")).toBe(true);
    expect(isTextAttachment("programma", "")).toBe(false);
  });
  it("senza tipo dichiarato decide l'estensione nota", () => {
    expect(isTextAttachment("log.txt", "")).toBe(true);
    expect(isTextAttachment("archivio.zip", "")).toBe(false);
  });
});

describe("mergeTextAttachment", () => {
  it("inserisce con intestazione nome file dopo la bozza", () => {
    const merged = mergeTextAttachment("Riassumi:", "note.md", "# Appunti\r\nRiga\n", 4000);
    expect(merged?.text).toBe("Riassumi:\n\n[File: note.md]\n# Appunti\nRiga");
    expect(merged?.truncated).toBe(false);
  });
  it("tronca al limite dichiarandolo", () => {
    const merged = mergeTextAttachment("", "a.txt", "x".repeat(100), 40);
    expect(merged?.text).toHaveLength(40);
    expect(merged?.truncated).toBe(true);
  });
  it("tronca su confine di grafema senza spezzare emoji", () => {
    // Header "[File: a.txt]\n" = 14 unità: con limite 17 resta
    // spazio per 3 unità, l'emoji (2) ci sta, la "x" no... verifica
    // che non resti una surrogata solitaria.
    const merged = mergeTextAttachment("", "a.txt", "😀xyz", 15);
    expect(merged).toBeNull();
    const ok = mergeTextAttachment("", "a.txt", "😀xyz", 16);
    expect(ok?.text).toBe("[File: a.txt]\n😀");
    expect(ok?.truncated).toBe(true);
    const flag = mergeTextAttachment("", "a.txt", "🇮🇹xyz", 17);
    expect(flag).toBeNull();
    expect(mergeTextAttachment("", "a.txt", "👨‍👩‍👧xyz", 20)).toBeNull();
    const family = mergeTextAttachment("", "a.txt", "👨‍👩‍👧xyz", 22);
    expect(family?.text).toBe("[File: a.txt]\n👨‍👩‍👧");
    expect(family?.truncated).toBe(true);
  });
  it("rifiuta contenuto vuoto, binario o senza spazio", () => {
    expect(mergeTextAttachment("", "a.txt", "  \n", 4000)).toBeNull();
    expect(mergeTextAttachment("", "a.txt", "a\0b", 4000)).toBeNull();
    expect(mergeTextAttachment("x".repeat(4000), "a.txt", "ciao", 4000)).toBeNull();
  });
});

describe("decodeTextAttachment", () => {
  it("riconosce BOM UTF-16 LE/BE e UTF-8", () => {
    const le = new Uint8Array([0xff, 0xfe, 0x63, 0x00, 0x69, 0x00, 0x61, 0x00, 0x6f, 0x00]);
    expect(decodeTextAttachment(le)).toContain("ciao");
    const be = new Uint8Array([0xfe, 0xff, 0x00, 0x63, 0x00, 0x69, 0x00, 0x61, 0x00, 0x6f]);
    expect(decodeTextAttachment(be)).toContain("ciao");
    const utf8 = new TextEncoder().encode("ciao");
    expect(decodeTextAttachment(utf8)).toBe("ciao");
  });

  it("rifiuta Latin-1 invece di inserire caratteri di sostituzione", () => {
    // «città» in Windows-1252: 0xe0 non è UTF-8 valido.
    const latin1 = new Uint8Array([0x63, 0x69, 0x74, 0x74, 0xe0]);
    expect(() => decodeTextAttachment(latin1)).toThrow();
  });
});
