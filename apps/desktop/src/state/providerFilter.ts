import {
  keyStateLabels,
  providerStateLabels,
  strategyLabels,
  type ProviderPreview,
} from "../preview/providers";

/**
 * Ricerca e filtro locali dell'elenco Provider (pattern viste di
 * gestione): lavora solo sui provider già mostrati, nessun dato nuovo.
 * La ricerca è per parole senza accenti né maiuscole e guarda nome,
 * adattatore, indirizzo, gruppo di quota, strategia, stato e chiavi
 * (etichetta, maschera, stato, causa): «riserva pausa» trova il
 * provider con la chiave di riserva in pausa. I filtri rapidi sono
 * derivati dai dati mostrati: «Da controllare» = provider non
 * pienamente operativo o almeno una chiave non operativa; «Budget a
 * rischio» = almeno una chiave al 90% del budget o oltre (stessa
 * soglia dell'avviso in riga); «Senza chiavi» = nessuna chiave.
 */

export type ProviderFilter = "all" | "attention" | "budget" | "no-keys";

export const providerFilterLabels: Record<ProviderFilter, string> = {
  all: "Tutti",
  attention: "Da controllare",
  budget: "Budget a rischio",
  "no-keys": "Senza chiavi",
};

function normalize(value: string): string {
  return value
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase();
}

/** Importo come a schermo (virgola) e come lo si digita (punto). */
function searchableUsd(value: number): string {
  const formatted = value.toLocaleString("it-IT", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  return `${formatted} $ ${formatted.replace(",", ".")} $`;
}

function searchableText(provider: ProviderPreview): string {
  const parts = [
    provider.name,
    provider.adapter,
    provider.endpoint,
    provider.quotaGroup ?? "",
    strategyLabels[provider.strategy],
    providerStateLabels[provider.state],
  ];
  for (const key of provider.keys) {
    parts.push(key.label, key.masked, keyStateLabels[key.state], key.stateNote ?? "");
    // Anche il testo visibile in riga: «peso 3», «33,60» e l'avviso
    // budget devono trovarsi cercando ciò che si vede.
    parts.push(`priorità ${key.priority}`, `peso ${key.weight}`);
    if (key.budgetUsd <= 0) {
      parts.push("nessun costo");
    } else {
      parts.push(
        `spesa ${searchableUsd(key.spentUsd)} / ${searchableUsd(key.budgetUsd)}`,
      );
      const ratio = key.spentUsd / key.budgetUsd;
      if (ratio >= 1) parts.push("budget esaurito");
      else if (ratio >= 0.9) parts.push("budget quasi esaurito");
    }
  }
  return normalize(parts.join(" "));
}

export function providerNeedsAttention(provider: ProviderPreview): boolean {
  return provider.state !== "healthy" || provider.keys.some((key) => key.state !== "healthy");
}

export function providerBudgetAtRisk(provider: ProviderPreview): boolean {
  return provider.keys.some(
    (key) => key.budgetUsd > 0 && key.spentUsd / key.budgetUsd >= 0.9,
  );
}

export function filterProviders(
  providers: ProviderPreview[],
  query: string,
  filter: ProviderFilter,
): ProviderPreview[] {
  const words = normalize(query).split(/\s+/).filter(Boolean);
  const byFilter = providers.filter((provider) => {
    if (filter === "attention" && !providerNeedsAttention(provider)) return false;
    if (filter === "budget" && !providerBudgetAtRisk(provider)) return false;
    if (filter === "no-keys" && provider.keys.length > 0) return false;
    return true;
  });
  if (words.length === 0) return byFilter;
  const texts = byFilter.map((provider) => searchableText(provider));
  // Frase contigua prima («peso 3» è solo chi ha peso 3, non chi ha
  // «peso» e un 3 nella spesa); senza frase, parole in qualsiasi ordine
  // («riserva pausa»).
  if (words.length > 1) {
    const phrase = words.join(" ");
    const phraseMatches = byFilter.filter((_, index) =>
      texts[index]?.includes(phrase),
    );
    if (phraseMatches.length > 0) return phraseMatches;
  }
  return byFilter.filter((_, index) =>
    words.every((word) => texts[index]?.includes(word)),
  );
}
