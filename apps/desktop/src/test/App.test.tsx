import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";
import { App } from "../App";

describe("mYagent desktop preview", () => {
  beforeEach(() => {
    window.location.hash = "";
  });

  it("renders a start screen with an inline composer and no fake dashboard", () => {
    render(<App />);

    expect(screen.getByRole("heading", { name: "Nuova conversazione" })).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "Bentornato." })).toBeNull();
    expect(screen.queryByRole("heading", { name: "Da approvare" })).toBeNull();
    expect(screen.queryByRole("heading", { name: "In corso" })).toBeNull();
    expect(screen.queryByRole("navigation", { name: "Percorso" })).toBeNull();
    expect(screen.getByRole("status").textContent).toMatch(/Non collegato/);
    expect(screen.getByLabelText("Cosa deve fare mYagent")).toBeTruthy();
    expect(screen.getByText("L'invio non è ancora collegato al server.")).toBeTruthy();
    const submit = screen.getByRole("button", { name: "Avvia" });
    expect((submit as HTMLButtonElement).disabled).toBe(true);
  });

  it("uses real links in the sidebar and shows recent conversations", () => {
    render(<App />);

    const sidebar = screen.getByRole("complementary", { name: "Navigazione principale" });
    const link = (name: string) => within(sidebar).getByRole("link", { name });

    expect(link("Nuova conversazione").getAttribute("aria-current")).toBe("page");
    expect(link("Collega Utilizzo al server").getAttribute("href")).toBe(
      "#/conversations/usage-client",
    );
    expect(link("Audit licenze dipendenze").getAttribute("href")).toBe(
      "#/conversations/license-audit",
    );
    expect(link("Riorganizza le chiavi dei provider").getAttribute("href")).toBe(
      "#/conversations/provider-pool",
    );
    expect(within(sidebar).getByText("Conversazioni di esempio")).toBeTruthy();
    expect(link("Provider e chiavi").getAttribute("href")).toBe("#/providers");
    expect(link("Impostazioni").getAttribute("href")).toBe("#/settings/usage");
    expect(within(sidebar).queryByRole("link", { name: "Home" })).toBeNull();
  });

  it("offers only the four real commands in the palette and restores focus", () => {
    render(<App />);

    const trigger = screen.getByRole("button", { name: "Cerca o esegui un comando" });
    trigger.focus();
    fireEvent.click(trigger);

    expect(screen.getByRole("dialog", { name: "Menu dei comandi" })).toBeTruthy();
    const options = screen.getAllByRole("option").map((option) => option.textContent);
    expect(options).toHaveLength(4);
    expect(options.join(" ")).toMatch(/Nuova conversazione/);
    expect(options.join(" ")).toMatch(/Conversazioni/);
    expect(options.join(" ")).toMatch(/Provider e chiavi/);
    expect(options.join(" ")).toMatch(/Impostazioni/);
    expect(screen.queryByText(/Pianificato/)).toBeNull();

    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByRole("dialog", { name: "Menu dei comandi" })).toBeNull();
    expect(document.activeElement).toBe(trigger);
  });

  it("does not send the start composer and keeps the draft", () => {
    render(<App />);

    const composer = screen.getByLabelText("Cosa deve fare mYagent");
    fireEvent.change(composer, { target: { value: "Analizza il repository" } });
    const submit = screen.getByRole("button", { name: "Avvia" });
    expect((submit as HTMLButtonElement).disabled).toBe(false);
    fireEvent.click(submit);

    expect(screen.getByText("Non inviato: l'invio non è ancora collegato.")).toBeTruthy();
    expect((composer as HTMLTextAreaElement).value).toBe("Analizza il repository");
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("keeps planning options behind advanced options with clear labels", () => {
    render(<App />);

    expect(screen.queryByRole("switch", { name: "Pianificazione automatica" })).toBeNull();
    fireEvent.click(screen.getByText("Opzioni avanzate"));
    const toggle = screen.getByRole("switch", { name: "Pianificazione automatica" });
    const planReview = screen.getByRole("switch", { name: "Revisione del piano" });
    const rounds = screen.getByLabelText("Passaggi massimi") as HTMLSelectElement;

    expect(toggle.getAttribute("aria-checked")).toBe("true");
    expect(planReview.getAttribute("aria-checked")).toBe("false");
    expect(rounds.value).toBe("2");
    fireEvent.change(rounds, { target: { value: "3" } });
    expect(rounds.value).toBe("3");
    const mode = screen.getByLabelText("Modalità di permesso") as HTMLSelectElement;
    expect(mode.value).toBe("workspace-write");
    expect(screen.getByRole("option", { name: "Sola lettura" })).toBeTruthy();
    fireEvent.change(mode, { target: { value: "auto-review" } });
    expect(mode.value).toBe("auto-review");
    expect(screen.getByText(/Revisione automatica:/)).toBeTruthy();

    fireEvent.click(toggle);
    expect(toggle.getAttribute("aria-checked")).toBe("false");
    expect(rounds.disabled).toBe(true);
    expect(planReview.getAttribute("aria-checked")).toBe("false");
    expect((planReview as HTMLButtonElement).disabled).toBe(true);
  });

  it("keeps Ctrl+K opening the palette on the start screen", () => {
    render(<App />);

    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    expect(screen.getByRole("dialog", { name: "Menu dei comandi" })).toBeTruthy();
  });

  it("reaches Usage through Settings with a plain document layout", () => {
    render(<App />);

    expect(screen.queryByRole("heading", { name: "Utilizzo e costi" })).toBeNull();
    fireEvent.click(screen.getByRole("link", { name: "Impostazioni" }));

    expect(screen.getByRole("heading", { name: "Impostazioni" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Utilizzo e costi" })).toBeTruthy();
    expect(
      screen.getByRole("button", { name: "Ultimi 30 giorni" }).getAttribute("aria-pressed"),
    ).toBe("true");
    expect(window.location.hash).toBe("#/settings/usage");
    expect(screen.queryByRole("navigation", { name: "Sezioni delle impostazioni" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Generale" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Provider" })).toBeNull();
    expect(screen.getByRole("columnheader", { name: "Input" })).toBeTruthy();
  });

  it("changes the Usage range and its displayed period", () => {
    render(<App />);

    fireEvent.click(screen.getByRole("link", { name: "Impostazioni" }));
    fireEvent.click(screen.getByRole("button", { name: "Ultimi 7 giorni" }));

    expect(
      screen.getByRole("button", { name: "Ultimi 7 giorni" }).getAttribute("aria-pressed"),
    ).toBe("true");
    expect(
      screen.getByText(/Ultimi 7 giorni ·/, { selector: ".usage-context__period" }),
    ).toBeTruthy();
    expect(screen.getByRole("columnheader", { name: "Input" })).toBeTruthy();
  });

  it("opens a conversation as a simple chat without fake harness panels", () => {
    render(<App />);

    fireEvent.click(screen.getByRole("link", { name: "Collega Utilizzo al server" }));

    expect(screen.getByRole("heading", { name: "Collega Utilizzo al server" })).toBeTruthy();
    expect(
      screen.getByText("Conversazione di esempio · nessun server collegato."),
    ).toBeTruthy();
    expect(window.location.hash).toBe("#/conversations/usage-client");
    expect(screen.getByLabelText("Scrivi un messaggio")).toBeTruthy();
    expect(screen.getByText("Letti 2 file")).toBeTruthy();
    expect(screen.getByText("Eseguito test")).toBeTruthy();
    expect(
      within(screen.getByRole("main")).queryByText("Dati di esempio"),
    ).toBeNull();
    for (const absent of [
      "Dettagli",
      "Budget",
      "Permessi",
      "Ciclo automatico",
      "Pausa",
      "Riprendi",
      "mYagent sta scrivendo…",
    ]) {
      expect(screen.queryByText(absent)).toBeNull();
    }
    expect(screen.queryByRole("listbox", { name: "Comandi slash disponibili" })).toBeNull();
    // La voce recente attiva resta coerente con la sidebar.
    expect(
      screen.getByRole("link", { name: "Collega Utilizzo al server" }).getAttribute(
        "aria-current",
      ),
    ).toBe("page");
  });

  it("switches conversation from the header select and updates the hash", async () => {
    render(<App />);

    fireEvent.click(screen.getByRole("link", { name: "Collega Utilizzo al server" }));
    fireEvent.change(screen.getByLabelText("Conversazione"), {
      target: { value: "license-audit" },
    });

    expect(screen.getByRole("heading", { name: "Audit licenze dipendenze" })).toBeTruthy();
    expect(window.location.hash).toBe("#/conversations/license-audit");
    await waitFor(() =>
      expect(
        screen.getByRole("link", { name: "Audit licenze dipendenze" }).getAttribute(
          "aria-current",
        ),
      ).toBe("page"),
    );
  });

  it("opens a deep-linked conversation directly", () => {
    window.location.hash = "#/conversations/license-audit";
    render(<App />);

    expect(screen.getByRole("heading", { name: "Audit licenze dipendenze" })).toBeTruthy();
    expect(screen.getByLabelText("Conversazione")).toBeTruthy();
  });

  it("does not send messages and says so inline", () => {
    render(<App />);

    fireEvent.click(screen.getByRole("link", { name: "Collega Utilizzo al server" }));
    const composer = screen.getByLabelText("Scrivi un messaggio");
    fireEvent.change(composer, { target: { value: "Ciao" } });
    fireEvent.click(screen.getByRole("button", { name: "Invia" }));

    expect(screen.getByText("Non inviato: l'invio non è ancora collegato.")).toBeTruthy();
    expect((composer as HTMLTextAreaElement).value).toBe("Ciao");
  });

  it("does not offer fake slash commands", () => {
    render(<App />);

    fireEvent.click(screen.getByRole("link", { name: "Collega Utilizzo al server" }));
    const composer = screen.getByLabelText("Scrivi un messaggio");
    fireEvent.change(composer, { target: { value: "/" } });

    expect(screen.queryByRole("listbox", { name: "Comandi slash disponibili" })).toBeNull();
    expect(screen.queryByRole("option", { name: /\/plan/ })).toBeNull();
  });

  it("opens Provider e chiavi as a read-only list", () => {
    render(<App />);

    fireEvent.click(screen.getByRole("link", { name: "Provider e chiavi" }));

    const main = screen.getByRole("main");
    expect(screen.getByRole("heading", { name: "Provider e chiavi" })).toBeTruthy();
    expect(window.location.hash).toBe("#/providers");
    expect(document.title).toBe("mYagent · Provider e chiavi");
    expect(
      screen.getByRole("link", { name: "Provider e chiavi" }).getAttribute("aria-current"),
    ).toBe("page");
    expect(within(main).getAllByRole("article")).toHaveLength(3);
    expect(within(main).getAllByRole("list", { name: /^Chiavi di / })).toHaveLength(3);
    expect(within(main).getAllByText(/^Priorità \d+ · peso \d+$/)).toHaveLength(5);
    expect(within(main).getByText("sk-ant-…a1b2")).toBeTruthy();
    expect(
      within(main).getByText("Dati di esempio · la gestione reale non è ancora collegata."),
    ).toBeTruthy();
    expect(within(main).queryByRole("button")).toBeNull();
    expect(within(main).queryByRole("switch")).toBeNull();
    expect(within(main).queryByText(/Aggiungi chiave/)).toBeNull();
    expect(within(main).queryByText(/Test connessione/)).toBeNull();
  });

  it("navigates from the palette to a section and focuses main", () => {
    render(<App />);

    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    fireEvent.click(screen.getByRole("option", { name: /Impostazioni/ }));

    expect(screen.getByRole("heading", { name: "Impostazioni" })).toBeTruthy();
    expect(window.location.hash).toBe("#/settings/usage");
    expect(document.activeElement).toBe(screen.getByRole("main"));
  });

  it("returns to the start screen from a recent conversation", () => {
    render(<App />);

    fireEvent.click(screen.getByRole("link", { name: "Collega Utilizzo al server" }));
    fireEvent.click(screen.getByRole("link", { name: "Nuova conversazione" }));

    expect(screen.getByRole("heading", { name: "Nuova conversazione" })).toBeTruthy();
    expect(window.location.hash).toBe("#/");
  });

  it("keeps the current view when using the skip link", () => {
    render(<App />);

    fireEvent.click(screen.getByRole("link", { name: "Provider e chiavi" }));
    fireEvent.click(screen.getByRole("link", { name: "Vai al contenuto" }));

    expect(window.location.hash).toBe("#/providers");
    expect(screen.getByRole("heading", { name: "Provider e chiavi" })).toBeTruthy();
    expect(document.activeElement).toBe(screen.getByRole("main"));
  });
});
