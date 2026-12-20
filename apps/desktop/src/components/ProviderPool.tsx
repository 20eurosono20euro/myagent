import { ShieldCheck } from "lucide-react";
import type { ProviderPreview } from "../preview/dashboard";
import { tintStyle } from "../lib/style";

interface ProviderPoolProps {
  providers: ProviderPreview[];
}

export function ProviderPool({ providers }: ProviderPoolProps) {
  const connections = providers.length;

  return (
    <section className="panel providers-panel" aria-labelledby="providers-title">
      <header className="panel__head">
        <div>
          <span className="panel__eyebrow">Provider</span>
          <h2 id="providers-title">Pool di chiavi</h2>
        </div>
        <span className="panel__meta">{connections} connessi</span>
      </header>

      <ul className="provider-list">
        {providers.map((provider) => (
          <li className="provider-row" key={provider.id}>
            <span className="provider-row__monogram" style={tintStyle(provider.tint)} aria-hidden="true">
              {provider.monogram}
            </span>
            <span className="provider-row__copy">
              <strong>{provider.name}</strong>
              <span>{provider.note}</span>
            </span>
            <span
              className="key-dots"
              role="img"
              aria-label={`${provider.healthy} chiavi attive su ${provider.keys}`}
            >
              {Array.from({ length: provider.keys }).map((_, index) => (
                <span
                  key={index}
                  className={`key-dots__dot${
                    index >= provider.healthy ? " key-dots__dot--cooldown" : ""
                  }`}
                />
              ))}
            </span>
          </li>
        ))}
      </ul>

      <footer className="providers-footer">
        <ShieldCheck size={14} strokeWidth={1.8} aria-hidden="true" />
        <span>Le chiavi restano nel backend e non raggiungono i client.</span>
      </footer>
    </section>
  );
}
