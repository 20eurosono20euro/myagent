"""B-07: conversazioni, messaggi chat/agent, FTS, usage, SSE /events e ticket."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from myagentd.db.models import EventRecord, Run
from sqlalchemy import select

from test_harness import _env, _make_fake_provider, _make_project, _wait

TIMING = {"event_poll_seconds": 0.03, "event_stream_max_seconds": 0.6, "event_heartbeat_seconds": 1.0}


def _conv(operator: TestClient, headers: dict[str, str], **body: Any) -> dict[str, Any]:
    response = operator.post("/api/v1/conversations", json=body, headers=headers)
    assert response.status_code == 201, response.text
    result: dict[str, Any] = response.json()
    return result


def _client_msg(**overrides: Any) -> str:
    return str(uuid.uuid4()) if "client_message_id" not in overrides else overrides["client_message_id"]


def _turn(
    operator: TestClient,
    headers: dict[str, str],
    conversation_id: str,
    *,
    content: Any = "Ciao, chi sei?",
    mode: str = "chat",
    idem: str | None = None,
    client_message_id: str | None = None,
    **extra: Any,
) -> Any:
    payload: dict[str, Any] = {
        "client_message_id": client_message_id or _client_msg(),
        "content": content,
        "mode": mode,
    }
    payload.update(extra)
    return operator.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        json=payload,
        headers={**headers, "Idempotency-Key": idem or f"turn-{uuid.uuid4()}"},
    )


def _parse_sse(text: str) -> list[dict[str, Any]]:
    """Estrae i frame SSE (id/event/data) e ignora commenti/heartbeat."""

    frames: list[dict[str, Any]] = []
    for block in text.split("\n\n"):
        block = block.strip()
        if not block or block.startswith(":"):
            continue
        frame: dict[str, Any] = {}
        for line in block.splitlines():
            if line.startswith("id: "):
                frame["id"] = line[4:]
            elif line.startswith("event: "):
                frame["event"] = line[7:]
            elif line.startswith("data: "):
                frame["data"] = json.loads(line[6:])
        if frame:
            frames.append(frame)
    return frames


# ===================================================================== conversazioni
def test_conversation_crud_and_fts(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, _admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        created = operator.post("/api/v1/conversations", json={"title": "Prima chat"}, headers=headers)
        assert created.status_code == 201, created.text
        first = created.json()
        assert created.headers["Location"] == f"/api/v1/conversations/{first['id']}"
        assert first["id"].startswith("conv_")
        assert first["title"] == "Prima chat"
        assert first["status"] == "active"
        assert first["project_id"] is None
        assert first["message_count"] == 0
        assert first["active_run_id"] is None
        assert first["last_message_at"] is None and first["last_message_preview"] is None

        second = _conv(
            operator, headers, project_id=project["id"], title="Con progetto", default_model="fake-chat"
        )
        assert second["project_id"] == project["id"]
        assert second["default_model"] == "fake-chat"
        assert (
            operator.post(
                "/api/v1/conversations", json={"project_id": "proj_inesistente"}, headers=headers
            ).status_code
            == 400
        )
        assert (
            operator.post("/api/v1/conversations", json={"title": "   "}, headers=headers).status_code == 400
        )

        listing = operator.get("/api/v1/conversations", headers=headers).json()
        assert {item["id"] for item in listing["items"]} == {first["id"], second["id"]}
        assert listing["next_cursor"] is None
        searched = operator.get("/api/v1/conversations?q=Prima", headers=headers).json()
        assert [item["id"] for item in searched["items"]] == [first["id"]]
        by_project = operator.get(f"/api/v1/conversations?project_id={project['id']}", headers=headers).json()
        assert [item["id"] for item in by_project["items"]] == [second["id"]]

        got = operator.get(f"/api/v1/conversations/{first['id']}", headers=headers)
        assert got.status_code == 200 and got.json()["title"] == "Prima chat"
        assert operator.get("/api/v1/conversations/conv_inesistente", headers=headers).status_code == 404
        assert operator.get("/api/v1/conversations", headers={}).status_code == 401

        patched = operator.patch(
            f"/api/v1/conversations/{first['id']}",
            json={"title": "Rinominata", "status": "archived"},
            headers=headers,
        )
        assert patched.status_code == 200, patched.text
        assert patched.json()["title"] == "Rinominata"
        assert patched.json()["status"] == "archived"
        assert (
            operator.patch(
                f"/api/v1/conversations/{first['id']}", json={"status": "boh"}, headers=headers
            ).status_code
            == 400
        )

        deleted = operator.delete(f"/api/v1/conversations/{first['id']}", headers=headers)
        assert deleted.status_code == 204
        assert operator.get(f"/api/v1/conversations/{first['id']}", headers=headers).status_code == 404
        remaining = operator.get("/api/v1/conversations", headers=headers).json()["items"]
        assert [item["id"] for item in remaining] == [second["id"]]
        assert operator.delete(f"/api/v1/conversations/{first['id']}", headers=headers).status_code == 404
        with container.db.session() as session:
            from myagentd.db.models import AuditEvent

            actions = [row.action for row in session.scalars(select(AuditEvent))]
            assert "conversation.created" in actions
            assert "conversation.updated" in actions
            assert "conversation.deleted" in actions


# ===================================================================== chat
def test_chat_turn_completes_and_updates_messages(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (_container, admin, operator, headers, _ws):
        _make_fake_provider(
            admin, headers, name="Fake chat", final_text="Ciao! Sono pronto.", secret="sk-fake-chat-11111111"
        )
        conv = _conv(operator, headers, title="Chat")
        client_id = _client_msg()
        idem = "idem-chat-1"
        accepted = _turn(
            operator,
            headers,
            conv["id"],
            content="Ciao, chi sei?",
            idem=idem,
            client_message_id=client_id,
            mode="chat",
        )
        assert accepted.status_code == 202, accepted.text
        body = accepted.json()
        assert set(body) == {"run_id", "user_message_id", "assistant_message_id"}
        assert body["run_id"].startswith("run_")
        assert body["user_message_id"].startswith("msg_")
        assert body["assistant_message_id"].startswith("msg_")
        assert body["user_message_id"] != body["assistant_message_id"]
        run_id = body["run_id"]

        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        assert run["kind"] == "chat" and run["mode"] == "chat"
        assert run["conversation_id"] == conv["id"]
        assert run["result"] == {"text": "Ciao! Sono pronto."}
        assert [step["type"] for step in run["steps"]] == ["llm"]
        assert run["counters"]["tool_calls"] == 0
        assert run["counters"]["llm_calls"] == 1
        assert run["counters"]["approvals_requested"] == 0

        messages = operator.get(f"/api/v1/conversations/{conv['id']}/messages", headers=headers).json()
        assert messages["next_cursor"] is None
        user_msg, assistant_msg = messages["items"]
        assert user_msg["id"] == body["user_message_id"]
        assert user_msg["role"] == "user"
        assert user_msg["status"] == "complete"
        assert user_msg["content"] == [{"type": "text", "text": "Ciao, chi sei?"}]
        assert user_msg["client_message_id"] == client_id
        assert user_msg["run_id"] == run_id
        assert assistant_msg["id"] == body["assistant_message_id"]
        assert assistant_msg["role"] == "assistant"
        assert assistant_msg["status"] == "complete"
        assert assistant_msg["content"] == [{"type": "text", "text": "Ciao! Sono pronto."}]
        assert assistant_msg["completed_at"] is not None
        assert assistant_msg["model"] == "fake-chat"
        assert assistant_msg["usage"]["tokens_in"] > 0
        assert assistant_msg["error"] is None

        view = operator.get(f"/api/v1/conversations/{conv['id']}", headers=headers).json()
        assert view["message_count"] == 2
        assert view["active_run_id"] is None
        assert view["last_message_at"] is not None
        assert "Ciao, chi sei?" in view["last_message_preview"]

        # Idempotenza header: replay stessa chiave+body → stessi ID; body diverso → 409
        replay = _turn(
            operator,
            headers,
            conv["id"],
            content="Ciao, chi sei?",
            idem=idem,
            client_message_id=client_id,
            mode="chat",
        )
        assert replay.status_code == 202 and replay.json() == body
        conflict = _turn(operator, headers, conv["id"], content="Altro testo", idem=idem, mode="chat")
        assert conflict.status_code == 409
        assert conflict.json()["code"] == "idempotency_conflict"
        # Dedup per client_message_id con nuova Idempotency-Key → stesso turno
        dedup = _turn(
            operator,
            headers,
            conv["id"],
            content="Ciao, chi sei?",
            idem="idem-chat-2",
            client_message_id=client_id,
            mode="chat",
        )
        assert dedup.status_code == 202
        assert dedup.json() == body
        # Nessun nuovo messaggio creato dai replay
        assert (
            len(operator.get(f"/api/v1/conversations/{conv['id']}/messages", headers=headers).json()["items"])
            == 2
        )

        # Paginazione messaggi
        page1 = operator.get(f"/api/v1/conversations/{conv['id']}/messages?limit=1", headers=headers).json()
        assert len(page1["items"]) == 1 and page1["next_cursor"]
        page2 = operator.get(
            f"/api/v1/conversations/{conv['id']}/messages?limit=1&after={page1['next_cursor']}",
            headers=headers,
        ).json()
        assert [item["id"] for item in page2["items"]] == [body["assistant_message_id"]]
        assert page2["next_cursor"] is None

        # Ricerca FTS sul contenuto dei messaggi
        found = operator.get("/api/v1/conversations?q=pronto", headers=headers).json()
        assert [item["id"] for item in found["items"]] == [conv["id"]]
        miss = operator.get("/api/v1/conversations?q=inesistentezzz", headers=headers).json()
        assert miss["items"] == []

        # Run list filtrata per conversazione
        runs = operator.get(f"/api/v1/runs?conversation_id={conv['id']}", headers=headers).json()
        assert [item["id"] for item in runs["items"]] == [run_id]


# ===================================================================== agent da conversazione
def test_agent_turn_with_tools_updates_message_and_emits_delta(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _make_fake_provider(
            admin,
            headers,
            name="Fake agent-chat",
            tool_plan=[{"tool": "fs.read", "arguments": {"path": "README.md"}}],
            final_text="Letto il README.",
            secret="sk-fake-agentconv-22222222",
        )
        conv = _conv(operator, headers, project_id=project["id"], title="Agent chat")
        accepted = _turn(operator, headers, conv["id"], content="Leggi README.md e riassumi", mode="agent")
        assert accepted.status_code == 202, accepted.text
        body = accepted.json()
        run = _wait(operator, headers, body["run_id"])
        assert run["status"] == "completed", run
        assert run["mode"] == "agent" and run["kind"] == "agent"
        assert run["conversation_id"] == conv["id"]
        assert run["result"] == {"text": "Letto il README."}
        messages = operator.get(f"/api/v1/conversations/{conv['id']}/messages", headers=headers).json()[
            "items"
        ]
        assert [item["role"] for item in messages] == ["user", "assistant"]
        assistant = messages[1]
        assert assistant["id"] == body["assistant_message_id"]
        assert assistant["status"] == "complete"
        # Tool block persistiti nella cronologia + testo finale in coda
        assert [block["type"] for block in assistant["content"]] == [
            "tool_call",
            "tool_result",
            "text",
        ]
        call_block, result_block, text_block = assistant["content"]
        assert call_block["tool_name"] == "fs.read" and call_block["status"] == "completed"
        assert call_block["arguments"] == {"path": "README.md"}
        assert result_block["tool_call_id"] == call_block["tool_call_id"]
        assert result_block["status"] == "ok"
        assert text_block == {"type": "text", "text": "Letto il README."}
        assert assistant["usage"]["tokens_in"] > 0

        # Eventi message.delta reali (CHAT-02): i chunk compongono il testo finale
        with container.db.session() as session:
            events = list(session.scalars(select(EventRecord).order_by(EventRecord.seq)))
        deltas = [event for event in events if event.type == "message.delta"]
        assert len(deltas) >= 2  # "Letto il README." in chunk da 8 caratteri
        assert "".join(event.data["delta"] for event in deltas) == "Letto il README."
        for delta in deltas:
            assert delta.run_id == body["run_id"]
            assert delta.conversation_id == conv["id"]
            assert delta.data["message_id"] == body["assistant_message_id"]
            assert delta.data["kind"] == "text"
            assert delta.data["delta"] != ""
        # FTS: il testo dell'assistente è ricercabile
        found = operator.get("/api/v1/conversations?q=README", headers=headers).json()
        assert [item["id"] for item in found["items"]] == [conv["id"]]

        # Un turno agent su conversazione senza progetto → 400
        conv_no_project = _conv(operator, headers, title="Senza progetto")
        refused = _turn(operator, headers, conv_no_project["id"], content="Fai qualcosa", mode="agent")
        assert refused.status_code == 400
        assert refused.json()["code"] == "validation_error"
        assert "project_id" in refused.json()["detail"]


def test_agent_conversation_with_approval_and_cancel(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (_container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _make_fake_provider(
            admin,
            headers,
            name="Fake approval-chat",
            tool_plan=[{"tool": "shell.exec", "arguments": {"argv": ["echo", "ciao"]}}],
            final_text="Comando eseguito.",
            secret="sk-fake-apprconv-33333333",
        )
        conv = _conv(operator, headers, project_id=project["id"])
        accepted = _turn(operator, headers, conv["id"], content="Esegui echo", mode="agent")
        run_id = accepted.json()["run_id"]
        run = _wait(operator, headers, run_id, target="waiting_approval")
        assert run["status"] == "waiting_approval"
        # Conversazione con run attivo: non eliminabile
        blocked = operator.delete(f"/api/v1/conversations/{conv['id']}", headers=headers)
        assert blocked.status_code == 409
        assert blocked.json()["code"] == "conflict"
        view = operator.get(f"/api/v1/conversations/{conv['id']}", headers=headers).json()
        assert view["active_run_id"] == run_id
        pending_msgs = operator.get(f"/api/v1/conversations/{conv['id']}/messages", headers=headers).json()[
            "items"
        ]
        assert pending_msgs[1]["status"] == "pending"
        assert pending_msgs[1]["content"] == []

        # Annullamento del run dal controllo run: il placeholder diventa cancelled
        cancelled = operator.post(
            f"/api/v1/runs/{run_id}/cancel", json={"reason": "stop test"}, headers=headers
        )
        assert cancelled.status_code == 202, cancelled.text
        assert cancelled.json()["status"] == "cancelled"
        messages = operator.get(f"/api/v1/conversations/{conv['id']}/messages", headers=headers).json()[
            "items"
        ]
        assert messages[1]["status"] == "cancelled"
        assert messages[1]["error"]["code"] == "cancelled"
        # Ora l'eliminazione è consentita
        assert operator.delete(f"/api/v1/conversations/{conv['id']}", headers=headers).status_code == 204


# ===================================================================== validazione messaggi
def test_message_validation(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (_container, _admin, operator, headers, _ws):
        conv = _conv(operator, headers, title="Validazione")
        url = f"/api/v1/conversations/{conv['id']}/messages"
        # Senza Idempotency-Key → 400
        missing = operator.post(
            url, json={"client_message_id": _client_msg(), "content": "x", "mode": "chat"}, headers=headers
        )
        assert missing.status_code == 400
        assert missing.json()["code"] == "validation_error"
        assert "Idempotency-Key" in missing.json()["detail"]
        cases: list[tuple[dict[str, Any], str]] = [
            ({"client_message_id": "non-uuid", "content": "x", "mode": "chat"}, "UUID"),
            ({"client_message_id": _client_msg(), "content": "   ", "mode": "chat"}, "content"),
            (
                {
                    "client_message_id": _client_msg(),
                    "content": [{"type": "image", "file_id": "f"}],
                    "mode": "chat",
                },
                "text",
            ),
            (
                {"client_message_id": _client_msg(), "content": "x", "mode": "chat", "attachments": ["f_1"]},
                "attachments",
            ),
            (
                {"client_message_id": _client_msg(), "content": "x", "mode": "agent", "agent_id": "ag_1"},
                "agent_id",
            ),
            ({"client_message_id": _client_msg(), "content": "x", "mode": "boh"}, "mode"),
        ]
        for payload, needle in cases:
            response = operator.post(
                url, json=payload, headers={**headers, "Idempotency-Key": f"v-{uuid.uuid4()}"}
            )
            assert response.status_code == 400, (payload, response.text)
            body = response.json()
            assert body["code"] == "validation_error"
            if needle == "mode":  # errore di schema Pydantic → errors[] con il campo
                assert any("mode" in item["field"] for item in body["errors"])
            else:
                assert needle in body["detail"], (needle, body["detail"])
        # Conversazione inesistente → 404
        unknown = _turn(operator, headers, "conv_inesistente", content="x", mode="chat")
        assert unknown.status_code == 404
        # Senza auth → 401
        assert (
            operator.post(
                url,
                json={"client_message_id": _client_msg(), "content": "x", "mode": "chat"},
                headers={"Idempotency-Key": "no-auth"},
            ).status_code
            == 401
        )


# ===================================================================== usage
def test_usage_events_and_summary(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (_container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        pid = _make_fake_provider(
            admin,
            headers,
            name="Fake usage",
            tool_plan=[{"tool": "fs.list", "arguments": {"path": "."}}],
            final_text="Fatto.",
            secret="sk-fake-usage-44444444",
        )
        conv = _conv(operator, headers, project_id=project["id"])
        accepted = _turn(operator, headers, conv["id"], content="Elenca i file", mode="agent")
        run_id = accepted.json()["run_id"]
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed"
        # Due chiamate LLM (tool + risposta finale) → due UsageEvent
        events = operator.get("/api/v1/usage/events", headers=headers)
        assert events.status_code == 200, events.text
        page = events.json()
        assert len(page["items"]) == 2
        first = page["items"][0]
        assert first["provider_id"] == pid
        assert first["credential_id"]
        assert first["model"] == "fake-chat"
        assert first["run_id"] == run_id
        assert first["conversation_id"] == conv["id"]
        assert first["tokens_in"] > 0 and first["cost_usd"] is not None
        assert first["estimated"] is True
        assert first["outcome"] == "success"
        assert first["trace_id"] == run["trace_id"]
        assert not any(item["id"].startswith("sk-") for item in page["items"])

        # Filtri
        assert (
            len(operator.get(f"/api/v1/usage/events?run_id={run_id}", headers=headers).json()["items"]) == 2
        )
        assert operator.get(f"/api/v1/usage/events?provider_id={pid}", headers=headers).json()["items"]
        assert operator.get("/api/v1/usage/events?model=altro-modello", headers=headers).json()["items"] == []
        assert operator.get(f"/api/v1/usage/events?project_id={project['id']}", headers=headers).json()[
            "items"
        ]
        assert (
            operator.get("/api/v1/usage/events?project_id=proj_altro", headers=headers).json()["items"] == []
        )
        assert operator.get("/api/v1/usage/events?from=non-data", headers=headers).status_code == 400
        assert (
            operator.get(
                "/api/v1/usage/events?from=2026-12-20T10:00:00Z&to=2026-12-20T09:00:00Z", headers=headers
            ).status_code
            == 400
        )

        summary = operator.get("/api/v1/usage/summary", headers=headers)
        assert summary.status_code == 200, summary.text
        body = summary.json()
        assert set(body) == {
            "window",
            "totals",
            "series",
            "by_provider",
            "by_model",
            "by_credential",
            "by_run",
        }
        assert body["window"]["from"].endswith("Z") and body["window"]["to"].endswith("Z")
        totals = body["totals"]
        assert totals["tokens_in"] == sum(item["tokens_in"] for item in page["items"])
        assert totals["tokens_out"] == sum(item["tokens_out"] for item in page["items"])
        assert totals["estimated"]["requests"] == 2
        assert totals["measured"]["requests"] == 0
        assert totals["requests"] == 2
        assert float(totals["cost_usd"]) > 0
        assert body["by_provider"][0]["provider_id"] == pid
        assert body["by_provider"][0]["display_name"]
        assert body["by_model"][0]["model"] == "fake-chat"
        assert body["by_model"][0]["display_name"]
        assert "provider_name" in body["by_model"][0]
        assert body["series"] and sum(item["totals"]["requests"] for item in body["series"]) == 2
        assert body["by_credential"][0]["credential_id"] == first["credential_id"]
        assert body["by_run"][0]["run_id"] == run_id
        assert (
            operator.get(f"/api/v1/usage/summary?run_id={run_id}", headers=headers).json()["by_run"][0][
                "run_id"
            ]
            == run_id
        )
        assert operator.get("/api/v1/usage/summary").status_code == 401


# ===================================================================== SSE
def test_sse_events_stream_resume_and_validation(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (_container, admin, operator, headers, _ws):
        _make_fake_provider(
            admin, headers, name="Fake sse", final_text="Risposta SSE.", secret="sk-fake-sse-55555555"
        )
        conv = _conv(operator, headers, title="SSE")
        accepted = _turn(operator, headers, conv["id"], content="Dimmi qualcosa", mode="chat")
        run_id = accepted.json()["run_id"]
        _wait(operator, headers, run_id)

        # Senza auth → 401
        assert operator.get("/api/v1/events").status_code == 401
        # Cursore non valido → 400
        assert operator.get("/api/v1/events?after=abc", headers=headers).status_code == 400
        assert operator.get("/api/v1/events?after=-1", headers=headers).status_code == 400

        # Stream completo filtrato per run (termina al timeout di test 0.6s)
        response = operator.get(f"/api/v1/events?run_id={run_id}", headers=headers)
        assert response.status_code == 200, response.text
        assert response.headers["content-type"].startswith("text/event-stream")
        frames = _parse_sse(response.text)
        assert len(frames) >= 5
        types = [frame["event"] for frame in frames]
        for expected in ("run.status", "usage.updated", "message.delta", "run.completed"):
            assert expected in types
        seqs = [int(frame["id"]) for frame in frames]
        assert seqs == sorted(seqs) and len(set(seqs)) == len(seqs)
        for frame in frames:
            envelope = frame["data"]
            assert envelope["seq"] == int(frame["id"])
            assert envelope["run_id"] == run_id
            assert envelope["conversation_id"] == conv["id"]
            assert envelope["workspace_id"] == "ws_local"
            assert envelope["type"] == frame["event"]
            assert envelope["schema_version"] == 1
            assert envelope["ts"].endswith("Z")
            assert isinstance(envelope["data"], dict)
        delta_frames = [frame for frame in frames if frame["event"] == "message.delta"]
        assert len(delta_frames) >= 2
        assert "".join(frame["data"]["data"]["delta"] for frame in delta_frames) == "Risposta SSE."
        assert all(frame["data"]["data"]["delta"] for frame in delta_frames)
        assert all(frame["data"]["data"]["kind"] == "text" for frame in delta_frames)
        assert {frame["data"]["data"]["message_id"] for frame in delta_frames} == {
            accepted.json()["assistant_message_id"]
        }

        # Ripresa con `after`
        midpoint = int(frames[1]["id"])
        resumed = operator.get(f"/api/v1/events?run_id={run_id}&after={midpoint}", headers=headers)
        resumed_frames = _parse_sse(resumed.text)
        assert resumed_frames and all(int(frame["id"]) > midpoint for frame in resumed_frames)
        assert int(resumed_frames[0]["id"]) == int(frames[2]["id"])

        # Ripresa con Last-Event-ID
        resumed_header = operator.get(
            f"/api/v1/events?run_id={run_id}", headers={**headers, "Last-Event-ID": str(midpoint)}
        )
        header_frames = _parse_sse(resumed_header.text)
        assert header_frames and all(int(frame["id"]) > midpoint for frame in header_frames)
        assert int(header_frames[0]["id"]) == int(frames[2]["id"])

        # Filtro conversazione: tutti gli eventi hanno conversation_id == conv
        by_conv = operator.get(
            f"/api/v1/events?conversation_id={conv['id']}&after={midpoint}", headers=headers
        )
        for frame in _parse_sse(by_conv.text):
            assert frame["data"]["conversation_id"] == conv["id"]

        # Nessun evento per un run diverso
        other = operator.get("/api/v1/events?run_id=run_inesistente", headers=headers)
        assert other.status_code == 200
        assert _parse_sse(other.text) == []


def test_sse_cursor_expired_and_ticket(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (_container, admin, operator, headers, _ws):
        _make_fake_provider(
            admin, headers, name="Fake sse2", final_text="Ok.", secret="sk-fake-sse2-66666666"
        )
        conv = _conv(operator, headers, title="Ticket")
        accepted = _turn(operator, headers, conv["id"], content="Ciao", mode="chat")
        run_id = accepted.json()["run_id"]
        _wait(operator, headers, run_id)

        # Ticket monouso per EventSource
        ticket_resp = operator.post("/api/v1/events/ticket", headers=headers)
        assert ticket_resp.status_code == 201, ticket_resp.text
        ticket = ticket_resp.json()["ticket"]
        assert ticket.startswith("tkt_")
        assert ticket_resp.json()["expires_at"].endswith("Z")
        assert operator.post("/api/v1/events/ticket").status_code == 401

        # Stream con ticket (senza Authorization)
        streamed = operator.get(f"/api/v1/events?run_id={run_id}&ticket={ticket}")
        assert streamed.status_code == 200
        frames = _parse_sse(streamed.text)
        assert frames and any(frame["event"] == "run.completed" for frame in frames)
        # Riuso del ticket → 401
        reused = operator.get(f"/api/v1/events?run_id={run_id}&ticket={ticket}")
        assert reused.status_code == 401
        assert operator.get(f"/api/v1/events?run_id={run_id}&ticket=tkt_invalido").status_code == 401

        # (Il cursore troppo vecchio è verificato nel test con gap piccolo qui sotto.)


def test_sse_heartbeat_and_cursor_expired_with_small_gap(tmp_path: Path) -> None:
    with _env(
        tmp_path,
        event_poll_seconds=0.03,
        event_stream_max_seconds=1.2,
        event_heartbeat_seconds=1.0,
        event_stream_max_gap=2,
    ) as (container, admin, operator, headers, _ws):
        _make_fake_provider(admin, headers, name="Fake hb", final_text="Ok.", secret="sk-fake-hb-77777777")
        conv = _conv(operator, headers, title="Heartbeat")
        accepted = _turn(operator, headers, conv["id"], content="Ciao", mode="chat")
        run_id = accepted.json()["run_id"]
        _wait(operator, headers, run_id)
        with container.db.session() as session:
            seqs = [event.seq for event in session.scalars(select(EventRecord).order_by(EventRecord.seq))]
        latest = seqs[-1]
        assert latest >= 6  # run.status x3 + usage.updated + message.delta + run.completed

        # Cursore troppo vecchio: gap > 2 → 409 event_cursor_expired
        too_old = operator.get("/api/v1/events?after=0", headers=headers)
        assert too_old.status_code == 409
        assert too_old.json()["code"] == "event_cursor_expired"

        # Con cursore recente: stream valido; nessun nuovo evento → heartbeat poi fine
        recent = operator.get(f"/api/v1/events?run_id={run_id}&after={latest - 1}", headers=headers)
        assert recent.status_code == 200
        # Il run ha un solo evento dopo latest-1; poi lo stream resta in attesa e manda heartbeat
        assert ": heartbeat" in recent.text or int(_parse_sse(recent.text)[0]["id"]) == latest


# ===================================================================== auto_prompt da conversazione
def _auto_provider(admin: TestClient, headers: dict[str, str], **options: Any) -> str:
    name = options.pop("name", "Fake auto chat")
    secret = options.pop("secret", "sk-fake-autochat-99999999")
    payload = {
        "name": name,
        "kind": "fake",
        "default_model": "fake-chat",
        "adapter_options": options,
    }
    response = admin.post("/api/v1/providers", json=payload, headers=headers)
    assert response.status_code == 201, response.text
    pid = response.json()["id"]
    cred = admin.post(
        f"/api/v1/providers/{pid}/credentials",
        json={"label": "chiave auto chat", "secret": secret},
        headers=headers,
    )
    assert cred.status_code == 201, cred.text
    return str(pid)


def test_agent_message_auto_prompt_creates_plan_task_verify(tmp_path: Path) -> None:
    from test_auto_prompt import PLAN_1, VERIFY_OK

    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _auto_provider(
            admin,
            headers,
            tool_plan=[{"tool": "fs.write", "arguments": {"path": "esito.txt", "content": "fatto\n"}}],
            final_text="Elenco fatto.",
            plan_json=PLAN_1,
            verify_json=VERIFY_OK,
        )
        conv = _conv(operator, headers, project_id=project["id"], title="Auto da chat")
        accepted = _turn(
            operator,
            headers,
            conv["id"],
            content="Elenca i file della root",
            mode="agent",
            auto_prompt=True,
            max_loop_rounds=1,
        )
        assert accepted.status_code == 202, accepted.text
        body = accepted.json()
        run_id = body["run_id"]
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        assert run["mode"] == "agent" and run["kind"] == "agent"
        assert run["conversation_id"] == conv["id"]
        assert run["plan_version"] == 1
        assert [task["id"] for task in run["plan"]["tasks"]] == ["t1"]
        assert run["plan"]["tasks"][0]["status"] == "done"
        assert run["verification"]["status"] == "verified"
        assert run["verification"]["round"] == 1
        counters = run["counters"]
        assert counters["loop_rounds"] == 1
        assert counters["replans"] == 0
        assert counters["tasks_completed"] == 1
        assert counters["iterations"] == 4
        assert counters["llm_calls"] == 4
        assert counters["tool_calls"] == 1
        # Il run creato ha input.auto_prompt e budget.max_loop_rounds
        with container.db.session() as session:
            run_row = session.get(Run, run_id)
            assert run_row is not None
            assert run_row.input["auto_prompt"] is True
            assert run_row.budget == {"max_loop_rounds": 1}
            conv_events = list(
                session.scalars(
                    select(EventRecord)
                    .where(EventRecord.run_id == run_id, EventRecord.conversation_id == conv["id"])
                    .order_by(EventRecord.seq)
                )
            )
        types = [event.type for event in conv_events]
        for expected in (
            "plan.updated",
            "loop.round.started",
            "plan.task.started",
            "plan.task.finished",
            "verification.updated",
            "loop.round.finished",
            "message.delta",
            "run.completed",
        ):
            assert expected in types, (expected, types)
        # Il messaggio assistente finale contiene la sintesi con verifica
        messages = operator.get(f"/api/v1/conversations/{conv['id']}/messages", headers=headers).json()[
            "items"
        ]
        assert [m["role"] for m in messages] == ["user", "assistant"]
        assistant = messages[1]
        assert assistant["id"] == body["assistant_message_id"]
        assert assistant["status"] == "complete"
        final_text = assistant["content"][-1]["text"]
        assert final_text.startswith("Piano demo")
        assert "Verifica (verified): tutto ok" in final_text
        assert run["result"]["text"] == final_text
        delta_events = [event for event in conv_events if event.type == "message.delta"]
        assert len(delta_events) == 1
        assert delta_events[0].data["delta"] == final_text
        assert delta_events[0].data["message_id"] == body["assistant_message_id"]


def test_chat_message_rejects_auto_prompt_and_max_loop_rounds(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (_container, admin, operator, headers, ws):
        _auto_provider(admin, headers, final_text="Ok.")
        conv = _conv(operator, headers, title="Chat no auto")
        url = f"/api/v1/conversations/{conv['id']}/messages"

        def post(**extra: Any) -> Any:
            payload = {"client_message_id": _client_msg(), "content": "ciao", "mode": "chat", **extra}
            return operator.post(url, json=payload, headers={**headers, "Idempotency-Key": str(uuid.uuid4())})

        # Chat + auto_prompt=true → 400 (non ignorato)
        denied = post(auto_prompt=True)
        assert denied.status_code == 400, denied.text
        assert denied.json()["code"] == "validation_error"
        assert 'mode="agent"' in denied.json()["detail"]
        # Chat + max_loop_rounds valorizzato → 400
        denied_rounds = post(max_loop_rounds=2)
        assert denied_rounds.status_code == 400, denied_rounds.text
        assert denied_rounds.json()["code"] == "validation_error"
        # Chat normale (auto_prompt=false, max_loop_rounds assente) → 202
        ok = post()
        assert ok.status_code == 202, ok.text
        run = _wait(operator, headers, ok.json()["run_id"])
        assert run["status"] == "completed"
        assert run["mode"] == "chat"
        assert "auto_prompt" not in run["steps"][0].get("input", {})

        # max_loop_rounds non valido (0, negativo, stringa) → 400 schema
        project = _make_project(operator, headers, ws)
        agent_conv = _conv(operator, headers, project_id=project["id"])
        agent_url = f"/api/v1/conversations/{agent_conv['id']}/messages"
        for bad in (0, -1, "due"):
            response = operator.post(
                agent_url,
                json={
                    "client_message_id": _client_msg(),
                    "content": "fai",
                    "mode": "agent",
                    "auto_prompt": True,
                    "max_loop_rounds": bad,
                },
                headers={**headers, "Idempotency-Key": str(uuid.uuid4())},
            )
            assert response.status_code == 400, (bad, response.text)
            body = response.json()
            assert body["code"] == "validation_error"
            assert any("max_loop_rounds" in item["field"] for item in body["errors"])


def test_agent_message_auto_prompt_respects_max_loop_rounds(tmp_path: Path) -> None:
    from test_auto_prompt import PLAN_1, VERIFY_FAIL, VERIFY_OK

    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _auto_provider(
            admin,
            headers,
            tool_plan=[{"tool": "fs.write", "arguments": {"path": "esito.txt", "content": "fatto\n"}}],
            final_text="Fatto.",
            plan_json=PLAN_1,
            verify_json=[VERIFY_FAIL, VERIFY_OK],
        )
        # max_loop_rounds=1: un solo round, il verifier fallisce → completed con failed (no replan)
        conv_one = _conv(operator, headers, project_id=project["id"])
        accepted_one = _turn(
            operator,
            headers,
            conv_one["id"],
            content="Elenca i file",
            mode="agent",
            auto_prompt=True,
            max_loop_rounds=1,
        )
        assert accepted_one.status_code == 202, accepted_one.text
        run_one = _wait(operator, headers, accepted_one.json()["run_id"])
        assert run_one["status"] == "completed", run_one
        assert run_one["plan_version"] == 1
        assert run_one["verification"]["status"] == "failed"
        assert run_one["verification"]["status"] != "verified"
        assert run_one["counters"]["loop_rounds"] == 1
        assert run_one["counters"]["replans"] == 0
        assert run_one["counters"]["tasks_completed"] == 1
        assert run_one["counters"]["iterations"] == 4
    # Default (max_loop_rounds assente) → 2 round: round 1 needs_work, round 2 verified.
    # Env separato: il workspace parte pulito, quindi il file scritto nel task è
    # un'evidenza reale (diff del checkpoint) per il verifier.
    with _env(tmp_path / "default", **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _auto_provider(
            admin,
            headers,
            tool_plan=[{"tool": "fs.write", "arguments": {"path": "esito.txt", "content": "fatto\n"}}],
            final_text="Fatto.",
            plan_json=PLAN_1,
            verify_json=[VERIFY_FAIL, VERIFY_OK],
        )
        conv_default = _conv(operator, headers, project_id=project["id"])
        accepted_default = _turn(
            operator,
            headers,
            conv_default["id"],
            content="Elenca i file",
            mode="agent",
            auto_prompt=True,
        )
        assert accepted_default.status_code == 202, accepted_default.text
        run_default = _wait(operator, headers, accepted_default.json()["run_id"])
        assert run_default["status"] == "completed", run_default
        assert run_default["plan_version"] == 2
        assert run_default["verification"]["status"] == "verified"
        assert run_default["verification"]["round"] == 2
        assert run_default["counters"]["loop_rounds"] == 2
        assert run_default["counters"]["replans"] == 1
        assert run_default["counters"]["tasks_completed"] == 2
        evidence = run_default["verification"]["evidence"]
        assert [item["kind"] for item in evidence] == ["file", "reviewer"]
        assert evidence[0]["reference"] == "esito.txt" and evidence[0]["passed"] is True
        with container.db.session() as session:
            run_row = session.get(Run, accepted_default.json()["run_id"])
            assert run_row is not None and run_row.budget == {}
            assert run_row.input["auto_prompt"] is True
