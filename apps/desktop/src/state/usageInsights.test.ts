import { describe, expect, it } from "vitest";
import type { UsageModelStat } from "../preview/usage";
import {
  costSharePercent,
  formatCostShare,
  totalModelCost,
  usageInsights,
} from "./usageInsights";

function model(partial: Partial<UsageModelStat>): UsageModelStat {
  return {
    id: "m",
    name: "Modello",
    requests: 0,
    inputTokens: 0,
    outputTokens: 0,
    cacheTokens: 0,
    costUsd: 0,
    ...partial,
  };
}

describe("usageInsights", () => {
  it("quota sul totale delle righe", () => {
    const a = model({ costUsd: 30 });
    const b = model({ costUsd: 10 });
    const total = totalModelCost([a, b]);
    expect(total).toBe(40);
    expect(costSharePercent(a, total)).toBe(75);
    expect(costSharePercent(b, total)).toBe(25);
  });

  it("totale zero o costi sporchi: quota zero, mai NaN o oltre 100", () => {
    expect(costSharePercent(model({ costUsd: 5 }), 0)).toBe(0);
    expect(costSharePercent(model({ costUsd: -5 }), 10)).toBe(0);
    expect(costSharePercent(model({ costUsd: Number.NaN }), 10)).toBe(0);
    expect(totalModelCost([model({ costUsd: -1 }), model({ costUsd: 2 })])).toBe(2);
  });

  it("formatta in italiano con decimale solo se serve", () => {
    expect(formatCostShare(42.34)).toBe("42,3%");
    expect(formatCostShare(100)).toBe("100%");
    expect(formatCostShare(0)).toBe("0%");
    expect(formatCostShare(Number.NaN)).toBe("0%");
  });

  it("modello più costoso e costo medio per richiesta", () => {
    const insights = usageInsights([
      model({ name: "A", costUsd: 10, requests: 100 }),
      model({ name: "B", costUsd: 30, requests: 300 }),
    ]);
    expect(insights.topModel).toEqual({ name: "B", sharePercent: 75 });
    expect(insights.averageCostPerRequest).toBeCloseTo(0.1);
  });

  it("senza costi o richieste: null espliciti", () => {
    expect(usageInsights([])).toEqual({ topModel: null, averageCostPerRequest: null });
    expect(usageInsights([model({ requests: 5 })]).topModel).toBeNull();
    expect(usageInsights([model({ costUsd: 5 })]).averageCostPerRequest).toBeNull();
  });
});
