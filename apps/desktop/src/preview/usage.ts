/**
 * Fixture di anteprima per Impostazioni > Utilizzo.
 *
 * Dati sintetici e deterministici, mostrati solo quando l'utente attiva
 * «Mostra esempi»: nessun provider, myagentd o rete viene interpellato.
 * I nomi sono generici ("Modello di esempio N"): niente versioni di modello
 * inventate che possano sembrare nomi reali.
 * La forma rispecchia la futura aggregazione `/usage/summary` (totali del
 * periodo più totali per modello).
 */

export type UsageRange = "7d" | "30d" | "90d";

export interface UsageModelStat {
  id: string;
  name: string;
  requests: number;
  inputTokens: number;
  outputTokens: number;
  cacheTokens: number;
  costUsd: number;
}

export interface UsageSnapshot {
  rangeLabel: string;
  periodLabel: string;
  totalRequests: number;
  totalCache: number;
  totalTokens: number;
  totalCost: number;
  models: UsageModelStat[];
}

const baseModels: UsageModelStat[] = [
  {
    id: "modello-esempio-1",
    name: "Modello di esempio 1",
    requests: 4820,
    inputTokens: 14_600_000,
    outputTokens: 4_800_000,
    cacheTokens: 3_100_000,
    costUsd: 39.42,
  },
  {
    id: "modello-esempio-2",
    name: "Modello di esempio 2",
    requests: 3960,
    inputTokens: 11_200_000,
    outputTokens: 3_600_000,
    cacheTokens: 1_800_000,
    costUsd: 21.85,
  },
  {
    id: "modello-esempio-3",
    name: "Modello di esempio 3",
    requests: 6320,
    inputTokens: 8_400_000,
    outputTokens: 2_900_000,
    cacheTokens: 2_400_000,
    costUsd: 4.96,
  },
  {
    id: "modello-esempio-4",
    name: "Modello di esempio 4",
    requests: 2180,
    inputTokens: 4_600_000,
    outputTokens: 1_100_000,
    cacheTokens: 900_000,
    costUsd: 5.62,
  },
  {
    id: "modello-esempio-5",
    name: "Modello di esempio 5",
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
    days: number;
    multiplier: number;
  }
> = {
  "7d": {
    rangeLabel: "Ultimi 7 giorni",
    days: 7,
    multiplier: 0.24,
  },
  "30d": {
    rangeLabel: "Ultimi 30 giorni",
    days: 30,
    multiplier: 1,
  },
  "90d": {
    rangeLabel: "Ultimi 90 giorni",
    days: 90,
    multiplier: 2.75,
  },
};

function utcDay(date: Date): Date {
  return new Date(Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()));
}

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

function periodLabel(days: number, endDate: Date): string {
  const start = addDays(endDate, -(days - 1));
  const startYear =
    start.getUTCFullYear() === endDate.getUTCFullYear()
      ? ""
      : ` ${start.getUTCFullYear()}`;
  return `${formatDayMonth(start)}${startYear} – ${formatDayMonth(endDate)} ${endDate.getUTCFullYear()}`;
}

export function buildUsageSnapshot(range: UsageRange, now: Date = new Date()): UsageSnapshot {
  // «Ultimi N giorni» deve finire oggi, non a una data fissa della fixture.
  const endDate = utcDay(now);
  const config = rangeConfig[range];
  const models = baseModels.map((model) => ({
    id: model.id,
    name: model.name,
    requests: Math.round(model.requests * config.multiplier),
    inputTokens: Math.round(model.inputTokens * config.multiplier),
    outputTokens: Math.round(model.outputTokens * config.multiplier),
    cacheTokens: Math.round(model.cacheTokens * config.multiplier),
    costUsd: Number((model.costUsd * config.multiplier).toFixed(2)),
  }));

  const totalRequests = models.reduce((total, model) => total + model.requests, 0);
  const totalCache = models.reduce((total, model) => total + model.cacheTokens, 0);
  const totalTokens = models.reduce(
    (total, model) => total + model.inputTokens + model.outputTokens,
    0,
  );
  const totalCost = Number(
    models.reduce((total, model) => total + model.costUsd, 0).toFixed(2),
  );

  return {
    rangeLabel: config.rangeLabel,
    periodLabel: periodLabel(config.days, endDate),
    totalRequests,
    totalCache,
    totalTokens,
    totalCost,
    models,
  };
}

export const usageRanges: Array<{ id: UsageRange; label: string; shortLabel: string }> = [
  { id: "7d", label: "Ultimi 7 giorni", shortLabel: "7 giorni" },
  { id: "30d", label: "Ultimi 30 giorni", shortLabel: "30 giorni" },
  { id: "90d", label: "Ultimi 90 giorni", shortLabel: "90 giorni" },
];
