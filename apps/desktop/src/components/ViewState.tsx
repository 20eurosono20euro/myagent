import { useId } from "react";
import type { ReactNode } from "react";
import { CloudOff, Inbox, LoaderCircle, ShieldAlert, TriangleAlert } from "lucide-react";
import type { LucideIcon } from "lucide-react";

export type ViewStateKind = "empty" | "loading" | "error" | "offline" | "permission";

/**
 * Stati di vista preparati per il collegamento al backend (B1/B2):
 * "ready" lascia il contenuto normale, gli altri mostrano un pannello con
 * causa e (dove ha senso) un'azione. Nessuno di questi stati finge dati.
 */
export type ViewStatus = "ready" | Exclude<ViewStateKind, "empty">;

const stateIcons: Record<ViewStateKind, LucideIcon> = {
  empty: Inbox,
  loading: LoaderCircle,
  error: TriangleAlert,
  offline: CloudOff,
  permission: ShieldAlert,
};

const stateRoles: Record<ViewStateKind, "status" | "alert" | undefined> = {
  empty: undefined,
  loading: "status",
  error: "alert",
  offline: "status",
  permission: "alert",
};

export interface ViewStateProps {
  kind: ViewStateKind;
  title: string;
  /** Perché la vista è in questo stato (la causa, non solo il sintomo). */
  cause: ReactNode;
  /** Prossima azione concreta (pulsante o link), se esiste. */
  action?: ReactNode;
  hint?: ReactNode;
}

export function ViewState({ kind, title, cause, action, hint }: ViewStateProps) {
  const titleId = useId();
  const Icon = stateIcons[kind];
  return (
    <section
      className={`view-state view-state--${kind}`}
      aria-labelledby={titleId}
    >
      <span className="view-state__icon" aria-hidden="true">
        <Icon size={18} strokeWidth={1.75} />
      </span>
      <div className="view-state__copy">
        {/* Live region solo sul testo: titolo e azione restano fuori,
            altrimenti l'annuncio include il pulsante e la sezione
            perde la sua semantica. */}
        <div role={stateRoles[kind]}>
          <h2 className="view-state__title" id={titleId}>
            {title}
          </h2>
          <p className="view-state__cause">{cause}</p>
        </div>
        {hint ? <p className="view-state__hint">{hint}</p> : null}
        {action ? <div className="view-state__action">{action}</div> : null}
      </div>
    </section>
  );
}

const preparedCopy: Record<
  Exclude<ViewStatus, "ready">,
  { kind: Exclude<ViewStateKind, "empty">; title: string; cause: string }
> = {
  loading: {
    kind: "loading",
    title: "Caricamento in corso",
    cause: "Sto chiedendo i dati al server locale.",
  },
  error: {
    kind: "error",
    title: "Non è stato possibile caricare i dati",
    cause: "Il server locale ha risposto con un errore. Riprova.",
  },
  offline: {
    kind: "offline",
    title: "Server non raggiungibile",
    cause: "mYagent non riesce a contattare il server locale. Controlla che sia avviato e riprova.",
  },
  permission: {
    kind: "permission",
    title: "Permesso negato",
    cause: "Questa sessione non ha i permessi necessari per vedere questi dati.",
  },
};

export interface PreparedViewStateProps {
  status: Exclude<ViewStatus, "ready">;
  onRetry?: () => void;
}

/** Pannello per loading/errore/offline/permesso negato, pronto per B1/B2. */
export function PreparedViewState({ status, onRetry }: PreparedViewStateProps) {
  const copy = preparedCopy[status];
  const retryable = status === "error" || status === "offline";
  const action =
    retryable && onRetry ? (
      <button type="button" className="button button--ghost" onClick={onRetry}>
        Riprova
      </button>
    ) : undefined;
  return <ViewState kind={copy.kind} title={copy.title} cause={copy.cause} action={action} />;
}
