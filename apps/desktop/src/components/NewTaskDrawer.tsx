import { useEffect, useRef } from "react";
import type { FormEvent, KeyboardEvent } from "react";
import { X } from "lucide-react";

export type AutonomyLevel = "manual" | "assisted" | "autonomous";

export interface NewTaskDraft {
  goal: string;
  autonomy: AutonomyLevel;
  autoPrompt: boolean;
  loopRounds: number;
  planReview: boolean;
}

interface NewTaskDrawerProps {
  open: boolean;
  goal: string;
  autonomy: AutonomyLevel;
  autoPrompt: boolean;
  loopRounds: number;
  planReview: boolean;
  feedback?: string | null;
  onGoalChange: (goal: string) => void;
  onAutonomyChange: (autonomy: AutonomyLevel) => void;
  onAutoPromptChange: (enabled: boolean) => void;
  onLoopRoundsChange: (rounds: number) => void;
  onPlanReviewChange: (enabled: boolean) => void;
  onClose: () => void;
  onSubmit: (draft: NewTaskDraft) => void;
}

const autonomyOptions: Array<{
  id: AutonomyLevel;
  label: string;
  description: string;
}> = [
  {
    id: "manual",
    label: "Manuale",
    description: "Chiede conferma prima di ogni modifica.",
  },
  {
    id: "assisted",
    label: "Assistita",
    description: "Fa le azioni consentite; chiede conferma per quelle rischiose.",
  },
  {
    id: "autonomous",
    label: "Autonoma",
    description: "Procede entro i limiti, senza chiedere ogni volta.",
  },
];

const focusableSelector =
  'a[href], button:not([disabled]), textarea:not([disabled]), input:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])';

export function NewTaskDrawer({
  open,
  goal,
  autonomy,
  autoPrompt,
  loopRounds,
  planReview,
  feedback,
  onGoalChange,
  onAutonomyChange,
  onAutoPromptChange,
  onLoopRoundsChange,
  onPlanReviewChange,
  onClose,
  onSubmit,
}: NewTaskDrawerProps) {
  const drawerRef = useRef<HTMLElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    if (!open) return;
    const opener = document.activeElement as HTMLElement | null;
    textareaRef.current?.focus();
    return () => {
      if (opener?.isConnected) opener.focus();
    };
  }, [open]);

  if (!open) return null;

  const selectedAutonomy =
    autonomyOptions.find((option) => option.id === autonomy) ?? autonomyOptions[1];

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!goal.trim()) return;
    onSubmit({ goal: goal.trim(), autonomy, autoPrompt, loopRounds, planReview });
  }

  function handleAutonomyKeyDown(
    event: KeyboardEvent<HTMLButtonElement>,
    index: number,
  ) {
    const forward = event.key === "ArrowDown" || event.key === "ArrowRight";
    const backward = event.key === "ArrowUp" || event.key === "ArrowLeft";
    if (!forward && !backward) return;
    event.preventDefault();
    const direction = forward ? 1 : -1;
    const next =
      autonomyOptions[
        (index + direction + autonomyOptions.length) % autonomyOptions.length
      ];
    if (!next) return;
    onAutonomyChange(next.id);
    window.requestAnimationFrame(() => {
      document.getElementById(`autonomy-${next.id}`)?.focus();
    });
  }

  function handleDialogKeyDown(event: KeyboardEvent<HTMLElement>) {
    if (event.key !== "Tab") return;
    const root = drawerRef.current;
    if (!root) return;
    const focusable = [...root.querySelectorAll<HTMLElement>(focusableSelector)].filter(
      (element) => element.getClientRects().length > 0,
    );
    if (focusable.length === 0) return;
    const first = focusable[0];
    const last = focusable[focusable.length - 1];
    if (!first || !last) return;
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  }

  return (
    <div
      className="overlay overlay--drawer"
      role="presentation"
      onMouseDown={(event) => {
        event.preventDefault();
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <aside
        ref={drawerRef}
        className="drawer"
        role="dialog"
        aria-modal="true"
        aria-labelledby="new-task-title"
        onKeyDown={handleDialogKeyDown}
      >
        <header className="drawer__head">
          <h2 id="new-task-title">Nuova attività</h2>
          <button
            type="button"
            className="icon-button"
            onClick={onClose}
            aria-label="Chiudi Nuova attività"
          >
            <X size={18} strokeWidth={1.8} aria-hidden="true" />
          </button>
        </header>

        <form className="drawer__form" onSubmit={handleSubmit}>
          <div className="field">
            <label className="field__label" htmlFor="new-task-goal">
              Obiettivo
            </label>
            <textarea
              ref={textareaRef}
              id="new-task-goal"
              value={goal}
              onChange={(event) => onGoalChange(event.target.value)}
              placeholder="Cosa vuoi ottenere? Una frase basta."
              rows={4}
              maxLength={4000}
              aria-describedby="new-task-counter new-task-preview-note"
            />
            <span className="field__hint" id="new-task-counter">
              {goal.length}/4000
            </span>
          </div>

          <fieldset className="field field--fieldset">
            <legend className="field__label">Livello di autonomia</legend>
            <div
              className="autonomy-segments"
              role="radiogroup"
              aria-label="Livello di autonomia"
              aria-describedby="autonomy-description"
            >
              {autonomyOptions.map((option, index) => {
                const selected = autonomy === option.id;
                return (
                  <button
                    key={option.id}
                    id={`autonomy-${option.id}`}
                    type="button"
                    role="radio"
                    aria-checked={selected}
                    tabIndex={selected ? 0 : -1}
                    className={`autonomy-segment${selected ? " is-selected" : ""}`}
                    onClick={() => onAutonomyChange(option.id)}
                    onKeyDown={(event) => handleAutonomyKeyDown(event, index)}
                  >
                    {option.label}
                  </button>
                );
              })}
            </div>
            <p className="autonomy-description" id="autonomy-description">
              {selectedAutonomy?.description}
            </p>
          </fieldset>

          <details className="drawer__advanced">
            <summary className="drawer__advanced-summary">Opzioni avanzate</summary>
            <div className="drawer__advanced-body">
              <div className="option-row">
                <div className="option-row__copy">
                  <span className="option-row__label" id="new-task-auto-plan-label">
                    Pianificazione automatica
                  </span>
                  <span className="option-row__description">
                    Piano, un prompt per ogni compito e un controllo; se serve si
                    riparte dal piano.
                  </span>
                </div>
                <button
                  type="button"
                  role="switch"
                  aria-checked={autoPrompt}
                  aria-labelledby="new-task-auto-plan-label"
                  className="switch"
                  onClick={() => onAutoPromptChange(!autoPrompt)}
                >
                  <span className="switch__thumb" />
                </button>
              </div>

              <div className="option-row option-row--select">
                <label htmlFor="new-task-loop-rounds">Passaggi massimi</label>
                <select
                  id="new-task-loop-rounds"
                  value={loopRounds}
                  disabled={!autoPrompt}
                  onChange={(event) => onLoopRoundsChange(Number(event.target.value))}
                >
                  <option value={1}>1 · esegui e verifica</option>
                  <option value={2}>2 · rivedi il piano una volta</option>
                  <option value={3}>3 · rivedi il piano due volte</option>
                </select>
              </div>

              <div className={`option-row${!autoPrompt ? " is-disabled" : ""}`}>
                <div className="option-row__copy">
                  <span className="option-row__label" id="new-task-plan-review-label">
                    Revisione del piano
                  </span>
                  <span className="option-row__description">
                    Si ferma dopo il piano e aspetta il tuo ok prima di iniziare.
                  </span>
                </div>
                <button
                  type="button"
                  role="switch"
                  aria-checked={planReview}
                  aria-labelledby="new-task-plan-review-label"
                  className="switch"
                  disabled={!autoPrompt}
                  onClick={() => onPlanReviewChange(!planReview)}
                >
                  <span className="switch__thumb" />
                </button>
              </div>
            </div>
          </details>

          <p className="drawer__note" role="note" id="new-task-preview-note">
            Anteprima: l’invio non è collegato al server.
          </p>

          {feedback ? (
            <p className="form-feedback" role="status">
              {feedback}
            </p>
          ) : null}

          <div className="drawer__actions">
            <button type="button" className="button button--ghost" onClick={onClose}>
              Annulla
            </button>
            <button
              type="submit"
              className="button button--primary"
              disabled={!goal.trim()}
              title={goal.trim() ? undefined : "Scrivi prima un obiettivo"}
              aria-describedby={
                goal.trim()
                  ? "new-task-preview-note"
                  : "new-task-preview-note new-task-submit-hint"
              }
            >
              Avvia attività
            </button>
            {!goal.trim() ? (
              <span id="new-task-submit-hint" className="sr-only">
                Scrivi prima un obiettivo
              </span>
            ) : null}
          </div>
        </form>
      </aside>
    </div>
  );
}
