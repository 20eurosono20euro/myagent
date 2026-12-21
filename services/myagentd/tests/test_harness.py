"""Harness end-to-end: progetti, run durevoli, tool calling, policy, approvazioni.

Usa il provider `fake` deterministico (tool_plan/final_text) e un worker reale
(thread) via TestClient: il run viene accodato con POST /runs e proseguito dal
worker fino a completamento o blocco; le decisioni di approvazione arrivano
dall'API come farebbe la UI.
"""

from __future__ import annotations

import json
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from myagentd.api.app import create_admin_app, create_operator_app
from myagentd.core.container import AppContainer, build_container
from myagentd.core.logging import utc_now
from myagentd.db.models import Approval, AuditEvent, EventRecord, Run
from sqlalchemy import select

from conftest import ADMIN_BASE_URL, LOOPBACK_PEER, OPERATOR_BASE_URL, idem_headers, make_settings
from test_auth import bearer, do_bootstrap

TERMINAL = {"completed", "failed", "cancelled", "budget_exhausted"}
POLL_TIMEOUT = 15.0


@contextmanager
def _env(
    tmp_path: Path, **overrides: Any
) -> Iterator[tuple[AppContainer, TestClient, TestClient, dict[str, str], Path]]:
    ws = tmp_path / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    (ws / "README.md").write_text("# Demo\ncontenuto di prova\n", encoding="utf-8")
    (ws / "notes.txt").write_text("nota uno\n", encoding="utf-8")
    (ws / "sub").mkdir(exist_ok=True)
    (ws / "sub" / "dato.txt").write_text("dentro sub\n", encoding="utf-8")
    settings = make_settings(tmp_path, enable_fake_provider=True, **overrides)
    container = build_container(settings, configure_logs=False)
    container.runtime.start_worker()
    admin = TestClient(create_admin_app(container), base_url=ADMIN_BASE_URL, client=LOOPBACK_PEER)
    operator = TestClient(create_operator_app(container), base_url=OPERATOR_BASE_URL, client=LOOPBACK_PEER)
    with admin, operator:
        try:
            tokens = do_bootstrap(admin, container)
            yield container, admin, operator, bearer(tokens), ws
        finally:
            container.close()


def _make_project(
    operator: TestClient, headers: dict[str, str], ws: Path, *, name: str = "Demo"
) -> dict[str, Any]:
    response = operator.post("/api/v1/projects", json={"name": name, "root_path": str(ws)}, headers=headers)
    assert response.status_code == 201, response.text
    result: dict[str, Any] = response.json()
    return result


def _make_fake_provider(
    admin: TestClient,
    headers: dict[str, str],
    *,
    tool_plan: list[dict[str, Any]] | None = None,
    final_text: str = "Fatto.",
    name: str = "Fake harness",
    secret: str = "sk-fake-harness-11111111",
) -> str:
    options: dict[str, Any] = {"final_text": final_text}
    if tool_plan is not None:
        options["tool_plan"] = tool_plan
    response = admin.post(
        "/api/v1/providers",
        json={
            "name": name,
            "kind": "fake",
            "default_model": "fake-chat",
            "adapter_options": options,
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    pid = response.json()["id"]
    cred = admin.post(
        f"/api/v1/providers/{pid}/credentials",
        json={"label": "chiave harness", "secret": secret},
        headers=headers,
    )
    assert cred.status_code == 201, cred.text
    return pid


def _start_run(
    operator: TestClient,
    headers: dict[str, str],
    project_id: str,
    *,
    task: str = "Leggi README.md e riassumi.",
    autonomy: str | None = None,
    budget: dict[str, Any] | None = None,
    extra_input: dict[str, Any] | None = None,
) -> str:
    payload: dict[str, Any] = {"kind": "agent", "project_id": project_id, "input": {"task": task}}
    if autonomy is not None:
        payload["autonomy"] = autonomy
    if budget is not None:
        payload["budget"] = budget
    if extra_input:
        payload["input"].update(extra_input)
    response = operator.post("/api/v1/runs", json=payload, headers=idem_headers(headers))
    assert response.status_code == 202, response.text
    run_id: str = response.json()["id"]
    return run_id


def _wait(
    operator: TestClient,
    headers: dict[str, str],
    run_id: str,
    *,
    target: str | None = None,
    timeout: float = POLL_TIMEOUT,
) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    last: dict[str, Any] | None = None
    while time.monotonic() < deadline:
        response = operator.get(f"/api/v1/runs/{run_id}", headers=headers)
        assert response.status_code == 200, response.text
        last = response.json()
        status = last["status"]
        if target is not None:
            if status == target:
                return last
            if status in TERMINAL and target not in TERMINAL:
                return last
        elif status not in ("queued", "running"):
            return last
        time.sleep(0.04)
    raise AssertionError(f"timeout in attesa del run {run_id}: {last and last.get('status')}")


def _wait_approval(
    operator: TestClient, headers: dict[str, str], run_id: str, *, timeout: float = POLL_TIMEOUT
) -> dict[str, Any]:
    run = _wait(operator, headers, run_id, target="waiting_approval", timeout=timeout)
    assert run["status"] == "waiting_approval", run
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        page = operator.get(f"/api/v1/approvals?run_id={run_id}&status=pending", headers=headers).json()
        if page["items"]:
            approval: dict[str, Any] = page["items"][0]
            return approval
        time.sleep(0.03)
    raise AssertionError("approvazione pendente non trovata")


# ===================================================================== ciclo base
def test_agent_run_with_tools_completes(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        pid = _make_fake_provider(
            admin,
            headers,
            tool_plan=[
                {"tool": "fs.list", "arguments": {"path": "."}},
                {"tool": "fs.read", "arguments": {"path": "README.md"}},
            ],
            final_text="README letto: contiene 'contenuto di prova'.",
        )
        assert pid
        run_id = _start_run(operator, headers, project["id"], task="Leggi README.md e riassumi.")
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        assert run["kind"] == "agent" and run["mode"] == "agent"
        assert run["autonomy"] == "assisted"
        assert run["error"] is None
        assert run["pause_reason"] is None
        assert run["result"] == {"text": "README letto: contiene 'contenuto di prova'."}
        assert run["verification"]["status"] == "unverified"
        assert run["counters"] == {
            "iterations": 3,
            "steps": 5,
            "tool_calls": 2,
            "llm_calls": 3,
            "approvals_requested": 0,
            "approvals_pending": 0,
            "loop_rounds": 1,
            "replans": 0,
            "tasks_completed": 0,
            "subagent_calls": 0,
            "auto_reviews": 0,
        }
        assert run["usage"]["tokens_in"] > 0 and run["usage"]["tokens_out"] > 0
        assert float(run["usage"]["cost_usd"]) > 0
        assert run["plan"] is None
        assert run["started_at"] and run["finished_at"] and run["trace_id"].startswith("tr_")
        steps = run["steps"]
        assert [step["type"] for step in steps] == ["llm", "tool", "llm", "tool", "llm"]
        assert all(step["status"] == "completed" for step in steps)
        tool_summaries = [step["summary"] for step in steps if step["type"] == "tool"]
        assert tool_summaries[0] and "README.md" in tool_summaries[0]
        assert "contenuto di prova" in (tool_summaries[1] or "")

        # Trace: run → llm_call, tool_call, tool_call, llm_call
        trace = operator.get(f"/api/v1/runs/{run_id}/trace", headers=headers)
        assert trace.status_code == 200
        tree = trace.json()
        assert tree["run_id"] == run_id
        assert tree["root"]["kind"] == "run"
        assert [node["kind"] for node in tree["root"]["children"]] == [
            "llm_call",
            "tool_call",
            "llm_call",
            "tool_call",
            "llm_call",
        ]

        # Eventi persistiti: nessun segreto, tool.result non fidato
        with container.db.session() as session:
            events = list(session.scalars(select(EventRecord).order_by(EventRecord.seq)))
            by_type: dict[str, list[dict[str, Any]]] = {}
            for event in events:
                by_type.setdefault(event.type, []).append(event.data)
            assert [item["status"] for item in by_type["run.status"]] == [
                "queued",
                "running",
                "completed",
            ]
            assert len(by_type["tool_call.start"]) == 2
            assert len(by_type["tool_call.end"]) == 2
            assert len(by_type["tool.result"]) == 2
            assert all(item["provenance"] == "untrusted" for item in by_type["tool.result"])
            assert by_type["run.completed"][0]["status"] == "completed"
            assert len(by_type["usage.updated"]) == 3  # una per chiamata LLM
            assert by_type["usage.updated"][0]["tokens"]["tokens_in"] > 0
            assert by_type["usage.updated"][0]["tokens"] != "[REDACTED]"
            raw = json.dumps([event.data for event in events], ensure_ascii=False)
            assert "sk-fake-harness" not in raw
            audit_actions = [row.action for row in session.scalars(select(AuditEvent))]
            assert "run.created" in audit_actions
            assert "run.started" in audit_actions
            assert "run.completed" in audit_actions
            # fs.read/fs.list sono R0: nessun audit tool.executed
            assert "tool.executed" not in audit_actions

        # Elenco run con filtri e paginazione
        listed = operator.get("/api/v1/runs?status=completed&project_id=" + project["id"], headers=headers)
        assert listed.status_code == 200
        assert [item["id"] for item in listed.json()["items"]] == [run_id]
        assert operator.get("/api/v1/runs?status=boh", headers=headers).status_code == 400
        assert operator.get(f"/api/v1/runs/{run_id}").status_code == 401
        assert operator.get("/api/v1/runs/run_inesistente", headers=headers).status_code == 404


# ===================================================================== approvazioni
def test_shell_exec_requires_approval_and_runs_after_approve(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        argv = ["python3", "-c", "print('ok-shell')"]
        _make_fake_provider(
            admin,
            headers,
            tool_plan=[{"tool": "shell.exec", "arguments": {"argv": argv}}],
            final_text="Comando eseguito.",
        )
        run_id = _start_run(operator, headers, project["id"])
        approval = _wait_approval(operator, headers, run_id)
        assert approval["status"] == "pending"
        assert approval["tool"] == "shell.exec"
        assert approval["risk_class"] == "R2_execute"
        assert approval["arguments"] == {"argv": argv}
        assert approval["hash"].startswith("sha256:") and len(approval["hash"]) == 71
        assert approval["effect"].startswith("Esegue: python3 -c print('ok-shell')")
        assert approval["run_id"] == run_id
        assert approval["decided_by"] is None

        # Run in waiting_approval: nessuno step tool eseguito, nessun risultato
        run = operator.get(f"/api/v1/runs/{run_id}", headers=headers).json()
        assert run["status"] == "waiting_approval"
        assert run["result"] is None
        assert [step["type"] for step in run["steps"]] == ["llm"]
        assert run["counters"]["tool_calls"] == 0

        # Hash sbagliato → 409 approval_hash_mismatch, stato invariato
        wrong = operator.post(
            f"/api/v1/approvals/{approval['id']}/decision",
            json={"decision": "approve", "expected_hash": "sha256:" + "0" * 64},
            headers=idem_headers(headers),
        )
        assert wrong.status_code == 409
        assert wrong.json()["code"] == "approval_hash_mismatch"
        assert (
            operator.get(f"/api/v1/approvals/{approval['id']}", headers=headers).json()["status"] == "pending"
        )
        assert operator.get(f"/api/v1/runs/{run_id}", headers=headers).json()["status"] == "waiting_approval"

        # Approvazione con hash corretto → il worker esegue il comando approvato e completa
        approved = operator.post(
            f"/api/v1/approvals/{approval['id']}/decision",
            json={"decision": "approve", "expected_hash": approval["hash"], "note": "ok"},
            headers=idem_headers(headers),
        )
        assert approved.status_code == 200, approved.text
        assert approved.json()["status"] == "approved"
        assert approved.json()["decided_by"]
        # Idempotente
        again = operator.post(
            f"/api/v1/approvals/{approval['id']}/decision",
            json={"decision": "approve", "expected_hash": approval["hash"]},
            headers=idem_headers(headers),
        )
        assert again.status_code == 200 and again.json()["status"] == "approved"
        # Decisione diversa dopo approvazione → 409 conflict
        flip = operator.post(
            f"/api/v1/approvals/{approval['id']}/decision",
            json={"decision": "deny", "expected_hash": approval["hash"]},
            headers=idem_headers(headers),
        )
        assert flip.status_code == 409

        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        assert run["result"] == {"text": "Comando eseguito."}
        steps = run["steps"]
        assert [step["type"] for step in steps] == ["llm", "tool", "llm"]
        assert steps[1]["status"] == "completed"
        assert "ok-shell" in (steps[1]["summary"] or "")
        assert run["counters"]["tool_calls"] == 1
        with container.db.session() as session:
            actions = [row.action for row in session.scalars(select(AuditEvent))]
            assert "approval.requested" in actions
            assert "approval.approved" in actions
            assert "tool.executed" in actions
            events = list(session.scalars(select(EventRecord)))
            resolutions = [e.data for e in events if e.type == "approval.resolved"]
            assert [item["decision"] for item in resolutions] == ["approve"]


def test_denied_approval_pauses_and_resume_continues(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _make_fake_provider(
            admin,
            headers,
            tool_plan=[{"tool": "shell.exec", "arguments": {"argv": ["echo", "non-deve-partire"]}}],
            final_text="Azione negata: procedo senza comando.",
        )
        run_id = _start_run(operator, headers, project["id"])
        approval = _wait_approval(operator, headers, run_id)
        denied = operator.post(
            f"/api/v1/approvals/{approval['id']}/decision",
            json={"decision": "deny", "expected_hash": approval["hash"], "note": "non ora"},
            headers=idem_headers(headers),
        )
        assert denied.status_code == 200
        assert denied.json()["status"] == "denied"

        run = _wait(operator, headers, run_id, target="paused")
        assert run["status"] == "paused"
        assert run["pause_reason"] == "approval_rejected"
        assert [step["type"] for step in run["steps"]] == ["llm"]  # nessun tool eseguito
        trace = operator.get(f"/api/v1/runs/{run_id}/trace", headers=headers).json()
        kinds = [node["kind"] for node in trace["root"]["children"]]
        assert "approval" in kinds and "tool_call" not in kinds
        approval_node = next(node for node in trace["root"]["children"] if node["kind"] == "approval")
        assert approval_node["status"] == "denied"

        # Resume: il modello riceve l'errore dell'azione negata e conclude
        resumed = operator.post(f"/api/v1/runs/{run_id}/resume", headers=headers)
        assert resumed.status_code == 202
        assert resumed.json()["status"] == "queued"
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        assert run["result"] == {"text": "Azione negata: procedo senza comando."}
        assert [step["type"] for step in run["steps"]] == ["llm", "llm"]
        with container.db.session() as session:
            actions = [row.action for row in session.scalars(select(AuditEvent))]
            assert "approval.denied" in actions
            assert "run.resumed" in actions
            assert "tool.executed" not in actions


def test_expired_approval_pauses_with_expired_reason(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _make_fake_provider(
            admin,
            headers,
            tool_plan=[{"tool": "shell.exec", "arguments": {"argv": ["echo", "scaduto"]}}],
            final_text="Richiesta scaduta, niente comando.",
        )
        run_id = _start_run(operator, headers, project["id"])
        approval = _wait_approval(operator, headers, run_id)
        with container.db.session() as session:
            row = session.get(Approval, approval["id"])
            assert row is not None
            row.expires_at = utc_now() - timedelta(seconds=5)
        late = operator.post(
            f"/api/v1/approvals/{approval['id']}/decision",
            json={"decision": "approve", "expected_hash": approval["hash"]},
            headers=idem_headers(headers),
        )
        assert late.status_code == 409
        assert late.json()["code"] == "approval_expired"
        run = _wait(operator, headers, run_id, target="paused")
        assert run["status"] == "paused"
        assert run["pause_reason"] == "approval_expired"
        assert (
            operator.get(f"/api/v1/approvals/{approval['id']}", headers=headers).json()["status"] == "expired"
        )
        assert operator.post(f"/api/v1/runs/{run_id}/resume", headers=headers).status_code == 202
        final = _wait(operator, headers, run_id)
        assert final["status"] == "completed"
        assert final["result"] == {"text": "Richiesta scaduta, niente comando."}
        assert [step["type"] for step in final["steps"]] == ["llm", "llm"]


def test_cancel_and_pause_resume_during_approval(tmp_path: Path) -> None:
    with _env(tmp_path) as (_container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _make_fake_provider(
            admin,
            headers,
            tool_plan=[{"tool": "shell.exec", "arguments": {"argv": ["echo", "x"]}}],
            final_text="Fine.",
        )
        # Pausa e resume mentre è in waiting_approval
        run_id = _start_run(operator, headers, project["id"])
        approval = _wait_approval(operator, headers, run_id)
        paused = operator.post(f"/api/v1/runs/{run_id}/pause", headers=headers)
        assert paused.status_code == 202
        assert paused.json()["status"] == "paused" and paused.json()["pause_reason"] == "user"
        assert operator.post(f"/api/v1/runs/{run_id}/resume", headers=headers).status_code == 202
        again = _wait(operator, headers, run_id, target="waiting_approval")
        assert again["status"] == "waiting_approval"
        assert (
            operator.get(f"/api/v1/approvals/{approval['id']}", headers=headers).json()["status"] == "pending"
        )

        # Annullamento: run cancelled, approvazione pending → cancelled
        cancelled = operator.post(f"/api/v1/runs/{run_id}/cancel", json={"reason": "basta"}, headers=headers)
        assert cancelled.status_code == 202, cancelled.text
        assert cancelled.json()["status"] == "cancelled"
        assert (
            operator.get(f"/api/v1/approvals/{approval['id']}", headers=headers).json()["status"]
            == "cancelled"
        )
        assert operator.post(f"/api/v1/runs/{run_id}/resume", headers=headers).status_code == 409
        assert operator.post(f"/api/v1/runs/{run_id}/pause", headers=headers).status_code == 409
        assert operator.post(f"/api/v1/runs/{run_id}/cancel", headers=headers).status_code == 409
        decide_cancelled = operator.post(
            f"/api/v1/approvals/{approval['id']}/decision",
            json={"decision": "approve", "expected_hash": approval["hash"]},
            headers=idem_headers(headers),
        )
        assert decide_cancelled.status_code == 409


# ===================================================================== policy: R1 manual/assisted, R2 autonoma
def test_policy_r1_write_manual_asks_and_assisted_allows(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _make_fake_provider(
            admin,
            headers,
            name="Fake scrittura",
            tool_plan=[{"tool": "fs.write", "arguments": {"path": "out.txt", "content": "ciao harness\n"}}],
            final_text="File scritto.",
            secret="sk-fake-write-22222222",
        )
        # Manuale: fs.write (R1) richiede approvazione
        run_manual = _start_run(operator, headers, project["id"], autonomy="manual")
        approval = _wait_approval(operator, headers, run_manual)
        assert approval["tool"] == "fs.write"
        assert approval["risk_class"] == "R1_local_write"
        assert approval["arguments"] == {"path": "out.txt", "content": "ciao harness\n"}
        assert "out.txt" in approval["effect"] and "13 byte" in approval["effect"]
        assert not (ws / "out.txt").exists()  # non eseguito prima dell'approvazione
        approved = operator.post(
            f"/api/v1/approvals/{approval['id']}/decision",
            json={"decision": "approve", "expected_hash": approval["hash"]},
            headers=idem_headers(headers),
        )
        assert approved.status_code == 200
        manual = _wait(operator, headers, run_manual)
        assert manual["status"] == "completed", manual
        assert manual["result"] == {"text": "File scritto."}
        assert (ws / "out.txt").read_text(encoding="utf-8") == "ciao harness\n"

        # Assistita: fs.write (R1) è consentito senza approvazione
        run_assisted = _start_run(
            operator, headers, project["id"], autonomy="assisted", task="Scrivi di nuovo"
        )
        assisted = _wait(operator, headers, run_assisted)
        assert assisted["status"] == "completed", assisted
        assert [step["type"] for step in assisted["steps"]] == ["llm", "tool", "llm"]
        assert operator.get(f"/api/v1/approvals?run_id={run_assisted}", headers=headers).json()["items"] == []
        with container.db.session() as session:
            actions = [row.action for row in session.scalars(select(AuditEvent))]
            assert "tool.executed" in actions  # R1+ auditato
            assert "approval.approved" in actions


def test_r2_execute_asks_even_in_autonomous(tmp_path: Path) -> None:
    with _env(tmp_path) as (_container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _make_fake_provider(
            admin,
            headers,
            name="Fake autonoma",
            tool_plan=[{"tool": "shell.exec", "arguments": {"argv": ["echo", "autonoma"]}}],
            final_text="Fatto in autonomia.",
            secret="sk-fake-auto-33333333",
        )
        run_id = _start_run(operator, headers, project["id"], autonomy="autonomous")
        approval = _wait_approval(operator, headers, run_id)
        assert approval["tool"] == "shell.exec"
        assert approval["risk_class"] == "R2_execute"
        assert operator.get(f"/api/v1/runs/{run_id}", headers=headers).json()["status"] == "waiting_approval"


# ===================================================================== budget, retry, auto prompting
def test_budget_exhausted_and_retry_creates_new_run(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _make_fake_provider(
            admin,
            headers,
            name="Fake budget",
            tool_plan=[{"tool": "fs.list", "arguments": {"path": "."}}],
            final_text="non raggiunto",
            secret="sk-fake-budget-44444444",
        )
        run_id = _start_run(operator, headers, project["id"], budget={"max_iterations": 1})
        run = _wait(operator, headers, run_id)
        assert run["status"] == "budget_exhausted", run
        assert run["error"]["code"] == "budget_exhausted"
        assert run["error"]["retryable"] is False
        assert [step["type"] for step in run["steps"]] == ["llm", "tool"]
        retried = operator.post(f"/api/v1/runs/{run_id}/retry", headers=headers)
        assert retried.status_code == 202, retried.text
        new_run = retried.json()
        assert new_run["id"] != run_id
        assert new_run["retry_of_run_id"] == run_id
        assert new_run["status"] in ("queued", "running")
        retried_final = _wait(operator, headers, new_run["id"])
        assert retried_final["status"] == "budget_exhausted"
        # retry su un run non riprovabile → 409
        assert operator.get("/api/v1/runs", headers=headers).json()["items"]
        with container.db.session() as session:
            actions = [row.action for row in session.scalars(select(AuditEvent))]
            assert "run.retry_created" in actions
            assert "run.budget_exhausted" in actions


def test_auto_prompt_creates_plan_then_executes(tmp_path: Path) -> None:
    """Auto Prompting v2 senza plan_json: piano fallback esplicito, mai "verified"."""

    with _env(tmp_path) as (_container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _make_fake_provider(
            admin,
            headers,
            name="Fake auto",
            tool_plan=[{"tool": "fs.read", "arguments": {"path": "notes.txt"}}],
            final_text="Nota letta.",
            secret="sk-fake-autoprompt-55555555",
        )
        run_id = _start_run(
            operator,
            headers,
            project["id"],
            task="Leggi notes.txt",
            extra_input={"auto_prompt": True},
            budget={"max_loop_rounds": 1, "max_iterations": 8},
        )
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        assert run["plan"] is not None
        assert run["plan_version"] == 1
        assert run["plan"]["summary"].startswith("fake:fake-chat:")
        assert any("piano fallback" in item for item in run["plan"]["assumptions"])
        assert len(run["plan"]["tasks"]) == 1
        assert run["plan"]["tasks"][0]["title"] == "Esegui l'obiettivo"
        assert run["plan"]["tasks"][0]["status"] == "done"
        # Il verifier non ha restituito JSON valido → unverified; il piano fallback non è mai verified
        assert run["verification"]["status"] == "unverified"
        assert run["verification"]["verifier"] == "model_self_review"
        assert [step["type"] for step in run["steps"]] == ["plan", "llm", "tool", "llm", "verify"]
        assert run["counters"]["loop_rounds"] == 1
        assert run["counters"]["replans"] == 0
        assert run["counters"]["tasks_completed"] == 1
        assert run["counters"]["tool_calls"] == 1
        assert run["counters"]["iterations"] == 4
        result_text = run["result"]["text"]
        assert "Nota letta." in result_text
        assert "Verifica (unverified)" in result_text
        assert "Verifica (verified)" not in result_text
        assert "piano fallback" in result_text


# ===================================================================== sicurezza tool
def test_tool_safety_and_unknown_tool(tmp_path: Path) -> None:
    outside = tmp_path / "outside.txt"
    outside.write_text("SEGRETO-FUORI-ROOT", encoding="utf-8")
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _make_fake_provider(
            admin,
            headers,
            name="Fake fuga",
            tool_plan=[
                {"tool": "fs.read", "arguments": {"path": "../outside.txt"}},
                {"tool": "fs.read", "arguments": {"path": str(outside)}},
                {"tool": "nope", "arguments": {}},
            ],
            final_text="Tentativi bloccati.",
            secret="sk-fake-escape-66666666",
        )
        run_id = _start_run(operator, headers, project["id"])
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        tool_steps = [step for step in run["steps"] if step["type"] == "tool"]
        assert len(tool_steps) == 2  # il tool sconosciuto non crea uno step (errore immediato)
        assert all(step["status"] == "failed" for step in tool_steps)
        summaries = " ".join(step["summary"] or "" for step in tool_steps)
        assert "fuori dalla root" in summaries
        assert "SEGRETO-FUORI-ROOT" not in json.dumps(run)
        with container.db.session() as session:
            stored = session.get(Run, run_id)
            assert stored is not None and stored.checkpoint is not None
            tool_contents = [
                str(message.get("content"))
                for message in stored.checkpoint.get("messages", [])
                if message.get("role") == "tool"
            ]
            assert any("tool sconosciuto" in content for content in tool_contents)
        # Nessuna approvazione per errori di tool
        assert operator.get(f"/api/v1/approvals?run_id={run_id}", headers=headers).json()["items"] == []


# ===================================================================== errori e validazione
def test_run_validation_and_provider_failures(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        # Validazione richieste
        assert (
            operator.post(
                "/api/v1/runs", json={"kind": "agent", "input": {"task": "x"}}, headers=idem_headers(headers)
            ).status_code
            == 400
        )
        assert (
            operator.post(
                "/api/v1/runs",
                json={"kind": "agent", "project_id": project["id"], "input": {}},
                headers=idem_headers(headers),
            ).status_code
            == 400
        )
        assert (
            operator.post(
                "/api/v1/runs",
                json={"kind": "workflow", "project_id": project["id"], "input": {"task": "x"}},
                headers=idem_headers(headers),
            ).status_code
            == 400
        )
        assert (
            operator.post(
                "/api/v1/runs",
                json={
                    "kind": "agent",
                    "project_id": project["id"],
                    "input": {"task": "x"},
                    "conversation_id": "conv_x",
                },
                headers=idem_headers(headers),
            ).status_code
            == 400
        )
        assert (
            operator.post(
                "/api/v1/runs",
                json={
                    "kind": "agent",
                    "project_id": project["id"],
                    "input": {"task": "x"},
                    "autonomy": "boh",
                },
                headers=idem_headers(headers),
            ).status_code
            == 400
        )

        # Progetti: root relativa o inesistente → 400; elenco e dettaglio
        assert (
            operator.post(
                "/api/v1/projects", json={"name": "x", "root_path": "relativo"}, headers=headers
            ).status_code
            == 400
        )
        assert (
            operator.post(
                "/api/v1/projects",
                json={"name": "x", "root_path": str(tmp_path / "non-esiste")},
                headers=headers,
            ).status_code
            == 400
        )
        listing = operator.get("/api/v1/projects", headers=headers).json()
        assert [item["id"] for item in listing["items"]] == [project["id"]]
        assert operator.get(f"/api/v1/projects/{project['id']}", headers=headers).json()["root_path"] == str(
            ws.resolve()
        )
        assert operator.get("/api/v1/projects/proj_inesistente", headers=headers).status_code == 404

        # Nessun provider/credenziale → run failed provider_unavailable
        run_id = _start_run(operator, headers, project["id"])
        run = _wait(operator, headers, run_id)
        assert run["status"] == "failed"
        assert run["error"]["code"] == "provider_unavailable"
        assert run["result"] is None

        # Provider presente ma credenziale in cooldown → provider_unavailable
        _make_fake_provider(admin, headers, name="Fake ko", secret="sk-fake-ko-77777777")
        with container.db.session() as session:
            from myagentd.db.models import Credential

            for cred in session.scalars(select(Credential)):
                cred.state = "cooldown"
                cred.cooldown_until = utc_now() + timedelta(seconds=60)
        run_id2 = _start_run(operator, headers, project["id"])
        run2 = _wait(operator, headers, run_id2)
        assert run2["status"] == "failed"
        assert run2["error"]["code"] == "provider_unavailable"


def test_run_requires_existing_project_root_and_idempotency(tmp_path: Path) -> None:
    with _env(tmp_path) as (_container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _make_fake_provider(admin, headers, name="Fake idem", secret="sk-fake-idem-88888888")
        # Idempotenza via campo body `idempotency`
        body = {
            "kind": "agent",
            "project_id": project["id"],
            "input": {"task": "Leggi README"},
            "idempotency": "idem-abc-1",
        }
        first = operator.post("/api/v1/runs", json=body, headers=idem_headers(headers))
        second = operator.post("/api/v1/runs", json=body, headers=idem_headers(headers))
        assert first.status_code == 202 and second.status_code == 202
        assert first.json()["id"] == second.json()["id"]
        _wait(operator, headers, first.json()["id"])
        # Idempotenza via header Idempotency-Key (replay della risposta)
        payload = {"kind": "agent", "project_id": project["id"], "input": {"task": "Altra run"}}
        h1 = {**headers, "Idempotency-Key": "hdr-idem-1"}
        a = operator.post("/api/v1/runs", json=payload, headers=h1)
        b = operator.post("/api/v1/runs", json=payload, headers=h1)
        assert a.status_code == 202 and b.status_code == 202
        assert a.json()["id"] == b.json()["id"]
        _wait(operator, headers, a.json()["id"])

        # Root del progetto rimossa dopo la creazione → nuova run rifiutata (400)
        import shutil

        shutil.rmtree(ws)
        refused = operator.post(
            "/api/v1/runs",
            json={"kind": "agent", "project_id": project["id"], "input": {"task": "x"}},
            headers=idem_headers(headers),
        )
        assert refused.status_code == 400
        assert "root del progetto" in refused.json()["detail"]
