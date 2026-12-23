/**
 * Stato di scorrimento del thread (pattern Hermes/DeepSeek «torna
 * all'ultimo messaggio»): il pulsante compare solo quando l'utente si è
 * allontanato dal fondo oltre una soglia, così non lampeggia per pochi
 * pixel e non copre l'ultimo messaggio a riposo.
 */
export const SCROLL_BOTTOM_THRESHOLD_PX = 240;

/** Sotto questa altezza visibile la pillola coprirebbe quasi tutto il
 * thread (finestre molto basse): meglio non mostrarla, lo scroll da
 * tastiera/touch resta disponibile. */
export const SCROLL_BOTTOM_MIN_THREAD_PX = 160;

export interface ThreadScrollMetrics {
  scrollTop: number;
  clientHeight: number;
  scrollHeight: number;
}

/** Distanza dal fondo in pixel, mai negativa (overscroll elastico). */
export function distanceFromBottom(metrics: ThreadScrollMetrics): number {
  const distance =
    metrics.scrollHeight - metrics.clientHeight - metrics.scrollTop;
  return Number.isFinite(distance) ? Math.max(0, distance) : 0;
}

export function shouldShowScrollToBottom(
  metrics: ThreadScrollMetrics,
): boolean {
  // Thread più corto della vista: niente da scorrere, niente pulsante.
  if (metrics.scrollHeight <= metrics.clientHeight) return false;
  if (metrics.clientHeight < SCROLL_BOTTOM_MIN_THREAD_PX) return false;
  return distanceFromBottom(metrics) > SCROLL_BOTTOM_THRESHOLD_PX;
}
