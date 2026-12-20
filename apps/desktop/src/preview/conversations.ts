/**
 * Demo fixture for the Conversation preview.
 *
 * Synthetic data only: no model, provider, shell or myagentd call is made.
 * The UI labels the screen as a demo and explains that sending is not wired.
 */

export type ConversationTone = "active" | "waiting" | "queued" | "done";
export type ToolCallKind = "plan" | "shell" | "file";
export type ToolCallStatus = "done" | "running" | "queued";
export type PlanStepState = "done" | "active" | "queued";
export type LoopPhase = "planning" | "executing" | "verifying" | "paused" | "done";
export type LoopVerification = "unverified" | "verified" | "failed";

export interface ConversationSummary {
  id: string;
  title: string;
  project: string;
  summary: string;
  time: string;
  statusLabel: string;
  tone: ConversationTone;
}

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

export interface ConversationPreview extends ConversationSummary {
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
    verifier: "model_self_review";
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
  provider: string;
  meta: string;
}

export const conversationModels: [
  ConversationModel,
  ...ConversationModel[],
] = [
  {
    id: "claude-sonnet-5-5",
    name: "Claude Sonnet 5.5",
    provider: "Anthropic",
    meta: "pool 2/2",
  },
  {
    id: "gpt-6-2-sol",
    name: "GPT-6.2 Sol",
    provider: "OpenAI",
    meta: "pool 4/5 · 1 cooldown",
  },
  {
    id: "deepseek-v4-1-flash",
    name: "DeepSeek V4.1 Flash",
    provider: "DeepSeek",
    meta: "pool 3/3",
  },
  {
    id: "qwen3-32b",
    name: "Qwen3 32B",
    provider: "Ollama locale",
    meta: "nessuna chiave",
  },
];

export const slashCommands: Array<{
  id: string;
  command: string;
  description: string;
}> = [
  { id: "plan", command: "/plan", description: "Mostra o modifica il piano del run" },
  { id: "run", command: "/run", description: "Avvia un’attività o un workflow" },
  { id: "status", command: "/status", description: "Stato dell’agente e del servizio" },
  { id: "cost", command: "/cost", description: "Token e costo stimato della sessione" },
  { id: "compact", command: "/compact", description: "Compatta il contesto con riepilogo" },
  { id: "tools", command: "/tools", description: "Elenca i tool disponibili" },
  { id: "help", command: "/help", description: "Mostra tutti i comandi" },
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
    label: "Collega la sezione Usage",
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
    title: "Collega Usage al backend",
    project: "myagent-core",
    summary: "Client tipizzato, sezione Usage e test di contratto",
    time: "ora",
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
      verifier: "model_self_review",
      verificationStatus: "unverified",
    },
    messages: [
      {
        id: "msg-user-1",
        role: "user",
        time: "14:32",
        text: "Collega la schermata Usage all’endpoint `/usage/summary` e aggiungi i test di contratto. Se il pool Anthropic è al limite, passa a OpenAI.",
      },
      {
        id: "msg-assistant-1",
        role: "assistant",
        time: "14:32",
        text: "Ho letto il contratto e il client generato. Procedo in tre passi: tipizzo il client, collego la sezione Usage, poi eseguo i test di contratto.",
        toolCalls: [
          {
            id: "call-plan-1",
            kind: "plan",
            title: "Auto Prompting · piano",
            status: "running",
            meta: "3 task · round 1/2",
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
              "Trovato /usage/summary con finestre e group_by. Il modello espone cost_hint; i prezzi restano lato backend.",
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
    permissions: ["R0 lettura", "R1 patch", "R2 shell · chiedi"],
  },
  {
    id: "license-audit",
    title: "Audit licenze dipendenze",
    project: "myagent-core",
    summary: "Report licenze e compatibilità con Apache-2.0",
    time: "ieri",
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
      verifier: "model_self_review",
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
            title: "Auto Prompting · piano",
            status: "done",
            meta: "2 task · verificato dal modello",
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
    permissions: ["R0 lettura"],
  },
  {
    id: "provider-pool",
    title: "Refactor provider pool",
    project: "myagent-core",
    summary: "In attesa di approvazione per il comando di test",
    time: "2 dic",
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
      verifier: "model_self_review",
      verificationStatus: "unverified",
    },
    messages: [
      {
        id: "msg-user-3",
        role: "user",
        time: "17:05",
        text: "Estrai il pool delle credenziali in un modulo separato e mantieni la compatibilità con i test esistenti.",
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
        label: "Estrai il modulo pool",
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
    permissions: ["R0 lettura", "R1 patch", "R2 shell · chiedi"],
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
