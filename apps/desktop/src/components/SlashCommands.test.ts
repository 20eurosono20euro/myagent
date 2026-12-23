import { describe, expect, it } from "vitest";
import { filterSlashCommands } from "./SlashCommands";

describe("filterSlashCommands", () => {
  it("il prefisso del nome vince sul contenimento nell'etichetta", () => {
    // «/u»: Utilizzo prima di «Nuova conversazione» (contiene una u);
    // Invio deve eseguire il comando inteso.
    expect(filterSlashCommands("u")[0]?.name).toBe("utilizzo");
    expect(filterSlashCommands("s")[0]?.name).toBe("stato");
    expect(filterSlashCommands("c")[0]?.name).toBe("conversazioni");
  });

  it("senza query elenca tutti i comandi", () => {
    expect(filterSlashCommands("")).toHaveLength(5);
  });

  it("query senza riscontri: nessun comando", () => {
    expect(filterSlashCommands("xyz")).toEqual([]);
  });
});
