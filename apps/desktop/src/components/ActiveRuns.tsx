import type { CSSProperties } from "react";
import type { RunPreview } from "../preview/dashboard";
import { tintStyle } from "../lib/style";

interface ActiveRunsProps {
  runs: RunPreview[];
}

function progressStyle(progress: number): CSSProperties {
  return { "--progress": `${progress}%` } as CSSProperties;
}

export function ActiveRuns({ runs }: ActiveRunsProps) {
  const activeCount = runs.length;

  return (
    <section className="panel runs-panel" aria-labelledby="runs-title">
      <header className="panel__head">
        <div>
          <span className="panel__eyebrow">Attività</span>
          <h2 id="runs-title">In corso</h2>
        </div>
        <span className="panel__meta">
          {activeCount} attività <span aria-hidden="true">·</span> aggiornate ora
        </span>
      </header>

      <ul className="run-list">
        {runs.map((run) => {
          return (
            <li
              key={run.id}
              className={`run-row run-row--${run.tone}`}
            >
              <span className="run-row__orb" aria-hidden="true">
                <span className="run-row__orb-core" />
              </span>

              <span className="run-row__main">
                <span className="run-row__headline">
                  <span className="run-row__title">{run.title}</span>
                  <span className={`status-chip status-chip--${run.tone}`}>{run.status}</span>
                </span>
                <span className="run-row__context">{run.context}</span>
                <span
                  className="progress progress--run"
                  role="progressbar"
                  aria-label={`Avanzamento di ${run.title}`}
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-valuenow={run.progress}
                  style={progressStyle(run.progress)}
                >
                  <span className="progress__fill" />
                </span>
              </span>

              <span className="run-row__aside">
                <span
                  className="avatar-stack"
                  role="img"
                  aria-label={`${run.agents.length} agenti coinvolti`}
                >
                  {run.agents.map((agent, index) => (
                    <span
                      key={`${run.id}-${index}`}
                      className="avatar avatar--xs"
                      style={tintStyle(agent.tint)}
                      aria-hidden="true"
                    >
                      {agent.initial}
                    </span>
                  ))}
                </span>
                <span className="run-row__metrics">
                  <span className="run-row__elapsed">{run.elapsed}</span>
                  <span className="run-row__cost">{run.cost}</span>
                </span>
              </span>

            </li>
          );
        })}
      </ul>
    </section>
  );
}
