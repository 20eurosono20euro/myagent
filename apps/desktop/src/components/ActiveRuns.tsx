import type { CSSProperties } from "react";
import type { RunPreview } from "../preview/dashboard";

interface ActiveRunsProps {
  runs: RunPreview[];
}

function progressStyle(progress: number): CSSProperties {
  return { "--progress": `${progress}%` } as CSSProperties;
}

export function ActiveRuns({ runs }: ActiveRunsProps) {
  return (
    <section className="panel runs-panel" aria-labelledby="runs-title">
      <header className="panel__head">
        <h2 id="runs-title">In corso</h2>
        <span className="panel__meta">{runs.length} attività</span>
      </header>

      <ul className="run-list">
        {runs.map((run) => (
          <li key={run.id} className={`run-row run-row--${run.tone}`}>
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
              <span className="run-row__elapsed">{run.elapsed}</span>
              <span className="run-row__cost">{run.cost}</span>
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
