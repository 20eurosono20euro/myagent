/**
 * Demo fixture for the Provider & keys preview.
 *
 * Everything here is deterministic synthetic data. It does not call a
 * provider, myagentd or the network. The screen labels it as demo data and
 * every local action explains that it is not connected to the backend.
 *
 * The shape mirrors the future admin listener (F-04): one logical provider
 * with nested credentials, each with priority/weight, runtime state, budget
 * and usage. Five keys of one provider are five credentials of that provider,
 * never five providers.
 */

export type ProviderStrategy = "priority" | "sticky" | "weighted" | "round_robin";
export type ProviderHealth = "healthy" | "degraded";
export type ProviderTone = "violet" | "mint" | "blue" | "amber";
export type ProviderKeyState = "healthy" | "cooldown" | "quarantined";

export interface ProviderTestPreview {
  at: string;
  ok: boolean;
  latencyMs: number;
  detail: string;
}

export interface ProviderKeyPreview {
  id: string;
  /** Always masked: the full key never reaches the client. */
  masked: string;
  fingerprint: string;
  label: string;
  /** 1 = highest priority. */
  priority: number;
  weight: number;
  state: ProviderKeyState;
  /** Cause and reset time for cooldown/quarantined keys. */
  stateNote?: string;
  budgetUsd: number;
  spentUsd: number;
  lastUsed: string;
}

export interface ProviderCardPreview {
  id: string;
  name: string;
  monogram: string;
  tone: ProviderTone;
  adapter: string;
  endpoint: string;
  strategy: ProviderStrategy;
  /** Prefix used to build masked demo keys added from the preview. */
  keyPrefix: string;
  quotaGroup: string;
  quotaNote: string;
  /** Other providers that share the same quota group. */
  sharedWith?: string[];
  state: ProviderHealth;
  stateNote?: string;
  /** Local inference: no API key required and no API cost. */
  local?: boolean;
  budgetUsd: number;
  spentUsd: number;
  cycleLabel: string;
  lastTest: ProviderTestPreview;
  keys: ProviderKeyPreview[];
}

export const strategyLabels: Record<
  ProviderStrategy,
  { label: string; hint: string }
> = {
  priority: {
    label: "Priorità",
    hint: "Usa prima le chiavi con priorità più bassa; le altre restano di riserva.",
  },
  sticky: {
    label: "Sticky",
    hint: "Mantiene la stessa chiave per conversazione finché resta eleggibile, per riusare la cache del prompt.",
  },
  weighted: {
    label: "RR pesato",
    hint: "Round robin pesato: a parità di priorità distribuisce a rotazione in base al peso della chiave.",
  },
  round_robin: {
    label: "Round robin",
    hint: "Alterna le chiavi a rotazione dentro la stessa priorità.",
  },
};

export const keyStateLabels: Record<ProviderKeyState, string> = {
  healthy: "Operativa",
  cooldown: "Cooldown",
  quarantined: "Quarantena",
};

export const demoProviders: ProviderCardPreview[] = [
  {
    id: "anthropic",
    name: "Anthropic",
    monogram: "AN",
    tone: "violet",
    adapter: "anthropic-messages",
    endpoint: "https://api.anthropic.com/v1",
    strategy: "priority",
    keyPrefix: "sk-ant-",
    quotaGroup: "anthropic-org",
    quotaNote:
      "Gruppo «anthropic-org»: 40 richieste/min condivise tra le 3 chiavi. Aggiungere chiavi non moltiplica la quota.",
    state: "degraded",
    stateNote: "1 chiave in cooldown · reset tra 4 min",
    budgetUsd: 80,
    spentUsd: 65.6,
    cycleLabel: "Dicembre 2026",
    lastTest: {
      at: "21 dic, 07:38",
      ok: true,
      latencyMs: 412,
      detail: "200 OK",
    },
    keys: [
      {
        id: "anthropic-key-1",
        masked: "sk-ant-…a1b2",
        fingerprint: "fp_71c9e2",
        label: "Principale",
        priority: 1,
        weight: 3,
        state: "healthy",
        budgetUsd: 45,
        spentUsd: 38.6,
        lastUsed: "2 min fa",
      },
      {
        id: "anthropic-key-2",
        masked: "sk-ant-…c4d9",
        fingerprint: "fp_9a03f4",
        label: "Riserva",
        priority: 2,
        weight: 1,
        state: "healthy",
        budgetUsd: 25,
        spentUsd: 22,
        lastUsed: "14 min fa",
      },
      {
        id: "anthropic-key-3",
        masked: "sk-ant-…e7f1",
        fingerprint: "fp_2b6d18",
        label: "Batch",
        priority: 2,
        weight: 1,
        state: "cooldown",
        stateNote: "429 · reset tra 4 min",
        budgetUsd: 10,
        spentUsd: 5,
        lastUsed: "6 min fa",
      },
    ],
  },
  {
    id: "openai",
    name: "OpenAI",
    monogram: "OA",
    tone: "mint",
    adapter: "openai-responses",
    endpoint: "https://api.openai.com/v1",
    strategy: "weighted",
    keyPrefix: "sk-proj-",
    quotaGroup: "team-core",
    quotaNote:
      "Gruppo «team-core» condiviso con DeepSeek: 120 richieste/min aggregate tra i due provider. Il tetto vale per gruppo, non per chiave.",
    sharedWith: ["DeepSeek"],
    state: "healthy",
    stateNote: "2 chiavi attive su 3 · 1 in quarantena",
    budgetUsd: 60,
    spentUsd: 45.4,
    cycleLabel: "Dicembre 2026",
    lastTest: {
      at: "21 dic, 07:31",
      ok: true,
      latencyMs: 588,
      detail: "200 OK",
    },
    keys: [
      {
        id: "openai-key-1",
        masked: "sk-proj-…d8e2",
        fingerprint: "fp_5e1c77",
        label: "Principale",
        priority: 1,
        weight: 4,
        state: "healthy",
        budgetUsd: 25,
        spentUsd: 21.6,
        lastUsed: "1 min fa",
      },
      {
        id: "openai-key-2",
        masked: "sk-proj-…b3a7",
        fingerprint: "fp_4c8a12",
        label: "Secondaria",
        priority: 1,
        weight: 2,
        state: "healthy",
        budgetUsd: 20,
        spentUsd: 19.4,
        lastUsed: "8 min fa",
      },
      {
        id: "openai-key-3",
        masked: "sk-proj-…f9c0",
        fingerprint: "fp_d047ee",
        label: "Batch",
        priority: 2,
        weight: 0,
        state: "quarantined",
        stateNote: "401 ripetuti · da ruotare o rimuovere",
        budgetUsd: 15,
        spentUsd: 4.4,
        lastUsed: "3 h fa",
      },
    ],
  },
  {
    id: "deepseek",
    name: "DeepSeek",
    monogram: "DS",
    tone: "blue",
    adapter: "openai-chat",
    endpoint: "https://api.deepseek.com/v1",
    strategy: "sticky",
    keyPrefix: "sk-ds-",
    quotaGroup: "team-core",
    quotaNote:
      "Gruppo «team-core» condiviso con OpenAI: lo stesso tetto di 120 richieste/min. Le chiavi in più non aggiungono capacità.",
    sharedWith: ["OpenAI"],
    state: "healthy",
    budgetUsd: 20,
    spentUsd: 6.8,
    cycleLabel: "Dicembre 2026",
    lastTest: {
      at: "21 dic, 06:55",
      ok: true,
      latencyMs: 731,
      detail: "200 OK",
    },
    keys: [
      {
        id: "deepseek-key-1",
        masked: "sk-ds-…7c3b",
        fingerprint: "fp_a1f5d0",
        label: "Principale",
        priority: 1,
        weight: 1,
        state: "healthy",
        budgetUsd: 15,
        spentUsd: 5.9,
        lastUsed: "12 min fa",
      },
      {
        id: "deepseek-key-2",
        masked: "sk-ds-…2e8a",
        fingerprint: "fp_03b9c6",
        label: "Riserva",
        priority: 2,
        weight: 1,
        state: "healthy",
        budgetUsd: 5,
        spentUsd: 0.9,
        lastUsed: "3 h fa",
      },
    ],
  },
  {
    id: "ollama",
    name: "Ollama locale",
    monogram: "OL",
    tone: "amber",
    adapter: "ollama-chat",
    endpoint: "http://127.0.0.1:11434",
    strategy: "round_robin",
    keyPrefix: "ollama-",
    quotaGroup: "locale",
    quotaNote:
      "Gruppo «locale»: nessun tetto di richieste. L’inferenza resta su questa macchina e non consuma budget API.",
    state: "healthy",
    stateNote: "Endpoint locale · solo 127.0.0.1",
    local: true,
    budgetUsd: 0,
    spentUsd: 0,
    cycleLabel: "Nessun ciclo di spesa",
    lastTest: {
      at: "21 dic, 07:12",
      ok: true,
      latencyMs: 92,
      detail: "200 OK",
    },
    keys: [
      {
        id: "ollama-key-1",
        masked: "ollama-…4f7a",
        fingerprint: "fp_locale",
        label: "Token locale (opzionale)",
        priority: 1,
        weight: 1,
        state: "healthy",
        budgetUsd: 0,
        spentUsd: 0,
        lastUsed: "5 min fa",
      },
    ],
  },
];
