"""Sicurezza runtime: redazione di tool result/messaggi/approvazioni/audit e
cancel/pausa durante una chiamata LLM non streamata (F-05, F-06, F-07).

Usa il provider `fake` deterministico e il worker reale (thread) via TestClient,
come gli altri test di harness. Nessun segreto reale, nessuna rete.
"""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any

from myagentd.core.container import AppContainer
from myagentd.core.redaction import REDACTED
from myagentd.db.models import AuditEvent, EventRecord, Run, RunStep
from myagentd.providers.adapters import FakeAdapter
from sqlalchemy import select

from conftest import idem_headers
from test_auto_prompt import PLAN_1
from test_chat import _conv, _turn
from test_harness import _env, _make_project, _start_run, _wait, _wait_approval
from test_plan_review import _provider

# Segreti registrati nel Redactor dal vault (provider credential), scelti senza
# prefisso `sk-` per verificare la redazione dei segreti *registrati* e non solo
# dei pattern.
TOOL_SECRET = "providersegreto-tool-0123456789abcdef"
CHAT_SECRET = "providersegreto-chat-0123456789abcdef"
APPROVAL_SECRET = "providersegreto-approval-0123456789abcdef"
VERIFY_SECRET = "providersegreto-verify-0123456789abcdef"


def _events(container: AppContainer, run_id: str) -> list[EventRecord]:
    with container.db.session() as session:
        return list(
            session.scalars(
                select(EventRecord).where(EventRecord.run_id == run_id).order_by(EventRecord.seq.asc())
            )
        )


def _steps(container: AppContainer, run_id: str) -> list[RunStep]:
    with container.db.session() as session:
        return list(
            session.scalars(select(RunStep).where(RunStep.run_id == run_id).order_by(RunStep.index.asc()))
        )


def _audits(container: AppContainer) -> list[AuditEvent]:
    with container.db.session() as session:
        return list(session.scalars(select(AuditEvent).order_by(AuditEvent.seq.asc())))


def _run_row(container: AppContainer, run_id: str) -> Run:
    with container.db.session() as session:
        row = session.get(Run, run_id)
        assert row is not None
        return row


def _wait_until(predicate: Any, *, timeout: float = 8.0, interval: float = 0.02) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return False


def _assert_no_secret_anywhere(container: AppContainer, run_id: str, secret: str) -> None:
    """Nessun evento, audit o step persistito contiene il segreto in chiaro."""

    for event in _events(container, run_id):
        assert secret not in json.dumps(event.data, ensure_ascii=False, default=str)
    for row in _audits(container):
        assert secret not in json.dumps(row.details, ensure_ascii=False, default=str)
    for step in _steps(container, run_id):
        assert secret not in json.dumps(step.input, ensure_ascii=False, default=str)
        assert secret not in json.dumps(step.output, ensure_ascii=False, default=str)
    checkpoint = _run_row(container, run_id).checkpoint or {}
    assert secret not in json.dumps(checkpoint, ensure_ascii=False, default=str)


# ===================================================================== F-05
def test_tool_result_redacted_before_model_and_persistence(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        (ws / "secret.txt").write_text(f"chiave provider: {TOOL_SECRET}\n", encoding="utf-8")
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name="Fake leak tool",
            secret=TOOL_SECRET,
            tool_plan=[{"tool": "fs.read", "arguments": {"path": "secret.txt"}}],
            final_text="File letto.",
        )
        run_id = _start_run(operator, headers, project["id"], task="Leggi secret.txt.")
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run

        # Il messaggio `role=tool` che va al modello (e nel checkpoint) è redatto.
        checkpoint = _run_row(container, run_id).checkpoint or {}
        tool_messages = [
            message for message in checkpoint.get("messages", []) if message.get("role") == "tool"
        ]
        assert len(tool_messages) == 1
        content = tool_messages[0]["content"]
        assert TOOL_SECRET not in content
        assert REDACTED in content
        parsed = json.loads(content)
        assert parsed["ok"] is True
        assert REDACTED in parsed["output"]
        assert TOOL_SECRET not in parsed["output"]

        # Step, eventi, audit e vista run: nessun segreto in chiaro.
        tool_steps = [step for step in run["steps"] if step["type"] == "tool"]
        assert len(tool_steps) == 1
        assert TOOL_SECRET not in json.dumps(run, ensure_ascii=False, default=str)
        assert REDACTED in str(tool_steps[0]["summary"] or "")
        _assert_no_secret_anywhere(container, run_id, TOOL_SECRET)


def test_assistant_message_and_verification_redacted_in_api(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        # 1) Chat (stream): il testo finale del modello contiene il segreto registrato.
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name="Fake chat leak",
            secret=CHAT_SECRET,
            final_text=f"Risposta con chiave {CHAT_SECRET} in chiaro.",
            stream_chunk_size=4096,
        )
        conv = _conv(operator, headers, project_id=project["id"], title="Leak chat")
        accepted = _turn(operator, headers, conv["id"], content="Ciao", mode="chat", idem="leak-chat-1")
        assert accepted.status_code == 202, accepted.text
        run_id = accepted.json()["run_id"]
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run

        messages = operator.get(f"/api/v1/conversations/{conv['id']}/messages", headers=headers).json()[
            "items"
        ]
        assistant = messages[1]
        text = assistant["content"][0]["text"]
        assert CHAT_SECRET not in text
        assert REDACTED in text
        assert CHAT_SECRET not in json.dumps(run, ensure_ascii=False, default=str)
        _assert_no_secret_anywhere(container, run_id, CHAT_SECRET)

    # 2) Auto Prompting: summary/feedback/evidence del verifier redatti in
    # `GET /runs/{id}` e nel checkpoint.
    verify_json = {
        "status": "verified",
        "summary": f"verifica con {VERIFY_SECRET}",
        "evidence": [{"kind": "reviewer", "summary": f"evidenza {VERIFY_SECRET}", "passed": True}],
        "feedback": f"nota {VERIFY_SECRET}",
    }
    with _env(tmp_path / "verify") as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name="Fake verify leak",
            secret=VERIFY_SECRET,
            plan_json=PLAN_1,
            verify_json=verify_json,
            final_text="Fatto.",
        )
        response = operator.post(
            "/api/v1/runs",
            json={
                "kind": "agent",
                "project_id": project["id"],
                "input": {"task": "Elenca i file della root", "auto_prompt": True},
            },
            headers=idem_headers(headers),
        )
        assert response.status_code == 202, response.text
        run_id = response.json()["id"]
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        assert VERIFY_SECRET not in json.dumps(run, ensure_ascii=False, default=str)
        assert VERIFY_SECRET not in json.dumps(run["verification"], ensure_ascii=False)
        assert REDACTED in run["verification"]["summary"]
        _assert_no_secret_anywhere(container, run_id, VERIFY_SECRET)


# ===================================================================== F-06
def test_approval_payload_effect_and_audit_redacted(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name="Fake approval leak",
            secret=APPROVAL_SECRET,
            tool_plan=[{"tool": "shell.exec", "arguments": {"argv": ["echo", APPROVAL_SECRET]}}],
            final_text="Eseguito.",
        )
        run_id = _start_run(operator, headers, project["id"], task="Esegui echo.")
        approval = _wait_approval(operator, headers, run_id)
        # Payload/effetto mostrati dall'API approvazioni sono redatti.
        assert APPROVAL_SECRET not in json.dumps(approval, ensure_ascii=False, default=str)
        assert approval["arguments"] == {"argv": ["echo", REDACTED]}
        assert REDACTED in approval["effect"]
        assert APPROVAL_SECRET not in approval["action"]
        # Approvazione: l'esecuzione usa gli argomenti reali, ma output e messaggio
        # `role=tool` sono redatti prima di modello/persistenza.
        decided = operator.post(
            f"/api/v1/approvals/{approval['id']}/decision",
            json={"decision": "approve", "expected_hash": approval["hash"]},
            headers=idem_headers(headers),
        )
        assert decided.status_code == 200, decided.text
        assert APPROVAL_SECRET not in json.dumps(decided.json(), ensure_ascii=False, default=str)
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        assert APPROVAL_SECRET not in json.dumps(run, ensure_ascii=False, default=str)
        resolved = operator.get(f"/api/v1/approvals/{approval['id']}", headers=headers).json()
        assert APPROVAL_SECRET not in json.dumps(resolved, ensure_ascii=False, default=str)
        _assert_no_secret_anywhere(container, run_id, APPROVAL_SECRET)
        # Il risultato del tool nel checkpoint contiene REDACTED (stdout reale redatto).
        checkpoint = _run_row(container, run_id).checkpoint or {}
        tool_messages = [
            message for message in checkpoint.get("messages", []) if message.get("role") == "tool"
        ]
        assert any(REDACTED in message.get("content", "") for message in tool_messages)


# ===================================================================== F-07
def test_cancel_during_llm_call_prevents_tools_and_keeps_cancelled(tmp_path: Path, monkeypatch: Any) -> None:
    entered = threading.Event()
    release = threading.Event()
    original = FakeAdapter.complete

    def slow_complete(self: FakeAdapter, call: Any, request: Any) -> Any:
        entered.set()
        assert release.wait(timeout=10.0), "release non segnalato"
        return original(self, call, request)

    monkeypatch.setattr(FakeAdapter, "complete", slow_complete)
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name="Fake slow complete cancel",
            secret="providersegreto-cancel-0123456789",
            tool_plan=[{"tool": "fs.write", "arguments": {"path": "creato.txt", "content": "x\n"}}],
            final_text="Fatto.",
        )
        run_id = _start_run(operator, headers, project["id"], task="Scrivi creato.txt.")
        assert entered.wait(timeout=10.0), "chiamata LLM non iniziata"
        cancelled = operator.post(
            f"/api/v1/runs/{run_id}/cancel", json={"reason": "stop test"}, headers=headers
        )
        assert cancelled.status_code == 202 and cancelled.json()["status"] == "cancelled"
        release.set()
        # Il worker completa la chiamata in volo ma non deve eseguire tool né
        # sovrascrivere lo stato terminale.
        assert _wait_until(
            lambda: any(
                step.kind == "llm" and step.finished_at is not None for step in _steps(container, run_id)
            ),
            timeout=8.0,
        ), "step llm non concluso"
        time.sleep(0.25)
        run = operator.get(f"/api/v1/runs/{run_id}", headers=headers).json()
        assert run["status"] == "cancelled"
        steps = _steps(container, run_id)
        assert not any(step.kind == "tool" for step in steps)
        assert not (ws / "creato.txt").exists()
        events = _events(container, run_id)
        assert "run.completed" not in [event.type for event in events]
        assert not any(
            event.type == "run.status" and event.data.get("status") == "completed" for event in events
        )
        checkpoint = _run_row(container, run_id).checkpoint or {}
        assert not any(message.get("tool_calls") for message in checkpoint.get("messages", []))
        assert checkpoint.get("pending") is None
        audits = [row.action for row in _audits(container)]
        assert "run.completed" not in audits


def test_pause_during_llm_call_prevents_tools_until_resume(tmp_path: Path, monkeypatch: Any) -> None:
    entered = threading.Event()
    release = threading.Event()
    original = FakeAdapter.complete
    calls = {"count": 0}
    lock = threading.Lock()

    def blocking_first_complete(self: FakeAdapter, call: Any, request: Any) -> Any:
        with lock:
            calls["count"] += 1
            first = calls["count"] == 1
        if first:
            entered.set()
            assert release.wait(timeout=10.0), "release non segnalato"
        return original(self, call, request)

    monkeypatch.setattr(FakeAdapter, "complete", blocking_first_complete)
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name="Fake slow complete pause",
            secret="providersegreto-pause-0123456789",
            tool_plan=[{"tool": "fs.write", "arguments": {"path": "creato.txt", "content": "x\n"}}],
            final_text="Fatto.",
        )
        run_id = _start_run(operator, headers, project["id"], task="Scrivi creato.txt.")
        assert entered.wait(timeout=10.0), "chiamata LLM non iniziata"
        paused = operator.post(f"/api/v1/runs/{run_id}/pause", headers=headers)
        assert paused.status_code == 202 and paused.json()["status"] == "paused"
        release.set()
        assert _wait_until(
            lambda: any(
                step.kind == "llm" and step.finished_at is not None for step in _steps(container, run_id)
            ),
            timeout=8.0,
        ), "step llm non concluso"
        time.sleep(0.25)
        run = operator.get(f"/api/v1/runs/{run_id}", headers=headers).json()
        assert run["status"] == "paused" and run["pause_reason"] == "user"
        steps = _steps(container, run_id)
        assert not any(step.kind == "tool" for step in steps)
        assert not (ws / "creato.txt").exists()
        events = _events(container, run_id)
        assert "run.completed" not in [event.type for event in events]

        # Ripresa: la chiamata successiva non è bloccata, il tool viene eseguito
        # una sola volta e il run completa.
        resumed = operator.post(f"/api/v1/runs/{run_id}/resume", headers=headers)
        assert resumed.status_code == 202 and resumed.json()["status"] == "queued"
        done = _wait(operator, headers, run_id)
        assert done["status"] == "completed", done
        assert (ws / "creato.txt").exists()
        tool_steps = [step for step in _steps(container, run_id) if step.kind == "tool"]
        assert len(tool_steps) == 1
