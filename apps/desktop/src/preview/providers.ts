/**
 * Demo fixture for the Provider & keys preview.
 *
 * Everything here is deterministic synthetic data. It does not call a
 * provider, myagentd or the network. The screen is read-only and labels
 * itself as demo data; there are no actions to fake.
 *
 * The shape mirrors the future admin listener (F-04): one logical provider
 * with nested credentials, each with priority/weight, runtime state and
 * budget. Two keys of one provider are two credentials of that provider,
 * never two providers.
 *
 * Only fields the screen actually renders live here: no prose notes, no
 * cycle labels, no provider-level totals (the per-key budgets are the source
 * of truth), no last-used timestamps.
 */

export type ProviderStrategy = "priority" | "sticky" | "weighted" | "round_robin";
export type ProviderHealth = "healthy" | "degraded";
export type ProviderKeyState = "healthy" | "cooldown" | "quarantined";

export interface ProviderKeyPreview {
  id: string;
  /** Always masked: the full key never reaches the client. */
  masked: string;
  label: string;
  /** 1 = highest priority. */
  priority: number;
  weight: number;
  state: ProviderKeyState;
  /** Cause and reset time for cooldown/quarantined keys. */
  stateNote?: string;
  /** Budget and spend for the current cycle in USD; 0 budget = no API cost. */
  budgetUsd: number;
  spentUsd: number;
}

export interface ProviderPreview {
  id: string;
  name: string;
  adapter: string;
  endpoint: string;
  strategy: ProviderStrategy;
  /** Shared quota group, present only when the provider has one. */
  quotaGroup?: string;
  state: ProviderHealth;
  keys: ProviderKeyPreview[];
}

export const strategyLabels: Record<ProviderStrategy, string> = {
  priority: "priorità",
  sticky: "sticky",
  weighted: "peso",
  round_robin: "a rotazione",
};

export const providerStateLabels: Record<ProviderHealth, string> = {
  healthy: "Operativo",
  degraded: "Parzialmente operativo",
};

export const keyStateLabels: Record<ProviderKeyState, string> = {
  healthy: "Operativo",
  cooldown: "In pausa",
  quarantined: "In quarantena",
};

export const demoProviders: ProviderPreview[] = [
  {
    id: "anthropic",
    name: "Anthropic",
    adapter: "anthropic-messages",
    endpoint: "https://api.anthropic.com/v1",
    strategy: "priority",
    quotaGroup: "anthropic-org",
    state: "degraded",
    keys: [
      {
        id: "anthropic-key-1",
        masked: "sk-ant-…a1b2",
        label: "Principale",
        priority: 1,
        weight: 3,
        state: "healthy",
        budgetUsd: 35,
        spentUsd: 33.6,
      },
      {
        id: "anthropic-key-2",
        masked: "sk-ant-…e7f1",
        label: "Riserva",
        priority: 2,
        weight: 1,
        state: "cooldown",
        stateNote: "429, riprova tra 4 min",
        budgetUsd: 10,
        spentUsd: 5,
      },
    ],
  },
  {
    id: "openai",
    name: "OpenAI",
    adapter: "openai-responses",
    endpoint: "https://api.openai.com/v1",
    strategy: "weighted",
    quotaGroup: "team-core",
    state: "degraded",
    keys: [
      {
        id: "openai-key-1",
        masked: "sk-proj-…d8e2",
        label: "Principale",
        priority: 1,
        weight: 4,
        state: "healthy",
        budgetUsd: 30,
        spentUsd: 21.6,
      },
      {
        id: "openai-key-2",
        masked: "sk-proj-…f9c0",
        label: "Batch",
        priority: 2,
        weight: 0,
        state: "quarantined",
        stateNote: "401 ripetuti, da ruotare",
        budgetUsd: 15,
        spentUsd: 3.8,
      },
    ],
  },
  {
    id: "ollama",
    name: "Ollama locale",
    adapter: "ollama-chat",
    endpoint: "http://127.0.0.1:11434",
    strategy: "round_robin",
    state: "healthy",
    keys: [
      {
        id: "ollama-key-1",
        masked: "ollama-…4f7a",
        label: "Accesso locale",
        priority: 1,
        weight: 1,
        state: "healthy",
        budgetUsd: 0,
        spentUsd: 0,
      },
    ],
  },
];
