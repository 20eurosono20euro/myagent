/**
 * Fixture di anteprima per Provider e chiavi.
 *
 * Dati sintetici e deterministici, mostrati solo quando l'utente attiva
 * «Mostra esempi»: nessun provider, myagentd o rete viene interpellato. Nomi,
 * endpoint e chiavi sono volutamente generici ("Provider di esempio A",
 * dominio .invalid, chiavi mascherate) per non sembrare configurazione reale.
 *
 * La forma rispecchia il futuro admin listener (F-04): un provider logico con
 * credenziali annidate, ciascuna con priorità/peso, stato e budget. Due chiavi
 * dello stesso provider sono due credenziali, mai due provider.
 *
 * Qui vivono solo i campi che la schermata mostra davvero: niente note in
 * prosa, etichette di ciclo o totali per provider (i budget per chiave sono la
 * fonte di verità), niente timestamp di ultimo uso.
 */

export type ProviderStrategy = "priority" | "sticky" | "weighted" | "round_robin";
export type ProviderHealth = "healthy" | "degraded";
export type ProviderKeyState = "healthy" | "cooldown" | "quarantined";

export interface ProviderKeyPreview {
  id: string;
  /** Always masked: the full key never reaches the client. */
  masked: string;
  label: string;
  /** 1 = highest priority. */
  priority: number;
  weight: number;
  state: ProviderKeyState;
  /** Cause in plain Italian for cooldown/quarantined keys. */
  stateNote?: string;
  /** Budget and spend for the current cycle in USD; 0 budget = no API cost. */
  budgetUsd: number;
  spentUsd: number;
}

export interface ProviderPreview {
  id: string;
  name: string;
  adapter: string;
  endpoint: string;
  strategy: ProviderStrategy;
  /** Shared quota group, present only when the provider has one. */
  quotaGroup?: string;
  state: ProviderHealth;
  keys: ProviderKeyPreview[];
}

export const strategyLabels: Record<ProviderStrategy, string> = {
  priority: "priorità",
  sticky: "fissa",
  weighted: "peso",
  round_robin: "a rotazione",
};

export const providerStateLabels: Record<ProviderHealth, string> = {
  healthy: "Operativo",
  degraded: "Parzialmente operativo",
};

export const keyStateLabels: Record<ProviderKeyState, string> = {
  healthy: "Operativa",
  cooldown: "In pausa",
  quarantined: "Bloccata",
};

export const demoProviders: ProviderPreview[] = [
  {
    id: "provider-esempio-a",
    name: "Provider di esempio A",
    adapter: "adapter-esempio-a",
    endpoint: "https://api.esempio.invalid/v1",
    strategy: "priority",
    quotaGroup: "gruppo-esempio-a",
    state: "degraded",
    keys: [
      {
        id: "provider-esempio-a-key-1",
        masked: "chiave-esempio-…a1b2",
        label: "Principale",
        priority: 1,
        weight: 3,
        state: "healthy",
        budgetUsd: 35,
        spentUsd: 33.6,
      },
      {
        id: "provider-esempio-a-key-2",
        masked: "chiave-esempio-…e7f1",
        label: "Riserva",
        priority: 2,
        weight: 1,
        state: "cooldown",
        stateNote: "Troppe richieste: riprova tra 4 min.",
        budgetUsd: 10,
        spentUsd: 5,
      },
    ],
  },
  {
    id: "provider-esempio-b",
    name: "Provider di esempio B",
    adapter: "adapter-esempio-b",
    endpoint: "https://api.esempio.invalid/v1",
    strategy: "weighted",
    quotaGroup: "gruppo-esempio-b",
    state: "degraded",
    keys: [
      {
        id: "provider-esempio-b-key-1",
        masked: "chiave-esempio-…d8e2",
        label: "Principale",
        priority: 1,
        weight: 4,
        state: "healthy",
        budgetUsd: 30,
        spentUsd: 21.6,
      },
      {
        id: "provider-esempio-b-key-2",
        masked: "chiave-esempio-…f9c0",
        label: "Secondaria",
        priority: 2,
        weight: 0,
        state: "quarantined",
        stateNote: "La chiave non è più valida: va sostituita.",
        budgetUsd: 15,
        spentUsd: 3.8,
      },
    ],
  },
  {
    id: "provider-locale-esempio",
    name: "Provider locale di esempio",
    adapter: "adapter-locale-esempio",
    endpoint: "http://127.0.0.1:11434",
    strategy: "round_robin",
    state: "healthy",
    keys: [
      {
        id: "provider-locale-esempio-key-1",
        masked: "chiave-esempio-locale-…4f7a",
        label: "Accesso locale",
        priority: 1,
        weight: 1,
        state: "healthy",
        budgetUsd: 0,
        spentUsd: 0,
      },
    ],
  },
];
