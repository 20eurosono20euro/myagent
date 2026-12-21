"""CHAT-02: streaming token-per-token (delta SSE reali) per chat e agent da conversazione."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import httpx
from myagentd.core.container import AppContainer
from myagentd.db.models import Approval, AuditEvent, EventRecord, Message, Run, RunStep, UsageEvent
from myagentd.providers.adapters import (
    AdapterCall,
    AnthropicMessagesAdapter,
    FakeAdapter,
    OpenAIChatAdapter,
    ProviderAdapter,
)
from myagentd.providers.types import (
    ChatMessage,
    CompletionRequest,
    CompletionResult,
    ToolCall,
    ToolSpec,
    Usage,
)
from sqlalchemy import select

from test_auto_prompt import PLAN_1, VERIFY_OK
from test_chat import _conv, _turn
from test_harness import _env, _make_project, _start_run, _wait
from test_plan_review import _provider
from test_providers import _admin_headers, _create_credential, _create_provider
from test_providers import _env as _providers_env

TIMING = {"event_poll_seconds": 0.05, "event_stream_max_seconds": 0.6, "event_heartbeat_seconds": 1.0}


def _events(container: AppContainer, run_id: str) -> list[EventRecord]:
    with container.db.session() as session:
        return list(
            session.scalars(
                select(EventRecord).where(EventRecord.run_id == run_id).order_by(EventRecord.seq.asc())
            )
        )


def _of_type(events: list[EventRecord], event_type: str) -> list[dict[str, Any]]:
    return [event.data for event in events if event.type == event_type]


def _deltas(events: list[EventRecord]) -> list[str]:
    return [str(data["delta"]) for data in _of_type(events, "message.delta")]


def _wait_until(predicate: Any, *, timeout: float = 8.0, interval: float = 0.02) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return False


def _steps_db(container: AppContainer, run_id: str) -> list[RunStep]:
    with container.db.session() as session:
        return list(
            session.scalars(select(RunStep).where(RunStep.run_id == run_id).order_by(RunStep.index.asc()))
        )


def _usage_events(container: AppContainer, run_id: str) -> list[UsageEvent]:
    with container.db.session() as session:
        return list(
            session.scalars(
                select(UsageEvent).where(UsageEvent.run_id == run_id).order_by(UsageEvent.created_at.asc())
            )
        )


# ===================================================================== chat: delta multipli
def test_chat_streams_multiple_deltas_and_final_message(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, _ws):
        _provider(
            admin,
            headers,
            name="Fake stream",
            final_text="Ciao! Sono pronto.",
            secret="sk-fake-stream-11111111",
        )
        conv = _conv(operator, headers, title="Chat stream")
        client_id = "22222222-2222-4222-8222-222222222222"
        accepted = _turn(
            operator,
            headers,
            conv["id"],
            content="Ciao",
            mode="chat",
            idem="stream-chat-1",
            client_message_id=client_id,
        )
        assert accepted.status_code == 202, accepted.text
        body = accepted.json()
        run_id = body["run_id"]
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        assert run["result"] == {"text": "Ciao! Sono pronto."}
        events = _events(container, run_id)
        deltas = _deltas(events)
        # Fake: chunk da 8 caratteri → 3 delta reali, non un unico delta col testo finale
        assert deltas == ["Ciao! So", "no pront", "o."]
        assert "".join(deltas) == "Ciao! Sono pronto."
        for data in _of_type(events, "message.delta"):
            assert set(data) == {"message_id", "delta", "kind"}
            assert data["message_id"] == body["assistant_message_id"]
            assert data["kind"] == "text" and data["delta"] != ""
        # usage registrato una sola volta (un solo usage.updated, un solo UsageEvent)
        assert len(_of_type(events, "usage.updated")) == 1
        usage_rows = _usage_events(container, run_id)
        assert len(usage_rows) == 1
        assert usage_rows[0].tokens_in == run["usage"]["tokens_in"]
        assert usage_rows[0].tokens_out == run["usage"]["tokens_out"]
        assert str(usage_rows[0].cost_usd) == run["usage"]["cost_usd"] or float(
            usage_rows[0].cost_usd
        ) == float(run["usage"]["cost_usd"])
        assert run["counters"]["iterations"] == 1  # una chiamata = una iterazione
        steps = _steps_db(container, run_id)
        assert len(steps) == 1 and steps[0].kind == "llm"
        assert steps[0].input["stream"] is True
        assert (steps[0].output or {}).get("streamed") is True
        # Il run.completed arriva dopo tutti i delta
        types = [event.type for event in events]
        assert types.index("run.completed") > max(
            index for index, event in enumerate(events) if event.type == "message.delta"
        )
        # Messaggio finale coerente
        messages = operator.get(f"/api/v1/conversations/{conv['id']}/messages", headers=headers).json()[
            "items"
        ]
        assistant = messages[1]
        assert assistant["status"] == "complete"
        assert assistant["content"] == [{"type": "text", "text": "Ciao! Sono pronto."}]

        # Idempotenza invariata: replay del POST non duplica stream/messaggi/usage
        replay = _turn(
            operator,
            headers,
            conv["id"],
            content="Ciao",
            mode="chat",
            idem="stream-chat-1",
            client_message_id=client_id,
        )
        assert replay.status_code == 202 and replay.json() == body
        events_after = _events(container, run_id)
        assert _deltas(events_after) == deltas
        assert len(_usage_events(container, run_id)) == 1
        assert (
            len(operator.get(f"/api/v1/conversations/{conv['id']}/messages", headers=headers).json()["items"])
            == 2
        )


def test_agent_conversation_streams_final_text_after_tool_call(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name="Fake stream agent",
            tool_plan=[{"tool": "fs.read", "arguments": {"path": "README.md"}}],
            final_text="Letto il README.",
            secret="sk-fake-stream-agent-22222222",
        )
        conv = _conv(operator, headers, project_id=project["id"], title="Agent stream")
        accepted = _turn(
            operator, headers, conv["id"], content="Leggi README", mode="agent", idem="stream-agent-1"
        )
        assert accepted.status_code == 202, accepted.text
        body = accepted.json()
        run_id = body["run_id"]
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        assert run["result"] == {"text": "Letto il README."}
        assert [step["type"] for step in run["steps"]] == ["llm", "tool", "llm"]
        assert run["counters"]["iterations"] == 2 and run["counters"]["tool_calls"] == 1
        events = _events(container, run_id)
        deltas = _deltas(events)
        assert deltas == ["Letto il", " README."]
        assert "".join(deltas) == "Letto il README."
        assert all(
            data["message_id"] == body["assistant_message_id"] for data in _of_type(events, "message.delta")
        )
        tool_starts = _of_type(events, "tool_call.start")
        # tool_call.start/end sono quelli dell'esecuzione del tool, non dello stream
        assert [data["tool_name"] for data in tool_starts] == ["fs.read"]
        assert _of_type(events, "tool_call.end")[0]["status"] == "ok"
        assert "tool_call.delta" not in [event.type for event in events]
        steps = _steps_db(container, run_id)
        assert [step.kind for step in steps] == ["llm", "tool", "llm"]
        assert steps[0].input["stream"] is True and steps[2].input["stream"] is True
        assert steps[1].input["tool"] == "fs.read"
        # Due chiamate LLM → due usage event, nessun doppio conteggio per i delta
        usage_rows = _usage_events(container, run_id)
        assert len(usage_rows) == 2
        assert len(_of_type(events, "usage.updated")) == 2
        assert sum(row.tokens_in for row in usage_rows) == run["usage"]["tokens_in"]
        messages = operator.get(f"/api/v1/conversations/{conv['id']}/messages", headers=headers).json()[
            "items"
        ]
        assert messages[1]["status"] == "complete"
        assert [block["type"] for block in messages[1]["content"]] == [
            "tool_call",
            "tool_result",
            "text",
        ]
        assert messages[1]["content"][-1] == {"type": "text", "text": "Letto il README."}


# ===================================================================== OpenAI Chat reale (mock) con tool calls
def _sse(*chunks: dict[str, Any] | str) -> str:
    lines: list[str] = []
    for chunk in chunks:
        if isinstance(chunk, str):
            lines.append(f"data: {chunk}\n\n")
        else:
            lines.append(f"data: {json.dumps(chunk)}\n\n")
    lines.append("data: [DONE]\n\n")
    return "".join(lines)


def test_openai_chat_streaming_text_and_tool_calls_end_to_end(tmp_path: Path) -> None:
    requests_seen: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        requests_seen.append(payload)
        has_tool_result = any(message.get("role") == "tool" for message in payload.get("messages") or [])
        if not has_tool_result:
            sse = _sse(
                {
                    "model": "gpt-x",
                    "choices": [{"delta": {"content": "Cerco nel file. "}, "finish_reason": None}],
                },
                {
                    "model": "gpt-x",
                    "choices": [
                        {
                            "delta": {
                                "tool_calls": [
                                    {
                                        "index": 0,
                                        "id": "call_abc",
                                        "type": "function",
                                        "function": {"name": "fs.read", "arguments": ""},
                                    }
                                ]
                            },
                            "finish_reason": None,
                        }
                    ],
                },
                {
                    "model": "gpt-x",
                    "choices": [
                        {
                            "delta": {"tool_calls": [{"index": 0, "function": {"arguments": '{"path":'}}]},
                            "finish_reason": None,
                        }
                    ],
                },
                {
                    "model": "gpt-x",
                    "choices": [
                        {
                            "delta": {
                                "tool_calls": [{"index": 0, "function": {"arguments": '"README.md"}'}}]
                            },
                            "finish_reason": "tool_calls",
                        }
                    ],
                },
                {
                    "model": "gpt-x",
                    "choices": [],
                    "usage": {"prompt_tokens": 12, "completion_tokens": 5},
                },
            )
        else:
            sse = _sse(
                {"model": "gpt-x", "choices": [{"delta": {"content": "Letto: "}, "finish_reason": None}]},
                {"model": "gpt-x", "choices": [{"delta": {"content": "# Demo"}, "finish_reason": None}]},
                {"model": "gpt-x", "choices": [{"delta": {}, "finish_reason": "stop"}]},
                {"model": "gpt-x", "choices": [], "usage": {"prompt_tokens": 20, "completion_tokens": 7}},
            )
        return httpx.Response(200, content=sse.encode(), headers={"content-type": "text/event-stream"})

    with _providers_env(tmp_path, transport=httpx.MockTransport(handler)) as (container, admin, operator):
        headers = _admin_headers(admin, container)
        provider = _create_provider(
            admin,
            headers,
            name="OpenAI stream",
            kind="openai_chat",
            base_url="https://api.example.test/v1",
            default_model="gpt-x",
        )
        _create_credential(
            admin, headers, provider["id"], label="chiave stream", secret="sk-openai-stream-1234567890"
        )
        ws = tmp_path / "ws"
        ws.mkdir()
        (ws / "README.md").write_text("# Demo\ncontenuto di prova\n", encoding="utf-8")
        project = operator.post(
            "/api/v1/projects", json={"name": "Proj stream", "root_path": str(ws)}, headers=headers
        )
        assert project.status_code == 201, project.text
        conv = operator.post(
            "/api/v1/conversations",
            json={"project_id": project.json()["id"], "title": "OpenAI stream"},
            headers=headers,
        ).json()
        turn = operator.post(
            f"/api/v1/conversations/{conv['id']}/messages",
            json={
                "client_message_id": "33333333-3333-4333-8333-333333333333",
                "content": "Leggi README.md",
                "mode": "agent",
            },
            headers={**headers, "Idempotency-Key": "openai-stream-1"},
        )
        assert turn.status_code == 202, turn.text
        run_id = turn.json()["run_id"]
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        assert run["result"] == {"text": "Letto: # Demo"}
        assert run["counters"]["iterations"] == 2 and run["counters"]["tool_calls"] == 1
        # Richieste: prima con tools + stream, seconda con il tool result
        assert len(requests_seen) == 2
        first, second = requests_seen
        assert first["stream"] is True
        assert first.get("stream_options") == {"include_usage": True}
        assert [tool["function"]["name"] for tool in first["tools"]] == [
            "ask",
            "fs.list",
            "fs.patch",
            "fs.read",
            "fs.write",
            "git.diff",
            "git.status",
            "http.fetch",
            "shell.exec",
            "subagent",
        ]
        assert second["stream"] is True
        tool_messages = [m for m in second["messages"] if m.get("role") == "tool"]
        assert len(tool_messages) == 1 and "contenuto di prova" in tool_messages[0]["content"]
        events = _events(container, run_id)
        deltas = _deltas(events)
        # Delta reali: "Cerco nel file. " dalla prima chiamata, poi i pezzi della seconda
        assert deltas == ["Cerco nel file. ", "Letto: ", "# Demo"]
        assert all(
            data["message_id"] == turn.json()["assistant_message_id"]
            for data in _of_type(events, "message.delta")
        )
        # tool call accumulata dai delta e eseguita DOPO la fine dello stream
        starts = _of_type(events, "tool_call.start")
        assert len(starts) == 1 and starts[0]["tool_name"] == "fs.read"
        assert starts[0]["tool_call_id"] == "call_abc"
        assert "tool_call.delta" not in [event.type for event in events]
        # usage dal provider (12/5 e 20/7), una volta per chiamata
        usage_rows = _usage_events(container, run_id)
        assert [(row.tokens_in, row.tokens_out) for row in usage_rows] == [(12, 5), (20, 7)]
        assert run["usage"]["tokens_in"] == 32 and run["usage"]["tokens_out"] == 12
        assert len(_of_type(events, "usage.updated")) == 2
        steps = _steps_db(container, run_id)
        assert [step.kind for step in steps] == ["llm", "tool", "llm"]
        assert steps[0].input["stream"] is True
        # Il messaggio finale sostituisce il testo intermedio con la risposta finale
        messages = operator.get(f"/api/v1/conversations/{conv['id']}/messages", headers=headers).json()[
            "items"
        ]
        assert messages[1]["status"] == "complete"
        assert [block["type"] for block in messages[1]["content"]] == [
            "tool_call",
            "tool_result",
            "text",
        ]
        assert messages[1]["content"][-1] == {"type": "text", "text": "Letto: # Demo"}


# ===================================================================== adapter streaming / fallback
def _anthropic_sse(*frames: dict[str, Any]) -> str:
    return "".join(f"event: {frame['type']}\ndata: {json.dumps(frame)}\n\n" for frame in frames)


def test_anthropic_streaming_text_tool_calls_and_usage() -> None:
    sse = _anthropic_sse(
        {
            "type": "message_start",
            "message": {
                "model": "claude-x",
                "usage": {"input_tokens": 9, "cache_read_input_tokens": 2},
            },
        },
        {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
        {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "Leggo "}},
        {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "il file."}},
        {"type": "content_block_stop", "index": 0},
        {
            "type": "content_block_start",
            "index": 1,
            "content_block": {"type": "tool_use", "id": "toolu_1", "name": "fs.read", "input": {}},
        },
        {
            "type": "content_block_delta",
            "index": 1,
            "delta": {"type": "input_json_delta", "partial_json": '{"path":'},
        },
        {
            "type": "content_block_delta",
            "index": 1,
            "delta": {"type": "input_json_delta", "partial_json": '"README.md"}'},
        },
        {"type": "content_block_stop", "index": 1},
        {"type": "message_delta", "delta": {"stop_reason": "tool_use"}, "usage": {"output_tokens": 4}},
        {"type": "message_stop"},
    )

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["stream"] is True
        assert request.headers["accept"] == "text/event-stream"
        return httpx.Response(
            200,
            headers={"content-type": "text/event-stream"},
            content=sse.encode("utf-8"),
        )

    adapter = AnthropicMessagesAdapter()
    call = AdapterCall(
        secret="sk-ant-test-1234567890",
        base_url="https://api.anthropic.test",
        auth_scheme="x-api-key",
        options={},
        timeout=5.0,
        transport=httpx.MockTransport(handler),
    )
    request = CompletionRequest(
        model="claude-x",
        messages=(ChatMessage("user", "leggi README"),),
        tools=(ToolSpec(name="fs.read", description="Legge un file", parameters={"type": "object"}),),
    )
    events = list(adapter.stream(call, request))
    assert [event.type for event in events] == [
        "text_delta",
        "text_delta",
        "tool_call_start",
        "tool_call_delta",
        "tool_call_delta",
        "tool_call_end",
        "done",
    ]
    assert [event.data["delta"] for event in events if event.type == "text_delta"] == ["Leggo ", "il file."]
    done = events[-1].data
    assert done["tool_calls"] == [{"id": "toolu_1", "name": "fs.read", "arguments": {"path": "README.md"}}]
    assert done["usage"]["tokens_in"] == 9 and done["usage"]["tokens_out"] == 4
    assert done["usage"]["tokens_cache"] == 2
    assert done["finish_reason"] == "tool_use"


def test_base_adapter_stream_falls_back_to_complete() -> None:
    class DummyAdapter(ProviderAdapter):
        kind = "dummy"

        def complete(self, call: AdapterCall, request: CompletionRequest) -> CompletionResult:
            return CompletionResult(
                text="Testo completo.",
                model=request.model,
                usage=Usage(tokens_in=3, tokens_out=2),
                finish_reason="stop",
                tool_calls=(ToolCall("t1", "fs.read", {"path": "README.md"}),),
            )

    adapter = DummyAdapter()
    call = AdapterCall(
        secret="sk-dummy-1234567890",
        base_url="https://dummy.test",
        auth_scheme="bearer",
        options={},
        timeout=2.0,
    )
    request = CompletionRequest(
        model="dummy-x",
        messages=(ChatMessage("user", "ciao"),),
        tools=(ToolSpec(name="fs.read", description="Legge", parameters={"type": "object"}),),
    )
    events = list(adapter.stream(call, request))
    assert [event.type for event in events] == ["text_delta", "done"]
    assert events[0].data["delta"] == "Testo completo."
    done = events[-1].data
    assert done["tool_calls"] == [{"id": "t1", "name": "fs.read", "arguments": {"path": "README.md"}}]
    assert done["usage"]["tokens_in"] == 3 and done["usage"]["tokens_out"] == 2


def test_fake_stream_emits_tool_call_events_and_done_payload() -> None:
    adapter = FakeAdapter()
    call = AdapterCall(
        secret="sk-fake-stream-events",
        base_url=None,
        auth_scheme="bearer",
        options={"tool_plan": [{"tool": "fs.read", "arguments": {"path": "README.md"}}]},
        timeout=2.0,
    )
    request = CompletionRequest(
        model="fake-chat",
        messages=(ChatMessage("user", "leggi"),),
        tools=(ToolSpec(name="fs.read", description="Legge", parameters={"type": "object"}),),
    )
    events = list(adapter.stream(call, request))
    types = [event.type for event in events]
    assert types[-1] == "done"
    assert "tool_call_start" in types and "tool_call_delta" in types and "tool_call_end" in types
    done = events[-1].data
    assert done["tool_calls"] == [
        {"id": "call_fake_0", "name": "fs.read", "arguments": {"path": "README.md"}}
    ]
    assert done["usage"]["tokens_in"] >= 1 and done["usage"]["tokens_out"] >= 1
    start = next(event for event in events if event.type == "tool_call_start")
    assert start.data == {"index": 0, "id": "call_fake_0", "name": "fs.read"}


def test_openai_chat_stream_accumulates_tool_calls_and_usage() -> None:
    sse = _sse(
        {"model": "gpt-x", "choices": [{"delta": {"content": "Cerco"}, "finish_reason": None}]},
        {
            "choices": [
                {
                    "delta": {
                        "tool_calls": [
                            {"index": 0, "id": "call_1", "function": {"name": "fs.read", "arguments": ""}}
                        ]
                    }
                }
            ]
        },
        {"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"arguments": '{"path":'}}]}}]},
        {"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"arguments": '"README.md"}'}}]}}]},
        {"choices": [{"delta": {}, "finish_reason": "tool_calls"}]},
        {"choices": [], "usage": {"prompt_tokens": 11, "completion_tokens": 7}},
    )
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(json.loads(request.content))
        return httpx.Response(200, content=sse.encode(), headers={"content-type": "text/event-stream"})

    adapter = OpenAIChatAdapter()
    call = AdapterCall(
        secret="sk-openai-test-1234567890",
        base_url="https://api.example.test/v1",
        auth_scheme="bearer",
        options={},
        timeout=5.0,
        transport=httpx.MockTransport(handler),
    )
    request = CompletionRequest(
        model="gpt-x",
        messages=(ChatMessage("user", "leggi README"),),
        tools=(ToolSpec(name="fs.read", description="Legge", parameters={"type": "object"}),),
    )
    events = list(adapter.stream(call, request))
    assert seen["stream"] is True
    assert seen["stream_options"] == {"include_usage": True}
    assert seen["tools"][0]["function"]["name"] == "fs.read"
    assert [event.type for event in events] == [
        "text_delta",
        "tool_call_start",
        "tool_call_delta",
        "tool_call_delta",
        "tool_call_end",
        "done",
    ]
    assert events[0].data["delta"] == "Cerco"
    assert events[-2].data["arguments"] == {"path": "README.md"}
    done = events[-1].data
    assert done["tool_calls"] == [{"id": "call_1", "name": "fs.read", "arguments": {"path": "README.md"}}]
    assert done["usage"] == {"tokens_in": 11, "tokens_out": 7, "tokens_cache": 0}
    assert done["finish_reason"] == "tool_calls"


# ===================================================================== failover pre/post delta
def test_failover_before_first_delta_then_streams_from_next_credential(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, _ws):
        provider = _create_provider(
            admin,
            headers,
            name="Fake failover stream",
            kind="fake",
            default_model="fake-chat",
            adapter_options={"final_text": "Ok dal secondo."},
        )
        bad = _create_credential(
            admin, headers, provider["id"], label="A rotta", secret="sk-fake__err:rate_limit:60", priority=1
        )
        good = _create_credential(
            admin, headers, provider["id"], label="B buona", secret="sk-fake-stream-good", priority=2
        )
        conv = _conv(operator, headers, title="Failover stream")
        accepted = _turn(operator, headers, conv["id"], content="Ciao", mode="chat", idem="fo-stream-1")
        run_id = accepted.json()["run_id"]
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        assert run["result"] == {"text": "Ok dal secondo."}
        steps = _steps_db(container, run_id)
        assert [step.kind for step in steps] == ["llm", "llm"]
        assert steps[0].status == "failed" and steps[0].input["attempt"] == 1
        assert steps[0].input["credential_id"] == bad["id"]
        assert steps[1].status == "completed" and steps[1].input["stream"] is True
        assert steps[1].input["credential_id"] == good["id"]
        events = _events(container, run_id)
        assert "".join(_deltas(events)) == "Ok dal secondo."
        usage_rows = _usage_events(container, run_id)
        assert [row.credential_id for row in usage_rows] == [good["id"]]
        with container.db.session() as session:
            actions = [row.action for row in session.scalars(select(AuditEvent))]
        assert "run.failover" in actions
        assert "run.stream_interrupted" not in actions


def test_no_failover_after_partial_stream_and_partial_text_preserved(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, _ws):
        provider = _create_provider(
            admin,
            headers,
            name="Fake mid-stream error",
            kind="fake",
            default_model="fake-chat",
            adapter_options={
                "final_text": "Testo che si interrompe a metà strada.",
                "stream_error": "server",
                "stream_error_after_chunks": 1,
            },
        )
        bad = _create_credential(
            admin, headers, provider["id"], label="A", secret="sk-fake-midstream-a", priority=1
        )
        good = _create_credential(
            admin, headers, provider["id"], label="B", secret="sk-fake-midstream-b", priority=2
        )
        conv = _conv(operator, headers, title="Errore mid-stream")
        accepted = _turn(operator, headers, conv["id"], content="Ciao", mode="chat", idem="mid-stream-1")
        run_id = accepted.json()["run_id"]
        run = _wait(operator, headers, run_id)
        assert run["status"] == "failed", run
        assert run["error"]["code"] == "provider_error"
        assert run["error"]["error_class"] == "server"
        assert "stream interrotto" in run["error"]["message"]
        # Un solo tentativo: nessun failover verso la credenziale B dopo il primo delta
        steps = _steps_db(container, run_id)
        assert len(steps) == 1
        assert steps[0].status == "failed" and steps[0].input["attempt"] == 1
        assert steps[0].input["credential_id"] == bad["id"]
        assert (steps[0].output or {}).get("partial_text", "").startswith("Testo ch")
        events = _events(container, run_id)
        deltas = _deltas(events)
        assert deltas == ["Testo ch"]  # un solo chunk emesso prima dell'errore
        assert "run.completed" not in [event.type for event in events]
        assert _usage_events(container, run_id) == []
        # La credenziale B non è stata usata; l'audit registra l'interruzione
        with container.db.session() as session:
            actions = [row.action for row in session.scalars(select(AuditEvent))]
            interrupted = list(
                session.scalars(select(AuditEvent).where(AuditEvent.action == "run.stream_interrupted"))
            )
        assert "run.failover" not in actions
        assert len(interrupted) == 1
        assert interrupted[0].details["error_class"] == "server"
        assert interrupted[0].details["text_chars"] == len("Testo ch")
        usage_b = operator.get(f"/api/v1/usage/events?credential_id={good['id']}", headers=headers).json()
        assert usage_b["items"] == []
        # Testo parziale conservato nel messaggio assistente (failed)
        messages = operator.get(f"/api/v1/conversations/{conv['id']}/messages", headers=headers).json()[
            "items"
        ]
        assistant = messages[1]
        assert assistant["status"] == "failed"
        assert assistant["content"] == [{"type": "text", "text": "Testo ch"}]
        assert assistant["error"]["code"] == "provider_error"
        assert run["counters"]["iterations"] == 1


# ===================================================================== cancel e pausa durante lo stream
def test_cancel_during_stream_preserves_partial_without_usage(tmp_path: Path) -> None:
    full_text = "Prima parte del testo che arriva a pezzi e poi viene fermata."
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, _ws):
        _provider(
            admin,
            headers,
            name="Fake slow stream",
            final_text=full_text,
            secret="sk-fake-slow-cancel",
        )
        # riavvia con opzioni stream lente: il provider è già creato; aggiorna adapter_options via API admin
        providers_list = admin.get("/api/v1/providers", headers=headers).json()["items"]
        pid = providers_list[0]["id"]
        patched = admin.patch(
            f"/api/v1/providers/{pid}",
            json={"adapter_options": {"final_text": full_text, "stream_delay_seconds": 0.15}},
            headers={**headers, "If-Match": providers_list[0]["etag"]},
        )
        assert patched.status_code == 200, patched.text
        conv = _conv(operator, headers, title="Cancel stream")
        accepted = _turn(operator, headers, conv["id"], content="Ciao", mode="chat", idem="cancel-stream-1")
        run_id = accepted.json()["run_id"]

        def has_delta_while_running() -> bool:
            events = _events(container, run_id)
            room = RunStatusProbe(container, run_id)
            return bool(_deltas(events)) and room.status == "running"

        assert _wait_until(has_delta_while_running, timeout=8.0), "nessun delta osservato durante il run"
        cancelled = operator.post(
            f"/api/v1/runs/{run_id}/cancel", json={"reason": "stop test"}, headers=headers
        )
        assert cancelled.status_code == 202 and cancelled.json()["status"] == "cancelled"
        assert _wait_until(
            lambda: any(step.finished_at is not None for step in _steps_db(container, run_id)), timeout=8.0
        )
        run = operator.get(f"/api/v1/runs/{run_id}", headers=headers).json()
        assert run["status"] == "cancelled"
        messages = operator.get(f"/api/v1/conversations/{conv['id']}/messages", headers=headers).json()[
            "items"
        ]
        assistant = messages[1]
        assert assistant["status"] == "cancelled"
        partial = assistant["content"][0]["text"]
        assert partial and full_text.startswith(partial) and len(partial) < len(full_text)
        events = _events(container, run_id)
        deltas = _deltas(events)
        assert deltas and "".join(deltas) == partial
        assert "run.completed" not in [event.type for event in events]
        assert _usage_events(container, run_id) == []
        steps = _steps_db(container, run_id)
        assert len(steps) == 1
        assert steps[0].status == "failed"
        assert (steps[0].output or {}).get("interrupted") is True
        assert (steps[0].output or {}).get("reason") == "cancelled"
        with container.db.session() as session:
            audits = list(
                session.scalars(select(AuditEvent).where(AuditEvent.action == "run.stream_interrupted"))
            )
        assert audits and audits[-1].details["reason"] == "cancelled"
        assert audits[-1].details["text_chars"] == len(partial)
        assert run["counters"]["iterations"] == 1


class RunStatusProbe:
    def __init__(self, container: AppContainer, run_id: str) -> None:
        self.container = container
        self.run_id = run_id
        with container.db.session() as session:
            row = session.get(Run, run_id)
            self.status = row.status if row is not None else ""


def test_pause_during_stream_then_resume_completes_with_single_usage(tmp_path: Path) -> None:
    full_text = "Risposta completa in più pezzi per il test di pausa e ripresa."
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, _ws):
        provider = _create_provider(
            admin,
            headers,
            name="Fake slow pause",
            kind="fake",
            default_model="fake-chat",
            adapter_options={"final_text": full_text, "stream_delay_seconds": 0.12},
        )
        _create_credential(admin, headers, provider["id"], label="A", secret="sk-fake-slow-pause")
        conv = _conv(operator, headers, title="Pause stream")
        accepted = _turn(operator, headers, conv["id"], content="Ciao", mode="chat", idem="pause-stream-1")
        run_id = accepted.json()["run_id"]

        def has_delta_while_running() -> bool:
            events = _events(container, run_id)
            return bool(_deltas(events)) and RunStatusProbe(container, run_id).status == "running"

        assert _wait_until(has_delta_while_running, timeout=8.0), "nessun delta osservato durante il run"
        paused = operator.post(f"/api/v1/runs/{run_id}/pause", headers=headers)
        assert paused.status_code == 202 and paused.json()["status"] == "paused"
        assert _wait_until(
            lambda: any(step.finished_at is not None for step in _steps_db(container, run_id)), timeout=8.0
        )
        run = operator.get(f"/api/v1/runs/{run_id}", headers=headers).json()
        assert run["status"] == "paused" and run["pause_reason"] == "user"
        messages = operator.get(f"/api/v1/conversations/{conv['id']}/messages", headers=headers).json()[
            "items"
        ]
        assistant = messages[1]
        assert assistant["status"] == "pending"  # il placeholder resta pending durante la pausa
        partial = assistant["content"][0]["text"]
        assert partial and full_text.startswith(partial) and len(partial) < len(full_text)
        first_deltas = _deltas(_events(container, run_id))
        assert "".join(first_deltas) == partial
        assert _usage_events(container, run_id) == []
        # Ripresa: nuova chiamata stream, poi il messaggio finale contiene il testo completo
        resumed = operator.post(f"/api/v1/runs/{run_id}/resume", headers=headers)
        assert resumed.status_code == 202 and resumed.json()["status"] == "queued"
        done = _wait(operator, headers, run_id)
        assert done["status"] == "completed", done
        assert done["result"] == {"text": full_text}
        messages = operator.get(f"/api/v1/conversations/{conv['id']}/messages", headers=headers).json()[
            "items"
        ]
        assistant = messages[1]
        assert assistant["status"] == "complete"
        assert assistant["content"] == [{"type": "text", "text": full_text}]
        events = _events(container, run_id)
        all_deltas = "".join(_deltas(events))
        assert all_deltas.startswith("".join(first_deltas))
        assert all_deltas.endswith(full_text)
        usage_rows = _usage_events(container, run_id)
        assert len(usage_rows) == 1  # solo la chiamata completata
        assert usage_rows[0].tokens_in == done["usage"]["tokens_in"]
        assert len(_of_type(events, "usage.updated")) == 1
        steps = _steps_db(container, run_id)
        assert [step.status for step in steps] == ["failed", "completed"]
        assert [step.kind for step in steps] == ["llm", "llm"]
        assert (steps[0].output or {}).get("interrupted") is True
        assert done["counters"]["iterations"] == 2  # chiamata interrotta + chiamata completata
        with container.db.session() as session:
            audits = list(
                session.scalars(select(AuditEvent).where(AuditEvent.action == "run.stream_interrupted"))
            )
        assert len(audits) == 1
        assert audits[0].details["reason"] == "paused"


# ===================================================================== limiti e non regressioni
def test_streaming_limits_auto_prompt_standalone_and_subagent(tmp_path: Path) -> None:
    # Auto Prompting da conversazione: NON streamato (resta complete + un unico delta finale)
    with _env(tmp_path / "auto", **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name="Fake auto no stream",
            plan_json=PLAN_1,
            verify_json=VERIFY_OK,
            tool_plan=[{"tool": "fs.write", "arguments": {"path": "esito.txt", "content": "fatto\n"}}],
            final_text="Fatto.",
            secret="sk-fake-auto-nostream",
        )
        conv = _conv(operator, headers, project_id=project["id"], title="Auto no stream")
        accepted = _turn(
            operator,
            headers,
            conv["id"],
            content="Elenca i file",
            mode="agent",
            auto_prompt=True,
            max_loop_rounds=1,
            idem="auto-no-stream-1",
        )
        assert accepted.status_code == 202, accepted.text
        body = accepted.json()
        run = _wait(operator, headers, body["run_id"])
        assert run["status"] == "completed", run
        assert run["verification"]["status"] == "verified"
        events = _events(container, body["run_id"])
        deltas = _deltas(events)
        assert len(deltas) == 1  # Auto Prompting non è coperto dallo streaming: delta finale unico
        assert deltas[0] == run["result"]["text"]
        assert all(step.input.get("stream") is not True for step in _steps_db(container, body["run_id"]))
    # Run standalone /runs: nessuno streaming, nessun message.delta inventato
    with _env(tmp_path / "standalone", **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name="Fake standalone",
            tool_plan=[{"tool": "fs.read", "arguments": {"path": "README.md"}}],
            final_text="Fatto standalone.",
            secret="sk-fake-standalone",
        )
        run_id = _start_run(operator, headers, project["id"], task="Leggi il README", autonomy="autonomous")
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        events = _events(container, run_id)
        assert _of_type(events, "message.delta") == []
        assert all(step.input.get("stream") is not True for step in _steps_db(container, run_id))
    # Conversazione agent (non auto) con subagente: il parent streama, il figlio no
    with _env(tmp_path / "sub", **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name="Fake parent stream sub",
            tool_plan=[
                {"tool": "subagent", "arguments": {"task": "Leggi notes", "profile": "researcher"}},
                {"tool": "fs.read", "arguments": {"path": "README.md"}},
            ],
            final_text="Padre streammato.",
            subagent_tool_plan=[{"tool": "fs.read", "arguments": {"path": "notes.txt"}}],
            subagent_final_text="Figlio non streammato.",
            secret="sk-fake-parent-sub-stream",
        )
        conv = _conv(operator, headers, project_id=project["id"], title="Sub stream")
        accepted = _turn(
            operator, headers, conv["id"], content="Leggi notes", mode="agent", idem="sub-stream-1"
        )
        assert accepted.status_code == 202, accepted.text
        run = _wait(operator, headers, accepted.json()["run_id"])
        assert run["status"] == "completed", run
        assert run["result"] == {"text": "Padre streammato."}
        parent_events = _events(container, accepted.json()["run_id"])
        assert "".join(_deltas(parent_events)) == "Padre streammato."
        assert (
            _of_type(parent_events, "message.delta")[0]["message_id"]
            == accepted.json()["assistant_message_id"]
        )
        started = _of_type(parent_events, "subagent.started")
        child_id = started[0]["child_run_id"]
        child_events = _events(container, child_id)
        assert _of_type(child_events, "message.delta") == []
        assert all(step.input.get("stream") is not True for step in _steps_db(container, child_id))
        assert run["counters"]["subagent_calls"] == 1
        # Controllo extra: nessuna approvazione coinvolta da questo run
        with container.db.session() as session:
            assert (
                list(session.scalars(select(Approval).where(Approval.run_id == accepted.json()["run_id"])))
                == []
            )
        _ = Message
