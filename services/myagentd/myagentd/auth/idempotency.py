"""Idempotenza delle operazioni auth/pairing (contratto §1, §3).

`idempotency_keys` conserva l'hash canonico del body e la risposta già data; il
replay con la stessa chiave e lo stesso body restituisce la stessa risposta,
senza rieseguire l'operazione. Body diverso → `409 idempotency_conflict`.

La risposta è cifrata con `ServerIdentity` (AES-256-GCM, AAD = scope+key):
token e codici di pairing non finiscono in chiaro in `idempotency_keys`.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from sqlalchemy.orm import Session

from myagentd.auth.identity import ServerIdentity
from myagentd.core.errors import AppError
from myagentd.core.logging import utc_now
from myagentd.db.base import utcnow
from myagentd.db.models import IdempotencyKey


@dataclass(frozen=True, slots=True)
class IdempotencyReplay:
    status: int
    body: dict[str, Any] | None


def _request_hash(body: Mapping[str, Any]) -> str:
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _is_sealed(value: object) -> bool:
    return isinstance(value, dict) and value.get("__enc__") == 1


class Idempotency:
    @staticmethod
    def lookup(
        session: Session,
        *,
        scope: str,
        key: str,
        body: Mapping[str, Any],
        identity: ServerIdentity,
    ) -> IdempotencyReplay | None:
        row = session.get(IdempotencyKey, (scope, key))
        if row is None:
            return None
        now = utc_now()
        if row.expires_at is not None and row.expires_at <= now:
            session.delete(row)
            session.flush()
            return None
        if row.request_hash != _request_hash(body):
            raise AppError(
                "idempotency_conflict",
                detail="Idempotency-Key già utilizzata con una richiesta diversa.",
                action="Usa una nuova Idempotency-Key per una richiesta diversa.",
            )
        payload: Any = row.response_body
        if _is_sealed(payload):
            try:
                payload = identity.open_json(payload, scope=scope, key=key)
            except Exception as exc:
                raise AppError(
                    "idempotency_conflict",
                    detail="La risposta idempotente salvata non è più decifrabile.",
                    action="Ripeti l'operazione con una nuova Idempotency-Key.",
                ) from exc
        return IdempotencyReplay(status=int(row.response_status or 200), body=payload)

    @staticmethod
    def store(
        session: Session,
        *,
        scope: str,
        key: str,
        body: Mapping[str, Any],
        status: int,
        response: dict[str, Any] | None,
        identity: ServerIdentity,
        ttl_seconds: int,
    ) -> None:
        sealed = identity.seal_json(response, scope=scope, key=key) if response is not None else None
        expires_at = utc_now() + timedelta(seconds=ttl_seconds)
        row = session.get(IdempotencyKey, (scope, key))
        if row is None:
            row = IdempotencyKey(
                scope=scope,
                key=key,
                request_hash=_request_hash(body),
                response_status=status,
                response_body=sealed,
                expires_at=expires_at,
                created_at=utcnow(),
            )
            session.add(row)
        else:
            row.request_hash = _request_hash(body)
            row.response_status = status
            row.response_body = sealed
            row.expires_at = expires_at
        session.flush()


__all__ = ["Idempotency", "IdempotencyReplay"]
