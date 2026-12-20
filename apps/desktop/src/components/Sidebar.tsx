import { Cpu, ShieldCheck } from "lucide-react";
import { brand } from "../config/brand";
import { navGroups, navItems, type NavItem } from "../config/navigation";
import type { RuntimePreview } from "../preview/dashboard";
import { BrandMark } from "./BrandMark";

interface SidebarProps {
  activeId: string;
  runtime: RuntimePreview;
  onNavigate: (item: NavItem) => void;
}

export function Sidebar({ activeId, runtime, onNavigate }: SidebarProps) {
  return (
    <aside className="sidebar" aria-label="Navigazione principale">
      <div className="sidebar__brand">
        <BrandMark size={38} className="sidebar__mark" />
        <div className="sidebar__brand-copy">
          <span className="sidebar__name">{brand.wordmark}</span>
          <span className="sidebar__tagline">{brand.tagline}</span>
        </div>
      </div>

      <div className="workspace-card">
        <div className="workspace-card__avatar" aria-hidden="true">
          <span>MC</span>
        </div>
        <div className="workspace-card__copy">
          <span className="mini-label">Workspace</span>
          <strong>mYagent · Core</strong>
        </div>
        <span className="local-badge">Locale</span>
      </div>

      <nav className="sidebar__nav">
        {navGroups.map((group) => (
          <div className="nav-group" key={group}>
            <span className="nav-group__label">{group}</span>
            <div className="nav-group__items">
              {navItems
                .filter((item) => item.group === group)
                .map((item) => {
                  const Icon = item.icon;
                  const active = item.id === activeId;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      className={`nav-item${active ? " is-active" : ""}${
                        item.available ? "" : " is-planned"
                      }`}
                      aria-label={
                        item.available ? item.label : `${item.label} (pianificata)`
                      }
                      aria-current={active ? "page" : undefined}
                      title={
                        item.available ? undefined : "Schermata pianificata per una fase successiva"
                      }
                      onClick={() => onNavigate(item)}
                    >
                      <Icon size={17} strokeWidth={1.7} aria-hidden="true" />
                      <span className="nav-item__label">{item.label}</span>
                      {active ? <span className="nav-item__signal" aria-hidden="true" /> : null}
                      {item.id === "workflows" ? (
                        <span className="nav-item__count" aria-label="1 workflow attivo">
                          1
                        </span>
                      ) : null}
                    </button>
                  );
                })}
            </div>
          </div>
        ))}
      </nav>

      <div className="sidebar__spacer" />

      <div className="runtime-mini" role="status" aria-label="Stato del runtime (dati di anteprima)">
        <div className="runtime-mini__head">
          <span className="runtime-mini__icon" aria-hidden="true">
            <Cpu size={14} strokeWidth={1.8} />
          </span>
          <span className="runtime-mini__name">{runtime.daemon}</span>
          <span className="soft-badge">
            <span className="soft-badge__dot" aria-hidden="true" />
            demo
          </span>
        </div>
        <div className="runtime-mini__state">
          <span className="status-dot status-dot--mint" aria-hidden="true" />
          {runtime.status} <span aria-hidden="true">·</span> {runtime.host}
        </div>
        <div className="runtime-mini__model">
          <span>Modello</span>
          <strong>{runtime.model}</strong>
          <span className="runtime-mini__model-meta">{runtime.modelMeta}</span>
        </div>
        <div className="runtime-mini__foot">
          <span>
            <ShieldCheck size={11} strokeWidth={1.8} aria-hidden="true" />
            {runtime.autonomy}
          </span>
          <span className="mono">v{brand.versionLabel}</span>
        </div>
      </div>
    </aside>
  );
}
