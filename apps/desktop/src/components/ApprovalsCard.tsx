import { useEffect, useRef } from "react";
import type { ApprovalPreview } from "../preview/dashboard";

export type ApprovalDecision = "pending" | "approved" | "rejected";

interface ApprovalsCardProps {
  approval: ApprovalPreview;
  decision: ApprovalDecision;
  onDecision: (decision: Exclude<ApprovalDecision, "pending">) => void;
}

export function ApprovalsCard({ approval, decision, onDecision }: ApprovalsCardProps) {
  const resultRef = useRef<HTMLParagraphElement>(null);

  useEffect(() => {
    if (decision !== "pending") {
      resultRef.current?.focus();
    }
  }, [decision]);

  return (
    <section className="panel approvals-panel" aria-labelledby="approvals-title">
      <header className="panel__head">
        <h2 id="approvals-title">Da approvare</h2>
      </header>

      {decision === "pending" ? (
        <div className="approval">
          <p className="approval__request">
            <strong className="approval__agent">{approval.agent}</strong>{" "}
            <span className="approval__action">{approval.action}</span>
          </p>

          <code className="approval__command">{approval.command}</code>

          <div className="approval__footer">
            <span className="approval__risk">{approval.risk}</span>
            <div className="approval__actions">
              <button
                type="button"
                className="button button--ghost button--sm"
                onClick={() => onDecision("rejected")}
              >
                Rifiuta
              </button>
              <button
                type="button"
                className="button button--primary button--sm"
                onClick={() => onDecision("approved")}
              >
                Approva
              </button>
            </div>
          </div>
        </div>
      ) : (
        <p
          ref={resultRef}
          tabIndex={-1}
          className={`approval-result approval-result--${decision}`}
          role="status"
        >
          Decisione di esempio registrata · nessun comando eseguito.
        </p>
      )}
    </section>
  );
}
