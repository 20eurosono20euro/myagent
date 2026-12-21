import type { RunPreview } from "../preview/dashboard";

interface ActiveRunsProps {
  runs: RunPreview[];
  onOpenRun?: (runId: string) => void;
}

export function ActiveRuns({ runs, onOpenRun }: ActiveRunsProps) {
  return (
    <section className="runs-panel" aria-labelledby="runs-title">
      <header className="panel__head runs-panel__head">
        <h2 id="runs-title">In corso</h2>
        <span className="panel__meta runs-panel__meta">{runs.length} attività</span>
      </header>

      {runs.length === 0 ? (
        <p className="runs-empty" role="status">
          Nessuna attività in corso.
        </p>
      ) : (
        <ul className="run-list">
          {runs.map((run) => {
            const row = (
              <>
                <span className="run-row__main">
                  <span className="run-row__title">{run.title}</span>
                  <span className="run-row__context">{run.context}</span>
                </span>
                <span className="run-row__status">{run.status}</span>
              </>
            );

            if (!onOpenRun) {
              return (
                <li key={run.id} className={`run-row run-row--${run.tone}`}>
                  {row}
                </li>
              );
            }

            return (
              <li key={run.id} className="run-list__item">
                <button
                  type="button"
                  className={`run-row run-row--${run.tone}`}
                  onClick={() => onOpenRun(run.id)}
                >
                  {row}
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
