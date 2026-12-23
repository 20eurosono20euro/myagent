import { useEffect, useRef, useState } from "react";
import type { FormEvent, KeyboardEvent, MouseEvent } from "react";
import { Bug, ChevronRight, CodeXml, FileText, ListChecks } from "lucide-react";
import { routes } from "../config/navigation";
import { conversations } from "../preview/conversations";
import { useDataSource } from "../state/DataSourceProvider";
import {
  HOME_DRAFT_KEY,
  readSessionJson,
  writeSessionJson,
} from "../state/sessionDraft";
import { GUIDE_STORAGE_KEY, loadGuideDismissed, parseGuideDismissed, saveGuideDismissed, syncGuideDismissedCache } from "../state/onboarding";
import { readPromptHistory, recordPrompt, usePromptHistory } from "../state/promptHistory";
import { SlashCommandList, useSlashPalette } from "./SlashCommands";
import { attachTextFiles, TextAttachButton } from "./TextAttach";
import { capTextUnits } from "../state/truncate";
import { formatGrouped } from "./UsageSection";
import { PreparedViewState, ViewState, type ViewStatus } from "./ViewState";
import {
  applyConversationTitles,
  CONVERSATION_TITLES_EVENT,
  CONVERSATION_TITLES_STORAGE_KEY,
  loadConversationTitles,
  parseConversationTitles,
  syncConversationTitlesCache,
} from "../state/conversationTitles";

type PermissionMode = "read-only" | "workspace-write" | "danger-full-access" | "auto-review";

const permissionOptions: Array<{
  id: PermissionMode;
  label: string;
  /** Conseguenza in una riga, sempre visibile accanto al selettore. */
  short: string;
}> = [
  {
    id: "read-only",
    label: "Sola lettura",
    short: "Legge e analizza, senza modificare file.",
  },
  {
    id: "workspace-write",
    label: "Scrittura nel progetto",
    short: "Modifica i file del progetto; chiede conferma per il resto.",
  },
  {
    id: "danger-full-access",
    label: "Accesso completo",
    short: "Nessun isolamento e nessuna conferma.",
  },
  {
    id: "auto-review",
    label: "Revisione automatica",
    short: "Un modello rivede le azioni rischiose prima di eseguirle.",
  },
];

/**
 * Suggerimenti sotto il composer (pattern home DeepSeek, riscritto):
 * riempiono la bozza locale e basta, non inviano nulla. Si mostrano solo
 * a campo vuoto, così non possono mai sovrascrivere testo dell'utente.
 */
const promptSuggestions = [
  {
    label: "Riassumi un documento",
    description: "Punti chiave e decisioni, in poche righe",
    icon: FileText,
    text: "Riassumi questo documento in poche righe: ",
  },
  {
    label: "Spiega un errore",
    description: "Causa probabile e correzione passo passo",
    icon: Bug,
    text: "Spiega questo errore e come correggerlo: ",
  },
  {
    label: "Rivedi del codice",
    description: "Bug, rischi e migliorie concrete",
    icon: CodeXml,
    text: "Rivedi questo codice e segnala i problemi: ",
  },
  {
    label: "Pianifica un'attività",
    description: "Passi ordinati, con verifiche a ogni tappa",
    icon: ListChecks,
    text: "Pianifica questa attività passo passo: ",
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
    typeof record.goal === "string" ? capTextUnits(record.goal, 4000) : defaultHomeDraft.goal;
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
    // Conservata anche con pianificazione spenta: ignorata finché è
    // disabilitata, non cancellata da un toggle temporaneo.
    planReview,
  };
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
  const { exampleMode, openExamples, source, connection } = useDataSource();
  const [guideDismissed, setGuideDismissed] = useState(() => loadGuideDismissed());
  const [draft, setDraft] = useState<HomeDraft>(() => readHomeDraft());
  // Nonce: un feedback identico ripetuto deve riannunciarsi nella live
  // region, non restare lo stesso nodo di testo.
  const [feedbackState, setFeedbackState] = useState<{
    text: string;
    nonce: number;
  } | null>(null);
  const feedback = feedbackState?.text ?? null;
  const setFeedback = (text: string | null) =>
    setFeedbackState((prev) =>
      text === null ? null : { text, nonce: (prev?.nonce ?? 0) + 1 },
    );
  const [advancedOpen, setAdvancedOpen] = useState(false);
  const [promptHistory, setPromptHistory] = useState<string[]>(() => readPromptHistory());
  const [dropping, setDropping] = useState(false);
  const goalRef = useRef<HTMLTextAreaElement>(null);

  // Attivare/spegnere gli esempi invalida il feedback «Non inviato» precedente.
  useEffect(() => {
    setFeedback(null);
  }, [exampleMode]);

  // Guida nascosta/mostrata in un'altra scheda: allinea senza ricaricare.
  useEffect(() => {
    function onStorage(event: StorageEvent) {
      if (event.key === GUIDE_STORAGE_KEY || event.key === null) {
          const next = parseGuideDismissed(event.newValue);
          syncGuideDismissedCache();
          setGuideDismissed(next);
        }
    }
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, []);

  const hasGoal = draft.goal.trim().length > 0;
  const selectedPermission =
    permissionOptions.find((option) => option.id === draft.permissionMode) ?? permissionOptions[1];
  // Il livello di permesso sta nel composer, sempre visibile (mai nascosto
  // in un menu); il summary segnala solo le opzioni di pianificazione
  // modificate, perché il pannello riparte chiuso a ogni visita.
  const optionsModified =
    draft.autoPrompt !== defaultHomeDraft.autoPrompt ||
    draft.loopRounds !== defaultHomeDraft.loopRounds ||
    draft.planReview !== defaultHomeDraft.planReview;
  const advancedState = optionsModified ? "modificate" : null;

  function updateDraft(patch: Partial<HomeDraft>) {
    setDraft((current) => {
      const next = { ...current, ...patch };
      writeSessionJson(HOME_DRAFT_KEY, next);
      return next;
    });
  }

  const slash = useSlashPalette(draft.goal, (command) => {
    updateDraft({ goal: "" });
    setFeedback(null);
    onNavigate(command.route);
  });

  // Storico prompt di sessione: freccia su a campo vuoto richiama i prompt
  // già tentati da qui (l'invio non è collegato, ma il testo è dell'utente).
  const history = usePromptHistory(promptHistory, draft.goal, (goal) => {
    updateDraft({ goal });
    setFeedback(null);
  });

  function applySuggestion(text: string) {
    history.reset();
    updateDraft({ goal: text });
    setFeedback(null);
    // Focus nel campo con caret a fine testo: si continua a scrivere subito.
    requestAnimationFrame(() => {
      const field = goalRef.current;
      if (!field) return;
      field.focus();
      field.setSelectionRange(text.length, text.length);
    });
  }

  // Bozza corrente in ref: l'allegato la rilegge dopo la lettura del
  // file, così i caratteri digitati nel frattempo non si perdono.
  const goalValueRef = useRef(draft.goal);
  goalValueRef.current = draft.goal;
  // Allegato completato da un'istanza precedente (vista cambiata e
  // tornata durante la lettura): la bozza salvata vince sullo stato
  // rimontato, altrimenti la prima digitazione la sovrascriverebbe.
  useEffect(() => {
    function onStorage(event: StorageEvent) {
      if (event.key !== HOME_DRAFT_KEY || !event.newValue) return;
      try {
        const parsed = JSON.parse(event.newValue) as { goal?: unknown };
        if (typeof parsed.goal !== "string") return;
        const goal = capTextUnits(parsed.goal, 4000);
        if (goal === goalValueRef.current) return;
        goalValueRef.current = goal;
        setDraft((prev) => ({ ...prev, goal }));
        setFeedback("Bozza aggiornata con il contenuto allegato.");
      } catch {
        // Bozza non leggibile: resta quella corrente.
      }
    }
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
    // setFeedback usa solo setState: stabile per costruzione.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const draftRef = useRef(draft);
  draftRef.current = draft;
  const [conversationTitles, setConversationTitles] = useState(
    loadConversationTitles,
  );
  useEffect(() => {
    function refreshTitles() {
      setConversationTitles(loadConversationTitles());
    }
    function onStorage(event: StorageEvent) {
      if (event.key === CONVERSATION_TITLES_STORAGE_KEY || event.key === null) {
        syncConversationTitlesCache();
        setConversationTitles(parseConversationTitles(event.newValue));
      }
    }
    window.addEventListener(CONVERSATION_TITLES_EVENT, refreshTitles);
    window.addEventListener("storage", onStorage);
    return () => {
      window.removeEventListener(CONVERSATION_TITLES_EVENT, refreshTitles);
      window.removeEventListener("storage", onStorage);
    };
  }, []);
  const mountedRef = useRef(true);
  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);
  const attachHandlers = {
    // Istanza smontata durante la lettura: la base è la bozza salvata
    // più recente (testo/opzioni della vista rimontata), non quella
    // vecchia di questa istanza.
    getCurrent: () =>
      mountedRef.current ? goalValueRef.current : readHomeDraft().goal,
    maxLength: 4000,
    onInsert: (goal: string, message: string) => {
      history.reset();
      goalValueRef.current = goal;
      // Scrittura immediata fuori dall'updater: se la Home si smonta
      // durante la lettura del file, l'updater non gira mai e il file
      // andrebbe perso in silenzio.
      const next = {
        ...(mountedRef.current ? draftRef.current : readHomeDraft()),
        goal,
      };
      writeSessionJson(HOME_DRAFT_KEY, next);
      // Vista rimontata durante la lettura: avvisa l'istanza corrente.
      window.dispatchEvent(
        new StorageEvent("storage", {
          key: HOME_DRAFT_KEY,
          newValue: JSON.stringify(next),
        }),
      );
      updateDraft({ goal });
      setFeedback(message);
      // Come in chat: niente furto di focus a chi si è spostato.
      requestAnimationFrame(() => {
        const active = document.activeElement;
        if (active === document.body || active?.closest(".start-composer")) {
          goalRef.current?.focus();
        }
      });
    },
    onMessage: (message: string) => setFeedback(message),
  };

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!hasGoal) return;
    setPromptHistory(recordPrompt(draft.goal));
    history.reset();
    setFeedback("Non inviato: l'invio non è ancora collegato.");
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (slash.handleKeyDown(event)) return;
    if (history.handleKeyDown(event)) return;
    if (event.nativeEvent.isComposing) return;
    if (event.key === "Enter" && !event.shiftKey && !event.ctrlKey && !event.metaKey && !event.altKey) {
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
          {/* Il composer è l'azione primaria: stato vuoto ed esempi stanno
              sotto, così su mobile l'Invia resta sopra la piega. */}
          <form
            className={`start-composer${dropping ? " is-dropping" : ""}`}
            onSubmit={handleSubmit}
            onDragOver={(event) => {
              if (event.dataTransfer.types.includes("Files")) {
                event.preventDefault();
                setDropping(true);
              }
            }}
            onDragLeave={(event) => {
              // Solo uscendo dal composer, non passando sui figli.
              if (!event.currentTarget.contains(event.relatedTarget as Node)) {
                setDropping(false);
              }
            }}
            onDrop={(event) => {
              // Solo i file si intercettano: il testo trascinato nella
              // textarea deve inserirsi con il comportamento nativo.
              if (!event.dataTransfer.types.includes("Files")) return;
              event.preventDefault();
              setDropping(false);
              const files = Array.from(event.dataTransfer.files ?? []);
              if (files.length > 0) void attachTextFiles(files, attachHandlers);
            }}
          >
            <label className="sr-only" htmlFor="start-goal">
              Cosa deve fare mYagent
            </label>
            <textarea
              ref={goalRef}
              id="start-goal"
              className="start-composer__input"
              value={draft.goal}
              onChange={(event) => {
                history.reset();
                updateDraft({ goal: event.target.value });
                if (feedback) setFeedback(null);
              }}
              onKeyDown={handleKeyDown}
              onFocus={slash.onFocus}
              onBlur={slash.onBlur}
              placeholder="Scrivi cosa deve fare mYagent…"
              rows={4}
              maxLength={4000}
              aria-describedby={
                hasGoal
                  ? "start-preview-note start-composer-hint"
                  : "start-preview-note start-submit-hint start-composer-hint"
              }
              role="combobox"
              aria-multiline="true"
              aria-expanded={slash.expanded}
              aria-controls={slash.expanded ? slash.listId : undefined}
              aria-activedescendant={slash.activeDescendant}
              aria-autocomplete="list"
            />
            <SlashCommandList palette={slash} />
            <span id="start-composer-hint" className="sr-only">
              Invio per inviare (invio non ancora collegato: il testo resta in bozza), Maiusc+Invio per andare a capo. Digita / per i
              comandi rapidi. Freccia su a campo vuoto richiama i prompt
              precedenti di questa sessione. Puoi anche allegare o trascinare un file di testo: viene inserito nella bozza.
            </span>

            {/* Suggerimenti a campo vuoto: riempiono la bozza, non
                inviano; spariscono appena c'è testo, così non possono
                sovrascrivere nulla. */}
            {draft.goal === "" ? (
              <div className="start-suggestions" role="group" aria-label="Suggerimenti per iniziare">
                {promptSuggestions.map((suggestion) => {
                  const Icon = suggestion.icon;
                  return (
                    <button
                      key={suggestion.label}
                      type="button"
                      className="start-suggestions__chip"
                      onClick={() => applySuggestion(suggestion.text)}
                    >
                      <span className="start-suggestions__icon" aria-hidden="true">
                        <Icon size={17} strokeWidth={1.8} />
                      </span>
                      <span className="start-suggestions__copy">
                        <span className="start-suggestions__label">
                          {suggestion.label}
                        </span>
                        <span className="start-suggestions__description">
                          {suggestion.description}
                        </span>
                      </span>
                    </button>
                  );
                })}
              </div>
            ) : null}

            {/* Livello di permesso sempre visibile nel composer, con la
                conseguenza in una riga: è una scelta reale della bozza
                (persistita in sessione), non un controllo decorativo. */}
            <div
              className={`start-permission${
                draft.permissionMode === "danger-full-access"
                  ? " start-permission--danger"
                  : ""
              }`}
            >
              <label className="start-permission__label" htmlFor="start-permission-mode">
                Permessi
              </label>
              <select
                id="start-permission-mode"
                className="permission-select start-permission__select"
                value={draft.permissionMode}
                aria-describedby="start-permission-description start-permission-scope"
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
              <p className="start-permission__short" id="start-permission-description">
                {selectedPermission?.short}
              </p>
              {/* Ambito dichiarato agli screen reader senza affollare la
                  riga: la conseguenza visibile è già nella riga accanto. */}
              <p className="start-permission__scope sr-only" id="start-permission-scope">
                Vale per questa bozza: non viene applicato finché l'invio
                non è collegato.
              </p>
            </div>

            {/* Invia subito sotto il campo: le Opzioni avanzate stanno
                sotto il footer, così aprirle non allontana l'azione
                primaria dal testo (prima scendeva di oltre 300px). */}
            <div className="start-composer__footer">
              {/* Un'unica nota: il feedback sostituisce l'avviso statico
                  invece di duplicarlo in un secondo riquadro. */}
              <p
                className={`start-note${feedback ? " start-note--feedback" : ""}`}
                id="start-preview-note"
              >
                {/* Live region solo sul feedback: la nota statica che
                    ritorna mentre si scrive non va ri-annunciata. */}
                <span role="status">
                  <span key={feedbackState?.nonce ?? 0}>{feedback ?? ""}</span>
                </span>
                {feedback ? null : "L'invio non è ancora collegato."}
              </p>
              {/* Live region sempre presente: montarla già piena rende
                  l'annuncio inaffidabile. */}
              <span className="sr-only" role="status">
                {draft.goal.length >= 4000
                  ? "Limite di 4.000 caratteri raggiunto."
                  : ""}
              </span>
              {draft.goal.length >= 3600 ? (
                <span className="start-composer__count" aria-hidden="true">
                  {`${formatGrouped(draft.goal.length)} / 4.000 caratteri`}
                </span>
              ) : null}
              <TextAttachButton {...attachHandlers} />
              <button
                type="submit"
                className="button button--primary"
                disabled={!hasGoal}
                title={hasGoal ? undefined : "Scrivi prima un messaggio"}
                aria-describedby={
                  hasGoal ? "start-preview-note" : "start-preview-note start-submit-hint"
                }
              >
                Invia
              </button>
            </div>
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
                {advancedState ? (
                  <span className="start-advanced__state">
                    · {advancedState}
                  </span>
                ) : null}
              </summary>
              {advancedOpen ? (
                <div className="start-advanced__body">
                  <p className="option-row__description">
                    Scelte di questa bozza: non vengono applicate finché
                    l'invio non è collegato.
                  </p>
                  <div className="option-row">
                    <div className="option-row__copy">
                      <span className="option-row__label" id="start-auto-plan-label">
                        Pianificazione automatica
                      </span>
                      <span className="option-row__description" id="start-auto-plan-description">
                        Piano, un prompt per ogni compito e un controllo; se serve si
                        riparte dal piano.
                      </span>
                    </div>
                    <button
                      type="button"
                      role="switch"
                      aria-checked={draft.autoPrompt}
                      aria-labelledby="start-auto-plan-label"
                      aria-describedby="start-auto-plan-description"
                      className="switch"
                      onClick={() => {
                        updateDraft({ autoPrompt: !draft.autoPrompt });
                      }}
                    >
                      <span className="switch__thumb" />
                    </button>
                  </div>

                  {!draft.autoPrompt ? (
                    <p className="option-row__description" id="start-auto-plan-required">
                      Passaggi massimi e Revisione del piano richiedono la
                      pianificazione automatica.
                    </p>
                  ) : null}

                  <div
                    className={`option-row option-row--select${
                      !draft.autoPrompt ? " is-disabled" : ""
                    }`}
                  >
                    <label htmlFor="start-loop-rounds">Passaggi massimi</label>
                    <select
                      id="start-loop-rounds"
                      value={draft.loopRounds}
                      disabled={!draft.autoPrompt}
                      aria-describedby={
                        !draft.autoPrompt ? "start-auto-plan-required" : undefined
                      }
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
                      <span className="option-row__description" id="start-plan-review-description">
                        Si ferma dopo il piano e aspetta la tua conferma prima di iniziare.
                      </span>
                    </div>
                    <button
                      type="button"
                      role="switch"
                      aria-checked={draft.planReview}
                      aria-labelledby="start-plan-review-label"
                      aria-describedby={
                        draft.autoPrompt
                          ? "start-plan-review-description"
                          : "start-plan-review-description start-auto-plan-required"
                      }
                      className="switch"
                      disabled={!draft.autoPrompt}
                      onClick={() => updateDraft({ planReview: !draft.planReview })}
                    >
                      <span className="switch__thumb" />
                    </button>
                  </div>

                </div>
              ) : null}
            </details>

            {!hasGoal ? (
              <span id="start-submit-hint" className="sr-only">
                Scrivi prima un messaggio
              </span>
            ) : null}
          </form>

          {/* Guida iniziale (pattern onboarding Hermes, riscritto): tre
              passi con azioni reali e stato vero; si nasconde in modo
              persistente su questo dispositivo e si riapre da
              Impostazioni > Stato. Nessun passo finto: provider, esempi
              e selettore Permessi esistono già. */}
          {guideDismissed ? null : (
            <section className="start-guide" aria-labelledby="start-guide-title">
              <div className="start-guide__head">
                <h2 className="start-guide__title" id="start-guide-title">
                  Per iniziare
                </h2>
                <button
                  type="button"
                  className="button button--ghost"
                  onClick={() => {
                    const persisted = saveGuideDismissed(true);
                    setGuideDismissed(true);
                    if (!persisted) {
                      setFeedback(
                        "Guida nascosta solo in questa sessione: lo storage non è scrivibile.",
                      );
                    }
                    // Il pulsante si smonta: focus sul contenuto, non su body.
                    window.requestAnimationFrame(() =>
                      document.getElementById("main-content")?.focus(),
                    );
                  }}
                >
                  Nascondi la guida
                </button>
              </div>
              <ol className="start-guide__steps">
                <li className="start-guide__step">
                  <span
                    className={`start-guide__state${
                      connection === "collegato" ? " start-guide__state--done" : ""
                    }`}
                  >
                    {connection === "collegato" ? "Fatto" : "Da fare"}
                  </span>
                  <span className="start-guide__copy">
                    <span className="start-guide__label">Collega un provider</span>
                    <span className="start-guide__detail">
                      {connection === "collegato"
                        ? "Il server locale è collegato."
                        : "Senza server collegato l'invio non parte: controlla provider e chiavi."}
                    </span>
                  </span>
                  {connection === "collegato" ? null : (
                    <a
                      className="button button--ghost"
                      href={routes.providers}
                      onClick={(event) => handleNavClick(event, routes.providers)}
                    >
                      Provider e chiavi
                    </a>
                  )}
                </li>
                <li className="start-guide__step">
                  <span
                    className={`start-guide__state${
                      exampleMode ? " start-guide__state--done" : ""
                    }`}
                  >
                    {exampleMode ? "Fatto" : "Da fare"}
                  </span>
                  <span className="start-guide__copy">
                    <span className="start-guide__label">Prova con gli esempi</span>
                    <span className="start-guide__detail">
                      {exampleMode
                        ? "Esempi attivi: i dati mostrati sono inventati e marcati."
                        : "Conversazioni inventate e marcate, per provare l'interfaccia senza server."}
                    </span>
                  </span>
                  {exampleMode ? null : (
                    <button
                      type="button"
                      className="button button--ghost"
                      // openExamples sposta il focus su main: il pulsante
                      // si smonta (passo Fatto) e senza focus cadrebbe su body.
                      onClick={() => openExamples()}
                    >
                      Mostra le conversazioni di esempio
                    </button>
                  )}
                </li>
                <li className="start-guide__step">
                  <span
                    className={`start-guide__state${
                      draft.permissionMode !== defaultHomeDraft.permissionMode
                        ? " start-guide__state--done"
                        : ""
                    }`}
                  >
                    {draft.permissionMode !== defaultHomeDraft.permissionMode
                      ? "Scelti"
                      : "Predefiniti"}
                  </span>
                  <span className="start-guide__copy">
                    <span className="start-guide__label">Scegli i permessi</span>
                    <span className="start-guide__detail">
                      {`Ora: ${selectedPermission?.label}. Il selettore sta nel composer qui sopra e resta sempre visibile.`}
                    </span>
                  </span>
                  <button
                    type="button"
                    className="button button--ghost"
                    onClick={() => {
                      const select = document.getElementById("start-permission-mode");
                      select?.scrollIntoView?.({ block: "center" });
                      select?.focus();
                    }}
                  >
                    Vai al selettore Permessi
                  </button>
                </li>
              </ol>
            </section>
          )}

          {exampleMode ? null : (
            <ViewState
              kind="empty"
              title="Nessuna conversazione ancora"
              cause={
                source === "live"
                  ? "Il server è collegato, ma l'invio da questa schermata non è ancora collegato."
                  : "mYagent non è ancora collegato a un server: non ci sono conversazioni da riprendere e l'invio non parte."
              }
              action={
                <button
                  type="button"
                  className="button button--ghost"
                  onClick={() => openExamples()}
                >
                  Apri gli esempi
                </button>
              }
            />
          )}

          {exampleMode ? (
            <section className="start-examples" aria-labelledby="start-examples-title">
              <h2 className="start-examples__title" id="start-examples-title">
                Conversazioni di esempio
              </h2>
              <ul className="start-examples__list">
                {applyConversationTitles(conversations, conversationTitles).map((conversation) => {
                  const href = routes.conversation(conversation.id);
                  return (
                    <li key={conversation.id}>
                      <a
                        className="start-examples__link"
                        href={href}
                        onClick={(event) => handleNavClick(event, href)}
                      >
                        <span className="start-examples__label">{conversation.title}</span>
                        <ChevronRight
                          size={14}
                          strokeWidth={1.9}
                          className="start-examples__chevron"
                          aria-hidden="true"
                        />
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
