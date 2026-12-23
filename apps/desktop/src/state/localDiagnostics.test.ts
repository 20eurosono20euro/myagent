import { describe, expect, it } from "vitest";
import {
  clearSessionData,
  deleteSessionDraft,
  isSessionDataKey,
  listSessionDrafts,
  summarizeSessionData,
} from "./localDiagnostics";

describe("diagnostica locale", () => {
  it("riconosce solo chiavi bozze e storico prompt", () => {
    expect(isSessionDataKey("myagent.bozza.home")).toBe(true);
    expect(isSessionDataKey("myagent.bozza.conversazione.abc")).toBe(true);
    expect(isSessionDataKey("myagent.storico-prompt")).toBe(true);
    expect(isSessionDataKey("myagent.esempio")).toBe(false);
    expect(isSessionDataKey("myagent.aspetto")).toBe(false);
    expect(isSessionDataKey("altro")).toBe(false);
    // Chiave futura sotto lo stesso prefisso: non contata né cancellata
    // senza comparire nell'elenco.
    expect(isSessionDataKey("myagent.bozza.futura")).toBe(false);
    expect(isSessionDataKey("myagent.bozza.conversazione.")).toBe(false);
    expect(
      summarizeSessionData([["myagent.bozza.futura", "testo"]], 0).drafts,
    ).toBe(0);
    expect(listSessionDrafts([["myagent.bozza.futura", "testo"]])).toEqual(
      [],
    );
  });

  it("conta le bozze dalle chiavi e riporta le voci storico", () => {
    expect(
      summarizeSessionData(
        [
          ["myagent.bozza.home", JSON.stringify({ goal: "ciao" })],
          ["myagent.bozza.conversazione.abc", "testo"],
          ["myagent.storico-prompt", "[]"],
        ],
        7,
      ),
    ).toEqual({ drafts: 2, historyEntries: 7 });
    expect(summarizeSessionData([], 0)).toEqual({
      drafts: 0,
      historyEntries: 0,
    });
    // Chiave Home con campo svuotato: non è una bozza.
    expect(
      summarizeSessionData(
        [
          ["myagent.bozza.home", JSON.stringify({ goal: "  " })],
          ["myagent.bozza.conversazione.abc", ""],
        ],
        0,
      ),
    ).toEqual({ drafts: 0, historyEntries: 0 });
  });
  it("cancella solo ciò che conta: opzioni Home conservate", () => {
    sessionStorage.clear();
    sessionStorage.setItem(
      "myagent.bozza.home",
      JSON.stringify({ goal: "bozza", permessi: "completo" }),
    );
    sessionStorage.setItem("myagent.bozza.conversazione.abc", "testo");
    sessionStorage.setItem("myagent.bozza.conversazione.vuota", "");
    sessionStorage.setItem("myagent.storico-prompt", '["uno"]');
    expect(clearSessionData()).toBe(3);
    expect(JSON.parse(sessionStorage.getItem("myagent.bozza.home") ?? "{}")).toEqual({
      goal: "",
      permessi: "completo",
    });
    expect(sessionStorage.getItem("myagent.bozza.conversazione.abc")).toBeNull();
    expect(sessionStorage.getItem("myagent.bozza.conversazione.vuota")).toBe("");
    expect(sessionStorage.getItem("myagent.storico-prompt")).toBeNull();
    // Seconda cancellazione: niente da contare, opzioni intatte.
    expect(clearSessionData()).toBe(0);
    expect(JSON.parse(sessionStorage.getItem("myagent.bozza.home") ?? "{}").permessi).toBe("completo");
    sessionStorage.clear();
  });

  it("elenca le bozze con testo: Home prima, anteprima prima riga", () => {
    const drafts = listSessionDrafts([
      ["myagent.bozza.conversazione.abc", "\n  Seconda   riga vera  \nterza"],
      ["myagent.bozza.home", JSON.stringify({ goal: "Obiettivo Home", permessi: "completo" })],
      ["myagent.bozza.conversazione.vuota", "   "],
      ["myagent.storico-prompt", '["uno"]'],
      ["myagent.bozza.home", JSON.stringify({ goal: "" })],
    ]);
    expect(drafts.map((d) => d.kind)).toEqual(["home", "conversazione"]);
    expect(drafts[0]?.preview).toBe("Obiettivo Home");
    expect(drafts[1]?.conversationId).toBe("abc");
    expect(drafts[1]?.preview).toBe("Seconda riga vera");
    expect(drafts[1]?.chars ?? 0).toBeGreaterThan(0);
    const long = listSessionDrafts([
      ["myagent.bozza.conversazione.x", "a".repeat(200)],
    ]);
    expect(long[0]?.preview).toHaveLength(120);
    expect(long[0]?.preview.endsWith("…")).toBe(true);
  });

  it("elimina una singola bozza conservando le opzioni Home", () => {
    sessionStorage.clear();
    sessionStorage.setItem(
      "myagent.bozza.home",
      JSON.stringify({ goal: "bozza", permessi: "completo" }),
    );
    sessionStorage.setItem("myagent.bozza.conversazione.abc", "testo");
    expect(deleteSessionDraft("myagent.bozza.home")).toBe(true);
    expect(JSON.parse(sessionStorage.getItem("myagent.bozza.home") ?? "{}")).toEqual({
      goal: "",
      permessi: "completo",
    });
    expect(sessionStorage.getItem("myagent.bozza.conversazione.abc")).toBe("testo");
    expect(deleteSessionDraft("myagent.bozza.conversazione.abc")).toBe(true);
    expect(sessionStorage.getItem("myagent.bozza.conversazione.abc")).toBeNull();
    // Già eliminata o chiave ignota: nessun falso successo.
    expect(deleteSessionDraft("myagent.bozza.conversazione.abc")).toBe(false);
    expect(deleteSessionDraft("myagent.esempio")).toBe(false);
    sessionStorage.clear();
  });

  it("elimina anche le bozze che vivono solo nella cache di sessione", async () => {
    const { setSessionCacheRaw, writeSessionText } = await import(
      "./sessionDraft"
    );
    sessionStorage.clear();
    // Storage con valore vecchio, cache con valore corrente: vince
    // la cache in elenco e l'eliminazione deve svuotare entrambe.
    sessionStorage.setItem("myagent.bozza.conversazione.cache", "vecchia");
    setSessionCacheRaw("myagent.bozza.conversazione.cache", "corrente");
    expect(deleteSessionDraft("myagent.bozza.conversazione.cache")).toBe(true);
    expect(sessionStorage.getItem("myagent.bozza.conversazione.cache")).toBeNull();
    expect(deleteSessionDraft("myagent.bozza.conversazione.cache")).toBe(false);
    // Home solo in cache: testo svuotato, opzioni conservate.
    setSessionCacheRaw(
      "myagent.bozza.home",
      JSON.stringify({ goal: "bozza cache", permessi: "completo" }),
    );
    expect(deleteSessionDraft("myagent.bozza.home")).toBe(true);
    expect(deleteSessionDraft("myagent.bozza.home")).toBe(false);
    writeSessionText("myagent.bozza.home", "");
    sessionStorage.clear();
  });
});
