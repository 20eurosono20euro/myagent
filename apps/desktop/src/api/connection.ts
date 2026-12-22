import { ApiProblemError } from "./problem";
import type { ApiClient } from "./client";
import type { components } from "./schema";

type Schemas = components["schemas"];

export type ConnectionHealth = Schemas["HealthResponse"];
export type ConnectionServerStatus = Schemas["StatusResponse"];

/** Stati della connessione al backend (docs/planning/04-ui.md §5 riga 3). */
export type ConnectionStatus = "disconnected" | "connecting" | "connected" | "reconnecting" | "error";

/** Etichette UI italiane canoniche per lo stato di connessione. */
export const CONNECTION_LABELS: Readonly<Record<ConnectionStatus, string>> = {
  disconnected: "Non collegato",
  connecting: "Collegamento…",
  connected: "Collegato",
  reconnecting: "Riconnessione…",
  error: "Errore di connessione",
};

export function connectionLabel(status: ConnectionStatus): string {
  return CONNECTION_LABELS[status];
}

export interface ConnectionSnapshot {
  status: ConnectionStatus;
  label: string;
  /** Risposta di `GET /health` (pubblica) se il server è raggiungibile. */
  health: ConnectionHealth | null;
  /** Risposta di `GET /status` (autenticata) solo quando `status=connected`. */
  server: ConnectionServerStatus | null;
  /**
   * Ultimo errore (ApiProblemError / ApiNetworkError / ApiTimeoutError / …).
   * `null` per `disconnected` (anche quando manca la sessione: 401 su /status).
   */
  error: Error | null;
  /** True solo con `/health` e `/status` riusciti (sessione valida). */
  authenticated: boolean;
  /** Timestamp ms dell'ultimo check concluso (null prima del primo check). */
  lastCheckedAt: number | null;
}

export interface ConnectionMonitorOptions {
  client: ApiClient;
  /** Timeout per singola chiamata `/health` o `/status` (default del client). */
  timeoutMs?: number;
}

interface SnapshotPatch {
  status: ConnectionStatus;
  health: ConnectionHealth | null;
  server: ConnectionServerStatus | null;
  error: Error | null;
  authenticated: boolean;
  lastCheckedAt: number | null;
}

function toError(value: unknown): Error {
  if (value instanceof Error) {
    return value;
  }
  return new Error(typeof value === "string" ? value : "Errore sconosciuto.");
}

/**
 * Macchina a stati della connessione reale al backend.
 *
 * `check()` esegue `GET /health` (senza auth) e poi `GET /status` (con auth)
 * sul listener operatore; non simula mai il collegamento:
 * - stato iniziale `disconnected` ("Non collegato");
 * - prima verifica → `connecting`; da `connected`/`reconnecting` → `reconnecting`;
 * - `/health` ok + `/status` ok → `connected` ("Collegato");
 * - `/health` ok + `/status` 401 → `disconnected` (nessuna sessione valida);
 * - qualsiasi altro errore (rete, timeout, 403, 5xx, risposta invalida) → `error`.
 *
 * `check()` non lancia: risolve sempre con lo snapshot risultante. Chiamate
 * concorrenti condividono lo stesso check; `markDisconnected()` invalida un
 * check in volo (es. dopo logout).
 */
export class ConnectionMonitor {
  private readonly client: ApiClient;
  private readonly timeoutMs: number | undefined;
  private readonly listeners = new Set<(snapshot: ConnectionSnapshot) => void>();
  private snapshot: ConnectionSnapshot = {
    status: "disconnected",
    label: CONNECTION_LABELS.disconnected,
    health: null,
    server: null,
    error: null,
    authenticated: false,
    lastCheckedAt: null,
  };
  private inFlight: Promise<ConnectionSnapshot> | null = null;
  private generation = 0;

  constructor(options: ConnectionMonitorOptions) {
    this.client = options.client;
    this.timeoutMs = options.timeoutMs;
  }

  get state(): ConnectionSnapshot {
    return this.snapshot;
  }

  getState(): ConnectionSnapshot {
    return this.snapshot;
  }

  subscribe(listener: (snapshot: ConnectionSnapshot) => void): () => void {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  }

  /** Forza lo stato "Non collegato" (es. dopo logout) e invalida check in volo. */
  markDisconnected(): void {
    this.generation += 1;
    this.inFlight = null;
    this.emit({
      status: "disconnected",
      health: null,
      server: null,
      error: null,
      authenticated: false,
      lastCheckedAt: this.snapshot.lastCheckedAt,
    });
  }

  /** Verifica `/health` poi `/status`; risolve sempre con lo snapshot corrente. */
  check(): Promise<ConnectionSnapshot> {
    if (this.inFlight !== null) {
      return this.inFlight;
    }
    const run = this.performCheck();
    this.inFlight = run;
    void run.then(
      () => {
        if (this.inFlight === run) {
          this.inFlight = null;
        }
      },
      () => {
        if (this.inFlight === run) {
          this.inFlight = null;
        }
      },
    );
    return run;
  }

  private async performCheck(): Promise<ConnectionSnapshot> {
    const generation = this.generation;
    const previous = this.snapshot.status;
    const checking: ConnectionStatus =
      previous === "connected" || previous === "reconnecting" ? "reconnecting" : "connecting";
    this.emit({
      status: checking,
      health: this.snapshot.health,
      server: this.snapshot.server,
      error: null,
      authenticated: false,
      lastCheckedAt: this.snapshot.lastCheckedAt,
    });

    let health: ConnectionHealth;
    try {
      health = await this.client.operator.get<ConnectionHealth>("/health", {
        auth: false,
        timeoutMs: this.timeoutMs,
      });
    } catch (error) {
      if (this.generation !== generation) {
        return this.snapshot;
      }
      return this.emit({
        status: "error",
        health: null,
        server: null,
        error: toError(error),
        authenticated: false,
        lastCheckedAt: Date.now(),
      });
    }
    if (this.generation !== generation) {
      return this.snapshot;
    }

    let server: ConnectionServerStatus;
    try {
      server = await this.client.operator.get<ConnectionServerStatus>("/status", {
        auth: true,
        timeoutMs: this.timeoutMs,
      });
    } catch (error) {
      if (this.generation !== generation) {
        return this.snapshot;
      }
      if (error instanceof ApiProblemError && error.status === 401) {
        // Backend raggiungibile ma nessuna sessione valida: "Non collegato".
        return this.emit({
          status: "disconnected",
          health,
          server: null,
          error: null,
          authenticated: false,
          lastCheckedAt: Date.now(),
        });
      }
      return this.emit({
        status: "error",
        health,
        server: null,
        error: toError(error),
        authenticated: false,
        lastCheckedAt: Date.now(),
      });
    }
    if (this.generation !== generation) {
      return this.snapshot;
    }
    return this.emit({
      status: "connected",
      health,
      server,
      error: null,
      authenticated: true,
      lastCheckedAt: Date.now(),
    });
  }

  private emit(patch: SnapshotPatch): ConnectionSnapshot {
    const snapshot: ConnectionSnapshot = { ...patch, label: CONNECTION_LABELS[patch.status] };
    this.snapshot = snapshot;
    for (const listener of [...this.listeners]) {
      listener(snapshot);
    }
    return snapshot;
  }
}

export function createConnectionMonitor(options: ConnectionMonitorOptions): ConnectionMonitor {
  return new ConnectionMonitor(options);
}
