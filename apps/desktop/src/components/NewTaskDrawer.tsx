import { useEffect, useRef } from "react";
import type { FormEvent, KeyboardEvent } from "react";
import { Cpu, ShieldCheck, Sparkles, UsersRound, X } from "lucide-react";
import { brand } from "../config/brand";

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
    description: "Chiede conferma per ogni azione che modifica lo stato.",
  },
  {
    id: "assisted",
    label: "Assistita",
    description: "Esegue le azioni consentite e chiede conferma per quelle sensibili.",
  },
  {
    id: "autonomous",
    label: "Autonoma",
    description: "Procede entro budget e policy, senza conferme superflue.",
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
          <div>
            <span className="panel__eyebrow">Composer</span>
            <h2 id="new-task-title">Nuova attività</h2>
          </div>
          <button
            type="button"
            className="icon-button"
            onClick={onClose}
            aria-label="Chiudi il composer"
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
              placeholder="Descrivi cosa deve ottenere il team. Puoi essere breve: in modalità Auto Prompting il primo passo è chiarire il piano."
              rows={5}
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
              className="autonomy-options"
              role="radiogroup"
              aria-label="Livello di autonomia"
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
                    className={`autonomy-option${selected ? " is-selected" : ""}`}
                    onClick={() => onAutonomyChange(option.id)}
                    onKeyDown={(event) => handleAutonomyKeyDown(event, index)}
                  >
                    <span className="autonomy-option__top">
                      <strong>{option.label}</strong>
                      <span className="radio-mark" aria-hidden="true" />
                    </span>
                    <span className="autonomy-option__copy">{option.description}</span>
                  </button>
                );
              })}
            </div>
          </fieldset>

          <fieldset className="field field--fieldset">
            <legend className="field__label">Auto Prompting</legend>
            <div className={`autoprompt-option${autoPrompt ? " is-on" : ""}`}>
              <button
                type="button"
                role="switch"
                aria-checked={autoPrompt}
                aria-label="Auto Prompting"
                className="switch"
                onClick={() => onAutoPromptChange(!autoPrompt)}
              >
                <span className="switch__thumb" />
              </button>
              <div className="autoprompt-option__copy">
                <strong>Loop annidati</strong>
                <span>
                  Piano strutturato → prompt per task → tool loop → verifier →
                  replan.
                </span>
              </div>
              <span className="soft-badge">demo</span>
            </div>
            <div className="loop-rounds">
              <label htmlFor="new-task-loop-rounds">Round massimi</label>
              <select
                id="new-task-loop-rounds"
                value={loopRounds}
                disabled={!autoPrompt}
                onChange={(event) => onLoopRoundsChange(Number(event.target.value))}
              >
                <option value={1}>1 · esecuzione + verifica</option>
                <option value={2}>2 · un replan</option>
                <option value={3}>3 · due replan</option>
              </select>
            </div>
            <span className="field__hint">
              Cap 5 lato motore · ogni chiamata consuma budget
            </span>
            <div
              className={`autoprompt-option${planReview ? " is-on" : ""}${
                !autoPrompt ? " is-disabled" : ""
              }`}
            >
              <button
                type="button"
                role="switch"
                aria-checked={planReview}
                aria-label="Plan Review"
                className="switch"
                disabled={!autoPrompt}
                onClick={() => onPlanReviewChange(!planReview)}
              >
                <span className="switch__thumb" />
              </button>
              <div className="autoprompt-option__copy">
                <strong>Pianifica prima</strong>
                <span>
                  Il run si ferma dopo il piano: revisione e approvazione prima del
                  primo task.
                </span>
              </div>
              <span className="soft-badge">demo</span>
            </div>
          </fieldset>

          <div className="drawer__context">
            <div className="context-row">
              <span className="context-row__icon">
                <Cpu size={14} strokeWidth={1.8} aria-hidden="true" />
              </span>
              <div>
                <span>Modello</span>
                <strong>Auto · bilanciato</strong>
              </div>
              <span className="soft-badge">demo</span>
            </div>
            <div className="context-row">
              <span className="context-row__icon">
                <UsersRound size={14} strokeWidth={1.8} aria-hidden="true" />
              </span>
              <div>
                <span>Team</span>
                <strong>Team Core · 5 agenti</strong>
              </div>
              <span className="soft-badge">demo</span>
            </div>
            <div className="context-row">
              <span className="context-row__icon">
                <ShieldCheck size={14} strokeWidth={1.8} aria-hidden="true" />
              </span>
              <div>
                <span>Budget attività</span>
                <strong>2,00 $ · 20 iterazioni</strong>
              </div>
              <span className="soft-badge">demo</span>
            </div>
          </div>

          <div className="preview-note" role="note" id="new-task-preview-note">
            <Sparkles size={15} strokeWidth={1.8} aria-hidden="true" />
            <p>
              Questa è l’anteprima del composer. L’invio a <strong>{brand.name}</strong> non è
              collegato al runtime in questa fase: nessuna attività verrà avviata.
            </p>
          </div>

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
              title={goal.trim() ? undefined : "Scrivi un obiettivo per abilitare il pulsante"}
              aria-describedby="new-task-preview-note"
            >
              Avvia attività
            </button>
          </div>
        </form>
      </aside>
    </div>
  );
}
