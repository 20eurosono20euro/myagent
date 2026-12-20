/**
 * Fixture ONLY for the static UI preview (Fase 3).
 *
 * Nothing in this file talks to a model, a provider, a shell or myagentd.
 * The UI surfaces the "Anteprima UI · dati dimostrativi" badge and every
 * action that cannot reach a backend states so explicitly.
 */

export type RunTone = "active" | "waiting" | "queued";

export interface RunPreview {
  id: string;
  title: string;
  context: string;
  status: string;
  progress: number;
  agents: Array<{ initial: string; tint: string }>;
  elapsed: string;
  cost: string;
  tone: RunTone;
}

export interface MetricPreview {
  id: string;
  label: string;
  value: string;
  hint: string;
  trend: string;
  tone: "violet" | "mint" | "amber" | "blue";
}

export interface AgentPreview {
  id: string;
  role: string;
  initial: string;
  state: "active" | "done" | "waiting";
  stateLabel: string;
  tint: string;
  x: number;
  y: number;
}

export interface WorkflowStepPreview {
  id: string;
  label: string;
  meta: string;
  state: "done" | "active" | "queued";
}

export interface ProviderPreview {
  id: string;
  name: string;
  monogram: string;
  tint: string;
  keys: number;
  healthy: number;
  cooldown: number;
  note: string;
}

export const metrics: MetricPreview[] = [
  {
    id: "runs",
    label: "Attività attive",
    value: "3",
    hint: "2 in corso · 1 in coda",
    trend: "+1 oggi",
    tone: "violet",
  },
  {
    id: "agents",
    label: "Agenti operativi",
    value: "4/5",
    hint: "Team Core · 1 in attesa",
    trend: "3 ruoli attivi",
    tone: "mint",
  },
  {
    id: "tokens",
    label: "Token · 24h",
    value: "1,28M",
    hint: "Ingresso + uscita",
    trend: "+18% vs ieri",
    tone: "blue",
  },
  {
    id: "cost",
    label: "Costo stimato",
    value: "$3,42",
    hint: "Budget mensile: $40 · 8,6%",
    trend: "sotto controllo",
    tone: "amber",
  },
];

export const runs: RunPreview[] = [
  {
    id: "security-review",
    title: "Revisione sicurezza del provider pool",
    context: "Code review · 4 agenti · progetto myagent-core",
    status: "In esecuzione",
    progress: 64,
    agents: [
      { initial: "C", tint: "#8b5cf6" },
      { initial: "R", tint: "#60a5fa" },
      { initial: "D", tint: "#34d399" },
      { initial: "V", tint: "#f59e0b" },
    ],
    elapsed: "12m 48s",
    cost: "$1,08",
    tone: "active",
  },
  {
    id: "android-client",
    title: "Integrazione client Android",
    context: "Feature · 2 agenti · progetto mYagent app",
    status: "In attesa di approvazione",
    progress: 38,
    agents: [
      { initial: "C", tint: "#8b5cf6" },
      { initial: "D", tint: "#34d399" },
    ],
    elapsed: "24m 10s",
    cost: "$0,74",
    tone: "waiting",
  },
  {
    id: "license-audit",
    title: "Audit licenze dipendenze",
    context: "Ricerca · 3 agenti · progetto myagent-core",
    status: "In coda",
    progress: 0,
    agents: [
      { initial: "C", tint: "#8b5cf6" },
      { initial: "R", tint: "#60a5fa" },
      { initial: "V", tint: "#f59e0b" },
    ],
    elapsed: "—",
    cost: "—",
    tone: "queued",
  },
];

export const agents: AgentPreview[] = [
  {
    id: "coordinator",
    role: "Coordinatore",
    initial: "C",
    state: "active",
    stateLabel: "In esecuzione",
    tint: "#8b5cf6",
    x: 50,
    y: 52,
  },
  {
    id: "planner",
    role: "Planner",
    initial: "P",
    state: "done",
    stateLabel: "Completato",
    tint: "#c4b5fd",
    x: 16,
    y: 20,
  },
  {
    id: "researcher",
    role: "Researcher",
    initial: "R",
    state: "active",
    stateLabel: "In esecuzione",
    tint: "#60a5fa",
    x: 84,
    y: 20,
  },
  {
    id: "developer",
    role: "Developer",
    initial: "D",
    state: "active",
    stateLabel: "In esecuzione",
    tint: "#34d399",
    x: 16,
    y: 80,
  },
  {
    id: "reviewer",
    role: "Reviewer",
    initial: "V",
    state: "waiting",
    stateLabel: "In attesa",
    tint: "#f59e0b",
    x: 84,
    y: 80,
  },
];

export const workflow = {
  name: "Release readiness",
  meta: "4 fasi · avviato alle 10:42",
  progress: 64,
  steps: [
    { id: "requirements", label: "Raccolta requisiti", meta: "completato", state: "done" },
    { id: "security", label: "Analisi sicurezza", meta: "completato", state: "done" },
    { id: "tests", label: "Test di regressione", meta: "in esecuzione · 64%", state: "active" },
    { id: "report", label: "Report finale", meta: "in coda", state: "queued" },
  ] as WorkflowStepPreview[],
};

export const providers: ProviderPreview[] = [
  {
    id: "openai",
    name: "OpenAI",
    monogram: "OA",
    tint: "#9ae6c8",
    keys: 5,
    healthy: 4,
    cooldown: 1,
    note: "4 attive · 1 in cooldown",
  },
  {
    id: "anthropic",
    name: "Anthropic",
    monogram: "AN",
    tint: "#f2b58d",
    keys: 2,
    healthy: 2,
    cooldown: 0,
    note: "2 attive · priorità alta",
  },
  {
    id: "deepseek",
    name: "DeepSeek",
    monogram: "DS",
    tint: "#84b8ff",
    keys: 3,
    healthy: 3,
    cooldown: 0,
    note: "3 attive · affinità attiva",
  },
  {
    id: "ollama",
    name: "Ollama locale",
    monogram: "OL",
    tint: "#c4b5fd",
    keys: 1,
    healthy: 1,
    cooldown: 0,
    note: "1 endpoint locale",
  },
];

export interface RuntimePreview {
  daemon: string;
  status: string;
  host: string;
  model: string;
  modelMeta: string;
  autonomy: string;
}

export interface ApprovalPreview {
  id: string;
  agent: string;
  action: string;
  command: string;
  risk: string;
  expires: string;
}

export const runtime: RuntimePreview = {
  daemon: "myagentd",
  status: "Operativo (demo)",
  host: "Fedora 44 · locale",
  model: "Claude Sonnet 5.5",
  modelMeta: "Anthropic · pool 2/2",
  autonomy: "Assistita",
};

export const approval: ApprovalPreview = {
  id: "approval-001",
  agent: "Developer · Team Core",
  action: "Eseguire un comando shell",
  command: "pnpm test --filter auth && pnpm lint",
  risk: "Rischio medio",
  expires: "09:42",
};
