import { useEffect, useState } from "react";
import { CircleCheck, TriangleAlert } from "lucide-react";
import { useDataSource } from "../state/DataSourceProvider";
import {
  DEFAULT_DISPLAY_PREFS,
  DISPLAY_PREFS_KEY,
  displayPrefsStorageWritable,
  loadDisplayPrefs,
  parseDisplayPrefs,
  saveDisplayPrefs,
  syncDisplayPrefsCache,
  type ContentWidth,
  type Density,
  type ContrastPref,
  type MotionPref,
  type DisplayPrefs,
  type TextSize,
} from "../state/displayPrefs";
import {
  clearSessionData,
  deleteSessionDraft,
  listSessionDrafts,
  readSessionDataEntries,
  summarizeSessionData,
  type SessionDraft,
} from "../state/localDiagnostics";
import { conversations } from "../preview/conversations";
import { GUIDE_STORAGE_KEY, loadGuideDismissed, parseGuideDismissed, saveGuideDismissed, syncGuideDismissedCache } from "../state/onboarding";
import { clearLastRoute, normalizeHashRoute, saveLastRoute } from "../state/lastRoute";
import { readPromptHistory } from "../state/promptHistory";
import {
  loadPinnedIds,
  savePinnedIds,
  PINNED_STORAGE_KEY,
} from "../state/pinnedConversations";
import {
  applyConversationTitles,
  CONVERSATION_TITLES_EVENT,
  CONVERSATION_TITLES_STORAGE_KEY,
  loadConversationTitles,
  parseConversationTitles,
  saveConversationTitles,
  syncConversationTitlesCache,
} from "../state/conversationTitles";
import {
  buildPrefsBackup,
  parsePrefsBackup,
  prefsBackupFilename,
  serializePrefsBackup,
  PREFS_BACKUP_MAX_BYTES,
  type PrefsBackup,
} from "../state/prefsBackup";
import { UsageSection, formatGrouped } from "./UsageSection";
import { handleRadioGroupKeyDown } from "./radioGroup";
import type { ViewStatus } from "./ViewState";

export interface SettingsViewProps {
  status?: ViewStatus;
  onRetry?: () => void;
}

/**
 * Scorciatoie vere, verificate nel codice (palette in App, trova e
 * composer in ConversationView/StartView, slash in SlashCommands, storico
 * in state/promptHistory). Nessuna personalizzazione finta: finché mancano
 * preferenze persistite lato server, l'elenco è in sola lettura.
 */
const shortcuts: { keys: string[]; action: string }[] = [
  { keys: ["Ctrl / Cmd", "K"], action: "Apri o chiudi il menu dei comandi" },
  {
    keys: ["Ctrl / Cmd", "B"],
    action: "Comprimi o espandi la barra laterale (solo desktop)",
  },
  {
    keys: ["Ctrl / Cmd", "F"],
    action: "Cerca nella conversazione aperta (con gli esempi attivi)",
  },
  {
    keys: ["Ctrl / Cmd", "P"],
    action: "Stampa la vista corrente, senza barra laterale e controlli",
  },
  {
    keys: ["/"],
    action: "Comandi rapidi, a inizio campo in Nuova conversazione e in conversazione",
  },
  { keys: ["Invio"], action: "Invia il messaggio dal composer (invio non ancora collegato)" },
  { keys: ["Maiusc", "Invio"], action: "Vai a capo nel composer" },
  {
    keys: ["↑", "↓"],
    action: "Freccia su richiama i prompt precedenti a composer vuoto; freccia giù torna indietro",
  },
  {
    keys: ["↑", "↓", "Invio"],
    action:
      "Scorri e apri le voci del menu dei comandi e dei comandi rapidi (PageDown/PageUp: cinque voci alla volta)",
  },
  {
    keys: ["Esc"],
    action: "Chiudi il livello aperto: menu dei comandi, comandi rapidi, ricerca o anteprima (se il focus è nel pannello)",
  },
];

function ShortcutsSection() {
  return (
    <section className="shortcuts" aria-labelledby="shortcuts-title">
      <h2 id="shortcuts-title">Scorciatoie</h2>
      <ul className="shortcuts__list">
        {shortcuts.map((shortcut) => (
          <li className="shortcuts__row" key={shortcut.action}>
            <span className="shortcuts__keys">
              {shortcut.keys.map((key) => (
                <kbd key={key}>{key}</kbd>
              ))}
            </span>
            <span className="shortcuts__action">{shortcut.action}</span>
          </li>
        ))}
      </ul>
      <p className="shortcuts__note">
        Le scorciatoie non sono ancora personalizzabili: serve il salvataggio
        delle preferenze sul server, non ancora disponibile.
      </p>
    </section>
  );
}

const textSizeOptions: { id: TextSize; label: string }[] = [
  { id: "standard", label: "Standard" },
  { id: "grande", label: "Grande" },
  { id: "molto-grande", label: "Molto grande" },
];

const contentWidthOptions: { id: ContentWidth; label: string }[] = [
  { id: "stretta", label: "Stretta" },
  { id: "standard", label: "Standard" },
  { id: "larga", label: "Larga" },
];

const densityOptions: { id: Density; label: string }[] = [
  { id: "compatta", label: "Compatta" },
  { id: "standard", label: "Standard" },
  { id: "comoda", label: "Comoda" },
];

const motionOptions: { id: MotionPref; label: string }[] = [
  { id: "sistema", label: "Come il sistema" },
  { id: "ridotto", label: "Ridotto" },
];

const contrastOptions: { id: ContrastPref; label: string }[] = [
  { id: "sistema", label: "Come il sistema" },
  { id: "elevato", label: "Elevato" },
];

/**
 * Aspetto (pattern personalizzazione ClawUI): dimensione testo, larghezza
 * contenuto e densità applicate subito a tutta l'interfaccia e salvate su questo
 * dispositivo. La sincronizzazione tra dispositivi richiede preferenze lato
 * server (richiesta al lead in AGENT_COORDINATION.md).
 */
function DisplaySection({
  prefs,
  update,
}: {
  prefs: DisplayPrefs;
  update: (next: DisplayPrefs) => boolean;
}) {
  const [storageWritable] = useState(() => displayPrefsStorageWritable());
  // Esito dell'ultimo salvataggio reale: la probe al mount non basta
  // (quota esaurita dopo, o storage tornato scrivibile), la nota deve
  // dire la verità corrente senza negare i valori già salvati.
  const [lastSaveOk, setLastSaveOk] = useState<boolean | null>(null);
  const applyUpdate = (next: DisplayPrefs) => {
    setLastSaveOk(update(next));
  };

  return (
    <section className="display-prefs" aria-labelledby="display-title">
      <h2 id="display-title">Aspetto</h2>
      <div className="display-prefs__row">
        <span className="display-prefs__label" id="display-text-label">
          Dimensione del testo
        </span>
        <div
          className="display-prefs__group"
          role="radiogroup" onKeyDown={handleRadioGroupKeyDown}
          aria-labelledby="display-text-label"
        >
          {textSizeOptions.map((option) => (
            <button
              key={option.id}
              type="button"
              className="display-prefs__button"
              role="radio" aria-checked={prefs.textSize === option.id} tabIndex={prefs.textSize === option.id ? 0 : -1}
              onClick={() => applyUpdate({ ...prefs, textSize: option.id })}
            >
              {option.label}
            </button>
          ))}
        </div>
      </div>
      <div className="display-prefs__row">
        <span className="display-prefs__label" id="display-width-label">
          Larghezza del contenuto
        </span>
        <div
          className="display-prefs__group"
          role="radiogroup" onKeyDown={handleRadioGroupKeyDown}
          aria-labelledby="display-width-label"
        >
          {contentWidthOptions.map((option) => (
            <button
              key={option.id}
              type="button"
              className="display-prefs__button"
              role="radio" aria-checked={prefs.contentWidth === option.id} tabIndex={prefs.contentWidth === option.id ? 0 : -1}
              onClick={() => applyUpdate({ ...prefs, contentWidth: option.id })}
            >
              {option.label}
            </button>
          ))}
        </div>
      </div>
      <div className="display-prefs__row">
        <span className="display-prefs__label" id="display-density-label">
          Densità dell'interfaccia
        </span>
        <div
          className="display-prefs__group"
          role="radiogroup" onKeyDown={handleRadioGroupKeyDown}
          aria-labelledby="display-density-label"
        >
          {densityOptions.map((option) => (
            <button
              key={option.id}
              type="button"
              className="display-prefs__button"
              role="radio" aria-checked={prefs.density === option.id} tabIndex={prefs.density === option.id ? 0 : -1}
              onClick={() => applyUpdate({ ...prefs, density: option.id })}
            >
              {option.label}
            </button>
          ))}
        </div>
      </div>
      <div className="display-prefs__row">
        <span className="display-prefs__copy">
          <span className="display-prefs__label" id="display-motion-label">
            Movimento
          </span>
          <span
            className="display-prefs__description"
            id="display-motion-description"
          >
            Ridotto ferma animazioni e scorrimenti morbidi anche se il
            sistema non lo chiede; la scelta del sistema resta sempre
            rispettata.
          </span>
        </span>
        <div
          className="display-prefs__group"
          role="radiogroup" onKeyDown={handleRadioGroupKeyDown}
          aria-labelledby="display-motion-label"
          aria-describedby="display-motion-description"
        >
          {motionOptions.map((option) => (
            <button
              key={option.id}
              type="button"
              className="display-prefs__button"
              role="radio" aria-checked={prefs.motion === option.id} tabIndex={prefs.motion === option.id ? 0 : -1}
              onClick={() => applyUpdate({ ...prefs, motion: option.id })}
            >
              {option.label}
            </button>
          ))}
        </div>
      </div>
      <div className="display-prefs__row">
        <span className="display-prefs__copy">
          <span className="display-prefs__label" id="display-contrast-label">
            Contrasto
          </span>
          <span
            className="display-prefs__description"
            id="display-contrast-description"
          >
            Elevato rende testo secondario e bordi più marcati anche se
            il sistema non lo chiede; la scelta del sistema resta sempre
            rispettata.
          </span>
        </span>
        <div
          className="display-prefs__group"
          role="radiogroup" onKeyDown={handleRadioGroupKeyDown}
          aria-labelledby="display-contrast-label"
          aria-describedby="display-contrast-description"
        >
          {contrastOptions.map((option) => (
            <button
              key={option.id}
              type="button"
              className="display-prefs__button"
              role="radio" aria-checked={prefs.contrast === option.id} tabIndex={prefs.contrast === option.id ? 0 : -1}
              onClick={() => applyUpdate({ ...prefs, contrast: option.id })}
            >
              {option.label}
            </button>
          ))}
        </div>
      </div>
      <div className="display-prefs__row">
        <span className="display-prefs__copy">
          <span className="display-prefs__label" id="display-restore-label">
            Riapri dove eri rimasto
          </span>
          <span
            className="display-prefs__description"
            id="display-restore-description"
          >
            Al riavvio torna all'ultima vista aperta su questo dispositivo;
            una conversazione si riapre solo se è ancora disponibile.
          </span>
        </span>
        <button
          type="button"
          role="switch"
          aria-checked={prefs.restoreLastView}
          aria-labelledby="display-restore-label"
          aria-describedby="display-restore-description"
          className="switch"
          onClick={() => {
            const next = !prefs.restoreLastView;
            applyUpdate({ ...prefs, restoreLastView: next });
            // Spento: il percorso salvato si cancella subito. Acceso:
            // si salva la vista corrente, senza aspettare una navigazione.
            if (next) saveLastRoute(window.location.hash);
            else clearLastRoute();
          }}
        >
          <span className="switch__thumb" />
        </button>
      </div>
      <p className="display-prefs__preview">
        Anteprima: così appare il testo con le scelte attuali, in chat e nelle
        pagine di gestione. La densità cambia solo gli spazi tra i blocchi:
        testo e pulsanti restano della stessa misura.
      </p>
      <p className="display-prefs__note">
        {lastSaveOk === false
          ? "Le scelte valgono subito, ma l'ultimo salvataggio su questo dispositivo non è riuscito: alla chiusura potrebbero tornare quelle salvate in precedenza."
          : lastSaveOk === true || storageWritable
            ? "Le scelte valgono subito e restano salvate su questo dispositivo; la sincronizzazione tra dispositivi non è ancora disponibile."
            : "Le scelte valgono subito. Il salvataggio su questo dispositivo sembra non disponibile: quelle già salvate restano, le nuove potrebbero non restare alla chiusura."}
      </p>
    </section>
  );
}

type DoctorOutcome = "ok" | "avviso";

function DoctorRow({
  outcome,
  title,
  detail,
  action,
}: {
  outcome: DoctorOutcome;
  title: string;
  detail: string;
  action?: React.ReactNode;
}) {
  return (
    <li className="doctor__row">
      <span className={`doctor__icon doctor__icon--${outcome}`} aria-hidden="true">
        {outcome === "ok" ? (
          <CircleCheck size={16} strokeWidth={1.8} />
        ) : (
          <TriangleAlert size={16} strokeWidth={1.8} />
        )}
      </span>
      <span className="doctor__copy">
        <span className="doctor__title">
          {title}
          <span className="sr-only">
            {outcome === "ok" ? " (a posto)" : " (da controllare)"}
          </span>
        </span>
        <span className="doctor__detail">{detail}</span>
      </span>
      {action ? <span className="doctor__action">{action}</span> : null}
    </li>
  );
}

/**
 * Stato (pattern doctor Claw Code): solo controlli veri su questo
 * dispositivo — connessione dichiarata dalla sorgente dati, modalità
 * esempio, preferenze salvate, bozze/storico di sessione con
 * cancellazione esplicita. I controlli sul server (provider, chiavi,
 * versione) arrivano con l'endpoint diagnostica chiesto al lead.
 */
function DoctorSection({
  prefs,
  updatePrefs,
}: {
  prefs: DisplayPrefs;
  updatePrefs: (next: DisplayPrefs, applyAll?: boolean) => boolean;
}) {
  const { connection, connectionLabel, exampleMode, setExampleMode } =
    useDataSource();
  const [storageWritable, setStorageWritable] = useState(() =>
    displayPrefsStorageWritable(),
  );
  const [summary, setSummary] = useState(() =>
    summarizeSessionData(readSessionDataEntries(), readPromptHistory().length),
  );
  const [confirmingClear, setConfirmingClear] = useState(false);
  const [drafts, setDrafts] = useState<SessionDraft[]>(() =>
    listSessionDrafts(readSessionDataEntries()),
  );
  const [confirmingDraftKey, setConfirmingDraftKey] = useState<string | null>(
    null,
  );
  const [guideDismissed, setGuideDismissed] = useState(() => loadGuideDismissed());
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
  const [guidePersisted, setGuidePersisted] = useState(() =>
    displayPrefsStorageWritable(),
  );
  // Import in attesa di conferma: un backup vecchio o scelto per
  // errore non deve sovrascrivere subito aspetto/fissate/titoli/guida.
  const [pendingImport, setPendingImport] = useState<PrefsBackup | null>(null);

  // Guida nascosta/mostrata in un'altra scheda: lo stato dichiarato qui
  // deve seguire quello reale senza ricaricare.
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
  const [feedback, setFeedback] = useState({ text: "", nonce: 0 });
  // Nonce: lo stesso esito ripetuto va ri-annunciato dalla live region.
  function announceFeedback(text: string) {
    setFeedback((prev) => ({ text, nonce: prev.nonce + 1 }));
  }

  const prefsAreDefault =
    prefs.textSize === DEFAULT_DISPLAY_PREFS.textSize &&
    prefs.contentWidth === DEFAULT_DISPLAY_PREFS.contentWidth &&
    prefs.density === DEFAULT_DISPLAY_PREFS.density &&
    prefs.motion === DEFAULT_DISPLAY_PREFS.motion &&
    prefs.contrast === DEFAULT_DISPLAY_PREFS.contrast;
  const textLabel =
    textSizeOptions.find((option) => option.id === prefs.textSize)?.label ??
    prefs.textSize;
  const widthLabel =
    contentWidthOptions.find((option) => option.id === prefs.contentWidth)
      ?.label ?? prefs.contentWidth;
  const densityLabel =
    densityOptions.find((option) => option.id === prefs.density)?.label ??
    prefs.density;
  const motionLabel =
    motionOptions.find((option) => option.id === prefs.motion)?.label ??
    prefs.motion;
  const contrastLabel =
    contrastOptions.find((option) => option.id === prefs.contrast)?.label ??
    prefs.contrast;
  const sessionTotal = summary.drafts + summary.historyEntries;

  // Backup locale: solo aspetto, fissate, titoli rinominati e guida
  // (mai bozze, storico o
  // chiavi). L'importazione valida tutto prima di applicare alcunché.
  function handleExportBackup() {
    const now = new Date();
    // Dallo stato corrente, non da storage: se il salvataggio è
    // bloccato, il backup deve contenere ciò che l'utente vede.
    const backup = buildPrefsBackup(
      prefs,
      loadPinnedIds(),
      guideDismissed,
      now,
      loadConversationTitles(),
    );
    const blob = new Blob([serializePrefsBackup(backup)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = prefsBackupFilename(now);
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    announceFeedback(
      `Backup delle preferenze scaricato: aspetto, conversazioni fissate, titoli rinominati e guida iniziale${displayPrefsStorageWritable() ? "" : " (valori di questa sessione: lo storage non è scrivibile)"}. Bozze, storico e chiavi non sono nel file.`,
    );
  }

  async function handleImportBackup(file: File) {
    if (file.size > PREFS_BACKUP_MAX_BYTES) {
      announceFeedback(
        "Importazione non riuscita: il file è troppo grande per essere un backup di preferenze. Nulla è cambiato.",
      );
      return;
    }
    let raw: string;
    try {
      raw = await file.text();
    } catch {
      announceFeedback("Importazione non riuscita: file non leggibile. Nulla è cambiato.");
      return;
    }
    const parsed = parsePrefsBackup(raw);
    if (!parsed.ok) {
      announceFeedback(
        `Importazione non riuscita: ${parsed.reason}. Nulla è cambiato.`,
      );
      return;
    }
    setPendingImport(parsed.backup);
  }

  function applyImportBackup(backup: PrefsBackup) {
    setPendingImport(null);
    // Esito reale di ogni scrittura: la probe da 1 byte non basta a
    // dichiarare l'import persistito (quota quasi piena).
    const prefsPersisted = updatePrefs(backup.prefs, true);
    // Effetti collaterali come i toggle locali: riapertura e sidebar
    // (App ascolta gli eventi storage delle altre schede: nella stessa
    // scheda va avvisata con il nuovo valore, non con null).
    if (backup.prefs.restoreLastView) saveLastRoute(window.location.hash);
    else clearLastRoute();
    window.dispatchEvent(
      new StorageEvent("storage", {
        key: DISPLAY_PREFS_KEY,
        newValue: JSON.stringify(backup.prefs),
      }),
    );
    const pinnedPersisted = savePinnedIds(backup.pinnedIds);
    window.dispatchEvent(
      new StorageEvent("storage", {
        key: PINNED_STORAGE_KEY,
        newValue:
          backup.pinnedIds.length > 0
            ? JSON.stringify(backup.pinnedIds)
            : null,
      }),
    );
    // saveConversationTitles notifica già sidebar/palette/titolo.
    const titlesPersisted = saveConversationTitles(
      backup.conversationTitles,
    );
    const guideSaved = saveGuideDismissed(backup.guideDismissed);
    const persisted =
      prefsPersisted && pinnedPersisted && titlesPersisted && guideSaved;
    setGuideDismissed(backup.guideDismissed);
    setGuidePersisted(guideSaved);
    setStorageWritable(persisted);
    const knownPinned = backup.pinnedIds.filter((id) =>
      conversations.some((item) => item.id === id),
    ).length;
    const orphanPinned = backup.pinnedIds.length - knownPinned;
    const titlesCount = Object.keys(backup.conversationTitles).length;
    announceFeedback(
      `Preferenze importate dal backup: aspetto applicato, ${knownPinned} ${
        knownPinned === 1 ? "conversazione fissata" : "conversazioni fissate"
      }${orphanPinned > 0 ? ` (${orphanPinned} ${orphanPinned === 1 ? "non presente" : "non presenti"} in questo elenco, ${orphanPinned === 1 ? "salvata" : "salvate"} comunque)` : ""}, ${titlesCount} ${titlesCount === 1 ? "titolo rinominato" : "titoli rinominati"}, guida iniziale ${backup.guideDismissed ? "nascosta" : "visibile"}.${persisted ? "" : " Una parte non è stata salvata nello storage: vale per questa sessione e andrà persa al ricaricamento."}`,
    );
  }

  function handleClear() {
    const before = summary;
    const removed = clearSessionData();
    const after = summarizeSessionData(
      readSessionDataEntries(),
      readPromptHistory().length,
    );
    setSummary(after);
    setDrafts(listSessionDrafts(readSessionDataEntries()));
    setConfirmingDraftKey(null);
    setConfirmingClear(false);
    // Dichiara solo ciò che c'era e ciò che è sparito davvero.
    if (after.drafts + after.historyEntries > 0) {
      announceFeedback(
        "Cancellazione parziale: alcuni dati di sessione sono rimasti (storage non scrivibile).",
      );
    } else if (removed === 0) {
      announceFeedback("Nessun dato di sessione da cancellare.");
    } else if (before.drafts > 0 && before.historyEntries > 0) {
      announceFeedback("Bozze e storico prompt cancellati da questa sessione.");
    } else if (before.drafts > 0) {
      announceFeedback("Bozze cancellate da questa sessione.");
    } else {
      announceFeedback("Storico prompt cancellato da questa sessione.");
    }
    // Il pulsante Conferma si smonta: focus sul feedback, non su body.
    window.requestAnimationFrame(() =>
      document.getElementById("doctor-feedback")?.focus(),
    );
  }

  function handleDeleteDraft(draft: SessionDraft) {
    const removed = deleteSessionDraft(draft.key);
    setDrafts(listSessionDrafts(readSessionDataEntries()));
    setSummary(
      summarizeSessionData(readSessionDataEntries(), readPromptHistory().length),
    );
    setConfirmingDraftKey(null);
    announceFeedback(
      removed
        ? "Bozza eliminata da questa sessione."
        : "Bozza non eliminata: è ancora salvata in questa sessione.",
    );
    window.requestAnimationFrame(() =>
      document.getElementById("doctor-feedback")?.focus(),
    );
  }

  // Etichetta e apertura di una bozza: la conversazione si apre solo se
  // è disponibile in questa modalità (esempio attivo e thread noto);
  // altrimenti l'azione è disabilitata con il motivo, mai un link rotto.
  function draftTarget(draft: SessionDraft): {
    label: string;
    href: string | null;
    unavailableReason?: string;
  } {
    if (draft.kind === "home") {
      return { label: "Nuova conversazione", href: "#/" };
    }
    const known = applyConversationTitles(
      conversations,
      conversationTitles,
    ).find((item) => item.id === draft.conversationId);
    if (known && exampleMode) {
      return {
        label: known.title,
        href: `#/conversations/${encodeURIComponent(known.id)}`,
      };
    }
    return {
      label: "Conversazione non disponibile",
      href: null,
      unavailableReason: known
        ? "Attiva «Mostra esempi» per riaprirla."
        : "La conversazione non è più disponibile; la bozza resta eliminabile.",
    };
  }

  return (
    <section className="doctor" aria-labelledby="doctor-title">
      <h2 id="doctor-title" tabIndex={-1}>Stato</h2>
      <ul className="doctor__list">
        <DoctorRow
          outcome={connection === "collegato" ? "ok" : "avviso"}
          title={`Server locale: ${connectionLabel}`}
          detail={
            connection === "collegato"
              ? "L'interfaccia è collegata al server locale."
              : "L'interfaccia non è ancora collegata al server: conversazioni, provider e utilizzo restano vuoti o di esempio."
          }
          action={
            connection === "collegato" ? undefined : (
              <a className="button button--ghost" href="#/providers">
                Provider e chiavi
              </a>
            )
          }
        />
        <DoctorRow
          outcome={exampleMode ? "avviso" : "ok"}
          title={
            exampleMode ? "Modalità esempio attiva" : "Modalità esempio spenta"
          }
          detail={
            exampleMode
              ? "I dati mostrati sono inventati e servono solo a provare l'interfaccia."
              : "Nessun dato inventato: le viste mostrano solo dati reali o stati vuoti."
          }
          action={
            <button
              type="button"
              className="button button--ghost"
              onClick={() => setExampleMode(!exampleMode)}
            >
              {exampleMode ? "Spegni esempi" : "Mostra esempi"}
            </button>
          }
        />
        <DoctorRow
          outcome={storageWritable ? "ok" : "avviso"}
          title="Preferenze aspetto su questo dispositivo"
          detail={`Testo ${textLabel}, larghezza ${widthLabel}, densità ${densityLabel}, movimento ${motionLabel.toLowerCase()}, contrasto ${contrastLabel.toLowerCase()}, barra laterale ${
            prefs.sidebarCollapsed ? "compressa" : "espansa"
          }, riapertura ultima vista ${prefs.restoreLastView ? "attiva" : "spenta"}. ${
            storageWritable
              ? "Salvate solo qui, non sincronizzate."
              : "Salvataggio su questo dispositivo sembra non disponibile: le scelte già salvate restano, le nuove potrebbero non restare alla chiusura."
          }`}
          action={
            <button
              type="button"
              className="button button--ghost"
              disabled={prefsAreDefault}
              onClick={() => {
                const persisted = updatePrefs({
                  ...prefs,
                  textSize: DEFAULT_DISPLAY_PREFS.textSize,
                  contentWidth: DEFAULT_DISPLAY_PREFS.contentWidth,
                  density: DEFAULT_DISPLAY_PREFS.density,
                  motion: DEFAULT_DISPLAY_PREFS.motion,
                  contrast: DEFAULT_DISPLAY_PREFS.contrast,
                });
                // Il pulsante diventa disabilitato: focus sul feedback,
                // non su body.
                setStorageWritable(persisted);
                announceFeedback(
                  "Testo, larghezza, densità, movimento e contrasto ripristinati." +
                    (persisted
                      ? ""
                      : " Salvataggio non riuscito: vale solo in questa sessione."),
                );
                window.requestAnimationFrame(() =>
                  document.getElementById("doctor-feedback")?.focus(),
                );
              }}
            >
              Ripristina testo, larghezza, densità, movimento e contrasto
            </button>
          }
        />
        <DoctorRow
          outcome="ok"
          title="Bozze e storico di questa sessione"
          detail={
            sessionTotal === 0
              ? "Nessuna bozza o voce di storico salvata in questa sessione."
              : `${summary.drafts} ${
                  summary.drafts === 1 ? "bozza" : "bozze"
                } e ${summary.historyEntries} ${
                  summary.historyEntries === 1
                    ? "voce di storico prompt"
                    : "voci di storico prompt"
                }, solo in questa sessione e mai inviate al server.`
          }
          action={
            confirmingClear ? (
              // key distinta: senza, React riusa il nodo del pulsante
              // «Cancella» per «Conferma» e un secondo Invio da tastiera
              // conferma senza aver percepito il cambio etichetta. Il
              // focus parte da Annulla, la scelta sicura.
              <span
                key="conferma-cancellazione"
                className="doctor__confirm"
                onKeyDown={(event) => {
                  if (event.key !== "Escape" || event.nativeEvent.isComposing) return;
                  event.preventDefault();
                  setConfirmingClear(false);
                  window.requestAnimationFrame(() =>
                    document.getElementById("doctor-clear-button")?.focus(),
                  );
                }}
              >
                <button
                  type="button"
                  className="button button--ghost"
                  onClick={handleClear}
                >
                  Conferma cancellazione
                </button>
                <button
                  type="button"
                  className="button button--ghost"
                  autoFocus
                  onClick={() => {
                    setConfirmingClear(false);
                    window.requestAnimationFrame(() =>
                      document.getElementById("doctor-clear-button")?.focus(),
                    );
                  }}
                >
                  Annulla
                </button>
              </span>
            ) : (
              <button
                key="cancella"
                id="doctor-clear-button"
                type="button"
                className="button button--ghost"
                disabled={sessionTotal === 0}
                onClick={() => setConfirmingClear(true)}
              >
                Cancella bozze e storico
              </button>
            )
          }
        />
        <DoctorRow
          outcome="ok"
          title={
            guideDismissed
              ? "Guida iniziale nascosta"
              : "Guida iniziale visibile in Nuova conversazione"
          }
          detail={
            guidePersisted
              ? "I tre passi «Per iniziare» in Nuova conversazione; la scelta è salvata solo su questo dispositivo."
              : "I tre passi «Per iniziare» in Nuova conversazione; il salvataggio sembra non disponibile, una nuova scelta potrebbe valere solo in questa sessione."
          }
          action={
            <button
              type="button"
              className="button button--ghost"
              onClick={() => {
                const next = !guideDismissed;
                const persisted = saveGuideDismissed(next);
                setGuidePersisted(persisted);
                setGuideDismissed(next);
                announceFeedback(
                  (next
                    ? "Guida iniziale nascosta."
                    : "Guida iniziale di nuovo visibile in Nuova conversazione.") +
                    (persisted
                      ? ""
                      : " Salvataggio non disponibile: vale solo in questa sessione."),
                );
              }}
            >
              {guideDismissed ? "Mostra la guida iniziale" : "Nascondi la guida iniziale"}
            </button>
          }
        />
        <DoctorRow
          outcome="ok"
          title="Backup delle preferenze su questo dispositivo"
          detail="Scarica o ripristina un file JSON con aspetto, conversazioni fissate, titoli rinominati e guida iniziale. Bozze, storico e chiavi non sono mai nel file; un file non valido non cambia nulla."
          action={
            <span className="doctor__backup">
              <button
                type="button"
                className="button button--ghost"
                data-backup="export"
                onClick={handleExportBackup}
              >
                Esporta preferenze
              </button>
              <button
                type="button"
                className="button button--ghost"
                data-backup="import-button"
                onClick={() =>
                  document.getElementById("doctor-backup-file")?.click()
                }
              >
                Importa preferenze
              </button>
              <input
                id="doctor-backup-file"
                data-backup="import"
                type="file"
                accept="application/json,.json"
                tabIndex={-1}
                aria-hidden="true"
                className="doctor__backup-file"
                onChange={(event) => {
                  const file = event.target.files?.[0];
                  // Azzera subito: reimportare lo stesso file deve
                  // scatenare di nuovo l'evento.
                  event.target.value = "";
                  if (file) void handleImportBackup(file);
                }}
              />
              {pendingImport ? (
                <span className="doctor__import-confirm">
                  <span>
                    Backup del{" "}
                    {(() => {
                      const date = new Date(pendingImport.exportedAt);
                      return Number.isNaN(date.getTime())
                        ? "giorno non dichiarato"
                        : new Intl.DateTimeFormat("it-IT", {
                            dateStyle: "medium",
                            timeStyle: "short",
                          }).format(date);
                    })()}
                    : sostituirà aspetto,{" "}
                    {pendingImport.pinnedIds.length}{" "}
                    {pendingImport.pinnedIds.length === 1
                      ? "conversazione fissata"
                      : "conversazioni fissate"}
                    , {Object.keys(pendingImport.conversationTitles).length}{" "}
                    {Object.keys(pendingImport.conversationTitles).length === 1
                      ? "titolo rinominato"
                      : "titoli rinominati"}{" "}
                    e guida iniziale. Nulla è ancora cambiato.
                  </span>
                  <button
                    type="button"
                    className="button button--ghost"
                    data-backup="import-confirm"
                    onClick={() => {
                      applyImportBackup(pendingImport);
                      document
                        .querySelector<HTMLElement>('[data-backup="import-button"]')
                        ?.focus();
                    }}
                  >
                    Sostituisci con il backup
                  </button>
                  <button
                    type="button"
                    className="button button--ghost"
                    data-backup="import-cancel"
                    autoFocus
                    onClick={() => {
                      setPendingImport(null);
                      announceFeedback(
                        "Importazione annullata: nulla è cambiato.",
                      );
                      document
                        .querySelector<HTMLElement>('[data-backup="import-button"]')
                        ?.focus();
                    }}
                  >
                    Annulla importazione
                  </button>
                </span>
              ) : null}
            </span>
          }
        />
      </ul>
      {drafts.length > 0 ? (
        <div className="doctor__drafts">
          <h3 className="doctor__drafts-title">Bozze di questa sessione</h3>
          <ul className="doctor__draft-list">
            {drafts.map((draft, draftIndex) => {
              const target = draftTarget(draft);
              const confirming = confirmingDraftKey === draft.key;
              return (
                <li className="doctor__draft" key={draft.key}>
                  <span className="doctor__draft-copy">
                    <span className="doctor__draft-label">{target.label}</span>
                    <span className="doctor__draft-preview">
                      {draft.preview}
                    </span>
                    <span className="doctor__draft-meta">
                      {formatGrouped(draft.chars)}{" "}
                      {draft.chars === 1 ? "carattere" : "caratteri"}, solo in
                      questa sessione
                      {target.unavailableReason
                        ? ` · ${target.unavailableReason}`
                        : ""}
                    </span>
                  </span>
                  <span className="doctor__draft-actions">
                    {target.href ? (
                      <a
                        className="button button--ghost"
                        href={target.href}
                        aria-label={`Apri bozza: ${target.label}`}
                      >
                        Apri
                      </a>
                    ) : (
                      <button
                        type="button"
                        className="button button--ghost"
                        disabled
                        title={target.unavailableReason}
                        aria-label={`Apri bozza: ${target.label} (non disponibile)`}
                      >
                        Apri
                      </button>
                    )}
                    {confirming ? (
                      <span
                        key="conferma-bozza"
                        className="doctor__confirm"
                        onKeyDown={(event) => {
                          if (
                            event.key !== "Escape" ||
                            event.nativeEvent.isComposing
                          )
                            return;
                          event.preventDefault();
                          setConfirmingDraftKey(null);
                          window.requestAnimationFrame(() =>
                            document
                              .getElementById(`doctor-draft-delete-${draftIndex}`)
                              ?.focus(),
                          );
                        }}
                      >
                        <button
                          type="button"
                          className="button button--ghost"
                          aria-label={`Conferma eliminazione bozza: ${target.label}`}
                          onClick={() => handleDeleteDraft(draft)}
                        >
                          Conferma eliminazione
                        </button>
                        <button
                          type="button"
                          className="button button--ghost"
                          autoFocus
                          onClick={() => {
                            setConfirmingDraftKey(null);
                            window.requestAnimationFrame(() =>
                              document
                                .getElementById(`doctor-draft-delete-${draftIndex}`)
                                ?.focus(),
                            );
                          }}
                        >
                          Annulla
                        </button>
                      </span>
                    ) : (
                      <button
                        key="elimina-bozza"
                        id={`doctor-draft-delete-${draftIndex}`}
                        type="button"
                        className="button button--ghost"
                        aria-label={`Elimina bozza: ${target.label}`}
                        onClick={() => setConfirmingDraftKey(draft.key)}
                      >
                        Elimina
                      </button>
                    )}
                  </span>
                </li>
              );
            })}
          </ul>
        </div>
      ) : null}
      <p className="doctor__feedback" id="doctor-feedback" role="status" tabIndex={-1}>
        <span key={feedback.nonce}>{feedback.text}</span>
      </p>
      <p className="doctor__note">
        Controlli su provider, chiavi e versione del server arriveranno con la
        diagnostica lato server, non ancora disponibile.
      </p>
    </section>
  );
}

export function SettingsView({ status, onRetry }: SettingsViewProps = {}) {
  const [prefs, setPrefs] = useState<DisplayPrefs>(() => loadDisplayPrefs());

  // Deep link #/settings/stato (slash /stato, palette): porta la sezione
  // Stato in vista e vi sposta il focus, così Tab e screen reader
  // ripartono da lì. Indietro verso #/settings/usage torna in cima.
  useEffect(() => {
    let previous = normalizeHashRoute(window.location.hash);
    function scrollToStatus() {
      const current = normalizeHashRoute(window.location.hash);
      if (current === "#/settings/stato") {
        document.getElementById("doctor-title")?.focus({ preventScroll: false });
      } else if (current === "#/settings/usage") {
        window.scrollTo(0, 0);
        // Su mobile scorre .workspace, non la finestra.
        document.getElementById("main-content")?.scrollTo?.(0, 0);
        // Indietro da Stato: il focus era nella sezione Stato, ora
        // fuori vista; lo si porta in cima senza rubarlo negli altri casi.
        if (previous === "#/settings/stato") {
          document
            .getElementById("main-content")
            ?.focus({ preventScroll: true });
        }
      }
      previous = current;
    }
    scrollToStatus();
    window.addEventListener("hashchange", scrollToStatus);
    return () => window.removeEventListener("hashchange", scrollToStatus);
  }, []);

  // Preferenze cambiate in un'altra scheda: allinea i controlli.
  useEffect(() => {
    function onStorage(event: StorageEvent) {
      if (event.key !== DISPLAY_PREFS_KEY && event.key !== null) return;
      // newValue anche con storage non scrivibile (import nella
      // stessa scheda): rileggere storage annullerebbe l'import.
      const next =
        event.key === null
          ? parseDisplayPrefs(null)
          : event.newValue !== null
            ? parseDisplayPrefs(event.newValue)
            : loadDisplayPrefs();
      syncDisplayPrefsCache(next);
      setPrefs(next);
    }
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, []);

  const updatePrefs = (next: DisplayPrefs, applyAll = false) => {
    // Applica solo i campi cambiati sopra le preferenze salvate: la
    // barra laterale (Ctrl/Cmd+B) e le scelte di un'altra scheda non
    // vengono sovrascritte dallo stato di montaggio. L'importazione di
    // un backup applica invece tutti i campi: un valore uguale allo
    // stato corrente ma diverso da quello salvato (storage bloccato o
    // altra scheda) non deve restare quello vecchio.
    // Storage non scrivibile: la base è lo stato di sessione, non i
    // default, altrimenti ogni scelta annulla la precedente.
    const merged = applyAll
      ? { ...next }
      : displayPrefsStorageWritable()
        ? { ...loadDisplayPrefs() }
        : { ...prefs };
    if (!applyAll) {
      (Object.keys(next) as Array<keyof DisplayPrefs>).forEach((key) => {
        if (next[key] !== prefs[key]) {
          (merged as Record<string, unknown>)[key] = next[key];
        }
      });
    }
    setPrefs(merged);
    return saveDisplayPrefs(merged);
  };

  return (
    <div className="settings-view">
      <header className="page-head">
        <div className="page-head__copy">
          <h1>Impostazioni</h1>
        </div>
      </header>

      <UsageSection status={status} onRetry={onRetry} />
      <DisplaySection prefs={prefs} update={updatePrefs} />
      <DoctorSection prefs={prefs} updatePrefs={updatePrefs} />
      <ShortcutsSection />
    </div>
  );
}
