import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import { ConversationView } from "../components/ConversationView";
import { ProviderView } from "../components/ProviderView";
import { StartView } from "../components/StartView";
import { UsageSection } from "../components/UsageSection";
import { ViewState, type ViewStateKind } from "../components/ViewState";
import { EXAMPLE_MODE_STORAGE_KEY } from "../config/dataSource";
import { DataSourceProvider } from "../state/DataSourceProvider";

function enableExamplesInStorage() {
  window.sessionStorage.setItem(EXAMPLE_MODE_STORAGE_KEY, "1");
}

function exampleSwitch() {
  return screen.getByRole("switch", { name: "Mostra esempi" });
}

function sidebar() {
  return screen.getByRole("complementary", { name: "Navigazione principale" });
}

function openExamplesFromEmptyState() {
  fireEvent.click(screen.getByRole("button", { name: "Apri gli esempi" }));
}

describe("mYagent desktop preview", () => {
  beforeEach(() => {
    window.location.hash = "";
  });

  it("starts empty and not connected, without fixtures", () => {
    render(<App />);

    expect(screen.getByRole("heading", { name: "Nuova conversazione" })).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "Bentornato." })).toBeNull();
    expect(screen.queryByRole("heading", { name: "Da approvare" })).toBeNull();
    expect(screen.queryByRole("heading", { name: "In corso" })).toBeNull();
    expect(screen.queryByRole("navigation", { name: "Percorso" })).toBeNull();

    expect(screen.getByText("Non collegato")).toBeTruthy();

    // Un solo controllo persistente, spento di default; nessun marker.
    const toggle = exampleSwitch();
    expect(toggle.getAttribute("aria-checked")).toBe("false");
    expect(toggle.tagName).toBe("BUTTON");
    expect(screen.getAllByRole("switch", { name: "Mostra esempi" })).toHaveLength(1);
    expect(screen.queryByText(/Modalità esempio/)).toBeNull();
    expect(screen.queryByRole("note")).toBeNull();

    // Nessuna fixture da nessuna parte.
    expect(screen.queryByRole("link", { name: "Collega Utilizzo al server" })).toBeNull();
    expect(
      screen.queryByText(/Dati di esempio|Valori di esempio|Conversazione di esempio/),
    ).toBeNull();

    // Empty state della Home con causa e azione.
    expect(screen.getByRole("heading", { name: "Nessuna conversazione ancora" })).toBeTruthy();
    expect(screen.getByText(/non è ancora collegato a un server/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Apri gli esempi" })).toBeTruthy();

    // Un solo verbo per inviare: "Invia" (niente "Avvia").
    expect(screen.getByLabelText("Cosa deve fare mYagent")).toBeTruthy();
    expect(screen.getByText("L'invio non è ancora collegato.")).toBeTruthy();
    const submit = screen.getByRole("button", { name: "Invia" });
    expect((submit as HTMLButtonElement).disabled).toBe(true);
    expect(screen.queryByRole("button", { name: "Avvia" })).toBeNull();
  });

  it("keeps real sidebar links and only the four real palette commands", () => {
    render(<App />);

    const links = within(sidebar());
    expect(
      links.getByRole("link", { name: "Nuova conversazione" }).getAttribute("aria-current"),
    ).toBe("page");
    expect(links.getByRole("link", { name: "Provider e chiavi" }).getAttribute("href")).toBe(
      "#/providers",
    );
    expect(links.getByRole("link", { name: "Impostazioni" }).getAttribute("href")).toBe(
      "#/settings/usage",
    );
    expect(links.queryByRole("link", { name: "Home" })).toBeNull();
    expect(links.getByText("Conversazioni")).toBeTruthy();
    expect(links.getByText("Nessuna conversazione.")).toBeTruthy();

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

  it("shows cause and action empty states in Conversazioni, Provider e Utilizzo", () => {
    render(<App />);

    // Provider e chiavi
    fireEvent.click(within(sidebar()).getByRole("link", { name: "Provider e chiavi" }));
    expect(screen.getByRole("heading", { name: "Provider e chiavi" })).toBeTruthy();
    expect(
      screen.getByText("I servizi che mYagent può usare, con le loro chiavi."),
    ).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Nessun provider collegato" })).toBeTruthy();
    expect(screen.getByText(/non ci sono provider né chiavi da mostrare/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Apri gli esempi" })).toBeTruthy();
    expect(screen.queryByRole("article")).toBeNull();

    // Impostazioni > Utilizzo
    fireEvent.click(within(sidebar()).getByRole("link", { name: "Impostazioni" }));
    expect(screen.getByRole("heading", { name: "Utilizzo e costi" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Nessun consumo da mostrare" })).toBeTruthy();
    expect(screen.getByText(/non ci sono dati di utilizzo/)).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
    expect(screen.queryByRole("group", { name: "Periodo di utilizzo" })).toBeNull();
    expect(screen.queryByText("Altre sezioni in arrivo.")).toBeNull();

    // Conversazioni: raggiunta dalla palette, senza fixture.
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    fireEvent.click(screen.getByRole("option", { name: /Conversazioni/ }));
    expect(screen.getByRole("heading", { name: "Conversazioni" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Nessuna conversazione ancora" })).toBeTruthy();
    expect(screen.getByText(/non ci sono conversazioni salvate in locale/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Apri gli esempi" })).toBeTruthy();
    expect(screen.queryByLabelText("Scrivi un messaggio")).toBeNull();
    expect(window.location.hash).toBe("#/conversations/usage-client");
  });

  it("enables example mode across all views with one persistent marker", () => {
    const first = render(<App />);
    expect(exampleSwitch().getAttribute("aria-checked")).toBe("false");
    fireEvent.click(exampleSwitch());
    expect(exampleSwitch().getAttribute("aria-checked")).toBe("true");
    expect(window.sessionStorage.getItem(EXAMPLE_MODE_STORAGE_KEY)).toBe("1");

    // Un solo marker, nella sidebar sticky (visibile anche su mobile).
    expect(screen.getAllByRole("note")).toHaveLength(1);
    expect(screen.getByRole("note").textContent).toMatch(/Modalità esempio: dati inventati/);
    expect(screen.getByText("Non collegato")).toBeTruthy();

    // Sidebar e Home mostrano le conversazioni di esempio.
    const side = within(sidebar());
    expect(side.getByText("Conversazioni di esempio")).toBeTruthy();
    expect(
      side.getByRole("link", { name: "Collega Utilizzo al server" }).getAttribute("href"),
    ).toBe("#/conversations/usage-client");
    const main = within(screen.getByRole("main"));
    expect(main.getByRole("heading", { name: "Conversazioni di esempio" })).toBeTruthy();
    expect(main.getAllByRole("link")).toHaveLength(3);

    // Provider mostra le fixture generiche.
    fireEvent.click(side.getByRole("link", { name: "Provider e chiavi" }));
    expect(screen.getAllByRole("article")).toHaveLength(3);
    expect(screen.getByRole("heading", { name: "Provider di esempio A" })).toBeTruthy();
    expect(screen.getByRole("note").textContent).toMatch(/Modalità esempio/);

    // Utilizzo mostra la tabella con modelli generici.
    fireEvent.click(within(sidebar()).getByRole("link", { name: "Impostazioni" }));
    expect(screen.getByText("Modello di esempio 1")).toBeTruthy();
    expect(screen.queryByText(/Nessun consumo da mostrare/)).toBeNull();

    // La preferenza sopravvive al rimontaggio nella stessa sessione.
    first.unmount();
    render(<App />);
    expect(exampleSwitch().getAttribute("aria-checked")).toBe("true");
    expect(screen.getByRole("note").textContent).toMatch(/Modalità esempio/);
    expect(screen.getByText("Modello di esempio 1")).toBeTruthy();
  });

  it("turns example mode off again and restores empty states", () => {
    enableExamplesInStorage();
    render(<App />);
    fireEvent.click(within(sidebar()).getByRole("link", { name: "Provider e chiavi" }));
    expect(screen.getAllByRole("article")).toHaveLength(3);

    fireEvent.click(exampleSwitch());
    expect(exampleSwitch().getAttribute("aria-checked")).toBe("false");
    expect(window.sessionStorage.getItem(EXAMPLE_MODE_STORAGE_KEY)).toBeNull();
    expect(screen.queryByRole("note")).toBeNull();
    expect(screen.queryByRole("article")).toBeNull();
    expect(screen.getByRole("heading", { name: "Nessun provider collegato" })).toBeTruthy();
    expect(
      within(sidebar()).queryByRole("link", { name: "Collega Utilizzo al server" }),
    ).toBeNull();
  });

  it("opens examples from an empty-state action", () => {
    render(<App />);
    fireEvent.click(within(sidebar()).getByRole("link", { name: "Provider e chiavi" }));
    openExamplesFromEmptyState();

    expect(exampleSwitch().getAttribute("aria-checked")).toBe("true");
    expect(window.sessionStorage.getItem(EXAMPLE_MODE_STORAGE_KEY)).toBe("1");
    expect(screen.getAllByRole("article")).toHaveLength(3);
    expect(screen.getByRole("note").textContent).toMatch(/Modalità esempio/);
  });

  it("opens an example conversation with honest, generic content", () => {
    enableExamplesInStorage();
    render(<App />);
    fireEvent.click(within(sidebar()).getByRole("link", { name: "Collega Utilizzo al server" }));

    expect(screen.getByRole("heading", { name: "Collega Utilizzo al server" })).toBeTruthy();
    expect(window.location.hash).toBe("#/conversations/usage-client");
    expect(screen.getByLabelText("Scrivi un messaggio")).toBeTruthy();
    expect(screen.getByText(/Risposta di esempio/)).toBeTruthy();
    expect(screen.getByText("Esempio di lettura file")).toBeTruthy();
    expect(screen.getByText("Esempio di comando")).toBeTruthy();
    expect(screen.getByRole("note").textContent).toMatch(/Modalità esempio/);

    for (const absent of [
      "Fatto:",
      "I test passano",
      "12 test superati",
      "42 pacchetti",
      "36 superati",
      "Conversazione di esempio · nessun server collegato.",
    ]) {
      expect(screen.queryByText(new RegExp(absent))).toBeNull();
    }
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
      within(sidebar())
        .getByRole("link", { name: "Collega Utilizzo al server" })
        .getAttribute("aria-current"),
    ).toBe("page");
  });

  it("switches conversation from the header select and updates the hash", async () => {
    enableExamplesInStorage();
    render(<App />);

    fireEvent.click(within(sidebar()).getByRole("link", { name: "Collega Utilizzo al server" }));
    fireEvent.change(screen.getByLabelText("Conversazione"), {
      target: { value: "license-audit" },
    });

    expect(screen.getByRole("heading", { name: "Audit licenze dipendenze" })).toBeTruthy();
    expect(window.location.hash).toBe("#/conversations/license-audit");
    await waitFor(() =>
      expect(
        within(sidebar())
          .getByRole("link", { name: "Audit licenze dipendenze" })
          .getAttribute("aria-current"),
      ).toBe("page"),
    );
  });

  it("honours a deep-linked conversation only when examples are on", () => {
    window.location.hash = "#/conversations/license-audit";
    const { unmount } = render(<App />);

    expect(screen.getByRole("heading", { name: "Conversazioni" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Nessuna conversazione ancora" })).toBeTruthy();
    expect(screen.queryByText("Audit licenze dipendenze")).toBeNull();
    expect(screen.queryByLabelText("Scrivi un messaggio")).toBeNull();

    enableExamplesInStorage();
    unmount();
    render(<App />);
    expect(screen.getByRole("heading", { name: "Audit licenze dipendenze" })).toBeTruthy();
    expect(screen.getByLabelText("Conversazione")).toBeTruthy();
  });

  it("shows a deep-linked conversation as soon as example mode is enabled", () => {
    window.location.hash = "#/conversations/license-audit";
    render(<App />);
    expect(screen.getByRole("heading", { name: "Conversazioni" })).toBeTruthy();

    fireEvent.click(exampleSwitch());
    expect(screen.getByRole("heading", { name: "Audit licenze dipendenze" })).toBeTruthy();
    expect(
      within(sidebar())
        .getByRole("link", { name: "Audit licenze dipendenze" })
        .getAttribute("aria-current"),
    ).toBe("page");
  });

  it("does not send the start composer, keeps the draft and options across views", () => {
    render(<App />);

    const composer = screen.getByLabelText("Cosa deve fare mYagent");
    fireEvent.change(composer, { target: { value: "Analizza il repository" } });
    const submit = screen.getByRole("button", { name: "Invia" });
    expect((submit as HTMLButtonElement).disabled).toBe(false);
    fireEvent.click(submit);

    expect(screen.getByText("Non inviato: l'invio non è ancora collegato.")).toBeTruthy();
    expect((composer as HTMLTextAreaElement).value).toBe("Analizza il repository");
    expect(screen.queryByRole("dialog")).toBeNull();

    // Opzioni avanzate: chiuse non sono nel DOM; i valori scelti restano.
    fireEvent.click(screen.getByText("Opzioni avanzate"));
    const rounds = screen.getByLabelText("Passaggi massimi") as HTMLSelectElement;
    fireEvent.change(rounds, { target: { value: "3" } });
    const mode = screen.getByLabelText("Modalità di permesso") as HTMLSelectElement;
    fireEvent.change(mode, { target: { value: "auto-review" } });

    // Cambio vista e ritorno: bozza e opzioni sopravvivono in sessionStorage.
    fireEvent.click(within(sidebar()).getByRole("link", { name: "Provider e chiavi" }));
    fireEvent.click(within(sidebar()).getByRole("link", { name: "Nuova conversazione" }));
    expect((screen.getByLabelText("Cosa deve fare mYagent") as HTMLTextAreaElement).value).toBe(
      "Analizza il repository",
    );
    expect(screen.queryByRole("switch", { name: "Pianificazione automatica" })).toBeNull();
    fireEvent.click(screen.getByText("Opzioni avanzate"));
    expect((screen.getByLabelText("Passaggi massimi") as HTMLSelectElement).value).toBe("3");
    expect((screen.getByLabelText("Modalità di permesso") as HTMLSelectElement).value).toBe(
      "auto-review",
    );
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

  it("keeps a separate draft per conversation and across views", () => {
    enableExamplesInStorage();
    render(<App />);
    fireEvent.click(within(sidebar()).getByRole("link", { name: "Collega Utilizzo al server" }));

    fireEvent.change(screen.getByLabelText("Scrivi un messaggio"), {
      target: { value: "Bozza per Utilizzo" },
    });
    fireEvent.change(screen.getByLabelText("Conversazione"), {
      target: { value: "license-audit" },
    });
    expect((screen.getByLabelText("Scrivi un messaggio") as HTMLTextAreaElement).value).toBe("");
    fireEvent.change(screen.getByLabelText("Scrivi un messaggio"), {
      target: { value: "Bozza per licenze" },
    });

    fireEvent.change(screen.getByLabelText("Conversazione"), {
      target: { value: "usage-client" },
    });
    expect((screen.getByLabelText("Scrivi un messaggio") as HTMLTextAreaElement).value).toBe(
      "Bozza per Utilizzo",
    );

    // Uscita e rientro nella vista: la bozza del thread sopravvive.
    fireEvent.click(within(sidebar()).getByRole("link", { name: "Provider e chiavi" }));
    fireEvent.click(within(sidebar()).getByRole("link", { name: "Collega Utilizzo al server" }));
    expect((screen.getByLabelText("Scrivi un messaggio") as HTMLTextAreaElement).value).toBe(
      "Bozza per Utilizzo",
    );
  });

  it("does not send messages and says so inline", () => {
    enableExamplesInStorage();
    render(<App />);
    fireEvent.click(within(sidebar()).getByRole("link", { name: "Collega Utilizzo al server" }));
    const composer = screen.getByLabelText("Scrivi un messaggio");
    fireEvent.change(composer, { target: { value: "Ciao" } });
    fireEvent.click(screen.getByRole("button", { name: "Invia" }));

    expect(screen.getByText("Non inviato: l'invio non è ancora collegato.")).toBeTruthy();
    expect((composer as HTMLTextAreaElement).value).toBe("Ciao");
  });

  it("does not offer fake slash commands", () => {
    enableExamplesInStorage();
    render(<App />);
    fireEvent.click(within(sidebar()).getByRole("link", { name: "Collega Utilizzo al server" }));
    const composer = screen.getByLabelText("Scrivi un messaggio");
    fireEvent.change(composer, { target: { value: "/" } });

    expect(screen.queryByRole("listbox", { name: "Comandi slash disponibili" })).toBeNull();
    expect(screen.queryByRole("option", { name: /\/plan/ })).toBeNull();
  });

  it("opens Provider e chiavi as a read-only list of generic examples", () => {
    enableExamplesInStorage();
    render(<App />);

    fireEvent.click(within(sidebar()).getByRole("link", { name: "Provider e chiavi" }));

    const main = screen.getByRole("main");
    expect(screen.getByRole("heading", { name: "Provider e chiavi" })).toBeTruthy();
    expect(window.location.hash).toBe("#/providers");
    expect(document.title).toBe("mYagent · Provider e chiavi");
    expect(
      within(sidebar())
        .getByRole("link", { name: "Provider e chiavi" })
        .getAttribute("aria-current"),
    ).toBe("page");
    expect(within(main).getAllByRole("article")).toHaveLength(3);
    expect(within(main).getAllByRole("list", { name: /^Chiavi di / })).toHaveLength(3);
    expect(within(main).getAllByText(/^Priorità \d+ · peso \d+$/)).toHaveLength(5);
    expect(within(main).getByText("chiave-esempio-…a1b2")).toBeTruthy();
    expect(within(main).getByText(/Troppe richieste: riprova tra 4 min\./)).toBeTruthy();
    expect(within(main).getByText(/La chiave non è più valida: va sostituita\./)).toBeTruthy();
    expect(within(main).queryByText(/sk-ant|sk-proj|anthropic\.com|openai\.com/i)).toBeNull();
    expect(within(main).queryByRole("button")).toBeNull();
    expect(within(main).queryByRole("switch")).toBeNull();
    expect(within(main).queryByText(/Aggiungi chiave|Test connessione/)).toBeNull();
  });

  it("highlights the estimated cost and uses generic model names in example Usage", () => {
    enableExamplesInStorage();
    render(<App />);
    fireEvent.click(within(sidebar()).getByRole("link", { name: "Impostazioni" }));

    expect(screen.getByRole("heading", { name: "Impostazioni" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Utilizzo e costi" })).toBeTruthy();
    expect(
      screen.getByRole("button", { name: "Ultimi 30 giorni" }).getAttribute("aria-pressed"),
    ).toBe("true");
    expect(document.querySelector(".usage-cost")?.textContent).toMatch(/71[.,]85/);
    expect(screen.getByText("costo stimato")).toBeTruthy();
    expect(document.querySelector(".usage-context__period")?.textContent).toContain(
      "Ultimi 30 giorni",
    );
    expect(screen.getAllByText(/^Modello di esempio \d$/)).toHaveLength(5);
    expect(screen.queryByText(/Claude|GPT|DeepSeek|Gemini|Qwen/)).toBeNull();
    expect(screen.getByRole("columnheader", { name: "Input" })).toBeTruthy();
    expect(screen.queryByText("Altre sezioni in arrivo.")).toBeNull();
    expect(screen.queryByText(/Valori di esempio|Dati di esempio/)).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Ultimi 7 giorni" }));
    expect(
      screen.getByRole("button", { name: "Ultimi 7 giorni" }).getAttribute("aria-pressed"),
    ).toBe("true");
    expect(document.querySelector(".usage-context__period")?.textContent).toContain(
      "Ultimi 7 giorni",
    );
    expect(document.querySelector(".usage-cost")?.textContent).toMatch(/17[.,]24/);
    expect(screen.getByRole("columnheader", { name: "Input" })).toBeTruthy();
  });

  it("keeps Cerca, stato, esempi e toggle senza duplicati nel DOM", () => {
    enableExamplesInStorage();
    render(<App />);

    expect(screen.getAllByRole("button", { name: "Cerca o esegui un comando" })).toHaveLength(1);
    expect(screen.getAllByText("Non collegato")).toHaveLength(1);
    expect(screen.getAllByRole("switch", { name: "Mostra esempi" })).toHaveLength(1);
    expect(screen.getAllByRole("note")).toHaveLength(1);
    expect(
      within(sidebar()).getAllByRole("link", {
        name: /Collega Utilizzo|Audit licenze|Riorganizza/,
      }),
    ).toHaveLength(3);
    // Anche Home espone gli esempi: su mobile restano raggiungibili.
    expect(within(screen.getByRole("main")).getAllByRole("link")).toHaveLength(3);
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
    enableExamplesInStorage();
    render(<App />);

    fireEvent.click(within(sidebar()).getByRole("link", { name: "Collega Utilizzo al server" }));
    fireEvent.click(within(sidebar()).getByRole("link", { name: "Nuova conversazione" }));

    expect(screen.getByRole("heading", { name: "Nuova conversazione" })).toBeTruthy();
    expect(window.location.hash).toBe("#/");
  });

  it("keeps the current view when using the skip link", () => {
    enableExamplesInStorage();
    render(<App />);

    fireEvent.click(within(sidebar()).getByRole("link", { name: "Provider e chiavi" }));
    fireEvent.click(screen.getByRole("link", { name: "Vai al contenuto" }));

    expect(window.location.hash).toBe("#/providers");
    expect(screen.getByRole("heading", { name: "Provider e chiavi" })).toBeTruthy();
    expect(document.activeElement).toBe(screen.getByRole("main"));
  });

  it("keeps Ctrl+K opening the palette on the start screen", () => {
    render(<App />);

    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    expect(screen.getByRole("dialog", { name: "Menu dei comandi" })).toBeTruthy();
  });
});

describe("stati preparati per il collegamento al backend", () => {
  it("renders every ViewState kind with its role", () => {
    const kinds: ViewStateKind[] = ["empty", "loading", "error", "offline", "permission"];
    for (const kind of kinds) {
      const { unmount } = render(
        <ViewState
          kind={kind}
          title={`Titolo ${kind}`}
          cause={`Causa ${kind}`}
          action={
            <button type="button" className="button button--ghost">
              Azione
            </button>
          }
        />,
      );
      const heading = screen.getByRole("heading", { name: `Titolo ${kind}` });
      expect(heading).toBeTruthy();
      expect(screen.getByText(`Causa ${kind}`)).toBeTruthy();
      expect(screen.getByRole("button", { name: "Azione" })).toBeTruthy();
      const section = heading.closest("section");
      expect(section?.className).toContain(`view-state--${kind}`);
      expect(section?.getAttribute("role")).toBe(
        kind === "loading" || kind === "offline"
          ? "status"
          : kind === "error" || kind === "permission"
            ? "alert"
            : null,
      );
      unmount();
    }
  });

  it("shows loading, error, offline and permission states in the views, with retry", () => {
    const onRetry = vi.fn();
    const { rerender } = render(
      <DataSourceProvider>
        <ProviderView status="loading" />
      </DataSourceProvider>,
    );
    expect(screen.getByRole("status").textContent).toMatch(/Caricamento in corso/);
    expect(screen.getByRole("heading", { name: "Provider e chiavi" })).toBeTruthy();

    rerender(
      <DataSourceProvider>
        <ProviderView status="error" onRetry={onRetry} />
      </DataSourceProvider>,
    );
    expect(screen.getByRole("alert").textContent).toMatch(
      /Non è stato possibile caricare i dati/,
    );
    fireEvent.click(screen.getByRole("button", { name: "Riprova" }));
    expect(onRetry).toHaveBeenCalledTimes(1);

    rerender(
      <DataSourceProvider>
        <ProviderView status="offline" onRetry={onRetry} />
      </DataSourceProvider>,
    );
    expect(screen.getByRole("status").textContent).toMatch(/Server non raggiungibile/);

    rerender(
      <DataSourceProvider>
        <ProviderView status="permission" />
      </DataSourceProvider>,
    );
    expect(screen.getByRole("alert").textContent).toMatch(/Permesso negato/);

    rerender(
      <DataSourceProvider>
        <UsageSection status="offline" onRetry={onRetry} />
      </DataSourceProvider>,
    );
    expect(screen.getByRole("status").textContent).toMatch(/Server non raggiungibile/);
    expect(screen.queryByRole("table")).toBeNull();

    rerender(
      <DataSourceProvider>
        <ConversationView status="loading" />
      </DataSourceProvider>,
    );
    expect(screen.getByRole("status").textContent).toMatch(/Caricamento in corso/);
    expect(screen.getByRole("heading", { name: "Conversazioni" })).toBeTruthy();

    rerender(
      <DataSourceProvider>
        <StartView onNavigate={() => undefined} status="permission" />
      </DataSourceProvider>,
    );
    expect(screen.getByRole("alert").textContent).toMatch(/Permesso negato/);
    expect(screen.getByRole("heading", { name: "Nuova conversazione" })).toBeTruthy();
  });
});
