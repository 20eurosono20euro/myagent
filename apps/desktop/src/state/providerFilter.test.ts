import { describe, expect, it } from "vitest";
import { demoProviders, type ProviderPreview } from "../preview/providers";
import { filterProviders } from "./providerFilter";

const ids = (providers: ProviderPreview[]) => providers.map((provider) => provider.id);

describe("filterProviders", () => {
  it("senza ricerca né filtro restituisce tutti i provider", () => {
    expect(ids(filterProviders(demoProviders, "", "all"))).toEqual([
      "provider-esempio-a",
      "provider-esempio-b",
      "provider-locale-esempio",
    ]);
  });

  it("cerca per nome senza maiuscole", () => {
    expect(ids(filterProviders(demoProviders, "LOCALE", "all"))).toEqual([
      "provider-locale-esempio",
    ]);
  });

  it("cerca per parole nelle chiavi: etichetta e stato", () => {
    expect(ids(filterProviders(demoProviders, "riserva pausa", "all"))).toEqual([
      "provider-esempio-a",
    ]);
    expect(ids(filterProviders(demoProviders, "secondaria bloccata", "all"))).toEqual([
      "provider-esempio-b",
    ]);
  });

  it("cerca senza accenti nella causa della chiave", () => {
    expect(ids(filterProviders(demoProviders, "piu valida", "all"))).toEqual([
      "provider-esempio-b",
    ]);
  });

  it("cerca nel testo visibile in riga: peso, spesa, avviso budget", () => {
    expect(ids(filterProviders(demoProviders, "peso 3", "all"))).toEqual([
      "provider-esempio-a",
    ]);
    expect(ids(filterProviders(demoProviders, "33,60", "all"))).toEqual([
      "provider-esempio-a",
    ]);
    expect(ids(filterProviders(demoProviders, "33.60", "all"))).toEqual([
      "provider-esempio-a",
    ]);
    expect(
      ids(filterProviders(demoProviders, "budget quasi esaurito", "all")),
    ).toEqual(["provider-esempio-a"]);
    expect(ids(filterProviders(demoProviders, "priorità 2", "all"))).toEqual([
      "provider-esempio-a",
      "provider-esempio-b",
    ]);
  });

  it("parole senza corrispondenza comune non trovano nulla", () => {
    expect(filterProviders(demoProviders, "riserva bloccata", "all")).toEqual([]);
  });

  it("filtro Da controllare: provider o chiave non operativi", () => {
    expect(ids(filterProviders(demoProviders, "", "attention"))).toEqual([
      "provider-esempio-a",
      "provider-esempio-b",
    ]);
  });

  it("filtro Budget a rischio: chiave al 90% o oltre", () => {
    expect(ids(filterProviders(demoProviders, "", "budget"))).toEqual(["provider-esempio-a"]);
  });

  it("filtro Senza chiavi e combinazione con la ricerca", () => {
    const senzaChiavi: ProviderPreview = {
      id: "provider-vuoto",
      name: "Provider vuoto",
      adapter: "adapter-vuoto",
      endpoint: "https://vuoto.invalid/v1",
      strategy: "priority",
      state: "healthy",
      keys: [],
    };
    const all = [...demoProviders, senzaChiavi];
    expect(ids(filterProviders(all, "", "no-keys"))).toEqual(["provider-vuoto"]);
    expect(ids(filterProviders(all, "vuoto", "attention"))).toEqual([]);
    expect(ids(filterProviders(all, "esempio", "attention"))).toEqual([
      "provider-esempio-a",
      "provider-esempio-b",
    ]);
  });
});
