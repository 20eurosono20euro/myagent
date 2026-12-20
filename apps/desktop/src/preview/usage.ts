/**
 * Demo fixture for the Settings > Usage preview.
 *
 * Everything here is deterministic synthetic data. It does not call a
 * provider, myagentd or the network. The screen labels it as demo data.
 * The shape mirrors the future `/usage/summary` aggregation (tokens, requests,
 * cache, estimated cost, per-model share).
 */

export type UsageRange = "7d" | "30d" | "90d";

export interface UsageModelStat {
  id: string;
  name: string;
  provider: string;
  color: string;
  requests: number;
  inputTokens: number;
  outputTokens: number;
  cacheTokens: number;
  costUsd: number;
  totalTokens: number;
  share: number;
}

export interface UsageDayPoint {
  label: string;
  values: number[];
  total: number;
}

export interface UsageSnapshot {
  range: UsageRange;
  rangeLabel: string;
  shortLabel: string;
  periodLabel: string;
  bucketLabel: string;
  days: number;
  trendLabel: string;
  labelEvery: number;
  totalRequests: number;
  totalInput: number;
  totalOutput: number;
  totalCache: number;
  totalTokens: number;
  totalCost: number;
  cacheShare: number;
  requestsPerDay: number;
  models: UsageModelStat[];
  daily: UsageDayPoint[];
  maxDaily: number;
}

interface ModelSeed {
  id: string;
  name: string;
  provider: string;
  color: string;
  requests: number;
  inputTokens: number;
  outputTokens: number;
  cacheTokens: number;
  costUsd: number;
}

const baseModels: ModelSeed[] = [
  {
    id: "claude-sonnet-5-5",
    name: "Claude Sonnet 5.5",
    provider: "Anthropic",
    color: "#a78bfa",
    requests: 4820,
    inputTokens: 14_600_000,
    outputTokens: 4_800_000,
    cacheTokens: 3_100_000,
    costUsd: 39.42,
  },
  {
    id: "gpt-6-2-sol",
    name: "GPT-6.2 Sol",
    provider: "OpenAI",
    color: "#7df0c4",
    requests: 3960,
    inputTokens: 11_200_000,
    outputTokens: 3_600_000,
    cacheTokens: 1_800_000,
    costUsd: 21.85,
  },
  {
    id: "deepseek-v4-1-flash",
    name: "DeepSeek V4.1 Flash",
    provider: "DeepSeek",
    color: "#60a5fa",
    requests: 6320,
    inputTokens: 8_400_000,
    outputTokens: 2_900_000,
    cacheTokens: 2_400_000,
    costUsd: 4.96,
  },
  {
    id: "gemini-3-8-flash",
    name: "Gemini 3.8 Flash",
    provider: "Google",
    color: "#f5c77e",
    requests: 2180,
    inputTokens: 4_600_000,
    outputTokens: 1_100_000,
    cacheTokens: 900_000,
    costUsd: 5.62,
  },
  {
    id: "qwen3-32b",
    name: "Qwen3 32B",
    provider: "Ollama locale",
    color: "#fb8fa3",
    requests: 1140,
    inputTokens: 1_400_000,
    outputTokens: 400_000,
    cacheTokens: 200_000,
    costUsd: 0,
  },
];

const rangeConfig: Record<
  UsageRange,
  {
    rangeLabel: string;
    shortLabel: string;
    days: number;
    buckets: number;
    bucketDays: number;
    multiplier: number;
    trendLabel: string;
    labelEvery: number;
    phase: number;
  }
> = {
  "7d": {
    rangeLabel: "Ultimi 7 giorni",
    shortLabel: "7g",
    days: 7,
    buckets: 7,
    bucketDays: 1,
    multiplier: 0.24,
    trendLabel: "+9,8%",
    labelEvery: 1,
    phase: 0.6,
  },
  "30d": {
    rangeLabel: "Ultimi 30 giorni",
    shortLabel: "30g",
    days: 30,
    buckets: 30,
    bucketDays: 1,
    multiplier: 1,
    trendLabel: "+12,4%",
    labelEvery: 5,
    phase: 1.8,
  },
  "90d": {
    rangeLabel: "Ultimi 90 giorni",
    shortLabel: "90g",
    days: 90,
    buckets: 30,
    bucketDays: 3,
    multiplier: 2.75,
    trendLabel: "+31,6%",
    labelEvery: 5,
    phase: 3.1,
  },
};

const endDate = new Date(Date.UTC(2026, 11, 20));

function addDays(date: Date, days: number): Date {
  return new Date(date.getTime() + days * 86_400_000);
}

function formatDayMonth(date: Date): string {
  const day = new Intl.DateTimeFormat("it-IT", {
    day: "numeric",
    timeZone: "UTC",
  }).format(date);
  const month = new Intl.DateTimeFormat("it-IT", {
    month: "short",
    timeZone: "UTC",
  })
    .format(date)
    .replace(".", "");
  return `${day} ${month}`;
}

function periodLabel(days: number): string {
  const start = addDays(endDate, -(days - 1));
  return `${formatDayMonth(start)} – ${formatDayMonth(endDate)} ${endDate.getUTCFullYear()}`;
}

function buildDaily(
  models: UsageModelStat[],
  config: (typeof rangeConfig)[UsageRange],
): UsageDayPoint[] {
  const start = addDays(endDate, -(config.days - 1));
  const raw = models.map((model, modelIndex) => {
    const tokenTotal = model.totalTokens;
    const weights = Array.from({ length: config.buckets }, (_, bucket) => {
      const progress = config.buckets > 1 ? bucket / (config.buckets - 1) : 0.5;
      const growth = 0.82 + 0.36 * progress;
      const wave =
        0.86 +
        0.16 * Math.sin(bucket * 0.8 + modelIndex * 1.3 + config.phase) +
        0.08 * Math.cos(bucket * 0.37 + modelIndex * 0.7);
      const noise =
        0.96 + 0.08 * Math.sin((bucket + 1) * (modelIndex + 1) * 1.13 + config.phase * 2);
      return Math.max(0.35, growth * wave * noise);
    });
    const sum = weights.reduce((total, weight) => total + weight, 0);
    return weights.map((weight) => (sum > 0 ? (tokenTotal * weight) / sum : 0));
  });

  return Array.from({ length: config.buckets }, (_, bucket) => {
    const values = models.map((_, modelIndex) => {
      const series = raw[modelIndex];
      return series?.[bucket] ?? 0;
    });
    return {
      label: formatDayMonth(addDays(start, bucket * config.bucketDays)),
      values,
      total: values.reduce((total, value) => total + value, 0),
    };
  });
}

export function buildUsageSnapshot(range: UsageRange): UsageSnapshot {
  const config = rangeConfig[range];
  const scaled = baseModels.map((model) => {
    const requests = Math.round(model.requests * config.multiplier);
    const inputTokens = Math.round(model.inputTokens * config.multiplier);
    const outputTokens = Math.round(model.outputTokens * config.multiplier);
    const cacheTokens = Math.round(model.cacheTokens * config.multiplier);
    const costUsd = Number((model.costUsd * config.multiplier).toFixed(2));
    return {
      ...model,
      requests,
      inputTokens,
      outputTokens,
      cacheTokens,
      costUsd,
      totalTokens: inputTokens + outputTokens,
      share: 0,
    };
  });

  const totalRequests = scaled.reduce((total, model) => total + model.requests, 0);
  const totalInput = scaled.reduce((total, model) => total + model.inputTokens, 0);
  const totalOutput = scaled.reduce((total, model) => total + model.outputTokens, 0);
  const totalCache = scaled.reduce((total, model) => total + model.cacheTokens, 0);
  const totalTokens = totalInput + totalOutput;
  const totalCost = Number(
    scaled.reduce((total, model) => total + model.costUsd, 0).toFixed(2),
  );

  const models = scaled.map((model) => ({
    ...model,
    share: totalTokens > 0 ? model.totalTokens / totalTokens : 0,
  }));

  const daily = buildDaily(models, config);
  const maxDaily = daily.reduce((maximum, point) => Math.max(maximum, point.total), 0);

  return {
    range,
    rangeLabel: config.rangeLabel,
    shortLabel: config.shortLabel,
    periodLabel: periodLabel(config.days),
    bucketLabel:
      config.bucketDays === 1
        ? `${config.rangeLabel} · ogni barra = 1 giorno`
        : `${config.rangeLabel} · ogni barra = ${config.bucketDays} giorni`,
    days: config.days,
    trendLabel: config.trendLabel,
    labelEvery: config.labelEvery,
    totalRequests,
    totalInput,
    totalOutput,
    totalCache,
    totalTokens,
    totalCost,
    cacheShare: totalInput > 0 ? totalCache / totalInput : 0,
    requestsPerDay: config.days > 0 ? totalRequests / config.days : 0,
    models,
    daily,
    maxDaily,
  };
}

export const usageRanges: Array<{ id: UsageRange; label: string; shortLabel: string }> = [
  { id: "7d", label: "Ultimi 7 giorni", shortLabel: "7g" },
  { id: "30d", label: "Ultimi 30 giorni", shortLabel: "30g" },
  { id: "90d", label: "Ultimi 90 giorni", shortLabel: "90g" },
];
