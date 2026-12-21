/**
 * Fixture di anteprima per la schermata Conversazione.
 *
 * Dati solo di esempio: nessun modello, provider, server o myagentd viene
 * interpellato. La UI dichiara che l'invio non è ancora collegato.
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
        text: "Collega la schermata Utilizzo all’endpoint `/usage/summary`. Se non ci sono dati, mostra uno stato vuoto.",
      },
      {
        id: "usage-assistant-1",
        role: "assistant",
        text: "Fatto: la schermata legge il riepilogo dal server e mostra lo stato vuoto quando la risposta è vuota. I test passano.",
        toolCalls: [
          {
            id: "usage-files",
            kind: "file",
            title: "Letti 2 file",
            status: "done",
            output: "src/pages/Usage.tsx\nsrc/api/usage.ts",
          },
          {
            id: "usage-tests",
            kind: "shell",
            title: "Eseguito test",
            status: "done",
            command: "pnpm test --filter usage",
            output: "12 test superati",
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
        text: "Controlla le licenze delle dipendenze e segnala quelle che richiedono una verifica legale.",
      },
      {
        id: "license-assistant-1",
        role: "assistant",
        text: "Ho controllato 42 pacchetti: 40 sono compatibili con Apache-2.0. Una licenza MPL e una GPL usata da un tool di sviluppo vanno verificate prima della distribuzione.",
        toolCalls: [
          {
            id: "license-list",
            kind: "shell",
            title: "Eseguito controllo licenze",
            status: "done",
            command: "pnpm licenses list --prod",
            output: "42 pacchetti · 2 da verificare",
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
        text: "Estrai la gestione delle chiavi in un modulo separato e mantieni la compatibilità con i test esistenti.",
      },
      {
        id: "provider-assistant-1",
        role: "assistant",
        text: "Ho spostato la gestione in `src/config/keys.ts`. Due test vanno ancora aggiornati, perché leggono la vecchia posizione del file.",
        toolCalls: [
          {
            id: "provider-tests",
            kind: "shell",
            title: "Eseguito test",
            status: "failed",
            command: "pnpm test",
            output: "36 superati · 2 falliti",
          },
        ],
      },
    ],
  },
];
