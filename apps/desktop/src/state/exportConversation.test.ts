import { describe, expect, it } from "vitest";
import {
  conversationToMarkdown,
  exportFileName,
} from "./exportConversation";

describe("exportFileName", () => {
  it("crea uno slug senza accenti né simboli", () => {
    expect(exportFileName("Collega Utilizzo al server")).toBe(
      "collega-utilizzo-al-server.md",
    );
    expect(exportFileName("Perché / come?")).toBe("perche-come.md");
  });

  it("usa un nome di ripiego per titoli vuoti o solo simboli", () => {
    expect(exportFileName("")).toBe("conversazione.md");
    expect(exportFileName("///")).toBe("conversazione.md");
  });
});

describe("conversationToMarkdown", () => {
  it("esporta titolo, messaggi e azioni con esito", () => {
    const markdown = conversationToMarkdown({
      title: "Prova",
      messages: [
        { role: "user", text: "Ciao" },
        {
          role: "assistant",
          text: "Ecco",
          toolCalls: [
            {
              title: "Lettura file",
              status: "done",
              command: "ls",
              output: "a.txt",
            },
            { title: "Test", status: "failed" },
          ],
        },
      ],
    });
    expect(markdown).toContain("# Prova");
    expect(markdown).toContain("## Tu\n\nCiao");
    expect(markdown).toContain("## mYagent\n\nEcco");
    expect(markdown).toContain("- Lettura file — Completato");
    expect(markdown).toContain("- Test — Non riuscito");
    expect(markdown.endsWith("\n")).toBe(true);
  });

  it("marca le conversazioni di esempio", () => {
    const markdown = conversationToMarkdown(
      { title: "Demo", messages: [] },
      { example: true },
    );
    expect(markdown).toContain("Conversazione di esempio");
  });

  it("allunga la recinzione se l'output contiene backtick", () => {
    const markdown = conversationToMarkdown({
      title: "Prova",
      messages: [
        {
          role: "assistant",
          text: "x",
          toolCalls: [
            { title: "Comando", status: "done", output: "```\ncodice\n```" },
          ],
        },
      ],
    });
    expect(markdown).toContain("````\n```\ncodice\n```\n````");
  });

  it("titoli multilinea compattati e indentazione del testo fedele", () => {
    const markdown = conversationToMarkdown({
      title: "Titolo\n# Iniettato",
      messages: [
        {
          role: "assistant",
          text: "\n\n    codice indentato\nseconda riga  \n\n",
          toolCalls: [{ title: "Azione\n- falsa voce", status: "done" }],
        },
      ],
    });
    expect(markdown).toContain("# Titolo # Iniettato\n");
    expect(markdown).not.toContain("\n# Iniettato");
    expect(markdown).toContain("    codice indentato\nseconda riga  \n");
    expect(markdown).toContain("- Azione - falsa voce — Completato");
  });
});
