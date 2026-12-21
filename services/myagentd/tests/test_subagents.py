"""Subagenti isolati read-only v1: delega sincrona, profondità 1, budget aggregato."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from myagentd.core.container import AppContainer
from myagentd.core.ids import new_id, new_trace_id
from myagentd.db.models import AuditEvent, EventRecord, Run, RunStep, UsageEvent
from sqlalchemy import select

from conftest import idem_headers
from test_harness import _env, _make_project, _start_run, _wait
from test_plan_review import _provider

TIMING = {"event_poll_seconds": 0.03, "event_stream_max_seconds": 0.6, "event_heartbeat_seconds": 1.0}


def _run(
    operator: TestClient,
    headers: dict[str, str],
    project_id: str,
    *,
    budget: dict[str, Any] | None = None,
    task: str = "Delega il lavoro",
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


def _children(container: AppContainer, parent_id: str) -> list[Run]:
    with container.db.session() as session:
        return list(session.scalars(select(Run).where(Run.parent_run_id == parent_id)))


def _child_id(container: AppContainer, parent_id: str) -> str:
    events = _events(container, parent_id)
    started = _of_type(events, "subagent.started")
    assert started, "nessun evento subagent.started"
    child: str = started[0]["child_run_id"]
    return child


# ===================================================================== flusso base
def test_parent_subagent_researcher_child_run_and_summary(tmp_path: Path, caplog: Any) -> None:
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, ws):
        (ws / "AGENTS.md").write_text("Regole AGENTS di test: non inventare.\n", encoding="utf-8")
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            tool_plan=[
                {
                    "tool": "subagent",
                    "arguments": {"task": "Leggi notes.txt e riporta", "profile": "researcher"},
                },
                {"tool": "fs.read", "arguments": {"path": "README.md"}},
            ],
            final_text="Padre: fatto.",
            subagent_tool_plan=[{"tool": "fs.read", "arguments": {"path": "notes.txt"}}],
            subagent_final_text="Figlio: notes dice nota uno.",
        )
        with caplog.at_level(logging.INFO):
            parent_id = _run(operator, headers, project["id"], task="Delega la lettura di notes")
            parent = _wait(operator, headers, parent_id)
        assert parent["status"] == "completed", parent
        assert parent["kind"] == "agent"
        assert parent["result"] == {"text": "Padre: fatto."}
        assert [step["type"] for step in parent["steps"]] == ["llm", "tool", "llm", "tool", "llm"]
        assert parent["counters"]["iterations"] == 3  # solo le chiamate LLM del parent
        assert parent["counters"]["llm_calls"] == 3
        assert parent["counters"]["tool_calls"] == 2
        assert parent["counters"]["subagent_calls"] == 1

        events = _events(container, parent_id)
        started = _of_type(events, "subagent.started")
        finished = _of_type(events, "subagent.finished")
        assert started == [
            {"parent_run_id": parent_id, "child_run_id": started[0]["child_run_id"], "profile": "researcher"}
        ]
        child_id = started[0]["child_run_id"]
        assert finished == [
            {
                "parent_run_id": parent_id,
                "child_run_id": child_id,
                "profile": "researcher",
                "status": "completed",
                "iterations": 2,
                "tool_calls": 1,
            }
        ]
        # Eventi subagent.* nell'envelope del parent; il figlio ha i propri eventi
        for event in events:
            if event.type.startswith("subagent."):
                assert event.run_id == parent_id
        types = [event.type for event in events]
        assert (
            types.index("tool_call.start")
            < types.index("subagent.started")
            < types.index("subagent.finished")
            < types.index("tool_call.end")
        )
        tool_result = next(
            event
            for event in events
            if event.type == "tool.result" and event.data["tool_call_id"] == "call_fake_0"
        )
        assert tool_result.data["provenance"] == "untrusted"
        assert "Figlio: notes dice nota uno." in tool_result.data["summary"]

        # Il figlio è un run visibile con parent_run_id, contesto e usage propri
        child = operator.get(f"/api/v1/runs/{child_id}", headers=headers)
        assert child.status_code == 200, child.text
        child_view = child.json()
        assert child_view["kind"] == "subagent"
        assert child_view["parent_run_id"] == parent_id
        assert child_view["status"] == "completed"
        assert child_view["mode"] == "agent"
        assert child_view["project_id"] == project["id"]
        assert child_view["plan"] is None
        assert child_view["result"] == {"text": "Figlio: notes dice nota uno."}
        assert [step["type"] for step in child_view["steps"]] == ["llm", "tool", "llm"]
        assert child_view["counters"]["iterations"] == 2
        assert child_view["counters"]["llm_calls"] == 2
        assert child_view["counters"]["tool_calls"] == 1
        assert child_view["counters"]["subagent_calls"] == 0
        assert child_view["usage"]["tokens_in"] > 0 and float(child_view["usage"]["cost_usd"]) > 0
        # Il figlio non genera checkpoint workspace (read-only, saltato)
        assert operator.get(f"/api/v1/runs/{child_id}/checkpoints", headers=headers).json()["items"] == []
        with container.db.session() as session:
            child_row = session.get(Run, child_id)
            assert child_row is not None
            assert child_row.parent_run_id == parent_id
            assert child_row.input == {
                "task": "Leggi notes.txt e riporta",
                "profile": "researcher",
                "subagent": True,
            }
            assert child_row.autonomy == "manual"
            assert child_row.budget is not None
            assert child_row.budget["max_iterations"] == 4
            assert child_row.budget["max_seconds"] >= 1
            assert child_row.budget["max_tool_calls"] >= 1
            # Contesto separato: sistema col profilo/istruzioni, utente = solo il task
            child_ckpt = child_row.checkpoint or {}
            messages = child_ckpt.get("messages") or []
            system_msgs = [m for m in messages if m.get("role") == "system"]
            user_msgs = [m for m in messages if m.get("role") == "user"]
            assert len(system_msgs) == 1 and len(user_msgs) == 1
            system_text = system_msgs[0]["content"]
            assert "Profilo: researcher" in system_text
            assert "tool di lettura" in system_text
            assert "fs.list" in system_text and "fs.read" in system_text
            assert "Regole AGENTS di test: non inventare." in system_text
            assert "[AGENTS.md]" in system_text
            assert "Delega la lettura di notes" not in system_text
            assert user_msgs[0]["content"] == "Leggi notes.txt e riporta"
            assert "Delega la lettura di notes" not in user_msgs[0]["content"]
            parent_row = session.get(Run, parent_id)
            assert parent_row is not None
            parent_ckpt = parent_row.checkpoint or {}
            assert parent_ckpt.get("provider_id") and parent_ckpt.get("credential_id")
            assert child_ckpt.get("provider_id") == parent_ckpt.get("provider_id")
            assert child_ckpt.get("credential_id") == parent_ckpt.get("credential_id")
            assert child_ckpt.get("model") == parent_ckpt.get("model")
        # Nessun lease residuo sulla credenziale dopo il figlio
        with container.db.session() as session:
            cred = session.get(
                __import__("myagentd.db.models", fromlist=["Credential"]).Credential,
                child_row.checkpoint["credential_id"],
            )
            assert cred is not None
            assert container.pool.active_lease(cred.id) is None

        # Audit subagent.started/finished senza contenuti
        with container.db.session() as session:
            audits = [
                row
                for row in session.scalars(select(AuditEvent).where(AuditEvent.target_id == child_id))
                if row.action.startswith("subagent.")
            ]
        assert [a.action for a in audits] == ["subagent.started", "subagent.finished"]
        assert audits[0].details == {
            "parent_run_id": parent_id,
            "child_run_id": child_id,
            "profile": "researcher",
        }
        assert audits[1].details["status"] == "completed"
        assert audits[1].details["iterations"] == 2 and audits[1].details["tool_calls"] == 1
        for blob in ("Leggi notes", "nota uno", "Figlio:", "Delega"):
            assert blob not in str(audits[0].details) and blob not in str(audits[1].details)
            assert all(blob not in str(data) for data in started + finished)
        # Nessun contenuto del figlio nei log (log del motore: solo warning/errori; caplog non deve contenere il task)
        for record in caplog.records:
            if record.name.startswith("myagentd.runtime"):
                assert "nota uno" not in str(record.__dict__)

        # Usage per run separato, nessun doppio conteggio
        usage_parent = operator.get(f"/api/v1/usage/events?run_id={parent_id}", headers=headers).json()[
            "items"
        ]
        usage_child = operator.get(f"/api/v1/usage/events?run_id={child_id}", headers=headers).json()["items"]
        assert len(usage_parent) == 3  # 3 chiamate LLM del parent
        assert len(usage_child) == 2  # 2 chiamate LLM del figlio
        assert all(item["run_id"] == parent_id for item in usage_parent)
        assert all(item["run_id"] == child_id for item in usage_child)
        assert sum(item["tokens_in"] + item["tokens_out"] for item in usage_parent) == (
            parent["usage"]["tokens_in"] + parent["usage"]["tokens_out"]
        )
        assert sum(item["tokens_in"] + item["tokens_out"] for item in usage_child) == (
            child_view["usage"]["tokens_in"] + child_view["usage"]["tokens_out"]
        )
        summary = operator.get(f"/api/v1/usage/summary?run_id={parent_id}", headers=headers).json()
        assert summary["by_run"][0]["run_id"] == parent_id
        assert summary["totals"]["tokens_in"] == parent["usage"]["tokens_in"]
        with container.db.session() as session:
            all_events = list(session.scalars(select(UsageEvent)))
        assert len(all_events) == 5


# ===================================================================== toolset del figlio
def test_child_toolset_is_read_only_no_side_effects(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            tool_plan=[
                {"tool": "subagent", "arguments": {"task": "Prova a modificare", "profile": "explorer"}}
            ],
            final_text="Padre ok.",
            subagent_tool_plan=[
                {"tool": "fs.write", "arguments": {"path": "hack.txt", "content": "x\n"}},
                {"tool": "shell.exec", "arguments": {"argv": ["sh", "-c", "echo hack > shellhack.txt"]}},
                {"tool": "subagent", "arguments": {"task": "annida", "profile": "researcher"}},
            ],
            subagent_final_text="Figlio limitato ok.",
        )
        parent_id = _run(operator, headers, project["id"], task="Delega tentativi vietati")
        parent = _wait(operator, headers, parent_id)
        assert parent["status"] == "completed", parent
        child_id = _child_id(container, parent_id)
        child = operator.get(f"/api/v1/runs/{child_id}", headers=headers).json()
        # Il figlio ha provato 3 tool non disponibili: nessuno step tool, nessun side effect
        assert child["status"] == "completed", child
        assert child["result"] == {"text": "Figlio limitato ok."}
        assert [step["type"] for step in child["steps"]] == ["llm", "llm", "llm", "llm"]
        assert child["counters"]["tool_calls"] == 0
        assert child["counters"]["iterations"] == 4
        assert not (ws / "hack.txt").exists()
        assert not (ws / "shellhack.txt").exists()
        # Nessun nipote creato (profondità massima 1)
        assert [run for run in _children(container, child_id)] == []
        with container.db.session() as session:
            child_row = session.get(Run, child_id)
            assert child_row is not None
            messages = (child_row.checkpoint or {}).get("messages") or []
            tool_messages = [m for m in messages if m.get("role") == "tool"]
        assert len(tool_messages) == 3
        for message in tool_messages:
            assert "tool non disponibile in questo contesto" in message["content"]
            assert message["name"] in ("fs.write", "shell.exec", "subagent")
        with container.db.session() as session:
            child_approvals = list(
                session.scalars(
                    select(__import__("myagentd.db.models", fromlist=["Approval"]).Approval).where(
                        __import__("myagentd.db.models", fromlist=["Approval"]).Approval.run_id == child_id
                    )
                )
            )
        assert child_approvals == []


# ===================================================================== budget aggregato
def test_budget_includes_child_iterations_and_tool_calls(tmp_path: Path) -> None:
    # A) max_iterations del parent include il figlio: residuo 2 → cap figlio 2 → parent si ferma
    with _env(tmp_path / "a", **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            tool_plan=[{"tool": "subagent", "arguments": {"task": "Leggi", "profile": "researcher"}}],
            final_text="Padre non raggiunto.",
            subagent_tool_plan=[{"tool": "fs.read", "arguments": {"path": "notes.txt"}}],
            subagent_final_text="Figlio ok.",
        )
        parent_id = _run(operator, headers, project["id"], budget={"max_iterations": 3})
        parent = _wait(operator, headers, parent_id)
        assert parent["status"] == "budget_exhausted", parent
        assert parent["error"]["code"] == "budget_exhausted"
        assert parent["counters"]["iterations"] == 1  # solo la 1ª chiamata del parent è avvenuta
        assert parent["counters"]["subagent_calls"] == 1
        child_id = _child_id(container, parent_id)
        child = operator.get(f"/api/v1/runs/{child_id}", headers=headers).json()
        assert child["status"] == "completed", child
        assert child["counters"]["iterations"] == 2  # cap = min(4, 3 - 1)
        with container.db.session() as session:
            child_row = session.get(Run, child_id)
            assert child_row is not None and child_row.budget is not None
            assert child_row.budget["max_iterations"] == 2
        # Il parent non può ripartire oltre il budget via figli: 2ª chiamata bloccata
        assert [step["type"] for step in parent["steps"]] == ["llm", "tool"]
    # B) max_tool_calls del parent include le tool call del figlio
    with _env(tmp_path / "b", **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            tool_plan=[
                {"tool": "subagent", "arguments": {"task": "Leggi", "profile": "researcher"}},
                {"tool": "fs.read", "arguments": {"path": "README.md"}},
            ],
            final_text="Padre non raggiunto.",
            subagent_tool_plan=[{"tool": "fs.read", "arguments": {"path": "notes.txt"}}],
            subagent_final_text="Figlio ok.",
        )
        parent_id = _run(operator, headers, project["id"], budget={"max_tool_calls": 1})
        parent = _wait(operator, headers, parent_id)
        assert parent["status"] == "budget_exhausted", parent
        assert parent["error"]["code"] == "budget_exhausted"
        assert "tool call" in parent["error"]["message"].lower()
        child_id = _child_id(container, parent_id)
        child = operator.get(f"/api/v1/runs/{child_id}", headers=headers).json()
        assert child["status"] == "completed"
        assert child["counters"]["tool_calls"] == 1
        assert parent["counters"]["tool_calls"] == 1
    # C) budget token/costo: figlio non avviato, parent si ferma onestamente
    with _env(tmp_path / "c", **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            tool_plan=[{"tool": "subagent", "arguments": {"task": "Leggi", "profile": "researcher"}}],
            final_text="Padre non raggiunto.",
            subagent_tool_plan=[{"tool": "fs.read", "arguments": {"path": "notes.txt"}}],
            subagent_final_text="Figlio ok.",
        )
        parent_id = _run(operator, headers, project["id"], budget={"max_tokens": 10})
        parent = _wait(operator, headers, parent_id)
        assert parent["status"] == "budget_exhausted", parent
        assert parent["error"]["code"] == "budget_exhausted"
        assert parent["counters"]["subagent_calls"] == 0
        assert _children(container, parent_id) == []
        # La chiamata LLM successiva al tool rifiutato è già oltre il budget token
        assert [step["type"] for step in parent["steps"]] == ["llm", "tool"]
        with container.db.session() as session:
            tool_step = session.scalar(
                select(RunStep).where(RunStep.run_id == parent_id, RunStep.kind == "tool")
            )
            assert tool_step is not None
            assert "budget token" in str(tool_step.output)
    with _env(tmp_path / "d", **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            tool_plan=[{"tool": "subagent", "arguments": {"task": "Leggi", "profile": "researcher"}}],
            final_text="Padre non raggiunto.",
            subagent_tool_plan=[{"tool": "fs.read", "arguments": {"path": "notes.txt"}}],
            subagent_final_text="Figlio ok.",
        )
        parent_id = _run(operator, headers, project["id"], budget={"max_cost_usd": "0.000001"})
        parent = _wait(operator, headers, parent_id)
        assert parent["status"] == "budget_exhausted", parent
        # Il costo del figlio conta nel budget del parent: il figlio parte (costo 0 al
        # primo tool-call fake), completa; il parent non può fare la chiamata successiva.
        assert parent["counters"]["subagent_calls"] == 1
        child_id = _child_id(container, parent_id)
        child = operator.get(f"/api/v1/runs/{child_id}", headers=headers).json()
        assert child["status"] == "completed"
        assert float(child["usage"]["cost_usd"]) > 0.000001
        assert [step["type"] for step in parent["steps"]] == ["llm", "tool"]


def test_child_budget_cap_stops_il_figlio_e_parent_riceve_errore_onesto(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            tool_plan=[{"tool": "subagent", "arguments": {"task": "Leggi molto", "profile": "researcher"}}],
            final_text="Padre: continuo dopo il figlio.",
            subagent_tool_plan=[{"tool": "fs.read", "arguments": {"path": "notes.txt"}}] * 5,
            subagent_final_text="Figlio: troppe letture.",
        )
        parent_id = _run(operator, headers, project["id"], budget={"max_iterations": 6})
        parent = _wait(operator, headers, parent_id)
        assert parent["status"] == "completed", parent
        assert parent["result"] == {"text": "Padre: continuo dopo il figlio."}
        child_id = _child_id(container, parent_id)
        child = operator.get(f"/api/v1/runs/{child_id}", headers=headers).json()
        # Cap figlio = min(subagent_max_iterations=4, residuo 5) = 4 → si ferma a budget_exhausted
        assert child["status"] == "budget_exhausted", child
        assert child["error"]["code"] == "budget_exhausted"
        assert child["counters"]["iterations"] == 4
        with container.db.session() as session:
            child_row = session.get(Run, child_id)
            assert child_row is not None and child_row.budget is not None
            assert child_row.budget["max_iterations"] == 4
        finished = _of_type(_events(container, parent_id), "subagent.finished")
        assert finished[0]["status"] == "budget_exhausted"
        assert finished[0]["iterations"] == 4
        # Il parent ha ricevuto l'errore onesto come tool result ed è andato avanti
        with container.db.session() as session:
            messages = ((session.get(Run, parent_id) or Run()).checkpoint or {}).get("messages") or []
            tool_messages = [m for m in messages if m.get("role") == "tool"]
        assert len(tool_messages) == 1
        assert '"ok": false' in tool_messages[0]["content"]
        assert '"status": "budget_exhausted"' in tool_messages[0]["content"]
        assert "untrusted" in tool_messages[0]["content"]
        # Budget complessivo: iterazioni parent (2) + figlio (4) = 6 ≤ 6
        assert parent["counters"]["iterations"] == 2
        assert parent["counters"]["subagent_calls"] == 1


# ===================================================================== profondità e max per run
def test_max_subagents_per_parent_and_depth(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            tool_plan=[
                {"tool": "subagent", "arguments": {"task": "Uno", "profile": "researcher"}},
                {"tool": "subagent", "arguments": {"task": "Due", "profile": "researcher"}},
                {"tool": "subagent", "arguments": {"task": "Tre", "profile": "researcher"}},
                {"tool": "subagent", "arguments": {"task": "Quattro", "profile": "researcher"}},
            ],
            final_text="Padre: limite rispettato.",
            subagent_tool_plan=[],
            subagent_final_text="Figlio breve.",
        )
        parent_id = _run(operator, headers, project["id"], budget={"max_iterations": 12})
        parent = _wait(operator, headers, parent_id)
        assert parent["status"] == "completed", parent
        assert parent["result"] == {"text": "Padre: limite rispettato."}
        assert parent["counters"]["subagent_calls"] == 3
        children = _children(container, parent_id)
        assert len(children) == 3
        assert all(child.status == "completed" and child.kind == "subagent" for child in children)
        assert len(_of_type(_events(container, parent_id), "subagent.started")) == 3
        assert len(_of_type(_events(container, parent_id), "subagent.finished")) == 3
        with container.db.session() as session:
            tool_steps = list(
                session.scalars(
                    select(RunStep)
                    .where(RunStep.run_id == parent_id, RunStep.kind == "tool")
                    .order_by(RunStep.index)
                )
            )
        assert len(tool_steps) == 4
        assert [step.status for step in tool_steps] == ["completed", "completed", "completed", "failed"]
        assert "limite subagenti raggiunto" in str(tool_steps[3].output)
        # Ogni figlio non ha nipoti
        for child in children:
            assert _children(container, child.id) == []
        # Nessuna approvazione richiesta per i subagenti (tool R0)
        assert operator.get(f"/api/v1/approvals?run_id={parent_id}", headers=headers).json()["items"] == []


# ===================================================================== cancel/pause del parent
def test_parent_paused_or_cancelled_stops_child(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            tool_plan=[{"tool": "fs.read", "arguments": {"path": "README.md"}}],
            final_text="Ok.",
        )
        engine = container.runtime.engine

        def make_child(
            session: Any, parent: Run, child_status: str = "queued", with_checkpoint: bool = False
        ) -> Run:
            child = Run(
                id=new_id("run"),
                workspace_id="ws_local",
                project_id=project["id"],
                conversation_id=None,
                kind="subagent",
                status=child_status,
                mode="agent",
                autonomy="manual",
                parent_run_id=parent.id,
                input={"task": "t", "profile": "researcher", "subagent": True},
                budget={"max_iterations": 4, "max_seconds": 60, "max_tool_calls": 4},
                usage={
                    "tokens_in": 0,
                    "tokens_out": 0,
                    "tokens_cache": 0,
                    "cost_usd": "0",
                    "estimated": True,
                },
                plan_version=0,
                plan=None,
                checkpoint=None if not with_checkpoint else {"started": True, "messages": []},
                verification={
                    "status": "unverified",
                    "evidence": [],
                    "verifier": "runtime",
                    "checked_at": None,
                },
                error=None,
                trace_id=new_trace_id(),
            )
            if with_checkpoint:
                child.checkpoint = {
                    "started": True,
                    "messages": [{"role": "system", "content": "s"}, {"role": "user", "content": "t"}],
                    "iteration": 0,
                    "tool_calls_used": 0,
                    "pending": None,
                    "provider_id": None,
                    "credential_id": None,
                    "model": None,
                    "auto_prompt": False,
                }
            session.add(child)
            session.flush()
            return child

        def make_parent(session: Any, status: str, pause_reason: str | None = None) -> Run:
            parent = Run(
                id=new_id("run"),
                workspace_id="ws_local",
                project_id=project["id"],
                conversation_id=None,
                kind="agent",
                status=status,
                mode="agent",
                autonomy="assisted",
                input={"task": "padre"},
                budget={},
                usage={
                    "tokens_in": 0,
                    "tokens_out": 0,
                    "tokens_cache": 0,
                    "cost_usd": "0",
                    "estimated": True,
                },
                plan_version=0,
                plan=None,
                checkpoint=None,
                pause_reason=pause_reason,
                verification={
                    "status": "unverified",
                    "evidence": [],
                    "verifier": "runtime",
                    "checked_at": None,
                },
                error=None,
                trace_id=new_trace_id(),
            )
            session.add(parent)
            session.flush()
            return parent

        # parent in pausa → il figlio si ferma subito (nessuna chiamata LLM, nessuno step)
        with container.db.session() as session:
            parent = make_parent(session, "paused", "user")
            child = make_child(session, parent)
            engine._execute_in_session(session, child)
            session.flush()
            session.refresh(child)
            assert child.status == "cancelled"
            assert child.error is not None and child.error["code"] == "parent_paused"
            assert list(session.scalars(select(RunStep).where(RunStep.run_id == child.id))) == []
            child_events = list(
                session.scalars(
                    select(EventRecord).where(EventRecord.run_id == child.id).order_by(EventRecord.seq)
                )
            )
            assert [event.type for event in child_events] == ["run.status", "run.status"]
            assert child_events[-1].data == {
                "status": "cancelled",
                "previous_status": "running",
                "reason": "parent_paused",
            }
            audits = [
                row
                for row in session.scalars(select(AuditEvent).where(AuditEvent.target_id == child.id))
                if row.action == "run.cancelled"
            ]
            assert len(audits) == 1 and audits[0].details["reason"] == "parent_paused"
            assert engine._parent_interrupt_reason(session, child) == "parent_paused"
            # parent running → nessun interrupt
            assert (
                engine._parent_interrupt_reason(session, make_child(session, make_parent(session, "running")))
                is None
            )

        # parent cancellato → il figlio si ferma con parent_cancelled
        with container.db.session() as session:
            parent = make_parent(session, "cancelled", None)
            child = make_child(session, parent)
            engine._execute_in_session(session, child)
            session.flush()
            session.refresh(child)
            assert child.status == "cancelled"
            assert child.error is not None and child.error["code"] == "parent_cancelled"


# ===================================================================== auto prompting + validazione
def test_subagent_in_auto_prompt_and_validation(tmp_path: Path) -> None:
    from test_auto_prompt import PLAN_1, VERIFY_OK

    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name="Fake auto sub",
            plan_json=PLAN_1,
            verify_json=VERIFY_OK,
            tool_plan=[
                {"tool": "subagent", "arguments": {"task": "Elenca i file", "profile": "researcher"}},
                {"tool": "fs.write", "arguments": {"path": "esito.txt", "content": "fatto\n"}},
            ],
            final_text="Task completato dal parent.",
            subagent_tool_plan=[{"tool": "fs.list", "arguments": {"path": "."}}],
            subagent_final_text="Figlio: elenco ottenuto.",
        )
        parent_id = _start_run(
            operator,
            headers,
            project["id"],
            task="Elenca i file della root",
            extra_input={"auto_prompt": True},
            budget={"max_loop_rounds": 1, "max_iterations": 10},
        )
        parent = _wait(operator, headers, parent_id)
        assert parent["status"] == "completed", parent
        assert parent["verification"]["status"] == "verified"
        assert parent["plan"]["tasks"][0]["status"] == "done"
        assert parent["counters"]["subagent_calls"] == 1
        result_text = parent["result"]["text"]
        assert result_text.startswith("Piano demo\nEsiti dei task:")
        assert "t1 (Elenca i file) → done: Task completato dal parent." in result_text
        assert "Verifica (verified): tutto ok" in result_text
        assert "Evidenze: 2/2 passed (verifier: model_self_review; reali: 1/1)." in result_text
        child_id = _child_id(container, parent_id)
        child = operator.get(f"/api/v1/runs/{child_id}", headers=headers).json()
        assert child["kind"] == "subagent" and child["status"] == "completed"
        assert [step["type"] for step in child["steps"]] == ["llm", "tool", "llm"]
        assert child["result"] == {"text": "Figlio: elenco ottenuto."}

    # Validazione argomenti/kind: task vuoto, profilo sconosciuto, kind=subagent su POST /runs
    with _env(tmp_path / "v", **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            tool_plan=[
                {"tool": "subagent", "arguments": {"task": "x", "profile": "hacker"}},
                {"tool": "subagent", "arguments": {"task": ""}},
            ],
            final_text="Padre: argomenti rifiutati.",
        )
        parent_id = _run(operator, headers, project["id"])
        parent = _wait(operator, headers, parent_id)
        assert parent["status"] == "completed", parent
        assert parent["result"] == {"text": "Padre: argomenti rifiutati."}
        assert parent["counters"]["subagent_calls"] == 0
        assert _children(container, parent_id) == []
        with container.db.session() as session:
            tool_steps = list(
                session.scalars(
                    select(RunStep)
                    .where(RunStep.run_id == parent_id, RunStep.kind == "tool")
                    .order_by(RunStep.index)
                )
            )
        assert len(tool_steps) == 2 and all(step.status == "failed" for step in tool_steps)
        assert "profilo subagent non valido" in str(tool_steps[0].output).lower()
        assert "argomenti subagent non validi" in str(tool_steps[1].output)
        rejected = operator.post(
            "/api/v1/runs",
            json={"kind": "subagent", "project_id": project["id"], "input": {"task": "x"}},
            headers=idem_headers(headers),
        )
        assert rejected.status_code == 400
        assert rejected.json()["code"] == "validation_error"
        # Il tool subagent non è disponibile in chat: la chat non ha tool nel toolset
        conv = operator.post("/api/v1/conversations", json={"title": "Chat"}, headers=headers).json()
        turn = operator.post(
            f"/api/v1/conversations/{conv['id']}/messages",
            json={
                "client_message_id": "11111111-1111-4111-8111-111111111111",
                "content": "ciao",
                "mode": "chat",
            },
            headers={**headers, "Idempotency-Key": "subagent-chat-1"},
        )
        assert turn.status_code == 202, turn.text
        chat_run = _wait(operator, headers, turn.json()["run_id"])
        assert chat_run["status"] == "completed"
        assert chat_run["mode"] == "chat"
        assert chat_run["counters"]["subagent_calls"] == 0
