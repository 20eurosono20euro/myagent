import { useRef, useState } from "react";
import {
  Activity,
  CircleAlert,
  CircleCheck,
  Info,
  Layers,
  Plus,
  Server,
  UsersRound,
  Waypoints,
} from "lucide-react";
import {
  demoProviders,
  keyStateLabels,
  strategyLabels,
  type ProviderCardPreview,
  type ProviderHealth,
  type ProviderKeyPreview,
  type ProviderKeyState,
  type ProviderStrategy,
  type ProviderTestPreview,
} from "../preview/providers";

interface ProviderViewProps {
  onNotice: (message: string) => void;
}

type DisplayState = ProviderHealth | "disabled";
type DotTone = "mint" | "amber" | "rose" | "muted";

const providerStateLabels: Record<DisplayState, string> = {
  healthy: "Operativo",
  degraded: "Degradato",
  disabled: "Disabilitato",
};

const providerStateTones: Record<DisplayState, DotTone> = {
  healthy: "mint",
  degraded: "amber",
  disabled: "muted",
};

const keyStateTones: Record<ProviderKeyState, DotTone> = {
  healthy: "mint",
  cooldown: "amber",
  quarantined: "rose",
};

/** Deterministic latency for the simulated connection test. */
const simulatedLatency: Record<string, number> = {
  anthropic: 396,
  openai: 564,
  deepseek: 708,
  ollama: 86,
};

function formatUsd(value: number): string {
  return `$${value.toLocaleString("it-IT", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

function budgetPercent(spent: number, budget: number): number {
  if (budget <= 0) return 0;
  return Math.round((spent / budget) * 100);
}

function strategyLabel(strategy: ProviderStrategy): string {
  return strategyLabels[strategy].label;
}

export function ProviderView({ onNotice }: ProviderViewProps) {
  const [disabled, setDisabled] = useState<Record<string, boolean>>({});
  const [tests, setTests] = useState<Record<string, ProviderTestPreview>>({});
  const [addedKeys, setAddedKeys] = useState<Record<string, ProviderKeyPreview[]>>({});
  const demoKeyCounter = useRef(0);

  function visibleKeys(provider: ProviderCardPreview): ProviderKeyPreview[] {
    return [...provider.keys, ...(addedKeys[provider.id] ?? [])];
  }

  function handleTest(provider: ProviderCardPreview, isDisabled: boolean) {
    const simulated: ProviderTestPreview = {
      at: "adesso",
      ok: true,
      latencyMs: simulatedLatency[provider.id] ?? 250,
      detail: "simulato nell’anteprima",
    };
    setTests((previous) => ({ ...previous, [provider.id]: simulated }));
    onNotice(
      `Anteprima locale: test di connessione simulato per ${provider.name}. Nessuna richiesta è partita verso ${provider.endpoint}.${
        isDisabled
          ? " Il provider è disabilitato solo in questa schermata: il test non cambia lo stato del pool."
          : ""
      }`,
    );
  }

  function handleAddKey(provider: ProviderCardPreview) {
    demoKeyCounter.current += 1;
    const index = demoKeyCounter.current;
    const keys = visibleKeys(provider);
    const nextPriority = Math.max(0, ...keys.map((key) => key.priority)) + 1;
    const newKey: ProviderKeyPreview = {
      id: `${provider.id}-demo-key-${index}`,
      masked: `${provider.keyPrefix}…demo${index}`,
      fingerprint: `fp_demo${String(index).padStart(2, "0")}`,
      label: "Aggiunta demo",
      priority: nextPriority,
      weight: 1,
      state: "healthy",
      budgetUsd: 0,
      spentUsd: 0,
      lastUsed: "mai usata",
    };
    setAddedKeys((previous) => ({
      ...previous,
      [provider.id]: [...(previous[provider.id] ?? []), newKey],
    }));
    onNotice(
      `Anteprima locale: chiave demo aggiunta a ${provider.name} solo in questa schermata. Nessuna chiave è stata creata, salvata o inviata; il backend non è collegato.`,
    );
  }

  function handleToggle(provider: ProviderCardPreview, nextEnabled: boolean) {
    setDisabled((previous) => ({ ...previous, [provider.id]: !nextEnabled }));
    onNotice(
      nextEnabled
        ? `Anteprima locale: ${provider.name} è di nuovo abilitato solo nell’interfaccia. Nessuna modifica al pool o al backend.`
        : `Anteprima locale: ${provider.name} è disabilitato solo nell’interfaccia. Nessuna richiesta verrà instradata altrove e nessuna modifica arriva al backend.`,
    );
  }

  const totalKeys = demoProviders.reduce(
    (sum, provider) => sum + visibleKeys(provider).length,
    0,
  );
  const attentionKeys = demoProviders.reduce(
    (sum, provider) =>
      sum + visibleKeys(provider).filter((key) => key.state !== "healthy").length,
    0,
  );
  const disabledCount = demoProviders.filter((provider) => disabled[provider.id]).length;

  return (
    <div className="providers-view">
      <header className="page-head providers-head">
        <div className="page-head__copy">
          <h1>Provider &amp; chiavi</h1>
          <p>
            Adapter, endpoint, strategia di rotazione e budget. Ogni provider è una card
            logica: le chiavi restano annidate qui sotto, non sono provider duplicati.
          </p>
        </div>
        <div className="providers-head__meta">
          <span className="soft-badge">dati demo</span>
          <span className="providers-head__summary">
            {demoProviders.length} provider · {totalKeys} chiavi
            {attentionKeys > 0 ? ` · ${attentionKeys} da attenzionare` : ""}
            {disabledCount > 0
              ? ` · ${disabledCount} disabilitat${disabledCount === 1 ? "o" : "i"}`
              : ""}
          </span>
        </div>
      </header>

      <div className="providers-note" role="note">
        <Info size={15} strokeWidth={1.8} aria-hidden="true" />
        <p>
          <strong>Anteprima locale.</strong> Dati sintetici, nessun backend collegato.
          «Test connessione», «Aggiungi chiave» e l’interruttore di abilitazione agiscono
          solo su questa schermata: nessuna richiesta parte verso i provider e nessuna
          chiave viene creata o salvata. In produzione le chiavi restano nel backend e
          arrivano ai client solo mascherate.
        </p>
      </div>

      <div className="provider-grid">
        {demoProviders.map((provider) => {
          const keys = visibleKeys(provider);
          const isDisabled = disabled[provider.id] === true;
          const test = tests[provider.id] ?? provider.lastTest;
          const displayState: DisplayState = isDisabled ? "disabled" : provider.state;
          const stateTone = providerStateTones[displayState];
          const providerBudgetPct = budgetPercent(provider.spentUsd, provider.budgetUsd);
          const titleId = `provider-${provider.id}-title`;
          const keysId = `provider-${provider.id}-keys`;
          const strategy = strategyLabels[provider.strategy];
          const providerStateNote = isDisabled
            ? "Disabilitato solo in questa anteprima: il pool non lo userebbe finché resta spento."
            : provider.stateNote;

          return (
            <article
              key={provider.id}
              className={`provider-card provider-card--${provider.tone}${
                isDisabled ? " is-disabled" : ""
              }`}
              aria-labelledby={titleId}
            >
              <header className="provider-card__head">
                <span
                  className={`provider-monogram provider-monogram--${provider.tone}`}
                  aria-hidden="true"
                >
                  {provider.monogram}
                </span>
                <div className="provider-card__identity">
                  <div className="provider-card__title-row">
                    <div className="provider-card__title">
                      <h2 id={titleId}>{provider.name}</h2>
                      <span className={`provider-state provider-state--${stateTone}`}>
                        <span
                          className={`provider-dot provider-dot--${stateTone}`}
                          aria-hidden="true"
                        />
                        {providerStateLabels[displayState]}
                      </span>
                    </div>
                    <div className="provider-card__enable">
                      <span className="provider-card__enable-label" aria-hidden="true">
                        {isDisabled ? "Disabilitato" : "Abilitato"}
                      </span>
                      <button
                        type="button"
                        role="switch"
                        aria-checked={!isDisabled}
                        aria-label={`Abilita ${provider.name}`}
                        className="switch provider-switch"
                        title="Azione locale di anteprima: non modifica il pool"
                        onClick={() => handleToggle(provider, isDisabled)}
                      >
                        <span className="switch__thumb" />
                      </button>
                    </div>
                  </div>

                  <p className="provider-card__specs">
                    <code>{provider.adapter}</code>
                    <span className="provider-specs__sep" aria-hidden="true">
                      ·
                    </span>
                    <code>{provider.endpoint}</code>
                  </p>

                  <div className="provider-card__chips">
                    <span className="provider-chip" title={strategy.hint}>
                      <Waypoints size={12} strokeWidth={1.8} aria-hidden="true" />
                      Strategia · {strategyLabel(provider.strategy)}
                    </span>
                    <span className="provider-chip">
                      <Layers size={12} strokeWidth={1.8} aria-hidden="true" />
                      Gruppo · {provider.quotaGroup}
                    </span>
                    {provider.sharedWith && provider.sharedWith.length > 0 ? (
                      <span className="provider-chip provider-chip--shared">
                        <UsersRound size={12} strokeWidth={1.8} aria-hidden="true" />
                        Condiviso con {provider.sharedWith.join(", ")}
                      </span>
                    ) : null}
                    {provider.local ? (
                      <span className="provider-chip">
                        <Server size={12} strokeWidth={1.8} aria-hidden="true" />
                        Locale
                      </span>
                    ) : null}
                  </div>

                  {providerStateNote ? (
                    <p
                      className={`provider-card__state-note${
                        !isDisabled && provider.state === "degraded" ? " is-warn" : ""
                      }`}
                    >
                      {providerStateNote}
                    </p>
                  ) : null}
                </div>
              </header>

              {provider.local ? (
                <p className="provider-budget provider-budget--local">
                  <span className="provider-budget__label">Budget</span>
                  <span>
                    Inferenza locale · nessun costo API, nessun tetto da mostrare
                  </span>
                </p>
              ) : (
                <div className="provider-budget">
                  <div className="provider-budget__head">
                    <span className="provider-budget__label">
                      Budget mensile · {provider.cycleLabel}
                    </span>
                    <span className="provider-budget__value">
                      <strong>{formatUsd(provider.spentUsd)}</strong> /{" "}
                      {formatUsd(provider.budgetUsd)} · {providerBudgetPct}%
                    </span>
                  </div>
                  <div
                    className="budget-bar"
                    role="progressbar"
                    aria-label={`Budget mensile di ${provider.name}`}
                    aria-valuemin={0}
                    aria-valuemax={100}
                    aria-valuenow={providerBudgetPct}
                    aria-valuetext={`${formatUsd(provider.spentUsd)} su ${formatUsd(
                      provider.budgetUsd,
                    )} (${providerBudgetPct}%)`}
                  >
                    <span
                      className={`budget-bar__fill${
                        providerBudgetPct >= 80 ? " is-warn" : ""
                      }`}
                      style={{ width: `${Math.min(providerBudgetPct, 100)}%` }}
                    />
                  </div>
                </div>
              )}

              <div className="provider-card__controls">
                <p className={`provider-test${test.ok ? "" : " is-failed"}`}>
                  {test.ok ? (
                    <CircleCheck size={13} strokeWidth={1.8} aria-hidden="true" />
                  ) : (
                    <CircleAlert size={13} strokeWidth={1.8} aria-hidden="true" />
                  )}
                  <span>
                    Ultimo test · {test.at} · {test.latencyMs} ms · {test.detail}
                  </span>
                </p>
                <div className="provider-card__actions">
                  <button
                    type="button"
                    className="button button--ghost button--sm provider-action"
                    aria-label={`Aggiungi chiave a ${provider.name}`}
                    title="Azione locale di anteprima: nessuna chiave viene salvata"
                    onClick={() => handleAddKey(provider)}
                  >
                    <Plus size={13} strokeWidth={1.8} aria-hidden="true" />
                    Aggiungi chiave
                  </button>
                  <button
                    type="button"
                    className="button button--ghost button--sm provider-action"
                    aria-label={`Test connessione a ${provider.name}`}
                    title="Azione locale di anteprima: nessuna richiesta parte verso il provider"
                    onClick={() => handleTest(provider, isDisabled)}
                  >
                    <Activity size={13} strokeWidth={1.8} aria-hidden="true" />
                    Test connessione
                  </button>
                </div>
              </div>

              <div className="provider-keys">
                <div className="provider-keys__head">
                  <h3 id={keysId}>Chiavi · {keys.length}</h3>
                  <span>mascherate · fingerprint sintetico</span>
                </div>
                <ul className="provider-key-list" aria-labelledby={keysId}>
                  {keys.map((key) => {
                    const keyTone = keyStateTones[key.state];
                    const keyPct = budgetPercent(key.spentUsd, key.budgetUsd);
                    return (
                      <li
                        key={key.id}
                        className={`provider-key${
                          key.state !== "healthy" ? ` provider-key--${key.state}` : ""
                        }`}
                      >
                        <div className="provider-key__top">
                          <code className="provider-key__mask">{key.masked}</code>
                          <span className="provider-key__label">{key.label}</span>
                          <span
                            className="provider-key__fp"
                            title="Fingerprint sintetico della chiave"
                          >
                            {key.fingerprint}
                          </span>
                          <span
                            className={`provider-key__state provider-key__state--${keyTone}`}
                          >
                            <span
                              className={`provider-dot provider-dot--${keyTone}`}
                              aria-hidden="true"
                            />
                            {keyStateLabels[key.state]}
                          </span>
                        </div>
                        <div className="provider-key__bottom">
                          <span className="provider-key__meta">
                            Priorità {key.priority} · peso {key.weight}
                          </span>
                          {key.budgetUsd > 0 ? (
                            <span className="provider-key__budget">
                              <span
                                className="provider-key__bar"
                                role="progressbar"
                                aria-label={`Budget della chiave ${key.masked}`}
                                aria-valuemin={0}
                                aria-valuemax={100}
                                aria-valuenow={keyPct}
                                aria-valuetext={`${formatUsd(
                                  key.spentUsd,
                                )} su ${formatUsd(key.budgetUsd)} (${keyPct}%)`}
                              >
                                <span
                                  className={`provider-key__bar-fill${
                                    keyPct >= 80 ? " is-warn" : ""
                                  }`}
                                  style={{ width: `${Math.min(keyPct, 100)}%` }}
                                />
                              </span>
                              <span className="provider-key__cost">
                                {formatUsd(key.spentUsd)} / {formatUsd(key.budgetUsd)}
                              </span>
                            </span>
                          ) : (
                            <span className="provider-key__budget provider-key__budget--none">
                              Nessun tetto di spesa
                            </span>
                          )}
                          <span className="provider-key__used">usata {key.lastUsed}</span>
                          {key.stateNote ? (
                            <span className="provider-key__cause">{key.stateNote}</span>
                          ) : null}
                        </div>
                      </li>
                    );
                  })}
                </ul>
              </div>

              <p className="provider-note">
                <Layers size={13} strokeWidth={1.8} aria-hidden="true" />
                <span>
                  <strong>Quota group.</strong> {provider.quotaNote}
                </span>
              </p>
            </article>
          );
        })}
      </div>

      <p className="home-demo providers-footnote">
        Dati demo · anteprima locale senza server collegato. Le azioni su questa schermata
        non producono effetti reali.
      </p>
    </div>
  );
}
