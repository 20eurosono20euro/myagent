import { useState } from "react";
import type { FormEvent, KeyboardEvent } from "react";
import { ChevronRight } from "lucide-react";

type AutonomyLevel = "manual" | "assisted" | "autonomous";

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

/**
 * Home = nuova conversazione. Il composer è locale all'anteprima: l'invio
 * non tocca il server e lo dichiara inline, lasciando il testo nel campo.
 */
export function StartView() {
  const [goal, setGoal] = useState("");
  const [autonomy, setAutonomy] = useState<AutonomyLevel>("assisted");
  const [autoPrompt, setAutoPrompt] = useState(true);
  const [loopRounds, setLoopRounds] = useState(2);
  const [planReview, setPlanReview] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [advancedOpen, setAdvancedOpen] = useState(false);

  const hasGoal = goal.trim().length > 0;
  const selectedAutonomy =
    autonomyOptions.find((option) => option.id === autonomy) ?? autonomyOptions[1];

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!hasGoal) return;
    setFeedback("Non inviato: l'invio non è ancora collegato.");
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.nativeEvent.isComposing) return;
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      event.currentTarget.form?.requestSubmit();
    }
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
    setAutonomy(next.id);
    window.requestAnimationFrame(() => {
      document.getElementById(`autonomy-${next.id}`)?.focus();
    });
  }

  return (
    <section className="start-view" aria-labelledby="start-title">
      <h1 id="start-title" className="start-view__title">
        Nuova conversazione
      </h1>
      <p className="start-view__lede">
        Lavora su file e comandi, con approvazioni e limiti decisi da te.
      </p>

      <form className="start-composer" onSubmit={handleSubmit}>
        <label className="sr-only" htmlFor="start-goal">
          Cosa deve fare mYagent
        </label>
        <textarea
          id="start-goal"
          className="start-composer__input"
          value={goal}
          onChange={(event) => {
            setGoal(event.target.value);
            if (feedback) setFeedback(null);
          }}
          onKeyDown={handleKeyDown}
          placeholder="Scrivi cosa deve fare mYagent…"
          rows={4}
          maxLength={4000}
          aria-describedby={
            hasGoal ? "start-preview-note" : "start-preview-note start-submit-hint"
          }
        />

        <details className="start-advanced" open={advancedOpen}>
          <summary
            className="start-advanced__summary"
            onClick={(event) => {
              // Controllo esplicito dell'apertura: il contenuto resta fuori dal
              // DOM (e dall'ordine di tabulazione) finché le opzioni sono chiuse.
              event.preventDefault();
              setAdvancedOpen((open) => !open);
            }}
          >
            <ChevronRight
              size={14}
              strokeWidth={1.9}
              className="start-advanced__chevron"
              aria-hidden="true"
            />
            Opzioni avanzate
          </summary>
          {advancedOpen ? (
            <div className="start-advanced__body">
            <div className="option-row">
              <div className="option-row__copy">
                <span className="option-row__label" id="start-auto-plan-label">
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
                aria-labelledby="start-auto-plan-label"
                className="switch"
                onClick={() => {
                  const next = !autoPrompt;
                  setAutoPrompt(next);
                  if (!next) setPlanReview(false);
                }}
              >
                <span className="switch__thumb" />
              </button>
            </div>

            <div className="option-row option-row--select">
              <label htmlFor="start-loop-rounds">Passaggi massimi</label>
              <select
                id="start-loop-rounds"
                value={loopRounds}
                disabled={!autoPrompt}
                onChange={(event) => setLoopRounds(Number(event.target.value))}
              >
                <option value={1}>1 · esegui e verifica</option>
                <option value={2}>2 · rivedi il piano una volta</option>
                <option value={3}>3 · rivedi il piano due volte</option>
              </select>
            </div>

            <div className={`option-row${!autoPrompt ? " is-disabled" : ""}`}>
              <div className="option-row__copy">
                <span className="option-row__label" id="start-plan-review-label">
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
                aria-labelledby="start-plan-review-label"
                className="switch"
                disabled={!autoPrompt}
                onClick={() => setPlanReview(!planReview)}
              >
                <span className="switch__thumb" />
              </button>
            </div>

            <fieldset className="field field--fieldset">
              <legend className="field__label">Livello di autonomia</legend>
              <div
                className="autonomy-segments"
                role="radiogroup"
                aria-label="Livello di autonomia"
                aria-describedby="start-autonomy-description"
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
                      onClick={() => setAutonomy(option.id)}
                      onKeyDown={(event) => handleAutonomyKeyDown(event, index)}
                    >
                      {option.label}
                    </button>
                  );
                })}
              </div>
              <p className="autonomy-description" id="start-autonomy-description">
                {selectedAutonomy?.description}
              </p>
            </fieldset>
            </div>
          ) : null}
        </details>

        {feedback ? (
          <p className="start-feedback" role="status">
            {feedback}
          </p>
        ) : null}

        <div className="start-composer__footer">
          <p className="start-note" id="start-preview-note">
            L'invio non è ancora collegato al server.
          </p>
          <button
            type="submit"
            className="button button--primary"
            disabled={!hasGoal}
            title={hasGoal ? undefined : "Scrivi prima un messaggio"}
            aria-describedby={
              hasGoal ? "start-preview-note" : "start-preview-note start-submit-hint"
            }
          >
            Avvia
          </button>
        </div>
        {!hasGoal ? (
          <span id="start-submit-hint" className="sr-only">
            Scrivi prima un messaggio
          </span>
        ) : null}
      </form>
    </section>
  );
}
