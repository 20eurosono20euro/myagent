import { ChartColumn } from "lucide-react";
import { UsageSection } from "./UsageSection";

const plannedSections = ["Generale", "Autonomia", "Notifiche", "Server"];

export function SettingsView() {
  return (
    <div className="settings-view">
      <header className="page-head">
        <div className="page-head__copy">
          <h1>Impostazioni</h1>
          <p>Preferenze e consumi del workspace.</p>
        </div>
      </header>

      <div className="settings-nav">
        <nav className="settings-tabs" aria-label="Sezioni delle impostazioni">
          <span className="settings-tab is-active" aria-current="page">
            <ChartColumn size={14} strokeWidth={1.8} aria-hidden="true" />
            <span>Utilizzo</span>
          </span>
        </nav>
        <p className="settings-nav__soon">
          In arrivo: {plannedSections.join(", ")}
        </p>
      </div>

      <UsageSection />
    </div>
  );
}
