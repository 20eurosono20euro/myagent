import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { handleRadioGroupKeyDown } from "./radioGroup";
import {
  buildUsageSnapshot,
  usageRanges,
  type UsageRange,
  type UsageSnapshot,
} from "../preview/usage";
import { useDataSource } from "../state/DataSourceProvider";
import { usageCsvFileName, usageToCsv } from "../state/exportUsage";
import {
  costSharePercent,
  formatCostShare,
  totalModelCost,
  usageInsights,
} from "../state/usageInsights";
import {
  nextUsageSort,
  sortUsageModels,
  type UsageSort,
  type UsageSortKey,
} from "../state/usageSort";
import { PreparedViewState, ViewState, type ViewStatus } from "./ViewState";

// Raggruppamento migliaia sempre: 4.820 in tabella come 18.420 nella
// sintesi (Intl it-IT di default raggruppa solo da 10.000).
export function formatGrouped(value: number): string {
  const sign = value < 0 ? "-" : "";
  const digits = String(Math.abs(Math.trunc(value)));
  return sign + digits.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
}
const currency = new Intl.NumberFormat("it-IT", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

export function formatTokens(value: number): string {
  // Soglie abbassate dell'arrotondamento: 999_500 diventa «1,0M», non «1000k».
  if (value >= 999_950_000) {
    return `${(value / 1_000_000_000).toLocaleString("it-IT", {
      maximumFractionDigits: 2,
    })}B`;
  }
  if (value >= 999_500) {
    return `${(value / 1_000_000).toLocaleString("it-IT", {
      minimumFractionDigits: 1,
      maximumFractionDigits: 1,
    })}M`;
  }
  if (value >= 1_000) {
    return `${(value / 1_000).toLocaleString("it-IT", {
      maximumFractionDigits: 0,
    })}k`;
  }
  return formatGrouped(value);
}

function formatCost(value: number): string {
  return `${currency.format(value)} $`;
}

// Il costo medio per richiesta è di frazioni di centesimo: con due
// decimali sarebbe sempre «0,00 $», un dato falso. Fino a quattro.
const averageCurrency = new Intl.NumberFormat("it-IT", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 4,
});

function formatAverageCost(value: number): string {
  return `${averageCurrency.format(value)} $`;
}

const usageColumns: { key: UsageSortKey; label: string; className?: string }[] = [
  { key: "name", label: "Modello" },
  { key: "requests", label: "Richieste", className: "usage-table__num usage-table__col--requests" },
  { key: "inputTokens", label: "Input", className: "usage-table__num" },
  { key: "outputTokens", label: "Output", className: "usage-table__num" },
  { key: "cacheTokens", label: "Cache", className: "usage-table__num usage-table__col--cache" },
  { key: "costUsd", label: "Costo", className: "usage-table__num" },
];

function ModelTable({
  snapshot,
  sort,
  onSort,
}: {
  snapshot: UsageSnapshot;
  sort: UsageSort | null;
  onSort: (key: UsageSortKey) => void;
}) {
  // Fermata da tastiera solo quando la tabella scorre davvero: a
  // larghezza piena sarebbe un tab stop senza funzione.
  const wrapRef = useRef<HTMLDivElement>(null);
  // Default attivo: l'effetto layout corregge prima del paint.
  const [scrollable, setScrollable] = useState(true);
  useLayoutEffect(() => {
    const wrap = wrapRef.current;
    if (!wrap) return;
    const update = () => setScrollable(wrap.scrollWidth > wrap.clientWidth + 1);
    update();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(update);
    observer.observe(wrap);
    // Anche la tabella: la scala testo la allarga (min-width scalata)
    // senza cambiare la larghezza del contenitore.
    if (wrap.firstElementChild) observer.observe(wrap.firstElementChild);
    return () => observer.disconnect();
  }, [snapshot]);
  const modelsTotal = totalModelCost(snapshot.models);
  return (
    <div
      className="usage-table-wrap"
      ref={wrapRef}
      tabIndex={scrollable ? 0 : -1}
      role="region"
      aria-label="Tabella utilizzo per modello"
    >
      <table className="usage-table">
        <caption className="sr-only">
          Utilizzo per modello, {snapshot.periodLabel}: richieste, token di input, output e
          cache, costo stimato. Seleziona un'intestazione di colonna per ordinare le righe.
        </caption>
        <thead>
          <tr>
            {usageColumns.map((column) => {
              const active = sort?.key === column.key;
              return (
                <th
                  key={column.key}
                  scope="col"
                  className={column.className}
                  aria-sort={active ? sort.direction : undefined}
                >
                  <button
                    type="button"
                    className="usage-table__sort"
                    aria-label={
                      active
                        ? `Ordina per ${column.label}, ordine ${
                            sort.direction === "ascending" ? "crescente" : "decrescente"
                          } attivo`
                        : `Ordina per ${column.label}`
                    }
                    onClick={() => onSort(column.key)}
                  >
                    <span>{column.label}</span>
                    <span
                      className={`usage-table__sort-arrow${active ? " usage-table__sort-arrow--active" : ""}`}
                      aria-hidden="true"
                    >
                      {active && sort.direction === "ascending" ? "↑" : "↓"}
                    </span>
                  </button>
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {snapshot.models.map((model) => {
            const share = costSharePercent(model, modelsTotal);
            return (
            <tr key={model.id}>
              <th scope="row" className="usage-table__model">
                <span className="usage-table__model-name">{model.name}</span>
                {/* Quota di costo (pattern costi a vista): la barra è
                    decorativa, il dato è nel testo accanto. */}
                <span className="usage-table__share">
                  <span className="usage-table__share-bar" aria-hidden="true">
                    <span
                      className="usage-table__share-fill"
                      style={{ width: `${share}%` }}
                    />
                  </span>
                  <span className="usage-table__share-label">
                    {formatCostShare(share)} del costo
                  </span>
                </span>
              </th>
              <td className="usage-table__num usage-table__col--requests">
                {formatGrouped(model.requests)}
              </td>
              <td className="usage-table__num">{formatTokens(model.inputTokens)}</td>
              <td className="usage-table__num">{formatTokens(model.outputTokens)}</td>
              <td className="usage-table__num usage-table__col--cache">
                {formatTokens(model.cacheTokens)}
              </td>
              <td className="usage-table__num usage-table__cost">
                {formatCost(model.costUsd)}
              </td>
            </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export interface UsageSectionProps {
  status?: ViewStatus;
  onRetry?: () => void;
}

export function UsageSection({ status = "ready", onRetry }: UsageSectionProps = {}) {
  const { exampleMode, openExamples, source } = useDataSource();
  const [range, setRange] = useState<UsageRange>("30d");
  const [sort, setSort] = useState<UsageSort | null>(null);
  const snapshot = useMemo(() => {
    const base = buildUsageSnapshot(range);
    // Tabella e CSV condividono lo stesso ordine mostrato.
    return { ...base, models: sortUsageModels(base.models, sort) };
  }, [range, sort]);
  const showData = status === "ready" && exampleMode;
  const [exportFeedback, setExportFeedback] = useState("");
  const [exportFeedbackNonce, setExportFeedbackNonce] = useState(0);
  const feedbackTimer = useRef<number | undefined>(undefined);
  useEffect(() => () => window.clearTimeout(feedbackTimer.current), []);

  // Esportazione locale (pattern costi/export): scarica in CSV solo le
  // righe mostrate per il periodo scelto; esempi marcati nel file.
  function exportCsv() {
    const url = URL.createObjectURL(
      new Blob([usageToCsv(snapshot, { example: exampleMode })], {
        type: "text/csv;charset=utf-8",
      }),
    );
    const link = document.createElement("a");
    link.href = url;
    link.download = usageCsvFileName(range);
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    setExportFeedback("File CSV scaricato.");
    setExportFeedbackNonce((nonce) => nonce + 1);
    window.clearTimeout(feedbackTimer.current);
    feedbackTimer.current = window.setTimeout(() => setExportFeedback(""), 2500);
  }

  return (
    <section className="usage" aria-labelledby="usage-title">
      <header className="usage-head">
        <div className="usage-head__copy">
          <h2 id="usage-title">Utilizzo e costi</h2>
          {exampleMode ? (
            <p className="print-meta">
              Dati di esempio: valori inventati, nessun consumo reale.
            </p>
          ) : null}
          {showData ? (
            <>
              <p className="usage-context__period" aria-live="polite">
                <span className="usage-cost">{formatCost(snapshot.totalCost)}</span>{" "}
                <span className="usage-cost__label">costo stimato</span>
                <span aria-hidden="true"> · </span>
                {snapshot.rangeLabel}
              </p>
              <p className="usage-context__dates">
                {snapshot.periodLabel} · {formatTokens(snapshot.totalTokens)} token ·{" "}
                {formatGrouped(snapshot.totalRequests)} richieste ·{" "}
                {formatTokens(snapshot.totalCache)} da cache
              </p>
              {(() => {
                const insights = usageInsights(snapshot.models);
                if (!insights.topModel && insights.averageCostPerRequest === null) {
                  return null;
                }
                return (
                  <p className="usage-context__insights">
                    {insights.topModel ? (
                      <>
                        Modello più costoso: {insights.topModel.name} (
                        {formatCostShare(insights.topModel.sharePercent)} del costo)
                      </>
                    ) : null}
                    {insights.topModel && insights.averageCostPerRequest !== null
                      ? " · "
                      : null}
                    {insights.averageCostPerRequest !== null
                      ? `Costo medio per richiesta: ${formatAverageCost(insights.averageCostPerRequest)}`
                      : null}
                  </p>
                );
              })()}
            </>
          ) : null}
        </div>
        {showData ? (
          <div className="usage-head__controls">
            <div className="usage-range" role="radiogroup" aria-label="Periodo di utilizzo" onKeyDown={handleRadioGroupKeyDown}>
              {usageRanges.map((option) => (
                <button
                  key={option.id}
                  type="button"
                  className="usage-range__button"
                  role="radio" aria-checked={option.id === range} tabIndex={option.id === range ? 0 : -1}
                  aria-label={option.label}
                  title={option.label}
                  onClick={() => setRange(option.id)}
                >
                  {option.shortLabel}
                </button>
              ))}
            </div>
            <button
              type="button"
              className="button button--ghost usage-export"
              aria-label={`Esporta utilizzo in CSV, ${snapshot.rangeLabel.toLowerCase()}`}
              onClick={exportCsv}
            >
              Esporta CSV
            </button>
            <span className="usage-export__feedback" role="status">
              <span key={exportFeedbackNonce}>{exportFeedback}</span>
            </span>
          </div>
        ) : null}
      </header>

      {status !== "ready" ? (
        <PreparedViewState status={status} onRetry={onRetry} />
      ) : exampleMode ? (
        <ModelTable
          snapshot={snapshot}
          sort={sort}
          onSort={(key) => setSort((current) => nextUsageSort(current, key))}
        />
      ) : (
        <ViewState
          kind="empty"
          title="Nessun consumo da mostrare"
          cause={
            source === "live"
              ? "Il server è collegato, ma questa schermata non legge ancora i dati di utilizzo dal server."
              : "mYagent non è ancora collegato a un server: non ci sono dati di utilizzo né costi da calcolare."
          }
          action={
            <button
              type="button"
              className="button button--ghost"
              onClick={() => openExamples()}
            >
              Apri gli esempi
            </button>
          }
        />
      )}
    </section>
  );
}
