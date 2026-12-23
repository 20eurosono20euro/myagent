import { describe, expect, it } from "vitest";
import type { UsageModelStat } from "../preview/usage";
import { nextUsageSort, sortUsageModels } from "./usageSort";

const models: UsageModelStat[] = [
  { id: "a", name: "Modello 10", requests: 5, inputTokens: 100, outputTokens: 10, cacheTokens: 0, costUsd: 2 },
  { id: "b", name: "Modello 2", requests: 9, inputTokens: 50, outputTokens: 30, cacheTokens: 7, costUsd: 2 },
  { id: "c", name: "Alfa", requests: 1, inputTokens: 200, outputTokens: 20, cacheTokens: 3, costUsd: 9 },
];

describe("sortUsageModels", () => {
  it("senza ordinamento conserva l'ordine ricevuto", () => {
    expect(sortUsageModels(models, null).map((m) => m.id)).toEqual(["a", "b", "c"]);
  });

  it("ordina le numeriche in decrescente e crescente", () => {
    expect(sortUsageModels(models, { key: "requests", direction: "descending" }).map((m) => m.id))
      .toEqual(["b", "a", "c"]);
    expect(sortUsageModels(models, { key: "costUsd", direction: "ascending" }).map((m) => m.id))
      .toEqual(["a", "b", "c"]);
  });

  it("a parità di valore conserva l'ordine ricevuto (stabile)", () => {
    // a e b hanno lo stesso costo: restano a prima di b in entrambe le direzioni.
    expect(sortUsageModels(models, { key: "costUsd", direction: "descending" }).map((m) => m.id))
      .toEqual(["c", "a", "b"]);
  });

  it("ordina i nomi con numeri naturali (2 prima di 10)", () => {
    expect(sortUsageModels(models, { key: "name", direction: "ascending" }).map((m) => m.id))
      .toEqual(["c", "b", "a"]);
  });

  it("non modifica l'array ricevuto", () => {
    const before = [...models];
    sortUsageModels(models, { key: "requests", direction: "ascending" });
    expect(models).toEqual(before);
  });
});

describe("nextUsageSort", () => {
  it("primo clic: numeriche decrescenti, Modello crescente", () => {
    expect(nextUsageSort(null, "costUsd")).toEqual({ key: "costUsd", direction: "descending" });
    expect(nextUsageSort(null, "name")).toEqual({ key: "name", direction: "ascending" });
  });

  it("clic sulla stessa colonna inverte, su un'altra riparte dal default", () => {
    expect(nextUsageSort({ key: "costUsd", direction: "descending" }, "costUsd"))
      .toEqual({ key: "costUsd", direction: "ascending" });
    expect(nextUsageSort({ key: "costUsd", direction: "ascending" }, "requests"))
      .toEqual({ key: "requests", direction: "descending" });
  });
});
