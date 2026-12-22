import {
  demoProviders,
  keyStateLabels,
  providerStateLabels,
  strategyLabels,
  type ProviderHealth,
  type ProviderKeyPreview,
  type ProviderKeyState,
} from "../preview/providers";
import { useDataSource } from "../state/DataSourceProvider";
import { PreparedViewState, ViewState, type ViewStatus } from "./ViewState";

type DotTone = "mint" | "amber" | "rose";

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

function keySpend(key: ProviderKeyPreview): string {
  if (key.budgetUsd <= 0) return "Nessun costo";
  return `${formatUsd(key.spentUsd)} / ${formatUsd(key.budgetUsd)}`;
}

export interface ProviderViewProps {
  status?: ViewStatus;
  onRetry?: () => void;
}

export function ProviderView({ status = "ready", onRetry }: ProviderViewProps = {}) {
  const { exampleMode, setExampleMode } = useDataSource();

  return (
    <div className="providers-view">
      <header className="providers-head">
        <h1>Provider e chiavi</h1>
        <p className="providers-intro">
          I servizi che mYagent può usare, con le loro chiavi.
        </p>
      </header>

      {status !== "ready" ? (
        <PreparedViewState status={status} onRetry={onRetry} />
      ) : exampleMode ? (
        <div className="provider-list">
          {demoProviders.map((provider) => {
            const stateTone = providerStateTones[provider.state];
            const titleId = `provider-${provider.id}-title`;

            return (
              <article key={provider.id} className="provider" aria-labelledby={titleId}>
                <header className="provider-head">
                  <div className="provider-head__title">
                    <h2 id={titleId}>{provider.name}</h2>
                    <span className="provider-state">
                      <span
                        className={`provider-dot provider-dot--${stateTone}`}
                        aria-hidden="true"
                      />
                      {providerStateLabels[provider.state]}
                    </span>
                  </div>
                  <code className="provider-endpoint">{provider.endpoint}</code>
                </header>

                <p className="provider-specs">
                  <code>{provider.adapter}</code>{" "}
                  <span className="provider-specs__sep" aria-hidden="true">
                    ·
                  </span>{" "}
                  <span>strategia {strategyLabels[provider.strategy]}</span>
                  {provider.quotaGroup ? (
                    <>
                      {" "}
                      <span className="provider-specs__sep" aria-hidden="true">
                        ·
                      </span>{" "}
                      <span>
                        gruppo di quota <code>{provider.quotaGroup}</code>
                      </span>
                    </>
                  ) : null}
                </p>

                <div className="provider-keys">
                  <div className="provider-keys__head">
                    <span>Etichetta</span>
                    <span>Chiave</span>
                    <span>Priorità · peso</span>
                    <span>Stato</span>
                    <span>Spesa</span>
                  </div>
                  <ul className="provider-key-list" aria-label={`Chiavi di ${provider.name}`}>
                    {provider.keys.map((key) => {
                      const keyTone = keyStateTones[key.state];

                      return (
                        <li key={key.id} className="provider-key">
                          <span className="provider-key__name">{key.label}</span>{" "}
                          <code className="provider-key__mask">{key.masked}</code>{" "}
                          <span className="provider-key__meta">
                            Priorità {key.priority} · peso {key.weight}
                          </span>{" "}
                          <span className="provider-key__state">
                            <span
                              className={`provider-dot provider-dot--${keyTone}`}
                              aria-hidden="true"
                            />
                            <span>
                              {keyStateLabels[key.state]}
                              {key.stateNote ? (
                                <span className="provider-key__cause">
                                  {" "}
                                  · {key.stateNote}
                                </span>
                              ) : null}
                            </span>
                          </span>{" "}
                          <span className="provider-key__spend">
                            <span className="sr-only">Spesa: </span>
                            {keySpend(key)}
                          </span>
                        </li>
                      );
                    })}
                  </ul>
                </div>
              </article>
            );
          })}
        </div>
      ) : (
        <ViewState
          kind="empty"
          title="Nessun provider collegato"
          cause="mYagent non è ancora collegato a un server: non ci sono provider né chiavi da mostrare."
          action={
            <button
              type="button"
              className="button button--ghost"
              onClick={() => setExampleMode(true)}
            >
              Apri gli esempi
            </button>
          }
        />
      )}
    </div>
  );
}
