import {
  demoProviders,
  keyStateLabels,
  strategyLabels,
  type ProviderHealth,
  type ProviderKeyPreview,
  type ProviderKeyState,
} from "../preview/providers";

interface ProviderViewProps {
  /** Kept for the App contract: the screen is read-only and emits no notices. */
  onNotice?: (message: string) => void;
}

type DotTone = "mint" | "amber" | "rose";

const providerStateLabels: Record<ProviderHealth, string> = {
  healthy: "Operativo",
  degraded: "Parzialmente operativo",
};

const providerStateTones: Record<ProviderHealth, DotTone> = {
  healthy: "mint",
  degraded: "amber",
};

const keyStateTones: Record<ProviderKeyState, DotTone> = {
  healthy: "mint",
  cooldown: "amber",
  quarantined: "rose",
};

function formatUsd(value: number): string {
  return `${value.toLocaleString("it-IT", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })} $`;
}

function keyBudget(key: ProviderKeyPreview): string {
  if (key.budgetUsd <= 0) return "nessun tetto di spesa";
  return `${formatUsd(key.spentUsd)} / ${formatUsd(key.budgetUsd)}`;
}

export function ProviderView(_props: ProviderViewProps) {
  return (
    <div className="providers-view">
      <header className="page-head providers-head">
        <div className="page-head__copy">
          <h1>Provider &amp; chiavi</h1>
          <p>
            Ogni provider raccoglie le proprie chiavi, con lo stato e la spesa di
            ognuna. Una chiave resta dentro il provider a cui appartiene.
          </p>
        </div>
      </header>

      <p className="providers-note" role="note">
        Anteprima · dati di esempio; la gestione reale non è collegata.
      </p>

      <div className="provider-grid">
        {demoProviders.map((provider) => {
          const stateTone = providerStateTones[provider.state];
          const titleId = `provider-${provider.id}-title`;
          const keysId = `provider-${provider.id}-keys`;

          return (
            <article key={provider.id} className="provider-card" aria-labelledby={titleId}>
              <header className="provider-card__head">
                <div className="provider-card__title-row">
                  <h2 id={titleId}>{provider.name}</h2>
                  <span className="provider-state">
                    <span
                      className={`provider-dot provider-dot--${stateTone}`}
                      aria-hidden="true"
                    />
                    {providerStateLabels[provider.state]}
                  </span>
                </div>
                <p className="provider-card__specs">
                  <code>{provider.adapter}</code>
                  <span className="provider-specs__sep" aria-hidden="true">
                    ·
                  </span>
                  <code>{provider.endpoint}</code>
                  <span className="provider-specs__sep" aria-hidden="true">
                    ·
                  </span>
                  <span>strategia {strategyLabels[provider.strategy]}</span>
                </p>
              </header>

              {provider.stateNote ? (
                <p className="provider-card__state-note">{provider.stateNote}</p>
              ) : null}

              <p className="provider-budget">
                {provider.local ? (
                  <span>Nessun costo API: l’inferenza resta su questa macchina.</span>
                ) : (
                  <>
                    <span className="provider-budget__label">
                      Budget · {provider.cycleLabel}
                    </span>
                    <span className="provider-budget__value">
                      {formatUsd(provider.spentUsd)} / {formatUsd(provider.budgetUsd)}
                    </span>
                  </>
                )}
              </p>

              <div className="provider-keys">
                <h3 id={keysId}>Chiavi · {provider.keys.length}</h3>
                <ul className="provider-key-list" aria-labelledby={keysId}>
                  {provider.keys.map((key) => {
                    const isHealthy = key.state === "healthy";
                    const keyTone = keyStateTones[key.state];

                    return (
                      <li key={key.id} className="provider-key">
                        <span className="provider-key__label">{key.label}</span>
                        <code className="provider-key__mask">{key.masked}</code>
                        <span className="provider-key__meta">
                          priorità {key.priority} · peso {key.weight}
                        </span>
                        <span className="provider-key__budget">{keyBudget(key)}</span>
                        <span className="provider-key__used">usata {key.lastUsed}</span>
                        {isHealthy ? null : (
                          <span
                            className={`provider-key__state provider-key__state--${keyTone}`}
                          >
                            <span
                              className={`provider-dot provider-dot--${keyTone}`}
                              aria-hidden="true"
                            />
                            <span>
                              {keyStateLabels[key.state]}
                              {key.stateNote ? ` · ${key.stateNote}` : ""}
                            </span>
                          </span>
                        )}
                      </li>
                    );
                  })}
                </ul>
              </div>

              <p className="provider-note">{provider.quotaNote}</p>
            </article>
          );
        })}
      </div>
    </div>
  );
}
