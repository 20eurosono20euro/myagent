import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import { ConversationView } from "../components/ConversationView";
import { ProviderView } from "../components/ProviderView";
import { StartView } from "../components/StartView";
import { SettingsView } from "../components/SettingsView";
import { formatTokens, UsageSection } from "../components/UsageSection";
import { ViewState, type ViewStateKind } from "../components/ViewState";
import { attachTextFiles } from "../components/TextAttach";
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
    // Il ripristino dell'ultima vista non deve contaminare i montaggi.
    window.localStorage.removeItem("myagent.ultima-vista");
    window.localStorage.removeItem("myagent.aspetto");
    window.localStorage.removeItem("myagent.conversazioni-fissate");
    window.localStorage.removeItem("myagent.feedback-risposte");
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

    // Gerarchia Home: il composer precede lo stato vuoto nel DOM (e a video),
    // così l'azione primaria non è spinta sotto la piega su mobile.
    const composer = screen.getByLabelText("Cosa deve fare mYagent");
    const emptyHeading = screen.getByRole("heading", {
      name: "Nessuna conversazione ancora",
    });
    expect(
      composer.compareDocumentPosition(emptyHeading) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();

    // Un solo verbo per inviare: "Invia" (niente "Avvia").
    expect(screen.getByLabelText("Cosa deve fare mYagent")).toBeTruthy();
    expect(screen.getByText("L'invio non è ancora collegato.")).toBeTruthy();
    const submit = screen.getByRole("button", { name: "Invia" });
    expect((submit as HTMLButtonElement).disabled).toBe(true);
    expect(screen.queryByRole("button", { name: "Avvia" })).toBeNull();
  });

  it("keeps real sidebar links and only the five real palette commands", () => {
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

    const palette = screen.getByRole("dialog", { name: "Menu dei comandi" });
    // Dentro la palette: fuori ci sono anche le opzioni del select Permessi.
    const options = within(palette)
      .getAllByRole("option")
      .map((option) => option.textContent);
    expect(options).toHaveLength(5);
    expect(options.join(" ")).toMatch(/Nuova conversazione/);
    expect(options.join(" ")).toMatch(/Conversazioni/);
    expect(options.join(" ")).toMatch(/Provider e chiavi/);
    expect(options.join(" ")).toMatch(/Impostazioni/);
    expect(options.join(" ")).toMatch(/Stato e diagnostica/);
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
    // La palette non punta a un thread di esempio specifico.
    expect(window.location.hash).toBe("#/conversations");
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
    // 3 conversazioni di esempio + link Provider della guida iniziale.
    expect(main.getAllByRole("link")).toHaveLength(4);

    // Provider mostra le fixture generiche.
    fireEvent.click(side.getByRole("link", { name: "Provider e chiavi" }));
    expect(screen.getAllByRole("article")).toHaveLength(3);
    expect(screen.getByRole("heading", { name: "Provider di esempio A" })).toBeTruthy();
    // Specifiche del provider con etichette coerenti (maiuscola iniziale).
    expect(screen.getAllByText(/Adattatore/)).toHaveLength(3);
    expect(screen.getAllByText(/Indirizzo/)).toHaveLength(3);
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
    expect(screen.getAllByText(/Risposta di esempio/).length).toBeGreaterThan(0);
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
    expect(screen.queryByRole("listbox", { name: "Comandi rapidi" })).toBeNull();
    // La voce recente attiva resta coerente con la sidebar.
    expect(
      within(sidebar())
        .getByRole("link", { name: "Collega Utilizzo al server" })
        .getAttribute("aria-current"),
    ).toBe("page");
  });

  it("pins a conversation to the top of the sidebar and persists it", () => {
    enableExamplesInStorage();
    render(<App />);
    const side = within(sidebar());
    expect(side.queryByText("Fissate")).toBeNull();

    fireEvent.click(
      side.getByRole("button", {
        name: "Fissa «Collega Utilizzo al server» in cima all'elenco",
      }),
    );

    // Gruppo «Fissate» in cima, voce non duplicata, scelta salvata.
    expect(side.getByText("Fissate")).toBeTruthy();
    expect(
      side.getAllByRole("link", { name: "Collega Utilizzo al server" }),
    ).toHaveLength(1);
    expect(
      side
        .getByRole("button", {
          name: "Rimuovi «Collega Utilizzo al server» dalle fissate",
        })
        .getAttribute("aria-pressed"),
    ).toBe("true");
    expect(window.localStorage.getItem("myagent.conversazioni-fissate")).toBe(
      '["usage-client"]',
    );

    fireEvent.click(
      side.getByRole("button", {
        name: "Rimuovi «Collega Utilizzo al server» dalle fissate",
      }),
    );
    expect(side.queryByText("Fissate")).toBeNull();
    expect(
      window.localStorage.getItem("myagent.conversazioni-fissate"),
    ).toBeNull();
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
    const mode = screen.getByLabelText("Permessi") as HTMLSelectElement;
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
    expect((screen.getByLabelText("Permessi") as HTMLSelectElement).value).toBe(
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
    const mode = screen.getByLabelText("Permessi") as HTMLSelectElement;
    expect(mode.value).toBe("workspace-write");
    expect(screen.getByRole("option", { name: "Sola lettura" })).toBeTruthy();
    fireEvent.change(mode, { target: { value: "auto-review" } });
    expect(mode.value).toBe("auto-review");
    expect(screen.getByText(/Un modello rivede le azioni rischiose/)).toBeTruthy();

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

  it("recalls previous prompts with arrows only from an empty composer", () => {
    enableExamplesInStorage();
    render(<App />);
    fireEvent.click(within(sidebar()).getByRole("link", { name: "Audit licenze dipendenze" }));
    const composer = screen.getByLabelText("Scrivi un messaggio") as HTMLTextAreaElement;

    // Freccia su a campo vuoto: richiama il prompt utente del thread.
    fireEvent.keyDown(composer, { key: "ArrowUp" });
    expect(composer.value).toContain("controlla le licenze");
    // Freccia giù oltre la voce più recente: torna al campo vuoto.
    fireEvent.keyDown(composer, { key: "ArrowDown" });
    expect(composer.value).toBe("");

    // Con testo scritto le frecce restano del caret (editing multiriga).
    fireEvent.change(composer, { target: { value: "prima riga\nseconda riga" } });
    fireEvent.keyDown(composer, { key: "ArrowUp" });
    expect(composer.value).toBe("prima riga\nseconda riga");

    // Home: i prompt tentati in sessione si richiamano in ordine inverso.
    fireEvent.click(within(sidebar()).getByRole("link", { name: "Nuova conversazione" }));
    const home = screen.getByLabelText("Cosa deve fare mYagent") as HTMLTextAreaElement;
    for (const text of ["Primo prompt", "Secondo prompt"]) {
      fireEvent.change(home, { target: { value: text } });
      fireEvent.click(screen.getByRole("button", { name: "Invia" }));
      fireEvent.change(home, { target: { value: "" } });
    }
    fireEvent.keyDown(home, { key: "ArrowUp" });
    expect(home.value).toBe("Secondo prompt");
    fireEvent.keyDown(home, { key: "ArrowUp" });
    expect(home.value).toBe("Primo prompt");
    fireEvent.keyDown(home, { key: "ArrowDown" });
    expect(home.value).toBe("Secondo prompt");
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

  it("offers only real slash commands and navigates with Enter", () => {
    enableExamplesInStorage();
    render(<App />);
    fireEvent.click(within(sidebar()).getByRole("link", { name: "Collega Utilizzo al server" }));
    const composer = screen.getByLabelText("Scrivi un messaggio");
    fireEvent.focus(composer);
    fireEvent.change(composer, { target: { value: "/" } });

    const list = screen.getByRole("listbox", { name: "Comandi rapidi" });
    const options = within(list).getAllByRole("option");
    expect(options.map((option) => option.textContent)).toEqual([
      expect.stringContaining("/nuova"),
      expect.stringContaining("/conversazioni"),
      expect.stringContaining("/provider"),
      expect.stringContaining("/utilizzo"),
      expect.stringContaining("/stato"),
    ]);
    // Nessun comando che richieda il backend finché non esiste davvero.
    for (const fake of ["/plan", "/costo", "/compatta", "/esporta", "/diagnostica"]) {
      expect(screen.queryByRole("option", { name: new RegExp(fake) })).toBeNull();
    }
    fireEvent.change(composer, { target: { value: "/prov" } });
    fireEvent.keyDown(composer, { key: "Enter" });
    expect(window.location.hash).toBe("#/providers");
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
    // «peso N» è uno span nowrap: il testo meta è spezzato in due nodi.
    expect(
      within(main).getAllByText(
        (_content, element) =>
          element?.classList.contains("provider-key__meta") === true &&
          /^Priorità \d+ · peso \d+$/.test(
            element.textContent?.replace(/\s+/g, " ").trim() ?? "",
          ),
      ),
    ).toHaveLength(5);
    expect(within(main).getByText("chiave-esempio-…a1b2")).toBeTruthy();
    expect(within(main).getByText(/Troppe richieste: riprova tra 4 min\./)).toBeTruthy();
    expect(within(main).getByText(/La chiave non è più valida: va sostituita\./)).toBeTruthy();
    expect(within(main).queryByText(/sk-ant|sk-proj|anthropic\.com|openai\.com/i)).toBeNull();
    // Read-only: gli unici controlli sono i filtri locali dell'elenco
    // (radiogroup a scelta singola), nessuna azione su provider o chiavi.
    expect(within(main).queryAllByRole("button")).toHaveLength(0);
    expect(
      within(main)
        .getAllByRole("radio")
        .map((radio) => radio.textContent?.replace(/\s+/g, " ").trim()),
    ).toEqual(["Tutti3", "Da controllare2", "Budget a rischio1", "Senza chiavi0"]);
    expect(within(main).queryByRole("switch")).toBeNull();
    expect(within(main).queryByText(/Aggiungi chiave|Test connessione/)).toBeNull();

    // Ricerca locale per etichetta chiave + stato, poi reset dallo
    // stato vuoto filtrato.
    fireEvent.change(within(main).getByLabelText("Cerca provider o chiavi"), {
      target: { value: "riserva pausa" },
    });
    expect(within(main).getAllByRole("article")).toHaveLength(1);
    expect(within(main).getByText("1 di 3 provider")).toBeTruthy();
    fireEvent.change(within(main).getByLabelText("Cerca provider o chiavi"), {
      target: { value: "inesistente" },
    });
    expect(within(main).queryAllByRole("article")).toHaveLength(0);
    fireEvent.click(within(main).getByRole("button", { name: "Mostra tutti i provider" }));
    expect(within(main).getAllByRole("article")).toHaveLength(3);
  });

  it("highlights the estimated cost and uses generic model names in example Usage", () => {
    enableExamplesInStorage();
    render(<App />);
    fireEvent.click(within(sidebar()).getByRole("link", { name: "Impostazioni" }));

    expect(screen.getByRole("heading", { name: "Impostazioni" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Utilizzo e costi" })).toBeTruthy();
    expect(
      screen.getByRole("radio", { name: "Ultimi 30 giorni" }).getAttribute("aria-checked"),
    ).toBe("true");
    expect(document.querySelector(".usage-cost")?.textContent).toMatch(/71[.,]85/);
    expect(screen.getByText("costo stimato")).toBeTruthy();
    expect(document.querySelector(".usage-context__period")?.textContent).toContain(
      "Ultimi 30 giorni",
    );
    expect(screen.getAllByText(/^Modello di esempio \d$/)).toHaveLength(5);
    // Raggruppamento migliaia coerente anche sotto 10.000 richieste.
    expect(screen.getByText("4.820")).toBeTruthy();
    expect(screen.queryByText(/Claude|GPT|DeepSeek|Gemini|Qwen/)).toBeNull();
    expect(screen.getByRole("columnheader", { name: "Input" })).toBeTruthy();
    // Nessuna colonna sparisce su schermi stretti: la tabella scorre.
    for (const name of ["Modello", "Richieste", "Output", "Cache", "Costo"]) {
      expect(screen.getByRole("columnheader", { name })).toBeTruthy();
    }
    expect(screen.queryByText("Altre sezioni in arrivo.")).toBeNull();
    // A schermo nessun marcatore duplicato: quello «Dati di esempio»
    // esiste solo per la stampa (classe print-meta, nascosta a schermo).
    expect(document.querySelector(".print-meta")?.textContent).toContain(
      "Dati di esempio",
    );

    fireEvent.click(screen.getByRole("radio", { name: "Ultimi 7 giorni" }));
    expect(
      screen.getByRole("radio", { name: "Ultimi 7 giorni" }).getAttribute("aria-checked"),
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
    // In main: 3 conversazioni di esempio + link Provider della guida.
    expect(within(screen.getByRole("main")).getAllByRole("link")).toHaveLength(4);
    expect(
      within(screen.getByRole("main")).getByRole("link", { name: "Provider e chiavi" }),
    ).toBeTruthy();
  });

  it("shows the first-run guide with real steps, hides it persistently and reopens it from Stato", async () => {
    window.localStorage.removeItem("myagent.guida-iniziale");
    const { unmount } = render(<App />);

    expect(screen.getByRole("heading", { name: "Per iniziare" })).toBeTruthy();
    expect(screen.getByText("Collega un provider")).toBeTruthy();
    expect(screen.getByText("Prova con gli esempi")).toBeTruthy();
    expect(screen.getByText("Scegli i permessi")).toBeTruthy();
    expect(screen.getAllByText("Da fare")).toHaveLength(2);

    fireEvent.click(screen.getByRole("button", { name: "Nascondi la guida" }));
    expect(screen.queryByRole("heading", { name: "Per iniziare" })).toBeNull();
    expect(window.localStorage.getItem("myagent.guida-iniziale")).toBe("nascosta");
    await waitFor(() =>
      expect(document.activeElement?.id).toBe("main-content"),
    );
    unmount();

    // Riapertura da Impostazioni > Stato, poi la guida torna in Home.
    window.location.hash = "#/settings/stato";
    render(<App />);
    fireEvent.click(
      screen.getByRole("button", { name: "Mostra la guida iniziale" }),
    );
    expect(window.localStorage.getItem("myagent.guida-iniziale")).toBeNull();
    fireEvent.click(
      within(sidebar()).getByRole("link", { name: "Nuova conversazione" }),
    );
    expect(screen.getByRole("heading", { name: "Per iniziare" })).toBeTruthy();
    window.localStorage.removeItem("myagent.guida-iniziale");
  });

  it("navigates from the palette to a section and focuses main", () => {
    render(<App />);

    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    fireEvent.click(screen.getByRole("option", { name: /^Impostazioni/ }));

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
      // Live region solo sul testo: la sezione resta sezione e il
      // pulsante azione sta fuori dalla region annunciata.
      expect(section?.getAttribute("role")).toBeNull();
      const expectedRole =
        kind === "loading" || kind === "offline"
          ? "status"
          : kind === "error" || kind === "permission"
            ? "alert"
            : null;
      if (expectedRole) {
        const region = screen.getByRole(expectedRole);
        expect(region.textContent).toContain(`Titolo ${kind}`);
        expect(region.textContent).not.toContain("Azione");
      }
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

  it("moves focus to main when opening examples from the empty state", async () => {
    render(<App />);
    const button = screen.getByRole("button", { name: "Apri gli esempi" });
    button.focus();
    fireEvent.click(button);
    expect(screen.getByText(/Modalità esempio/)).toBeTruthy();
    await waitFor(() => {
      expect(document.activeElement?.id).toBe("main-content");
    });
  });

  it("does not match routes by bare prefix", () => {
    window.location.hash = "#/providersXYZ";
    render(<App />);
    // Né Provider né home silenziosa: hash ignoto = pagina non trovata.
    expect(screen.getByRole("heading", { name: "Pagina non trovata" })).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "Provider e chiavi" })).toBeNull();
    expect(screen.queryByRole("heading", { name: "Nuova conversazione" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Vai a Nuova conversazione" }));
    expect(screen.getByRole("heading", { name: "Nuova conversazione" })).toBeTruthy();
    expect(window.location.hash).toBe("#/");
  });

  it("keeps the palette empty message outside the listbox", () => {
    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: "Cerca o esegui un comando" }));
    fireEvent.change(screen.getByLabelText(/Cerca schermate/), {
      target: { value: "zzz-inesistente" },
    });
    // Visibile (aria-hidden) + live region sr-only sempre montata.
    const empties = screen.getAllByText("Nessun risultato per «zzz-inesistente».");
    expect(empties).toHaveLength(2);
    expect(
      empties.some((el) => el.getAttribute("role") === "status"),
    ).toBe(true);
    for (const empty of empties) {
      expect(empty.closest('[role="listbox"]')).toBeNull();
    }
    expect(screen.queryByRole("listbox")).toBeNull();
    // Senza listbox, aria-controls non deve puntare a un id assente.
    expect(
      screen.getByLabelText(/Cerca schermate/).getAttribute("aria-controls"),
    ).toBeNull();
  });

  it("supports Home and End in the command palette", () => {
    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: "Cerca o esegui un comando" }));
    const input = screen.getByLabelText(/Cerca schermate/);
    fireEvent.keyDown(input, { key: "End" });
    expect(input.getAttribute("aria-activedescendant")).toBe("palette-option-settings-status");
    fireEvent.keyDown(input, { key: "Home" });
    expect(input.getAttribute("aria-activedescendant")).toBe("palette-option-new-conversation");
  });

  it("replaces the static send note with feedback instead of duplicating it", () => {
    render(<App />);
    fireEvent.change(screen.getByLabelText("Cosa deve fare mYagent"), {
      target: { value: "Prova" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Invia" }));
    expect(screen.getByText("Non inviato: l'invio non è ancora collegato.")).toBeTruthy();
    expect(screen.queryByText("L'invio non è ancora collegato.")).toBeNull();
  });
});

describe("correzioni fase A (secondo lotto)", () => {
  beforeEach(() => {
    window.location.hash = "";
    window.sessionStorage.clear();
    window.localStorage.removeItem("myagent.ultima-vista");
    window.localStorage.removeItem("myagent.aspetto");
  });

  it("formats token counts without 1000k-style overflow", () => {
    expect(formatTokens(999)).toBe("999");
    expect(formatTokens(1_500)).toBe("2k");
    expect(formatTokens(999_499)).toBe("999k");
    expect(formatTokens(999_500)).toBe("1,0M");
    expect(formatTokens(999_949_999)).toBe("999,9M");
    expect(formatTokens(999_950_000)).toBe("1B");
  });

  it("passes loading/error status through SettingsView to Usage", () => {
    const onRetry = vi.fn();
    render(
      <DataSourceProvider>
        <SettingsView status="error" onRetry={onRetry} />
      </DataSourceProvider>,
    );
    expect(screen.getByRole("heading", { name: "Impostazioni" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Riprova" }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it("makes scrollable thread and usage table keyboard-focusable regions", () => {
    enableExamplesInStorage();
    window.location.hash = "#/conversations/usage-client";
    const { unmount } = render(<App />);
    const thread = screen.getByRole("region", { name: /^Messaggi:/ });
    expect(thread.getAttribute("tabindex")).toBe("0");
    unmount();
    window.location.hash = "#/settings";
    render(<App />);
    const table = screen.getByRole("region", { name: "Tabella utilizzo per modello" });
    // Senza overflow (jsdom) niente tab stop senza funzione.
    expect(table.getAttribute("tabindex")).toBe("-1");
  });

  it("usage table is keyboard-focusable only when it actually scrolls", () => {
    enableExamplesInStorage();
    Object.defineProperties(HTMLElement.prototype, {
      scrollWidth: {
        configurable: true,
        get() {
          return this.classList?.contains("usage-table-wrap") ? 800 : 0;
        },
      },
      clientWidth: {
        configurable: true,
        get() {
          return this.classList?.contains("usage-table-wrap") ? 400 : 0;
        },
      },
    });
    try {
      window.location.hash = "#/settings";
      render(<App />);
      const table = screen.getByRole("region", { name: "Tabella utilizzo per modello" });
      expect(table.getAttribute("tabindex")).toBe("0");
    } finally {
      // @ts-expect-error rimozione mock layout
      delete HTMLElement.prototype.scrollWidth;
      // @ts-expect-error rimozione mock layout
      delete HTMLElement.prototype.clientWidth;
    }
  });

  it("labels provider key fields for assistive tech when the header row hides", () => {
    enableExamplesInStorage();
    window.location.hash = "#/providers";
    render(<App />);
    expect(screen.getAllByText("Etichetta:").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Chiave:").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Stato:").length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Spesa/).length).toBeGreaterThan(0);
  });

  it("describes the advanced switches and labels the permission select once", () => {
    render(<App />);
    fireEvent.click(screen.getByText("Opzioni avanzate"));
    const autoPlan = screen.getByRole("switch", { name: "Pianificazione automatica" });
    expect(autoPlan.getAttribute("aria-describedby")).toBe("start-auto-plan-description");
    expect(document.getElementById("start-auto-plan-description")?.textContent).toMatch(
      /Piano, un prompt/,
    );
    const planReview = screen.getByRole("switch", { name: "Revisione del piano" });
    expect(planReview.getAttribute("aria-describedby")).toBe(
      "start-plan-review-description",
    );
    expect(screen.getByLabelText("Permessi")).toBeTruthy();
    expect(
      screen.getByText(/Modifica i file del progetto; chiede conferma per il resto/),
    ).toBeTruthy();
  });

  it("clears the stale not-sent notice when example mode toggles", () => {
    enableExamplesInStorage();
    window.location.hash = "#/conversations/usage-client";
    render(<App />);
    fireEvent.change(screen.getByLabelText("Scrivi un messaggio"), {
      target: { value: "prova" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Invia" }));
    expect(screen.getByText(/Non inviato/)).toBeTruthy();
    fireEvent.click(exampleSwitch());
    expect(screen.queryByText(/Non inviato/)).toBeNull();
  });

  it("does not claim 'not connected' when the source is live but unread", () => {
    render(
      <DataSourceProvider connection="collegato">
        <ProviderView />
      </DataSourceProvider>,
    );
    expect(screen.getByText(/Il server è collegato, ma questa schermata/)).toBeTruthy();
    expect(screen.queryByText(/non è ancora collegato a un server/)).toBeNull();
  });
});

describe("correzioni fase A (lotto interazioni)", () => {
  beforeEach(() => {
    window.location.hash = "";
    window.sessionStorage.clear();
    window.localStorage.removeItem("myagent.ultima-vista");
    window.localStorage.removeItem("myagent.aspetto");
  });

  it("toggles the palette with Ctrl+K", () => {
    render(<App />);
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    expect(screen.getByRole("dialog", { name: "Menu dei comandi" })).toBeTruthy();
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    expect(screen.queryByRole("dialog", { name: "Menu dei comandi" })).toBeNull();
  });

  it("searches the palette by words, ignoring accents and order", () => {
    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: "Cerca o esegui un comando" }));
    const input = screen.getByLabelText(/Cerca schermate/);
    fireEvent.change(input, { target: { value: "utilizzo costi" } });
    expect(screen.getByRole("option", { name: /Impostazioni/ })).toBeTruthy();
    fireEvent.change(input, { target: { value: "chiavi provider" } });
    expect(screen.getByRole("option", { name: /Provider e chiavi/ })).toBeTruthy();
    fireEvent.change(input, { target: { value: "conversazióne" } });
    expect(screen.getByRole("option", { name: /Nuova conversazione/ })).toBeTruthy();
  });

  it("searches example conversations in the palette by message text", () => {
    enableExamplesInStorage();
    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: "Cerca o esegui un comando" }));
    const palette = screen.getByRole("dialog", { name: "Menu dei comandi" });
    // Schermate + 3 conversazioni di esempio, raggruppate e marcate.
    expect(within(palette).getAllByRole("option")).toHaveLength(8);
    expect(within(palette).getByRole("group", { name: "Schermate" })).toBeTruthy();
    expect(
      within(palette).getAllByRole("group", { name: /Conversazioni di esempio/ }).length,
    ).toBeGreaterThan(0);

    // «licenze» sta nel titolo e nei messaggi del thread di esempio.
    const input = screen.getByLabelText(/Cerca schermate/);
    fireEvent.change(input, { target: { value: "licenze" } });
    const option = within(palette).getByRole("option", {
      name: /Audit licenze dipendenze/,
    });
    fireEvent.click(option);
    expect(window.location.hash).toBe("#/conversations/license-audit");
  });

  it("keeps Home/End for the caret while the palette query has text", () => {
    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: "Cerca o esegui un comando" }));
    const input = screen.getByLabelText(/Cerca schermate/) as HTMLInputElement;
    fireEvent.change(input, { target: { value: "provider" } });
    const before = input.getAttribute("aria-activedescendant");
    fireEvent.keyDown(input, { key: "Home" });
    // Nessun salto di voce: il tasto resta del campo di testo.
    expect(input.getAttribute("aria-activedescendant")).toBe(before);
  });

  it("always shows the permission level in the composer, even full access", () => {
    window.sessionStorage.setItem(
      "myagent.bozza.home",
      JSON.stringify({
        goal: "",
        permissionMode: "danger-full-access",
        autoPrompt: true,
        loopRounds: 2,
        planReview: false,
      }),
    );
    render(<App />);
    // Pannello avanzato chiuso, ma il livello di permesso è nel composer
    // con la sua conseguenza: mai nascosto in un menu.
    const mode = screen.getByLabelText("Permessi") as HTMLSelectElement;
    expect(mode.value).toBe("danger-full-access");
    expect(screen.getByText("Nessun isolamento e nessuna conferma.")).toBeTruthy();
    expect(screen.queryByRole("switch", { name: "Pianificazione automatica" })).toBeNull();
  });

  it("explains why planning controls are disabled", () => {
    render(<App />);
    fireEvent.click(screen.getByText(/Opzioni avanzate/));
    fireEvent.click(screen.getByRole("switch", { name: /Pianificazione automatica/ }));
    expect(
      screen.getByText(/richiedono la pianificazione automatica/),
    ).toBeTruthy();
    expect(
      (screen.getByLabelText("Passaggi massimi") as HTMLSelectElement).disabled,
    ).toBe(true);
    expect(screen.getByLabelText("Passaggi massimi").getAttribute("aria-describedby")).toBe(
      "start-auto-plan-required",
    );
  });

  it("names the open conversation in the document title", () => {
    enableExamplesInStorage();
    window.location.hash = "#/conversations/usage-client";
    render(<App />);
    expect(document.title).toBe("mYagent · Collega Utilizzo al server");
  });

  it("flags a key whose spend is about to exhaust its budget", () => {
    enableExamplesInStorage();
    window.location.hash = "#/providers";
    render(<App />);
    expect(screen.getByText(/budget quasi esaurito/)).toBeTruthy();
  });

  it("declares Enter/Maiusc+Invio and counts characters near the limit", () => {
    render(<App />);
    const goal = screen.getByLabelText("Cosa deve fare mYagent");
    expect(goal.getAttribute("aria-describedby")).toContain("start-composer-hint");
    expect(screen.getByText(/Maiusc\+Invio per andare a capo/)).toBeTruthy();
    fireEvent.change(goal, { target: { value: "a".repeat(3700) } });
    expect(screen.getByText(/3\.700 \/ 4\.000 caratteri/)).toBeTruthy();
  });

  it("ignores palette keys during IME composition", () => {
    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: "Cerca o esegui un comando" }));
    const input = screen.getByLabelText(/Cerca schermate/);
    const before = input.getAttribute("aria-activedescendant");
    // Invio durante la composizione conferma il candidato IME: la palette
    // resta aperta e nessuna voce viene aperta.
    fireEvent.keyDown(input, { key: "Enter", isComposing: true });
    expect(screen.getByRole("dialog", { name: "Menu dei comandi" })).toBeTruthy();
    fireEvent.keyDown(input, { key: "ArrowDown", isComposing: true });
    expect(input.getAttribute("aria-activedescendant")).toBe(before);
  });

  it("shows not-found for unknown conversation ids and subroutes", () => {
    enableExamplesInStorage();
    window.location.hash = "#/conversations/inesistente";
    const first = render(<App />);
    expect(screen.getByRole("heading", { name: "Pagina non trovata" })).toBeTruthy();
    first.unmount();
    window.location.hash = "#/providers/qualsiasi";
    render(<App />);
    expect(screen.getByRole("heading", { name: "Pagina non trovata" })).toBeTruthy();
  });

  it("does not open the palette with Ctrl+Shift+K", () => {
    render(<App />);
    fireEvent.keyDown(window, { key: "K", ctrlKey: true, shiftKey: true });
    expect(screen.queryByRole("dialog", { name: "Menu dei comandi" })).toBeNull();
  });

  it("warns in chat before writing that sending is not connected", () => {
    enableExamplesInStorage();
    window.location.hash = "#/conversations/usage-client";
    render(<App />);
    expect(screen.getByText("L'invio non è ancora collegato.")).toBeTruthy();
    expect(screen.getByLabelText("Scrivi un messaggio").getAttribute("aria-describedby")).toContain(
      "conv-composer-notice",
    );
  });

  it("copies an assistant reply locally with inline feedback", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(window.navigator, "clipboard", {
      value: { writeText },
      configurable: true,
    });
    enableExamplesInStorage();
    window.location.hash = "#/conversations/usage-client";
    render(<App />);
    fireEvent.click(screen.getAllByRole("button", { name: /^Copia risposta/ })[0]!);
    expect(await screen.findByText("Copiato.")).toBeTruthy();
    expect(writeText).toHaveBeenCalledWith(expect.stringContaining("Risposta di esempio"));
  });

  it("rates a reply locally and declares it stays on this device", () => {
    enableExamplesInStorage();
    window.location.hash = "#/conversations/usage-client";
    render(<App />);
    const utile = screen.getAllByRole("button", { name: /^Segna come utile/ })[0]!;
    const nonUtile = screen.getAllByRole("button", { name: /^Segna come non utile/ })[0]!;
    fireEvent.click(utile);
    expect(utile.getAttribute("aria-pressed")).toBe("true");
    expect(
      screen.getByText("Segnata come utile. Salvato su questo dispositivo."),
    ).toBeTruthy();
    fireEvent.click(nonUtile);
    expect(utile.getAttribute("aria-pressed")).toBe("false");
    expect(nonUtile.getAttribute("aria-pressed")).toBe("true");
    fireEvent.click(nonUtile);
    expect(nonUtile.getAttribute("aria-pressed")).toBe("false");
    expect(window.localStorage.getItem("myagent.feedback-risposte")).toBeNull();
  });

  it("reuses a user message as a local draft without overwriting a draft", () => {
    enableExamplesInStorage();
    window.location.hash = "#/conversations/usage-client";
    render(<App />);
    const input = screen.getByLabelText("Scrivi un messaggio") as HTMLTextAreaElement;
    fireEvent.click(screen.getAllByRole("button", { name: /^Riusa come bozza/ })[0]!);
    expect(input.value).toContain("collega la schermata Utilizzo");
    // Una bozza diversa già scritta non viene sovrascritta in silenzio.
    fireEvent.change(input, { target: { value: "bozza mia" } });
    fireEvent.click(screen.getAllByRole("button", { name: /^Riusa come bozza/ })[1]!);
    expect(input.value).toBe("bozza mia");
    expect(
      screen.getByText(/Bozza attuale conservata/),
    ).toBeTruthy();
    expect(screen.getAllByRole("button", { name: /^Copia messaggio/ }).length).toBeGreaterThan(0);
  });

  it("caps the chat composer like Home and declares the Enter hint", () => {
    enableExamplesInStorage();
    window.location.hash = "#/conversations/usage-client";
    render(<App />);
    const input = screen.getByLabelText("Scrivi un messaggio") as HTMLTextAreaElement;
    expect(input.maxLength).toBe(4000);
    expect(input.getAttribute("aria-describedby")).toContain("conv-composer-hint");
  });

  it("collapses tool calls into one expandable actions timeline", () => {
    enableExamplesInStorage();
    window.location.hash = "#/conversations/usage-client";
    render(<App />);
    const summary = screen.getByLabelText("2 azioni: Completate");
    expect(summary.textContent).toContain("2 azioni");
    const group = summary.closest("details");
    expect(group?.hasAttribute("open")).toBe(false);
    fireEvent.click(summary);
    expect(group?.hasAttribute("open")).toBe(true);
    expect(screen.getByText("Esempio di lettura file")).toBeTruthy();
  });

  it("closes the slash palette with Esc keeping the text, arrows move selection", () => {
    render(<App />);
    const composer = screen.getByLabelText("Cosa deve fare mYagent");
    fireEvent.focus(composer);
    fireEvent.change(composer, { target: { value: "/" } });
    expect(screen.getByRole("listbox", { name: "Comandi rapidi" })).toBeTruthy();
    // Senza focus nel composer la lista si chiude (bozza conservata).
    fireEvent.blur(composer);
    expect(screen.queryByRole("listbox", { name: "Comandi rapidi" })).toBeNull();
    fireEvent.focus(composer);
    expect(screen.getByRole("listbox", { name: "Comandi rapidi" })).toBeTruthy();
    fireEvent.keyDown(composer, { key: "ArrowDown" });
    expect(
      screen.getByRole("option", { name: /conversazioni/ }).getAttribute("aria-selected"),
    ).toBe("true");
    fireEvent.keyDown(composer, { key: "Escape" });
    expect(screen.queryByRole("listbox", { name: "Comandi rapidi" })).toBeNull();
    expect((composer as HTMLTextAreaElement).value).toBe("/");
    // Un percorso nel testo non apre la palette.
    fireEvent.change(composer, { target: { value: "leggi /etc/hosts" } });
    expect(screen.queryByRole("listbox", { name: "Comandi rapidi" })).toBeNull();
  });

  it("shows a prompt timeline rail in long conversations and jumps on click", async () => {
    enableExamplesInStorage();
    window.location.hash = "#/conversations/usage-client";
    render(<App />);
    const rail = screen.getByRole("navigation", {
      name: "Prompt nella conversazione",
    });
    const markers = within(rail).getAllByRole("button", {
      name: /Vai al prompt \d di 5:/,
    });
    expect(markers).toHaveLength(5);
    // Anteprima troncata nell'etichetta del primo marker.
    expect(markers[0]!.getAttribute("aria-label")).toContain("collega la schermata Utilizzo");

    fireEvent.click(markers[0]!);
    // Il focus segue il salto (a scorrimento finito) e il messaggio è
    // evidenziato subito.
    expect(document.querySelector(".chat-msg--highlighted")).toBeTruthy();
    await waitFor(() =>
      expect(document.activeElement?.textContent).toContain(
        "collega la schermata Utilizzo",
      ),
    );
    expect(markers[0]!.getAttribute("aria-current")).toBe("true");

    // Conversazione con un solo prompt: nessuna rail.
    fireEvent.change(screen.getByLabelText("Conversazione"), {
      target: { value: "license-audit" },
    });
    expect(
      screen.queryByRole("navigation", { name: "Prompt nella conversazione" }),
    ).toBeNull();
  });
  it("exports the open conversation as a local Markdown download", async () => {
    enableExamplesInStorage();
    window.location.hash = "#/conversations/usage-client";
    const createObjectURL = vi.fn(() => "blob:esempio");
    const revokeObjectURL = vi.fn();
    Object.defineProperty(URL, "createObjectURL", {
      configurable: true,
      value: createObjectURL,
    });
    Object.defineProperty(URL, "revokeObjectURL", {
      configurable: true,
      value: revokeObjectURL,
    });
    const clickSpy = vi
      .spyOn(HTMLAnchorElement.prototype, "click")
      .mockImplementation(() => {});
    render(<App />);
    fireEvent.click(
      screen.getByRole("button", {
        name: "Esporta conversazione in Markdown",
      }),
    );
    expect(createObjectURL).toHaveBeenCalledTimes(1);
    expect(clickSpy).toHaveBeenCalledTimes(1);
    expect(await screen.findByText("File Markdown scaricato.")).toBeTruthy();
    clickSpy.mockRestore();
  });

  it("opens a preview panel for a tool action and closes it with Escape", async () => {
    enableExamplesInStorage();
    window.location.hash = "#/conversations/usage-client";
    const writeText = vi.fn(async () => {});
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: { writeText },
    });
    render(<App />);
    // Come un utente: prima espande gruppo azioni e singola azione, così
    // il pulsante Anteprima è visibile (e il focus può tornarci).
    for (const summary of document.querySelectorAll(
      ".chat-tools-group__summary, .chat-tool__summary",
    )) {
      fireEvent.click(summary);
    }
    const previewButtons = screen.getAllByRole("button", { name: /^Anteprima di / });
    expect(previewButtons.length).toBeGreaterThan(0);
    fireEvent.click(previewButtons[0]!);
    // jsdom è largo 1024px: sotto 1100px l'anteprima copre la chat ed è
    // un dialogo modale con sfondo inert.
    const panel = screen.getByRole("dialog", { name: /^Anteprima: / });
    expect(panel.getAttribute("aria-modal")).toBe("true");
    expect(panel.textContent).toContain("Contenuto di esempio");
    const close = screen.getByRole("button", { name: "Chiudi anteprima" });
    expect(document.activeElement).toBe(close);
    const copy = screen.getAllByRole("button", { name: /^Copia (comando|output)$/ })[0]!;
    fireEvent.click(copy);
    expect(writeText).toHaveBeenCalledTimes(1);
    expect(await screen.findByText(/copiato\.$/)).toBeTruthy();
    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByRole("dialog", { name: /^Anteprima: / })).toBeNull();
    await waitFor(() => expect(document.activeElement).toBe(previewButtons[0]));
  });

  it("lists only real shortcuts in Settings, without fake customization", () => {
    window.location.hash = "#/settings/usage";
    render(<App />);
    expect(screen.getByRole("heading", { name: "Scorciatoie" })).toBeTruthy();
    for (const action of [
      "Apri o chiudi il menu dei comandi",
      "Cerca nella conversazione aperta (con gli esempi attivi)",
      "Invia il messaggio dal composer (invio non ancora collegato)",
      "Vai a capo nel composer",
    ]) {
      expect(screen.getByText(action)).toBeTruthy();
    }
    expect(screen.getByText(/non sono ancora personalizzabili/)).toBeTruthy();
    // Nessun controllo di personalizzazione finché manca il salvataggio.
    expect(screen.queryByRole("button", { name: /personalizza|modifica scorciatoia/i })).toBeNull();
  });

  it("applies display preferences immediately and persists them locally", () => {
    window.location.hash = "#/settings";
    render(<App />);
    expect(screen.getByRole("heading", { name: "Aspetto" })).toBeTruthy();
    const grande = screen.getByRole("radio", { name: "Grande" });
    const larga = screen.getByRole("radio", { name: "Larga" });
    const compatta = screen.getByRole("radio", { name: "Compatta" });
    expect(grande.getAttribute("aria-checked")).toBe("false");
    fireEvent.click(grande);
    fireEvent.click(larga);
    fireEvent.click(compatta);
    expect(grande.getAttribute("aria-checked")).toBe("true");
    expect(larga.getAttribute("aria-checked")).toBe("true");
    expect(compatta.getAttribute("aria-checked")).toBe("true");
    expect(
      document.documentElement.style.getPropertyValue("--text-scale"),
    ).toBe("1.125");
    expect(
      document.documentElement.style.getPropertyValue("--doc-width"),
    ).toBe("1140px");
    expect(
      document.documentElement.style.getPropertyValue("--density-scale"),
    ).toBe("0.78");
    expect(window.localStorage.getItem("myagent.aspetto")).toContain(
      '"textSize":"grande"',
    );
    expect(window.localStorage.getItem("myagent.aspetto")).toContain(
      '"density":"compatta"',
    );
    expect(screen.getByText(/salvate su questo dispositivo/)).toBeTruthy();
  });

  it("keeps text typed during a multi-file attach and declares truncation", async () => {
    let draft = "";
    let message = "";
    let inserts = 0;
    await attachTextFiles(
      [
        new File(["primo contenuto"], "a.txt", { type: "text/plain" }),
        new File(["x".repeat(5000)], "b.txt", { type: "text/plain" }),
      ],
      {
        getCurrent: () => draft,
        maxLength: 4000,
        onInsert: (next) => {
          inserts += 1;
          // L'utente digita mentre il secondo file si legge.
          draft = inserts === 1 ? `${next} DIGITATO` : next;
        },
        onMessage: (next) => {
          message = next;
        },
      },
    );
    expect(draft).toContain("DIGITATO");
    expect(draft.length).toBeLessThanOrEqual(4000);
    expect(message).toContain("2 file inseriti");
    expect(message).toContain("troncati al limite di 4.000 caratteri");
  });

  it("multi-file attach caps at 10 files and declares the excess", async () => {
    let draft = "";
    let message = "";
    const files = Array.from({ length: 12 }, (_, i) =>
      new File([`contenuto ${i}`], `f${i}.txt`, { type: "text/plain" }),
    );
    await attachTextFiles(files, {
      getCurrent: () => draft,
      maxLength: 4000,
      onInsert: (next) => { draft = next; },
      onMessage: (next) => { message = next; },
    });
    expect(draft).toContain("contenuto 9");
    expect(draft).not.toContain("contenuto 10");
    expect(message).toContain("10 file inseriti");
    expect(message).toContain("2 file non inseriti: al massimo 10 file alla volta");
  });

  it("multi-file attach after a conversation change keeps both files in the origin draft", async () => {
    let originDraft = "base";
    let message = "";
    await attachTextFiles(
      [
        new File(["primo contenuto"], "a.txt", { type: "text/plain" }),
        new File(["secondo contenuto"], "b.txt", { type: "text/plain" }),
      ],
      {
        // Conversazione cambiata durante la lettura: contesto assente,
        // base d'origine non salvata (storage non scrivibile).
        getCurrent: () => null,
        getStaleBase: () => "base",
        maxLength: 4000,
        onInsert: () => {
          throw new Error("non deve toccare la vista corrente");
        },
        onStaleInsert: (next) => {
          originDraft = next;
        },
        onMessage: (next) => {
          message = next;
        },
      },
    );
    expect(originDraft).toContain("primo contenuto");
    expect(originDraft).toContain("secondo contenuto");
    expect(message).toContain(
      "2 file inseriti nella bozza della conversazione precedente",
    );
  });
});
