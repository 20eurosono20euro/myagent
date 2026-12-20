import type { LucideIcon } from "lucide-react";
import { Bot, ListTodo, Sparkles, Wallet } from "lucide-react";
import type { MetricPreview } from "../preview/dashboard";

const icons: Record<MetricPreview["id"], LucideIcon> = {
  runs: ListTodo,
  agents: Bot,
  tokens: Sparkles,
  cost: Wallet,
};

function RunBars() {
  const bars = [10, 17, 13, 22, 19, 28, 24];
  return (
    <svg className="spark" viewBox="0 0 64 36" role="img" aria-label="Attività nelle ultime ore">
      {bars.map((height, index) => (
        <rect
          key={index}
          x={2 + index * 9}
          y={34 - height}
          width="5"
          height={height}
          rx="2.5"
          fill={index === bars.length - 1 ? "var(--violet-300)" : "var(--violet-600)"}
          opacity={index === bars.length - 1 ? 1 : 0.35 + index * 0.07}
        />
      ))}
    </svg>
  );
}

function AgentDots() {
  return (
    <div
      className="agent-dots"
      role="img"
      aria-label="4 agenti operativi su 5"
    >
      {[0, 1, 2, 3, 4].map((index) => (
        <span key={index} className={`agent-dots__dot${index < 4 ? " is-on" : ""}`} />
      ))}
    </div>
  );
}

function TokenSpark() {
  return (
    <svg className="spark" viewBox="0 0 64 36" role="img" aria-label="Andamento dei token">
      <defs>
        <linearGradient id="spark-fill" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#60a5fa" stopOpacity="0.35" />
          <stop offset="1" stopColor="#60a5fa" stopOpacity="0" />
        </linearGradient>
      </defs>
      <path
        d="M2 29 C9 27 12 24 18 25 C24 26 27 17 33 19 C39 21 41 11 47 12 C52 13 56 6 62 4 L62 35 L2 35 Z"
        fill="url(#spark-fill)"
      />
      <path
        d="M2 29 C9 27 12 24 18 25 C24 26 27 17 33 19 C39 21 41 11 47 12 C52 13 56 6 62 4"
        fill="none"
        stroke="#93c5fd"
        strokeWidth="1.8"
        strokeLinecap="round"
      />
      <circle cx="62" cy="4" r="2.2" fill="#dbeafe" />
    </svg>
  );
}

function BudgetRing() {
  const circumference = 2 * Math.PI * 14;
  const used = circumference * 0.086;
  return (
    <svg className="budget-ring" viewBox="0 0 40 40" role="img" aria-label="8,6 percento del budget">
      <circle cx="20" cy="20" r="14" fill="none" stroke="rgba(148, 163, 184, 0.16)" strokeWidth="4" />
      <circle
        cx="20"
        cy="20"
        r="14"
        fill="none"
        stroke="#f5c77e"
        strokeWidth="4"
        strokeLinecap="round"
        strokeDasharray={`${used} ${circumference}`}
        transform="rotate(-90 20 20)"
      />
      <text x="20" y="23.5" textAnchor="middle" className="budget-ring__label">
        8,6%
      </text>
    </svg>
  );
}

function MetricChart({ id }: { id: MetricPreview["id"] }) {
  if (id === "runs") return <RunBars />;
  if (id === "agents") return <AgentDots />;
  if (id === "tokens") return <TokenSpark />;
  return <BudgetRing />;
}

export function MetricsRow({ metrics }: { metrics: MetricPreview[] }) {
  return (
    <section className="metrics" aria-label="Indicatori della giornata">
      {metrics.map((metric) => {
        const Icon = icons[metric.id] ?? Sparkles;
        return (
          <article className={`metric-card metric-card--${metric.tone}`} key={metric.id}>
            <div className="metric-card__top">
              <span className="metric-card__icon">
                <Icon size={16} strokeWidth={1.8} aria-hidden="true" />
              </span>
              <span className="metric-card__label">{metric.label}</span>
              <span className="metric-card__trend">{metric.trend}</span>
            </div>
            <div className="metric-card__bottom">
              <div>
                <div className="metric-card__value">{metric.value}</div>
                <div className="metric-card__hint">{metric.hint}</div>
              </div>
              <div className="metric-card__chart">
                <MetricChart id={metric.id} />
              </div>
            </div>
          </article>
        );
      })}
    </section>
  );
}
