import type { UsageModelStat } from "../preview/usage";

/**
 * Ordinamento locale della tabella Utilizzo (pattern costi/gestione):
 * ordina solo le righe già mostrate, nessun dato nuovo. L'ordine
 * predefinito è quello ricevuto; al primo clic le colonne numeriche
 * vanno in decrescente (il valore più alto è di solito quello cercato:
 * costo, richieste), Modello in crescente alfabetico. Clic successivi
 * sulla stessa colonna invertono la direzione. A parità di valore
 * l'ordine ricevuto è conservato (sort stabile), così le righe non
 * saltano tra un clic e l'altro.
 */

export type UsageSortKey = "name" | "requests" | "inputTokens" | "outputTokens" | "cacheTokens" | "costUsd";
export type UsageSortDirection = "ascending" | "descending";

export interface UsageSort {
  key: UsageSortKey;
  direction: UsageSortDirection;
}

export function nextUsageSort(current: UsageSort | null, key: UsageSortKey): UsageSort {
  if (current && current.key === key) {
    return { key, direction: current.direction === "ascending" ? "descending" : "ascending" };
  }
  return { key, direction: key === "name" ? "ascending" : "descending" };
}

export function sortUsageModels(models: UsageModelStat[], sort: UsageSort | null): UsageModelStat[] {
  if (!sort) return models;
  const sign = sort.direction === "ascending" ? 1 : -1;
  return [...models].sort((a, b) => {
    if (sort.key === "name") {
      return sign * a.name.localeCompare(b.name, "it-IT", { numeric: true });
    }
    return sign * (a[sort.key] - b[sort.key]);
  });
}
