"""Conversazioni, messaggi, ricerca FTS, export/import, usage e ticket SSE (B-07).

- `Conversation`: creazione/elenco/dettaglio/modifica/eliminazione (soft delete);
- `Message`: elenco paginato e creazione di un turno (`POST .../messages`) che
  crea il messaggio utente, il placeholder assistente e un `Run` (`chat` o
  `agent`) eseguito dal worker; `client_message_id` deduplica i retry;
- export (`POST .../export`): documento JSON `ConversationExport` o Markdown
  con segreti redatti, limitato per numero di messaggi (ultimi N, `truncated`);
- import (`POST /conversations/import`): ricrea conversazione e messaggi da un
  `ConversationExport` validato, senza eseguire tool né riattivare run;
- compattazione (`POST .../compact`): il motore non ha ancora un job di
  compattazione, quindi l'operazione rifiuta con `409 invalid_state` senza
  avviare run (nessun riepilogo finto);
- ricerca: FTS5 sui messaggi (titolo in LIKE) con fallback LIKE;
- usage: `GET /usage/events` (ledger paginato) e `GET /usage/summary` (totali
  con scomposizione measured/estimated per provider/modello/credenziale/run);
- ticket SSE monouso per `EventSource` (`POST /events/ticket`), in memoria;
- l'idempotenza HTTP di `POST .../messages` (Idempotency-Key obbligatoria) è
  gestita dal router con `run_action`.
"""

from __future__ import annotations

import json
import secrets
import threading
import uuid
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, NoReturn

from sqlalchemy import Text, and_, cast, func, or_, select
from sqlalchemy.orm import Session

from myagentd.auth.tokens import AuthContext
from myagentd.core.decimals import decimal_str, to_decimal
from myagentd.core.errors import AppError, not_found, validation_error
from myagentd.core.fts import fts_delete_conversation, fts_search, fts_upsert
from myagentd.core.ids import new_id, new_trace_id
from myagentd.core.logging import iso_z, utc_now
from myagentd.core.pagination import clamp_limit, decode_cursor, encode_cursor
from myagentd.core.redaction import Redactor, default_redactor
from myagentd.core.settings import Settings
from myagentd.db.models import Conversation, Message, ModelEntry, Project, Provider, Run, UsageEvent
from myagentd.db.repositories import AuditRepository, EventRepository
from myagentd.policy.engine import normalize_autonomy

ACTIVE_RUN_STATUSES = (
    "queued",
    "planning",
    "running",
    "waiting_approval",
    "waiting_input",
    "paused",
    "verifying",
)
CONVERSATION_STATUSES = ("active", "archived")
MESSAGE_ROLES = ("user", "assistant", "system", "tool")
MESSAGE_STATUSES = ("pending", "streaming", "complete", "cancelled", "failed")
MAX_MESSAGE_CHARS = 200_000
# Limiti export/import: l'export tronca agli ultimi N messaggi (`truncated`),
# l'import rifiuta con 413 oltre N messaggi o oltre il totale di caratteri.
MAX_EXPORT_MESSAGES = 500
MAX_IMPORT_MESSAGES = 500
MAX_IMPORT_TOTAL_CHARS = 1_000_000
# Blocchi che referenziano file: nell'import richiederebbero file già presenti
# e autorizzati; il sottosistema file non esiste ancora, quindi si rifiutano.
UNSUPPORTED_IMPORT_BLOCKS = ("image", "file")


def _like_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _coerce_datetime(value: Any, *, field: str) -> datetime:
    """Converte una data ISO/Pydantic in datetime UTC (naive = UTC)."""

    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise validation_error(f"`{field}` deve essere una data ISO 8601.") from exc
    else:
        raise validation_error(f"`{field}` deve essere una data ISO 8601.")
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _content_blocks(content: Any) -> list[dict[str, Any]]:
    """Normalizza il contenuto importato in blocchi persistibili (solo forma)."""

    if isinstance(content, str):
        return [{"type": "text", "text": content}] if content else []
    if not isinstance(content, list):
        raise validation_error("`content` del messaggio deve essere testo o lista di blocchi.")
    blocks: list[dict[str, Any]] = []
    for item in content:
        if not isinstance(item, Mapping) or not isinstance(item.get("type"), str):
            raise validation_error("Blocco di contenuto non valido.")
        block_type = item["type"]
        if block_type in UNSUPPORTED_IMPORT_BLOCKS:
            raise validation_error(
                "I blocchi `image`/`file` non sono supportati nell'import in questa fase: "
                "gli allegati devono essere già presenti e autorizzati."
            )
        blocks.append({str(key): value for key, value in item.items()})
    return blocks


def _content_text(blocks: list[dict[str, Any]]) -> str:
    """Testo indicizzabile in FTS e usato per l'anteprima (già redatto prima)."""

    parts: list[str] = []
    for block in blocks:
        block_type = block.get("type")
        if block_type == "text":
            parts.append(str(block.get("text") or ""))
        elif block_type == "tool_call":
            parts.append(str(block.get("tool_name") or ""))
            parts.append(str(block.get("result_preview") or ""))
        elif block_type == "tool_result":
            parts.append(str(block.get("summary") or ""))
        elif block_type == "reasoning":
            parts.append(str(block.get("text") or ""))
        elif block_type == "artifact":
            parts.append(str(block.get("name") or ""))
    return "\n".join(part for part in parts if part)


def _content_size(blocks: list[dict[str, Any]]) -> int:
    """Dimensione logica del contenuto (testo letterale; blocchi come JSON)."""

    size = 0
    for block in blocks:
        if block.get("type") == "text" and isinstance(block.get("text"), str):
            size += len(block["text"])
        else:
            size += len(json.dumps(block, ensure_ascii=False, separators=(",", ":")))
    return size


def _collect_redaction_paths(raw: Any, redacted: Any, path: str, out: list[str]) -> None:
    """Raccoglie i percorsi in cui la redazione ha modificato il documento."""

    if isinstance(raw, Mapping) and isinstance(redacted, Mapping):
        for key in raw:
            child = f"{path}.{key}" if path else str(key)
            if key in redacted:
                _collect_redaction_paths(raw[key], redacted[key], child, out)
        return
    if isinstance(raw, (list, tuple)) and isinstance(redacted, list) and len(raw) == len(redacted):
        for index, (left, right) in enumerate(zip(raw, redacted, strict=False)):
            _collect_redaction_paths(left, right, f"{path}[{index}]", out)
        return
    if raw != redacted:
        out.append(path or "<root>")


def _markdown_value(value: Any) -> str:
    if value is None or value == "":
        return "—"
    return str(value).replace("\n", " ")


def _markdown_content(content: Any) -> str:
    """Rende il contenuto di un messaggio (già redatto) in Markdown."""

    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return _markdown_value(content)
    parts: list[str] = []
    for block in content:
        if not isinstance(block, Mapping):
            parts.append(str(block))
            continue
        block_type = block.get("type")
        if block_type == "text":
            parts.append(str(block.get("text") or ""))
        elif block_type == "tool_call":
            header = (
                f"> **tool_call** `{_markdown_value(block.get('tool_name'))}` "
                f"(`{_markdown_value(block.get('tool_call_id'))}`) — "
                f"stato: `{_markdown_value(block.get('status'))}`"
            )
            chunks = [header]
            arguments = block.get("arguments")
            if arguments:
                chunks.append("```json\n" + json.dumps(arguments, ensure_ascii=False, indent=2) + "\n```")
            preview = block.get("result_preview")
            if isinstance(preview, str) and preview:
                chunks.append("> " + preview.replace("\n", "\n> "))
            parts.append("\n\n".join(chunks))
        elif block_type == "tool_result":
            header = (
                f"> **tool_result** (`{_markdown_value(block.get('tool_call_id'))}`) — "
                f"stato: `{_markdown_value(block.get('status'))}`"
            )
            summary = block.get("summary")
            if isinstance(summary, str) and summary:
                header += "\n>\n> " + summary.replace("\n", "\n> ")
            parts.append(header)
        elif block_type == "reasoning":
            reasoning = block.get("text")
            parts.append(
                str(reasoning) if isinstance(reasoning, str) and reasoning else "_[ragionamento non esposto]_"
            )
        elif block_type == "artifact":
            parts.append(
                f"> **artifact** `{_markdown_value(block.get('artifact_id'))}` — "
                f"{_markdown_value(block.get('name'))}"
            )
        elif block_type in ("image", "file"):
            parts.append(f"> **{_markdown_value(block_type)}** `{_markdown_value(block.get('file_id'))}`")
        else:
            parts.append("```json\n" + json.dumps(block, ensure_ascii=False, indent=2) + "\n```")
    return "\n\n".join(part for part in parts if part)


class ConversationService:
    def __init__(self, *, settings: Settings, redactor: Redactor | None = None) -> None:
        self.settings = settings
        self.redactor = redactor or default_redactor
        # Ticket SSE monouso per EventSource (in memoria, TTL breve).
        self._ticket_lock = threading.Lock()
        # ticket -> (workspace_id, device_id | None, expires_at): il binding al
        # device consente di applicare il limite connessioni per dispositivo
        # anche agli stream EventSource senza header Authorization (F-13).
        self._tickets: dict[str, tuple[str, str | None, datetime]] = {}

    # =====================================================================
    # Helper
    # =====================================================================
    def _audit(
        self,
        session: Session,
        *,
        actor: AuthContext,
        action: str,
        target_type: str,
        target_id: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        AuditRepository(session, redactor=self.redactor).append(
            workspace_id=actor.workspace_id,
            actor_type="device",
            actor_id=actor.device_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            details=self.redactor.redact(details or {}),
        )

    def _get(self, session: Session, actor: AuthContext, conversation_id: str) -> Conversation:
        conversation = session.get(Conversation, conversation_id)
        if (
            conversation is None
            or conversation.workspace_id != actor.workspace_id
            or conversation.deleted_at is not None
        ):
            raise not_found("Conversazione")
        return conversation

    def _active_run_id(self, session: Session, conversation_id: str) -> str | None:
        return session.scalar(
            select(Run.id)
            .where(Run.conversation_id == conversation_id, Run.status.in_(ACTIVE_RUN_STATUSES))
            .order_by(Run.created_at.desc())
            .limit(1)
        )

    def _raw_message_view(self, message: Message) -> dict[str, Any]:
        """Vista del messaggio senza redazione (usata dall'export, che redige tracciando)."""

        return {
            "id": message.id,
            "conversation_id": message.conversation_id,
            "run_id": message.run_id,
            "role": message.role,
            "content": message.content or [],
            "status": message.status,
            "created_at": iso_z(message.created_at),
            "completed_at": iso_z(message.completed_at) if message.completed_at else None,
            "model": message.model,
            "usage": message.usage,
            "error": message.error,
            "client_message_id": message.client_message_id,
        }

    def _message_view(self, message: Message) -> dict[str, Any]:
        # Difesa in profondità in uscita: anche messaggi persistiti prima della
        # redazione in scrittura non devono restituire segreti via API.
        view = self._raw_message_view(message)
        view["content"] = self.redactor.redact(message.content or [])
        view["error"] = self.redactor.redact(message.error) if message.error is not None else None
        return view

    def conversation_view(self, session: Session, conversation: Conversation) -> dict[str, Any]:
        message_count = int(
            session.scalar(
                select(func.count()).select_from(Message).where(Message.conversation_id == conversation.id)
            )
            or 0
        )
        return {
            "id": conversation.id,
            "project_id": conversation.project_id,
            "title": conversation.title or "Nuova conversazione",
            "default_model": conversation.default_model,
            "status": conversation.status,
            "last_message_at": iso_z(conversation.last_message_at) if conversation.last_message_at else None,
            "last_message_preview": conversation.last_message_preview,
            "active_run_id": self._active_run_id(session, conversation.id),
            "message_count": message_count,
            "created_at": iso_z(conversation.created_at),
            "updated_at": iso_z(conversation.updated_at),
        }

    # =====================================================================
    # Conversazioni
    # =====================================================================
    def create_conversation(
        self, session: Session, *, actor: AuthContext, data: Mapping[str, Any]
    ) -> dict[str, Any]:
        project_id = data.get("project_id")
        if project_id is not None:
            if not isinstance(project_id, str) or not project_id:
                raise validation_error("`project_id` non valido.")
            project = session.get(Project, project_id)
            if (
                project is None
                or project.workspace_id != actor.workspace_id
                or project.deleted_at is not None
            ):
                raise validation_error(f"progetto inesistente: {project_id}")
        title = data.get("title")
        if title is not None:
            if not isinstance(title, str) or not title.strip() or len(title.strip()) > 200:
                raise validation_error("`title` deve essere una stringa non vuota (max 200).")
            title = title.strip()
        default_model = data.get("default_model")
        if default_model is not None and (not isinstance(default_model, str) or not default_model.strip()):
            raise validation_error("`default_model` deve essere una stringa non vuota.")
        conversation = Conversation(
            id=new_id("conv"),
            workspace_id=actor.workspace_id,
            project_id=project_id,
            title=title or "Nuova conversazione",
            default_model=default_model.strip() if isinstance(default_model, str) else None,
            status="active",
        )
        session.add(conversation)
        session.flush()
        self._audit(
            session,
            actor=actor,
            action="conversation.created",
            target_type="conversation",
            target_id=conversation.id,
            details={"project_id": project_id, "title": conversation.title},
        )
        return self.conversation_view(session, conversation)

    def list_conversations(
        self,
        session: Session,
        *,
        actor: AuthContext,
        q: str | None,
        project_id: str | None,
        limit: int | None,
        after: str | None,
    ) -> dict[str, Any]:
        page_size = clamp_limit(limit)
        sort_ts = func.coalesce(Conversation.last_message_at, Conversation.created_at)
        stmt = select(Conversation).where(
            Conversation.workspace_id == actor.workspace_id, Conversation.deleted_at.is_(None)
        )
        if project_id:
            stmt = stmt.where(Conversation.project_id == project_id)
        if q and q.strip():
            needle = q.strip()
            fts_ids = fts_search(session, needle)
            pattern = f"%{_like_escape(needle)}%"
            if fts_ids is not None:
                title_match = Conversation.title.ilike(pattern, escape="\\")
                if fts_ids:
                    stmt = stmt.where(or_(Conversation.id.in_(fts_ids), title_match))
                else:
                    stmt = stmt.where(title_match)
            else:
                like = f"%{_like_escape(needle)}%"
                msg_match = select(Message.id).where(
                    Message.conversation_id == Conversation.id,
                    cast(Message.content, Text).ilike(like, escape="\\"),
                )
                stmt = stmt.where(or_(Conversation.title.ilike(like, escape="\\"), msg_match.exists()))
        if after:
            cursor_at, cursor_id = decode_cursor(after)
            stmt = stmt.where(
                or_(
                    sort_ts < cursor_at,
                    and_(sort_ts == cursor_at, Conversation.id < cursor_id),
                )
            )
        stmt = stmt.order_by(sort_ts.desc(), Conversation.id.desc()).limit(page_size + 1)
        rows = list(session.scalars(stmt))
        has_more = len(rows) > page_size
        visible = rows[:page_size]
        next_cursor = None
        if has_more and visible:
            last = visible[-1]
            next_cursor = encode_cursor(last.last_message_at or last.created_at, last.id)
        return {
            "items": [self.conversation_view(session, conversation) for conversation in visible],
            "next_cursor": next_cursor,
        }

    def get_conversation(
        self, session: Session, *, actor: AuthContext, conversation_id: str
    ) -> dict[str, Any]:
        return self.conversation_view(session, self._get(session, actor, conversation_id))

    def update_conversation(
        self, session: Session, *, actor: AuthContext, conversation_id: str, data: Mapping[str, Any]
    ) -> dict[str, Any]:
        conversation = self._get(session, actor, conversation_id)
        if "title" in data and data["title"] is not None:
            title = data["title"]
            if not isinstance(title, str) or not title.strip() or len(title.strip()) > 200:
                raise validation_error("`title` deve essere una stringa non vuota (max 200).")
            conversation.title = title.strip()
        if "default_model" in data:
            value = data["default_model"]
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise validation_error("`default_model` deve essere una stringa non vuota o null.")
            conversation.default_model = value.strip() if isinstance(value, str) else None
        if "status" in data and data["status"] is not None:
            status = str(data["status"])
            if status not in CONVERSATION_STATUSES:
                raise validation_error(f"`status` non valido: {status} (active|archived).")
            conversation.status = status
        session.flush()
        self._audit(
            session,
            actor=actor,
            action="conversation.updated",
            target_type="conversation",
            target_id=conversation.id,
            details={"fields": sorted(data)},
        )
        return self.conversation_view(session, conversation)

    def delete_conversation(self, session: Session, *, actor: AuthContext, conversation_id: str) -> None:
        conversation = self._get(session, actor, conversation_id)
        active = self._active_run_id(session, conversation.id)
        if active is not None:
            raise AppError(
                "conflict",
                detail=f"La conversazione ha un run attivo ({active}): annullalo prima di eliminarla.",
                action="Annulla il run attivo e riprova.",
            )
        now = utc_now()
        conversation.deleted_at = now
        conversation.status = "archived"
        fts_delete_conversation(session, conversation.id)
        session.flush()
        self._audit(
            session,
            actor=actor,
            action="conversation.deleted",
            target_type="conversation",
            target_id=conversation.id,
        )

    # =====================================================================
    # Messaggi e turni
    # =====================================================================
    @staticmethod
    def _normalize_content(content: object) -> tuple[list[dict[str, Any]], str]:
        blocks: list[dict[str, Any]] = []
        if isinstance(content, str):
            if not content.strip():
                raise validation_error("`content` non può essere vuoto.")
            blocks = [{"type": "text", "text": content}]
        elif isinstance(content, list):
            for item in content:
                if (
                    not isinstance(item, Mapping)
                    or item.get("type") != "text"
                    or not isinstance(item.get("text"), str)
                ):
                    raise validation_error(
                        "Solo blocchi `text` sono supportati in questa fase (immagini/file: non ancora)."
                    )
                blocks.append({"type": "text", "text": item["text"]})
            if not blocks:
                raise validation_error("`content` non può essere vuoto.")
        else:
            raise validation_error("`content` deve essere una stringa o una lista di blocchi `text`.")
        text = "\n".join(block["text"] for block in blocks).strip()
        if not text:
            raise validation_error("`content` non può essere vuoto.")
        if len(text) > MAX_MESSAGE_CHARS:
            raise validation_error(f"`content` troppo grande (max {MAX_MESSAGE_CHARS} caratteri).")
        return blocks, text

    def list_messages(
        self,
        session: Session,
        *,
        actor: AuthContext,
        conversation_id: str,
        limit: int | None,
        after: str | None,
    ) -> dict[str, Any]:
        conversation = self._get(session, actor, conversation_id)
        page_size = clamp_limit(limit)
        stmt = select(Message).where(Message.conversation_id == conversation.id)
        if after:
            cursor_at, cursor_id = decode_cursor(after)
            stmt = stmt.where(
                or_(
                    Message.created_at > cursor_at,
                    and_(Message.created_at == cursor_at, Message.id > cursor_id),
                )
            )
        stmt = stmt.order_by(Message.created_at.asc(), Message.id.asc()).limit(page_size + 1)
        rows = list(session.scalars(stmt))
        has_more = len(rows) > page_size
        visible = rows[:page_size]
        next_cursor = encode_cursor(visible[-1].created_at, visible[-1].id) if has_more and visible else None
        return {"items": [self._message_view(message) for message in visible], "next_cursor": next_cursor}

    def _accepted(
        self, session: Session, run_id: str, user_message_id: str, assistant_message_id: str
    ) -> dict[str, Any]:
        return {
            "run_id": run_id,
            "user_message_id": user_message_id,
            "assistant_message_id": assistant_message_id,
        }

    def create_turn(
        self,
        session: Session,
        *,
        actor: AuthContext,
        conversation_id: str,
        data: Mapping[str, Any],
    ) -> dict[str, Any]:
        """Crea un turno (utente + placeholder assistente + run) e lo accoda al worker."""

        conversation = self._get(session, actor, conversation_id)
        mode = str(data.get("mode") or "")
        if mode not in ("chat", "agent"):
            raise validation_error("`mode` deve essere `chat` o `agent`.")
        for key in ("agent_id", "team_id", "workflow_id"):
            if data.get(key) is not None:
                raise validation_error(
                    f"`{key}` non supportato in questa fase (solo chat/agent di progetto)."
                )
        attachments = data.get("attachments")
        if attachments:
            raise validation_error(
                "`attachments` non supportati in questa fase (upload file non ancora implementato)."
            )
        client_message_id = data.get("client_message_id")
        if not isinstance(client_message_id, str) or not client_message_id.strip():
            raise validation_error("`client_message_id` obbligatorio (UUID del client).")
        try:
            uuid.UUID(client_message_id)
        except ValueError as exc:
            raise validation_error("`client_message_id` deve essere un UUID valido.") from exc
        blocks, text = self._normalize_content(data.get("content"))
        try:
            autonomy = normalize_autonomy(data.get("autonomy"), default="assisted")
        except ValueError as exc:
            raise validation_error(str(exc)) from exc
        model = data.get("model")
        if model is not None and (not isinstance(model, str) or not model.strip()):
            raise validation_error("`model` deve essere una stringa non vuota o null.")
        model = model.strip() if isinstance(model, str) else (conversation.default_model or None)
        auto_prompt = bool(data.get("auto_prompt") or False)
        max_loop_rounds = data.get("max_loop_rounds")
        plan_review = bool(data.get("plan_review") or False)
        if mode == "chat" and (auto_prompt or max_loop_rounds is not None or plan_review):
            raise validation_error(
                '`auto_prompt`, `max_loop_rounds` e `plan_review` sono supportati solo con `mode="agent"`.'
            )
        if plan_review and not auto_prompt:
            raise validation_error("`plan_review` richiede `auto_prompt=true`.")
        if max_loop_rounds is not None and (
            not isinstance(max_loop_rounds, int) or isinstance(max_loop_rounds, bool) or max_loop_rounds < 1
        ):
            raise validation_error("`max_loop_rounds` deve essere un intero >= 1.")

        # Dedup per client_message_id (retry di rete senza Idempotency-Key)
        existing = session.scalar(
            select(Message).where(
                Message.conversation_id == conversation.id, Message.client_message_id == client_message_id
            )
        )
        if existing is not None:
            if existing.run_id is None:
                raise AppError(
                    "invalid_state",
                    detail="Messaggio client già registrato ma senza run associato.",
                    action="Usa un nuovo client_message_id.",
                )
            assistant = session.scalar(
                select(Message).where(Message.run_id == existing.run_id, Message.role == "assistant")
            )
            if assistant is None:
                raise AppError(
                    "invalid_state", detail="Turno esistente incompleto (placeholder assistente mancante)."
                )
            return self._accepted(session, existing.run_id, existing.id, assistant.id)

        project_id = conversation.project_id
        if mode == "agent":
            if project_id is None:
                raise validation_error(
                    "Un turno `agent` richiede una conversazione con `project_id` (root autorizzata): usa `mode=chat` o crea la conversazione con un progetto."
                )
            project = session.get(Project, project_id)
            if (
                project is None
                or project.workspace_id != actor.workspace_id
                or project.deleted_at is not None
            ):
                raise validation_error("La root del progetto della conversazione non è più disponibile.")
            if not Path(project.root_path).is_dir():
                raise validation_error("La root del progetto non esiste più sul filesystem.")
        else:
            if project_id is not None:
                project = session.get(Project, project_id)
                if project is None or project.deleted_at is not None or not Path(project.root_path).is_dir():
                    project_id = None

        now = utc_now()
        run_id = new_id("run")
        user_message_id = new_id("msg")
        assistant_message_id = new_id("msg")
        max_seq = session.scalar(
            select(func.coalesce(func.max(Message.seq), -1)).where(Message.conversation_id == conversation.id)
        )
        next_seq = int(max_seq if max_seq is not None else -1) + 1
        run_input: dict[str, Any] = {
            "task": text,
            "user_message_id": user_message_id,
            "assistant_message_id": assistant_message_id,
            "client_message_id": client_message_id,
        }
        if model:
            run_input["model"] = model
        if mode == "agent":
            run_input["auto_prompt"] = auto_prompt
            run_input["plan_review"] = plan_review
        run_budget: dict[str, Any] = {}
        if max_loop_rounds is not None:
            run_budget["max_loop_rounds"] = max_loop_rounds
        run = Run(
            id=run_id,
            workspace_id=actor.workspace_id,
            project_id=project_id,
            conversation_id=conversation.id,
            kind="chat" if mode == "chat" else "agent",
            status="queued",
            mode=mode,
            autonomy=autonomy,
            input=run_input,
            plan=None,
            checkpoint=None,
            plan_version=0,
            budget=run_budget,
            usage={"tokens_in": 0, "tokens_out": 0, "tokens_cache": 0, "cost_usd": "0", "estimated": True},
            verification={"status": "unverified", "evidence": [], "verifier": "runtime", "checked_at": None},
            error=None,
            trace_id=new_trace_id(),
        )
        user_message = Message(
            id=user_message_id,
            conversation_id=conversation.id,
            run_id=run_id,
            role="user",
            content=blocks,
            status="complete",
            client_message_id=client_message_id,
            seq=next_seq,
            model=None,
            usage=None,
            error=None,
            completed_at=now,
            created_at=now,
        )
        assistant_message = Message(
            id=assistant_message_id,
            conversation_id=conversation.id,
            run_id=run_id,
            role="assistant",
            content=[],
            status="pending",
            client_message_id=None,
            seq=next_seq + 1,
            model=model,
            usage=None,
            error=None,
            completed_at=None,
            created_at=now,
        )
        session.add(run)
        session.add(user_message)
        session.add(assistant_message)
        conversation.last_message_at = now
        conversation.last_message_preview = self.redactor.redact_text(text[:160])
        fts_upsert(session, conversation_id=conversation.id, message_id=user_message_id, content=text)
        session.flush()
        self._audit(
            session,
            actor=actor,
            action="conversation.turn.created",
            target_type="conversation",
            target_id=conversation.id,
            details={
                "run_id": run_id,
                "mode": mode,
                "autonomy": autonomy,
                "user_message_id": user_message_id,
            },
        )
        EventRepository(session).append(
            workspace_id=actor.workspace_id,
            type="run.status",
            data={"status": "queued", "previous_status": None, "reason": None},
            run_id=run_id,
            conversation_id=conversation.id,
            project_id=project_id,
        )
        return self._accepted(session, run_id, user_message_id, assistant_message_id)

    # =====================================================================
    # Export / import / compattazione
    # =====================================================================
    def compact_conversation(self, session: Session, *, actor: AuthContext, conversation_id: str) -> NoReturn:
        """Compattazione non disponibile in questa fase: nessun riepilogo finto.

        Il motore non ha un job di compattazione (nessun `kind` eseguibile né
        storage del riepilogo): l'operazione verifica autenticazione/scope,
        idempotenza e conversazione (404 se inesistente/eliminata/altrui) e poi
        rifiuta con `409 invalid_state`, senza creare run né alterare messaggi.
        La route dichiara lo status 202 di OpenAPI per il contratto futuro, ma
        in questa fase non esiste un percorso di successo.
        """

        self._get(session, actor, conversation_id)
        raise AppError(
            "invalid_state",
            detail=(
                "La compattazione non è ancora disponibile: il motore non esegue job di "
                "compattazione e non viene avviato alcun run."
            ),
            action=(
                "Continua la conversazione: l'originale resta conservato. "
                "Riprova quando la compattazione sarà disponibile."
            ),
        )

    def export_conversation(
        self,
        session: Session,
        *,
        actor: AuthContext,
        conversation_id: str,
        include_attachments: bool = False,
    ) -> dict[str, Any]:
        """Documento `ConversationExport` redatto (vista JSON) della conversazione.

        - appartenenza al workspace e non-eliminazione (`_get` → 404);
        - messaggi in ordine cronologico; oltre `MAX_EXPORT_MESSAGES` si
          esportano gli ultimi N e si imposta `truncated: true`;
        - redazione tracciata: i percorsi modificati finiscono in `redactions`;
        - `attachments`: metadati (nessun contenuto). Il sottosistema file non
          esiste ancora, quindi con `include_attachments=true` la lista è vuota.
        """

        conversation = self._get(session, actor, conversation_id)
        rows = list(
            session.scalars(
                select(Message)
                .where(Message.conversation_id == conversation.id)
                .order_by(Message.created_at.asc(), Message.id.asc())
            )
        )
        truncated = len(rows) > MAX_EXPORT_MESSAGES
        selected = rows[-MAX_EXPORT_MESSAGES:] if truncated else rows
        raw: dict[str, Any] = {
            "conversation": self.conversation_view(session, conversation),
            "messages": [self._raw_message_view(message) for message in selected],
            "exported_at": iso_z(utc_now()),
        }
        if include_attachments:
            raw["attachments"] = []
        if truncated:
            raw["truncated"] = True
        redacted = self.redactor.redact(raw)
        changes: list[str] = []
        _collect_redaction_paths(raw, redacted, "", changes)
        if changes:
            redacted["redactions"] = sorted(set(changes))
        result: dict[str, Any] = redacted if isinstance(redacted, dict) else {}
        return result

    def render_conversation_markdown(self, document: Mapping[str, Any]) -> str:
        """Rende un documento `ConversationExport` (già redatto) in Markdown."""

        conversation = document.get("conversation")
        conversation = conversation if isinstance(conversation, Mapping) else {}
        messages = document.get("messages")
        message_list = messages if isinstance(messages, list) else []
        title = str(conversation.get("title") or "Nuova conversazione").replace("\n", " ")
        lines: list[str] = [
            f"# {title}",
            "",
            "> Esportazione conversazione mYaGent (formato `myagent-conversation-markdown/v1`).",
            "",
            f"- **Conversazione**: `{_markdown_value(conversation.get('id'))}`",
            f"- **Progetto**: {_markdown_value(conversation.get('project_id'))}",
            f"- **Modello predefinito**: {_markdown_value(conversation.get('default_model'))}",
            f"- **Stato**: {_markdown_value(conversation.get('status'))}",
            f"- **Creata**: {_markdown_value(conversation.get('created_at'))}",
            f"- **Aggiornata**: {_markdown_value(conversation.get('updated_at'))}",
            f"- **Esportata**: {_markdown_value(document.get('exported_at'))}",
            f"- **Messaggi esportati**: {len(message_list)} di "
            f"{_markdown_value(conversation.get('message_count'))}",
            f"- **Troncata**: {'sì' if document.get('truncated') else 'no'}",
        ]
        redactions = document.get("redactions")
        if isinstance(redactions, list) and redactions:
            lines.append("- **Redazioni**: " + ", ".join(f"`{_markdown_value(item)}`" for item in redactions))
        else:
            lines.append("- **Redazioni**: nessuna")
        attachments = document.get("attachments")
        if isinstance(attachments, list):
            if attachments:
                lines.append("- **Allegati (metadati)**:")
                for item in attachments:
                    if not isinstance(item, Mapping):
                        continue
                    lines.append(
                        f"  - `{_markdown_value(item.get('file_id'))}` — "
                        f"{_markdown_value(item.get('name'))} "
                        f"({_markdown_value(item.get('mime'))}, "
                        f"{_markdown_value(item.get('size'))} byte, "
                        f"{_markdown_value(item.get('state'))})"
                    )
            else:
                lines.append("- **Allegati (metadati)**: nessuno")
        lines.extend(["", "## Messaggi", ""])
        if not message_list:
            lines.append("_Nessun messaggio._")
        for index, message in enumerate(message_list, start=1):
            if not isinstance(message, Mapping):
                continue
            lines.append(
                f"### {index}. {_markdown_value(message.get('role'))} — "
                f"{_markdown_value(message.get('created_at'))} "
                f"({_markdown_value(message.get('status'))})"
            )
            lines.append("")
            if message.get("model"):
                lines.append(f"Modello: `{_markdown_value(message.get('model'))}`")
                lines.append("")
            body = _markdown_content(message.get("content"))
            lines.append(body if body else "_[contenuto vuoto]_")
            error = message.get("error")
            if isinstance(error, Mapping):
                lines.append("")
                lines.append(
                    f"Errore: `{_markdown_value(error.get('code'))}` — "
                    f"{_markdown_value(error.get('message'))}"
                )
            lines.append("")
        return self.redactor.redact_text("\n".join(lines).rstrip() + "\n")

    def import_conversation(
        self, session: Session, *, actor: AuthContext, data: Mapping[str, Any]
    ) -> dict[str, Any]:
        """Importa un `ConversationExport` validato creando conversazione+messaggi.

        - non esegue tool e non riattiva run: `run_id`/`active_run_id` ignorati;
          i messaggi `pending`/`streaming` diventano `cancelled`;
        - `client_message_id` ignorato (la cronologia importata non è un retry);
        - `project_id` di destinazione solo dalla richiesta (deve esistere);
        - segreti redatti in titolo, contenuto, modello, usage ed error;
        - blocchi `image`/`file` rifiutati (400): richiederebbero file già
          presenti e autorizzati, non verificabili in questa fase; i metadati
          `attachments` del documento vengono ignorati con un warning;
        - limiti: > `MAX_IMPORT_MESSAGES` messaggi, contenuto di un messaggio >
          `MAX_MESSAGE_CHARS` o totale > `MAX_IMPORT_TOTAL_CHARS` → 413
          `payload_too_large`; il limite HTTP del body (`max_body_bytes`) resta
          a monte nel middleware;
        - timestamp: gli orari sono conservati, ma per mantenere l'ordine di
          visualizzazione (`created_at`, `id`) dove l'export ha date uguali o
          non crescenti si aggiunge 1 ms alla data del messaggio successivo.
        """

        export = data.get("export")
        if not isinstance(export, Mapping):
            raise validation_error("`export` è obbligatorio e deve essere un oggetto.")
        conversation_data = export.get("conversation")
        messages_data = export.get("messages")
        if not isinstance(conversation_data, Mapping) or not isinstance(messages_data, list):
            raise validation_error("Documento di export non valido: `conversation` e `messages`.")
        source_id = conversation_data.get("id")
        if not isinstance(source_id, str) or not source_id:
            raise validation_error("`export.conversation.id` non valido.")

        project_id = data.get("project_id")
        if project_id is not None:
            if not isinstance(project_id, str) or not project_id:
                raise validation_error("`project_id` non valido.")
            project = session.get(Project, project_id)
            if (
                project is None
                or project.workspace_id != actor.workspace_id
                or project.deleted_at is not None
            ):
                raise validation_error(f"progetto inesistente: {project_id}")

        raw_title = data.get("title")
        if raw_title is None:
            raw_title = conversation_data.get("title")
        if not isinstance(raw_title, str) or not raw_title.strip() or len(raw_title.strip()) > 200:
            raise validation_error("`title` deve essere una stringa non vuota (max 200).")
        raw_title = raw_title.strip()
        title = self.redactor.redact_text(raw_title)
        redacted_any = title != raw_title

        default_model = conversation_data.get("default_model")
        if default_model is not None:
            if not isinstance(default_model, str) or not default_model.strip():
                raise validation_error("`default_model` deve essere una stringa non vuota o null.")
            raw_model = default_model.strip()
            default_model = self.redactor.redact_text(raw_model)
            redacted_any = redacted_any or default_model != raw_model

        if len(messages_data) > MAX_IMPORT_MESSAGES:
            raise AppError(
                "payload_too_large",
                status=413,
                title="Richiesta troppo grande",
                detail=(
                    f"Documento di import troppo grande: {len(messages_data)} messaggi "
                    f"(max {MAX_IMPORT_MESSAGES})."
                ),
                action="Esporta/importa la conversazione in più parti o riduci i messaggi.",
            )

        prepared: list[dict[str, Any]] = []
        total_chars = 0
        normalized_active = False
        for index, item in enumerate(messages_data):
            if not isinstance(item, Mapping):
                raise validation_error(f"`messages[{index}]` non valido.")
            if item.get("conversation_id") != source_id:
                raise validation_error(
                    f"`messages[{index}].conversation_id` non corrisponde alla conversazione esportata."
                )
            role = item.get("role")
            if role not in MESSAGE_ROLES:
                raise validation_error(f"`messages[{index}].role` non valido.")
            status = item.get("status")
            if status not in MESSAGE_STATUSES:
                raise validation_error(f"`messages[{index}].status` non valido.")
            blocks = _content_blocks(item.get("content"))
            if not blocks and role != "assistant":
                raise validation_error(f"`messages[{index}].content` non può essere vuoto.")
            size = _content_size(blocks)
            if size > MAX_MESSAGE_CHARS:
                raise AppError(
                    "payload_too_large",
                    status=413,
                    detail=(f"Messaggio {index} troppo grande (max {MAX_MESSAGE_CHARS} caratteri)."),
                    action="Riduci il contenuto del messaggio e riprova.",
                )
            total_chars += size
            if total_chars > MAX_IMPORT_TOTAL_CHARS:
                raise AppError(
                    "payload_too_large",
                    status=413,
                    title="Richiesta troppo grande",
                    detail=(
                        "Documento di import troppo grande: contenuto oltre "
                        f"{MAX_IMPORT_TOTAL_CHARS} caratteri."
                    ),
                    action="Esporta/importa la conversazione in più parti.",
                )
            created_at = _coerce_datetime(item.get("created_at"), field=f"messages[{index}].created_at")
            completed_raw = item.get("completed_at")
            completed_at = (
                _coerce_datetime(completed_raw, field=f"messages[{index}].completed_at")
                if completed_raw is not None
                else None
            )
            if completed_at is not None and completed_at < created_at:
                raise validation_error(f"`messages[{index}].completed_at` precede `created_at`.")
            model = item.get("model")
            if model is not None and (not isinstance(model, str) or not model.strip()):
                raise validation_error(f"`messages[{index}].model` deve essere una stringa o null.")
            usage = item.get("usage")
            if usage is not None and not isinstance(usage, Mapping):
                raise validation_error(f"`messages[{index}].usage` deve essere un oggetto o null.")
            error = item.get("error")
            if error is not None and not isinstance(error, Mapping):
                raise validation_error(f"`messages[{index}].error` deve essere un oggetto o null.")
            safe_blocks = self.redactor.redact(blocks)
            safe_usage = self.redactor.redact(usage) if usage is not None else None
            safe_error = self.redactor.redact(error) if error is not None else None
            safe_model = self.redactor.redact_text(str(model).strip()) if isinstance(model, str) else None
            redacted_any = (
                redacted_any
                or safe_blocks != blocks
                or safe_usage != (dict(usage) if isinstance(usage, Mapping) else None)
                or safe_error != (dict(error) if isinstance(error, Mapping) else None)
                or safe_model != (str(model).strip() if isinstance(model, str) else None)
            )
            stored_status = "cancelled" if status in ("pending", "streaming") else status
            normalized_active = normalized_active or stored_status != status
            prepared.append(
                {
                    "role": role,
                    "status": stored_status,
                    "blocks": safe_blocks,
                    "created_at": created_at,
                    "completed_at": completed_at,
                    "model": safe_model,
                    "usage": safe_usage,
                    "error": safe_error,
                }
            )

        warnings: list[str] = []
        if conversation_data.get("active_run_id"):
            warnings.append("active_run_id ignorato: nessun run viene riattivato.")
        if isinstance(conversation_data.get("project_id"), str) and (
            conversation_data.get("project_id") != project_id
        ):
            warnings.append(
                "project_id di origine ignorato: il progetto di destinazione si indica con "
                "`project_id` nella richiesta."
            )
        if conversation_data.get("status") == "archived":
            warnings.append("Stato della conversazione reimpostato a `active`.")
        if any(isinstance(item, Mapping) and item.get("run_id") for item in messages_data):
            warnings.append("run_id dei messaggi ignorato: nessun run viene riattivato.")
        if any(isinstance(item, Mapping) and item.get("client_message_id") for item in messages_data):
            warnings.append(
                "client_message_id dei messaggi ignorato: la cronologia importata non è un retry di turni."
            )
        if normalized_active:
            warnings.append(
                "Messaggi pending/streaming importati come `cancelled`: nessun run viene riattivato."
            )
        if export.get("attachments"):
            warnings.append(
                "Metadati degli allegati ignorati: nessun file verificabile già presente e autorizzato."
            )
        if redacted_any:
            warnings.append("Alcuni segreti presenti nel documento sono stati redatti.")

        conversation = Conversation(
            id=new_id("conv"),
            workspace_id=actor.workspace_id,
            project_id=project_id,
            title=title,
            default_model=default_model,
            status="active",
        )
        session.add(conversation)
        session.flush()
        previous_created: datetime | None = None
        last_created: datetime | None = None
        last_text = ""
        for seq, item in enumerate(prepared):
            created_at = item["created_at"]
            if previous_created is not None and created_at <= previous_created:
                created_at = previous_created + timedelta(milliseconds=1)
            previous_created = created_at
            completed_at = item["completed_at"]
            if completed_at is not None and completed_at < created_at:
                completed_at = created_at
            message = Message(
                id=new_id("msg"),
                conversation_id=conversation.id,
                run_id=None,
                role=item["role"],
                content=item["blocks"],
                status=item["status"],
                client_message_id=None,
                seq=seq,
                model=item["model"],
                usage=item["usage"],
                error=item["error"],
                completed_at=completed_at,
                created_at=created_at,
            )
            session.add(message)
            text = _content_text(item["blocks"])
            if text:
                fts_upsert(
                    session,
                    conversation_id=conversation.id,
                    message_id=message.id,
                    content=text,
                )
            last_created = created_at
            last_text = text
        conversation.last_message_at = last_created
        conversation.last_message_preview = self.redactor.redact_text(last_text[:160]) if last_text else None
        session.flush()
        self._audit(
            session,
            actor=actor,
            action="conversation.imported",
            target_type="conversation",
            target_id=conversation.id,
            details={
                "source_conversation_id": source_id,
                "imported_messages": len(prepared),
                "skipped_messages": 0,
                "project_id": project_id,
                "warnings": len(warnings),
            },
        )
        return {
            "conversation": self.conversation_view(session, conversation),
            "imported_messages": len(prepared),
            "skipped_messages": 0,
            "warnings": warnings,
        }

    # =====================================================================
    # Usage
    # =====================================================================
    def _window(self, from_raw: str | None, to_raw: str | None) -> tuple[datetime, datetime]:
        now = utc_now()
        try:
            to = datetime.fromisoformat(to_raw.replace("Z", "+00:00")) if to_raw else now
            from_ = (
                datetime.fromisoformat(from_raw.replace("Z", "+00:00"))
                if from_raw
                else to - timedelta(hours=self.settings.usage_default_window_hours)
            )
        except ValueError as exc:
            raise validation_error("`from`/`to` devono essere date ISO 8601 (UTC).") from exc
        if to.tzinfo is None:
            to = to.replace(tzinfo=UTC)
        if from_.tzinfo is None:
            from_ = from_.replace(tzinfo=UTC)
        from_, to = from_.astimezone(UTC), to.astimezone(UTC)
        if from_ >= to:
            raise validation_error("`from` deve essere precedente a `to`.")
        return from_, to

    def _usage_event_view(self, event: UsageEvent, run: Run | None) -> dict[str, Any]:
        return {
            "id": event.id,
            "ts": iso_z(event.created_at),
            "run_id": event.run_id,
            "conversation_id": run.conversation_id if run else None,
            "step_id": event.step_id,
            "provider_id": event.provider_id or "",
            "credential_id": event.credential_id,
            "model": event.model or "",
            "tokens_in": event.tokens_in,
            "tokens_out": event.tokens_out,
            "tokens_cache": event.tokens_cache,
            "cost_usd": decimal_str(event.cost_usd),
            "estimated": event.estimated,
            "latency_ms": None,
            "outcome": "success",
            "error_class": None,
            "trace_id": run.trace_id if run else None,
        }

    def list_usage_events(
        self,
        session: Session,
        *,
        actor: AuthContext,
        from_raw: str | None,
        to_raw: str | None,
        provider_id: str | None,
        credential_id: str | None,
        model: str | None,
        run_id: str | None,
        project_id: str | None,
        limit: int | None,
        after: str | None,
    ) -> dict[str, Any]:
        from_, to = self._window(from_raw, to_raw)
        page_size = clamp_limit(limit)
        stmt = select(UsageEvent).where(
            UsageEvent.workspace_id == actor.workspace_id,
            UsageEvent.created_at >= from_,
            UsageEvent.created_at <= to,
        )
        if provider_id:
            stmt = stmt.where(UsageEvent.provider_id == provider_id)
        if credential_id:
            stmt = stmt.where(UsageEvent.credential_id == credential_id)
        if model:
            stmt = stmt.where(UsageEvent.model == model)
        if run_id:
            stmt = stmt.where(UsageEvent.run_id == run_id)
        if project_id:
            run_ids = list(
                session.scalars(
                    select(Run.id).where(Run.project_id == project_id, Run.workspace_id == actor.workspace_id)
                )
            )
            if not run_ids:
                return {"items": [], "next_cursor": None}
            stmt = stmt.where(UsageEvent.run_id.in_(run_ids))
        if after:
            cursor_at, cursor_id = decode_cursor(after)
            stmt = stmt.where(
                or_(
                    UsageEvent.created_at < cursor_at,
                    and_(UsageEvent.created_at == cursor_at, UsageEvent.id < cursor_id),
                )
            )
        stmt = stmt.order_by(UsageEvent.created_at.desc(), UsageEvent.id.desc()).limit(page_size + 1)
        rows = list(session.scalars(stmt))
        has_more = len(rows) > page_size
        visible = rows[:page_size]
        next_cursor = encode_cursor(visible[-1].created_at, visible[-1].id) if has_more and visible else None
        items: list[dict[str, Any]] = []
        for event in visible:
            run = session.get(Run, event.run_id) if event.run_id else None
            items.append(self._usage_event_view(event, run))
        return {"items": items, "next_cursor": next_cursor}

    @staticmethod
    def _breakdown(events: list[UsageEvent]) -> dict[str, Any]:
        return {
            "tokens_in": sum(event.tokens_in for event in events),
            "tokens_out": sum(event.tokens_out for event in events),
            "tokens_cache": sum(event.tokens_cache for event in events),
            "cost_usd": decimal_str(sum((to_decimal(event.cost_usd) for event in events), to_decimal(0))),
            "requests": len(events),
        }

    def _totals(self, events: list[UsageEvent]) -> dict[str, Any]:
        measured = [event for event in events if not event.estimated]
        estimated = [event for event in events if event.estimated]
        return {
            "tokens_in": sum(event.tokens_in for event in events),
            "tokens_out": sum(event.tokens_out for event in events),
            "tokens_cache": sum(event.tokens_cache for event in events),
            "cost_usd": decimal_str(sum((to_decimal(event.cost_usd) for event in events), to_decimal(0))),
            "requests": len(events),
            "measured": self._breakdown(measured),
            "estimated": self._breakdown(estimated),
        }

    def usage_summary(
        self,
        session: Session,
        *,
        actor: AuthContext,
        from_raw: str | None,
        to_raw: str | None,
        project_id: str | None,
        run_id: str | None,
    ) -> dict[str, Any]:
        from_, to = self._window(from_raw, to_raw)
        stmt = select(UsageEvent).where(
            UsageEvent.workspace_id == actor.workspace_id,
            UsageEvent.created_at >= from_,
            UsageEvent.created_at <= to,
        )
        if run_id:
            stmt = stmt.where(UsageEvent.run_id == run_id)
        events = list(session.scalars(stmt))
        if project_id:
            run_ids = set(
                session.scalars(
                    select(Run.id).where(Run.project_id == project_id, Run.workspace_id == actor.workspace_id)
                )
            )
            events = [event for event in events if event.run_id in run_ids]

        by_provider: dict[str, list[UsageEvent]] = {}
        by_model: dict[tuple[str, str], list[UsageEvent]] = {}
        by_credential: dict[tuple[str, str], list[UsageEvent]] = {}
        by_run: dict[str, list[UsageEvent]] = {}
        by_day: dict[str, list[UsageEvent]] = {}
        for event in events:
            provider = event.provider_id or ""
            model = event.model or ""
            by_provider.setdefault(provider, []).append(event)
            by_model.setdefault((provider, model), []).append(event)
            if event.credential_id:
                by_credential.setdefault((provider, event.credential_id), []).append(event)
            by_run.setdefault(event.run_id or "", []).append(event)
            created_at = event.created_at
            if created_at.tzinfo is None:
                created_at = created_at.replace(tzinfo=UTC)
            by_day.setdefault(created_at.astimezone(UTC).strftime("%Y-%m-%d"), []).append(event)

        provider_names: dict[str, str] = {}
        model_display_names: dict[tuple[str, str], str] = {}
        provider_keys = [key for key in by_provider if key]
        if provider_keys:
            for provider_row in session.scalars(
                select(Provider).where(
                    Provider.workspace_id == actor.workspace_id, Provider.id.in_(provider_keys)
                )
            ):
                provider_names[provider_row.id] = provider_row.name
            known_provider_ids = list(provider_names)
            if known_provider_ids:
                for model_row in session.scalars(
                    select(ModelEntry).where(ModelEntry.provider_id.in_(known_provider_ids))
                ):
                    model_display_names[(model_row.provider_id, model_row.model_id)] = model_row.display_name
        return {
            "window": {"from": iso_z(from_), "to": iso_z(to)},
            "totals": self._totals(events),
            "series": [
                {"bucket": bucket, "totals": self._totals(items)} for bucket, items in sorted(by_day.items())
            ],
            "by_provider": [
                {
                    "provider_id": key,
                    "display_name": provider_names.get(key) or key,
                    "totals": self._totals(items),
                }
                for key, items in sorted(by_provider.items())
            ],
            "by_model": [
                {
                    "provider_id": provider or None,
                    "model": model,
                    "display_name": model_display_names.get((provider, model)) or model,
                    "provider_name": provider_names.get(provider) or (provider or None),
                    "totals": self._totals(items),
                }
                for (provider, model), items in sorted(by_model.items())
            ],
            "by_credential": [
                {"provider_id": provider, "credential_id": credential_id, "totals": self._totals(items)}
                for (provider, credential_id), items in sorted(by_credential.items())
            ],
            "by_run": [
                {"run_id": run_key or None, "totals": self._totals(items)}
                for run_key, items in sorted(by_run.items())
            ],
        }

    # =====================================================================
    # Ticket SSE monouso (EventSource non può inviare Authorization)
    # =====================================================================
    def issue_stream_ticket(self, workspace_id: str, *, device_id: str | None = None) -> dict[str, Any]:
        now = utc_now()
        ticket = "tkt_" + secrets.token_urlsafe(24)
        expires_at = now + timedelta(seconds=self.settings.event_ticket_ttl_seconds)
        with self._ticket_lock:
            # pulizia dei ticket scaduti
            for key, (_ws, _dev, exp) in list(self._tickets.items()):
                if exp <= now:
                    self._tickets.pop(key, None)
            self._tickets[ticket] = (workspace_id, device_id, expires_at)
        return {"ticket": ticket, "expires_at": iso_z(expires_at)}

    def consume_stream_ticket(self, ticket: str) -> tuple[str, str | None] | None:
        """Valida e consuma il ticket (monouso); ritorna `(workspace_id, device_id)` o None."""

        with self._ticket_lock:
            entry = self._tickets.pop(ticket, None)
        if entry is None:
            return None
        workspace_id, device_id, expires_at = entry
        if expires_at <= utc_now():
            return None
        return workspace_id, device_id


__all__ = [
    "ACTIVE_RUN_STATUSES",
    "CONVERSATION_STATUSES",
    "MAX_EXPORT_MESSAGES",
    "MAX_IMPORT_MESSAGES",
    "MAX_IMPORT_TOTAL_CHARS",
    "MAX_MESSAGE_CHARS",
    "ConversationService",
]
