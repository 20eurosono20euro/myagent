import { Check, Clock3, ShieldAlert, ShieldCheck, Terminal, X } from "lucide-react";
import type { ApprovalPreview } from "../preview/dashboard";

export type ApprovalDecision = "pending" | "approved" | "rejected";

interface ApprovalsCardProps {
  approval: ApprovalPreview;
  decision: ApprovalDecision;
  onDecision: (decision: Exclude<ApprovalDecision, "pending">) => void;
}

export function ApprovalsCard({ approval, decision, onDecision }: ApprovalsCardProps) {
  return (
    <section className="panel approvals-panel" aria-labelledby="approvals-title">
      <header className="panel__head">
        <div>
          <span className="panel__eyebrow">Sicurezza</span>
          <h2 id="approvals-title">Approvazioni</h2>
        </div>
        {decision === "pending" ? (
          <span className="count-badge" aria-label="1 richiesta in attesa">
            1 in attesa
          </span>
        ) : (
          <span className="soft-badge">
            <Check size={11} strokeWidth={2.2} aria-hidden="true" /> gestita
          </span>
        )}
      </header>

      {decision === "pending" ? (
        <div className="approval">
          <div className="approval__owner">
            <span className="avatar avatar--sm avatar--violet" aria-hidden="true">
              D
            </span>
            <div>
              <strong>{approval.agent}</strong>
              <span>Richiede il tuo consenso</span>
            </div>
            <span className="soft-badge">demo</span>
            <ShieldAlert size={16} strokeWidth={1.7} aria-hidden="true" />
          </div>

          <span className="approval__action">{approval.action}</span>
          <code className="approval__command">
            <Terminal size={13} strokeWidth={1.8} aria-hidden="true" />
            <span>{approval.command}</span>
          </code>

          <div className="approval__meta">
            <span className="risk-chip">{approval.risk}</span>
            <span className="approval__expiry">
              <Clock3 size={12} strokeWidth={1.8} aria-hidden="true" />
              scade alle {approval.expires}
            </span>
          </div>

          <div className="approval__actions">
            <button
              type="button"
              className="button button--ghost button--sm"
              onClick={() => onDecision("rejected")}
            >
              <X size={14} strokeWidth={2} aria-hidden="true" />
              Rifiuta
            </button>
            <button
              type="button"
              className="button button--primary button--sm"
              onClick={() => onDecision("approved")}
            >
              <Check size={14} strokeWidth={2.2} aria-hidden="true" />
              Approva
            </button>
          </div>
        </div>
      ) : (
        <div className={`approval-result approval-result--${decision}`}>
          <span className="approval-result__icon" aria-hidden="true">
            {decision === "approved" ? (
              <Check size={17} strokeWidth={2.2} />
            ) : (
              <X size={17} strokeWidth={2.2} />
            )}
          </span>
          <div>
            <strong>
              {decision === "approved"
                ? "Approvazione registrata (solo UI)"
                : "Richiesta rifiutata (solo UI)"}
            </strong>
            <span>Anteprima locale: nessun comando è stato eseguito.</span>
          </div>
        </div>
      )}

      <footer className="approval-policy">
        <ShieldCheck size={13} strokeWidth={1.8} aria-hidden="true" />
        <span>Policy attiva: conferma per comandi shell e scritture fuori progetto.</span>
      </footer>
    </section>
  );
}
