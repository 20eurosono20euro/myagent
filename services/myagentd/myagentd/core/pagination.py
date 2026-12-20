"""Cursori di paginazione opachi (`?limit=&after=`, contratto §1).

Il cursore codifica `(created_at, id)` in base64url JSON: è opaco per il client
e stabile su ordinamento `created_at DESC, id DESC`. Valori non validi →
`validation_error` (400/422), mai SQL arbitrario.
"""

from __future__ import annotations

import base64
import json
from datetime import UTC, datetime

from myagentd.core.errors import AppError

MAX_LIMIT = 200
DEFAULT_LIMIT = 50


def encode_cursor(created_at: datetime, item_id: str) -> str:
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=UTC)
    payload = json.dumps(
        {"t": created_at.astimezone(UTC).isoformat(), "i": item_id},
        separators=(",", ":"),
    ).encode("utf-8")
    return base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")


def decode_cursor(cursor: str) -> tuple[datetime, str]:
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        raw = base64.urlsafe_b64decode(padded.encode("ascii"))
        data = json.loads(raw.decode("utf-8"))
        timestamp = datetime.fromisoformat(str(data["t"]))
        item_id = str(data["i"])
    except Exception as exc:
        raise AppError(
            "validation_error",
            status=400,
            detail="Cursore di paginazione non valido.",
            action="Ripeti la richiesta senza `after`.",
            errors=[{"field": "query.after", "message": "cursore non valido", "type": "value_error"}],
        ) from exc
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=UTC)
    if not item_id:
        raise AppError("validation_error", status=400, detail="Cursore di paginazione non valido.")
    return timestamp.astimezone(UTC), item_id


def clamp_limit(limit: int | None, *, default: int = DEFAULT_LIMIT, maximum: int = MAX_LIMIT) -> int:
    if limit is None:
        return default
    if limit < 1:
        raise AppError("validation_error", status=400, detail="`limit` deve essere >= 1.")
    return min(limit, maximum)


__all__ = ["DEFAULT_LIMIT", "MAX_LIMIT", "clamp_limit", "decode_cursor", "encode_cursor"]
