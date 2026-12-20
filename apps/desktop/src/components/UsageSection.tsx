import { useMemo, useState } from "react";
import type { LucideIcon } from "lucide-react";
import { Activity, Coins, Database, Wallet } from "lucide-react";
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

function formatPercent(value: number): string {
  return `${(value * 100).toLocaleString("it-IT", {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  })}%`;
}

interface UsageKpiProps {
  icon: LucideIcon;
  label: string;
  value: string;
  hint: string;
  note?: string;
  tone: "violet" | "blue" | "mint" | "amber";
}

function UsageKpi({ icon: Icon, label, value, hint, note, tone }: UsageKpiProps) {
  return (
    <article className={`usage-kpi usage-kpi--${tone}`}>
      <div className="usage-kpi__head">
        <span className="usage-kpi__icon">
          <Icon size={16} strokeWidth={1.8} aria-hidden="true" />
        </span>
        <span className="usage-kpi__label">{label}</span>
        {note ? <span className="usage-kpi__note">{note}</span> : null}
      </div>
      <div className="usage-kpi__value">{value}</div>
      <div className="usage-kpi__hint">{hint}</div>
    </article>
  );
}

function TokenChart({ snapshot }: { snapshot: UsageSnapshot }) {
  const max = Math.max(snapshot.maxDaily, 1);
  return (
    <section className="panel usage-chart-card" aria-labelledby="usage-chart-title">
      <header className="panel__head">
        <div>
          <span className="panel__eyebrow">Andamento</span>
          <h2 id="usage-chart-title">Token per periodo</h2>
        </div>
        <span className="panel__meta">{snapshot.bucketLabel}</span>
      </header>

      <div
        className="usage-chart"
        role="img"
        aria-label={`Andamento dei token, ${snapshot.rangeLabel}. Massimo per barra ${formatTokens(
          max,
        )} token. Totale ${formatTokens(snapshot.totalTokens)} token.`}
      >
        <div className="usage-chart__plot">
          <div className="usage-chart__bars" aria-hidden="true">
            {snapshot.daily.map((day, dayIndex) => (
              <div className="usage-bar-column" key={`${day.label}-${dayIndex}`}>
                <div
                  className="usage-bar"
                  title={`${day.label}: ${formatTokens(day.total)} token`}
                  style={{ height: `${Math.max((day.total / max) * 100, 2)}%` }}
                >
                  {snapshot.models.map((model, modelIndex) => {
                    const value = day.values[modelIndex] ?? 0;
                    const share = day.total > 0 ? value / day.total : 0;
                    return (
                      <span
                        key={model.id}
                        className="usage-bar__segment"
                        style={{
                          height: `${share * 100}%`,
                          backgroundColor: model.color,
                        }}
                      />
                    );
                  })}
                </div>
              </div>
            ))}
          </div>
        </div>
        <div className="usage-chart__labels" aria-hidden="true">
          {snapshot.daily.map((day, index) => (
            <span key={`${day.label}-${index}`}>
              {index % snapshot.labelEvery === 0 ||
              index === snapshot.daily.length - 1
                ? day.label
                : ""}
            </span>
          ))}
        </div>
      </div>

      <footer className="usage-chart__foot">
        <span className="usage-chart__peak">
          <span className="status-dot status-dot--mint" aria-hidden="true" />
          Picco per barra {formatTokens(snapshot.maxDaily)}
        </span>
        <span>{snapshot.periodLabel}</span>
      </footer>
    </section>
  );
}

function ModelMix({ snapshot }: { snapshot: UsageSnapshot }) {
  const radius = 42;
  const circumference = 2 * Math.PI * radius;
  let offset = 0;

  return (
    <section className="panel usage-mix-card" aria-labelledby="usage-mix-title">
      <header className="panel__head">
        <div>
          <span className="panel__eyebrow">Composizione</span>
          <h2 id="usage-mix-title">Mix per modello</h2>
        </div>
        <span className="panel__meta">Quota sul totale token</span>
      </header>

      <div className="usage-mix">
        <div
          className="usage-donut"
          role="img"
          aria-label={`Ripartizione dei token per modello: ${snapshot.models
            .map((model) => `${model.name} ${formatPercent(model.share)}`)
            .join(", ")}.`}
        >
          <svg viewBox="0 0 120 120" aria-hidden="true">
            <circle
              cx="60"
              cy="60"
              r={radius}
              fill="none"
              stroke="rgba(148, 163, 184, 0.12)"
              strokeWidth="13"
            />
            {snapshot.models.map((model) => {
              const length = model.share * circumference;
              const gap = snapshot.models.length > 1 ? 1.6 : 0;
              const dash = Math.max(length - gap, 0);
              const circle = (
                <circle
                  key={model.id}
                  cx="60"
                  cy="60"
                  r={radius}
                  fill="none"
                  stroke={model.color}
                  strokeWidth="13"
                  strokeDasharray={`${dash} ${Math.max(circumference - dash, 0)}`}
                  strokeDashoffset={-offset}
                  transform="rotate(-90 60 60)"
                />
              );
              offset += length;
              return circle;
            })}
          </svg>
          <div className="usage-donut__center">
            <strong>{formatTokens(snapshot.totalTokens)}</strong>
            <span>token</span>
          </div>
        </div>

        <ul className="usage-legend">
          {snapshot.models.map((model) => (
            <li key={model.id}>
              <span
                className="usage-legend__dot"
                style={{ backgroundColor: model.color }}
                aria-hidden="true"
              />
              <span className="usage-legend__copy">
                <span className="usage-legend__name">{model.name}</span>
                <span className="usage-legend__tokens">
                  {formatTokens(model.totalTokens)} token
                </span>
              </span>
              <strong>{formatPercent(model.share)}</strong>
            </li>
          ))}
        </ul>
      </div>

      <footer className="usage-mix__foot">
        <span>Cache</span>
        <strong>{formatTokens(snapshot.totalCache)}</strong>
        <span>{formatPercent(snapshot.cacheShare)} dell’input</span>
      </footer>
    </section>
  );
}

function ModelTable({ snapshot }: { snapshot: UsageSnapshot }) {
  return (
    <section className="panel usage-table-card" aria-labelledby="usage-table-title">
      <header className="panel__head">
        <div>
          <span className="panel__eyebrow">Dettaglio</span>
          <h2 id="usage-table-title">Token per modello</h2>
        </div>
        <span className="panel__meta">
          {snapshot.models.length} modelli · {snapshot.periodLabel}
        </span>
      </header>

      <div className="usage-table-wrap">
        <table className="usage-table">
          <caption className="sr-only">
            Utilizzo dei token, richieste, cache e costo stimato per modello,{" "}
            {snapshot.periodLabel}. Dati dimostrativi.
          </caption>
          <thead>
            <tr>
              <th scope="col">Modello</th>
              <th scope="col">Provider</th>
              <th scope="col" className="usage-table__num">
                Richieste
              </th>
              <th scope="col" className="usage-table__num">
                Input
              </th>
              <th scope="col" className="usage-table__num">
                Output
              </th>
              <th scope="col" className="usage-table__num">
                Cache
              </th>
              <th scope="col" className="usage-table__num">
                Costo
              </th>
              <th scope="col">Quota</th>
            </tr>
          </thead>
          <tbody>
            {snapshot.models.map((model) => (
              <tr key={model.id}>
                <th scope="row" className="usage-table__model">
                  <span
                    className="usage-table__dot"
                    style={{ backgroundColor: model.color }}
                    aria-hidden="true"
                  />
                  {model.name}
                </th>
                <td className="usage-table__provider">{model.provider}</td>
                <td className="usage-table__num">{number.format(model.requests)}</td>
                <td className="usage-table__num">{formatTokens(model.inputTokens)}</td>
                <td className="usage-table__num">{formatTokens(model.outputTokens)}</td>
                <td className="usage-table__num">{formatTokens(model.cacheTokens)}</td>
                <td className="usage-table__num usage-table__cost">
                  {formatCost(model.costUsd)}
                </td>
                <td className="usage-table__share-cell">
                  <span className="usage-table__share">
                    <span
                      className="usage-table__share-fill"
                      style={{
                        width: `${model.share * 100}%`,
                        backgroundColor: model.color,
                      }}
                    />
                  </span>
                  <span className="usage-table__percent">{formatPercent(model.share)}</span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <footer className="usage-table__foot">
        <span>I dati mostrati sono dimostrativi e non provengono da chiamate reali.</span>
        <span>Costo stimato dal backend; nessun prezzo è calcolato nel client.</span>
      </footer>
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
          <span className="usage-head__eyebrow">
            Impostazioni <span aria-hidden="true">/</span> Usage
          </span>
          <h2 id="usage-title">Utilizzo e costi</h2>
          <p>
            Token, richieste e costo stimato per modello. La sezione raccoglie il consumo
            dell’intero workspace.
          </p>
        </div>
        <div className="usage-head__controls">
          <span className="soft-badge">dati demo</span>
          <div className="usage-range" role="group" aria-label="Periodo di utilizzo">
            {usageRanges.map((option) => (
              <button
                key={option.id}
                type="button"
                className={`usage-range__button${
                  option.id === range ? " is-active" : ""
                }`}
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
      </header>

      <div className="usage-context">
        <span className="usage-context__period" aria-live="polite">
          {currentRange?.label} · {snapshot.periodLabel}
        </span>
        <span className="usage-context__demo">
          <span className="status-dot status-dot--amber" aria-hidden="true" />
          Anteprima locale · nessun dato reale
        </span>
      </div>

      <div className="usage-kpis" aria-label="Indicatori di utilizzo">
        <UsageKpi
          icon={Coins}
          label="Token totali"
          value={formatTokens(snapshot.totalTokens)}
          hint={`Input ${formatTokens(snapshot.totalInput)} · Output ${formatTokens(
            snapshot.totalOutput,
          )}`}
          note={snapshot.trendLabel}
          tone="violet"
        />
        <UsageKpi
          icon={Activity}
          label="Richieste"
          value={number.format(snapshot.totalRequests)}
          hint={`Media ${number.format(Math.round(snapshot.requestsPerDay))} / giorno`}
          tone="blue"
        />
        <UsageKpi
          icon={Database}
          label="Cache"
          value={formatTokens(snapshot.totalCache)}
          hint={`${formatPercent(snapshot.cacheShare)} dell’input · token riutilizzati`}
          tone="mint"
        />
        <UsageKpi
          icon={Wallet}
          label="Costo stimato"
          value={formatCost(snapshot.totalCost)}
          hint="Stima demo · prezzi non reali"
          tone="amber"
        />
      </div>

      <div className="usage-grid">
        <TokenChart snapshot={snapshot} />
        <ModelMix snapshot={snapshot} />
      </div>

      <ModelTable snapshot={snapshot} />
    </section>
  );
}
