import { useRef, useState } from "react";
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
import {
  filterProviders,
  providerFilterLabels,
  type ProviderFilter,
} from "../state/providerFilter";
import { PreparedViewState, ViewState, type ViewStatus } from "./ViewState";
import { handleRadioGroupKeyDown } from "./radioGroup";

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

/** Avviso testuale (non solo colore) quando la spesa sfiora il budget. */
function keySpendWarning(key: ProviderKeyPreview): string | null {
  if (key.budgetUsd <= 0) return null;
  const ratio = key.spentUsd / key.budgetUsd;
  if (ratio >= 1) return "budget esaurito";
  if (ratio >= 0.9) return "budget quasi esaurito";
  return null;
}

export interface ProviderViewProps {
  status?: ViewStatus;
  onRetry?: () => void;
}

const providerFilters: ProviderFilter[] = ["all", "attention", "budget", "no-keys"];

export function ProviderView({ status = "ready", onRetry }: ProviderViewProps = {}) {
  const { exampleMode, openExamples, source } = useDataSource();
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<ProviderFilter>("all");
  const searchRef = useRef<HTMLInputElement>(null);

  const visibleProviders = filterProviders(demoProviders, query, filter);
  const totalKeys = demoProviders.reduce((sum, provider) => sum + provider.keys.length, 0);
  const filtering = query.trim() !== "" || filter !== "all";

  const resetFilter = () => {
    setQuery("");
    setFilter("all");
    searchRef.current?.focus();
  };

  return (
    <div className="providers-view">
      <header className="providers-head">
        <h1>Provider e chiavi</h1>
        <p className="providers-intro">
          I servizi che mYagent può usare, con le loro chiavi.
        </p>
        {exampleMode ? (
          <p className="print-meta">
            Provider di esempio: dati inventati, nessuna chiave reale.
          </p>
        ) : null}
        {filtering && exampleMode && status === "ready" ? (
          <p className="print-meta">
            Filtro attivo:{" "}
            {[
              filter !== "all" ? providerFilterLabels[filter] : null,
              query.trim() !== "" ? "ricerca attiva" : null,
            ]
              .filter(Boolean)
              .join(", ")}{" "}
            ({visibleProviders.length} di {demoProviders.length} provider
            mostrati).
          </p>
        ) : null}
      </header>

      {status !== "ready" ? (
        <PreparedViewState status={status} onRetry={onRetry} />
      ) : exampleMode ? (
        <>
          <div className="providers-toolbar">
            <div className="providers-toolbar__search">
              <label htmlFor="providers-search">Cerca provider o chiavi</label>
              <input
                id="providers-search"
                ref={searchRef}
                type="search"
                value={query}
                placeholder="Nome, etichetta chiave, stato…"
                onChange={(event) => setQuery(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Escape" && query !== "" && !event.nativeEvent.isComposing) {
                    event.preventDefault();
                    setQuery("");
                  }
                }}
              />
            </div>
            <div
              className="providers-toolbar__filters"
              role="radiogroup"
              aria-label="Filtra i provider"
              onKeyDown={handleRadioGroupKeyDown}
            >
              {providerFilters.map((option) => {
                const count = filterProviders(demoProviders, query, option).length;
                return (
                  <button
                    key={option}
                    type="button"
                    className="providers-toolbar__filter"
                    role="radio" aria-checked={filter === option} tabIndex={filter === option ? 0 : -1}
                    onClick={() => setFilter(option)}
                  >
                    {providerFilterLabels[option]}
                    <span className="providers-toolbar__filter-count">{count}</span>
                  </button>
                );
              })}
            </div>
            {/* Niente role=status: cambierebbe a ogni tasto della
                ricerca; resta leggibile navigando la toolbar. */}
            <p className="providers-toolbar__count">
              {filtering
                ? `${visibleProviders.length} di ${demoProviders.length} provider`
                : `${demoProviders.length} provider · ${totalKeys} chiavi`}
            </p>
          </div>

          {visibleProviders.length === 0 ? (
            <div className="providers-filter-empty">
              <p>
                {query.trim()
                  ? "Nessun provider corrisponde alla ricerca e al filtro scelti."
                  : "Nessun provider in questo filtro."}
              </p>
              <button type="button" className="button button--ghost" onClick={resetFilter}>
                Mostra tutti i provider
              </button>
            </div>
          ) : (
        <div className="provider-list">
          {visibleProviders.map((provider) => {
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
                </header>

                <p className="provider-specs">
                  <span>Adattatore <code>{provider.adapter}</code></span>{" "}
                  <span className="provider-specs__sep" aria-hidden="true">
                    ·
                  </span>{" "}
                  <span>Strategia {strategyLabels[provider.strategy]}</span>
                  {provider.quotaGroup ? (
                    <>
                      {" "}
                      <span className="provider-specs__sep" aria-hidden="true">
                        ·
                      </span>{" "}
                      <span>
                        Gruppo di quota <code>{provider.quotaGroup}</code>
                      </span>
                    </>
                  ) : null}{" "}
                  <span className="provider-specs__sep" aria-hidden="true">
                    ·
                  </span>{" "}
                  <span>
                    Indirizzo{" "}
                    <code className="provider-endpoint">{provider.endpoint}</code>
                  </span>
                </p>

                {provider.keys.length === 0 ? (
                  <p className="provider-keys-empty">
                    Nessuna chiave per questo provider.
                  </p>
                ) : (
                <div className="provider-keys">
                  <div className="provider-keys__head" aria-hidden="true">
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
                          <span className="provider-key__name">
                            <span className="sr-only">Etichetta: </span>
                            {key.label}
                          </span>{" "}
                          <code className="provider-key__mask">
                            <span className="sr-only">Chiave: </span>
                            {key.masked}
                          </code>{" "}
                          <span className="provider-key__meta">
                            Priorità {key.priority} ·{" "}
                            <span className="provider-key__meta-weight">
                              peso {key.weight}
                            </span>
                          </span>{" "}
                          <span className="provider-key__state">
                            <span
                              className={`provider-dot provider-dot--${keyTone}`}
                              aria-hidden="true"
                            />
                            <span>
                              <span className="sr-only">Stato: </span>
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
                            <span className="provider-key__mobile-label" aria-hidden="true">Spesa </span>
                            {keySpend(key)}
                            {keySpendWarning(key) ? (
                              <span className="provider-key__spend-warning">
                                {" "}
                                · {keySpendWarning(key)}
                              </span>
                            ) : null}
                            {key.budgetUsd > 0 ? (
                              <span
                                className={`provider-key__quota${
                                  key.spentUsd / key.budgetUsd >= 0.9
                                    ? " provider-key__quota--warn"
                                    : ""
                                }`}
                                aria-hidden="true"
                              >
                                <span
                                  className="provider-key__quota-fill"
                                  style={{
                                    width: `${Math.min(
                                      100,
                                      Math.round(
                                        (key.spentUsd / key.budgetUsd) * 100,
                                      ),
                                    )}%`,
                                  }}
                                />
                              </span>
                            ) : null}
                          </span>
                        </li>
                      );
                    })}
                  </ul>
                </div>
                )}
              </article>
            );
          })}
        </div>
          )}
        </>
      ) : (
        <ViewState
          kind="empty"
          title="Nessun provider collegato"
          cause={
            source === "live"
              ? "Il server è collegato, ma questa schermata non legge ancora provider e chiavi dal server."
              : "mYagent non è ancora collegato a un server: non ci sono provider né chiavi da mostrare."
          }
          action={
            <button
              type="button"
              className="button button--ghost"
              onClick={() => openExamples()}
            >
              Apri gli esempi
            </button>
          }
        />
      )}
    </div>
  );
}
