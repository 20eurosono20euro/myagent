import { useState } from "react";
import type { FormEvent, KeyboardEvent } from "react";
import { ChevronRight } from "lucide-react";

type PermissionMode = "read-only" | "workspace-write" | "danger-full-access" | "auto-review";

const permissionOptions: Array<{
  id: PermissionMode;
  label: string;
  description: string;
}> = [
  {
    id: "read-only",
    label: "Sola lettura",
    description:
      "Sola lettura: legge e analizza, senza modificare i file; i comandi di scrittura restano bloccati.",
  },
  {
    id: "workspace-write",
    label: "Scrittura nel progetto",
    description:
      "Scrittura nel progetto (predefinita): modifica i file del progetto; chiede conferma per comandi, rete e azioni rischiose.",
  },
  {
    id: "danger-full-access",
    label: "Accesso completo",
    description:
      "Accesso completo: nessuna sandbox e nessuna conferma. Usalo solo per attività fidate.",
  },
  {
    id: "auto-review",
    label: "Revisione automatica",
    description:
      "Revisione automatica: un modello rivede le azioni rischiose prima di eseguirle; se nega, decidi tu. Può sbagliare e consuma token.",
  },
];

/**
 * Home = nuova conversazione. Il composer è locale all'anteprima: l'invio
 * non tocca il server e lo dichiara inline, lasciando il testo nel campo.
 */
export function StartView() {
  const [goal, setGoal] = useState("");
  const [permissionMode, setPermissionMode] = useState<PermissionMode>("workspace-write");
  const [autoPrompt, setAutoPrompt] = useState(true);
  const [loopRounds, setLoopRounds] = useState(2);
  const [planReview, setPlanReview] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [advancedOpen, setAdvancedOpen] = useState(false);

  const hasGoal = goal.trim().length > 0;
  const selectedPermission =
    permissionOptions.find((option) => option.id === permissionMode) ?? permissionOptions[1];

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
              <legend className="field__label">Modalità di permesso</legend>
              <select
                id="start-permission-mode"
                className="permission-select"
                aria-label="Modalità di permesso"
                value={permissionMode}
                aria-describedby="start-permission-description"
                onChange={(event) => setPermissionMode(event.target.value as PermissionMode)}
              >
                {permissionOptions.map((option) => (
                  <option key={option.id} value={option.id}>
                    {option.label}
                  </option>
                ))}
              </select>
              <p className="autonomy-description" id="start-permission-description">
                {selectedPermission?.description}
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
