"""Ask user / waiting_input / POST /runs/{id}/input (A-12)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from myagentd.core.container import AppContainer
from myagentd.db.models import AuditEvent, EventRecord, Run, RunStep
from sqlalchemy import select

from test_auto_prompt import PLAN_1, VERIFY_OK
from test_chat import _conv, _turn
from test_harness import _env, _make_project, _start_run, _wait
from test_plan_review import _provider

TIMING = {"event_poll_seconds": 0.03, "event_stream_max_seconds": 0.6, "event_heartbeat_seconds": 1.0}


def _run(
    operator: TestClient,
    headers: dict[str, str],
    project_id: str,
    *,
    budget: dict[str, Any] | None = None,
    task: str = "Chiedi e prosegui",
) -> str:
    return _start_run(operator, headers, project_id, task=task, autonomy="autonomous", budget=budget)


def _events(container: AppContainer, run_id: str) -> list[EventRecord]:
    with container.db.session() as session:
        return list(
            session.scalars(
                select(EventRecord).where(EventRecord.run_id == run_id).order_by(EventRecord.seq.asc())
            )
        )


def _of_type(events: list[EventRecord], event_type: str) -> list[dict[str, Any]]:
    return [event.data for event in events if event.type == event_type]


def _submit(
    operator: TestClient,
    headers: dict[str, str],
    run_id: str,
    input_id: str,
    text: Any = "README.md",
    *,
    idem: str | None = None,
) -> Any:
    hdrs = dict(headers)
    if idem is not None:
        hdrs["Idempotency-Key"] = idem
    return operator.post(
        f"/api/v1/runs/{run_id}/input", json={"input_id": input_id, "text": text}, headers=hdrs
    )


# ===================================================================== flusso base
def test_ask_waits_input_answer_resumes_and_completes(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name="Fake ask",
            tool_plan=[
                {
                    "tool": "ask",
                    "arguments": {
                        "question": "Quale file devo leggere?",
                        "options": ["README.md", "notes.txt"],
                    },
                },
                {"tool": "fs.read", "arguments": {"path": "README.md"}},
            ],
            final_text="Letto.",
        )
        run_id = _run(operator, headers, project["id"], task="Chiedi quale file leggere")
        run = _wait(operator, headers, run_id, target="waiting_input")
        assert run["status"] == "waiting_input", run
        assert run["pause_reason"] is None
        pending = run["pending_input"]
        assert set(pending) == {"input_id", "step_id", "prompt", "created_at", "expires_at"}
        input_id = pending["input_id"]
        assert input_id.startswith("inp_")
        assert pending["step_id"].startswith("step_")
        assert "Quale file devo leggere?" in pending["prompt"]
        assert "Opzioni: README.md; notes.txt" in pending["prompt"]
        assert pending["created_at"].endswith("Z") and pending["expires_at"].endswith("Z")
        assert pending["expires_at"] > pending["created_at"]
        assert [step["type"] for step in run["steps"]] == ["llm", "wait"]
        wait_step = run["steps"][1]
        assert wait_step["id"] == pending["step_id"]
        assert wait_step["status"] == "running"
        assert "Quale file devo leggere?" in (wait_step["summary"] or "")
        counters = run["counters"]
        assert counters["iterations"] == 1 and counters["llm_calls"] == 1
        assert counters["tool_calls"] == 0 and counters["subagent_calls"] == 0

        events = _events(container, run_id)
        types = [event.type for event in events]
        requested = _of_type(events, "input.requested")
        assert len(requested) == 1
        assert requested[0] == {
            "run_id": run_id,
            "input_id": input_id,
            "step_id": pending["step_id"],
            "prompt": pending["prompt"],
            "created_at": pending["created_at"],
            "expires_at": pending["expires_at"],
        }
        starts = [
            event.data
            for event in events
            if event.type == "tool_call.start" and event.data["tool_name"] == "ask"
        ]
        assert len(starts) == 1
        assert starts[0]["tool_call_id"] == "call_fake_0"
        assert starts[0]["step_id"] == pending["step_id"]
        assert starts[0]["risk_class"] == "R0_read"
        status_events = _of_type(events, "run.status")
        assert status_events[-1] == {
            "status": "waiting_input",
            "previous_status": "running",
            "reason": "input_required",
        }
        assert types.index("tool_call.start") < types.index("input.requested") < len(types) - 1
        assert types[-1] == "run.status"
        assert "tool_call.end" not in types and "tool.result" not in types
        with container.db.session() as session:
            audits = list(session.scalars(select(AuditEvent).where(AuditEvent.action == "run.waiting_input")))
        assert len(audits) == 1
        assert audits[0].details == {
            "input_id": input_id,
            "step_id": pending["step_id"],
            "expires_at": pending["expires_at"],
        }
        # Audit senza il testo della domanda
        assert "Quale file" not in str(audits[0].details)

        # /resume e /pause non sono applicabili in waiting_input
        resume = operator.post(f"/api/v1/runs/{run_id}/resume", headers=headers)
        assert resume.status_code == 409
        assert resume.json()["code"] == "input_required"
        assert "/input" in resume.json()["action"]
        pause = operator.post(f"/api/v1/runs/{run_id}/pause", headers=headers)
        assert pause.status_code == 409 and pause.json()["code"] == "invalid_state"
        # Validazione risposta
        wrong_id = _submit(operator, headers, run_id, "inp_sbagliato", "README.md")
        assert wrong_id.status_code == 409
        assert wrong_id.json()["code"] == "run_not_waiting_input"
        empty = _submit(operator, headers, run_id, input_id, "")
        assert empty.status_code == 400 and empty.json()["code"] == "validation_error"
        blanks = _submit(operator, headers, run_id, input_id, "   ")
        assert blanks.status_code == 400 and blanks.json()["code"] == "validation_error"
        too_long = _submit(operator, headers, run_id, input_id, "x" * 8001)
        assert too_long.status_code == 400 and too_long.json()["code"] == "validation_error"
        assert _submit(operator, headers, "run_inesistente", input_id).status_code == 404
        assert (
            operator.post(
                f"/api/v1/runs/{run_id}/input", json={"input_id": input_id, "text": "x"}
            ).status_code
            == 401
        )

        # Risposta valida (con Idempotency-Key): il run torna in coda
        accepted = _submit(operator, headers, run_id, input_id, "README.md", idem="ask-answer-1")
        assert accepted.status_code == 202, accepted.text
        body = accepted.json()
        assert body["status"] == "queued"
        assert body["pending_input"] is None
        assert body["pause_reason"] is None
        replay = _submit(operator, headers, run_id, input_id, "README.md", idem="ask-answer-1")
        assert replay.status_code == 202 and replay.json() == body
        conflict = _submit(operator, headers, run_id, input_id, "notes.txt", idem="ask-answer-1")
        assert conflict.status_code == 409 and conflict.json()["code"] == "idempotency_conflict"

        final = _wait(operator, headers, run_id)
        assert final["status"] == "completed", final
        assert final["result"] == {"text": "Letto."}
        assert final["pending_input"] is None
        assert [step["type"] for step in final["steps"]] == ["llm", "wait", "llm", "tool", "llm"]
        assert [step["status"] for step in final["steps"]] == [
            "completed",
            "completed",
            "completed",
            "completed",
            "completed",
        ]
        assert final["steps"][1]["summary"] == "Risposta utente ricevuta."
        counters = final["counters"]
        assert counters["iterations"] == 3
        assert counters["llm_calls"] == 3
        assert counters["tool_calls"] == 2  # ask + fs.read
        assert counters["subagent_calls"] == 0
        # Seconda risposta rifiutata (il run non è più waiting_input)
        again = _submit(operator, headers, run_id, input_id, "notes.txt", idem="ask-answer-2")
        assert again.status_code == 409 and again.json()["code"] == "run_not_waiting_input"

        events = _events(container, run_id)
        types = [event.type for event in events]
        provided = _of_type(events, "input.provided")
        assert len(provided) == 1
        assert set(provided[0]) == {"run_id", "input_id", "step_id", "answered_at", "answered_by"}
        assert provided[0]["run_id"] == run_id and provided[0]["input_id"] == input_id
        assert provided[0]["step_id"] == pending["step_id"]
        assert provided[0]["answered_at"].endswith("Z")
        assert isinstance(provided[0]["answered_by"], str) and provided[0]["answered_by"]
        assert "README.md" not in str(provided[0])
        queued = [
            event
            for event in events
            if event.type == "run.status" and event.data["reason"] == "input_provided"
        ]
        assert len(queued) == 1
        assert queued[0].data == {
            "status": "queued",
            "previous_status": "waiting_input",
            "reason": "input_provided",
        }
        tool_end = [
            event
            for event in events
            if event.type == "tool_call.end" and event.data["tool_call_id"] == "call_fake_0"
        ]
        assert len(tool_end) == 1 and tool_end[0].data["status"] == "ok"
        tool_result = [
            event
            for event in events
            if event.type == "tool.result" and event.data["tool_call_id"] == "call_fake_0"
        ]
        assert tool_result[0].data["provenance"] == "untrusted"
        assert "README.md" not in str(tool_result[0].data)
        assert types.index("input.provided") < types.index("tool_call.end") < types.index("run.completed")
        with container.db.session() as session:
            audits = list(
                session.scalars(select(AuditEvent).where(AuditEvent.action == "run.input.provided"))
            )
        assert len(audits) == 1
        assert audits[0].details == {
            "input_id": input_id,
            "step_id": pending["step_id"],
            "input_chars": len("README.md"),
        }
        assert "README.md" not in str(audits[0].details)
        # Il modello ha ricevuto la risposta come tool result JSON della call ask
        with container.db.session() as session:
            row = session.get(Run, run_id)
            assert row is not None
            messages = (row.checkpoint or {}).get("messages") or []
        ask_messages = [m for m in messages if m.get("role") == "tool" and m.get("name") == "ask"]
        assert len(ask_messages) == 1
        payload = json.loads(ask_messages[0]["content"])
        assert payload == {"ok": True, "input_id": input_id, "answer": "README.md"}
        assert ask_messages[0]["tool_call_id"] == "call_fake_0"


# ===================================================================== conversazione e auto prompting
def test_ask_from_conversation_and_auto_prompt(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name="Fake ask chat",
            tool_plan=[
                {"tool": "ask", "arguments": {"question": "Confermi di elencare i file?"}},
                {"tool": "fs.write", "arguments": {"path": "esito.txt", "content": "fatto\n"}},
            ],
            final_text="Fatto in chat.",
        )
        conv = _conv(operator, headers, project_id=project["id"], title="Chat con domanda")
        accepted = _turn(
            operator, headers, conv["id"], content="Elenca i file", mode="agent", autonomy="autonomous"
        )
        assert accepted.status_code == 202, accepted.text
        run_id = accepted.json()["run_id"]
        paused = _wait(operator, headers, run_id, target="waiting_input")
        input_id = paused["pending_input"]["input_id"]
        assert paused["pending_input"]["prompt"] == "Confermi di elencare i file?"
        view = operator.get(f"/api/v1/conversations/{conv['id']}", headers=headers).json()
        assert view["active_run_id"] == run_id
        messages = operator.get(f"/api/v1/conversations/{conv['id']}/messages", headers=headers).json()[
            "items"
        ]
        assert messages[1]["status"] == "pending"
        answered = _submit(operator, headers, run_id, input_id, "Sì, procedi", idem="conv-ask-1")
        assert answered.status_code == 202, answered.text
        done = _wait(operator, headers, run_id)
        assert done["status"] == "completed", done
        messages = operator.get(f"/api/v1/conversations/{conv['id']}/messages", headers=headers).json()[
            "items"
        ]
        assert messages[1]["status"] == "complete"
        # I tool eseguiti restano nella cronologia (tool_call/tool_result) prima del testo finale.
        assert [block["type"] for block in messages[1]["content"]] == [
            "tool_call",
            "tool_result",
            "text",
        ]
        assert messages[1]["content"][-1] == {"type": "text", "text": "Fatto in chat."}
        assert messages[1]["content"][0]["tool_name"] == "fs.write"
        assert messages[1]["content"][0]["status"] == "completed"
        assert (
            operator.get(f"/api/v1/conversations/{conv['id']}", headers=headers).json()["active_run_id"]
            is None
        )
    # Auto Prompting: la domanda arriva dentro il task, poi il task prosegue
    with _env(tmp_path / "auto", **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name="Fake auto ask",
            plan_json=PLAN_1,
            verify_json=VERIFY_OK,
            tool_plan=[
                {"tool": "ask", "arguments": {"question": "Cosa devo elencare?"}},
                {"tool": "fs.write", "arguments": {"path": "esito.txt", "content": "fatto\n"}},
            ],
            final_text="Elenco fatto.",
        )
        run_id = _start_run(
            operator,
            headers,
            project["id"],
            task="Elenca i file della root",
            autonomy="autonomous",
            extra_input={"auto_prompt": True},
            budget={"max_loop_rounds": 1, "max_iterations": 8},
        )
        paused = _wait(operator, headers, run_id, target="waiting_input")
        assert paused["plan"]["tasks"][0]["status"] == "running"
        assert [step["type"] for step in paused["steps"]] == ["plan", "llm", "wait"]
        assert paused["counters"]["tasks_completed"] == 0
        input_id = paused["pending_input"]["input_id"]
        assert _submit(operator, headers, run_id, input_id, "tutto", idem="auto-ask-1").status_code == 202
        done = _wait(operator, headers, run_id)
        assert done["status"] == "completed", done
        assert done["verification"]["status"] == "verified"
        assert done["plan"]["tasks"][0]["status"] == "done"
        assert [step["type"] for step in done["steps"]] == [
            "plan",
            "llm",
            "wait",
            "llm",
            "tool",
            "llm",
            "verify",
        ]
        counters = done["counters"]
        assert counters["iterations"] == 5
        assert counters["tool_calls"] == 2
        assert counters["tasks_completed"] == 1 and counters["loop_rounds"] == 1
        assert "Verifica (verified): tutto ok" in done["result"]["text"]
        events = _events(container, run_id)
        assert len(_of_type(events, "input.requested")) == 1
        assert len(_of_type(events, "input.provided")) == 1


# ===================================================================== validazione, subagenti, cancel, expiry
def test_ask_invalid_arguments_cancel_expiry_and_subagent_exclusion(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        # Argomenti invalidi: nessuna attesa, errore tool normale al modello
        _provider(
            admin,
            headers,
            name="Fake ask invalid",
            tool_plan=[
                {"tool": "ask", "arguments": {"question": "   "}},
                {"tool": "ask", "arguments": {"question": "Domanda", "options": "non-una-lista"}},
                {"tool": "fs.read", "arguments": {"path": "README.md"}},
            ],
            final_text="Padre ok.",
        )
        run_id = _run(operator, headers, project["id"], task="Argomenti invalidi")
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        assert run["result"] == {"text": "Padre ok."}
        assert _of_type(_events(container, run_id), "input.requested") == []
        tool_steps = [step for step in run["steps"] if step["type"] == "tool"]
        assert len(tool_steps) == 1  # solo fs.read; gli ask invalidi non creano step
        with container.db.session() as session:
            messages = ((session.get(Run, run_id) or Run()).checkpoint or {}).get("messages") or []
            tool_messages = [m for m in messages if m.get("role") == "tool"]
            rows = list(
                session.scalars(select(RunStep).where(RunStep.run_id == run_id, RunStep.kind == "wait"))
            )
        assert rows == []
        contents = [str(m["content"]) for m in tool_messages if m.get("name") == "ask"]
        assert len(contents) == 2
        assert any("question" in c for c in contents)
        assert any("options" in c for c in contents)

        # Subagente: ask non è nel toolset del figlio → errore, nessuna attesa
        _provider(
            admin,
            headers,
            name="Fake sub ask",
            tool_plan=[
                {"tool": "subagent", "arguments": {"task": "Chiedi all'utente", "profile": "researcher"}}
            ],
            final_text="Padre con figlio ok.",
            subagent_tool_plan=[{"tool": "ask", "arguments": {"question": "Il figlio chiede"}}],
            subagent_final_text="Figlio senza ask.",
        )
        with container.db.session() as session:
            from myagentd.db.models import Provider

            for row in session.scalars(select(Provider)):
                if row.name != "Fake sub ask":
                    row.enabled = False
            session.commit()
        sub_parent = _run(operator, headers, project["id"], task="Delega")
        sub_done = _wait(operator, headers, sub_parent)
        assert sub_done["status"] == "completed", sub_done
        started = _of_type(_events(container, sub_parent), "subagent.started")
        child_id = started[0]["child_run_id"]
        child = operator.get(f"/api/v1/runs/{child_id}", headers=headers).json()
        assert child["status"] == "completed"
        assert child["result"] == {"text": "Figlio senza ask."}
        assert [step["type"] for step in child["steps"]] == ["llm", "llm"]
        assert _of_type(_events(container, child_id), "input.requested") == []
        assert operator.get("/api/v1/runs?status=waiting_input", headers=headers).json()["items"] == []

        # Cancel durante waiting_input
        _provider(
            admin,
            headers,
            name="Fake ask cancel",
            tool_plan=[{"tool": "ask", "arguments": {"question": "Domanda da annullare?"}}],
            final_text="Non raggiunto.",
        )
        with container.db.session() as session:
            from myagentd.db.models import Provider

            for row in session.scalars(select(Provider)):
                if row.name != "Fake ask cancel":
                    row.enabled = False
            session.commit()
        cancel_run = _run(operator, headers, project["id"], task="Da annullare")
        waiting = _wait(operator, headers, cancel_run, target="waiting_input")
        assert len(operator.get("/api/v1/runs?status=waiting_input", headers=headers).json()["items"]) == 1
        cancelled = operator.post(
            f"/api/v1/runs/{cancel_run}/cancel", json={"reason": "non serve"}, headers=headers
        )
        assert cancelled.status_code == 202, cancelled.text
        assert cancelled.json()["status"] == "cancelled"
        assert cancelled.json()["pending_input"] is None
        assert (
            _submit(
                operator, headers, cancel_run, waiting["pending_input"]["input_id"], "tardi", idem="late-1"
            ).status_code
            == 409
        )
        with container.db.session() as session:
            wait_step = session.get(RunStep, waiting["pending_input"]["step_id"])
            assert wait_step is not None and wait_step.status == "failed"
            assert (wait_step.output or {}).get("error") == "cancelled"

        # Domanda scaduta (TTL): submit → 409 input_expired, audit, poi cancel
        expired_run = _run(operator, headers, project["id"], task="Scaduta")
        expired_wait = _wait(operator, headers, expired_run, target="waiting_input")
        expired_id = expired_wait["pending_input"]["input_id"]
        with container.db.session() as session:
            row = session.get(Run, expired_run)
            assert row is not None
            pending = dict(row.pending_input or {})
            pending["expires_at"] = "2000-01-01T00:00:00.000Z"
            row.pending_input = pending
            session.commit()
        expired = _submit(operator, headers, expired_run, expired_id, "troppo tardi", idem="expired-1")
        assert expired.status_code == 409
        assert expired.json()["code"] == "input_expired"
        with container.db.session() as session:
            audits = list(session.scalars(select(AuditEvent).where(AuditEvent.action == "run.input.expired")))
        assert len(audits) == 1 and audits[0].details == {"input_id": expired_id}
        still = operator.get(f"/api/v1/runs/{expired_run}", headers=headers).json()
        assert still["status"] == "waiting_input"
        assert (
            operator.post(f"/api/v1/runs/{expired_run}/resume", headers=headers).json()["code"]
            == "input_required"
        )
        assert operator.post(f"/api/v1/runs/{expired_run}/cancel", headers=headers).status_code == 202
