"""Registro centralizzato dei comandi slash (`GET /commands`, contratto §6.1).

Il registro è statico e onesto: un comando è ``available`` solo se esiste
un'azione reale (UI o backend) che lo esegue; tutto il resto è ``planned`` con
un ``reason`` esplicito e non deve essere presentato come funzionante. Nessun
comando viene eseguito da questo endpoint.

Allineamento con la palette locale della UI desktop (branch Muse
``apps/desktop/src/components/SlashCommands.tsx``): i cinque comandi di
navigazione reali (``/nuova``, ``/conversazioni``, ``/provider``,
``/utilizzo``, ``/stato``) sono ``available`` perché aprono viste/azioni reali;
``/help`` è ``available`` perché il client lo genera da questo registro.
``/compact``, ``/export``, ``/import``, ``/files`` e ``/memory`` restano
``planned``: gli endpoint backend corrispondenti non esistono ancora.
"""

from __future__ import annotations

import base64
import binascii
import json
from typing import Any

from fastapi import APIRouter, Depends, Query, Request

from myagentd.api.deps import require_read
from myagentd.auth.tokens import AuthContext
from myagentd.core.errors import validation_error
from myagentd.core.version import API_PREFIX

router = APIRouter(prefix=API_PREFIX, tags=["commands"])

_CURSOR_PREFIX = "commands:"


def _command(
    command_id: str,
    name: str,
    description: str,
    category: str,
    *,
    available: bool,
    reason: str | None = None,
) -> dict[str, Any]:
    return {
        "id": command_id,
        "name": name,
        "description": description,
        "category": category,
        "availability": "available" if available else "planned",
        "available": available,
        "origin": "builtin",
        "plugin_id": None,
        "reason": reason,
    }


# Registro ordinato: prima i comandi disponibili, poi i pianificati.
COMMANDS: tuple[dict[str, Any], ...] = (
    _command(
        "cmd_help",
        "/help",
        "Mostra l'elenco dei comandi disponibili e pianificati, generato da questo registro.",
        "help",
        available=True,
    ),
    _command(
        "cmd_nuova",
        "/nuova",
        "Apre una nuova conversazione.",
        "navigation",
        available=True,
    ),
    _command(
        "cmd_conversazioni",
        "/conversazioni",
        "Apre l'elenco delle conversazioni.",
        "navigation",
        available=True,
    ),
    _command(
        "cmd_provider",
        "/provider",
        "Apre la vista Provider e chiavi.",
        "navigation",
        available=True,
    ),
    _command(
        "cmd_utilizzo",
        "/utilizzo",
        "Apre la vista Utilizzo e costi.",
        "navigation",
        available=True,
    ),
    _command(
        "cmd_stato",
        "/stato",
        "Apre la vista Stato e diagnostica.",
        "navigation",
        available=True,
    ),
    _command(
        "cmd_compact",
        "/compact",
        "Compatta il contesto della conversazione con un riepilogo.",
        "chat",
        available=False,
        reason="Endpoint di compaction della conversazione non ancora implementato.",
    ),
    _command(
        "cmd_export",
        "/export",
        "Esporta la conversazione in Markdown o JSON.",
        "chat",
        available=False,
        reason="Endpoint di export della conversazione non ancora implementato.",
    ),
    _command(
        "cmd_import",
        "/import",
        "Importa una conversazione esportata.",
        "chat",
        available=False,
        reason="Endpoint di import della conversazione non ancora implementato.",
    ),
    _command(
        "cmd_files",
        "/files",
        "Allega un file alla conversazione.",
        "tools",
        available=False,
        reason="Endpoint `/files` non ancora implementato: gli allegati non sono disponibili.",
    ),
    _command(
        "cmd_memory",
        "/memory",
        "Consulta o gestisci la memoria del progetto.",
        "memory",
        available=False,
        reason="Endpoint `/memory/*` non ancora implementati: la memoria non è disponibile.",
    ),
)


def _encode_cursor(offset: int) -> str:
    raw = json.dumps({"offset": offset}, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _decode_cursor(cursor: str) -> int:
    padded = cursor + "=" * (-len(cursor) % 4)
    try:
        decoded = base64.urlsafe_b64decode(padded.encode("ascii"))
        payload = json.loads(decoded.decode("utf-8"))
        offset = payload["offset"]
    except (ValueError, KeyError, TypeError, binascii.Error, UnicodeDecodeError) as exc:
        raise validation_error("`after` non è un cursore valido.") from exc
    if not isinstance(offset, int) or isinstance(offset, bool) or offset < 0 or offset > len(COMMANDS):
        raise validation_error("`after` non è un cursore valido.")
    return offset


@router.get("/commands", summary="Registro centralizzato dei comandi slash")
def list_commands(
    request: Request,
    limit: int | None = Query(default=None, ge=1, le=200),
    after: str | None = Query(default=None, max_length=512),
    actor: AuthContext = Depends(require_read),
) -> dict[str, Any]:
    _ = actor
    _ = request
    page_size = 50 if limit is None else limit
    offset = _decode_cursor(after) if after is not None else 0
    page = list(COMMANDS[offset : offset + page_size])
    next_offset = offset + len(page)
    next_cursor = _encode_cursor(next_offset) if next_offset < len(COMMANDS) else None
    return {"items": page, "next_cursor": next_cursor}


__all__ = ["COMMANDS", "router"]
