import { useEffect, useRef } from "react";
import type { MouseEvent } from "react";
import { routes } from "../config/navigation";
import { conversations } from "../preview/conversations";
import { useDataSource } from "../state/DataSourceProvider";
import { conversationsStatusLabel } from "../state/statusBar";

interface StatusBarProps {
  /** Nome della vista corrente, come annunciato da <main>. */
  viewLabel: string;
  /**
   * La connessione sta già nella sidebar espansa (e nella barra mobile):
   * qui compare solo a sidebar compressa, dove sarebbe altrimenti nascosta.
   * Niente duplicati nel DOM.
   */
  showConnection: boolean;
  /** Anteprima modale aperta: barra inerte come il resto. */
  inert?: boolean;
  onNavigate: (hash: string) => void;
  onOpenPalette: () => void;
}

/**
 * Barra di stato inferiore (pattern Hermes, riscritto): connessione,
 * conversazioni disponibili e vista corrente, sempre visibili anche con
 * sidebar compressa o pagina lunga. Ogni elemento cliccabile porta a una
 * vista reale; modello/contesto/costi/approvazioni arriveranno solo con
 * dati dichiarati dal backend, mai stimati qui.
 */
export function StatusBar({ viewLabel, showConnection, inert = false, onNavigate, onOpenPalette }: StatusBarProps) {
  const { connection, connectionLabel, exampleMode, source } = useDataSource();
  const barRef = useRef<HTMLElement>(null);

  // La barra può andare a capo (finestra stretta, testo grande): la sua
  // altezza reale va in una variabile CSS, così la chat non presuppone
  // 41px e il composer non finisce sotto la piega.
  useEffect(() => {
    const bar = barRef.current;
    if (!bar) return;
    const publish = () => {
      document.documentElement.style.setProperty(
        "--status-bar-height",
        `${bar.offsetHeight}px`,
      );
    };
    publish();
    const observer =
      "ResizeObserver" in window ? new ResizeObserver(publish) : null;
    observer?.observe(bar);
    window.addEventListener("resize", publish);
    return () => {
      observer?.disconnect();
      window.removeEventListener("resize", publish);
      document.documentElement.style.removeProperty("--status-bar-height");
    };
  }, []);
  const isApplePlatform = /Mac|iPhone|iPad|iPod/.test(navigator.platform ?? "");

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

  const countLabel = conversationsStatusLabel(
    source,
    // Live senza lettura dal server: conteggio ignoto (null), non zero.
    exampleMode ? conversations.length : source === "live" ? null : 0,
  );

  return (
    <footer ref={barRef} className="status-bar" aria-label="Stato" inert={inert}>
      {showConnection ? (
      <a
        href={routes.providers}
        className="status-bar__item status-bar__link status-bar__connection"
        aria-label={`Connessione: ${connectionLabel}. Apri Provider e chiavi`}
        title="Apri Provider e chiavi"
        onClick={(event) => handleNavClick(event, routes.providers)}
      >
        <span
          className={`sidebar__status-dot sidebar__status-dot--${connection}`}
          aria-hidden="true"
        />
        <span>{connectionLabel}</span>
      </a>
      ) : null}

      {showConnection && exampleMode ? (
        // A sidebar compressa il marker «Modalità esempio» è solo per
        // screen reader: il chip visibile dice che anche provider e
        // utilizzo mostrati sono inventati, non solo le conversazioni.
        <span className="status-bar__item status-bar__example">
          Esempi attivi: dati inventati
        </span>
      ) : null}

      {exampleMode ? (
        <a
          href={routes.conversations}
          className="status-bar__item status-bar__link status-bar__count"
          title="Apri le conversazioni"
          onClick={(event) => handleNavClick(event, routes.conversations)}
        >
          {countLabel}
        </a>
      ) : (
        <span className="status-bar__item status-bar__count">{countLabel}</span>
      )}

      <span className="status-bar__item status-bar__view">Vista: {viewLabel}</span>

      <span className="status-bar__spacer" />

      <a
        href={routes.settingsStatus}
        className="status-bar__item status-bar__link"
        title="Apri Stato e diagnostica"
        onClick={(event) => handleNavClick(event, routes.settingsStatus)}
      >
        Stato
      </a>
      <button
        type="button"
        className="status-bar__item status-bar__link status-bar__search"
        onClick={onOpenPalette}
        aria-label="Apri comandi e ricerca"
        aria-keyshortcuts="Control+K Meta+K"
        title="Apri comandi e ricerca"
      >
        Comandi <kbd>{isApplePlatform ? "⌘ K" : "Ctrl K"}</kbd>
      </button>
    </footer>
  );
}
