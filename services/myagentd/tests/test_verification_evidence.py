"""Verifier con evidenze reali: file (checkpoint), comandi shell, reviewer."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from myagentd.core.container import AppContainer
from myagentd.db.models import EventRecord
from myagentd.runtime.autoprompt import (
    apply_evidence_rules,
    build_final_text,
    parse_verification,
    verifier_messages,
)
from sqlalchemy import select

from conftest import idem_headers
from test_auto_prompt import PLAN_1, PLAN_2, VERIFY_FAIL, VERIFY_OK
from test_harness import _env, _make_project, _start_run, _wait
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


def _approve_pending(operator: TestClient, headers: dict[str, str], run_id: str) -> None:
    approvals = operator.get(f"/api/v1/approvals?run_id={run_id}&status=pending", headers=headers).json()[
        "items"
    ]
    assert len(approvals) == 1, approvals
    approval = approvals[0]
    response = operator.post(
        f"/api/v1/approvals/{approval['id']}/decision",
        json={"decision": "approve", "expected_hash": approval["hash"]},
        headers=idem_headers(headers),
    )
    assert response.status_code == 200, response.text


def _auto_run(
    operator: TestClient,
    headers: dict[str, str],
    project_id: str,
    *,
    budget: dict[str, Any] | None = None,
) -> str:
    return _start_run(
        operator,
        headers,
        project_id,
        task="Lavora sul progetto",
        autonomy="assisted",
        extra_input={"auto_prompt": True},
        budget=budget if budget is not None else {"max_loop_rounds": 1, "max_iterations": 8},
    )


# ===================================================================== evidenze file
def test_verified_requires_real_evidence_file_from_checkpoints(tmp_path: Path) -> None:
    # Senza evidenze reali (solo fs.list, R0) il verifier NON può dichiarare verified
    with _env(tmp_path / "r0", **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name="Fake r0 only",
            plan_json=PLAN_1,
            verify_json=VERIFY_OK,
            tool_plan=[{"tool": "fs.list", "arguments": {"path": "."}}],
            final_text="Elenco fatto.",
            secret="sk-fake-r0-only",
        )
        run_id = _auto_run(operator, headers, project["id"])
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        verification = run["verification"]
        assert verification["status"] == "unverified"
        assert verification["status"] != "verified"
        assert [item["kind"] for item in verification["evidence"]] == ["reviewer"]
        assert verification["evidence"][0] == {
            "kind": "reviewer",
            "summary": "README letto davvero",
            "passed": True,
            "reference": None,
            "artifact_id": None,
        }
        assert "nessuna evidenza reale passed=true" in verification["summary"]
        assert "Verifica (unverified)" in run["result"]["text"]
        assert "Evidenze: 1/1 passed (verifier: model_self_review; reali: 0/0)." in run["result"]["text"]
        events = _events(container, run_id)
        assert _of_type(events, "verification.updated") == [
            {
                "run_id": run_id,
                "status": "unverified",
                "evidence_count": 1,
                "verifier": "model_self_review",
                "round": 1,
            }
        ]
        assert [data["outcome"] for data in _of_type(events, "loop.round.finished")] == ["needs_work"]
    # Con un file creato (fs.write) il checkpoint produce evidenza reale → verified
    with _env(tmp_path / "file", **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name="Fake file evidence",
            plan_json=PLAN_1,
            verify_json=VERIFY_OK,
            tool_plan=[{"tool": "fs.write", "arguments": {"path": "esito.txt", "content": "fatto\n"}}],
            final_text="Scritto esito.txt.",
            secret="sk-fake-file-evidence",
        )
        run_id = _auto_run(operator, headers, project["id"])
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        verification = run["verification"]
        assert verification["status"] == "verified"
        evidence = verification["evidence"]
        assert [item["kind"] for item in evidence] == ["file", "reviewer"]
        real = evidence[0]
        assert real["reference"] == "esito.txt"
        assert real["passed"] is True
        assert real["artifact_id"] is None
        assert real["summary"].startswith("File added: esito.txt")
        assert "verifier" in verification and verification["verifier"] == "model_self_review"
        assert "Verifica (verified): tutto ok" in run["result"]["text"]
        assert "Evidenze: 2/2 passed (verifier: model_self_review; reali: 1/1)." in run["result"]["text"]
        events = _events(container, run_id)
        assert _of_type(events, "verification.updated")[0]["evidence_count"] == 2
        assert [data["outcome"] for data in _of_type(events, "loop.round.finished")] == ["verified"]


def test_checkpoints_disabled_means_no_file_evidence(tmp_path: Path) -> None:
    with _env(tmp_path, workspace_checkpoints_enabled=False, **TIMING) as (
        _container,
        admin,
        operator,
        headers,
        ws,
    ):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name="Fake no checkpoints",
            plan_json=PLAN_1,
            verify_json=VERIFY_OK,
            tool_plan=[{"tool": "fs.write", "arguments": {"path": "esito.txt", "content": "fatto\n"}}],
            final_text="Scritto.",
            secret="sk-fake-no-checkpoints",
        )
        run_id = _auto_run(operator, headers, project["id"])
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        # Nessun checkpoint → nessuna evidenza reale: il verifier non può dichiarare verified
        verification = run["verification"]
        assert verification["status"] == "unverified"
        assert [item["kind"] for item in verification["evidence"]] == ["reviewer"]
        assert "nessuna evidenza reale" in verification["summary"]
        assert operator.get(f"/api/v1/runs/{run_id}/checkpoints", headers=headers).json()["items"] == []


# ===================================================================== evidenze comando
def test_command_evidence_success_and_failed_overrides_model_verified(tmp_path: Path) -> None:
    # Comando riuscito (exit 0) → evidenza reale passed=true → verified
    with _env(tmp_path / "ok", **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name="Fake command ok",
            plan_json=PLAN_1,
            verify_json=VERIFY_OK,
            tool_plan=[{"tool": "shell.exec", "arguments": {"argv": ["sh", "-c", "echo ok"]}}],
            final_text="Comando ok.",
            secret="sk-fake-command-ok",
        )
        run_id = _auto_run(operator, headers, project["id"])
        paused = _wait(operator, headers, run_id, target="waiting_approval")
        assert paused["status"] == "waiting_approval"
        _approve_pending(operator, headers, run_id)
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        verification = run["verification"]
        assert verification["status"] == "verified"
        evidence = verification["evidence"]
        assert [item["kind"] for item in evidence] == ["command", "reviewer"]
        command = evidence[0]
        assert command["passed"] is True
        assert command["reference"] == "sh -c echo ok"
        assert command["summary"].startswith("Comando riuscito (exit 0): sh -c echo ok")
    # Comando fallito (exit 3): il verdetto "verified" del modello viene sovrascritto
    with _env(tmp_path / "fail", **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name="Fake command fail",
            plan_json=PLAN_1,
            verify_json=VERIFY_OK,
            tool_plan=[{"tool": "shell.exec", "arguments": {"argv": ["sh", "-c", "exit 3"]}}],
            final_text="Comando fallito.",
            secret="sk-fake-command-fail",
        )
        run_id = _auto_run(operator, headers, project["id"])
        _wait(operator, headers, run_id, target="waiting_approval")
        _approve_pending(operator, headers, run_id)
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        assert run["error"] is None
        verification = run["verification"]
        assert verification["status"] == "failed"
        assert verification["status"] != "verified"
        assert verification["summary"].startswith("Evidenza reale fallita:")
        assert "Comando fallito" in verification["summary"]
        assert verification["feedback"] is not None
        assert "evidenze reali fallite" in verification["feedback"].lower()
        evidence = verification["evidence"]
        assert [item["kind"] for item in evidence] == ["command", "reviewer"]
        assert evidence[0]["passed"] is False
        assert evidence[1]["passed"] is True  # il modello diceva sì, ma non prevale
        assert "Verifica (failed)" in run["result"]["text"]
        assert "Feedback aperto:" in run["result"]["text"]
        events = _events(container, run_id)
        assert [data["outcome"] for data in _of_type(events, "loop.round.finished")] == ["needs_work"]


# ===================================================================== round scoping dei comandi + file cumulativi
def test_command_evidence_is_round_scoped_and_file_evidence_cumulative(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name="Fake round scope",
            plan_json=PLAN_1,
            replan_json=PLAN_2,
            verify_json=[VERIFY_FAIL, VERIFY_OK],
            tool_plan=[
                {"tool": "shell.exec", "arguments": {"argv": ["sh", "-c", "echo giro"]}},
                {"tool": "fs.write", "arguments": {"path": "esito.txt", "content": "fatto\n"}},
            ],
            final_text="Fatto in due passi.",
            secret="sk-fake-round-scope",
        )
        run_id = _auto_run(
            operator,
            headers,
            project["id"],
            budget={"max_loop_rounds": 2, "max_iterations": 14},
        )
        # Round 1: approvazione shell.exec, poi verifier failed → replan; round 2: altra approvazione
        _wait(operator, headers, run_id, target="waiting_approval")
        _approve_pending(operator, headers, run_id)
        _wait(operator, headers, run_id, target="waiting_approval")
        _approve_pending(operator, headers, run_id)
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        assert run["plan_version"] == 2
        verification = run["verification"]
        assert verification["status"] == "verified"
        assert verification["round"] == 2
        evidence = verification["evidence"]
        # Solo le evidenze reali del round corrente: 1 comando (round 2, non 2 cumulativi)
        # + 1 file cumulativo (creato nel round 1, ancora presente) + 1 reviewer.
        assert [item["kind"] for item in evidence] == ["file", "command", "reviewer"]
        assert evidence[0]["reference"] == "esito.txt" and evidence[0]["passed"] is True
        assert evidence[1]["reference"] == "sh -c echo giro" and evidence[1]["passed"] is True
        assert evidence[2]["kind"] == "reviewer" and evidence[2]["passed"] is True
        assert "Evidenze: 3/3 passed (verifier: model_self_review; reali: 2/2)." in run["result"]["text"]
        events = _events(container, run_id)
        assert [data["outcome"] for data in _of_type(events, "loop.round.finished")] == [
            "needs_work",
            "verified",
        ]
        assert [data["status"] for data in _of_type(events, "verification.updated")] == ["failed", "verified"]
        # Round 1: file (esito.txt) + comando + reviewer; round 2: file cumulativo +
        # solo il comando del round 2 + reviewer (se i comandi non fossero scoped
        # per round sarebbero 2 → 4 evidenze).
        assert [data["evidence_count"] for data in _of_type(events, "verification.updated")] == [3, 3]


# ===================================================================== unità: regole e prompt
def test_apply_evidence_rules_unit() -> None:
    reviewer_ok = {
        "kind": "reviewer",
        "summary": "ok",
        "passed": True,
        "reference": None,
        "artifact_id": None,
    }
    file_ok = {
        "kind": "file",
        "summary": "File added: a.txt (3 byte)",
        "passed": True,
        "reference": "a.txt",
        "artifact_id": None,
    }
    cmd_fail = {
        "kind": "command",
        "summary": "Comando fallito: sh -c exit 3 — uscita 3",
        "passed": False,
        "reference": "sh -c exit 3",
        "artifact_id": None,
    }
    base = {
        "status": "verified",
        "evidence": [reviewer_ok],
        "verifier": "model_self_review",
        "summary": "tutto ok",
        "feedback": None,
    }
    # verified richiede evidenza reale passed=true + reviewer passed=true
    result = apply_evidence_rules(base, [file_ok], plan_source="model")
    assert result["status"] == "verified"
    assert [item["kind"] for item in result["evidence"]] == ["file", "reviewer"]
    # solo reviewer → unverified (nessuna evidenza reale)
    no_real = apply_evidence_rules(base, [], plan_source="model")
    assert no_real["status"] == "unverified"
    assert "nessuna evidenza reale passed=true" in no_real["summary"]
    # evidenza reale failed → failed anche se il modello dice verified
    failed = apply_evidence_rules(base, [file_ok, cmd_fail], plan_source="model")
    assert failed["status"] == "failed"
    assert failed["summary"].startswith("Evidenza reale fallita:")
    assert failed["feedback"] is not None
    assert failed["evidence"][0] == file_ok and failed["evidence"][1] == cmd_fail
    # modello failed + evidenza reale ok → resta failed
    model_failed = apply_evidence_rules(
        {
            "status": "failed",
            "evidence": [dict(reviewer_ok, passed=False)],
            "summary": "manca X",
            "feedback": "fix",
            "verifier": "model_self_review",
        },
        [file_ok],
        plan_source="model",
    )
    assert model_failed["status"] == "failed"
    # piano fallback → mai verified
    fallback = apply_evidence_rules(base, [file_ok], plan_source="fallback")
    assert fallback["status"] == "unverified"
    assert "piano fallback" in fallback["summary"]
    # piano manuale è valido
    manual = apply_evidence_rules(base, [file_ok], plan_source="manual")
    assert manual["status"] == "verified"
    # parse_verification: le evidenze del modello sono sempre `reviewer` (non può fingersi file/test)
    parsed = parse_verification(
        '{"status":"verified","summary":"ok","evidence":[{"kind":"file","summary":"finto","passed":true,"reference":"x"}]}',
        round_no=1,
    )
    assert parsed["evidence"] == [
        {"kind": "reviewer", "summary": "finto", "passed": True, "reference": None, "artifact_id": None}
    ]
    # ...e applicando le regole senza evidenze reali non diventa verified
    assert apply_evidence_rules(parsed, [], plan_source="model")["status"] == "unverified"


def test_verifier_prompt_and_final_text_include_real_evidence() -> None:
    plan = dict(PLAN_1)
    real = [
        {
            "kind": "file",
            "summary": "File added: esito.txt (6 byte)",
            "passed": True,
            "reference": "esito.txt",
            "artifact_id": None,
        },
        {
            "kind": "command",
            "summary": "Comando riuscito (exit 0): sh -c echo ok",
            "passed": True,
            "reference": "sh -c echo ok",
            "artifact_id": None,
        },
    ]
    messages = verifier_messages(
        task_text="Obiettivo",
        plan=plan,
        task_history=[],
        verification_criteria=["criterio"],
        round_no=1,
        real_evidence=real,
    )
    system = messages[0]["content"].lower()
    assert "real_evidence" in system
    assert "non puoi modificarle" in system
    user = messages[1]["content"]
    assert "real_evidence" in user
    assert "File added: esito.txt" in user
    assert "Comando riuscito (exit 0)" in user
    # Senza evidenze reali il payload lo dichiara esplicitamente
    empty = verifier_messages(
        task_text="Obiettivo", plan=plan, task_history=[], verification_criteria=[], round_no=2
    )
    assert '"real_evidence": []' in empty[1]["content"]
    verification = {
        "status": "verified",
        "summary": "tutto ok",
        "evidence": [
            *real,
            {"kind": "reviewer", "summary": "ok", "passed": True, "reference": None, "artifact_id": None},
        ],
        "verifier": "model_self_review",
    }
    final = build_final_text(plan, [], verification)
    assert "Verifica (verified): tutto ok" in final
    assert "Evidenze: 3/3 passed (verifier: model_self_review; reali: 2/2)." in final
