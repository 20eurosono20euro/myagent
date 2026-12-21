import { UsageSection } from "./UsageSection";

export function SettingsView() {
  return (
    <div className="settings-view">
      <header className="page-head">
        <div className="page-head__copy">
          <h1>Impostazioni</h1>
        </div>
      </header>

      <UsageSection />

      <p className="settings-view__soon">Altre sezioni in arrivo.</p>
    </div>
  );
}
