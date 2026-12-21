/**
 * Fixture ONLY for the static UI preview (Fase 3).
 *
 * Nothing in this file talks to a model, a provider, a shell or myagentd.
 * The UI surfaces an "Anteprima · dati demo" indicator and every action that
 * cannot reach a backend states so explicitly.
 */

export type RunTone = "active" | "waiting" | "queued";

export interface RunPreview {
  id: string;
  title: string;
  context: string;
  status: string;
  tone: RunTone;
}

export const runs: RunPreview[] = [
  {
    id: "security-review",
    title: "Revisione sicurezza del provider pool",
    context: "Revisione codice · 4 agenti · progetto myagent-core",
    status: "In esecuzione",
    tone: "active",
  },
  {
    id: "android-client",
    title: "Integrazione client Android",
    context: "Funzionalità · 2 agenti · progetto mYagent app",
    status: "In esecuzione",
    tone: "active",
  },
  {
    id: "license-audit",
    title: "Audit licenze dipendenze",
    context: "Ricerca · 3 agenti · progetto myagent-core",
    status: "In coda",
    tone: "queued",
  },
];

export interface RuntimePreview {
  status: string;
}

export interface ApprovalPreview {
  agent: string;
  action: string;
  command: string;
  risk: string;
}

export const runtime: RuntimePreview = {
  status: "Anteprima locale",
};

export const approval: ApprovalPreview = {
  agent: "Developer · Team Core",
  action: "chiede di eseguire un comando shell",
  command: "pnpm test --filter auth && pnpm lint",
  risk: "Rischio medio",
};
