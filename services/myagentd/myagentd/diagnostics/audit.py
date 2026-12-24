"""Viste e verifica della catena di hash dell'audit (`GET /audit/events|export`).

Il modello ``AuditEvent`` non ha colonne dedicate per esito, run/progetto o
attore strutturato: l'evento persistito ha ``actor_type``/``actor_id``,
``action``, ``target``, ``details`` (già redatti dal repository) e la catena
``prev_hash``/``hash``. Le viste OpenAPI vengono quindi derivate in modo
dichiarato e conservativo:

- ``actor.type``: ``device``/``user``/``agent``/``plugin`` restano; ``runtime``,
  ``cli`` e ``local`` (attori non interattivi del daemon) diventano ``system``;
- ``outcome``: usa ``details["outcome"]`` se presente e valido, altrimenti lo
  deriva dall'azione (``*.denied``/``*_denied`` → ``denied``; ``*.failed``,
  ``*.error``, ``*.unavailable``, ``*.interrupted``, ``*.refresh_reuse``,
  ``*.quarantined`` → ``failure``; altrimenti ``success``);
- ``run_id``/``project_id``/``conversation_id``/``trace_id``: da ``details`` o,
  per run/progetto, dal ``target`` quando ha quel tipo.

I ``details`` vengono ri-redatti in uscita con il ``Redactor`` del processo
(difesa in profondità) e la verifica della catena ricalcola l'hash SHA-256
sugli stessi valori esportati, così l'export resta verificabile dal client.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from myagentd.core.logging import iso_z
from myagentd.core.pagination import clamp_limit, decode_cursor, encode_cursor
from myagentd.core.redaction import Redactor
from myagentd.db.models import AuditEvent
from myagentd.db.repositories import AuditRepository

OUTCOMES: tuple[str, ...] = ("success", "failure", "denied")
ACTOR_TYPES: tuple[str, ...] = ("device", "user", "agent", "system", "plugin")
_ACTOR_TYPE_MAP: dict[str, str] = {
    "device": "device",
    "user": "user",
    "agent": "agent",
    "plugin": "plugin",
    "system": "system",
    "runtime": "system",
    "cli": "system",
    "local": "system",
}
_DENIED_SUFFIXES: tuple[str, ...] = (".denied", "_denied")
_FAILURE_SUFFIXES: tuple[str, ...] = (
    ".failed",
    ".error",
    ".unavailable",
    ".interrupted",
    ".refresh_reuse",
    ".quarantined",
)
EXPORT_MAX_EVENTS = 10_000
"""Limite onesto di eventi per singolo export (oltre → export troncato + caveat)."""


@dataclass(frozen=True)
class AuditFilters:
    """Filtri comuni a `/audit/events` e `/audit/export`."""

    from_ts: datetime | None = None
    to_ts: datetime | None = None
    action: str | None = None
    outcome: str | None = None
    run_id: str | None = None
    project_id: str | None = None
    device_id: str | None = None

    def applied(self) -> dict[str, Any]:
        values: dict[str, Any] = {
            "from": iso_z(self.from_ts) if self.from_ts is not None else None,
            "to": iso_z(self.to_ts) if self.to_ts is not None else None,
            "action": self.action,
            "outcome": self.outcome,
            "run_id": self.run_id,
            "project_id": self.project_id,
            "device_id": self.device_id,
        }
        return {key: value for key, value in values.items() if value is not None}


def _aware_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _string_or_none(value: Any) -> str | None:
    if value is None or value == "":
        return None
    if isinstance(value, str):
        return value
    return None


def derive_outcome(action: str, details: Mapping[str, Any]) -> str:
    """Esito dell'evento: esplicito se presente, altrimenti derivato dall'azione."""

    explicit = details.get("outcome")
    if isinstance(explicit, str) and explicit in OUTCOMES:
        return explicit
    if action.endswith(_DENIED_SUFFIXES):
        return "denied"
    if action.endswith(_FAILURE_SUFFIXES):
        return "failure"
    return "success"


def _actor_view(event: AuditEvent) -> dict[str, Any]:
    actor_type = _ACTOR_TYPE_MAP.get(event.actor_type, "system")
    actor: dict[str, Any] = {"type": actor_type}
    if event.actor_id:
        if actor_type == "device":
            actor["device_id"] = event.actor_id
        elif actor_type == "agent":
            actor["agent_id"] = event.actor_id
        elif actor_type == "plugin":
            actor["plugin_id"] = event.actor_id
    return actor


def event_view(event: AuditEvent, redactor: Redactor) -> dict[str, Any]:
    """Vista ``AuditEvent`` conforme a OpenAPI, con ``details`` ri-redatti."""

    raw_details: dict[str, Any] = event.details if isinstance(event.details, dict) else {}
    redacted = redactor.redact(raw_details)
    details: dict[str, Any] = redacted if isinstance(redacted, dict) else {}
    view: dict[str, Any] = {
        "id": event.id,
        "seq": event.seq,
        "ts": iso_z(event.created_at),
        "actor": _actor_view(event),
        "action": event.action,
        "outcome": derive_outcome(event.action, raw_details),
        "details": details,
        "hash": event.hash,
        "prev_hash": event.prev_hash,
    }
    if event.target_type and event.target_id:
        view["target"] = {"type": event.target_type, "id": event.target_id}
    project_id = _string_or_none(raw_details.get("project_id"))
    if project_id is None and event.target_type == "project":
        project_id = event.target_id
    conversation_id = _string_or_none(raw_details.get("conversation_id"))
    run_id = _string_or_none(raw_details.get("run_id"))
    if run_id is None and event.target_type == "run":
        run_id = event.target_id
    trace_id = _string_or_none(raw_details.get("trace_id"))
    for key, value in (
        ("project_id", project_id),
        ("conversation_id", conversation_id),
        ("run_id", run_id),
        ("trace_id", trace_id),
    ):
        if value is not None:
            view[key] = value
    return view


def _event_matches(event: AuditEvent, view: Mapping[str, Any], filters: AuditFilters) -> bool:
    if filters.action is not None and event.action != filters.action:
        return False
    if filters.outcome is not None and view.get("outcome") != filters.outcome:
        return False
    if filters.run_id is not None and view.get("run_id") != filters.run_id:
        return False
    if filters.project_id is not None and view.get("project_id") != filters.project_id:
        return False
    if filters.device_id is not None:
        actor = view.get("actor")
        actor_device = actor.get("device_id") if isinstance(actor, Mapping) else None
        raw_details = event.details if isinstance(event.details, dict) else {}
        if actor_device != filters.device_id and raw_details.get("device_id") != filters.device_id:
            return False
    created_at = _aware_utc(event.created_at)
    if filters.from_ts is not None and created_at < _aware_utc(filters.from_ts):
        return False
    return filters.to_ts is None or created_at <= _aware_utc(filters.to_ts)


def list_audit_events(
    session: Session,
    *,
    workspace_id: str,
    redactor: Redactor,
    filters: AuditFilters,
    limit: int | None = None,
    after: str | None = None,
) -> dict[str, Any]:
    """Pagina di eventi di audit (ordine: più recenti prima, cursore ``created_at``/id)."""

    page_size = clamp_limit(limit)
    stmt = select(AuditEvent).where(AuditEvent.workspace_id == workspace_id)
    if filters.from_ts is not None:
        stmt = stmt.where(AuditEvent.created_at >= _aware_utc(filters.from_ts))
    if filters.to_ts is not None:
        stmt = stmt.where(AuditEvent.created_at <= _aware_utc(filters.to_ts))
    if filters.action is not None:
        stmt = stmt.where(AuditEvent.action == filters.action)
    if after:
        cursor_at, cursor_id = decode_cursor(after)
        stmt = stmt.where(
            (AuditEvent.created_at < cursor_at)
            | ((AuditEvent.created_at == cursor_at) & (AuditEvent.id < cursor_id))
        )
    stmt = stmt.order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
    items: list[dict[str, Any]] = []
    visible_last: AuditEvent | None = None
    for event in session.scalars(stmt):
        view = event_view(event, redactor)
        if not _event_matches(event, view, filters):
            continue
        if len(items) < page_size:
            visible_last = event
        items.append(view)
        if len(items) > page_size:
            break
    has_more = len(items) > page_size
    visible = items[:page_size]
    next_cursor = (
        encode_cursor(visible_last.created_at, visible_last.id)
        if has_more and visible_last is not None and page_size > 0
        else None
    )
    return {"items": visible, "next_cursor": next_cursor}


def _chain_payload(event: AuditEvent, details: Mapping[str, Any]) -> str:
    return json.dumps(
        {
            "id": event.id,
            "workspace_id": event.workspace_id,
            "actor_type": event.actor_type,
            "actor_id": event.actor_id,
            "action": event.action,
            "target_type": event.target_type,
            "target_id": event.target_id,
            "details": details,
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _chain_digest(event: AuditEvent, details: Mapping[str, Any]) -> str:
    payload = _chain_payload(event, details)
    return hashlib.sha256(f"{event.prev_hash}:{payload}".encode()).hexdigest()


def verify_chain(
    events: Sequence[AuditEvent], views: Sequence[Mapping[str, Any]]
) -> tuple[list[str], str | None]:
    """Verifica la catena completa del workspace sugli eventi esportati.

    Ritorna ``(errors, head_hash)``; nessun dettaglio sensibile negli errori.
    Gli hash vengono ricalcolati usando i ``details`` delle viste esportate
    (ri-redatti), quindi se la redazione in uscita cambiasse i dati rispetto a
    quelli persistiti la verifica fallirebbe in modo esplicito.
    """

    errors: list[str] = []
    previous: str | None = AuditRepository.GENESIS_HASH
    head_hash: str | None = None
    for index, (event, view) in enumerate(zip(events, views, strict=True)):
        if index == 0:
            if event.prev_hash not in (AuditRepository.GENESIS_HASH, None):
                errors.append(f"seq {event.seq}: prev_hash non è il genesis della catena")
        elif event.prev_hash != previous:
            errors.append(f"seq {event.seq}: prev_hash non collegato all'evento precedente")
        details = view.get("details")
        if not isinstance(details, Mapping):
            errors.append(f"seq {event.seq}: details non è un oggetto")
            details = {}
        expected_hash = _chain_digest(event, details)
        if expected_hash != event.hash:
            errors.append(f"seq {event.seq}: hash non corrisponde al contenuto dell'evento")
        previous = event.hash
        head_hash = event.hash
    return errors, head_hash


def export_audit(
    session: Session,
    *,
    workspace_id: str,
    redactor: Redactor,
    filters: AuditFilters,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Export ``AuditExport`` con verifica della catena e caveat espliciti.

    La verifica copre l'intera catena del workspace (non esiste ancora un
    checkpoint persistito: l'head è l'ultimo evento). ``verified`` è True solo
    se ogni evento ricalcola l'hash atteso e i ``prev_hash`` sono collegati.
    L'export può essere filtrato o troncato a ``EXPORT_MAX_EVENTS``: in quel
    caso i ``caveats`` lo dichiarano.
    """

    rows = list(
        session.scalars(
            select(AuditEvent).where(AuditEvent.workspace_id == workspace_id).order_by(AuditEvent.seq)
        )
    )
    all_views = [event_view(event, redactor) for event in rows]
    errors, _full_head_hash = verify_chain(rows, all_views)
    selected = [
        (event, view)
        for event, view in zip(rows, all_views, strict=True)
        if _event_matches(event, view, filters)
    ]
    caveats: list[str] = []
    truncated = len(selected) > EXPORT_MAX_EVENTS
    if truncated:
        selected = selected[:EXPORT_MAX_EVENTS]
        caveats.append(
            f"export_truncated: {len(selected)} eventi esportati su più di {EXPORT_MAX_EVENTS} "
            "corrispondenti; restringi i filtri per un export completo."
        )
    exported = [view for _, view in selected]
    if filters.applied() and len(selected) != len(rows):
        caveats.append(
            "export_filtrato: la catena verificata è quella completa del workspace; "
            "l'export contiene solo gli eventi corrispondenti ai filtri e i collegamenti "
            "prev_hash tra eventi non adiacenti non sono presenti."
        )
    if errors:
        caveats.append(
            "catena_non_integra: almeno un evento non supera la verifica; "
            "eseguire una verifica approfondita del database."
        )
    caveats.append(
        "checkpoint_non_persistito: non esiste ancora un checkpoint di audit separato; "
        "la verifica ricalcola l'intera catena e usa l'ultimo evento come head."
    )
    from_seq = selected[0][0].seq if selected else None
    to_seq = selected[-1][0].seq if selected else None
    exported_head = selected[-1][1]["hash"] if selected else None
    generated_at = _aware_utc(now) if now is not None else datetime.now(UTC)
    return {
        "exported_at": iso_z(generated_at),
        "filters": filters.applied(),
        "events": exported,
        "chain": {
            "algorithm": "sha256",
            "from_seq": from_seq,
            "to_seq": to_seq,
            "head_hash": exported_head,
            "verified": not errors,
            "errors": errors,
        },
        "caveats": caveats,
    }


__all__ = [
    "ACTOR_TYPES",
    "EXPORT_MAX_EVENTS",
    "OUTCOMES",
    "AuditFilters",
    "derive_outcome",
    "event_view",
    "export_audit",
    "list_audit_events",
    "verify_chain",
]
