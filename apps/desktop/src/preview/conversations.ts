/**
 * Fixture di anteprima per la schermata Conversazione.
 *
 * Dati inventati, mostrati solo quando l'utente attiva «Mostra esempi»:
 * nessun modello, provider, server o myagentd viene interpellato. I testi
 * evitano affermazioni di successo ("Fatto: …", "N test superati") perché un
 * esempio non deve vantare risultati.
 */

export type ToolCallKind = "file" | "shell";
export type ToolCallStatus = "done" | "failed";

export interface ToolCallPreview {
  id: string;
  kind: ToolCallKind;
  title: string;
  status: ToolCallStatus;
  command?: string;
  output?: string;
}

export interface ConversationMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  toolCalls?: ToolCallPreview[];
}

export interface ConversationPreview {
  id: string;
  title: string;
  /** Ultimo aggiornamento di esempio (relativo a oggi, dati inventati). */
  updatedAt: string;
  messages: ConversationMessage[];
}

function daysAgo(days: number): string {
  const date = new Date();
  date.setDate(date.getDate() - days);
  return date.toISOString();
}

export const conversations: [
  ConversationPreview,
  ...ConversationPreview[],
] = [
  {
    id: "usage-client",
    title: "Collega Utilizzo al server",
    updatedAt: daysAgo(0),
    messages: [
      {
        id: "usage-user-1",
        role: "user",
        text: "Esempio di richiesta: collega la schermata Utilizzo all’endpoint `/usage/summary` e mostra uno stato vuoto quando non ci sono dati.",
      },
      {
        id: "usage-assistant-1",
        role: "assistant",
        text: [
          "Risposta di esempio: in un’app collegata, qui comparirebbe il riepilogo letto dal server, con lo **stato vuoto** quando la risposta è vuota e *nessuna riga* inventata; ~~una tabella di zeri~~ non compare. Nessun test è stato eseguito.",
          "",
          "## Piano di esempio",
          "",
          "- [x] leggere il riepilogo dall’endpoint (esempio completato)",
          "- [ ] mostrare lo stato vuoto senza righe (esempio da fare)",
          "  - dettaglio annidato di esempio",
          "  - [ ] sotto-attività di esempio",
          "",
          "```ts",
          "const usage = await getUsageSummary(period);",
          "if (usage.rows.length === 0) showEmptyState();",
          "```",
          "",
          "---",
          "",
          "> Nota di esempio: lo stato vuoto dichiarato in testa alla sezione resta visibile anche senza richieste.",
          "> Seconda riga della citazione di esempio, con lo stesso marcatore.",
          "",
          "Fonte di esempio: [documentazione di esempio](https://example.com/myagent) (link dimostrativo, nessuna pagina è stata consultata).",
          "",
          "![Grafico di esempio dello stato vuoto](https://example.com/grafico-esempio.png)",
        ].join("\n"),
        toolCalls: [
          {
            id: "usage-files",
            kind: "file",
            title: "Esempio di lettura file",
            status: "done",
            output: "File di esempio:\nsrc/pages/Usage.tsx\nsrc/api/usage.ts",
          },
          {
            id: "usage-tests",
            kind: "shell",
            title: "Esempio di comando",
            status: "done",
            command: "pnpm test --filter usage",
            output: "Output di esempio (nessun test eseguito).",
          },
        ],
      },
      // Turni aggiuntivi di esempio: rendono il thread abbastanza lungo da
      // mostrare la timeline dei prompt (rail con un marker per richiesta).
      {
        id: "usage-user-2",
        role: "user",
        text: "Esempio di richiesta: quando il periodo scelto non ha richieste, mostra uno stato vuoto con la causa e non una tabella di zeri.",
      },
      {
        id: "usage-assistant-2",
        role: "assistant",
        text: "Risposta di esempio: qui comparirebbe la spiegazione dello stato vuoto, con il periodo selezionato dichiarato in testa alla sezione.",
      },
      {
        id: "usage-user-3",
        role: "user",
        text: "Esempio di richiesta: il selettore del periodo deve dichiarare le date effettive, dal primo all’ultimo giorno incluso.",
      },
      {
        id: "usage-assistant-3",
        role: "assistant",
        text: [
          "Risposta di esempio: qui comparirebbe il riepilogo delle date mostrate per ciascun periodo, calcolate dal giorno corrente.",
          "",
          "| Periodo di esempio | Giorni inclusi |",
          "| :--- | ---: |",
          "| Ultimi 7 giorni | 7 |",
          "| Ultimi 30 giorni | 30 |",
        ].join("\n"),
      },
      {
        id: "usage-user-4",
        role: "user",
        text: "Esempio di richiesta: nella tabella per modello il costo deve restare visibile anche scorrendo le colonne su schermi stretti.",
      },
      {
        id: "usage-assistant-4",
        role: "assistant",
        text: "Risposta di esempio: qui comparirebbe la descrizione delle colonne fisse e di come la tabella scorre nel suo contenitore.",
      },
      {
        id: "usage-user-5",
        role: "user",
        text: "Esempio di richiesta: verifica che intestazioni e valori della tabella siano leggibili da tastiera e con ingrandimento al 200%.",
      },
      {
        id: "usage-assistant-5",
        role: "assistant",
        text: "Risposta di esempio: qui comparirebbe l’esito della verifica di accessibilità, con i rilievi ancora aperti dichiarati uno per uno.",
      },
    ],
  },
  {
    id: "license-audit",
    title: "Audit licenze dipendenze",
    updatedAt: daysAgo(1),
    messages: [
      {
        id: "license-user-1",
        role: "user",
        text: "Esempio di richiesta: controlla le licenze delle dipendenze e segnala quelle da verificare.",
      },
      {
        id: "license-assistant-1",
        role: "assistant",
        text: "Risposta di esempio: in un controllo reale, qui comparirebbe l’elenco delle licenze da verificare prima della distribuzione. Nessun pacchetto è stato analizzato.",
        toolCalls: [
          {
            id: "license-list",
            kind: "shell",
            title: "Esempio di controllo licenze",
            status: "done",
            command: "pnpm licenses list --prod",
            output: "Output di esempio (nessun pacchetto analizzato).",
          },
        ],
      },
    ],
  },
  {
    id: "provider-pool",
    title: "Riorganizza le chiavi dei provider",
    updatedAt: daysAgo(9),
    messages: [
      {
        id: "provider-user-1",
        role: "user",
        text: "Esempio di richiesta: estrai la gestione delle chiavi in un modulo separato e aggiorna chi la usa.",
      },
      {
        id: "provider-assistant-1",
        role: "assistant",
        text: "Risposta di esempio: in un lavoro reale, qui comparirebbe il riepilogo delle modifiche fatte e di ciò che resta da aggiornare. Nessun file è stato modificato.",
        toolCalls: [
          {
            id: "provider-tests",
            kind: "shell",
            title: "Esempio di test",
            status: "failed",
            command: "pnpm test",
            output: "Output di esempio: un test da aggiornare (nessun test reale eseguito).",
          },
        ],
      },
    ],
  },
];
