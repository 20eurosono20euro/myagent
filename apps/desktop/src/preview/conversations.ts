/**
 * Demo fixture for the Conversation preview.
 *
 * Synthetic data only: no model, provider, shell or myagentd call is made.
 * The UI explains that sending is not wired.
 */

export type ConversationTone = "active" | "waiting" | "queued" | "done";
export type ToolCallKind = "plan" | "shell" | "file";
export type ToolCallStatus = "done" | "running" | "queued";
export type PlanStepState = "done" | "active" | "queued";
export type LoopPhase = "planning" | "executing" | "verifying" | "paused" | "done";
export type LoopVerification = "unverified" | "verified" | "failed";

export interface PlanStep {
  id: string;
  label: string;
  meta: string;
  state: PlanStepState;
}

export interface ToolCallPreview {
  id: string;
  kind: ToolCallKind;
  title: string;
  status: ToolCallStatus;
  meta: string;
  command?: string;
  output?: string;
  open?: boolean;
  steps?: PlanStep[];
}

export interface ConversationMessage {
  id: string;
  role: "user" | "assistant";
  time: string;
  text: string;
  toolCalls?: ToolCallPreview[];
}

export interface ConversationPreview {
  id: string;
  title: string;
  statusLabel: string;
  tone: ConversationTone;
  modelId: string;
  agent: string;
  messages: ConversationMessage[];
  plan: PlanStep[];
  loop: {
    round: number;
    maxRounds: number;
    phase: LoopPhase;
    taskIndex: number | null;
    innerIteration: number;
    maxInnerIterations: number;
    replans: number;
    verificationStatus: LoopVerification;
  };
  budget: {
    tokensUsed: number;
    tokensLimit: number;
    costUsd: number;
    costLimitUsd: number;
  };
  context: {
    usedPercent: number;
    cachePercent: number;
  };
  permissions: string[];
}

export interface ConversationModel {
  id: string;
  name: string;
}

export const conversationModels: [
  ConversationModel,
  ...ConversationModel[],
] = [
  { id: "claude-sonnet-5-5", name: "Claude Sonnet 5.5" },
  { id: "gpt-6-2-sol", name: "GPT-6.2 Sol" },
  { id: "deepseek-v4-1-flash", name: "DeepSeek V4.1 Flash" },
  { id: "qwen3-32b", name: "Qwen3 32B" },
];

const sharedPlan: PlanStep[] = [
  {
    id: "client",
    label: "Genera il client tipizzato",
    meta: "completato · 18s",
    state: "done",
  },
  {
    id: "usage",
    label: "Collega la sezione Utilizzo",
    meta: "in corso · 12s",
    state: "active",
  },
  {
    id: "tests",
    label: "Aggiungi i test di contratto",
    meta: "in coda",
    state: "queued",
  },
];

export const conversations: [
  ConversationPreview,
  ...ConversationPreview[],
] = [
  {
    id: "usage-client",
    title: "Collega Utilizzo al backend",
    statusLabel: "In esecuzione",
    tone: "active",
    modelId: "claude-sonnet-5-5",
    agent: "Developer",
    loop: {
      round: 1,
      maxRounds: 2,
      phase: "executing",
      taskIndex: 2,
      innerIteration: 3,
      maxInnerIterations: 8,
      replans: 0,
      verificationStatus: "unverified",
    },
    messages: [
      {
        id: "msg-user-1",
        role: "user",
        time: "14:32",
        text: "Collega la schermata Utilizzo all’endpoint `/usage/summary` e aggiungi i test di contratto. Se le chiavi Anthropic sono al limite, passa a OpenAI.",
      },
      {
        id: "msg-assistant-1",
        role: "assistant",
        time: "14:32",
        text: "Ho letto il contratto e il client generato. Procedo in tre passi: tipizzo il client, collego la sezione Utilizzo, poi eseguo i test di contratto.",
        toolCalls: [
          {
            id: "call-plan-1",
            kind: "plan",
            title: "Piano di lavoro",
            status: "running",
            meta: "3 compiti · passaggio 1 di 2",
            open: true,
            steps: sharedPlan,
          },
          {
            id: "call-file-1",
            kind: "file",
            title: "Lettura contratto",
            status: "done",
            meta: "docs/api/contract.md · 48 KB",
            output:
              "Trovato /usage/summary con finestre e raggruppamenti. Il modello espone un costo stimato; i prezzi non sono nel client.",
          },
          {
            id: "call-shell-1",
            kind: "shell",
            title: "Test di contratto",
            status: "running",
            meta: "pnpm test --filter usage",
            command: "pnpm test --filter usage",
            output: "… in esecuzione",
          },
        ],
      },
    ],
    plan: sharedPlan,
    budget: {
      tokensUsed: 34_200,
      tokensLimit: 120_000,
      costUsd: 0.18,
      costLimitUsd: 2,
    },
    context: { usedPercent: 34, cachePercent: 61 },
    permissions: ["Lettura", "Modifica file", "Comandi · con conferma"],
  },
  {
    id: "license-audit",
    title: "Audit licenze dipendenze",
    statusLabel: "Completata",
    tone: "done",
    modelId: "gpt-6-2-sol",
    agent: "Researcher",
    loop: {
      round: 1,
      maxRounds: 1,
      phase: "done",
      taskIndex: null,
      innerIteration: 4,
      maxInnerIterations: 8,
      replans: 0,
      verificationStatus: "verified",
    },
    messages: [
      {
        id: "msg-user-2",
        role: "user",
        time: "09:14",
        text: "Verifica che tutte le dipendenze siano compatibili con Apache-2.0 e produci un report con le eccezioni.",
      },
      {
        id: "msg-assistant-2",
        role: "assistant",
        time: "09:16",
        text: "Ho controllato 42 pacchetti: nessuna incompatibilità bloccante. Due licenze richiedono una verifica legale prima della distribuzione.",
        toolCalls: [
          {
            id: "call-plan-2",
            kind: "plan",
            title: "Piano di lavoro",
            status: "done",
            meta: "2 compiti · verificato dal modello",
            steps: [
              {
                id: "licenses",
                label: "Inventario licenze",
                meta: "completato · 42 pacchetti",
                state: "done",
              },
              {
                id: "report",
                label: "Report eccezioni",
                meta: "completato",
                state: "done",
              },
            ],
          },
          {
            id: "call-file-2",
            kind: "file",
            title: "Report licenze",
            status: "done",
            meta: "artifacts/license-report.md",
            output:
              "42 pacchetti analizzati · 40 compatibili · 2 da verificare: una dipendenza MPL e una GPL in un tool di sviluppo.",
          },
        ],
      },
    ],
    plan: [
      {
        id: "licenses",
        label: "Inventario licenze",
        meta: "completato · 42 pacchetti",
        state: "done",
      },
      {
        id: "report",
        label: "Report eccezioni",
        meta: "completato",
        state: "done",
      },
    ],
    budget: {
      tokensUsed: 8_200,
      tokensLimit: 40_000,
      costUsd: 0.04,
      costLimitUsd: 1,
    },
    context: { usedPercent: 18, cachePercent: 24 },
    permissions: ["Lettura"],
  },
  {
    id: "provider-pool",
    title: "Riorganizza le chiavi dei provider",
    statusLabel: "In pausa",
    tone: "waiting",
    modelId: "deepseek-v4-1-flash",
    agent: "Developer",
    loop: {
      round: 1,
      maxRounds: 2,
      phase: "paused",
      taskIndex: 2,
      innerIteration: 2,
      maxInnerIterations: 8,
      replans: 0,
      verificationStatus: "unverified",
    },
    messages: [
      {
        id: "msg-user-3",
        role: "user",
        time: "17:05",
        text: "Estrai la gestione delle chiavi in un modulo separato e mantieni la compatibilità con i test esistenti.",
      },
      {
        id: "msg-assistant-3",
        role: "assistant",
        time: "17:06",
        text: "Ho preparato il refactor. Per eseguire la suite completa serve un’approvazione esplicita.",
        toolCalls: [
          {
            id: "call-shell-3",
            kind: "shell",
            title: "Suite completa",
            status: "queued",
            meta: "in attesa di approvazione",
            command: "pytest -q",
            output: "Approvazione richiesta · anteprima",
          },
        ],
      },
    ],
    plan: [
      {
        id: "extract",
        label: "Estrai il modulo delle chiavi",
        meta: "completato",
        state: "done",
      },
      {
        id: "tests",
        label: "Esegui la suite completa",
        meta: "in attesa di approvazione",
        state: "active",
      },
    ],
    budget: {
      tokensUsed: 12_600,
      tokensLimit: 60_000,
      costUsd: 0.07,
      costLimitUsd: 1.5,
    },
    context: { usedPercent: 26, cachePercent: 39 },
    permissions: ["Lettura", "Modifica file", "Comandi · con conferma"],
  },
];

export function formatConversationTokens(value: number): string {
  if (value >= 1_000_000) {
    return `${(value / 1_000_000).toLocaleString("it-IT", {
      maximumFractionDigits: 1,
    })}M`;
  }
  if (value >= 1_000) {
    return `${(value / 1_000).toLocaleString("it-IT", {
      maximumFractionDigits: 1,
    })}k`;
  }
  return value.toLocaleString("it-IT");
}

export function formatConversationCost(value: number): string {
  return `$${value.toLocaleString("it-IT", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}
