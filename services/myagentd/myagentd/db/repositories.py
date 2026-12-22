"""Repository tipizzati: l'unico punto che parla con SQLAlchemy (architettura §4)."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from myagentd.core.ids import new_id
from myagentd.core.redaction import Redactor, get_process_redactor
from myagentd.db.base import utcnow
from myagentd.db.models import (
    AuditEvent,
    Credential,
    Device,
    EventRecord,
    Provider,
    QuotaGroup,
    Workspace,
)

LOCAL_WORKSPACE_ID = "ws_local"
LOCAL_WORKSPACE_NAME = "Workspace locale"


class WorkspaceRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, workspace_id: str) -> Workspace | None:
        return self.session.get(Workspace, workspace_id)

    def get_or_create_local(self) -> Workspace:
        """Restituisce il workspace locale unico della v1, creandolo se serve."""

        workspace = self.session.get(Workspace, LOCAL_WORKSPACE_ID)
        if workspace is None:
            workspace = Workspace(id=LOCAL_WORKSPACE_ID, name=LOCAL_WORKSPACE_NAME)
            self.session.add(workspace)
            self.session.flush()
        return workspace


class ProviderRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, provider_id: str) -> Provider | None:
        return self.session.get(Provider, provider_id)

    def list_all(self) -> list[Provider]:
        return list(self.session.scalars(select(Provider).order_by(Provider.created_at)))

    def create(
        self,
        *,
        workspace_id: str,
        name: str,
        kind: str,
        base_url: str | None = None,
        auth_scheme: str | None = None,
        strategy: str = "priority",
        enabled: bool = True,
        adapter_options: dict[str, Any] | None = None,
    ) -> Provider:
        provider = Provider(
            id=new_id("prov"),
            workspace_id=workspace_id,
            name=name,
            kind=kind,
            base_url=base_url,
            auth_scheme=auth_scheme,
            adapter_options=adapter_options or {},
            strategy=strategy,
            enabled=enabled,
        )
        self.session.add(provider)
        self.session.flush()
        return provider


class QuotaGroupRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create(self, *, workspace_id: str, name: str, **limits: Any) -> QuotaGroup:
        group = QuotaGroup(id=new_id("qg"), workspace_id=workspace_id, name=name, **limits)
        self.session.add(group)
        self.session.flush()
        return group


class CredentialRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, credential_id: str) -> Credential | None:
        return self.session.get(Credential, credential_id)

    def list_for_provider(self, provider_id: str) -> list[Credential]:
        stmt = select(Credential).where(Credential.provider_id == provider_id).order_by(Credential.created_at)
        return list(self.session.scalars(stmt))

    def create(
        self,
        *,
        workspace_id: str,
        provider_id: str,
        label: str,
        masked: str,
        fingerprint: str,
        priority: int = 100,
        weight: int = 1,
        quota_group_id: str | None = None,
    ) -> Credential:
        credential = Credential(
            id=new_id("cred"),
            workspace_id=workspace_id,
            provider_id=provider_id,
            label=label,
            masked=masked,
            fingerprint=fingerprint,
            priority=priority,
            weight=weight,
            quota_group_id=quota_group_id,
        )
        self.session.add(credential)
        self.session.flush()
        return credential

    def next_secret_version(self, credential_id: str) -> int:
        credential = self.session.get(Credential, credential_id)
        if credential is None:
            raise KeyError(credential_id)
        return credential.secret_version + 1


class DeviceRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, device_id: str) -> Device | None:
        return self.session.get(Device, device_id)

    def create(
        self,
        *,
        workspace_id: str,
        device_id: str,
        name: str = "device",
        platform: str = "test",
        scope: str = "operator",
    ) -> Device:
        device = Device(
            id=device_id,
            workspace_id=workspace_id,
            name=name,
            platform=platform,
            scope=scope,
        )
        self.session.add(device)
        self.session.flush()
        return device


class AuditRepository:
    """Audit append-only con hash chain (docs/03-security.md §12)."""

    GENESIS_HASH = "0" * 64

    def __init__(self, session: Session, redactor: Redactor | None = None) -> None:
        self.session = session
        # Redazione centralizzata (F-06/N-01): nessun chiamante può persistere
        # segreti in `details`, anche se dimentica di redigere. Il chiamante può
        # passare il proprio Redactor; altrimenti si usa quello attivo del
        # processo (lo stesso iniettato nel container) o `default_redactor`.
        self.redactor = redactor or get_process_redactor()

    def _last_hash(self, workspace_id: str) -> str:
        stmt = (
            select(AuditEvent.hash)
            .where(AuditEvent.workspace_id == workspace_id)
            .order_by(AuditEvent.seq.desc())
            .limit(1)
        )
        return self.session.scalar(stmt) or self.GENESIS_HASH

    def append(
        self,
        *,
        workspace_id: str,
        actor_type: str,
        actor_id: str | None,
        action: str,
        target_type: str | None = None,
        target_id: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> AuditEvent:
        prev_hash = self._last_hash(workspace_id)
        event_id = new_id("aud")
        redacted = self.redactor.redact(details or {})
        safe_details: dict[str, Any] = redacted if isinstance(redacted, dict) else {}
        payload = json.dumps(
            {
                "id": event_id,
                "workspace_id": workspace_id,
                "actor_type": actor_type,
                "actor_id": actor_id,
                "action": action,
                "target_type": target_type,
                "target_id": target_id,
                "details": safe_details,
            },
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
        digest = hashlib.sha256(f"{prev_hash}:{payload}".encode()).hexdigest()
        event = AuditEvent(
            id=event_id,
            workspace_id=workspace_id,
            actor_type=actor_type,
            actor_id=actor_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            details=safe_details,
            prev_hash=prev_hash,
            hash=digest,
        )
        self.session.add(event)
        self.session.flush()
        return event


class EventRepository:
    """Persistenza eventi SSE (contratto §7.2)."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def append(
        self,
        *,
        workspace_id: str,
        type: str,
        data: dict[str, Any],
        run_id: str | None = None,
        conversation_id: str | None = None,
        project_id: str | None = None,
        schema_version: int = 1,
    ) -> EventRecord:
        event = EventRecord(
            id=new_id("evt"),
            workspace_id=workspace_id,
            run_id=run_id,
            conversation_id=conversation_id,
            project_id=project_id,
            type=type,
            ts=utcnow(),
            data=data,
            schema_version=schema_version,
        )
        self.session.add(event)
        self.session.flush()
        return event

    def latest_seq(self, workspace_id: str | None = None) -> int:
        if workspace_id is None:
            value = self.session.scalar(text("SELECT COALESCE(MAX(seq), 0) FROM events"))
            return int(value or 0)
        value = self.session.scalar(
            select(func.coalesce(func.max(EventRecord.seq), 0)).where(
                EventRecord.workspace_id == workspace_id
            )
        )
        return int(value or 0)

    def count_after(self, workspace_id: str, cursor: int) -> int:
        """Numero di eventi del workspace con `seq > cursor` (per il gap del cursore SSE)."""

        value = self.session.scalar(
            select(func.count())
            .select_from(EventRecord)
            .where(EventRecord.workspace_id == workspace_id, EventRecord.seq > cursor)
        )
        return int(value or 0)


__all__ = [
    "LOCAL_WORKSPACE_ID",
    "LOCAL_WORKSPACE_NAME",
    "AuditRepository",
    "CredentialRepository",
    "DeviceRepository",
    "EventRepository",
    "ProviderRepository",
    "QuotaGroupRepository",
    "WorkspaceRepository",
]
