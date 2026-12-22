"""Route B-07: conversazioni, messaggi, SSE `/events`, ticket e usage.

- Conversazioni: `GET/POST /conversations`, `GET/PATCH/DELETE /conversations/{id}`;
- Messaggi: `GET/POST /conversations/{id}/messages` (Idempotency-Key obbligatoria;
  il POST crea il turno e accoda un run `chat` o `agent`, risposta `202` con
  `{run_id, user_message_id, assistant_message_id}`);
- Eventi SSE: `GET /events` con `id: <seq>`, `event: <type>`,
  `data: <EventEnvelope>`, filtri `run_id`/`conversation_id`/`project_id`,
  `after` o `Last-Event-ID`, heartbeat e timeout; `POST /events/ticket` per
  `EventSource`;
- Usage: `GET /usage/events`, `GET /usage/summary`.
"""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy import select

from myagentd.api.deps import (
    assert_scope,
    get_container,
    json_responder,
    optional_auth,
    require_read,
    require_write,
    run_action,
)
from myagentd.api.limits import LimitedStreamingResponse, StreamConnectionLimiter
from myagentd.api.schemas import ConversationCreate, ConversationUpdate, MessageCreateRequest
from myagentd.auth.rate_limit import rate_limit_headers
from myagentd.auth.tokens import AuthContext
from myagentd.core.errors import AppError, unauthenticated, validation_error
from myagentd.core.logging import iso_z
from myagentd.core.version import API_PREFIX
from myagentd.db.models import EventRecord
from myagentd.db.repositories import EventRepository

router = APIRouter(prefix=API_PREFIX, tags=["conversations"])


def _json(view: dict[str, Any], *, status: int = 200, location: str | None = None) -> JSONResponse:
    headers = {"Location": location} if location else {}
    return JSONResponse(status_code=status, content=view, headers=headers)


# =========================================================================
# Conversazioni
# =========================================================================
@router.post("/conversations", status_code=201, summary="Crea una conversazione")
def create_conversation(
    request: Request, body: ConversationCreate, actor: AuthContext = Depends(require_write)
) -> Response:
    container = get_container(request)
    payload = body.model_dump()

    def action(session: Any) -> dict[str, Any]:
        return container.chats.create_conversation(session, actor=actor, data=payload)

    return run_action(
        request,
        scope="conversations.create",
        body=payload,
        action=action,
        success_status=201,
        idempotency="optional",
        respond=json_responder(location=lambda view: f"{API_PREFIX}/conversations/{view['id']}"),
    )


@router.get("/conversations", summary="Elenco conversazioni (ricerca FTS con q)")
def list_conversations(
    request: Request,
    q: str | None = Query(default=None, max_length=200),
    project_id: str | None = Query(default=None, max_length=80),
    limit: int | None = Query(default=None, ge=1, le=200),
    after: str | None = Query(default=None, max_length=512),
    actor: AuthContext = Depends(require_read),
) -> dict[str, Any]:
    container = get_container(request)
    with container.db.session() as session:
        return container.chats.list_conversations(
            session, actor=actor, q=q, project_id=project_id, limit=limit, after=after
        )


@router.get("/conversations/{conversation_id}", summary="Dettaglio conversazione")
def get_conversation(
    request: Request, conversation_id: str, actor: AuthContext = Depends(require_read)
) -> dict[str, Any]:
    container = get_container(request)
    with container.db.session() as session:
        return container.chats.get_conversation(session, actor=actor, conversation_id=conversation_id)


@router.patch("/conversations/{conversation_id}", summary="Modifica titolo/modello/archiviazione")
def update_conversation(
    request: Request,
    conversation_id: str,
    body: ConversationUpdate,
    actor: AuthContext = Depends(require_write),
) -> dict[str, Any]:
    container = get_container(request)
    with container.db.session() as session:
        return container.chats.update_conversation(
            session,
            actor=actor,
            conversation_id=conversation_id,
            data=body.model_dump(exclude_unset=True),
        )


@router.delete("/conversations/{conversation_id}", status_code=204, summary="Elimina una conversazione")
def delete_conversation(
    request: Request, conversation_id: str, actor: AuthContext = Depends(require_write)
) -> Response:
    container = get_container(request)
    with container.db.session() as session:
        container.chats.delete_conversation(session, actor=actor, conversation_id=conversation_id)
    return Response(status_code=204)


# =========================================================================
# Messaggi
# =========================================================================
@router.get("/conversations/{conversation_id}/messages", summary="Messaggi della conversazione")
def list_messages(
    request: Request,
    conversation_id: str,
    limit: int | None = Query(default=None, ge=1, le=200),
    after: str | None = Query(default=None, max_length=512),
    actor: AuthContext = Depends(require_read),
) -> dict[str, Any]:
    container = get_container(request)
    with container.db.session() as session:
        return container.chats.list_messages(
            session, actor=actor, conversation_id=conversation_id, limit=limit, after=after
        )


@router.post(
    "/conversations/{conversation_id}/messages",
    status_code=202,
    summary="Nuovo turno: messaggio utente + placeholder assistente + run (chat o agent)",
)
def create_message(
    request: Request,
    conversation_id: str,
    body: MessageCreateRequest,
    actor: AuthContext = Depends(require_write),
) -> Response:
    payload = body.model_dump()

    def action(session: Any) -> dict[str, Any]:
        return get_container(request).chats.create_turn(
            session, actor=actor, conversation_id=conversation_id, data=payload
        )

    return run_action(
        request,
        scope="conversations.messages",
        body={"conversation_id": conversation_id, **payload},
        action=action,
        success_status=202,
        idempotency="required",
    )


# =========================================================================
# Usage
# =========================================================================
@router.get("/usage/events", summary="Ledger paginato delle chiamate ai provider")
def list_usage_events(
    request: Request,
    from_: str | None = Query(default=None, alias="from", max_length=40),
    to: str | None = Query(default=None, max_length=40),
    provider_id: str | None = Query(default=None, max_length=80),
    credential_id: str | None = Query(default=None, max_length=80),
    model: str | None = Query(default=None, max_length=200),
    run_id: str | None = Query(default=None, max_length=80),
    project_id: str | None = Query(default=None, max_length=80),
    limit: int | None = Query(default=None, ge=1, le=200),
    after: str | None = Query(default=None, max_length=512),
    actor: AuthContext = Depends(require_read),
) -> dict[str, Any]:
    container = get_container(request)
    with container.db.session() as session:
        return container.chats.list_usage_events(
            session,
            actor=actor,
            from_raw=from_,
            to_raw=to,
            provider_id=provider_id,
            credential_id=credential_id,
            model=model,
            run_id=run_id,
            project_id=project_id,
            limit=limit,
            after=after,
        )


@router.get("/usage/summary", summary="Riepilogo usage per finestra/provider/modello/credenziale/run")
def usage_summary(
    request: Request,
    from_: str | None = Query(default=None, alias="from", max_length=40),
    to: str | None = Query(default=None, max_length=40),
    project_id: str | None = Query(default=None, max_length=80),
    run_id: str | None = Query(default=None, max_length=80),
    actor: AuthContext = Depends(require_read),
) -> dict[str, Any]:
    container = get_container(request)
    with container.db.session() as session:
        return container.chats.usage_summary(
            session, actor=actor, from_raw=from_, to_raw=to, project_id=project_id, run_id=run_id
        )


# =========================================================================
# Eventi SSE
# =========================================================================
@router.post("/events/ticket", status_code=201, summary="Ticket monouso per aprire /events via EventSource")
def create_events_ticket(request: Request, actor: AuthContext = Depends(require_read)) -> JSONResponse:
    container = get_container(request)
    settings = container.settings
    result = container.auth.rate_limiter.check(
        "events_ticket",
        f"device:{actor.device_id}",
        limit=settings.rate_limit_event_ticket_per_minute,
        window_seconds=60,
    )
    if not result.allowed:
        raise AppError(
            "rate_limited",
            status=429,
            detail="Troppi ticket SSE richiesti. Riprova più tardi.",
            action=f"Riprova tra {max(1, result.reset_after)} secondi.",
            headers=rate_limit_headers(result),
        )
    ticket = container.chats.issue_stream_ticket(actor.workspace_id, device_id=actor.device_id)
    headers = rate_limit_headers(result)
    headers["Cache-Control"] = "no-store"
    return JSONResponse(status_code=201, content=ticket, headers=headers)


def _event_envelope(event: EventRecord) -> dict[str, Any]:
    data = event.data or {}
    envelope: dict[str, Any] = {
        "id": event.id,
        "seq": event.seq,
        "ts": iso_z(event.ts),
        "type": event.type,
        "workspace_id": event.workspace_id,
        "data": data,
        "schema_version": event.schema_version,
    }
    if event.run_id is not None:
        envelope["run_id"] = event.run_id
    if event.conversation_id is not None:
        envelope["conversation_id"] = event.conversation_id
    if event.project_id is not None:
        envelope["project_id"] = event.project_id
    step_id = data.get("step_id")
    if isinstance(step_id, str) and step_id:
        envelope["step_id"] = step_id
    return envelope


def _sse_frame(event: EventRecord) -> str:
    data = json.dumps(_event_envelope(event), ensure_ascii=False, separators=(",", ":"))
    return f"id: {event.seq}\nevent: {event.type}\ndata: {data}\n\n"


@router.get("/events", summary="Stream SSE degli eventi (filtri run/conversazione/progetto)")
async def stream_events(
    request: Request,
    run_id: str | None = Query(default=None, max_length=80),
    conversation_id: str | None = Query(default=None, max_length=80),
    project_id: str | None = Query(default=None, max_length=80),
    after: str | None = Query(default=None, max_length=32),
    ticket: str | None = Query(default=None, max_length=128),
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
    actor: AuthContext | None = Depends(optional_auth),
) -> LimitedStreamingResponse:
    container = get_container(request)
    settings = container.settings
    stream_key: str
    workspace_id: str | None
    if actor is not None:
        assert_scope(actor, "read")
        workspace_id = actor.workspace_id
        stream_key = f"device:{actor.device_id}"
    else:
        workspace_id = None
        if not ticket:
            raise unauthenticated(
                "Autenticazione richiesta: Bearer token oppure ticket SSE monouso (?ticket=...)."
            )
        consumed = container.chats.consume_stream_ticket(ticket)
        if consumed is None:
            raise unauthenticated("Ticket SSE non valido, scaduto o già utilizzato.")
        workspace_id, ticket_device_id = consumed
        # F-13: il ticket è legato al dispositivo che lo ha emesso, quindi il
        # limite connessioni/rate resta per device anche senza Authorization;
        # fallback per-workspace solo per ticket storici senza device.
        stream_key = f"device:{ticket_device_id}" if ticket_device_id else f"workspace:{workspace_id}"
    cursor_raw = after if after is not None else last_event_id
    cursor = 0
    if cursor_raw is not None and cursor_raw != "":
        try:
            cursor = int(cursor_raw)
        except ValueError as exc:
            raise validation_error("`after`/`Last-Event-ID` deve essere un intero (seq).") from exc
        if cursor < 0:
            raise validation_error("`after`/`Last-Event-ID` non può essere negativo.")
    with container.db.session() as session:
        events_repo = EventRepository(session)
        # F-13: cursore e gap calcolati sul solo workspace, non sul MAX(seq)
        # globale (multi-workspace non espone conteggi/eventi altrui).
        latest = events_repo.latest_seq(workspace_id)
        newer = events_repo.count_after(workspace_id, cursor)
    if cursor > latest or newer > settings.event_stream_max_gap:
        raise AppError(
            "event_cursor_expired",
            detail="Il cursore eventi è troppo vecchio o non valido: ricarica lo stato e riapri lo stream.",
            action="Ricarica run/conversazione da /runs o /conversations e riapri /events senza `after` (o con after=0).",
        )
    limiter: StreamConnectionLimiter = request.app.state.stream_limiter
    if not limiter.try_acquire(stream_key, limit=settings.event_max_connections_per_device):
        raise AppError(
            "rate_limited",
            status=429,
            detail="Troppe connessioni SSE aperte per questo dispositivo o workspace.",
            action="Chiudi uno stream esistente e riprova.",
            headers={"Retry-After": "5"},
        )

    def _fetch(after_seq: int) -> list[EventRecord]:
        with container.db.session() as session:
            stmt = select(EventRecord).where(
                EventRecord.workspace_id == workspace_id, EventRecord.seq > after_seq
            )
            if run_id:
                stmt = stmt.where(EventRecord.run_id == run_id)
            if conversation_id:
                stmt = stmt.where(EventRecord.conversation_id == conversation_id)
            if project_id:
                stmt = stmt.where(EventRecord.project_id == project_id)
            rows = list(session.scalars(stmt.order_by(EventRecord.seq.asc()).limit(500)))
            for row in rows:
                session.expunge(row)
            return rows

    async def _stream() -> AsyncIterator[str]:
        last = cursor
        started = time.monotonic()
        last_emit = started
        while True:
            try:
                batch = await asyncio.to_thread(_fetch, last)
            except Exception:
                batch = []
            if batch:
                for event in batch:
                    last = event.seq
                    last_emit = time.monotonic()
                    yield _sse_frame(event)
                if time.monotonic() - started >= settings.event_stream_max_seconds:
                    break
                continue
            if time.monotonic() - started >= settings.event_stream_max_seconds:
                break
            if time.monotonic() - last_emit >= settings.event_heartbeat_seconds:
                last_emit = time.monotonic()
                yield ": heartbeat\n\n"
            await asyncio.sleep(settings.event_poll_seconds)

    headers = {"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"}
    return LimitedStreamingResponse(
        _stream(),
        media_type="text/event-stream",
        headers=headers,
        limiter=limiter,
        key=stream_key,
    )


__all__ = ["router"]
