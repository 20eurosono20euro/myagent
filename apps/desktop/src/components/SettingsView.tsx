import type { LucideIcon } from "lucide-react";
import {
  Bell,
  ChartColumn,
  KeyRound,
  Server,
  ShieldCheck,
  SlidersHorizontal,
} from "lucide-react";
import { UsageSection } from "./UsageSection";

interface SettingsViewProps {
  onPlanned: (label: string) => void;
}

interface SettingsTab {
  id: string;
  label: string;
  icon: LucideIcon;
  available: boolean;
}

const settingsTabs: SettingsTab[] = [
  { id: "general", label: "Generale", icon: SlidersHorizontal, available: false },
  { id: "usage", label: "Usage", icon: ChartColumn, available: true },
  { id: "autonomy", label: "Autonomia", icon: ShieldCheck, available: false },
  { id: "providers", label: "Provider", icon: KeyRound, available: false },
  { id: "notifications", label: "Notifiche", icon: Bell, available: false },
  { id: "server", label: "Server", icon: Server, available: false },
];

export function SettingsView({ onPlanned }: SettingsViewProps) {
  return (
    <div className="settings-view">
      <header className="page-head">
        <div className="page-head__copy">
          <span className="page-head__eyebrow">Impostazioni</span>
          <h1>Impostazioni</h1>
          <p>Preferenze, autonomia degli agenti e controllo dei consumi del workspace.</p>
        </div>
        <div className="page-head__actions">
          <span className="settings-preview-note">
            <span className="status-dot status-dot--amber" aria-hidden="true" />
            Altre sezioni in arrivo
          </span>
        </div>
      </header>

      <nav className="settings-tabs" aria-label="Sezioni delle impostazioni">
        {settingsTabs.map((tab) => {
          const Icon = tab.icon;
          const active = tab.id === "usage";
          return (
            <button
              key={tab.id}
              type="button"
              className={`settings-tab${active ? " is-active" : ""}`}
              aria-current={active ? "page" : undefined}
              aria-label={tab.available ? tab.label : `${tab.label} (pianificata)`}
              title={
                tab.available ? undefined : "Sezione pianificata per una fase successiva"
              }
              onClick={() => {
                if (!tab.available) onPlanned(tab.label);
              }}
            >
              <Icon size={15} strokeWidth={1.8} aria-hidden="true" />
              <span>{tab.label}</span>
            </button>
          );
        })}
      </nav>

      <UsageSection />
    </div>
  );
}
