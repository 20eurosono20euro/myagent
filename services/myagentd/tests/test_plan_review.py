"""Plan Review: pianifica prima, esegui dopo approvazione (approve / PATCH piano)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from myagentd.core.container import AppContainer
from myagentd.db.models import AuditEvent, EventRecord, Run, RunStep
from myagentd.runtime.autoprompt import validate_manual_plan
from sqlalchemy import select

from conftest import idem_headers
from test_auto_prompt import PLAN_1, PLAN_2, VERIFY_FAIL, VERIFY_OK
from test_chat import _client_msg, _conv, _turn
from test_harness import _env, _make_project, _wait
from test_providers import _pair_operator

MANUAL_PLAN: dict[str, Any] = {
    "summary": "Piano manuale",
    "assumptions": ["scritto dal revisore"],
    "verification_criteria": ["entrambi i task eseguiti"],
    "tasks": [
        {
            "id": "m1",
            "title": "Primo manuale",
            "description": "primo passo del piano revisionato",
            "status": "pending",
            "acceptance": ["ok"],
        },
        {
            "id": "m2",
            "title": "Secondo manuale",
            "status": "pending",
            "acceptance": ["ok2"],
            "depends_on": ["m1"],
        },
    ],
}


def _provider(admin: TestClient, headers: dict[str, str], **options: Any) -> str:
    name = options.pop("name", "Fake plan")
    secret = options.pop("secret", "sk-fake-planreview-11111111")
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
        json={"label": "chiave plan", "secret": secret},
        headers=headers,
    )
    assert cred.status_code == 201, cred.text
    return str(pid)


def _start(
    operator: TestClient,
    headers: dict[str, str],
    project_id: str,
    *,
    auto_prompt: bool = True,
    plan_review: bool = True,
    budget: dict[str, Any] | None = None,
    task: str = "Elenca i file della root",
) -> str:
    payload: dict[str, Any] = {
        "kind": "agent",
        "project_id": project_id,
        "input": {"task": task, "auto_prompt": auto_prompt, "plan_review": plan_review},
    }
    if budget is not None:
        payload["budget"] = budget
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


def _db_steps(container: AppContainer, run_id: str) -> list[RunStep]:
    with container.db.session() as session:
        return list(
            session.scalars(select(RunStep).where(RunStep.run_id == run_id).order_by(RunStep.index.asc()))
        )


def _approve(
    operator: TestClient,
    headers: dict[str, str],
    run_id: str,
    plan_version: Any,
    note: str | None = None,
) -> Any:
    body: dict[str, Any] = {"plan_version": plan_version}
    if note is not None:
        body["note"] = note
    return operator.post(f"/api/v1/runs/{run_id}/plan/approve", json=body, headers=headers)


def _patch_plan(
    operator: TestClient,
    headers: dict[str, str],
    run_id: str,
    plan: dict[str, Any],
    *,
    if_match: str | None = None,
    reason: str | None = None,
) -> Any:
    hdrs = dict(headers)
    if if_match is not None:
        hdrs["If-Match"] = if_match
    body: dict[str, Any] = {"plan": plan}
    if reason is not None:
        body["reason"] = reason
    return operator.patch(f"/api/v1/runs/{run_id}/plan", json=body, headers=hdrs)


# ===================================================================== pause → approve
def test_plan_review_pauses_before_any_task_then_approve_completes(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            tool_plan=[{"tool": "fs.write", "arguments": {"path": "esito.txt", "content": "fatto\n"}}],
            final_text="Elenco fatto.",
            plan_json=PLAN_1,
            verify_json=VERIFY_OK,
        )
        run_id = _start(operator, headers, project["id"])
        run = _wait(operator, headers, run_id, target="paused")
        assert run["status"] == "paused"
        assert run["pause_reason"] == "plan_review"
        assert run["plan_version"] == 1
        plan = run["plan"]
        assert plan["summary"] == "Piano demo"
        assert plan["assumptions"] and plan["verification_criteria"]
        assert len(plan["tasks"]) == 1
        task = plan["tasks"][0]
        assert task["id"] == "t1" and task["status"] == "pending"
        assert task["acceptance"] == ["lista non vuota"]
        # Nessun task/tool prima dell'approvazione: solo lo step di pianificazione
        assert [step["type"] for step in run["steps"]] == ["plan"]
        assert [row.kind for row in _db_steps(container, run_id)] == ["plan"]
        counters = run["counters"]
        assert counters["iterations"] == 1 and counters["llm_calls"] == 1
        assert counters["tool_calls"] == 0 and counters["tasks_completed"] == 0
        assert counters["approvals_requested"] == 0 and counters["approvals_pending"] == 0
        assert counters["loop_rounds"] == 1 and counters["replans"] == 0
        assert operator.get(f"/api/v1/approvals?run_id={run_id}", headers=headers).json()["items"] == []
        # Solo l'usage della chiamata di pianificazione: nessuna chiamata di task/tool prima di approve
        usage_at_pause = operator.get(f"/api/v1/usage/events?run_id={run_id}", headers=headers).json()[
            "items"
        ]
        assert len(usage_at_pause) == 1

        events = _events(container, run_id)
        types = [event.type for event in events]
        assert types == [
            "run.status",
            "run.status",
            "checkpoint.created",
            "usage.updated",
            "plan.updated",
            "loop.round.started",
            "plan.review.requested",
            "run.status",
        ]
        assert _of_type(events, "plan.review.requested") == [
            {"run_id": run_id, "plan_version": 1, "task_count": 1}
        ]
        paused_status = _of_type(events, "run.status")[-1]
        assert paused_status == {"status": "paused", "previous_status": "running", "reason": "plan_review"}
        assert "plan.task.started" not in types
        with container.db.session() as session:
            audits = list(session.scalars(select(AuditEvent).where(AuditEvent.target_id == run_id)))
        paused_audit = [row for row in audits if row.action == "run.paused"]
        assert len(paused_audit) == 1
        assert paused_audit[0].details["reason"] == "plan_review"
        assert paused_audit[0].details["plan_version"] == 1

        # Resume senza approvazione → 409 invalid_state
        resumed = operator.post(f"/api/v1/runs/{run_id}/resume", headers=headers)
        assert resumed.status_code == 409
        assert resumed.json()["code"] == "invalid_state"
        assert "piano" in resumed.json()["detail"].lower() or "approve" in resumed.json()["detail"].lower()
        # Approvazione con versione sbagliata → 409 plan_version_conflict; versione non valida → 400
        wrong = _approve(operator, headers, run_id, 2)
        assert wrong.status_code == 409
        assert wrong.json()["code"] == "plan_version_conflict"
        assert _approve(operator, headers, run_id, 0).status_code == 400
        assert (
            operator.post(f"/api/v1/runs/{run_id}/plan/approve", json={}, headers=headers).status_code == 400
        )
        assert _approve(operator, headers, run_id, 1, note="ok procedi").status_code == 200

        approved = _approve(operator, headers, run_id, 1)
        # Il run è già stato approvato e in coda/eseguito → secondo approve 409 invalid_state
        assert approved.status_code == 409
        completed = _wait(operator, headers, run_id)
        assert completed["status"] == "completed", completed
        assert completed["pause_reason"] is None
        assert completed["verification"]["status"] == "verified"
        assert completed["plan"]["tasks"][0]["status"] == "done"
        assert [step["type"] for step in completed["steps"]] == ["plan", "llm", "tool", "llm", "verify"]
        counters = completed["counters"]
        assert counters["iterations"] == 4 and counters["tool_calls"] == 1
        assert counters["tasks_completed"] == 1 and counters["llm_calls"] == 4

        events = _events(container, run_id)
        types = [event.type for event in events]
        for expected in ("plan.review.requested", "plan.approved", "plan.task.started", "run.completed"):
            assert expected in types
        approved_events = _of_type(events, "plan.approved")
        assert len(approved_events) == 1
        assert approved_events[0]["run_id"] == run_id and approved_events[0]["plan_version"] == 1
        assert isinstance(approved_events[0]["approved_by"], str) and approved_events[0]["approved_by"]
        assert (
            types.index("plan.review.requested")
            < types.index("plan.approved")
            < types.index("plan.task.started")
        )
        queued_status = [
            event
            for event in events
            if event.type == "run.status" and event.data["reason"] == "plan_approved"
        ]
        assert len(queued_status) == 1 and queued_status[0].data["status"] == "queued"
        # Nessun tool prima dell'approvazione: gli step tool/llm partono dopo l'evento plan.approved
        approved_ts = next(event.ts for event in events if event.type == "plan.approved")
        for row in _db_steps(container, run_id):
            if row.kind in ("tool", "llm", "verify"):
                assert row.started_at is not None and row.started_at >= approved_ts
        with container.db.session() as session:
            approved_audit = list(
                session.scalars(select(AuditEvent).where(AuditEvent.action == "run.plan.approved"))
            )
        assert len(approved_audit) == 1
        assert approved_audit[0].details["plan_version"] == 1
        assert approved_audit[0].details["note"] == "ok procedi"
        assert approved_audit[0].details["approved_by"] == approved_events[0]["approved_by"]


# ===================================================================== PATCH piano
def test_plan_review_patch_plan_then_approve_new_version(tmp_path: Path) -> None:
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
        run_id = _start(operator, headers, project["id"])
        _wait(operator, headers, run_id, target="paused")

        # If-Match mancante → 412 precondition_failed; versione sbagliata → 409 plan_version_conflict
        missing = _patch_plan(operator, headers, run_id, MANUAL_PLAN)
        assert missing.status_code == 412
        assert missing.json()["code"] == "precondition_failed"
        wrong = _patch_plan(operator, headers, run_id, MANUAL_PLAN, if_match='"7"')
        assert wrong.status_code == 409
        assert wrong.json()["code"] == "plan_version_conflict"
        # PATCH con If-Match corrente (con virgolette ETag-style) → 200, versione 2, ancora in pausa
        patched = _patch_plan(
            operator, headers, run_id, MANUAL_PLAN, if_match='"1"', reason="aggiungo due task"
        )
        assert patched.status_code == 200, patched.text
        body = patched.json()
        assert body["status"] == "paused" and body["pause_reason"] == "plan_review"
        assert body["plan_version"] == 2
        plan = body["plan"]
        assert plan["summary"] == "Piano manuale"
        assert [task["id"] for task in plan["tasks"]] == ["m1", "m2"]
        assert [task["status"] for task in plan["tasks"]] == ["pending", "pending"]
        assert plan["tasks"][1]["depends_on"] == ["m1"]
        assert plan["verification_criteria"] == ["entrambi i task eseguiti"]
        assert plan["updated_at"].endswith("Z")
        # L'approvazione con la vecchia versione ora fallisce
        stale = _approve(operator, headers, run_id, 1)
        assert stale.status_code == 409 and stale.json()["code"] == "plan_version_conflict"
        # Evento plan.updated reason manual + audit
        events = _events(container, run_id)
        manual_updates = [data for data in _of_type(events, "plan.updated") if data["reason"] == "manual"]
        assert manual_updates == [
            {
                "run_id": run_id,
                "plan_version": 2,
                "reason": "manual",
                "task_count": 2,
                "summary": "Piano manuale",
            }
        ]
        with container.db.session() as session:
            audits = [
                row
                for row in session.scalars(select(AuditEvent).where(AuditEvent.action == "run.plan.updated"))
                if row.details.get("reason") == "manual"
            ]
        assert len(audits) == 1
        assert audits[0].details["plan_version"] == 2
        assert audits[0].details["note"] == "aggiungo due task"
        assert audits[0].details["source"] == "manual"

        # Approvazione con la nuova versione (senza virgolette: accetta "2" e 2) → esegue il piano nuovo
        approved = _approve(operator, headers, run_id, 2)
        assert approved.status_code == 200, approved.text
        assert approved.json()["status"] == "queued"
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        assert run["plan_version"] == 2
        assert [task["id"] for task in run["plan"]["tasks"]] == ["m1", "m2"]
        assert [task["status"] for task in run["plan"]["tasks"]] == ["done", "done"]
        assert run["verification"]["status"] == "verified"
        assert [step["type"] for step in run["steps"]] == [
            "plan",
            "llm",
            "tool",
            "llm",
            "llm",
            "tool",
            "llm",
            "verify",
        ]
        counters = run["counters"]
        assert counters["iterations"] == 6
        assert counters["llm_calls"] == 6
        assert counters["tool_calls"] == 2
        assert counters["tasks_completed"] == 2
        result_text = run["result"]["text"]
        assert "Primo manuale" in result_text and "Secondo manuale" in result_text
        assert "Verifica (verified)" in result_text
        # PATCH su run terminato → 409 invalid_state
        late = _patch_plan(operator, headers, run_id, MANUAL_PLAN, if_match='"2"')
        assert late.status_code == 409
        assert late.json()["code"] == "invalid_state"

        # Validazione PATCH su un nuovo run in review
        run2 = _start(operator, headers, project["id"])
        _wait(operator, headers, run2, target="paused")
        invalid_cases: list[tuple[dict[str, Any], str]] = [
            ({"plan": {**MANUAL_PLAN, "tasks": []}}, "errors"),
            (
                {
                    "plan": {
                        **MANUAL_PLAN,
                        "tasks": [
                            {"id": "a", "title": "A", "status": "pending"},
                            {"id": "a", "title": "B", "status": "pending"},
                        ],
                    }
                },
                "duplicato",
            ),
            (
                {"plan": {**MANUAL_PLAN, "tasks": [{"id": "a", "title": "A", "status": "strano"}]}},
                "errors",
            ),
            (
                {
                    "plan": {
                        **MANUAL_PLAN,
                        "tasks": [{"id": "a", "title": "A", "status": "pending", "depends_on": ["zzz"]}],
                    }
                },
                "inesistente",
            ),
            (
                {
                    "plan": {
                        **MANUAL_PLAN,
                        "tasks": [{"id": "a", "title": "A", "status": "pending", "depends_on": ["a"]}],
                    }
                },
                "se stesso",
            ),
            (
                {
                    "plan": {
                        **MANUAL_PLAN,
                        "tasks": [{"id": "a", "title": "A", "status": "pending", "risk_class": "R9"}],
                    }
                },
                "risk_class",
            ),
            (
                {
                    "plan": {
                        **MANUAL_PLAN,
                        "tasks": [{"id": "a", "title": "A", "status": "pending", "acceptance": "x"}],
                    }
                },
                "errors",
            ),
        ]
        for payload, needle in invalid_cases:
            response = operator.patch(
                f"/api/v1/runs/{run2}/plan", json=payload, headers={**headers, "If-Match": '"1"'}
            )
            assert response.status_code == 400, (payload, response.text)
            body_err = response.json()
            assert body_err["code"] == "validation_error"
            if needle == "errors":
                assert body_err["errors"]
            else:
                assert needle in body_err["detail"], (needle, body_err["detail"])
        # Il piano non è cambiato dopo i tentativi falliti
        current = operator.get(f"/api/v1/runs/{run2}", headers=headers).json()
        assert current["plan_version"] == 1
        assert [task["id"] for task in current["plan"]["tasks"]] == ["t1"]


def test_plan_patch_forbidden_when_not_in_planning_or_review(tmp_path: Path) -> None:
    with _env(tmp_path) as (_container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            tool_plan=[{"tool": "shell.exec", "arguments": {"argv": ["echo", "pian"]}}],
            final_text="Fatto.",
            plan_json=PLAN_1,
            verify_json=VERIFY_OK,
        )
        # Run senza plan_review: dopo il piano esegue e si ferma sull'approvazione R2 (waiting_approval)
        run_id = _start(operator, headers, project["id"], plan_review=False)
        run = _wait(operator, headers, run_id, target="waiting_approval")
        assert run["status"] == "waiting_approval"
        blocked = _patch_plan(operator, headers, run_id, MANUAL_PLAN, if_match='"1"')
        assert blocked.status_code == 409
        assert blocked.json()["code"] == "invalid_state"


# ===================================================================== cancel durante review
def test_plan_review_cancel_during_review(tmp_path: Path) -> None:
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
        run_id = _start(operator, headers, project["id"])
        _wait(operator, headers, run_id, target="paused")
        cancelled = operator.post(
            f"/api/v1/runs/{run_id}/cancel", json={"reason": "piano non va bene"}, headers=headers
        )
        assert cancelled.status_code == 202, cancelled.text
        assert cancelled.json()["status"] == "cancelled"
        assert cancelled.json()["pause_reason"] is None
        # L'approvazione dopo l'annullamento → 409 invalid_state
        late = _approve(operator, headers, run_id, 1)
        assert late.status_code == 409 and late.json()["code"] == "invalid_state"
        final = operator.get(f"/api/v1/runs/{run_id}", headers=headers).json()
        assert final["status"] == "cancelled"
        assert final["counters"]["tasks_completed"] == 0
        assert [step["type"] for step in final["steps"]] == ["plan"]
        events = _events(container, run_id)
        types = [event.type for event in events]
        assert "plan.approved" not in types
        assert "plan.task.started" not in types
        assert types[-1] == "run.status"
        assert _of_type(events, "run.status")[-1]["status"] == "cancelled"


# ===================================================================== replan automatico
def test_plan_review_round2_replan_automatic_no_new_pause(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            tool_plan=[{"tool": "fs.write", "arguments": {"path": "esito.txt", "content": "fatto\n"}}],
            final_text="Fatto.",
            plan_json=PLAN_1,
            replan_json=PLAN_2,
            verify_json=[VERIFY_FAIL, VERIFY_OK],
        )
        run_id = _start(
            operator,
            headers,
            project["id"],
            budget={"max_loop_rounds": 2, "max_iterations": 14},
        )
        _wait(operator, headers, run_id, target="paused")
        assert _approve(operator, headers, run_id, 1).status_code == 200
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        assert run["plan_version"] == 2
        assert run["plan"]["summary"] == "Piano raffinato"
        assert [task["id"] for task in run["plan"]["tasks"]] == ["t2"]
        assert run["verification"]["status"] == "verified"
        assert run["verification"]["round"] == 2
        counters = run["counters"]
        assert counters["loop_rounds"] == 2
        assert counters["replans"] == 1
        assert counters["tasks_completed"] == 2
        assert counters["iterations"] == 8
        events = _events(container, run_id)
        assert len(_of_type(events, "plan.review.requested")) == 1
        assert len(_of_type(events, "plan.approved")) == 1
        paused_events = [
            event for event in events if event.type == "run.status" and event.data["status"] == "paused"
        ]
        assert len(paused_events) == 1  # solo il round 1 richiede approvazione
        assert [data["reason"] for data in _of_type(events, "plan.updated")] == ["initial", "replan"]
        assert [data["outcome"] for data in _of_type(events, "loop.round.finished")] == [
            "needs_work",
            "verified",
        ]
        assert [data["task_id"] for data in _of_type(events, "plan.task.started")] == ["t1", "t2"]


# ===================================================================== validazione e conversazione
def test_plan_review_validation_and_message_agent(tmp_path: Path) -> None:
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
        # POST /runs: plan_review senza auto_prompt → 400; non booleano → 400; ok → 202
        base = {"task": "Elenca i file", "plan_review": True}
        r_no_auto = operator.post(
            "/api/v1/runs",
            json={"kind": "agent", "project_id": project["id"], "input": base},
            headers=idem_headers(headers),
        )
        assert r_no_auto.status_code == 400
        assert r_no_auto.json()["code"] == "validation_error"
        assert "auto_prompt" in r_no_auto.json()["detail"]
        r_bad_type = operator.post(
            "/api/v1/runs",
            json={
                "kind": "agent",
                "project_id": project["id"],
                "input": {"task": "x", "auto_prompt": True, "plan_review": "yes"},
            },
            headers=idem_headers(headers),
        )
        assert r_bad_type.status_code == 400
        assert "booleano" in r_bad_type.json()["detail"]
        r_ok = operator.post(
            "/api/v1/runs",
            json={
                "kind": "agent",
                "project_id": project["id"],
                "input": {"task": "Elenca i file", "auto_prompt": True, "plan_review": True},
            },
            headers=idem_headers(headers),
        )
        assert r_ok.status_code == 202, r_ok.text
        run_ok = _wait(operator, headers, r_ok.json()["id"], target="paused")
        assert run_ok["status"] == "paused" and run_ok["pause_reason"] == "plan_review"
        assert operator.post(f"/api/v1/runs/{r_ok.json()['id']}/cancel", headers=headers).status_code == 202

        # Conversazione: chat rifiuta plan_review; agent richiede auto_prompt; ok propaga input
        conv_chat = _conv(operator, headers, title="Chat plan")
        denied_chat = _turn(operator, headers, conv_chat["id"], content="ciao", mode="chat", plan_review=True)
        assert denied_chat.status_code == 400
        assert denied_chat.json()["code"] == "validation_error"
        assert 'mode="agent"' in denied_chat.json()["detail"]

        conv_agent = _conv(operator, headers, project_id=project["id"], title="Agent plan")
        denied_agent = _turn(
            operator, headers, conv_agent["id"], content="Elenca i file", mode="agent", plan_review=True
        )
        assert denied_agent.status_code == 400
        assert denied_agent.json()["code"] == "validation_error"
        assert "plan_review" in denied_agent.json()["detail"]
        assert "auto_prompt" in denied_agent.json()["detail"]

        accepted = _turn(
            operator,
            headers,
            conv_agent["id"],
            content="Elenca i file",
            mode="agent",
            auto_prompt=True,
            plan_review=True,
            max_loop_rounds=1,
        )
        assert accepted.status_code == 202, accepted.text
        conv_run_id = accepted.json()["run_id"]
        paused = _wait(operator, headers, conv_run_id, target="paused")
        assert paused["pause_reason"] == "plan_review" and paused["plan_version"] == 1
        with container.db.session() as session:
            row = session.get(Run, conv_run_id)
            assert row is not None
            assert row.input["plan_review"] is True and row.input["auto_prompt"] is True
        # Approvazione da dispositivo operatore (scope write, non admin): consentita
        op_tokens = _pair_operator(admin, operator, headers)
        op_headers = {"Authorization": f"Bearer {op_tokens['access_token']}"}
        approved = _approve(operator, op_headers, conv_run_id, 1, note="ok operatore")
        assert approved.status_code == 200, approved.text
        completed = _wait(operator, op_headers, conv_run_id)
        assert completed["status"] == "completed", completed
        messages = operator.get(
            f"/api/v1/conversations/{conv_agent['id']}/messages", headers=op_headers
        ).json()["items"]
        assert [m["role"] for m in messages] == ["user", "assistant"]
        final_text = messages[1]["content"][-1]["text"]
        assert "Verifica (verified)" in final_text
        assert completed["result"]["text"] == final_text
        # Senza autenticazione → 401
        assert (
            operator.post(f"/api/v1/runs/{conv_run_id}/plan/approve", json={"plan_version": 1}).status_code
            == 401
        )


# ===================================================================== unità validate_manual_plan
def test_validate_manual_plan_unit() -> None:
    plan = validate_manual_plan(MANUAL_PLAN)
    assert plan["summary"] == "Piano manuale"
    assert [t["id"] for t in plan["tasks"]] == ["m1", "m2"]
    assert [t["status"] for t in plan["tasks"]] == ["pending", "pending"]
    assert plan["tasks"][1]["depends_on"] == ["m1"]
    assert plan["updated_at"].endswith("Z")
    # status e order preservati
    custom = {
        "tasks": [
            {"id": "a", "title": "A", "status": "done"},
            {"id": "b", "title": "B", "status": "skipped", "depends_on": ["a"]},
        ]
    }
    parsed = validate_manual_plan(custom)
    assert [t["status"] for t in parsed["tasks"]] == ["done", "skipped"]
    assert parsed["summary"] == "" and parsed["assumptions"] == [] and parsed["verification_criteria"] == []
    assert parsed["tasks"][0]["description"] is None and parsed["tasks"][0]["risk_class"] is None
    bad_cases: list[dict[str, Any]] = [
        {"tasks": []},
        {"tasks": [{"id": "x", "title": "X"}] * 21},
        {"tasks": [{"id": "x", "title": "X"}, {"id": "x", "title": "Y"}]},
        {"tasks": [{"id": "x", "title": "X", "status": "boh"}]},
        {"tasks": [{"id": "", "title": "X"}]},
        {"tasks": [{"id": "x", "title": " "}]},
        {"tasks": [{"id": "x", "title": "X", "acceptance": ["ok", 3]}]},
        {"tasks": [{"id": "x", "title": "X", "depends_on": ["nope"]}]},
        {"tasks": [{"id": "x", "title": "X", "depends_on": ["x"]}]},
        {"tasks": [{"id": "x", "title": "X", "risk_class": "R9"}]},
        {"tasks": [{"id": "x", "title": "X"}], "summary": 5},
        {"tasks": [{"id": "x", "title": "X"}], "assumptions": "no"},
        {"tasks": [{"id": "x", "title": "X"}], "verification_criteria": [1]},
    ]
    for bad in bad_cases:
        try:
            validate_manual_plan(bad)
        except ValueError:
            continue
        raise AssertionError(f"piano invalido accettato: {bad!r}")
    _ = _client_msg  # import condiviso con test_chat
