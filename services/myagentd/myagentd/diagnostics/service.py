"""Report diagnostico onesto (`GET /diagnostics`, listener admin).

Include versioni, stato DB/migrazioni, stato del vault (senza segreti),
sintesi dei provider (dallo stato ``health`` persistito, **senza probe di
rete**) e ultimi log redatti. Nessun segreto, stack trace o percorso host non
necessario: i campi ``services`` dichiarano esplicitamente cosa è stato
verificato e cosa no.
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import select, text

from myagentd.core.logging import iso_z, utc_now
from myagentd.core.version import API_VERSION
from myagentd.db.migrate import MIGRATIONS_DIR, current_revision, head_revision
from myagentd.db.models import Provider
from myagentd.diagnostics.logs import log_summary, read_recent_logs

if TYPE_CHECKING:
    from myagentd.core.container import AppContainer

RECENT_LOGS_LIMIT = 200


def _pending_migrations(current: str | None, latest: str | None) -> int:
    """Numero di revisioni Alembic non applicate (0 se allineato o non calcolabile)."""

    if latest is None:
        return 0
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    config.set_main_option("path_separator", "os")
    try:
        script = ScriptDirectory.from_config(config)
        lower = current if current else "base"
        return len(list(script.iterate_revisions(latest, lower)))
    except Exception:
        # Revisione corrente sconosciuta o script non leggibile: lo stato DB è
        # comunque "degraded" perché current != latest; non inventiamo un conteggio.
        return 0


def _provider_view(provider: Provider) -> dict[str, Any]:
    """Provider senza segreti: raggiungibilità dallo stato salvato, non da un probe."""

    if not provider.enabled:
        status = "disabled"
        reachable: bool | None = None
    else:
        status = provider.health or "unknown"
        if provider.health == "healthy":
            reachable = True
        elif provider.health == "unavailable":
            reachable = False
        else:
            reachable = None
    return {
        "provider_id": provider.id,
        "name": provider.name,
        "reachable": reachable,
        "status": status,
    }


def _database_view(container: AppContainer) -> dict[str, Any]:
    db_path = container.paths.db_path
    database_ok = container.db.ping()
    current: str | None = None
    journal_mode: str | None = None
    size_bytes: int | None = None
    if database_ok:
        try:
            current = current_revision(db_path)
        except Exception:
            current = None
        try:
            with container.db.engine.connect() as connection:
                raw_journal = connection.execute(text("PRAGMA journal_mode")).scalar()
            journal_mode = str(raw_journal).lower() if raw_journal is not None else None
        except Exception:
            journal_mode = None
        try:
            size_bytes = db_path.stat().st_size
        except OSError:
            size_bytes = None
    latest = head_revision()
    pending = _pending_migrations(current, latest)
    if not database_ok:
        status = "error"
    elif current is not None and latest is not None and current == latest:
        status = "ok"
    else:
        status = "degraded"
    dialect = container.db.engine.dialect.name
    engine = dialect if dialect in ("sqlite", "postgresql") else "sqlite"
    return {
        "engine": engine,
        "status": status,
        "schema_version": current or "unknown",
        "migrations": {
            "current": current or "unknown",
            "latest": latest,
            "pending": pending,
        },
        "size_bytes": size_bytes,
        "journal_mode": journal_mode,
    }


def _vault_view(container: AppContainer) -> dict[str, Any]:
    status = container.vault.status
    reason = status.reason
    return {
        "state": str(status.state),
        "unlocked": status.unlocked,
        "provider": status.provider,
        "reason": container.redactor.redact_text(reason) if reason else None,
    }


def build_diagnostics(container: AppContainer, *, now: datetime | None = None) -> dict[str, Any]:
    """Costruisce la risposta ``DiagnosticsReport`` (solo dati reali/verificabili)."""

    redactor = container.redactor
    generated_at = now or utc_now()
    with container.db.session() as session:
        providers = [
            _provider_view(provider) for provider in session.scalars(select(Provider).order_by(Provider.name))
        ]
    log_dir = container.settings.resolve_paths().log_dir
    recent_logs = read_recent_logs(log_dir, redactor, limit=RECENT_LOGS_LIMIT)
    return {
        "generated_at": iso_z(generated_at),
        "version": {
            "version": container.settings.version,
            "api_version": API_VERSION,
        },
        "database": _database_view(container),
        "providers": providers,
        "recent_logs": recent_logs,
        "services": {
            "vault": _vault_view(container),
            "providers": {
                "probed": False,
                "source": "stato health persistito; nessun probe di rete eseguito",
            },
            "logs": log_summary(log_dir),
            "worker": {"enabled": container.settings.worker_enabled},
            "scheduler": {"running": False},
        },
    }


__all__ = ["RECENT_LOGS_LIMIT", "build_diagnostics"]
