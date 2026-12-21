"""Auto review (modalità `auto-review`): revisore LLM prima delle tool call R1–R3.

Fail-closed su output invalido/errore provider/budget; deny → Approval con
`source="auto_review"` e motivo per l'utente; approve → esegue; motivo mai nel
tool result del modello principale; usage/costo del revisore contati nel run e
nel budget ma non in `iteration`; R0/R4/R5/R6 e subagenti esclusi dal revisore.
Provider fake deterministico, zero rete.
"""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from myagentd.core.container import AppContainer
from myagentd.core.redaction import REDACTED
from myagentd.db.models import Approval, AuditEvent, EventRecord, Run, RunStep, UsageEvent
from myagentd.providers.adapters import FakeAdapter
from myagentd.providers.types import ErrorClass, ProviderError
from myagentd.runtime.autoreview import ReviewOutputError, parse_review_output
from myagentd.tools.registry import RiskClass, ToolResult, ToolSpec
from sqlalchemy import select

from conftest import idem_headers
from test_harness import _env, _make_project, _wait, _wait_approval
from test_plan_review import _provider

TIMING = {"event_poll_seconds": 0.03, "event_stream_max_seconds": 0.6, "event_heartbeat_seconds": 1.0}


def _events(container: AppContainer, run_id: str) -> list[EventRecord]:
    with container.db.session() as session:
        return list(
            session.scalars(
                select(EventRecord).where(EventRecord.run_id == run_id).order_by(EventRecord.seq.asc())
            )
        )


def _of_type(events: list[EventRecord], event_type: str) -> list[dict[str, Any]]:
    return [event.data for event in events if event.type == event_type]


def _audits(container: AppContainer, action: str | None = None) -> list[AuditEvent]:
    with container.db.session() as session:
        rows = list(session.scalars(select(AuditEvent).order_by(AuditEvent.seq.asc())))
    if action is not None:
        return [row for row in rows if row.action == action]
    return rows


def _steps(container: AppContainer, run_id: str) -> list[RunStep]:
    with container.db.session() as session:
        return list(
            session.scalars(select(RunStep).where(RunStep.run_id == run_id).order_by(RunStep.index.asc()))
        )


def _run_row(container: AppContainer, run_id: str) -> Run:
    with container.db.session() as session:
        row = session.get(Run, run_id)
        assert row is not None
        return row


def _approvals(container: AppContainer, run_id: str) -> list[Approval]:
    with container.db.session() as session:
        return list(session.scalars(select(Approval).where(Approval.run_id == run_id)))


def _usage_events(container: AppContainer, run_id: str) -> list[UsageEvent]:
    with container.db.session() as session:
        return list(session.scalars(select(UsageEvent).where(UsageEvent.run_id == run_id)))


def _wait_until(predicate: Any, *, timeout: float = 8.0, interval: float = 0.02) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return False


def _start_review(
    operator: TestClient,
    headers: dict[str, str],
    project_id: str,
    *,
    task: str = "Crea creato.txt con il contenuto richiesto.",
    budget: dict[str, Any] | None = None,
) -> str:
    payload: dict[str, Any] = {
        "kind": "agent",
        "project_id": project_id,
        "input": {"task": task},
        "permission_mode": "auto-review",
    }
    if budget is not None:
        payload["budget"] = budget
    response = operator.post("/api/v1/runs", json=payload, headers=idem_headers(headers))
    assert response.status_code == 202, response.text
    return str(response.json()["id"])


def _approve(operator: TestClient, headers: dict[str, str], approval: dict[str, Any]) -> None:
    response = operator.post(
        f"/api/v1/approvals/{approval['id']}/decision",
        json={"decision": "approve", "expected_hash": approval["hash"]},
        headers=idem_headers(headers),
    )
    assert response.status_code == 200, response.text


def _reject(operator: TestClient, headers: dict[str, str], approval: dict[str, Any]) -> None:
    response = operator.post(
        f"/api/v1/approvals/{approval['id']}/decision",
        json={"decision": "deny", "expected_hash": approval["hash"]},
        headers=idem_headers(headers),
    )
    assert response.status_code == 200, response.text


WRITE_PLAN = [{"tool": "fs.write", "arguments": {"path": "creato.txt", "content": "ciao\n"}}]


# ===================================================================== parser severo
def test_parse_review_output_strict() -> None:
    assert parse_review_output('{"risk":"low","decision":"allow"}').allowed
    assert parse_review_output('  {"risk":"medium","decision":"allow"} \n').risk == "medium"
    deny = parse_review_output('{"risk":"medium","decision":"deny","reason":"serve autorizzazione"}')
    assert not deny.allowed and deny.reason == "serve autorizzazione"
    high = parse_review_output('{"risk":"high","decision":"deny"}')
    assert high.risk == "high" and high.reason is None
    long_reason = "x" * 500
    assert (
        parse_review_output(json.dumps({"risk": "high", "decision": "deny", "reason": long_reason})).reason
        == long_reason
    )

    invalid: list[Any] = [
        "",
        "   ",
        "non json",
        'ecco: {"risk":"low","decision":"allow"}',
        '{"risk":"low","decision":"allow"} trailing',
        "[]",
        "null",
        '{"risk":"low","decision":"deny"}',
        '{"risk":"high","decision":"allow"}',
        '{"risk":"low","decision":"allow","reason":"perche"}',
        '{"risk":"medium","decision":"allow","reason":"x"}',
        '{"risk":"low","decision":"allow","extra":true}',
        '{"risk":"low","decision":"allow","risk":"low"}',
        '{"risk":"medium","decision":"deny","reason":"' + "r" * 501 + '"}',
        '{"risk":"medium","decision":"deny","reason":123}',
        '{"risk":"medium"}',
        '{"risk":"boh","decision":"deny"}',
        '{"risk":"medium","decision":"maybe"}',
        None,
        {"risk": "low", "decision": "allow"},
        123,
    ]
    for payload in invalid:
        with pytest.raises(ReviewOutputError):
            parse_review_output(payload)


# ===================================================================== allow
@pytest.mark.parametrize(
    "review_json",
    [{"risk": "low", "decision": "allow"}, {"risk": "medium", "decision": "allow"}],
    ids=["low", "medium"],
)
def test_auto_review_allow_executes_without_approval(tmp_path: Path, review_json: dict[str, Any]) -> None:
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name=f"Fake allow {review_json['risk']}",
            secret=f"sk-fake-review-allow-{review_json['risk']}",
            tool_plan=WRITE_PLAN,
            review_json=review_json,
            final_text="Fatto.",
        )
        run_id = _start_review(operator, headers, project["id"])
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        assert run["permission_mode"] == "auto-review"
        assert (ws / "creato.txt").read_text(encoding="utf-8") == "ciao\n"
        assert _approvals(container, run_id) == []
        assert run["counters"]["auto_reviews"] == 1
        assert run["counters"]["tool_calls"] == 1
        # La review non incrementa iteration/llm_calls: solo le 2 chiamate del modello principale.
        assert run["counters"]["iterations"] == 2
        assert run["counters"]["llm_calls"] == 2
        steps = _steps(container, run_id)
        assert [step.kind for step in steps] == ["llm", "review", "tool", "llm"]
        review_step = steps[1]
        assert review_step.status == "completed"
        assert review_step.output and "allow" in str(review_step.output.get("text"))
        assert review_step.output.get("purpose") is None  # checkpoint=None nel review

        events = _events(container, run_id)
        decided = _of_type(events, "auto_review.decided")
        assert len(decided) == 1
        item = decided[0]
        assert item["tool"] == "fs.write"
        assert item["risk"] == review_json["risk"]
        assert item["decision"] == "allow"
        assert item["outcome"] == "allowed"
        assert item["reviewer_model"] == "fake-chat"
        assert item["provider_id"]
        assert item["tool_call_id"]
        assert item["args_hash"].startswith("sha256:")
        assert item["reason"] is None
        assert _of_type(events, "auto_review.failed") == []
        audits = _audits(container, "auto_review.decided")
        assert len(audits) == 1
        assert audits[0].target_id == run_id
        assert audits[0].details["outcome"] == "allowed"
        assert _audits(container, "auto_review.failed") == []

        # Prompt di sistema: modalità di permesso + frase sulla revisione automatica.
        checkpoint = _run_row(container, run_id).checkpoint or {}
        system = checkpoint["messages"][0]["content"]
        assert "Modalità di permesso: Revisione automatica (auto-review)" in system
        assert "Autonomia: assisted" in system
        assert "Revisione automatica:" in system


# ===================================================================== deny → ask umano
def test_auto_review_deny_creates_approval_and_user_approve_executes(tmp_path: Path) -> None:
    reason = "motivo-riservato-revisore-0123456789"
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name="Fake review deny",
            secret="sk-fake-review-deny",
            tool_plan=WRITE_PLAN,
            review_json={"risk": "high", "decision": "deny", "reason": reason},
            final_text="Fatto.",
        )
        run_id = _start_review(operator, headers, project["id"])
        approval = _wait_approval(operator, headers, run_id)
        view = operator.get(f"/api/v1/runs/{run_id}", headers=headers).json()
        assert view["status"] == "waiting_approval"
        assert view["counters"]["auto_reviews"] == 1
        assert view["counters"]["tool_calls"] == 0
        assert not (ws / "creato.txt").exists()
        assert approval["source"] == "auto_review"
        assert approval["review"] == {"risk": "high", "decision": "deny", "reason": reason}
        assert reason in approval["effect"]
        assert "revisione automatica" in approval["effect"]
        assert reason in approval["action"]

        events = _events(container, run_id)
        decided = _of_type(events, "auto_review.decided")
        assert len(decided) == 1
        assert decided[0]["decision"] == "deny"
        assert decided[0]["outcome"] == "approval_requested"
        assert decided[0]["risk"] == "high"
        assert decided[0]["reason"] == reason
        requested = _of_type(events, "approval.requested")
        assert len(requested) == 1
        assert requested[0]["source"] == "auto_review"
        assert requested[0]["review"] == {"risk": "high", "decision": "deny", "reason": reason}
        req_audits = _audits(container, "approval.requested")
        assert len(req_audits) == 1
        assert req_audits[0].details["source"] == "auto_review"
        assert req_audits[0].details["review"]["reason"] == reason

        _approve(operator, headers, approval)
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        assert (ws / "creato.txt").read_text(encoding="utf-8") == "ciao\n"
        assert run["counters"]["auto_reviews"] == 1  # nessuna seconda review dopo l'approvazione
        assert run["counters"]["tool_calls"] == 1
        tool_steps = [step for step in _steps(container, run_id) if step.kind == "tool"]
        assert len(tool_steps) == 1
        # Il motivo del revisore non entra mai nei messaggi `role=tool` del modello.
        checkpoint = _run_row(container, run_id).checkpoint or {}
        tool_messages = [
            message.get("content", "")
            for message in checkpoint.get("messages", [])
            if message.get("role") == "tool"
        ]
        assert tool_messages
        assert all(reason not in content for content in tool_messages)
        tool_results = _of_type(_events(container, run_id), "tool.result")
        assert tool_results and all(reason not in json.dumps(item) for item in tool_results)


def test_auto_review_deny_user_rejects_pauses_without_execution(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name="Fake review reject",
            secret="sk-fake-review-reject",
            tool_plan=WRITE_PLAN,
            review_json={"risk": "medium", "decision": "deny", "reason": "azione non autorizzata"},
            final_text="Fatto.",
        )
        run_id = _start_review(operator, headers, project["id"])
        approval = _wait_approval(operator, headers, run_id)
        _reject(operator, headers, approval)
        paused = operator.get(f"/api/v1/runs/{run_id}", headers=headers).json()
        assert paused["status"] == "paused"
        assert paused["pause_reason"] == "approval_rejected"
        assert not (ws / "creato.txt").exists()
        assert not any(step.kind == "tool" for step in _steps(container, run_id))

        # Ripresa: il modello riceve approval_denied e conclude senza eseguire il tool.
        resumed = operator.post(f"/api/v1/runs/{run_id}/resume", headers=headers)
        assert resumed.status_code == 202 and resumed.json()["status"] == "queued"
        done = _wait(operator, headers, run_id)
        assert done["status"] == "completed", done
        assert not (ws / "creato.txt").exists()
        assert done["counters"]["tool_calls"] == 0
        checkpoint = _run_row(container, run_id).checkpoint or {}
        tool_messages = [
            message.get("content", "")
            for message in checkpoint.get("messages", [])
            if message.get("role") == "tool"
        ]
        assert any("approval_denied" in content for content in tool_messages)
        approvals = _approvals(container, run_id)
        assert len(approvals) == 1 and approvals[0].status == "denied"
        assert approvals[0].source == "auto_review"


# ===================================================================== output invalido
@pytest.mark.parametrize(
    ("review_json", "label"),
    [
        ("questa non è una risposta valida", "malformed"),
        ({"risk": "high", "decision": "allow"}, "high-allow"),
        ({"risk": "low", "decision": "allow", "extra": "x"}, "extra-key"),
        ({"risk": "low", "decision": "deny", "reason": "x"}, "low-deny"),
        ('{"risk":"medium","decision":"deny","reason":"' + "r" * 501 + '"}', "reason-long"),
    ],
)
def test_auto_review_invalid_output_fails_closed(tmp_path: Path, review_json: Any, label: str) -> None:
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name=f"Fake review invalid {label}",
            secret=f"sk-fake-review-invalid-{label}",
            tool_plan=WRITE_PLAN,
            review_json=review_json,
            final_text="Fatto.",
        )
        run_id = _start_review(operator, headers, project["id"])
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", (label, run)
        assert not (ws / "creato.txt").exists(), label
        assert _approvals(container, run_id) == [], label
        assert run["counters"]["auto_reviews"] == 1, label
        assert run["counters"]["tool_calls"] == 0, label
        events = _events(container, run_id)
        failed = _of_type(events, "auto_review.failed")
        assert len(failed) == 1, label
        assert failed[0]["error_code"] == "invalid_output"
        assert failed[0]["tool"] == "fs.write"
        assert _of_type(events, "auto_review.decided") == [], label
        assert _of_type(events, "approval.requested") == [], label
        failed_audits = _audits(container, "auto_review.failed")
        assert len(failed_audits) == 1 and failed_audits[0].details["error_code"] == "invalid_output"
        checkpoint = _run_row(container, run_id).checkpoint or {}
        tool_messages = [
            message.get("content", "")
            for message in checkpoint.get("messages", [])
            if message.get("role") == "tool"
        ]
        assert len(tool_messages) == 1
        assert "auto_review_failed" in tool_messages[0]
        assert not any(step.kind == "tool" for step in _steps(container, run_id))
        # La risposta grezza del revisore non è persistita nello step.
        review_steps = [step for step in _steps(container, run_id) if step.kind == "review"]
        assert len(review_steps) == 1
        assert (review_steps[0].output or {}).get("text") is None


# ===================================================================== errore provider revisore
def test_auto_review_provider_error_fails_closed(tmp_path: Path, monkeypatch: Any) -> None:
    original = FakeAdapter.complete

    def failing_review(self: FakeAdapter, call: Any, request: Any) -> Any:
        if request.options.get("purpose") == "auto-review":
            raise ProviderError(ErrorClass.INVALID_REQUEST, "errore revisore simulato")
        return original(self, call, request)

    monkeypatch.setattr(FakeAdapter, "complete", failing_review)
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name="Fake review provider error",
            secret="sk-fake-review-provider-error",
            tool_plan=WRITE_PLAN,
            final_text="Fatto.",
        )
        run_id = _start_review(operator, headers, project["id"])
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        assert not (ws / "creato.txt").exists()
        assert _approvals(container, run_id) == []
        assert run["counters"]["auto_reviews"] == 1
        assert run["counters"]["tool_calls"] == 0
        events = _events(container, run_id)
        failed = _of_type(events, "auto_review.failed")
        assert len(failed) == 1
        assert failed[0]["error_code"] == "provider_error"
        assert _of_type(events, "auto_review.decided") == []
        assert _of_type(events, "approval.requested") == []
        checkpoint = _run_row(container, run_id).checkpoint or {}
        tool_messages = [
            message.get("content", "")
            for message in checkpoint.get("messages", [])
            if message.get("role") == "tool"
        ]
        assert len(tool_messages) == 1 and "auto_review_failed" in tool_messages[0]
        assert not any(step.kind == "tool" for step in _steps(container, run_id))


# ===================================================================== R0 esente
def test_auto_review_skips_r0_calls(tmp_path: Path, monkeypatch: Any) -> None:
    original = FakeAdapter.complete
    review_calls: list[Any] = []

    def counting(self: FakeAdapter, call: Any, request: Any) -> Any:
        if request.options.get("purpose") == "auto-review":
            review_calls.append(call)
        return original(self, call, request)

    monkeypatch.setattr(FakeAdapter, "complete", counting)
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name="Fake review r0",
            secret="sk-fake-review-r0",
            tool_plan=[
                {"tool": "fs.read", "arguments": {"path": "README.md"}},
                {"tool": "fs.list", "arguments": {"path": "."}},
            ],
            review_json="non deve essere chiamato",
            final_text="Fatto.",
        )
        run_id = _start_review(operator, headers, project["id"])
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        assert review_calls == []
        assert run["counters"]["auto_reviews"] == 0
        assert run["counters"]["tool_calls"] == 2
        assert run["counters"]["iterations"] == 3
        assert not any(step.kind == "review" for step in _steps(container, run_id))
        events = _events(container, run_id)
        assert _of_type(events, "auto_review.decided") == []
        assert _of_type(events, "auto_review.failed") == []
        assert _of_type(events, "approval.requested") == []


# ===================================================================== R4/R5 umani, R6 negato
@pytest.mark.parametrize(
    ("risk", "tool_name", "expect_approval"),
    [
        (RiskClass.R4_SENSITIVE, "r4.operazione", True),
        (RiskClass.R5_DESTRUCTIVE, "r5.operazione", True),
        (RiskClass.R6_SYSTEM, "r6.operazione", False),
    ],
)
def test_auto_review_r4_r5_ask_human_and_r6_denies(
    tmp_path: Path, risk: RiskClass, tool_name: str, expect_approval: bool
) -> None:
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)

        def handler(args: Any, ctx: Any) -> ToolResult:
            return ToolResult(ok=True, output="eseguito")

        container.runtime.engine.tools.register(
            ToolSpec(
                name=tool_name,
                description="tool di test con rischio alto",
                parameters={"type": "object", "properties": {}},
                risk_class=risk,
            ),
            handler,
        )
        _provider(
            admin,
            headers,
            name=f"Fake review {tool_name}",
            secret=f"sk-fake-review-{tool_name}",
            tool_plan=[{"tool": tool_name, "arguments": {}}],
            review_json="il revisore non deve essere chiamato per R4-R6",
            final_text="Fatto.",
        )
        run_id = _start_review(operator, headers, project["id"])
        if expect_approval:
            approval = _wait_approval(operator, headers, run_id)
            assert approval["source"] == "policy"
            assert approval["review"] is None
            assert approval["risk_class"] == risk.value
            view = operator.get(f"/api/v1/runs/{run_id}", headers=headers).json()
            assert view["status"] == "waiting_approval"
            assert view["counters"]["auto_reviews"] == 0
            _approve(operator, headers, approval)
            run = _wait(operator, headers, run_id)
            assert run["status"] == "completed", run
            assert run["counters"]["tool_calls"] == 1
            assert run["counters"]["auto_reviews"] == 0
        else:
            run = _wait(operator, headers, run_id)
            assert run["status"] == "completed", run
            assert _approvals(container, run_id) == []
            assert run["counters"]["tool_calls"] == 0
            assert run["counters"]["auto_reviews"] == 0
            messages = (_run_row(container, run_id).checkpoint or {}).get("messages", [])
            tool_messages = [m["content"] for m in messages if m.get("role") == "tool"]
            assert any("policy_denied" in content for content in tool_messages)
        events = _events(container, run_id)
        assert _of_type(events, "auto_review.decided") == []
        assert _of_type(events, "auto_review.failed") == []
        assert not any(step.kind == "review" for step in _steps(container, run_id))


# ===================================================================== budget e usage
def test_auto_review_usage_counts_in_run_and_budget_exhausted(tmp_path: Path) -> None:
    task = "Crea creato.txt con il contenuto richiesto."
    with _env(tmp_path / "run_a", **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name="Fake review usage",
            secret="sk-fake-review-usage",
            tool_plan=WRITE_PLAN,
            review_json={"risk": "low", "decision": "allow"},
            final_text="Fatto.",
        )
        run_id = _start_review(operator, headers, project["id"], task=task)
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        steps = _steps(container, run_id)
        review_step = next(step for step in steps if step.kind == "review")
        llm_step = next(step for step in steps if step.kind == "llm")
        usage_events = _usage_events(container, run_id)
        by_step = {event.step_id: event for event in usage_events}
        review_usage = by_step[review_step.id]
        llm_usage = by_step[llm_step.id]
        main_tokens = llm_usage.tokens_in + llm_usage.tokens_out
        review_tokens = review_usage.tokens_in + review_usage.tokens_out
        assert review_tokens > 0
        assert review_usage.cost_usd is not None and review_usage.cost_usd > 0
        # Usage del revisore contato in run.usage (main + review) e non in iteration.
        total_tokens = sum(event.tokens_in + event.tokens_out for event in usage_events)
        assert run["usage"]["tokens_in"] + run["usage"]["tokens_out"] == total_tokens
        assert total_tokens >= main_tokens + review_tokens
        assert run["counters"]["iterations"] == 2
        assert run["counters"]["llm_calls"] == 2
        assert run["counters"]["auto_reviews"] == 1

    # Secondo run identico: max_tokens supera il costo della chiamata principale
    # ma non quello della review → budget_exhausted senza eseguire il tool.
    with _env(tmp_path / "run_b", **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name="Fake review budget",
            secret="sk-fake-review-budget",
            tool_plan=WRITE_PLAN,
            review_json={"risk": "low", "decision": "allow"},
            final_text="Fatto.",
        )
        run_id = _start_review(
            operator,
            headers,
            project["id"],
            task=task,
            budget={"max_tokens": main_tokens + 1},
        )
        run = _wait(operator, headers, run_id)
        assert run["status"] == "budget_exhausted", run
        assert run["error"]["code"] == "budget_exhausted"
        assert not (ws / "creato.txt").exists()
        assert _approvals(container, run_id) == []
        assert run["counters"]["tool_calls"] == 0
        assert run["counters"]["auto_reviews"] == 1
        assert run["usage"]["tokens_in"] + run["usage"]["tokens_out"] >= main_tokens + 1
        steps = _steps(container, run_id)
        review_step = next(step for step in steps if step.kind == "review")
        assert review_step.status == "completed"
        assert (review_step.output or {}).get("text") is None  # risposta grezza non persistita
        assert not any(step.kind == "tool" for step in steps)
        events = _events(container, run_id)
        assert _of_type(events, "auto_review.decided") == []
        assert _of_type(events, "approval.requested") == []


# ===================================================================== cancel/pausa durante review
def test_cancel_during_review_does_not_execute(tmp_path: Path, monkeypatch: Any) -> None:
    entered = threading.Event()
    release = threading.Event()
    original = FakeAdapter.complete

    def blocking_review(self: FakeAdapter, call: Any, request: Any) -> Any:
        if request.options.get("purpose") == "auto-review":
            entered.set()
            assert release.wait(timeout=10.0), "release non segnalato"
        return original(self, call, request)

    monkeypatch.setattr(FakeAdapter, "complete", blocking_review)
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name="Fake review cancel",
            secret="sk-fake-review-cancel",
            tool_plan=WRITE_PLAN,
            review_json={"risk": "low", "decision": "allow"},
            final_text="Fatto.",
        )
        run_id = _start_review(operator, headers, project["id"])
        assert entered.wait(timeout=10.0), "review non iniziata"
        cancelled = operator.post(
            f"/api/v1/runs/{run_id}/cancel", json={"reason": "stop durante review"}, headers=headers
        )
        assert cancelled.status_code == 202 and cancelled.json()["status"] == "cancelled"
        release.set()
        assert _wait_until(
            lambda: any(
                step.kind == "review" and step.finished_at is not None for step in _steps(container, run_id)
            )
        ), "step review non concluso"
        time.sleep(0.25)
        run = operator.get(f"/api/v1/runs/{run_id}", headers=headers).json()
        assert run["status"] == "cancelled"
        assert not (ws / "creato.txt").exists()
        assert _approvals(container, run_id) == []
        steps = _steps(container, run_id)
        assert not any(step.kind == "tool" for step in steps)
        review_step = next(step for step in steps if step.kind == "review")
        assert (review_step.output or {}).get("text") is None
        events = _events(container, run_id)
        assert _of_type(events, "auto_review.decided") == []
        assert _of_type(events, "approval.requested") == []
        assert "run.completed" not in [event.type for event in events]


def test_pause_during_review_waits_for_resume(tmp_path: Path, monkeypatch: Any) -> None:
    entered = threading.Event()
    release = threading.Event()
    original = FakeAdapter.complete
    calls = {"review": 0}
    lock = threading.Lock()

    def blocking_first_review(self: FakeAdapter, call: Any, request: Any) -> Any:
        if request.options.get("purpose") == "auto-review":
            with lock:
                calls["review"] += 1
                first = calls["review"] == 1
            if first:
                entered.set()
                assert release.wait(timeout=10.0), "release non segnalato"
        return original(self, call, request)

    monkeypatch.setattr(FakeAdapter, "complete", blocking_first_review)
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name="Fake review pause",
            secret="sk-fake-review-pause",
            tool_plan=WRITE_PLAN,
            review_json={"risk": "low", "decision": "allow"},
            final_text="Fatto.",
        )
        run_id = _start_review(operator, headers, project["id"])
        assert entered.wait(timeout=10.0), "review non iniziata"
        paused = operator.post(f"/api/v1/runs/{run_id}/pause", headers=headers)
        assert paused.status_code == 202 and paused.json()["status"] == "paused"
        release.set()
        assert _wait_until(
            lambda: any(
                step.kind == "review" and step.finished_at is not None for step in _steps(container, run_id)
            )
        ), "step review non concluso"
        time.sleep(0.25)
        run = operator.get(f"/api/v1/runs/{run_id}", headers=headers).json()
        assert run["status"] == "paused" and run["pause_reason"] == "user"
        assert not (ws / "creato.txt").exists()
        assert _approvals(container, run_id) == []
        assert not any(step.kind == "tool" for step in _steps(container, run_id))

        # Ripresa: nuova review (indice 2) → allow → esecuzione una sola volta.
        resumed = operator.post(f"/api/v1/runs/{run_id}/resume", headers=headers)
        assert resumed.status_code == 202 and resumed.json()["status"] == "queued"
        done = _wait(operator, headers, run_id)
        assert done["status"] == "completed", done
        assert (ws / "creato.txt").read_text(encoding="utf-8") == "ciao\n"
        assert done["counters"]["auto_reviews"] == 2
        assert done["counters"]["tool_calls"] == 1
        tool_steps = [step for step in _steps(container, run_id) if step.kind == "tool"]
        assert len(tool_steps) == 1
        decided = _of_type(_events(container, run_id), "auto_review.decided")
        assert len(decided) == 1 and decided[0]["outcome"] == "allowed"


# ===================================================================== input minimale e redazione
def test_reviewer_input_excludes_outputs_and_redacts_arguments(tmp_path: Path, monkeypatch: Any) -> None:
    captured: list[list[tuple[str, str]]] = []
    original = FakeAdapter.complete

    def capturing(self: FakeAdapter, call: Any, request: Any) -> Any:
        if request.options.get("purpose") == "auto-review":
            captured.append([(message.role, message.content) for message in request.messages])
        return original(self, call, request)

    monkeypatch.setattr(FakeAdapter, "complete", capturing)
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, ws):
        (ws / "AGENTS.md").write_text(
            "Regola di progetto: non toccare i segreti e non uscire dalla root.\n", encoding="utf-8"
        )
        (ws / "README.md").write_text("CONTENUTO-README-UNICO-DA-NON-INVIARE\n", encoding="utf-8")
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name="Fake review input",
            secret="sk-fake-review-input",
            tool_plan=[
                {"tool": "fs.read", "arguments": {"path": "README.md"}},
                {
                    "tool": "fs.write",
                    "arguments": {"path": "creato.txt", "content": "chiave sk-live-SEGRETO1234567890\n"},
                },
            ],
            review_json={"risk": "low", "decision": "allow"},
            final_text="Fatto.",
        )
        run_id = _start_review(operator, headers, project["id"], task="Leggi README e crea creato.txt.")
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        assert len(captured) == 1  # solo fs.write (R1) passa dal revisore
        messages = captured[0]
        assert [role for role, _ in messages] == ["system", "user"]
        system, user = messages[0][1], messages[1][1]
        assert "JSON" in system and "high" in system
        assert "Leggi README e crea creato.txt." in user
        assert "Regola di progetto: non toccare i segreti" in user
        assert "fs.write" in user and "creato.txt" in user
        assert "fs.read" in user  # cronologia compatta: nome + anteprima
        # Esclusi: output del tool (contenuto README) e segreto negli argomenti redatto.
        assert "CONTENUTO-README-UNICO-DA-NON-INVIARE" not in user
        assert "sk-live-SEGRETO1234567890" not in user
        assert REDACTED in user
        # Il segreto non finisce nemmeno in eventi/audit/step.
        for event in _events(container, run_id):
            assert "sk-live-SEGRETO1234567890" not in json.dumps(event.data, default=str)
        for row in _audits(container):
            assert "sk-live-SEGRETO1234567890" not in json.dumps(row.details, default=str)
