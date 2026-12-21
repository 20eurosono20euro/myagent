"""Auto Prompting v2: loop annidati round → task → tool, verifier, replan, budget."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from myagentd.core.container import AppContainer
from myagentd.db.models import AuditEvent, EventRecord
from myagentd.runtime.autoprompt import (
    build_final_text,
    parse_plan,
    parse_verification,
    plan_prompt,
    task_prompt,
    verifier_messages,
)
from sqlalchemy import select

from conftest import idem_headers
from test_harness import _env, _make_project, _wait

PLAN_1: dict[str, Any] = {
    "summary": "Piano demo",
    "assumptions": ["nessuna rete"],
    "verification_criteria": ["README letto"],
    "tasks": [
        {
            "id": "t1",
            "title": "Elenca i file",
            "description": "elenca la root del progetto",
            "acceptance": ["lista non vuota"],
            "depends_on": [],
            "risk_class": "R0_read",
        }
    ],
}
PLAN_2: dict[str, Any] = {
    "summary": "Piano raffinato",
    "assumptions": ["nessuna rete", "feedback del verifier applicato"],
    "verification_criteria": ["README letto", "controllo aggiuntivo eseguito"],
    "tasks": [
        {
            "id": "t2",
            "title": "Verifica finale",
            "description": "esegui il controllo aggiuntivo richiesto dal verifier",
            "acceptance": ["controllo registrato"],
            "depends_on": [],
            "risk_class": "R0_read",
        }
    ],
}
VERIFY_OK: dict[str, Any] = {
    "status": "verified",
    "summary": "tutto ok",
    "evidence": [{"kind": "reviewer", "summary": "README letto davvero", "passed": True}],
}
VERIFY_FAIL: dict[str, Any] = {
    "status": "failed",
    "summary": "manca conferma",
    "evidence": [{"kind": "reviewer", "summary": "nessuna evidenza forte", "passed": False}],
    "feedback": "aggiungi un controllo esplicito",
}


def _provider(admin: Any, headers: dict[str, str], **options: Any) -> str:
    payload = {
        "name": options.pop("name", "Fake auto"),
        "kind": "fake",
        "default_model": "fake-chat",
        "adapter_options": options,
    }
    response = admin.post("/api/v1/providers", json=payload, headers=headers)
    assert response.status_code == 201, response.text
    pid = response.json()["id"]
    cred = admin.post(
        f"/api/v1/providers/{pid}/credentials",
        json={"label": "chiave auto", "secret": options.pop("secret", "sk-fake-auto-11111111")},
        headers=headers,
    )
    assert cred.status_code == 201, cred.text
    return str(pid)


def _run_auto(
    operator: Any,
    headers: dict[str, str],
    project_id: str,
    *,
    task: str = "Elenca i file della root",
    budget: dict[str, Any] | None = None,
    autonomy: str | None = None,
) -> str:
    payload: dict[str, Any] = {
        "kind": "agent",
        "project_id": project_id,
        "input": {"task": task, "auto_prompt": True},
    }
    if budget is not None:
        payload["budget"] = budget
    if autonomy is not None:
        payload["autonomy"] = autonomy
    response = operator.post("/api/v1/runs", json=payload, headers=idem_headers(headers))
    assert response.status_code == 202, response.text
    return str(response.json()["id"])


def _events(container: AppContainer, run_id: str) -> list[EventRecord]:
    with container.db.session() as session:
        return list(
            session.scalars(
                select(EventRecord).where(EventRecord.run_id == run_id).order_by(EventRecord.seq.asc())
            )
        )


def _of_type(events: list[EventRecord], event_type: str) -> list[dict[str, Any]]:
    return [event.data for event in events if event.type == event_type]


# ===================================================================== unità
def test_parse_plan_robust() -> None:
    text = (
        "Ecco il piano richiesto:\n```json\n"
        '{"summary": "S", "assumptions": ["a"], "verification_criteria": ["c"], '
        '"tasks": [{"id": "x", "title": "Primo", "description": "d", "acceptance": ["ok"], '
        '"depends_on": ["y", "x", "ignoto"], "risk_class": "R2_execute"}, '
        '{"id": "y", "title": "Secondo task"}, {"id": "x", "title": "Id duplicato"}, {"title": ""}]}\n```\n'
    )
    plan, source = parse_plan(text, task_text="obiettivo", plan_version=1)
    assert source == "model"
    assert plan["summary"] == "S"
    assert plan["assumptions"] == ["a"] and plan["verification_criteria"] == ["c"]
    tasks = plan["tasks"]
    assert [task["title"] for task in tasks] == ["Primo", "Secondo task", "Id duplicato"]
    assert [task["id"] for task in tasks] == ["x", "y", "x-2"]
    assert tasks[0]["depends_on"] == ["y"]  # solo dipendenze esistenti, mai self
    assert tasks[0]["risk_class"] == "R2_execute"
    assert tasks[1]["depends_on"] == [] and tasks[1]["risk_class"] is None
    assert tasks[2]["id"] == "x-2"  # id duplicato rinominato, non perso
    assert all(task["status"] == "pending" for task in tasks)
    assert plan["updated_at"].endswith("Z")


def test_parse_plan_invalid_falls_back() -> None:
    for text in ("non è JSON", '{"summary": "senza task"}', '{"tasks": [{"title": ""}]}', ""):
        plan, source = parse_plan(text, task_text="obiettivo X", plan_version=2)
        assert source == "fallback"
        assert len(plan["tasks"]) == 1
        assert plan["tasks"][0]["id"] == "task-1"
        assert plan["tasks"][0]["title"] == "Esegui l'obiettivo"
        assert plan["tasks"][0]["description"] == "obiettivo X"
        assert plan["assumptions"]


def test_parse_verification_never_verified_without_evidence() -> None:
    cases: list[tuple[Any, str]] = [
        ({"status": "verified", "summary": "ok", "evidence": []}, "unverified"),
        (
            {
                "status": "verified",
                "summary": "ok",
                "evidence": [{"kind": "reviewer", "summary": "x", "passed": False}],
            },
            "unverified",
        ),
        (
            {
                "status": "verified",
                "summary": "ok",
                "evidence": [{"kind": "reviewer", "summary": "x", "passed": "yes"}],
            },
            "unverified",
        ),
        ({"status": "maybe", "summary": "boh", "evidence": [{"passed": True}]}, "unverified"),
        ({"status": "failed", "summary": "ko", "evidence": [{"passed": False}], "feedback": "fix"}, "failed"),
        ("non JSON", "unverified"),
        (
            {
                "status": "verified",
                "summary": "ok",
                "evidence": [{"kind": "reviewer", "summary": "x", "passed": True}],
            },
            "verified",
        ),
    ]
    for raw, expected in cases:
        import json

        text = json.dumps(raw) if not isinstance(raw, str) else raw
        verification = parse_verification(text, round_no=2)
        assert verification["status"] == expected, (raw, verification)
        assert verification["verifier"] == "model_self_review"
        assert verification["round"] == 2
        assert verification["checked_at"].endswith("Z")
        if expected == "verified":
            assert any(item["passed"] is True for item in verification["evidence"])
        else:
            assert verification["status"] != "verified"


def test_task_prompt_is_deterministic_context_not_policy() -> None:
    plan = dict(PLAN_1)
    plan["plan_version"] = 3
    history = [
        {"round": 1, "task_id": "t0", "title": "Prima attività", "status": "done", "summary": "fatto prima"},
    ]
    first = task_prompt(
        task_text="Obiettivo demo",
        round_no=2,
        max_rounds=3,
        plan=plan,
        task_index=0,
        task_history=history,
        autonomy="assisted",
        budget={"max_iterations": 12},
    )
    second = task_prompt(
        task_text="Obiettivo demo",
        round_no=2,
        max_rounds=3,
        plan=plan,
        task_index=0,
        task_history=history,
        autonomy="assisted",
        budget={"max_iterations": 12},
    )
    assert first == second
    for needle in (
        "Obiettivo del run: Obiettivo demo",
        "Round 2 di 3",
        "Piano v3: Piano demo",
        "nessuna rete",
        "README letto",
        "t1 — Elenca i file",
        "elenca la root del progetto",
        "lista non vuota",
        "fatto prima",
        "autonomia=assisted",
        "Policy reminder",
        "contesto interno, non permessi",
        "R2+ richiedono approvazione",
    ):
        assert needle in first, needle
    # Il prompt di planning/replan include feedback e schema
    plan_text = plan_prompt(
        round_no=1, max_rounds=2, task_text="Obiettivo", previous_plan=None, feedback=None
    )
    assert "JSON" in plan_text and "Obiettivo" in plan_text
    replan_text = plan_prompt(
        round_no=2, max_rounds=2, task_text="Obiettivo", previous_plan=plan, feedback="manca X"
    )
    assert "Raffina il piano" in replan_text and "manca X" in replan_text and "Elenca i file" in replan_text
    verify_msgs = verifier_messages(
        task_text="Obiettivo", plan=plan, task_history=history, verification_criteria=["c1"], round_no=2
    )
    assert verify_msgs[0]["role"] == "system" and "non puoi usare tool" in verify_msgs[0]["content"].lower()
    assert "Obiettivo" in verify_msgs[1]["content"] and "c1" in verify_msgs[1]["content"]


def test_build_final_text_honest() -> None:
    plan = dict(PLAN_1)
    history = [
        {"round": 1, "task_id": "t1", "title": "Elenca i file", "status": "done", "summary": "liste ok"}
    ]
    ok = build_final_text(
        plan,
        history,
        {
            "status": "verified",
            "summary": "tutto ok",
            "evidence": [{"passed": True}],
            "verifier": "model_self_review",
        },
    )
    assert "Verifica (verified): tutto ok" in ok and "Evidenze: 1/1" in ok and "liste ok" in ok
    bad = build_final_text(
        plan,
        history,
        {
            "status": "failed",
            "summary": "manca X",
            "evidence": [{"passed": False}],
            "feedback": "fixa",
            "verifier": "model_self_review",
        },
    )
    assert "Verifica (failed): manca X" in bad and "Feedback aperto: fixa" in bad
    assert "Evidenze: 0/1" in bad


# ===================================================================== e2e fake
def test_auto_prompt_plan_task_tool_final_verify_verified(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            tool_plan=[{"tool": "fs.write", "arguments": {"path": "esito.txt", "content": "fatto\n"}}],
            final_text="Task completato: elenco ottenuto.",
            plan_json=PLAN_1,
            verify_json=VERIFY_OK,
        )
        run_id = _run_auto(operator, headers, project["id"])
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        assert run["error"] is None
        # Piano strutturato
        plan = run["plan"]
        assert plan["summary"] == "Piano demo"
        assert plan["assumptions"] == ["nessuna rete"]
        assert plan["verification_criteria"] == ["README letto"]
        assert len(plan["tasks"]) == 1
        task = plan["tasks"][0]
        assert task["id"] == "t1" and task["title"] == "Elenca i file"
        assert task["description"] == "elenca la root del progetto"
        assert task["acceptance"] == ["lista non vuota"]
        assert task["status"] == "done"
        assert task["risk_class"] == "R0_read"
        assert run["plan_version"] == 1
        # Verifica del verifier separato (senza tool)
        verification = run["verification"]
        assert verification["status"] == "verified"
        assert verification["verifier"] == "model_self_review"
        assert verification["round"] == 1
        assert verification["summary"] == "tutto ok"
        # Evidenze reali (file dal checkpoint del workspace) + reviewer del modello
        assert len(verification["evidence"]) == 2
        real = verification["evidence"][0]
        assert real["kind"] == "file"
        assert real["reference"] == "esito.txt"
        assert real["passed"] is True
        assert real["artifact_id"] is None
        assert real["summary"].startswith("File added: esito.txt")
        assert verification["evidence"][1] == {
            "kind": "reviewer",
            "summary": "README letto davvero",
            "passed": True,
            "reference": None,
            "artifact_id": None,
        }
        assert verification["checked_at"].endswith("Z")
        # Contatori
        counters = run["counters"]
        assert counters == {
            "iterations": 4,
            "steps": 5,
            "tool_calls": 1,
            "llm_calls": 4,
            "approvals_requested": 0,
            "approvals_pending": 0,
            "loop_rounds": 1,
            "replans": 0,
            "tasks_completed": 1,
            "subagent_calls": 0,
            "auto_reviews": 0,
        }
        assert [step["type"] for step in run["steps"]] == ["plan", "llm", "tool", "llm", "verify"]
        assert all(step["status"] == "completed" for step in run["steps"])
        verify_step = run["steps"][-1]
        assert verify_step["summary"] and "verified" in verify_step["summary"]
        # Risultato finale onesto
        result_text = run["result"]["text"]
        assert result_text.startswith("Piano demo")
        assert "t1 (Elenca i file) → done: Task completato: elenco ottenuto." in result_text
        assert "Verifica (verified): tutto ok" in result_text
        assert "Evidenze: 2/2 passed (verifier: model_self_review; reali: 1/1)." in result_text
        # Eventi del loop annidato
        events = _events(container, run_id)
        types = [event.type for event in events]
        plan_updates = _of_type(events, "plan.updated")
        assert plan_updates == [
            {
                "run_id": run_id,
                "plan_version": 1,
                "reason": "initial",
                "task_count": 1,
                "summary": "Piano demo",
            }
        ]
        assert _of_type(events, "loop.round.started") == [{"run_id": run_id, "round": 1, "max_rounds": 2}]
        assert _of_type(events, "plan.task.started") == [
            {"run_id": run_id, "round": 1, "task_id": "t1", "title": "Elenca i file"}
        ]
        finished = _of_type(events, "plan.task.finished")
        assert len(finished) == 1
        assert (
            finished[0]["round"] == 1 and finished[0]["task_id"] == "t1" and finished[0]["status"] == "done"
        )
        assert finished[0]["summary"].startswith("Task completato")
        verif_events = _of_type(events, "verification.updated")
        assert verif_events == [
            {
                "run_id": run_id,
                "status": "verified",
                "evidence_count": 2,
                "verifier": "model_self_review",
                "round": 1,
            }
        ]
        assert _of_type(events, "loop.round.finished") == [
            {"run_id": run_id, "round": 1, "outcome": "verified", "plan_version": 1}
        ]
        # Ordine: plan → round start → task start → ... → verification → round finish → completed
        for earlier, later in [
            ("plan.updated", "loop.round.started"),
            ("loop.round.started", "plan.task.started"),
            ("plan.task.started", "plan.task.finished"),
            ("plan.task.finished", "verification.updated"),
            ("verification.updated", "loop.round.finished"),
            ("loop.round.finished", "run.completed"),
        ]:
            assert types.index(earlier) < types.index(later), (earlier, later)
        with container.db.session() as session:
            actions = [row.action for row in session.scalars(select(AuditEvent))]
        for expected in (
            "run.plan.updated",
            "run.task.finished",
            "run.verification.updated",
            "run.completed",
        ):
            assert expected in actions


def test_replan_round2_verified(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            tool_plan=[{"tool": "fs.write", "arguments": {"path": "esito.txt", "content": "fatto\n"}}],
            final_text="Task fatto.",
            plan_json=PLAN_1,
            replan_json=PLAN_2,
            verify_json=[VERIFY_FAIL, VERIFY_OK],
        )
        run_id = _run_auto(
            operator, headers, project["id"], budget={"max_iterations": 14, "max_loop_rounds": 2}
        )
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        assert run["plan_version"] == 2
        assert run["plan"]["summary"] == "Piano raffinato"
        assert [task["id"] for task in run["plan"]["tasks"]] == ["t2"]
        assert run["plan"]["tasks"][0]["status"] == "done"
        assert run["verification"]["status"] == "verified"
        assert run["verification"]["round"] == 2
        assert run["verification"]["summary"] == "tutto ok"
        counters = run["counters"]
        assert counters["loop_rounds"] == 2
        assert counters["replans"] == 1
        assert counters["tasks_completed"] == 2
        assert counters["iterations"] == 8
        assert counters["tool_calls"] == 2
        assert counters["llm_calls"] == 8
        assert counters["steps"] == 10
        result_text = run["result"]["text"]
        assert "Piano raffinato" in result_text
        assert "t1 (Elenca i file) → done: Task fatto." in result_text
        assert "t2 (Verifica finale) → done: Task fatto." in result_text
        assert "Verifica (verified): tutto ok" in result_text
        events = _events(container, run_id)
        assert [data["reason"] for data in _of_type(events, "plan.updated")] == ["initial", "replan"]
        assert [data["plan_version"] for data in _of_type(events, "plan.updated")] == [1, 2]
        assert [data["round"] for data in _of_type(events, "loop.round.started")] == [1, 2]
        assert [data["outcome"] for data in _of_type(events, "loop.round.finished")] == [
            "needs_work",
            "verified",
        ]
        assert [data["task_id"] for data in _of_type(events, "plan.task.started")] == ["t1", "t2"]
        assert [data["status"] for data in _of_type(events, "verification.updated")] == ["failed", "verified"]
        assert [data["round"] for data in _of_type(events, "verification.updated")] == [1, 2]
        # Il prompt del task al round 2 include la storia del round 1 (via step input/output non tracciati):
        # verifichiamo che il task del round 2 sia stato eseguito dopo il verifier fallito.
        task_starts = [event for event in events if event.type == "plan.task.started"]
        assert task_starts[1].data["round"] == 2


def test_max_loop_rounds_exhausted_not_verified(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            tool_plan=[{"tool": "fs.write", "arguments": {"path": "esito.txt", "content": "fatto\n"}}],
            final_text="Fatto.",
            plan_json=PLAN_1,
            verify_json=VERIFY_FAIL,
        )
        run_id = _run_auto(
            operator, headers, project["id"], budget={"max_loop_rounds": 1, "max_iterations": 8}
        )
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        assert run["error"] is None
        assert run["plan_version"] == 1
        assert run["verification"]["status"] == "failed"
        assert run["verification"]["status"] != "verified"
        assert run["verification"]["round"] == 1
        assert run["verification"]["summary"] == "manca conferma"
        counters = run["counters"]
        assert counters["loop_rounds"] == 1
        assert counters["replans"] == 0
        assert counters["tasks_completed"] == 1
        assert counters["iterations"] == 4  # plan + 2 llm task + verify
        result_text = run["result"]["text"]
        assert "Verifica (failed): manca conferma" in result_text
        assert "Verifica (verified)" not in result_text
        assert "Feedback aperto: aggiungi un controllo esplicito" in result_text
        events = _events(container, run_id)
        assert [data["outcome"] for data in _of_type(events, "loop.round.finished")] == ["needs_work"]
        assert len(_of_type(events, "plan.updated")) == 1
        assert len(_of_type(events, "verification.updated")) == 1


def test_approval_in_task_pauses_and_resume_same_task(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            tool_plan=[{"tool": "shell.exec", "arguments": {"argv": ["echo", "ciao-auto"]}}],
            final_text="Comando eseguito.",
            plan_json=PLAN_1,
            verify_json=VERIFY_OK,
        )
        run_id = _run_auto(operator, headers, project["id"])
        run = _wait(operator, headers, run_id, target="waiting_approval")
        assert run["status"] == "waiting_approval"
        assert run["plan"]["tasks"][0]["status"] == "running"
        assert run["plan_version"] == 1
        assert run["counters"]["loop_rounds"] == 1
        assert [step["type"] for step in run["steps"]] == ["plan", "llm"]
        approvals = operator.get(f"/api/v1/approvals?run_id={run_id}&status=pending", headers=headers).json()
        assert len(approvals["items"]) == 1
        approval = approvals["items"][0]
        assert approval["tool"] == "shell.exec"
        # Approva: il resume continua lo stesso task/round (nessun nuovo task.started)
        approved = operator.post(
            f"/api/v1/approvals/{approval['id']}/decision",
            json={"decision": "approve", "expected_hash": approval["hash"]},
            headers=idem_headers(headers),
        )
        assert approved.status_code == 200, approved.text
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        assert run["plan"]["tasks"][0]["id"] == "t1"
        assert run["plan"]["tasks"][0]["status"] == "done"
        assert run["verification"]["status"] == "verified"
        assert run["plan_version"] == 1
        counters = run["counters"]
        assert counters["loop_rounds"] == 1
        assert counters["replans"] == 0
        assert counters["tasks_completed"] == 1
        assert counters["tool_calls"] == 1
        assert counters["iterations"] == 4
        assert [step["type"] for step in run["steps"]] == ["plan", "llm", "tool", "llm", "verify"]
        events = _events(container, run_id)
        assert len([e for e in events if e.type == "plan.task.started"]) == 1
        assert len([e for e in events if e.type == "plan.task.finished"]) == 1
        assert [data["decision"] for data in _of_type(events, "approval.resolved")] == ["approve"]
        assert [data["outcome"] for data in _of_type(events, "loop.round.finished")] == ["verified"]


def test_budget_max_iterations_with_verifier(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            tool_plan=[{"tool": "fs.write", "arguments": {"path": "esito.txt", "content": "fatto\n"}}],
            final_text="Fatto.",
            plan_json=PLAN_1,
            verify_json=VERIFY_OK,
        )
        # plan(1) + task llm tool(2) + task llm final(3) → il verifier sarebbe la 4ª chiamata
        run_id = _run_auto(
            operator, headers, project["id"], budget={"max_iterations": 3, "max_loop_rounds": 1}
        )
        run = _wait(operator, headers, run_id)
        assert run["status"] == "budget_exhausted", run
        assert run["error"]["code"] == "budget_exhausted"
        assert run["error"]["retryable"] is False
        assert run["counters"]["iterations"] == 3
        assert run["counters"]["tasks_completed"] == 1
        assert run["counters"]["loop_rounds"] == 1
        assert run["plan"]["tasks"][0]["status"] == "done"
        assert run["result"] is None
        assert run["verification"]["status"] != "verified"
        events = _events(container, run_id)
        assert [data["outcome"] for data in _of_type(events, "loop.round.finished")] == ["budget"]
        assert _of_type(events, "verification.updated") == []
        assert [data["status"] for data in _of_type(events, "plan.task.finished")] == ["done"]
        assert len(_of_type(events, "loop.round.started")) == 1
        with container.db.session() as session:
            actions = [row.action for row in session.scalars(select(AuditEvent))]
        assert "run.budget_exhausted" in actions


def test_invalid_plan_fallback_never_verified(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            tool_plan=[{"tool": "fs.read", "arguments": {"path": "README.md"}}],
            final_text="Letto il file.",
            verify_json=VERIFY_OK,  # il verifier direbbe verified, ma il piano è fallback
        )
        run_id = _run_auto(
            operator, headers, project["id"], budget={"max_loop_rounds": 1, "max_iterations": 8}
        )
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        plan = run["plan"]
        assert plan["summary"].startswith("fake:fake-chat:")
        assert any("piano fallback" in item for item in plan["assumptions"])
        assert len(plan["tasks"]) == 1
        assert plan["tasks"][0]["id"] == "task-1"
        assert plan["tasks"][0]["title"] == "Esegui l'obiettivo"
        assert plan["tasks"][0]["status"] == "done"
        assert run["plan_version"] == 1
        # Nonostante il verifier abbia detto "verified", il piano fallback declassa
        verification = run["verification"]
        assert verification["status"] == "unverified"
        assert verification["status"] != "verified"
        assert "piano fallback" in verification["summary"]
        result_text = run["result"]["text"]
        assert "Verifica (unverified)" in result_text
        assert "Verifica (verified)" not in result_text
        events = _events(container, run_id)
        assert [data["outcome"] for data in _of_type(events, "loop.round.finished")] == ["needs_work"]
        assert [data["status"] for data in _of_type(events, "verification.updated")] == ["unverified"]
        with container.db.session() as session:
            plan_audit = [
                row
                for row in session.scalars(select(AuditEvent).where(AuditEvent.action == "run.plan.updated"))
            ]
        assert plan_audit and plan_audit[-1].details.get("source") == "fallback"
        assert "tool_calls" in run["counters"] and run["counters"]["tool_calls"] == 1
        assert "tasks_completed" in run["counters"] and run["counters"]["tasks_completed"] == 1
        _ = datetime, UTC  # import usati nei test di parsing
