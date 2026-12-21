import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";
import { App } from "../App";
import { ActiveRuns } from "../components/ActiveRuns";

describe("mYagent desktop preview", () => {
  beforeEach(() => {
    window.location.hash = "";
  });

  it("renders a calm home without topbar and discloses the example data", () => {
    render(<App />);

    expect(screen.getByRole("heading", { name: "Bentornato." })).toBeTruthy();
    expect(screen.queryByRole("navigation", { name: "Percorso" })).toBeNull();
    expect(screen.getAllByText(/dati di esempio/i).length).toBeGreaterThan(0);
    const runtimeStatus = screen.getByText("Anteprima locale");
    expect(runtimeStatus.closest('[role="status"]')).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Da approvare" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "In corso" })).toBeTruthy();
  });

  it("exposes the sidebar as real links with current-page state", () => {
    render(<App />);

    const home = screen.getByRole("link", { name: "Home" });
    const conversations = screen.getByRole("link", { name: "Conversazioni" });
    const providers = screen.getByRole("link", { name: "Provider e chiavi" });
    const settings = screen.getByRole("link", { name: "Impostazioni" });

    expect(home.getAttribute("href")).toBe("#/");
    expect(conversations.getAttribute("href")).toBe("#/conversations/usage-client");
    expect(providers.getAttribute("href")).toBe("#/providers");
    expect(settings.getAttribute("href")).toBe("#/settings/usage");
    expect(home.getAttribute("aria-current")).toBe("page");

    fireEvent.click(conversations);
    expect(window.location.hash).toBe("#/conversations/usage-client");
    expect(conversations.getAttribute("aria-current")).toBe("page");
    expect(home.getAttribute("aria-current")).toBeNull();
  });

  it("moves focus to the main region after navigating from the sidebar", async () => {
    render(<App />);

    const settings = screen.getByRole("link", { name: "Impostazioni" });
    settings.focus();
    fireEvent.click(settings);

    await waitFor(() => {
      expect(document.activeElement).toBe(screen.getByRole("main"));
    });
  });

  it("explains why the primary actions are disabled", () => {
    render(<App />);

    fireEvent.click(screen.getByRole("link", { name: "Conversazioni" }));
    const send = screen.getByRole("button", { name: "Invia" }) as HTMLButtonElement;
    expect(send.disabled).toBe(true);
    expect(send.getAttribute("aria-describedby")).toBe("conv-send-hint");
    expect(document.getElementById("conv-send-hint")?.textContent?.trim()).toBe(
      "Scrivi prima un messaggio",
    );
    fireEvent.change(screen.getByLabelText("Scrivi un messaggio"), {
      target: { value: "Ciao" },
    });
    expect(send.disabled).toBe(false);
    expect(send.getAttribute("aria-describedby")).toBeNull();

    fireEvent.click(screen.getByRole("link", { name: "Home" }));
    fireEvent.click(screen.getByRole("button", { name: "Nuova attività" }));
    const launch = screen.getByRole("button", { name: "Avvia attività" }) as HTMLButtonElement;
    expect(launch.disabled).toBe(true);
    expect(launch.getAttribute("aria-describedby")).toContain("new-task-submit-hint");
    expect(document.getElementById("new-task-submit-hint")?.textContent?.trim()).toBe(
      "Scrivi prima un obiettivo",
    );
    fireEvent.change(screen.getByLabelText("Obiettivo"), {
      target: { value: "Analizza il repository" },
    });
    expect(launch.disabled).toBe(false);
    expect(launch.getAttribute("aria-describedby")).not.toContain("new-task-submit-hint");
  });

  it("shows a sober empty state when no run is in progress", () => {
    render(<ActiveRuns runs={[]} />);

    expect(screen.getByRole("status").textContent).toBe("Nessuna attività in corso.");
    expect(screen.queryByRole("list")).toBeNull();
  });

  it("offers only real sections in the command palette", () => {
    render(<App />);

    fireEvent.click(screen.getByRole("button", { name: "Cerca o esegui un comando" }));

    expect(screen.getByRole("dialog", { name: "Menu dei comandi" })).toBeTruthy();
    const options = screen.getAllByRole("option").map((option) => option.textContent);
    expect(options).toHaveLength(5);
    expect(options.join(" ")).toMatch(/Nuova attività/);
    expect(options.join(" ")).toMatch(/Home/);
    expect(options.join(" ")).toMatch(/Conversazioni/);
    expect(options.join(" ")).toMatch(/Provider e chiavi/);
    expect(options.join(" ")).toMatch(/Impostazioni/);
    expect(screen.queryByRole("option", { name: /Agenti & team/ })).toBeNull();
    expect(screen.queryByText(/Pianificato/)).toBeNull();

    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByRole("dialog", { name: "Menu dei comandi" })).toBeNull();
  });

  it("announces an empty command palette instead of an expanded list", () => {
    render(<App />);

    fireEvent.click(screen.getByRole("button", { name: "Cerca o esegui un comando" }));
    const input = screen.getByRole("combobox", { name: "Cerca schermate e comandi" });
    const dialog = screen.getByRole("dialog", { name: "Menu dei comandi" });
    expect(input.getAttribute("aria-expanded")).toBe("true");

    fireEvent.change(input, { target: { value: "zzzz" } });
    expect(within(dialog).getByRole("status").textContent).toContain("Nessun risultato.");
    expect(input.getAttribute("aria-expanded")).toBe("false");
    expect(screen.queryAllByRole("option")).toHaveLength(0);
  });

  it("keeps approval actions local to the preview and says so", () => {
    render(<App />);

    expect(screen.getAllByText(/Dati di esempio/).length).toBeGreaterThan(0);
    fireEvent.click(screen.getByRole("button", { name: "Approva" }));

    expect(
      screen.getByText("Decisione di esempio registrata · nessun comando eseguito."),
    ).toBeTruthy();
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

    expect(screen.getAllByText(/nessuna attività inviata/i).length).toBeGreaterThan(0);
    expect(screen.getByRole("dialog", { name: "Nuova attività" })).toBeTruthy();
  });

  it("keeps planning options behind advanced options with clear labels", () => {
    render(<App />);

    fireEvent.click(screen.getByRole("button", { name: "Nuova attività" }));
    fireEvent.click(screen.getByText("Opzioni avanzate"));
    const toggle = screen.getByRole("switch", { name: "Pianificazione automatica" });
    const planReview = screen.getByRole("switch", { name: "Revisione del piano" });
    const rounds = screen.getByLabelText("Passaggi massimi") as HTMLSelectElement;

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

    const autonomy = screen.getByRole("radio", { name: "Autonoma" });
    fireEvent.click(autonomy);
    expect(autonomy.getAttribute("aria-checked")).toBe("true");
  });

  it("does not stack the command palette on top of the composer", () => {
    render(<App />);

    fireEvent.click(screen.getByRole("button", { name: "Nuova attività" }));
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });

    expect(screen.queryByRole("dialog", { name: "Menu dei comandi" })).toBeNull();
    expect(screen.getByRole("dialog", { name: "Nuova attività" })).toBeTruthy();
  });

  it("restores focus to the opener after palette → drawer → Esc", () => {
    render(<App />);

    const search = screen.getByRole("button", { name: "Cerca o esegui un comando" });
    search.focus();
    fireEvent.click(search);
    fireEvent.click(screen.getByRole("option", { name: /Nuova attività/ }));

    expect(screen.getByRole("dialog", { name: "Nuova attività" })).toBeTruthy();
    fireEvent.keyDown(window, { key: "Escape" });

    expect(screen.queryByRole("dialog", { name: "Nuova attività" })).toBeNull();
    expect(document.activeElement).toBe(search);
  });

  it("reaches the Usage section only through Settings", () => {
    render(<App />);

    expect(screen.queryByRole("heading", { name: "Utilizzo e costi" })).toBeNull();
    fireEvent.click(screen.getByRole("link", { name: "Impostazioni" }));

    expect(screen.getByRole("heading", { name: "Impostazioni" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Utilizzo e costi" })).toBeTruthy();
    expect(
      screen.getByRole("button", { name: "Ultimi 30 giorni" }).getAttribute("aria-pressed"),
    ).toBe("true");
    expect(window.location.hash).toBe("#/settings/usage");
    expect(screen.queryByRole("button", { name: "Generale" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Provider" })).toBeNull();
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

  it("opens the conversation with details only on demand", () => {
    render(<App />);

    fireEvent.click(screen.getByRole("link", { name: "Conversazioni" }));

    expect(
      screen.getByRole("heading", { name: "Collega Utilizzo al server" }),
    ).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "Dettagli" })).toBeNull();
    expect(screen.queryByText(/Loop annidati/)).toBeNull();
    expect(screen.queryByText(/model_self_review/)).toBeNull();
    expect(screen.queryByRole("listbox", { name: "Comandi slash disponibili" })).toBeNull();
    expect(screen.getByLabelText("Scrivi un messaggio")).toBeTruthy();
    expect(screen.getByLabelText("Conversazione")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Dettagli" }));
    expect(screen.getByRole("heading", { name: "Dettagli" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Budget" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Piano" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Permessi" })).toBeTruthy();
    expect(screen.getByText("Ciclo automatico")).toBeTruthy();
    expect(screen.queryByText(/model_self_review/)).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Chiudi" }));
    expect(screen.queryByRole("heading", { name: "Dettagli" })).toBeNull();
    expect(window.location.hash).toBe("#/conversations/usage-client");
  });

  it("switches conversation from the toolbar select", () => {
    render(<App />);

    fireEvent.click(screen.getByRole("link", { name: "Conversazioni" }));
    fireEvent.change(screen.getByLabelText("Conversazione"), {
      target: { value: "license-audit" },
    });

    expect(
      screen.getByRole("heading", { name: "Audit licenze dipendenze" }),
    ).toBeTruthy();
  });

  it("does not send messages and says so inline", () => {
    render(<App />);

    fireEvent.click(screen.getByRole("link", { name: "Conversazioni" }));
    const composer = screen.getByLabelText("Scrivi un messaggio");
    fireEvent.change(composer, { target: { value: "Ciao" } });
    fireEvent.click(screen.getByRole("button", { name: "Invia" }));

    expect(screen.getByText("Non inviato: l'invio non è ancora collegato.")).toBeTruthy();
    expect((composer as HTMLTextAreaElement).value).toBe("Ciao");
  });

  it("does not offer fake slash commands", () => {
    render(<App />);

    fireEvent.click(screen.getByRole("link", { name: "Conversazioni" }));
    const composer = screen.getByLabelText("Scrivi un messaggio");
    fireEvent.change(composer, { target: { value: "/" } });

    expect(screen.queryByRole("listbox", { name: "Comandi slash disponibili" })).toBeNull();
    expect(screen.queryByRole("option", { name: /\/plan/ })).toBeNull();
  });

  it("pauses and resumes the preview run without pretending to stop a process", () => {
    render(<App />);

    fireEvent.click(screen.getByRole("link", { name: "Conversazioni" }));
    expect(screen.getByText("mYagent sta scrivendo…")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Pausa" }));

    expect(screen.getByRole("button", { name: "Riprendi" })).toBeTruthy();
    expect(screen.queryByText("mYagent sta scrivendo…")).toBeNull();
    expect(screen.getByText(/In pausa solo nell’anteprima/)).toBeTruthy();
  });

  it("opens the read-only Provider & chiavi preview from the sidebar", () => {
    render(<App />);

    fireEvent.click(screen.getByRole("link", { name: "Provider e chiavi" }));

    expect(screen.getByRole("heading", { name: "Provider e chiavi" })).toBeTruthy();
    expect(window.location.hash).toBe("#/providers");
    expect(
      screen.getByRole("link", { name: "Provider e chiavi" }).getAttribute("aria-current"),
    ).toBe("page");
    expect(document.title).toBe("mYagent · Provider e chiavi");
    expect(screen.getAllByText(/dati di esempio/i).length).toBeGreaterThan(0);
    expect(screen.getAllByRole("article")).toHaveLength(3);
    expect(screen.getAllByRole("heading", { name: "Chiavi · 2" })).toHaveLength(2);
    // Keys are masked rows nested in the provider card, never full secrets.
    expect(screen.getByText("sk-ant-…a1b2")).toBeTruthy();

    // The command palette exposes the screen as available.
    fireEvent.click(screen.getByRole("button", { name: "Cerca o esegui un comando" }));
    const option = screen.getByRole("option", { name: /Provider e chiavi/ });
    expect(option.textContent).toContain("Apri");
  });

  it("keeps providers read-only with no fake controls", () => {
    render(<App />);

    fireEvent.click(screen.getByRole("link", { name: "Provider e chiavi" }));

    expect(screen.queryByRole("button", { name: /Aggiungi chiave/ })).toBeNull();
    expect(screen.queryByRole("button", { name: /Test connessione/ })).toBeNull();
    expect(screen.queryByRole("switch")).toBeNull();
    expect(
      screen.getByText("Anteprima · dati di esempio; la gestione reale non è collegata."),
    ).toBeTruthy();
  });
});
