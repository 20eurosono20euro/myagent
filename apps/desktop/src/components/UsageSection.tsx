import { useMemo, useState } from "react";
import {
  buildUsageSnapshot,
  usageRanges,
  type UsageRange,
  type UsageSnapshot,
} from "../preview/usage";

const number = new Intl.NumberFormat("it-IT");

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
  return `$${value.toLocaleString("it-IT", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

function TokenChart({ snapshot }: { snapshot: UsageSnapshot }) {
  const max = Math.max(snapshot.maxDaily, 1);
  const count = snapshot.daily.length;

  return (
    <section className="usage-card usage-chart-card" aria-labelledby="usage-chart-title">
      <header className="usage-card__head">
        <h3 id="usage-chart-title">Token per giorno</h3>
        <span className="usage-card__meta">{snapshot.bucketNote}</span>
      </header>

      <div
        className="usage-chart"
        role="img"
        aria-label={`Andamento dei token, ${snapshot.rangeLabel}. ${snapshot.bucketNote}. Massimo per barra ${formatTokens(
          max,
        )} token. Totale ${formatTokens(snapshot.totalTokens)} token.`}
      >
        <div className="usage-chart__plot">
          <span className="usage-chart__axis" aria-hidden="true">
            {formatTokens(max)}
          </span>
          <div className="usage-chart__bars" aria-hidden="true">
            {snapshot.daily.map((day, dayIndex) => (
              <div className="usage-bar-column" key={`${day.label}-${dayIndex}`}>
                <div
                  className="usage-bar"
                  title={`${day.label}: ${formatTokens(day.total)} token`}
                  style={{ height: `${Math.max((day.total / max) * 100, 2)}%` }}
                />
              </div>
            ))}
          </div>
        </div>
        <div className="usage-chart__labels" aria-hidden="true">
          {snapshot.daily.map((day, index) => {
            const isLast = index === count - 1;
            if (index % snapshot.labelEvery !== 0 && !isLast) return null;
            const major = index % (snapshot.labelEvery * 2) === 0 || isLast;
            const left = count > 1 ? (index / (count - 1)) * 100 : 0;
            return (
              <span
                key={`${day.label}-${index}`}
                className={`usage-chart__label${
                  major ? "" : " usage-chart__label--minor"
                }`}
                style={{ left: `${left}%` }}
              >
                {day.label}
              </span>
            );
          })}
        </div>
      </div>
    </section>
  );
}

function ModelTable({ snapshot }: { snapshot: UsageSnapshot }) {
  return (
    <section className="usage-card usage-table-card" aria-labelledby="usage-table-title">
      <header className="usage-card__head">
        <h3 id="usage-table-title">Token per modello</h3>
        <span className="usage-card__meta">{snapshot.models.length} modelli</span>
      </header>

      <div className="usage-table-wrap">
        <table className="usage-table">
          <caption className="sr-only">
            Utilizzo dei token, richieste, cache e costo stimato per modello,{" "}
            {snapshot.periodLabel}.
          </caption>
          <thead>
            <tr>
              <th scope="col">Modello</th>
              <th scope="col" className="usage-table__provider usage-table__col--provider">
                Provider
              </th>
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
                <td className="usage-table__provider usage-table__col--provider">
                  {model.provider}
                </td>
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
    </section>
  );
}

export function UsageSection() {
  const [range, setRange] = useState<UsageRange>("30d");
  const snapshot = useMemo(() => buildUsageSnapshot(range), [range]);
  const currentRange = usageRanges.find((option) => option.id === range);

  return (
    <section className="usage" aria-labelledby="usage-title">
      <header className="usage-head">
        <div className="usage-head__copy">
          <h2 id="usage-title">Utilizzo e costi</h2>
          <p>Token, richieste e costo stimato per modello.</p>
        </div>
        <div className="usage-head__controls">
          <div className="usage-range" role="group" aria-label="Periodo di utilizzo">
            {usageRanges.map((option) => (
              <button
                key={option.id}
                type="button"
                className={`usage-range__button${
                  option.id === range ? " is-active" : ""
                }`}
                aria-pressed={option.id === range}
                title={option.label}
                onClick={() => setRange(option.id)}
              >
                {option.label}
              </button>
            ))}
          </div>
        </div>
      </header>

      <div className="usage-context">
        <span className="usage-context__period" aria-live="polite">
          {currentRange?.label} · {snapshot.periodLabel}
        </span>
        <span className="usage-context__note">
          Dati di esempio · nessun backend collegato.
        </span>
      </div>

      <dl className="usage-summary" aria-label="Riepilogo di utilizzo">
        <div className="usage-summary__item">
          <dt>Token totali</dt>
          <dd>{formatTokens(snapshot.totalTokens)}</dd>
        </div>
        <div className="usage-summary__item">
          <dt>Richieste</dt>
          <dd>{number.format(snapshot.totalRequests)}</dd>
        </div>
        <div className="usage-summary__item">
          <dt>Costo stimato</dt>
          <dd>{formatCost(snapshot.totalCost)}</dd>
        </div>
        <div className="usage-summary__item">
          <dt>Cache</dt>
          <dd>{formatTokens(snapshot.totalCache)}</dd>
        </div>
      </dl>

      <TokenChart snapshot={snapshot} />
      <ModelTable snapshot={snapshot} />
    </section>
  );
}
