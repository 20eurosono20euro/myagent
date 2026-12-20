import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { App } from "../App";

describe("mYagent dashboard preview", () => {
  it("renders the dashboard and clearly discloses the demo mode", () => {
    render(<App />);

    expect(
      screen.getByRole("heading", { name: "Centro di orchestrazione" }),
    ).toBeTruthy();
    expect(screen.getAllByText(/dati demo/i).length).toBeGreaterThan(0);
    expect(
      screen.getByRole("status", { name: /Stato del runtime/i }),
    ).toBeTruthy();
  });

  it("explains that planned screens are not implemented yet", () => {
    render(<App />);

    fireEvent.click(screen.getByRole("button", { name: /Conversazioni/ }));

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

  it("opens the command palette and marks planned commands explicitly", () => {
    render(<App />);

    fireEvent.click(screen.getByRole("button", { name: "Cerca o esegui un comando" }));

    expect(screen.getByRole("dialog", { name: "Menu dei comandi" })).toBeTruthy();
    expect(screen.getByRole("option", { name: /Agenti & team/ })).toBeTruthy();
    expect(screen.getByText(/sono attive Panoramica e Impostazioni/)).toBeTruthy();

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
});
