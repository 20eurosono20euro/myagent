"""Indice full-text FTS5 per la ricerca nelle conversazioni (B-07).

La tabella virtuale `conversation_fts(conversation_id UNINDEXED, message_id
UNINDEXED, content, tokenize='unicode61')` è creata dalla migrazione iniziale e
non è un modello SQLAlchemy. La ricerca è *sanificata*: ogni termine viene
quotato e i termini sono combinati con AND; non si passa mai la query grezza a
MATCH. Se l'indice non è disponibile (DB vecchio/ricostruito) le funzioni
ritornano `None`/no-op e il chiamante ricade su una ricerca LIKE.
"""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session


def _ignore(_: object) -> None:
    return None


def fts_upsert(session: Session, *, conversation_id: str, message_id: str, content: str) -> None:
    """(Ri)indicizza il contenuto testuale di un messaggio."""

    try:
        session.execute(text("DELETE FROM conversation_fts WHERE message_id = :mid"), {"mid": message_id})
        session.execute(
            text(
                "INSERT INTO conversation_fts(conversation_id, message_id, content) "
                "VALUES (:cid, :mid, :content)"
            ),
            {"cid": conversation_id, "mid": message_id, "content": content},
        )
    except OperationalError:
        _ignore(None)


def fts_delete_message(session: Session, message_id: str) -> None:
    try:
        session.execute(text("DELETE FROM conversation_fts WHERE message_id = :mid"), {"mid": message_id})
    except OperationalError:
        _ignore(None)


def fts_delete_conversation(session: Session, conversation_id: str) -> None:
    try:
        session.execute(
            text("DELETE FROM conversation_fts WHERE conversation_id = :cid"), {"cid": conversation_id}
        )
    except OperationalError:
        _ignore(None)


def sanitize_match_query(query: str, *, max_terms: int = 10) -> str:
    """Trasforma la query utente in un'espressione MATCH sicura (termini quotati, AND)."""

    terms = [term for term in query.replace('"', " ").split() if term.strip()]
    terms = terms[:max_terms]
    if not terms:
        return ""
    return " AND ".join('"' + term.replace('"', '""') + '"' for term in terms)


def fts_search(session: Session, query: str) -> list[str] | None:
    """ID delle conversazioni che contengono tutti i termini, o None se FTS non disponibile."""

    match = sanitize_match_query(query)
    if not match:
        return []
    try:
        rows = session.execute(
            text("SELECT DISTINCT conversation_id FROM conversation_fts WHERE conversation_fts MATCH :q"),
            {"q": match},
        )
        return [str(row[0]) for row in rows]
    except OperationalError:
        return None


__all__ = [
    "fts_delete_conversation",
    "fts_delete_message",
    "fts_search",
    "fts_upsert",
    "sanitize_match_query",
]
