import { useMemo, useState } from "react";
import {
  buildUsageSnapshot,
  usageRanges,
  type UsageRange,
  type UsageSnapshot,
} from "../preview/usage";
import { useDataSource } from "../state/DataSourceProvider";
import { PreparedViewState, ViewState, type ViewStatus } from "./ViewState";

const number = new Intl.NumberFormat("it-IT");
const currency = new Intl.NumberFormat("it-IT", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

function formatTokens(value: number): string {
  if (value >= 1_000_000_000) {
    return `${(value / 1_000_000_000).toLocaleString("it-IT", {
      maximumFractionDigits: 2,
    })}B`;
  }
  if (value >= 1_000_000) {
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
  return number.format(value);
}

function formatCost(value: number): string {
  return `${currency.format(value)} $`;
}

function ModelTable({ snapshot }: { snapshot: UsageSnapshot }) {
  return (
    <div className="usage-table-wrap">
      <table className="usage-table">
        <caption className="sr-only">
          Utilizzo per modello, {snapshot.periodLabel}: richieste, token di input, output e
          cache, costo stimato.
        </caption>
        <thead>
          <tr>
            <th scope="col">Modello</th>
            <th scope="col" className="usage-table__num usage-table__col--requests">
              Richieste
            </th>
            <th scope="col" className="usage-table__num">
              Input
            </th>
            <th scope="col" className="usage-table__num">
              Output
            </th>
            <th scope="col" className="usage-table__num usage-table__col--cache">
              Cache
            </th>
            <th scope="col" className="usage-table__num">
              Costo
            </th>
          </tr>
        </thead>
        <tbody>
          {snapshot.models.map((model) => (
            <tr key={model.id}>
              <th scope="row" className="usage-table__model">
                {model.name}
              </th>
              <td className="usage-table__num usage-table__col--requests">
                {number.format(model.requests)}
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
          ))}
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
  const { exampleMode, setExampleMode } = useDataSource();
  const [range, setRange] = useState<UsageRange>("30d");
  const snapshot = useMemo(() => buildUsageSnapshot(range), [range]);
  const showData = status === "ready" && exampleMode;

  return (
    <section className="usage" aria-labelledby="usage-title">
      <header className="usage-head">
        <div className="usage-head__copy">
          <h2 id="usage-title">Utilizzo e costi</h2>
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
                {number.format(snapshot.totalRequests)} richieste ·{" "}
                {formatTokens(snapshot.totalCache)} da cache
              </p>
            </>
          ) : null}
        </div>
        {showData ? (
          <div className="usage-head__controls">
            <div className="usage-range" role="group" aria-label="Periodo di utilizzo">
              {usageRanges.map((option) => (
                <button
                  key={option.id}
                  type="button"
                  className="usage-range__button"
                  aria-pressed={option.id === range}
                  aria-label={option.label}
                  title={option.label}
                  onClick={() => setRange(option.id)}
                >
                  {option.shortLabel}
                </button>
              ))}
            </div>
          </div>
        ) : null}
      </header>

      {status !== "ready" ? (
        <PreparedViewState status={status} onRetry={onRetry} />
      ) : exampleMode ? (
        <ModelTable snapshot={snapshot} />
      ) : (
        <ViewState
          kind="empty"
          title="Nessun consumo da mostrare"
          cause="mYagent non è ancora collegato a un server: non ci sono dati di utilizzo né costi da calcolare."
          action={
            <button
              type="button"
              className="button button--ghost"
              onClick={() => setExampleMode(true)}
            >
              Apri gli esempi
            </button>
          }
        />
      )}
    </section>
  );
}
