import type { UsageModelStat } from "../preview/usage";

/**
 * Quota di costo per modello (pattern costi a vista): deriva solo
 * dalle righe già mostrate, nessun dato nuovo. La quota è calcolata
 * sul totale delle righe, non sul totale dichiarato dalla sintesi,
 * così barra e percentuale restano coerenti anche se il backend
 * un domani restituisse un totale con arrotondamenti diversi.
 * Costi negativi o non finiti valgono zero: una barra negativa o
 * oltre il 100% sarebbe un dato inventato.
 */

function cleanCost(value: number): number {
  return Number.isFinite(value) && value > 0 ? value : 0;
}

export function totalModelCost(models: UsageModelStat[]): number {
  return models.reduce((sum, model) => sum + cleanCost(model.costUsd), 0);
}

/** Quota 0–100 del costo del modello sul totale delle righe. */
export function costSharePercent(model: UsageModelStat, total: number): number {
  if (!Number.isFinite(total) || total <= 0) return 0;
  const share = (cleanCost(model.costUsd) / total) * 100;
  return Math.min(100, Math.max(0, share));
}

const shareFormat = new Intl.NumberFormat("it-IT", {
  minimumFractionDigits: 0,
  maximumFractionDigits: 1,
});

/** «42,3%», «0%», «100%»: una cifra decimale solo quando serve. */
export function formatCostShare(percent: number): string {
  const safe = Number.isFinite(percent) ? Math.min(100, Math.max(0, percent)) : 0;
  return `${shareFormat.format(safe)}%`;
}

export interface UsageInsights {
  /** Modello col costo più alto tra le righe mostrate, se ce n'è uno con costo > 0. */
  topModel: { name: string; sharePercent: number } | null;
  /** Costo medio per richiesta, null senza richieste (mai una divisione per zero). */
  averageCostPerRequest: number | null;
}

export function usageInsights(models: UsageModelStat[]): UsageInsights {
  const total = totalModelCost(models);
  let top: UsageModelStat | null = null;
  for (const model of models) {
    if (cleanCost(model.costUsd) > 0 && (!top || model.costUsd > top.costUsd)) {
      top = model;
    }
  }
  const requests = models.reduce(
    (sum, model) => sum + (Number.isFinite(model.requests) && model.requests > 0 ? model.requests : 0),
    0,
  );
  return {
    topModel: top ? { name: top.name, sharePercent: costSharePercent(top, total) } : null,
    averageCostPerRequest: requests > 0 ? total / requests : null,
  };
}
