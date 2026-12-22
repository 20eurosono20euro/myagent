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
  messages: ConversationMessage[];
}

export const conversations: [
  ConversationPreview,
  ...ConversationPreview[],
] = [
  {
    id: "usage-client",
    title: "Collega Utilizzo al server",
    messages: [
      {
        id: "usage-user-1",
        role: "user",
        text: "Esempio di richiesta: collega la schermata Utilizzo all’endpoint `/usage/summary` e mostra uno stato vuoto quando non ci sono dati.",
      },
      {
        id: "usage-assistant-1",
        role: "assistant",
        text: "Risposta di esempio: in un’app collegata, qui comparirebbe il riepilogo letto dal server, con lo stato vuoto quando la risposta è vuota. Nessun test è stato eseguito.",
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
    ],
  },
  {
    id: "license-audit",
    title: "Audit licenze dipendenze",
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
