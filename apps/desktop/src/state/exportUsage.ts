import type { UsageRange, UsageSnapshot } from "../preview/usage";

/**
 * Esportazione CSV locale dell'utilizzo mostrato (pattern costi/export
 * riscritto da zero): solo le righe già caricate nella tabella, nessun
 * dato inventato. Separatore «;» e decimali con virgola, come si aspetta
 * un foglio di calcolo in italiano; valori numerici pieni, mai abbreviati
 * (niente «14,6M»): il file deve restare ricalcolabile.
 */

function csvCell(value: string): string {
  // Anti formula-injection: una cella che inizia con = + - @ o tab/CR
  // verrebbe eseguita come formula dal foglio di calcolo.
  const safe = /^\s*[=+\-@]/.test(value) || /^[\t\r]/.test(value) ? `'${value}` : value;
  return /[";\n\r]/.test(safe) ? `"${safe.replaceAll('"', '""')}"` : safe;
}

function csvNumber(value: number): string {
  return Number.isFinite(value) ? String(value).replace(".", ",") : "";
}

export function usageToCsv(
  snapshot: UsageSnapshot,
  options: { example: boolean },
): string {
  const lines = [
    `# Utilizzo e costi — ${snapshot.rangeLabel} (${snapshot.periodLabel})`,
  ];
  if (options.example) {
    lines.push("# Dati di esempio: valori inventati, nessun consumo reale.");
  }
  lines.push(
    "Modello;Richieste;Token di input;Token di output;Token da cache;Costo stimato (USD)",
  );
  for (const model of snapshot.models) {
    lines.push(
      [
        csvCell(model.name),
        csvNumber(model.requests),
        csvNumber(model.inputTokens),
        csvNumber(model.outputTokens),
        csvNumber(model.cacheTokens),
        csvNumber(model.costUsd),
      ].join(";"),
    );
  }
  const sum = (pick: (model: UsageSnapshot["models"][number]) => number) =>
    snapshot.models.reduce((total, model) => total + pick(model), 0);
  lines.push(
    [
      "Totale",
      csvNumber(snapshot.totalRequests),
      csvNumber(sum((model) => model.inputTokens)),
      csvNumber(sum((model) => model.outputTokens)),
      csvNumber(snapshot.totalCache),
      csvNumber(snapshot.totalCost),
    ].join(";"),
  );
  // BOM: senza, Excel in italiano legge male gli accenti UTF-8.
  return `﻿${lines.join("\r\n")}\r\n`;
}

const rangeFileNames: Record<UsageRange, string> = {
  "7d": "utilizzo-ultimi-7-giorni.csv",
  "30d": "utilizzo-ultimi-30-giorni.csv",
  "90d": "utilizzo-ultimi-90-giorni.csv",
};

export function usageCsvFileName(range: UsageRange): string {
  return rangeFileNames[range];
}
