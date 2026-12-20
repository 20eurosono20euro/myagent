import type { CSSProperties } from "react";
import type { AgentPreview } from "../preview/dashboard";
import { tintStyle } from "../lib/style";

interface TeamOrbitProps {
  agents: AgentPreview[];
}

function nodeStyle(agent: AgentPreview): CSSProperties {
  return {
    "--x": `${agent.x}%`,
    "--y": `${agent.y}%`,
  } as CSSProperties;
}

export function TeamOrbit({ agents }: TeamOrbitProps) {
  const coordinator = agents.find((agent) => agent.id === "coordinator") ?? agents[0];
  const active = agents.filter((agent) => agent.state === "active").length;
  const done = agents.filter((agent) => agent.state === "done").length;
  const waiting = agents.filter((agent) => agent.state === "waiting").length;

  if (!coordinator) return null;

  return (
    <section className="panel orbit-panel" aria-labelledby="team-title">
      <header className="panel__head">
        <div>
          <span className="panel__eyebrow">Team</span>
          <h2 id="team-title">In azione</h2>
        </div>
        <span className="panel__meta">Team Core · {agents.length} agenti</span>
      </header>

      <div
        className="team-orbit"
        role="group"
        aria-label="Mappa degli agenti del Team Core"
      >
        <svg
          className="team-orbit__links"
          viewBox="0 0 100 100"
          preserveAspectRatio="none"
          aria-hidden="true"
        >
          {agents
            .filter((agent) => agent.id !== coordinator.id)
            .map((agent) => (
              <line
                key={agent.id}
                x1={coordinator.x}
                y1={coordinator.y}
                x2={agent.x}
                y2={agent.y}
                className={`team-orbit__link team-orbit__link--${agent.state}`}
                vectorEffect="non-scaling-stroke"
              />
            ))}
          <circle
            cx={coordinator.x}
            cy={coordinator.y}
            r="19"
            className="team-orbit__ring"
            vectorEffect="non-scaling-stroke"
          />
        </svg>

        {agents.map((agent) => (
          <div
            key={agent.id}
            className={`orbit-node orbit-node--${agent.state}${
              agent.id === "coordinator" ? " orbit-node--lead" : ""
            }`}
            style={nodeStyle(agent)}
          >
            <span className="orbit-node__avatar" style={tintStyle(agent.tint)} aria-hidden="true">
              {agent.initial}
              <span className="orbit-node__pulse" />
            </span>
            <span className="orbit-node__copy">
              <span className="orbit-node__role">{agent.role}</span>
              <span className="orbit-node__state">{agent.stateLabel}</span>
            </span>
          </div>
        ))}
      </div>

      <footer className="orbit-footer">
        <span className="orbit-footer__legend">
          <span className="legend-dot legend-dot--active" /> {active} attivi
          <span className="legend-dot legend-dot--done" /> {done} completati
          <span className="legend-dot legend-dot--waiting" /> {waiting} in attesa
        </span>
        <span className="orbit-footer__budget">
          <span>Budget team</span>
          <span
            className="progress progress--tiny"
            role="progressbar"
            aria-label="Budget del team utilizzato"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={58}
            style={{ "--progress": "58%" } as CSSProperties}
          >
            <span className="progress__fill" />
          </span>
          <strong>58%</strong>
        </span>
      </footer>
    </section>
  );
}
