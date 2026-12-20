import type { CSSProperties } from "react";
import { Check, Clock3, LoaderCircle } from "lucide-react";
import type { WorkflowStepPreview } from "../preview/dashboard";

interface WorkflowCardProps {
  name: string;
  meta: string;
  progress: number;
  steps: WorkflowStepPreview[];
}

export function WorkflowCard({ name, meta, progress, steps }: WorkflowCardProps) {
  return (
    <section className="panel workflow-panel" aria-labelledby="workflow-title">
      <header className="panel__head">
        <div>
          <span className="panel__eyebrow">Workflow</span>
          <h2 id="workflow-title">Attivo</h2>
        </div>
        <span className="status-chip status-chip--active">
          <span className="status-chip__dot" aria-hidden="true" />
          In esecuzione
        </span>
      </header>

      <div className="workflow-summary">
        <div>
          <strong className="workflow-summary__name">{name}</strong>
          <span className="workflow-summary__meta">{meta}</span>
        </div>
        <span
          className="progress progress--workflow"
          role="progressbar"
          aria-label="Avanzamento del workflow"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={progress}
          style={{ "--progress": `${progress}%` } as CSSProperties}
        >
          <span className="progress__fill" />
        </span>
      </div>

      <ol className="workflow-steps">
        {steps.map((step) => (
          <li className={`workflow-step workflow-step--${step.state}`} key={step.id}>
            <span className="workflow-step__icon" aria-hidden="true">
              {step.state === "done" ? (
                <Check size={12} strokeWidth={2.4} />
              ) : step.state === "active" ? (
                <LoaderCircle className="spin-slow" size={13} strokeWidth={2} />
              ) : (
                <Clock3 size={12} strokeWidth={1.8} />
              )}
            </span>
            <span className="workflow-step__copy">
              <span className="workflow-step__label">{step.label}</span>
              <span className="workflow-step__meta">{step.meta}</span>
            </span>
          </li>
        ))}
      </ol>
    </section>
  );
}
