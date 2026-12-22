import { useRef, useState } from "react";
import type { FormEvent, KeyboardEvent, MouseEvent } from "react";
import { ChevronRight } from "lucide-react";
import { routes } from "../config/navigation";
import {
  createConversation,
  formatLiveError,
  sendMessage,
  toLiveError,
} from "../live/conversations";
import { useLive } from "../live/LiveProvider";
import { conversations } from "../preview/conversations";
import { useDataSource } from "../state/DataSourceProvider";
import {
  HOME_DRAFT_KEY,
  readSessionJson,
  writeSessionJson,
} from "../state/sessionDraft";
import { PreparedViewState, ViewState, type ViewStatus } from "./ViewState";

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

interface HomeDraft {
  goal: string;
  permissionMode: PermissionMode;
  autoPrompt: boolean;
  loopRounds: number;
  planReview: boolean;
}

const defaultHomeDraft: HomeDraft = {
  goal: "",
  permissionMode: "workspace-write",
  autoPrompt: true,
  loopRounds: 2,
  planReview: false,
};

const permissionIds = new Set<PermissionMode>([
  "read-only",
  "workspace-write",
  "danger-full-access",
  "auto-review",
]);

function readHomeDraft(): HomeDraft {
  const stored = readSessionJson(HOME_DRAFT_KEY);
  if (!stored || typeof stored !== "object") return defaultHomeDraft;
  const record = stored as Record<string, unknown>;
  const goal =
    typeof record.goal === "string" ? record.goal.slice(0, 4000) : defaultHomeDraft.goal;
  const permissionMode =
    typeof record.permissionMode === "string" &&
    permissionIds.has(record.permissionMode as PermissionMode)
      ? (record.permissionMode as PermissionMode)
      : defaultHomeDraft.permissionMode;
  const autoPrompt =
    typeof record.autoPrompt === "boolean" ? record.autoPrompt : defaultHomeDraft.autoPrompt;
  const loopRounds =
    record.loopRounds === 1 || record.loopRounds === 2 || record.loopRounds === 3
      ? record.loopRounds
      : defaultHomeDraft.loopRounds;
  const planReview =
    typeof record.planReview === "boolean" ? record.planReview : defaultHomeDraft.planReview;
  return {
    goal,
    permissionMode,
    autoPrompt,
    loopRounds,
    planReview: autoPrompt ? planReview : false,
  };
}

/** Titolo breve e onesto derivato dal primo rigo del messaggio (max 80). */
function titleFromGoal(goal: string): string | undefined {
  const line = goal
    .split(/\r?\n/)
    .map((part) => part.trim())
    .find((part) => part.length > 0);
  if (line === undefined) return undefined;
  return line.slice(0, 80);
}

export interface StartViewProps {
  onNavigate: (hash: string) => void;
  status?: ViewStatus;
  onRetry?: () => void;
}

/**
 * Home = nuova conversazione. Il composer è locale all'anteprima: l'invio non
 * tocca il server e lo dichiara inline, lasciando il testo nel campo. Bozza e
 * opzioni sopravvivono al cambio vista in sessionStorage.
 */
export function StartView({ onNavigate, status = "ready", onRetry }: StartViewProps) {
  const { exampleMode, setExampleMode, source } = useDataSource();
  const live = useLive();
  const api = live.api;
  const liveMode = source === "live" && api !== null;
  const [draft, setDraft] = useState<HomeDraft>(() => readHomeDraft());
  const [feedback, setFeedback] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [advancedOpen, setAdvancedOpen] = useState(false);
  // Conversazione creata ma ancora senza turno (invio fallito): il retry la
  // riusa invece di lasciare conversazioni vuote duplicate.
  const pendingConversationRef = useRef<string | null>(null);
  const submittingRef = useRef(false);

  const hasGoal = draft.goal.trim().length > 0;
  const selectedPermission =
    permissionOptions.find((option) => option.id === draft.permissionMode) ?? permissionOptions[1];

  function updateDraft(patch: Partial<HomeDraft>) {
    setDraft((current) => {
      const next = { ...current, ...patch };
      writeSessionJson(HOME_DRAFT_KEY, next);
      return next;
    });
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!hasGoal || submittingRef.current) return;
    if (!liveMode || api === null) {
      setFeedback("Non inviato: l'invio non è ancora collegato.");
      return;
    }
    const goal = draft.goal.trim();
    submittingRef.current = true;
    setFeedback(null);
    setSubmitting(true);
    try {
      let conversationId = pendingConversationRef.current;
      if (conversationId === null) {
        const created = await createConversation(api, { title: titleFromGoal(goal) });
        conversationId = created.id;
        pendingConversationRef.current = conversationId;
      }
      await sendMessage(api, conversationId, { content: goal, mode: "chat" });
      pendingConversationRef.current = null;
      updateDraft({ goal: "" });
      onNavigate(routes.conversation(conversationId));
    } catch (error) {
      const liveError = toLiveError(error);
      if (liveError.kind !== "aborted") {
        setFeedback(formatLiveError(liveError));
      }
      if (liveError.kind === "offline") {
        void api.connection.check();
      }
    } finally {
      submittingRef.current = false;
      setSubmitting(false);
    }
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.nativeEvent.isComposing) return;
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      event.currentTarget.form?.requestSubmit();
    }
  }

  function handleNavClick(event: MouseEvent<HTMLAnchorElement>, hash: string) {
    if (
      event.defaultPrevented ||
      event.button !== 0 ||
      event.metaKey ||
      event.ctrlKey ||
      event.shiftKey ||
      event.altKey
    ) {
      return;
    }
    event.preventDefault();
    onNavigate(hash);
  }

  return (
    <section className="start-view" aria-labelledby="start-title">
      <h1 id="start-title" className="start-view__title">
        Nuova conversazione
      </h1>
      <p className="start-view__lede">
        Lavora su file e comandi, con approvazioni e limiti decisi da te.
      </p>

      {status !== "ready" ? (
        <PreparedViewState status={status} onRetry={onRetry} />
      ) : (
        <>
          {!exampleMode && !liveMode ? (
            <ViewState
              kind="empty"
              title="Nessuna conversazione ancora"
              cause="mYagent non è ancora collegato a un server: non ci sono conversazioni da riprendere e l'invio non parte."
              action={
                <button
                  type="button"
                  className="button button--ghost"
                  onClick={() => setExampleMode(true)}
                >
                  Apri gli esempi
                </button>
              }
            />
          ) : null}

          <form
            className="start-composer"
            onSubmit={(event) => {
              void handleSubmit(event);
            }}
          >
            <label className="sr-only" htmlFor="start-goal">
              Cosa deve fare mYagent
            </label>
            <textarea
              id="start-goal"
              className="start-composer__input"
              value={draft.goal}
              onChange={(event) => {
                updateDraft({ goal: event.target.value });
                if (feedback) setFeedback(null);
              }}
              onKeyDown={handleKeyDown}
              placeholder="Scrivi cosa deve fare mYagent…"
              rows={4}
              maxLength={4000}
              disabled={submitting}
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
                      aria-checked={draft.autoPrompt}
                      aria-labelledby="start-auto-plan-label"
                      className="switch"
                      onClick={() => {
                        const next = !draft.autoPrompt;
                        updateDraft(
                          next ? { autoPrompt: true } : { autoPrompt: false, planReview: false },
                        );
                      }}
                    >
                      <span className="switch__thumb" />
                    </button>
                  </div>

                  <div className="option-row option-row--select">
                    <label htmlFor="start-loop-rounds">Passaggi massimi</label>
                    <select
                      id="start-loop-rounds"
                      value={draft.loopRounds}
                      disabled={!draft.autoPrompt}
                      onChange={(event) =>
                        updateDraft({ loopRounds: Number(event.target.value) })
                      }
                    >
                      <option value={1}>1 · esegui e verifica</option>
                      <option value={2}>2 · rivedi il piano una volta</option>
                      <option value={3}>3 · rivedi il piano due volte</option>
                    </select>
                  </div>

                  <div className={`option-row${!draft.autoPrompt ? " is-disabled" : ""}`}>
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
                      aria-checked={draft.planReview}
                      aria-labelledby="start-plan-review-label"
                      className="switch"
                      disabled={!draft.autoPrompt}
                      onClick={() => updateDraft({ planReview: !draft.planReview })}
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
                      value={draft.permissionMode}
                      aria-describedby="start-permission-description"
                      onChange={(event) =>
                        updateDraft({ permissionMode: event.target.value as PermissionMode })
                      }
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
              <p className="start-feedback" role="alert">
                {feedback}
              </p>
            ) : null}
            {submitting ? (
              <p className="start-feedback" role="status">
                Invio in corso…
              </p>
            ) : null}

            <div className="start-composer__footer">
              <p className="start-note" id="start-preview-note">
                {liveMode
                  ? "L'invio crea una conversazione e avvia un turno di chat sul server locale."
                  : "L'invio non è ancora collegato."}
              </p>
              <button
                type="submit"
                className="button button--primary"
                disabled={!hasGoal || submitting}
                aria-busy={submitting || undefined}
                title={hasGoal ? undefined : "Scrivi prima un messaggio"}
                aria-describedby={
                  hasGoal ? "start-preview-note" : "start-preview-note start-submit-hint"
                }
              >
                Invia
              </button>
            </div>
            {!hasGoal ? (
              <span id="start-submit-hint" className="sr-only">
                Scrivi prima un messaggio
              </span>
            ) : null}
          </form>

          {exampleMode ? (
            <section className="start-examples" aria-labelledby="start-examples-title">
              <h2 className="start-examples__title" id="start-examples-title">
                Conversazioni di esempio
              </h2>
              <ul className="start-examples__list">
                {conversations.map((conversation) => {
                  const href = routes.conversation(conversation.id);
                  return (
                    <li key={conversation.id}>
                      <a
                        className="start-examples__link"
                        href={href}
                        onClick={(event) => handleNavClick(event, href)}
                      >
                        {conversation.title}
                      </a>
                    </li>
                  );
                })}
              </ul>
            </section>
          ) : null}
        </>
      )}
    </section>
  );
}
