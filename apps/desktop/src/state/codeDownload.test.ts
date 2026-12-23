import { describe, expect, it } from "vitest";
import { codeFileContent, codeFileName } from "./codeDownload";

describe("codeFileName", () => {
  it("usa l'estensione del linguaggio dichiarato noto", () => {
    expect(codeFileName("ts")).toBe("codice.ts");
    expect(codeFileName("Python")).toBe("codice.py");
    expect(codeFileName("c++")).toBe("codice.cpp");
    expect(codeFileName("bash")).toBe("codice.sh");
  });

  it("linguaggio assente o ignoto diventa testo, mai un percorso", () => {
    expect(codeFileName(null)).toBe("codice.txt");
    expect(codeFileName("exe")).toBe("codice.txt");
    expect(codeFileName("../../etc/passwd")).toBe("codice.txt");
    expect(codeFileName("")).toBe("codice.txt");
    expect(codeFileName("constructor")).toBe("codice.txt");
    expect(codeFileName("__proto__")).toBe("codice.txt");
  });
});

describe("codeFileContent", () => {
  it("conserva il codice esatto e chiude con un a-capo", () => {
    expect(codeFileContent("const a = 1;")).toBe("const a = 1;\n");
    expect(codeFileContent("const a = 1;\n")).toBe("const a = 1;\n");
    expect(codeFileContent("")).toBe("");
  });
});
