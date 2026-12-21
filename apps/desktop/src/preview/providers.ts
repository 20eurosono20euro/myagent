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
  budgetUsd: number;
  spentUsd: number;
  lastUsed: string;
}

export interface ProviderCardPreview {
  id: string;
  name: string;
  adapter: string;
  endpoint: string;
  strategy: ProviderStrategy;
  /** One shared-quota line per card; no separate quota group elsewhere. */
  quotaNote: string;
  state: ProviderHealth;
  stateNote?: string;
  /** Local inference: no API cost. */
  local?: boolean;
  budgetUsd: number;
  spentUsd: number;
  cycleLabel: string;
  keys: ProviderKeyPreview[];
}

export const strategyLabels: Record<ProviderStrategy, string> = {
  priority: "priorità",
  sticky: "sticky",
  weighted: "peso",
  round_robin: "a rotazione",
};

export const keyStateLabels: Record<ProviderKeyState, string> = {
  healthy: "Operativa",
  cooldown: "In pausa",
  quarantined: "In quarantena",
};

export const demoProviders: ProviderCardPreview[] = [
  {
    id: "anthropic",
    name: "Anthropic",
    adapter: "anthropic-messages",
    endpoint: "https://api.anthropic.com/v1",
    strategy: "priority",
    quotaNote:
      "Quota del gruppo anthropic-org: 40 richieste al minuto condivise tra le 2 chiavi; aggiungerne non aumenta la quota.",
    state: "degraded",
    stateNote: "1 chiave in pausa: riprova tra 4 min.",
    budgetUsd: 45,
    spentUsd: 38.6,
    cycleLabel: "dicembre 2026",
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
        lastUsed: "2 min fa",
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
        lastUsed: "6 min fa",
      },
    ],
  },
  {
    id: "openai",
    name: "OpenAI",
    adapter: "openai-responses",
    endpoint: "https://api.openai.com/v1",
    strategy: "weighted",
    quotaNote:
      "Quota del gruppo team-core: 120 richieste al minuto; le chiavi si dividono lo stesso tetto.",
    state: "degraded",
    stateNote: "1 chiave in quarantena: il traffico usa la principale.",
    budgetUsd: 40,
    spentUsd: 25.4,
    cycleLabel: "dicembre 2026",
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
        lastUsed: "1 min fa",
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
        lastUsed: "3 h fa",
      },
    ],
  },
  {
    id: "ollama",
    name: "Ollama locale",
    adapter: "ollama-chat",
    endpoint: "http://127.0.0.1:11434",
    strategy: "round_robin",
    quotaNote: "Nessun limite di richieste: l’inferenza resta su questa macchina.",
    state: "healthy",
    local: true,
    budgetUsd: 0,
    spentUsd: 0,
    cycleLabel: "nessun costo API",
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
        lastUsed: "5 min fa",
      },
    ],
  },
];
