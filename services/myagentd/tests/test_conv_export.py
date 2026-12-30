"""Export/import/compattazione delle conversazioni (OpenAPI `Conversations`).

Copre:
- `POST /conversations/{id}/export`: JSON `ConversationExport` e Markdown,
  redazione tracciata (`redactions`), allegati (metadati; lista vuota perché il
  sottosistema file non esiste ancora), 404 per conversazione inesistente,
  eliminata o di altro workspace, 400 per formato non valido, scope `read`;
- `POST /conversations/import`: validazione stretta (400), limiti (413),
  redazione in ingresso, nessun run/tool, audit, 403 senza scope `write`,
  idempotenza opzionale (replay/`idempotency_conflict`), isolamento workspace,
  roundtrip export→import→export;
- `POST /conversations/{id}/compact`: Idempotency-Key obbligatoria, 404/403/401,
  e risposta onesta `409 invalid_state` (nessun riepilogo finto, nessun run).

Le risposte JSON sono validate contro i JSON Schema di `docs/api/openapi.yaml`
con lo stesso helper del gate di conformità. Solo loopback, tmp_path e dati di
test; nessun segreto reale.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from myagentd.auth.tokens import hash_token
from myagentd.core.logging import utc_now
from myagentd.db.models import (
    AuditEvent,
    Device,
    DeviceSession,
    Message,
    Workspace,
)
from sqlalchemy import select

from conftest import idem_headers
from test_auth import bearer, create_direct_session
from test_harness import _env, _make_project
from test_openapi_conformance import _check

READ_TOKEN = "at_export_read_0123456789"
READ_REFRESH = "rt_export_read_0123456789"
FOREIGN_TOKEN = "at_export_foreign_0123456789abcdef"
FOREIGN_REFRESH = "rt_export_foreign_0123456789abcdef"


# --------------------------------------------------------------------- helper
def _conv(operator: TestClient, headers: dict[str, str], **body: Any) -> dict[str, Any]:
    response = operator.post("/api/v1/conversations", json=body, headers=headers)
    assert response.status_code == 201, response.text
    result: dict[str, Any] = response.json()
    return result


def _seed_messages(
    container: Any,
    conversation_id: str,
    entries: list[tuple[str, Any, str]],
    *,
    start: datetime | None = None,
) -> list[str]:
    """Inserisce messaggi deterministici (senza avviare run) per l'export."""

    base = start or (utc_now() - timedelta(minutes=10))
    ids: list[str] = []
    with container.db.session() as session:
        for seq, (role, content, status) in enumerate(entries):
            message_id = f"msg_seed_{conversation_id.split('_')[-1]}_{seq:04d}"
            ids.append(message_id)
            session.add(
                Message(
                    id=message_id,
                    conversation_id=conversation_id,
                    run_id=None,
                    role=role,
                    content=content,
                    status=status,
                    client_message_id=None,
                    seq=seq,
                    model="fake-chat" if role == "assistant" else None,
                    usage=None,
                    error=None,
                    completed_at=base + timedelta(milliseconds=seq) if status == "complete" else None,
                    created_at=base + timedelta(milliseconds=seq),
                )
            )
    return ids


def _read_only_headers(container: Any) -> dict[str, str]:
    tokens = create_direct_session(
        container,
        device_id="dev_export_readonly",
        scopes=["read"],
        token=READ_TOKEN,
        refresh=READ_REFRESH,
    )
    return bearer(tokens)


def _foreign_headers(container: Any) -> dict[str, str]:
    """Dispositivo con scope read/write in un workspace separato (isolamento)."""

    now = utc_now()
    with container.db.session() as session:
        if session.get(Workspace, "ws_export_altro") is None:
            session.add(Workspace(id="ws_export_altro", name="Altro workspace export"))
            session.flush()
        session.add(
            Device(
                id="dev_export_foreign",
                workspace_id="ws_export_altro",
                name="foreign-export",
                platform="linux",
                app_version="0.1.0",
                scopes=["read", "write"],
                status="active",
            )
        )
        session.add(
            DeviceSession(
                id="sess_dev_export_foreign",
                device_id="dev_export_foreign",
                family_id="fam_dev_export_foreign",
                access_token_hash=hash_token(FOREIGN_TOKEN),
                refresh_token_hash=hash_token(FOREIGN_REFRESH),
                access_expires_at=now + timedelta(hours=1),
                refresh_expires_at=now + timedelta(days=1),
                authenticated_at=now,
                created_at=now,
            )
        )
    return {"Authorization": f"Bearer {FOREIGN_TOKEN}"}


def _source_message(
    index: int,
    *,
    role: str = "user",
    text: str = "ciao",
    status: str = "complete",
    conversation_id: str = "conv_sorgente",
    created_at: str | None = None,
    **extra: Any,
) -> dict[str, Any]:
    stamp = created_at or "2026-12-01T09:00:00Z"
    message: dict[str, Any] = {
        "id": f"msg_src_{index:04d}",
        "conversation_id": conversation_id,
        "role": role,
        "content": [{"type": "text", "text": text}],
        "status": status,
        "created_at": stamp,
    }
    message.update(extra)
    return message


def _export_doc(
    messages: list[dict[str, Any]] | None = None,
    *,
    conversation_id: str = "conv_sorgente",
    title: str = "Conversazione importata",
    status: str = "active",
    project_id: str | None = None,
    default_model: str | None = None,
    **extra: Any,
) -> dict[str, Any]:
    document: dict[str, Any] = {
        "conversation": {
            "id": conversation_id,
            "project_id": project_id,
            "title": title,
            "default_model": default_model,
            "status": status,
            "last_message_at": None,
            "last_message_preview": None,
            "active_run_id": None,
            "message_count": len(messages or []),
            "created_at": "2026-12-01T08:00:00Z",
            "updated_at": "2026-12-01T09:00:00Z",
        },
        "messages": list(messages or []),
        "exported_at": "2026-12-01T10:00:00Z",
    }
    document.update(extra)
    return document


def _import(
    operator: TestClient,
    headers: dict[str, str],
    document: dict[str, Any],
    *,
    key: str | None = None,
    **extra: Any,
) -> Any:
    body: dict[str, Any] = {"export": document, **extra}
    merged = dict(headers)
    if key is not None:
        merged["Idempotency-Key"] = key
    return operator.post("/api/v1/conversations/import", json=body, headers=merged)


def _expect_error(response: Any, method: str, path: str, status: int, code: str) -> dict[str, Any]:
    # Le risposte d'errore in OpenAPI sono `$ref` a `components/responses/*`:
    # `_check` verifica lo status e lascia il body al test (nessuno schema
    # inline da validare). Per gli eventuali schema inline usa il body validato.
    body = _check(response, method, path, status)
    if body is None:
        body = response.json()
    assert body["code"] == code, body
    return body


# =========================================================================
# Export
# =========================================================================
def test_export_json_redacts_conforms_and_isolates(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, _admin, operator, headers, _ws):
        conv = _conv(
            operator,
            headers,
            title="Segreti api_key=sk-titolo-export-123456",
        )
        _seed_messages(
            container,
            conv["id"],
            [
                (
                    "user",
                    [
                        {
                            "type": "text",
                            "text": "Il mio api_key=sk-segreto-export-123456 e Bearer tokenabcdefghijk",
                        }
                    ],
                    "complete",
                ),
                (
                    "assistant",
                    [
                        {
                            "type": "tool_call",
                            "tool_call_id": "tc_1",
                            "tool_name": "fs.read",
                            "arguments": {
                                "path": "README.md",
                                "api_key": "sk-arg-segreto-123456",
                            },
                            "status": "completed",
                            "result_preview": "contenuto con sk-preview-123456",
                        },
                        {
                            "type": "tool_result",
                            "tool_call_id": "tc_1",
                            "status": "ok",
                            "summary": "letto",
                        },
                        {"type": "text", "text": "Fatto."},
                    ],
                    "complete",
                ),
                ("user", [{"type": "text", "text": "Grazie"}], "complete"),
            ],
        )
        export_path = "/conversations/{conversation_id}/export"

        exported = operator.post(
            f"/api/v1/conversations/{conv['id']}/export",
            json={"format": "json", "include_attachments": True},
            headers=headers,
        )
        body = _check(exported, "POST", export_path, 200)
        assert body is not None
        assert body["conversation"]["id"] == conv["id"]
        assert body["conversation"]["title"] == "Segreti api_key=[REDACTED]"
        assert body["exported_at"].endswith("Z")
        assert [item["role"] for item in body["messages"]] == ["user", "assistant", "user"]
        # Allegati: il sottosistema file non esiste, quindi nessun metadato.
        assert body["attachments"] == []
        assert body.get("truncated") is not True
        # Redazione: nessun segreto nel documento e percorsi tracciati.
        raw_text = exported.text
        for secret in (
            "sk-titolo-export",
            "sk-segreto-export",
            "tokenabcdefghijk",
            "sk-arg-segreto",
            "sk-preview",
        ):
            assert secret not in raw_text, secret
        redactions = set(body["redactions"])
        assert "conversation.title" in redactions
        assert "messages[0].content[0].text" in redactions
        assert "messages[1].content[0].arguments.api_key" in redactions
        # Il tool_call resta strutturato, con il solo valore sensibile redatto.
        tool_call = body["messages"][1]["content"][0]
        assert tool_call["type"] == "tool_call"
        assert tool_call["arguments"]["path"] == "README.md"
        assert tool_call["arguments"]["api_key"] == "[REDACTED]"
        assert body["messages"][1]["content"][1]["type"] == "tool_result"

        # Senza include_attachments il campo non compare.
        plain = _check(
            operator.post(
                f"/api/v1/conversations/{conv['id']}/export",
                json={"format": "json"},
                headers=headers,
            ),
            "POST",
            export_path,
            200,
        )
        assert plain is not None and "attachments" not in plain

        # Markdown: media type dedicato, redatto, ordinato e leggibile.
        markdown = operator.post(
            f"/api/v1/conversations/{conv['id']}/export",
            json={"format": "markdown", "include_attachments": True},
            headers=headers,
        )
        assert markdown.status_code == 200, markdown.text
        assert markdown.headers["content-type"].split(";")[0] == "text/markdown"
        text = markdown.text
        assert text.startswith("# Segreti api_key=[REDACTED]\n")
        assert "## Messaggi" in text
        assert "### 1. user" in text and "### 2. assistant" in text and "### 3. user" in text
        assert "tool_call" in text and "Fatto." in text
        assert "Allegati (metadati)**: nessuno" in text
        for secret in ("sk-segreto-export", "tokenabcdefghijk", "sk-arg-segreto", "sk-preview"):
            assert secret not in text, secret

        # 400: formato non dichiarato / body mancante.
        bad_format = operator.post(
            f"/api/v1/conversations/{conv['id']}/export",
            json={"format": "pdf"},
            headers=headers,
        )
        _expect_error(bad_format, "POST", export_path, 400, "validation_error")
        missing_body = operator.post(f"/api/v1/conversations/{conv['id']}/export", headers=headers)
        _expect_error(missing_body, "POST", export_path, 400, "validation_error")

        # 404: id sconosciuto e conversazione eliminata.
        _expect_error(
            operator.post(
                "/api/v1/conversations/conv_inesistente/export",
                json={"format": "json"},
                headers=headers,
            ),
            "POST",
            export_path,
            404,
            "not_found",
        )
        deleted = _conv(operator, headers, title="Da eliminare")
        assert operator.delete(f"/api/v1/conversations/{deleted['id']}", headers=headers).status_code == 204
        _expect_error(
            operator.post(
                f"/api/v1/conversations/{deleted['id']}/export",
                json={"format": "json"},
                headers=headers,
            ),
            "POST",
            export_path,
            404,
            "not_found",
        )

        # Auth/scope: 401 senza token; un token `read` può esportare (sola lettura).
        unauth = operator.post(f"/api/v1/conversations/{conv['id']}/export", json={"format": "json"})
        _expect_error(unauth, "POST", export_path, 401, "unauthenticated")
        read_only = _read_only_headers(container)
        allowed = operator.post(
            f"/api/v1/conversations/{conv['id']}/export",
            json={"format": "json"},
            headers=read_only,
        )
        _check(allowed, "POST", export_path, 200)

        # Isolamento workspace: un dispositivo di un altro workspace non vede la
        # conversazione (404, non 403: nessun oracle di esistenza).
        foreign = _foreign_headers(container)
        _expect_error(
            operator.post(
                f"/api/v1/conversations/{conv['id']}/export",
                json={"format": "json"},
                headers=foreign,
            ),
            "POST",
            export_path,
            404,
            "not_found",
        )
        # ... e la conversazione creata nel workspace altrui non è visibile qui.
        foreign_conv = _conv(operator, foreign, title="Conversazione altrui")
        _expect_error(
            operator.post(
                f"/api/v1/conversations/{foreign_conv['id']}/export",
                json={"format": "json"},
                headers=headers,
            ),
            "POST",
            export_path,
            404,
            "not_found",
        )


def test_export_truncates_large_conversations(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, _admin, operator, headers, _ws):
        conv = _conv(operator, headers, title="Grande")
        entries = [("user", [{"type": "text", "text": f"messaggio {i}"}], "complete") for i in range(502)]
        _seed_messages(container, conv["id"], entries)
        exported = _check(
            operator.post(
                f"/api/v1/conversations/{conv['id']}/export",
                json={"format": "json"},
                headers=headers,
            ),
            "POST",
            "/conversations/{conversation_id}/export",
            200,
        )
        assert exported is not None
        assert exported["truncated"] is True
        assert exported["conversation"]["message_count"] == 502
        assert len(exported["messages"]) == 500
        # Troncamento agli ultimi 500 (i due più vecchi esclusi).
        assert exported["messages"][0]["content"][0]["text"] == "messaggio 2"
        assert exported["messages"][-1]["content"][0]["text"] == "messaggio 501"
        markdown = operator.post(
            f"/api/v1/conversations/{conv['id']}/export",
            json={"format": "markdown"},
            headers=headers,
        )
        assert markdown.status_code == 200
        assert "- **Troncata**: sì" in markdown.text
        assert "- **Messaggi esportati**: 500 di 502" in markdown.text


# =========================================================================
# Import
# =========================================================================
def test_import_roundtrip_idempotency_and_export_after_import(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, _admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        source = _conv(operator, headers, title="Roundtrip", default_model="fake-chat")
        same_instant = utc_now() - timedelta(minutes=5)
        _seed_messages(
            container,
            source["id"],
            [
                ("user", [{"type": "text", "text": "Domanda uno"}], "complete"),
                (
                    "assistant",
                    [
                        {
                            "type": "tool_call",
                            "tool_call_id": "tc_r",
                            "tool_name": "fs.list",
                            "arguments": {"path": "."},
                            "status": "completed",
                            "result_preview": "README.md",
                        },
                        {"type": "tool_result", "tool_call_id": "tc_r", "status": "ok", "summary": "ok"},
                        {"type": "text", "text": "Risposta uno"},
                    ],
                    "complete",
                ),
                ("user", [{"type": "text", "text": "Domanda due"}], "complete"),
            ],
            start=same_instant,
        )
        exported = _check(
            operator.post(
                f"/api/v1/conversations/{source['id']}/export",
                json={"format": "json"},
                headers=headers,
            ),
            "POST",
            "/conversations/{conversation_id}/export",
            200,
        )
        assert exported is not None
        original_messages = exported["messages"]

        import_path = "/conversations/import"
        key = "import-roundtrip-1"
        first = _import(
            operator,
            headers,
            exported,
            key=key,
            project_id=project["id"],
        )
        result = _check(first, "POST", import_path, 201, headers=("Location",))
        assert result is not None
        imported_id = result["conversation"]["id"]
        assert imported_id != source["id"]
        assert first.headers["Location"] == f"/api/v1/conversations/{imported_id}"
        assert result["conversation"]["title"] == "Roundtrip"
        assert result["conversation"]["project_id"] == project["id"]
        assert result["conversation"]["default_model"] == "fake-chat"
        assert result["conversation"]["status"] == "active"
        assert result["imported_messages"] == 3
        assert result["skipped_messages"] == 0
        assert result["conversation"]["message_count"] == 3
        assert isinstance(result["warnings"], list)
        # I messaggi sorgente non avevano run_id/client_message_id: nessun
        # warning su di essi (i casi con run_id sono coperti dall'altro test).
        assert not any("run_id" in warning for warning in result["warnings"])

        # I messaggi importati conservano ordine, ruoli, contenuto e stato.
        messages = operator.get(f"/api/v1/conversations/{imported_id}/messages", headers=headers).json()[
            "items"
        ]
        assert [item["role"] for item in messages] == [item["role"] for item in original_messages]
        assert [item["content"] for item in messages] == [item["content"] for item in original_messages]
        assert all(item["run_id"] is None for item in messages)
        assert all(item["client_message_id"] is None for item in messages)
        assert [item["status"] for item in messages] == ["complete", "complete", "complete"]
        assert messages[0]["created_at"] <= messages[1]["created_at"] <= messages[2]["created_at"]
        assert (
            operator.get(f"/api/v1/conversations/{imported_id}", headers=headers).json()[
                "last_message_preview"
            ]
            == "Domanda due"
        )

        # Audit: evento `conversation.imported` con conteggi, senza segreti.
        with container.db.session() as session:
            events = list(
                session.scalars(
                    select(AuditEvent).where(
                        AuditEvent.action == "conversation.imported",
                        AuditEvent.target_id == imported_id,
                    )
                )
            )
        assert len(events) == 1
        assert events[0].details["imported_messages"] == 3
        assert events[0].details["source_conversation_id"] == source["id"]

        # Replay: stessa chiave + stesso documento → stessa risposta/Location.
        replay = _import(operator, headers, exported, key=key, project_id=project["id"])
        _check(replay, "POST", import_path, 201, headers=("Location",))
        assert replay.json() == result
        assert replay.headers["Location"] == first.headers["Location"]
        # ... senza creare una seconda conversazione.
        matches = [
            item
            for item in operator.get("/api/v1/conversations?limit=200", headers=headers).json()["items"]
            if item["title"] == "Roundtrip"
        ]
        assert len(matches) == 2  # sorgente + importata

        # Stessa chiave con documento diverso → 409 idempotency_conflict.
        conflict = _import(
            operator,
            headers,
            exported,
            key=key,
            project_id=project["id"],
            title="Titolo diverso",
        )
        _expect_error(conflict, "POST", import_path, 409, "idempotency_conflict")

        # Idempotency-Key opzionale: senza header si crea una nuova conversazione.
        no_key = _import(operator, headers, exported)
        no_key_body = _check(no_key, "POST", import_path, 201, headers=("Location",))
        assert no_key_body is not None
        assert no_key_body["conversation"]["id"] not in (imported_id, source["id"])
        # Senza project_id e senza titolo nella richiesta: progetto di origine
        # ignorato, titolo dal documento.
        assert no_key_body["conversation"]["project_id"] is None

        # Export dopo import: stessa sequenza di messaggi, nessuna redazione.
        re_exported = _check(
            operator.post(
                f"/api/v1/conversations/{imported_id}/export",
                json={"format": "json"},
                headers=headers,
            ),
            "POST",
            "/conversations/{conversation_id}/export",
            200,
        )
        assert re_exported is not None
        assert "redactions" not in re_exported
        assert [item["content"] for item in re_exported["messages"]] == [
            item["content"] for item in original_messages
        ]
        assert [item["role"] for item in re_exported["messages"]] == [
            item["role"] for item in original_messages
        ]

        # Import nel workspace altrui: nessuna visibilità incrociata.
        foreign = _foreign_headers(container)
        foreign_import = _import(operator, foreign, exported)
        foreign_body = _check(foreign_import, "POST", import_path, 201, headers=("Location",))
        assert foreign_body is not None
        foreign_id = foreign_body["conversation"]["id"]
        _expect_error(
            operator.get(f"/api/v1/conversations/{foreign_id}", headers=headers),
            "GET",
            "/conversations/{conversation_id}",
            404,
            "not_found",
        )
        # Il progetto del workspace principale non è utilizzabile dall'altro.
        foreign_project = _import(operator, foreign, exported, project_id=project["id"])
        _expect_error(foreign_project, "POST", import_path, 400, "validation_error")


def test_import_validates_schema_scope_and_limits(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, _admin, operator, headers, _ws):
        import_path = "/conversations/import"
        valid = _export_doc([_source_message(0)])

        # Auth/scope: 401 senza token; 403 con token di sola lettura.
        _expect_error(
            operator.post("/api/v1/conversations/import", json={"export": valid}),
            "POST",
            import_path,
            401,
            "unauthenticated",
        )
        read_only = _read_only_headers(container)
        _expect_error(
            _import(operator, read_only, valid),
            "POST",
            import_path,
            403,
            "forbidden",
        )

        # 400: schema/semantica (tutto rifiutato senza creare conversazioni).
        def assert_400(body: Any, **kwargs: Any) -> None:
            _expect_error(
                _import(operator, headers, body, **kwargs), "POST", import_path, 400, "validation_error"
            )

        assert_400(valid, extra_field="x")
        assert_400({**_export_doc(), "export": {**_export_doc(), "sconosciuto": 1}})
        assert_400(_export_doc([_source_message(0, role="hacker")]))
        assert_400(_export_doc([_source_message(0, status="boh")]))
        assert_400(_export_doc([_source_message(0, created_at="not-a-date")]))
        assert_400(_export_doc([_source_message(0, created_at="2026-12-01T09:00:00")]))
        assert_400(_export_doc([_source_message(0, conversation_id="conv_altra")]))
        assert_400(_export_doc([_source_message(0)], title="   "))
        assert_400(_export_doc([_source_message(0, content="")]))
        assert_400(_export_doc([_source_message(0, content=[])]))
        assert_400(_export_doc([_source_message(0, content=[{"type": "image", "file_id": "file_1"}])]))
        assert_400(_export_doc([_source_message(0, content=[{"type": "file", "file_id": "file_1"}])]))
        assert_400(_export_doc([_source_message(0, content=[{"type": "sconosciuto"}])]))
        assert_400(
            _export_doc(
                [
                    _source_message(
                        0,
                        completed_at="2026-12-01T08:00:00Z",
                        created_at="2026-12-01T09:00:00Z",
                    )
                ]
            )
        )
        assert_400(valid, project_id="proj_inesistente")
        assert_400(valid, title="x" * 201)
        # Validazione Pydantic: manca `export` / `exported_at`.
        _expect_error(
            operator.post("/api/v1/conversations/import", json={}, headers=headers),
            "POST",
            import_path,
            400,
            "validation_error",
        )
        invalid_export = _export_doc([_source_message(0)])
        invalid_export.pop("exported_at")
        assert_400(invalid_export)

        # 413: troppi messaggi (501 > 500), senza superare il limite HTTP del body.
        too_many = _export_doc([_source_message(i) for i in range(501)])
        assert len(json.dumps({"export": too_many})) < 1_000_000
        oversized = _import(operator, headers, too_many)
        _expect_error(oversized, "POST", import_path, 413, "payload_too_large")
        # 413: singolo messaggio oltre MAX_MESSAGE_CHARS (200_000 caratteri).
        huge_message = _export_doc([_source_message(0, text="a" * 200_001)])
        assert len(json.dumps({"export": huge_message})) < 1_000_000
        _expect_error(_import(operator, headers, huge_message), "POST", import_path, 413, "payload_too_large")

        # Nessuna conversazione è stata creata dai tentativi falliti.
        created = operator.get("/api/v1/conversations", headers=headers).json()["items"]
        assert created == []


def test_import_redacts_secrets_and_normalizes_active_messages(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, _admin, operator, headers, _ws):
        document = _export_doc(
            [
                _source_message(
                    0,
                    text="api_key=sk-segreto-import-123456 e Bearer abcdefghijklmnop",
                    run_id="run_originale",
                    client_message_id="7f6d4a7e-1111-4222-8333-944455556666",
                ),
                {
                    "id": "msg_src_0001",
                    "conversation_id": "conv_sorgente",
                    "role": "assistant",
                    "content": [],
                    "status": "pending",
                    "created_at": "2026-12-01T09:00:01Z",
                },
            ],
            title="Titolo api_key=sk-title-import-123456",
            status="archived",
            project_id="proj_origine",
        )
        document["conversation"]["active_run_id"] = "run_originale"
        result = _check(
            _import(operator, headers, document, key="import-redact-1"),
            "POST",
            "/conversations/import",
            201,
            headers=("Location",),
        )
        assert result is not None
        conversation = result["conversation"]
        assert conversation["status"] == "active"
        assert conversation["project_id"] is None
        assert conversation["title"] == "Titolo api_key=[REDACTED]"
        assert result["imported_messages"] == 2
        warnings = result["warnings"]
        assert any("pending/streaming" in warning for warning in warnings)
        assert any("redatti" in warning for warning in warnings)
        assert any("project_id di origine" in warning for warning in warnings)
        assert any("active_run_id" in warning for warning in warnings)
        assert any("run_id" in warning for warning in warnings)
        assert any("client_message_id" in warning for warning in warnings)

        # Messaggi: segreti redatti, pending → cancelled, run/client id azzerati.
        messages = operator.get(
            f"/api/v1/conversations/{conversation['id']}/messages", headers=headers
        ).json()["items"]
        assert [item["role"] for item in messages] == ["user", "assistant"]
        assert [item["status"] for item in messages] == ["complete", "cancelled"]
        user_text = messages[0]["content"][0]["text"]
        assert "api_key=[REDACTED]" in user_text
        assert "sk-segreto-import" not in user_text
        assert "Bearer [REDACTED]" in user_text
        assert "abcdefghijklmnop" not in user_text
        assert messages[0]["run_id"] is None
        assert messages[0]["client_message_id"] is None
        assert messages[1]["run_id"] is None
        assert messages[1]["content"] == []

        # Il documento persistito non contiene i segreti; l'audit nemmeno.
        dumped = json.dumps(
            operator.get(f"/api/v1/conversations/{conversation['id']}", headers=headers).json()
        )
        assert "sk-title-import" not in dumped and "sk-segreto-import" not in dumped
        with container.db.session() as session:
            audit = session.scalar(
                select(AuditEvent).where(
                    AuditEvent.action == "conversation.imported",
                    AuditEvent.target_id == conversation["id"],
                )
            )
        assert audit is not None
        serialized = json.dumps(audit.details)
        assert "sk-title-import" not in serialized and "sk-segreto-import" not in serialized
        assert audit.details["imported_messages"] == 2

        # L'export successivo non trova più nulla da redigere.
        re_exported = _check(
            operator.post(
                f"/api/v1/conversations/{conversation['id']}/export",
                json={"format": "json"},
                headers=headers,
            ),
            "POST",
            "/conversations/{conversation_id}/export",
            200,
        )
        assert re_exported is not None
        assert "redactions" not in re_exported


def test_import_respects_http_body_limit_and_total_content_limit(tmp_path: Path) -> None:
    # Body HTTP oltre max_body_bytes → 413 dal middleware, prima della route.
    with _env(tmp_path / "body", max_body_bytes=8192) as (_container, _admin, operator, headers, _ws):
        document = _export_doc([_source_message(0, text="a" * 9000)])
        response = _import(operator, headers, document)
        _expect_error(response, "POST", "/conversations/import", 413, "payload_too_large")

    # Totale contenuto oltre MAX_IMPORT_TOTAL_CHARS (1_000_000), con body HTTP
    # consentito (max_body_bytes alzato): il limite logico resta 413.
    with _env(tmp_path / "total", max_body_bytes=4 * 1024 * 1024) as (
        _container,
        _admin,
        operator,
        headers,
        _ws,
    ):
        messages = [
            _source_message(i, text="b" * 180_000, created_at=f"2026-12-01T09:0{i}:00Z") for i in range(6)
        ]
        document = _export_doc(messages)
        assert len(json.dumps({"export": document})) < 4 * 1024 * 1024
        response = _import(operator, headers, document)
        _expect_error(response, "POST", "/conversations/import", 413, "payload_too_large")


# =========================================================================
# Compattazione
# =========================================================================
def test_compact_is_honest_and_matches_openapi_errors(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, _admin, operator, headers, _ws):
        compact_path = "/conversations/{conversation_id}/compact"
        conv = _conv(operator, headers, title="Da compattare")
        _seed_messages(container, conv["id"], [("user", [{"type": "text", "text": "ciao"}], "complete")])

        # Idempotency-Key obbligatoria (OpenAPI): 400 se manca.
        missing_key = operator.post(f"/api/v1/conversations/{conv['id']}/compact", headers=headers)
        _expect_error(missing_key, "POST", compact_path, 400, "validation_error")

        # Auth: 401 senza token; 403 con token di sola lettura.
        _expect_error(
            operator.post(
                f"/api/v1/conversations/{conv['id']}/compact",
                headers=idem_headers({}),
            ),
            "POST",
            compact_path,
            401,
            "unauthenticated",
        )
        read_only = _read_only_headers(container)
        _expect_error(
            operator.post(
                f"/api/v1/conversations/{conv['id']}/compact",
                headers=idem_headers(read_only),
            ),
            "POST",
            compact_path,
            403,
            "forbidden",
        )

        # Onestà: il motore non compatta; 409 invalid_state (documentato), nessun
        # run creato, messaggi e conversazione invariati.
        response = operator.post(
            f"/api/v1/conversations/{conv['id']}/compact",
            headers=idem_headers(headers),
        )
        body = _expect_error(response, "POST", compact_path, 409, "invalid_state")
        assert "non è ancora disponibile" in body["detail"]
        runs = operator.get(f"/api/v1/runs?conversation_id={conv['id']}", headers=headers).json()["items"]
        assert runs == []
        view = operator.get(f"/api/v1/conversations/{conv['id']}", headers=headers).json()
        assert view["message_count"] == 1
        assert view["status"] == "active"
        messages = operator.get(f"/api/v1/conversations/{conv['id']}/messages", headers=headers).json()[
            "items"
        ]
        assert [item["role"] for item in messages] == ["user"]

        # 404: conversazione inesistente, eliminata o di altro workspace.
        _expect_error(
            operator.post(
                "/api/v1/conversations/conv_inesistente/compact",
                headers=idem_headers(headers),
            ),
            "POST",
            compact_path,
            404,
            "not_found",
        )
        deleted = _conv(operator, headers, title="Eliminata")
        assert operator.delete(f"/api/v1/conversations/{deleted['id']}", headers=headers).status_code == 204
        _expect_error(
            operator.post(
                f"/api/v1/conversations/{deleted['id']}/compact",
                headers=idem_headers(headers),
            ),
            "POST",
            compact_path,
            404,
            "not_found",
        )
        foreign = _foreign_headers(container)
        _expect_error(
            operator.post(
                f"/api/v1/conversations/{conv['id']}/compact",
                headers=idem_headers(foreign),
            ),
            "POST",
            compact_path,
            404,
            "not_found",
        )
