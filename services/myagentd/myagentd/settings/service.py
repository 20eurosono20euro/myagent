"""Servizio delle impostazioni applicative del workspace (contratto sezione 10).

Storage: una riga della tabella esistente ``app_settings`` con chiave
``settings``; ``value`` è un oggetto JSON con le quattro sezioni
(``general``, ``policy``, ``notifications``, ``telemetry``), ``version`` è
monotona e l'ETag forte è ``"<version>"``. In assenza della riga valgono i
default (versione 1, ``updated_at`` = creazione del workspace): il primo PATCH
crea la riga con versione 2. Non vengono create nuove tabelle/migrazioni.

Default onesti (nessun valore inventato "generoso"):

- ``general.language = "it"``, ``theme = "system"``,
  ``default_autonomy = "assisted"`` (default reale del motore, vedi
  ``policy.engine.normalize_autonomy``), ``autostart = false``,
  ``keep_server_running = false`` (il daemon resta un servizio separato),
  ``update_channel = "stable"``;
- ``policy.default_approval_ttl_seconds`` = ``approval_ttl_seconds`` del
  daemon, ``policy.egress_allowlist`` = host dell'allowlist HTTP effettiva
  (``MYAGENTD_HTTP_ALLOWLIST``), ``policy.allow_remote_embeddings = false``
  (gli embedding non esistono ancora);
- ``notifications.desktop_enabled = false`` e ``push_enabled = false`` (le
  notifiche non sono implementate: restano spente, nessun finto consenso);
- ``telemetry.enabled = false`` (opt-in esplicito, sempre disattivata di
  default).

Le modifiche sono validate dallo schema Pydantic del router (``extra=forbid``),
producono una voce di audit ``settings.updated`` (valori redatti dal
``Redactor``) e vengono persistite. La persistenza non applica ancora i valori
al runtime: finché i consumer (TTL approvazioni, allowlist egress, notifiche)
non leggono questa riga, l'endpoint è la fonte di verità della configurazione
salvata ma non un interruttore di comportamento. Vedi il report di handoff.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from sqlalchemy.orm import Session

from myagentd.auth.tokens import AuthContext
from myagentd.core.errors import AppError, validation_error
from myagentd.core.logging import iso_z, utc_now
from myagentd.core.redaction import Redactor
from myagentd.core.settings import Settings
from myagentd.db.models import AppSetting, Workspace
from myagentd.db.repositories import AuditRepository

SETTINGS_KEY = "settings"
SECTION_NAMES: tuple[str, ...] = ("general", "policy", "notifications", "telemetry")

# Campi noti per sezione: usati per validare il merge e per filtrare eventuali
# chiavi sconosciute provenienti dal DB (mai restituite se non previste).
SECTION_FIELDS: dict[str, frozenset[str]] = {
    "general": frozenset(
        {
            "language",
            "theme",
            "default_autonomy",
            "autostart",
            "keep_server_running",
            "update_channel",
        }
    ),
    "policy": frozenset(
        {
            "default_approval_ttl_seconds",
            "egress_allowlist",
            "allow_remote_embeddings",
        }
    ),
    "notifications": frozenset({"desktop_enabled", "push_enabled"}),
    "telemetry": frozenset({"enabled"}),
}


def etag_for(version: int) -> str:
    """ETag forte della risorsa impostazioni: ``"<version>"``."""

    return f'"{version}"'


def _parse_host_allowlist(raw: str) -> list[str]:
    """Host dell'allowlist HTTP del daemon (lista separata da virgole)."""

    hosts: list[str] = []
    for part in raw.split(","):
        host = part.strip().lower()
        if host and host not in hosts:
            hosts.append(host)
    return hosts


class SettingsService:
    """Lettura/aggiornamento delle impostazioni del workspace locale."""

    def __init__(self, settings: Settings, redactor: Redactor) -> None:
        self.settings = settings
        self.redactor = redactor

    @classmethod
    def from_container(cls, container: Any) -> SettingsService:
        return cls(container.settings, container.redactor)

    # ------------------------------------------------------------------ helper
    def check_if_match(self, version: int, if_match: str | None) -> None:
        """``If-Match`` obbligatorio (412 ``precondition_failed`` se manca o non combacia)."""

        if if_match is None or not if_match.strip():
            raise AppError(
                "precondition_failed",
                status=412,
                detail="Header If-Match obbligatorio per aggiornare le impostazioni.",
                action="Leggi GET /settings, prendi l'ETag corrente e invialo in If-Match.",
                errors=[{"field": "header.If-Match", "message": "obbligatorio", "type": "missing"}],
            )
        tokens = [part.strip() for part in if_match.split(",")]
        accepted = {etag_for(version), str(version), "*"}
        if not any(token in accepted for token in tokens):
            raise AppError(
                "precondition_failed",
                status=412,
                detail="If-Match non corrisponde all'ETag corrente: le impostazioni sono state modificate.",
                action="Rileggi GET /settings e riprova con l'ETag aggiornato.",
            )

    def defaults(self) -> dict[str, dict[str, Any]]:
        """Valori di default delle quattro sezioni, allineati ai default reali."""

        return {
            "general": {
                "language": "it",
                "theme": "system",
                "default_autonomy": "assisted",
                "autostart": False,
                "keep_server_running": False,
                "update_channel": "stable",
            },
            "policy": {
                "default_approval_ttl_seconds": self.settings.approval_ttl_seconds,
                "egress_allowlist": _parse_host_allowlist(self.settings.http_allowlist),
                "allow_remote_embeddings": False,
            },
            "notifications": {
                "desktop_enabled": False,
                "push_enabled": False,
            },
            "telemetry": {
                "enabled": False,
            },
        }

    def _effective(self, row: AppSetting | None) -> dict[str, dict[str, Any]]:
        """Default + valori persistiti (solo campi noti, merge per sezione)."""

        sections = self.defaults()
        if row is not None and isinstance(row.value, dict):
            for name in SECTION_NAMES:
                stored = row.value.get(name)
                if not isinstance(stored, dict):
                    continue
                for field in SECTION_FIELDS[name]:
                    if field in stored:
                        sections[name][field] = stored[field]
        return sections

    @staticmethod
    def _view(sections: Mapping[str, Mapping[str, Any]], *, version: int, updated_at: Any) -> dict[str, Any]:
        return {
            "general": dict(sections["general"]),
            "policy": dict(sections["policy"]),
            "notifications": dict(sections["notifications"]),
            "telemetry": dict(sections["telemetry"]),
            "updated_at": iso_z(updated_at),
            "etag": etag_for(version),
        }

    # ------------------------------------------------------------------ API
    def get(self, session: Session, *, workspace_id: str) -> dict[str, Any]:
        """Impostazioni correnti; GET non scrive sul DB (default se la riga manca)."""

        row = session.get(AppSetting, SETTINGS_KEY)
        workspace = session.get(Workspace, workspace_id)
        version = row.version if row is not None else 1
        updated_at = (
            row.updated_at
            if row is not None
            else (workspace.created_at if workspace is not None else utc_now())
        )
        return self._view(self._effective(row), version=version, updated_at=updated_at)

    def update(
        self,
        session: Session,
        *,
        actor: AuthContext,
        data: Mapping[str, Any],
        if_match: str | None,
    ) -> dict[str, Any]:
        """Merge parziale per sezione con If-Match, persistenza e audit redatto."""

        row = session.get(AppSetting, SETTINGS_KEY)
        version = row.version if row is not None else 1
        self.check_if_match(version, if_match)

        current = self._effective(row)
        merged: dict[str, dict[str, Any]] = {name: dict(current[name]) for name in SECTION_NAMES}
        changed_fields: dict[str, list[str]] = {}
        changed_values: dict[str, dict[str, Any]] = {}
        for section_name in SECTION_NAMES:
            if section_name not in data:
                continue
            payload = data[section_name]
            if not isinstance(payload, Mapping):
                raise validation_error(f"`{section_name}` deve essere un oggetto.")
            fields: list[str] = []
            values: dict[str, Any] = {}
            for field, value in payload.items():
                if field not in SECTION_FIELDS[section_name]:
                    raise validation_error(
                        f"Campo `{section_name}.{field}` non supportato.",
                        errors=[
                            {
                                "field": f"{section_name}.{field}",
                                "message": "campo sconosciuto",
                                "type": "extra_forbidden",
                            }
                        ],
                    )
                if value is None:
                    raise validation_error(
                        f"`{section_name}.{field}` non può essere null: invia solo i campi da modificare.",
                        errors=[
                            {
                                "field": f"{section_name}.{field}",
                                "message": "valore null non ammesso",
                                "type": "value_error",
                            }
                        ],
                    )
                merged[section_name][field] = value
                fields.append(field)
                values[field] = value
            if fields:
                changed_fields[section_name] = sorted(fields)
                changed_values[section_name] = values

        if not changed_fields:
            raise validation_error(
                "Nessuna modifica: valorizza almeno una sezione con almeno un campo.",
                errors=[{"field": "body", "message": "aggiornamento vuoto", "type": "missing"}],
            )

        new_version = version + 1
        now = utc_now()
        if row is None:
            row = AppSetting(
                key=SETTINGS_KEY,
                value=merged,
                version=new_version,
                updated_at=now,
            )
            session.add(row)
        else:
            row.value = merged
            row.version = new_version
            row.updated_at = now
        session.flush()

        etag = etag_for(new_version)
        details = {
            "sections": changed_fields,
            "values": changed_values,
            "etag": etag,
        }
        safe_details = self.redactor.redact(details)
        AuditRepository(session, redactor=self.redactor).append(
            workspace_id=actor.workspace_id,
            actor_type="device",
            actor_id=actor.device_id,
            action="settings.updated",
            target_type="settings",
            target_id=SETTINGS_KEY,
            details=safe_details if isinstance(safe_details, dict) else {},
        )
        session.flush()
        return self._view(merged, version=new_version, updated_at=now)


__all__ = [
    "SECTION_FIELDS",
    "SECTION_NAMES",
    "SETTINGS_KEY",
    "SettingsService",
    "etag_for",
]
