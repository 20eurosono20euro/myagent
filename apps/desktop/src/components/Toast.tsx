import { useEffect, useState } from "react";
import { Info, X } from "lucide-react";

export interface ToastMessage {
  id: number;
  message: string;
}

interface ToastProps {
  toast: ToastMessage | null;
  onDismiss: () => void;
  raised?: boolean;
}

export function Toast({ toast, onDismiss, raised = false }: ToastProps) {
  const [paused, setPaused] = useState(false);

  useEffect(() => {
    if (!toast || paused) return;
    const timer = window.setTimeout(onDismiss, 6000);
    return () => window.clearTimeout(timer);
  }, [onDismiss, paused, toast]);

  return (
    <div
      className={`toast-region${raised ? " toast-region--raised" : ""}`}
      role="status"
      aria-live="polite"
      aria-atomic="true"
    >
      {toast ? (
        <div
          className="toast"
          key={toast.id}
          onMouseEnter={() => setPaused(true)}
          onMouseLeave={() => setPaused(false)}
          onFocus={() => setPaused(true)}
          onBlur={() => setPaused(false)}
        >
          <span className="toast__icon" aria-hidden="true">
            <Info size={15} strokeWidth={1.8} />
          </span>
          <span className="toast__content">{toast.message}</span>
          <button
            type="button"
            className="toast__close"
            onClick={onDismiss}
            aria-label="Chiudi la notifica"
          >
            <X size={14} strokeWidth={1.8} aria-hidden="true" />
          </button>
        </div>
      ) : null}
    </div>
  );
}
