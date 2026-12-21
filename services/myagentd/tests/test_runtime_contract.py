"""Contratto dati runtime: filtro `since`, serie usage, blocchi tool nei messaggi."""

from __future__ import annotations

import json
import re
import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from myagentd.auth.tokens import AuthContext
from myagentd.core.container import AppContainer
from myagentd.core.errors import AppError
from myagentd.core.logging import iso_z, utc_now
from myagentd.core.redaction import REDACTED
from myagentd.db.models import Message, ModelEntry, Run, RunStep, UsageEvent, Workspace
from sqlalchemy import select

from test_chat import _conv, _turn
from test_harness import _env, _make_fake_provider, _make_project, _wait


def _actor(container: AppContainer, run_id: str) -> AuthContext:
    with container.db.session() as session:
        run = session.get(Run, run_id)
        assert run is not None
        workspace_id = run.workspace_id
    now = utc_now()
    return AuthContext(
        device_id="dev_contract",
        session_id="sess_contract",
        family_id="fam_contract",
        workspace_id=workspace_id,
        scopes=("read", "write"),
        device_name="contract-test",
        platform="linux",
        authenticated_at=now,
        session_expires_at=now + timedelta(hours=1),
    )


def _list_run_ids(container: AppContainer, actor: AuthContext, *, since: str | None) -> list[str]:
    with container.db.session() as session:
        page = container.runtime.list_runs(
            session,
            actor=actor,
            status=None,
            kind=None,
            project_id=None,
            conversation_id=None,
            since=since,
            limit=None,
            after=None,
        )
    return [str(item["id"]) for item in page["items"]]


# =========================================================================
# GET /runs?since=
# =========================================================================
def test_list_runs_since_filter_uses_updated_at_and_validates(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _make_fake_provider(
            admin,
            headers,
            name="Fake since",
            final_text="Fatto.",
            secret="sk-fake-since-11111111",
        )
        created = operator.post(
            "/api/v1/runs",
            json={"kind": "agent", "project_id": project["id"], "input": {"task": "Elenca i file."}},
            headers={**headers, "Idempotency-Key": "contract-since-1"},
        )
        assert created.status_code == 202, created.text
        run_id = created.json()["id"]
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run

        with container.db.session() as session:
            row = session.get(Run, run_id)
            assert row is not None
            t1 = row.updated_at
            created_at = row.created_at
        assert t1.tzinfo is not None
        actor = _actor(container, run_id)

        # Confine incluso: Z, offset esplicito e naive interpretato come UTC.
        assert _list_run_ids(container, actor, since=iso_z(t1 - timedelta(seconds=1))) == [run_id]
        assert _list_run_ids(container, actor, since=t1.isoformat()) == [run_id]
        assert _list_run_ids(container, actor, since=t1.replace(tzinfo=None).isoformat()) == [run_id]
        assert _list_run_ids(container, actor, since=iso_z(t1)) == [run_id]
        assert _list_run_ids(container, actor, since=(t1 + timedelta(microseconds=1)).isoformat()) == []

        # Data non valida → validation_error con messaggio stabile.
        with pytest.raises(AppError) as excinfo:
            _list_run_ids(container, actor, since="non-una-data")
        assert excinfo.value.code == "validation_error"
        assert excinfo.value.detail == "`since` deve essere una data ISO 8601."

        # updated_at avanza sulle modifiche e il filtro usa updated_at, non created_at.
        time.sleep(0.02)
        with container.db.session() as session:
            row = session.get(Run, run_id)
            assert row is not None
            row.pause_reason = "contract_since_probe"
            session.flush()
            t2 = row.updated_at
        assert t2 > t1
        assert created_at < t1
        # t1 < since <= t2: il run è incluso solo perché updated_at è cambiato.
        assert _list_run_ids(container, actor, since=(t1 + timedelta(microseconds=1)).isoformat()) == [run_id]
        assert _list_run_ids(container, actor, since=(t2 + timedelta(microseconds=1)).isoformat()) == []

        # Stessa semantica via HTTP (route passa since=since al runtime).
        found = operator.get("/api/v1/runs", params={"since": t2.isoformat()}, headers=headers)
        assert found.status_code == 200, found.text
        assert [item["id"] for item in found.json()["items"]] == [run_id]
        excluded = operator.get(
            "/api/v1/runs",
            params={"since": (t2 + timedelta(seconds=1)).isoformat()},
            headers=headers,
        )
        assert excluded.status_code == 200 and excluded.json()["items"] == []
        bad = operator.get("/api/v1/runs?since=non-una-data", headers=headers)
        assert bad.status_code == 400 and bad.json()["code"] == "validation_error"


# =========================================================================
# UsageSummary: requests, series, display_name/provider_name
# =========================================================================
def test_usage_summary_requests_series_and_display_names(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        pid = _make_fake_provider(
            admin,
            headers,
            name="Fake usage",
            tool_plan=[{"tool": "fs.list", "arguments": {"path": "."}}],
            final_text="Elencato.",
            secret="sk-fake-usage-11111111",
        )
        with container.db.session() as session:
            entry = session.scalar(
                select(ModelEntry).where(ModelEntry.provider_id == pid, ModelEntry.model_id == "fake-chat")
            )
            if entry is None:
                session.add(
                    ModelEntry(
                        id="mdl_contract_usage",
                        provider_id=pid,
                        model_id="fake-chat",
                        display_name="Fake Chat Leggibile",
                        capabilities={},
                        available=True,
                        enabled=True,
                    )
                )
            else:
                entry.display_name = "Fake Chat Leggibile"
        conv = _conv(operator, headers, project_id=project["id"], title="Usage contract")
        accepted = _turn(operator, headers, conv["id"], content="Elenca i file", mode="agent")
        assert accepted.status_code == 202, accepted.text
        run_id = accepted.json()["run_id"]
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run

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
        totals = body["totals"]
        assert totals["requests"] == 2
        assert totals["measured"]["requests"] == 0
        assert totals["estimated"]["requests"] == 2
        assert totals["requests"] == totals["measured"]["requests"] + totals["estimated"]["requests"]

        with container.db.session() as session:
            events = list(session.scalars(select(UsageEvent).where(UsageEvent.run_id == run_id)))
        assert len(events) == 2
        expected_bucket = events[0].created_at.astimezone(UTC).strftime("%Y-%m-%d")
        assert len(body["series"]) == 1
        bucket = body["series"][0]
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", bucket["bucket"])
        assert bucket["bucket"] == expected_bucket
        assert bucket["totals"] == totals

        provider = body["by_provider"][0]
        assert provider["provider_id"] == pid
        assert provider["display_name"] == "Fake usage"
        assert provider["totals"]["requests"] == 2

        model = body["by_model"][0]
        assert model["provider_id"] == pid
        assert model["model"] == "fake-chat"
        assert model["display_name"] == "Fake Chat Leggibile"
        assert model["provider_name"] == "Fake usage"
        assert model["totals"]["requests"] == 2

        assert body["by_credential"][0]["totals"]["requests"] == 2
        assert body["by_run"][0]["run_id"] == run_id
        assert body["by_run"][0]["totals"]["requests"] == 2


def test_usage_summary_series_buckets_and_unknown_fallbacks(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, _admin, operator, headers, _ws):
        with container.db.session() as session:
            workspace_id = session.scalar(select(Workspace.id))
            assert isinstance(workspace_id, str)
            session.add_all(
                [
                    UsageEvent(
                        id="use_contract_day1",
                        workspace_id=workspace_id,
                        run_id=None,
                        step_id=None,
                        provider_id="prov_sconosciuto",
                        credential_id=None,
                        model="modello-ignoto",
                        tokens_in=10,
                        tokens_out=5,
                        tokens_cache=0,
                        cost_usd=Decimal("0.01"),
                        estimated=False,
                        created_at=datetime(2026, 1, 1, 23, 30, tzinfo=UTC),
                    ),
                    UsageEvent(
                        id="use_contract_day2",
                        workspace_id=workspace_id,
                        run_id=None,
                        step_id=None,
                        provider_id="prov_sconosciuto",
                        credential_id=None,
                        model="modello-ignoto",
                        tokens_in=3,
                        tokens_out=1,
                        tokens_cache=0,
                        cost_usd=Decimal("0.02"),
                        estimated=True,
                        created_at=datetime(2026, 1, 2, 1, 15, tzinfo=UTC),
                    ),
                ]
            )
        summary = operator.get(
            "/api/v1/usage/summary",
            params={"from": "2026-01-01T00:00:00Z", "to": "2026-01-03T00:00:00Z"},
            headers=headers,
        )
        assert summary.status_code == 200, summary.text
        body = summary.json()
        assert body["totals"]["requests"] == 2
        assert body["totals"]["measured"]["requests"] == 1
        assert body["totals"]["estimated"]["requests"] == 1
        assert [item["bucket"] for item in body["series"]] == ["2026-01-01", "2026-01-02"]
        assert [item["totals"]["requests"] for item in body["series"]] == [1, 1]
        assert body["series"][0]["totals"]["measured"]["requests"] == 1
        assert body["series"][1]["totals"]["estimated"]["requests"] == 1

        provider = body["by_provider"][0]
        assert provider["provider_id"] == "prov_sconosciuto"
        assert provider["display_name"] == "prov_sconosciuto"
        model = body["by_model"][0]
        assert model["provider_id"] == "prov_sconosciuto"
        assert model["model"] == "modello-ignoto"
        assert model["display_name"] == "modello-ignoto"
        assert model["provider_name"] == "prov_sconosciuto"
        assert body["by_run"][0]["run_id"] is None
        assert body["by_run"][0]["totals"]["requests"] == 2


# =========================================================================
# Message.content: blocchi tool_call/tool_result persistiti
# =========================================================================
def test_assistant_message_persists_tool_blocks_after_reload(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _make_fake_provider(
            admin,
            headers,
            name="Fake blocks",
            tool_plan=[{"tool": "fs.read", "arguments": {"path": "README.md"}}],
            final_text="Letto il README.",
            secret="sk-fake-blocks-11111111",
        )
        conv = _conv(operator, headers, project_id=project["id"], title="Blocks")
        accepted = _turn(operator, headers, conv["id"], content="Leggi README", mode="agent", idem="blocks-1")
        assert accepted.status_code == 202, accepted.text
        run_id = accepted.json()["run_id"]
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run

        with container.db.session() as session:
            steps = list(
                session.scalars(select(RunStep).where(RunStep.run_id == run_id, RunStep.kind == "tool"))
            )
        assert len(steps) == 1
        step_input = dict(steps[0].input or {})
        assert step_input["tool_call_id"] == "call_fake_0"
        assert step_input["risk_class"] == "R0_read"

        page = operator.get(f"/api/v1/conversations/{conv['id']}/messages", headers=headers).json()["items"]
        assistant = page[1]
        assert assistant["id"] == accepted.json()["assistant_message_id"]
        assert assistant["status"] == "complete"
        content = assistant["content"]
        assert [block["type"] for block in content] == ["tool_call", "tool_result", "text"]
        call_block, result_block, text_block = content
        assert call_block["tool_call_id"] == result_block["tool_call_id"] == "call_fake_0"
        assert call_block["tool_name"] == "fs.read"
        assert call_block["arguments"] == {"path": "README.md"}
        assert isinstance(call_block["arguments"], dict)
        assert call_block["risk_class"] == "R0_read"
        assert call_block["status"] == "completed"
        assert call_block["result_artifact"] is None
        assert isinstance(call_block["result_preview"], str)
        assert "contenuto di prova" in call_block["result_preview"]
        assert len(call_block["result_preview"]) <= 300
        assert result_block["status"] == "ok"
        assert result_block["summary"] == call_block["result_preview"]
        assert result_block["truncated"] is False
        assert text_block == {"type": "text", "text": "Letto il README."}

        # Nessuno step tool → il contenuto resta esattamente un blocco text.
        plain_conv = _conv(operator, headers, title="Plain")
        plain_turn = _turn(operator, headers, plain_conv["id"], content="Ciao", mode="chat", idem="plain-1")
        assert plain_turn.status_code == 202, plain_turn.text
        plain_run = _wait(operator, headers, plain_turn.json()["run_id"])
        assert plain_run["status"] == "completed", plain_run
        plain_messages = operator.get(
            f"/api/v1/conversations/{plain_conv['id']}/messages", headers=headers
        ).json()["items"]
        assert plain_messages[1]["content"] == [{"type": "text", "text": "Letto il README."}]


def test_assistant_message_failed_tool_blocks(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _make_fake_provider(
            admin,
            headers,
            name="Fake failing block",
            tool_plan=[{"tool": "fs.read", "arguments": {"path": "manca.txt"}}],
            final_text="File non trovato, mi spiace.",
            secret="sk-fake-failing-11111111",
        )
        conv = _conv(operator, headers, project_id=project["id"], title="Fail block")
        accepted = _turn(
            operator, headers, conv["id"], content="Leggi manca.txt", mode="agent", idem="fail-1"
        )
        assert accepted.status_code == 202, accepted.text
        run = _wait(operator, headers, accepted.json()["run_id"])
        assert run["status"] == "completed", run

        with container.db.session() as session:
            steps = list(
                session.scalars(
                    select(RunStep).where(RunStep.run_id == accepted.json()["run_id"], RunStep.kind == "tool")
                )
            )
        assert len(steps) == 1 and steps[0].status == "failed"
        assert dict(steps[0].input or {})["tool_call_id"] == "call_fake_0"

        assistant = operator.get(f"/api/v1/conversations/{conv['id']}/messages", headers=headers).json()[
            "items"
        ][1]
        content = assistant["content"]
        assert [block["type"] for block in content] == ["tool_call", "tool_result", "text"]
        call_block, result_block, text_block = content
        assert call_block["tool_call_id"] == result_block["tool_call_id"] == "call_fake_0"
        assert call_block["status"] == "failed"
        assert result_block["status"] == "error"
        assert isinstance(call_block["result_preview"], str) and call_block["result_preview"]
        assert result_block["summary"] == call_block["result_preview"]
        assert text_block == {"type": "text", "text": "File non trovato, mi spiace."}


def test_assistant_message_cancel_with_tool_step_includes_blocks(tmp_path: Path) -> None:
    with _env(tmp_path, worker_enabled=False) as (container, _admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        conv = _conv(operator, headers, project_id=project["id"], title="Cancel block")
        accepted = _turn(operator, headers, conv["id"], content="Ciao", mode="chat", idem="cancel-1")
        assert accepted.status_code == 202, accepted.text
        run_id = accepted.json()["run_id"]
        assistant_id = accepted.json()["assistant_message_id"]
        with container.db.session() as session:
            assistant = session.get(Message, assistant_id)
            assert assistant is not None
            assistant.content = [{"type": "text", "text": "Testo parziale"}]
            session.add(
                RunStep(
                    id="step_contract_cancel",
                    run_id=run_id,
                    index=0,
                    kind="tool",
                    status="completed",
                    input={
                        "tool": "fs.read",
                        "tool_call_id": "call_cancel_1",
                        "arguments": {"path": "README.md"},
                        "risk_class": "R0_read",
                    },
                    output={
                        "ok": True,
                        "output_preview": "contenuto di prova",
                        "error": None,
                        "truncated": False,
                    },
                    started_at=utc_now(),
                    finished_at=utc_now(),
                )
            )
        cancelled = operator.post(f"/api/v1/runs/{run_id}/cancel", json={"reason": "test"}, headers=headers)
        assert cancelled.status_code == 202, cancelled.text
        assert cancelled.json()["status"] == "cancelled"

        assistant = operator.get(f"/api/v1/conversations/{conv['id']}/messages", headers=headers).json()[
            "items"
        ][1]
        assert assistant["status"] == "cancelled"
        content = assistant["content"]
        assert [block["type"] for block in content] == ["tool_call", "tool_result", "text"]
        call_block, result_block, text_block = content
        assert call_block["tool_call_id"] == result_block["tool_call_id"] == "call_cancel_1"
        assert call_block["status"] == "completed"
        assert result_block["status"] == "ok"
        assert text_block == {"type": "text", "text": "Testo parziale"}


def test_assistant_message_tool_blocks_are_redacted(tmp_path: Path) -> None:
    secret = "providersegreto-contract-0123456789abcdef"
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        (ws / secret).write_text(f"contenuto riservato: {secret}\n", encoding="utf-8")
        project = _make_project(operator, headers, ws)
        _make_fake_provider(
            admin,
            headers,
            name="Fake redacted blocks",
            tool_plan=[{"tool": "fs.read", "arguments": {"path": secret}}],
            final_text="File letto.",
            secret=secret,
        )
        conv = _conv(operator, headers, project_id=project["id"], title="Redacted block")
        accepted = _turn(
            operator, headers, conv["id"], content="Leggi il file", mode="agent", idem="redact-1"
        )
        assert accepted.status_code == 202, accepted.text
        run_id = accepted.json()["run_id"]
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run

        assistant = operator.get(f"/api/v1/conversations/{conv['id']}/messages", headers=headers).json()[
            "items"
        ][1]
        content = assistant["content"]
        assert [block["type"] for block in content] == ["tool_call", "tool_result", "text"]
        serialized = json.dumps(content, ensure_ascii=False)
        assert secret not in serialized
        assert REDACTED in serialized
        call_block, result_block, _text_block = content
        assert call_block["arguments"]["path"] == REDACTED
        assert REDACTED in call_block["result_preview"]
        assert REDACTED in result_block["summary"]

        # Anche il JSON persistito nel DB è già redatto.
        with container.db.session() as session:
            message = session.get(Message, accepted.json()["assistant_message_id"])
            assert message is not None
            persisted = json.dumps(message.content, ensure_ascii=False)
        assert secret not in persisted
        assert REDACTED in persisted
