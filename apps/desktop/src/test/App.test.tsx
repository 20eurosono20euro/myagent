import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { App } from "../App";

describe("mYagent dashboard preview", () => {
  it("renders the dashboard and clearly discloses the demo mode", () => {
    render(<App />);

    expect(
      screen.getByRole("heading", { name: "Bentornato." }),
    ).toBeTruthy();
    expect(screen.getAllByText(/dati demo/i).length).toBeGreaterThan(0);
    expect(
      screen.getByRole("status", { name: /Stato del runtime/i }),
    ).toBeTruthy();
  });

  it("explains that planned screens are not implemented yet", () => {
    render(<App />);

    fireEvent.click(screen.getByRole("button", { name: "Cerca o esegui un comando" }));
    fireEvent.click(screen.getByRole("option", { name: /Agenti & team/ }));

    expect(
      screen.getByText(/pianificata per una fase successiva/i),
    ).toBeTruthy();
  });

  it("keeps approval actions local to the preview and says so", () => {
    render(<App />);

    fireEvent.click(screen.getByRole("button", { name: "Approva" }));

    expect(screen.getByText("Approvazione registrata (solo UI)")).toBeTruthy();
    expect(
      screen.getAllByText(/nessun comando è stato eseguito/i).length,
    ).toBeGreaterThan(0);
  });

  it("opens the composer drawer and blocks empty submissions", () => {
    render(<App />);

    fireEvent.click(screen.getByRole("button", { name: "Nuova attività" }));

    expect(screen.getByRole("dialog", { name: "Nuova attività" })).toBeTruthy();
    const submit = screen.getByRole("button", { name: "Avvia attività" });
    expect((submit as HTMLButtonElement).disabled).toBe(true);
  });

  it("keeps the composer open and reports that nothing was sent", () => {
    render(<App />);

    fireEvent.click(screen.getByRole("button", { name: "Nuova attività" }));
    fireEvent.change(screen.getByLabelText("Obiettivo"), {
      target: { value: "Analizza il repository" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Avvia attività" }));

    expect(
      screen.getAllByText(/nessuna attività è stata inviata/i).length,
    ).toBeGreaterThan(0);
    expect(screen.getByRole("dialog", { name: "Nuova attività" })).toBeTruthy();
  });

  it("offers Auto Prompting and bounded loop rounds in the composer preview", () => {
    render(<App />);

    fireEvent.click(screen.getByRole("button", { name: "Nuova attività" }));
    const toggle = screen.getByRole("switch", { name: "Auto Prompting" });
    const planReview = screen.getByRole("switch", { name: "Plan Review" });
    const rounds = screen.getByLabelText("Round massimi") as HTMLSelectElement;

    expect(toggle.getAttribute("aria-checked")).toBe("true");
    expect(planReview.getAttribute("aria-checked")).toBe("false");
    expect(rounds.value).toBe("2");
    fireEvent.change(rounds, { target: { value: "3" } });
    expect(rounds.value).toBe("3");
    fireEvent.click(planReview);
    expect(planReview.getAttribute("aria-checked")).toBe("true");

    fireEvent.click(toggle);
    expect(toggle.getAttribute("aria-checked")).toBe("false");
    expect(rounds.disabled).toBe(true);
    expect(planReview.getAttribute("aria-checked")).toBe("false");
    expect((planReview as HTMLButtonElement).disabled).toBe(true);
  });

  it("opens the command palette and marks planned commands explicitly", () => {
    render(<App />);

    fireEvent.click(screen.getByRole("button", { name: "Cerca o esegui un comando" }));

    expect(screen.getByRole("dialog", { name: "Menu dei comandi" })).toBeTruthy();
    expect(screen.getByRole("option", { name: /Agenti & team/ })).toBeTruthy();
    expect(
      screen.getByText(/sono attive Panoramica, Conversazioni e Impostazioni/),
    ).toBeTruthy();

    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByRole("dialog", { name: "Menu dei comandi" })).toBeNull();
  });

  it("does not stack the command palette on top of the composer", () => {
    render(<App />);

    fireEvent.click(screen.getByRole("button", { name: "Nuova attività" }));
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });

    expect(screen.queryByRole("dialog", { name: "Menu dei comandi" })).toBeNull();
    expect(screen.getByRole("dialog", { name: "Nuova attività" })).toBeTruthy();
  });

  it("reaches the Usage section only through Settings", () => {
    render(<App />);

    expect(screen.queryByRole("heading", { name: "Utilizzo e costi" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Impostazioni" }));

    expect(screen.getByRole("heading", { name: "Impostazioni" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Utilizzo e costi" })).toBeTruthy();
    expect(
      screen.getByRole("button", { name: "Ultimi 30 giorni" }).getAttribute("aria-pressed"),
    ).toBe("true");
    expect(window.location.hash).toBe("#/settings/usage");
  });

  it("changes the Usage range and its displayed period", () => {
    render(<App />);

    fireEvent.click(screen.getByRole("button", { name: "Impostazioni" }));
    fireEvent.click(screen.getByRole("button", { name: "Ultimi 7 giorni" }));

    expect(
      screen.getByRole("button", { name: "Ultimi 7 giorni" }).getAttribute("aria-pressed"),
    ).toBe("true");
    expect(
      screen.getByText(/Ultimi 7 giorni ·/, { selector: ".usage-context__period" }),
    ).toBeTruthy();
    expect(screen.getByRole("columnheader", { name: "Input" })).toBeTruthy();
  });

  it("opens the conversation preview from the sidebar", () => {
    render(<App />);

    fireEvent.click(screen.getByRole("button", { name: "Conversazioni" }));

    expect(screen.getByRole("heading", { name: "Collega Usage al backend" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Dettagli run" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Loop annidati" })).toBeTruthy();
    expect(screen.getAllByText(/model_self_review/).length).toBeGreaterThan(0);
    expect(screen.getByLabelText("Scrivi un messaggio")).toBeTruthy();
    expect(window.location.hash).toBe("#/conversations/usage-client");
  });

  it("offers slash command suggestions and inserts the selected one", () => {
    render(<App />);

    fireEvent.click(screen.getByRole("button", { name: "Conversazioni" }));
    const composer = screen.getByLabelText("Scrivi un messaggio");
    fireEvent.change(composer, { target: { value: "/" } });

    expect(screen.getByRole("listbox", { name: "Comandi slash disponibili" })).toBeTruthy();
    expect(screen.getByRole("option", { name: /\/plan/ })).toBeTruthy();

    fireEvent.keyDown(composer, { key: "Enter" });
    expect((composer as HTMLTextAreaElement).value).toBe("/plan ");
  });

  it("stops and resumes the preview run without pretending to stop a process", () => {
    render(<App />);

    fireEvent.click(screen.getByRole("button", { name: "Conversazioni" }));
    expect(screen.getByText(/sta elaborando/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Ferma" }));

    expect(screen.getByRole("button", { name: "Riprendi" })).toBeTruthy();
    expect(screen.queryByText(/sta elaborando/)).toBeNull();
    expect(screen.getAllByText(/solo nell’interfaccia/).length).toBeGreaterThan(0);
  });
});
