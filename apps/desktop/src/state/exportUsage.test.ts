import { describe, expect, it } from "vitest";
import { usageCsvFileName, usageToCsv } from "./exportUsage";
import type { UsageSnapshot } from "../preview/usage";

const snapshot: UsageSnapshot = {
  rangeLabel: "Ultimi 30 giorni",
  periodLabel: "24 novembre – 23 dicembre 2026",
  totalRequests: 30,
  totalCache: 300,
  totalTokens: 3300,
  totalCost: 12.5,
  models: [
    {
      id: "a",
      name: 'Modello "A"; prova',
      requests: 10,
      inputTokens: 1000,
      outputTokens: 200,
      cacheTokens: 100,
      costUsd: 10,
    },
    {
      id: "b",
      name: "=formula",
      requests: 20,
      inputTokens: 1500,
      outputTokens: 600,
      cacheTokens: 200,
      costUsd: 2.5,
    },
  ],
};

describe("usageToCsv", () => {
  it("esporta righe piene con separatore ; e decimali con virgola", () => {
    const csv = usageToCsv(snapshot, { example: false });
    expect(csv.startsWith("﻿# Utilizzo e costi")).toBe(true);
    expect(csv).toContain(
      "Modello;Richieste;Token di input;Token di output;Token da cache;Costo stimato (USD)",
    );
    expect(csv).toContain('"Modello ""A""; prova";10;1000;200;100;10');
    expect(csv).toContain("Totale;30;2500;800;300;12,5");
    expect(csv).not.toContain("Dati di esempio");
  });

  it("marca gli esempi e neutralizza le formule", () => {
    const csv = usageToCsv(snapshot, { example: true });
    expect(csv).toContain("# Dati di esempio: valori inventati");
    expect(csv).toContain("'=formula;20;1500;600;200;2,5");
    // Anche con spazi iniziali, che il foglio di calcolo ignora.
    const spaced = usageToCsv(
      {
        ...snapshot,
        models: [{ ...snapshot.models[1]!, name: " =2+2" }],
      },
      { example: false },
    );
    expect(spaced).toContain("' =2+2;20;");
  });

  it("nome file dal periodo scelto", () => {
    expect(usageCsvFileName("7d")).toBe("utilizzo-ultimi-7-giorni.csv");
    expect(usageCsvFileName("90d")).toBe("utilizzo-ultimi-90-giorni.csv");
  });
});
