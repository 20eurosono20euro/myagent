"""Verifier indipendente di Auto Prompting v2 (C3): configurazione, fail-closed, evidenze reali."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from fastapi.testclient import TestClient
from myagentd.core.container import AppContainer
from myagentd.core.settings import Settings
from myagentd.db.models import AuditEvent, EventRecord, Run, RunStep
from myagentd.runtime.autoprompt import (
    VERIFIER_INDEPENDENT,
    VERIFIER_INDEPENDENT_UNAVAILABLE,
    VERIFIER_SELF_REVIEW,
    apply_evidence_rules,
    parse_verification,
    verifier_label,
)
from sqlalchemy import select

from conftest import idem_headers, make_settings
from test_auto_prompt import PLAN_1, VERIFY_FAIL, VERIFY_OK
from test_harness import _env, _make_project, _start_run, _wait

TIMING = {"event_poll_seconds": 0.03, "event_stream_max_seconds": 0.6, "event_heartbeat_seconds": 1.0}
SMALL_BUDGET = {"max_loop_rounds": 1, "max_iterations": 10}


def _provider(
    admin: TestClient,
    headers: dict[str, str],
    *,
    name: str,
    secret: str,
    default_model: str = "fake-chat",
    plan_json: dict[str, Any] | None = None,
    verify_json: Any = None,
    tool_plan: list[dict[str, Any]] | None = None,
    final_text: str = "Fatto.",
    models: list[dict[str, Any]] | None = None,
) -> str:
    options: dict[str, Any] = {"final_text": final_text}
    if plan_json is not None:
        options["plan_json"] = plan_json
    if verify_json is not None:
        options["verify_json"] = verify_json
    if tool_plan is not None:
        options["tool_plan"] = tool_plan
    if models is not None:
        options["models"] = models
    response = admin.post(
        "/api/v1/providers",
        json={
            "name": name,
            "kind": "fake",
            "default_model": default_model,
            "adapter_options": options,
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    pid = str(response.json()["id"])
    cred = admin.post(
        f"/api/v1/providers/{pid}/credentials",
        json={"label": f"chiave {name}", "secret": secret},
        headers=headers,
    )
    assert cred.status_code == 201, cred.text
    return pid


def _write_file_provider(
    admin: TestClient,
    headers: dict[str, str],
    *,
    name: str,
    secret: str,
    verify_json: Any,
) -> str:
    return _provider(
        admin,
        headers,
        name=name,
        secret=secret,
        plan_json=PLAN_1,
        verify_json=verify_json,
        tool_plan=[{"tool": "fs.write", "arguments": {"path": "esito.txt", "content": "fatto\n"}}],
        final_text="Scritto esito.txt.",
    )


def _auto_run(
    operator: TestClient,
    headers: dict[str, str],
    project_id: str,
    *,
    verifier: dict[str, Any] | None = None,
    budget: dict[str, Any] | None = None,
) -> str:
    extra: dict[str, Any] = {"auto_prompt": True}
    if verifier is not None:
        extra["verifier"] = verifier
    return _start_run(
        operator,
        headers,
        project_id,
        task="Lavora sul progetto",
        autonomy="assisted",
        extra_input=extra,
        budget=budget if budget is not None else SMALL_BUDGET,
    )


def _events(container: AppContainer, run_id: str) -> list[EventRecord]:
    with container.db.session() as session:
        return list(
            session.scalars(
                select(EventRecord).where(EventRecord.run_id == run_id).order_by(EventRecord.seq.asc())
            )
        )


def _of_type(events: list[EventRecord], event_type: str) -> list[dict[str, Any]]:
    return [event.data for event in events if event.type == event_type]


def _steps(container: AppContainer, run_id: str) -> list[RunStep]:
    with container.db.session() as session:
        return list(
            session.scalars(select(RunStep).where(RunStep.run_id == run_id).order_by(RunStep.index.asc()))
        )


def _audit_actions(container: AppContainer) -> list[AuditEvent]:
    with container.db.session() as session:
        return list(session.scalars(select(AuditEvent).order_by(AuditEvent.created_at.asc())))


def _usage(operator: TestClient, headers: dict[str, str], run_id: str) -> list[dict[str, Any]]:
    response = operator.get(f"/api/v1/usage/events?run_id={run_id}", headers=headers)
    assert response.status_code == 200, response.text
    items: list[dict[str, Any]] = response.json()["items"]
    return items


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


# ===================================================================== unità
def test_verifier_label_is_truthful() -> None:
    assert (
        verifier_label(
            generator_provider_id="prov_a",
            generator_model="m1",
            verifier_provider_id="prov_a",
            verifier_model="m1",
        )
        == VERIFIER_SELF_REVIEW
    )
    # Provider diverso con stesso modello → indipendente.
    assert (
        verifier_label(
            generator_provider_id="prov_a",
            generator_model="m1",
            verifier_provider_id="prov_b",
            verifier_model="m1",
        )
        == VERIFIER_INDEPENDENT
    )
    # Stesso provider con modello diverso → indipendente.
    assert (
        verifier_label(
            generator_provider_id="prov_a",
            generator_model="m1",
            verifier_provider_id="prov_a",
            verifier_model="m2",
        )
        == VERIFIER_INDEPENDENT
    )
    # Target sconosciuto: mai dichiarare indipendenza senza prova.
    assert (
        verifier_label(
            generator_provider_id=None,
            generator_model="m1",
            verifier_provider_id="prov_b",
            verifier_model="m2",
        )
        == VERIFIER_SELF_REVIEW
    )


def test_parse_verification_keeps_runtime_label() -> None:
    independent = parse_verification(
        '{"status": "verified", "summary": "ok", '
        '"evidence": [{"kind": "reviewer", "summary": "ok", "passed": true}]}',
        round_no=1,
        verifier=VERIFIER_INDEPENDENT,
    )
    assert independent["status"] == "verified"
    assert independent["verifier"] == VERIFIER_INDEPENDENT
    invalid = parse_verification("non JSON", round_no=1, verifier=VERIFIER_INDEPENDENT)
    assert invalid["status"] == "unverified"
    assert invalid["verifier"] == VERIFIER_INDEPENDENT
    # Le regole sulle evidenze reali restano invariate con l'etichetta indipendente.
    applied = apply_evidence_rules(
        {
            "status": "verified",
            "evidence": [
                {
                    "kind": "reviewer",
                    "summary": "ok",
                    "passed": True,
                    "reference": None,
                    "artifact_id": None,
                }
            ],
            "verifier": VERIFIER_INDEPENDENT,
            "summary": "ok",
            "feedback": None,
        },
        [],
        plan_source="model",
    )
    assert applied["status"] == "unverified"
    assert applied["verifier"] == VERIFIER_INDEPENDENT


def test_verifier_settings_defaults_env_and_normalization(tmp_path: Path, monkeypatch: Any) -> None:
    defaults = make_settings(tmp_path / "defaults")
    assert defaults.verifier_provider_id is None
    assert defaults.verifier_model is None
    assert defaults.verifier_require_independent is False
    monkeypatch.setenv("MYAGENTD_VERIFIER_PROVIDER_ID", "  prov_env  ")
    monkeypatch.setenv("MYAGENTD_VERIFIER_MODEL", "  ")
    monkeypatch.setenv("MYAGENTD_VERIFIER_REQUIRE_INDEPENDENT", "true")
    configured = Settings()
    assert configured.verifier_provider_id == "prov_env"
    assert configured.verifier_model is None
    assert configured.verifier_require_independent is True


def test_verifier_config_precedence(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (container, _admin, _operator, _headers, _ws):
        container.settings.verifier_provider_id = "prov_env"
        container.settings.verifier_model = "model-env"
        container.settings.verifier_require_independent = True
        engine = container.runtime.engine
        from_settings = engine._verifier_config(SimpleNamespace(input={}))
        assert from_settings.provider_id == "prov_env"
        assert from_settings.model == "model-env"
        assert from_settings.require_independent is True
        # L'override del run vince campo per campo; i campi assenti ereditano.
        from_run = engine._verifier_config(
            SimpleNamespace(
                input={
                    "verifier": {
                        "provider_id": "prov_run",
                        "require_independent": False,
                    }
                }
            )
        )
        assert from_run.provider_id == "prov_run"
        assert from_run.model == "model-env"
        assert from_run.require_independent is False


# ===================================================================== default
def test_default_verifier_is_self_review_and_requires_real_evidence(tmp_path: Path) -> None:
    # Con evidenza reale (file dal checkpoint) → verified, etichetta self-review.
    with _env(tmp_path / "verified", **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        gen_id = _write_file_provider(
            admin,
            headers,
            name="Fake gen default",
            secret="sk-fake-gen-default",
            verify_json=VERIFY_OK,
        )
        run_id = _auto_run(operator, headers, project["id"])
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        verification = run["verification"]
        assert verification["status"] == "verified"
        assert verification["verifier"] == VERIFIER_SELF_REVIEW
        assert [item["kind"] for item in verification["evidence"]] == ["file", "reviewer"]
        assert "Evidenze: 2/2 passed (verifier: model_self_review; reali: 1/1)." in run["result"]["text"]
        verify_steps = [step for step in _steps(container, run_id) if step.kind == "verify"]
        assert len(verify_steps) == 1
        step = verify_steps[0]
        assert isinstance(step.input, dict)
        # Contesto separato: nessun tool e nessun messaggio del loop del generatore.
        assert step.input["tools"] == []
        assert step.input["messages"] == 2
        assert isinstance(step.output, dict)
        assert step.output["provider_id"] == gen_id
        events = _events(container, run_id)
        assert _of_type(events, "verification.updated") == [
            {
                "run_id": run_id,
                "status": "verified",
                "evidence_count": 2,
                "verifier": VERIFIER_SELF_REVIEW,
                "round": 1,
            }
        ]
    # Senza evidenza reale il verdetto "verified" del modello non basta.
    with _env(tmp_path / "no-real", **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name="Fake gen r0",
            secret="sk-fake-gen-r0",
            plan_json=PLAN_1,
            verify_json=VERIFY_OK,
            tool_plan=[{"tool": "fs.list", "arguments": {"path": "."}}],
            final_text="Elenco fatto.",
        )
        run_id = _auto_run(operator, headers, project["id"])
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        verification = run["verification"]
        assert verification["status"] == "unverified"
        assert verification["verifier"] == VERIFIER_SELF_REVIEW
        assert [item["kind"] for item in verification["evidence"]] == ["reviewer"]
        assert "nessuna evidenza reale passed=true" in verification["summary"]


# ===================================================================== indipendente
def test_independent_provider_is_selected_and_observed(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        # Il generatore direbbe "failed" se ricevesse la chiamata di verifica.
        gen_id = _write_file_provider(
            admin,
            headers,
            name="Fake generatore",
            secret="sk-fake-generatore",
            verify_json=VERIFY_FAIL,
        )
        verifier_id = _provider(
            admin,
            headers,
            name="Fake verifier",
            secret="sk-fake-verifier",
            verify_json=VERIFY_OK,
        )
        run_id = _auto_run(operator, headers, project["id"], verifier={"provider_id": verifier_id})
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        verification = run["verification"]
        assert verification["status"] == "verified"
        assert verification["verifier"] == VERIFIER_INDEPENDENT
        assert [item["kind"] for item in verification["evidence"]] == ["file", "reviewer"]
        assert "Evidenze: 2/2 passed (verifier: independent; reali: 1/1)." in run["result"]["text"]
        verify_steps = [step for step in _steps(container, run_id) if step.kind == "verify"]
        assert len(verify_steps) == 1
        verify_step = verify_steps[0]
        assert isinstance(verify_step.input, dict)
        assert verify_step.input["tools"] == []
        assert verify_step.input["messages"] == 2
        assert isinstance(verify_step.output, dict)
        assert verify_step.output["provider_id"] == verifier_id
        assert verify_step.output["provider_id"] != gen_id
        # La chiamata di verifica è stata davvero registrata sul provider verifier.
        usage = _usage(operator, headers, run_id)
        verify_usage = [item for item in usage if item["step_id"] == verify_step.id]
        assert len(verify_usage) == 1
        assert verify_usage[0]["provider_id"] == verifier_id
        assert int(verify_usage[0]["tokens_in"]) > 0
        assert Decimal(verify_usage[0]["cost_usd"]) > 0
        assert any(item["provider_id"] == gen_id for item in usage)
        events = _events(container, run_id)
        assert _of_type(events, "verification.updated") == [
            {
                "run_id": run_id,
                "status": "verified",
                "evidence_count": 2,
                "verifier": VERIFIER_INDEPENDENT,
                "round": 1,
            }
        ]
        assert [data["outcome"] for data in _of_type(events, "loop.round.finished")] == ["verified"]


def test_independent_model_same_provider(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        gen_id = _write_file_provider(
            admin,
            headers,
            name="Fake gen modelli",
            secret="sk-fake-gen-modelli",
            verify_json=VERIFY_OK,
        )
        run_id = _auto_run(operator, headers, project["id"], verifier={"model": "fake-fast"})
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        verification = run["verification"]
        assert verification["status"] == "verified"
        assert verification["verifier"] == VERIFIER_INDEPENDENT
        assert "Verifica (verified)" in run["result"]["text"]
        verify_steps = [step for step in _steps(container, run_id) if step.kind == "verify"]
        assert len(verify_steps) == 1
        assert isinstance(verify_steps[0].output, dict)
        assert verify_steps[0].output["provider_id"] == gen_id
        assert verify_steps[0].output["model"] == "fake-fast"
        # Il generatore resta sul suo modello (fake-chat).
        plan_step = next(step for step in _steps(container, run_id) if step.kind == "plan")
        assert isinstance(plan_step.output, dict)
        assert plan_step.output["model"] == "fake-chat"
        # Il target del verifier non contamina il checkpoint del generatore.
        with container.db.session() as session:
            stored = session.get(Run, run_id)
            assert stored is not None and isinstance(stored.checkpoint, dict)
            assert stored.checkpoint["model"] == "fake-chat"
            assert stored.checkpoint["provider_id"] == gen_id
        events = _events(container, run_id)
        assert _of_type(events, "verification.updated")[0]["verifier"] == VERIFIER_INDEPENDENT


def test_settings_verifier_and_run_override_precedence(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        gen_id = _write_file_provider(
            admin,
            headers,
            name="Fake gen settings",
            secret="sk-fake-gen-settings",
            verify_json=VERIFY_OK,
        )
        verifier_id = _provider(
            admin,
            headers,
            name="Fake verifier settings",
            secret="sk-fake-verifier-settings",
            verify_json=VERIFY_OK,
        )
        # Configurazione da settings (stessa lettura di MYAGENTD_VERIFIER_*).
        container.settings.verifier_provider_id = verifier_id
        run_id = _auto_run(operator, headers, project["id"])
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        assert run["verification"]["status"] == "verified"
        assert run["verification"]["verifier"] == VERIFIER_INDEPENDENT
        verify_step = next(step for step in _steps(container, run_id) if step.kind == "verify")
        assert isinstance(verify_step.output, dict)
        assert verify_step.output["provider_id"] == verifier_id
        # L'override del run vince sulle settings: provider = generatore → self-review
        # onesto (non "independent").
        (ws / "esito.txt").unlink()
        run_id2 = _auto_run(operator, headers, project["id"], verifier={"provider_id": gen_id})
        run2 = _wait(operator, headers, run_id2)
        assert run2["status"] == "completed", run2
        assert run2["verification"]["status"] == "verified"
        assert run2["verification"]["verifier"] == VERIFIER_SELF_REVIEW
        verify_step2 = next(step for step in _steps(container, run_id2) if step.kind == "verify")
        assert isinstance(verify_step2.output, dict)
        assert verify_step2.output["provider_id"] == gen_id


# ===================================================================== fail-closed
def test_fail_closed_when_independent_verifier_unavailable(tmp_path: Path) -> None:
    with _env(tmp_path / "disabled", **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name="Fake gen disabled",
            secret="sk-fake-gen-disabled",
            plan_json=PLAN_1,
            verify_json=VERIFY_FAIL,
            tool_plan=[{"tool": "fs.write", "arguments": {"path": "esito.txt", "content": "fatto\n"}}],
            final_text="Scritto.",
        )
        verifier_id = _provider(
            admin,
            headers,
            name="Fake verifier spento",
            secret="sk-fake-verifier-spento",
            verify_json=VERIFY_OK,
        )
        disabled = admin.post(f"/api/v1/providers/{verifier_id}/disable", headers=headers)
        assert disabled.status_code == 200, disabled.text
        run_id = _auto_run(operator, headers, project["id"], verifier={"provider_id": verifier_id})
        run = _wait(operator, headers, run_id)
        # Il run non crasha: completa con verifica fail-closed, mai self-review silenzioso.
        assert run["status"] == "completed", run
        assert run["error"] is None
        verification = run["verification"]
        assert verification["status"] == "unverified"
        assert verification["status"] != "verified"
        assert verification["verifier"] == VERIFIER_INDEPENDENT_UNAVAILABLE
        assert verification["summary"].startswith("Verifica indipendente non disponibile")
        assert "verifier indipendente non disponibile" in (verification["feedback"] or "")
        # Evidenze reali del generatore conservate; nessun verdetto reviewer inventato.
        assert [item["kind"] for item in verification["evidence"]] == ["file"]
        text = run["result"]["text"]
        assert "Verifica (unverified)" in text
        assert "Verifica (verified)" not in text
        assert "verifier: independent_unavailable" in text
        # Nessuna chiamata di verifica su nessun provider.
        assert [step for step in _steps(container, run_id) if step.kind == "verify"] == []
        events = _events(container, run_id)
        assert _of_type(events, "verification.updated") == [
            {
                "run_id": run_id,
                "status": "unverified",
                "evidence_count": 1,
                "verifier": VERIFIER_INDEPENDENT_UNAVAILABLE,
                "round": 1,
            }
        ]
        assert [data["outcome"] for data in _of_type(events, "loop.round.finished")] == ["error"]
        audits = _audit_actions(container)
        unavailable = [row for row in audits if row.action == "run.verifier.unavailable"]
        assert len(unavailable) == 1
        details = unavailable[0].details
        assert details["reason"] == "verifier_unavailable"
        assert details["code"] == "provider_unavailable"
        assert details["provider_id"] == verifier_id
        assert details["verifier"] == VERIFIER_INDEPENDENT_UNAVAILABLE
        updated = [row for row in audits if row.action == "run.verification.updated"]
        assert updated[-1].details["verifier"] == VERIFIER_INDEPENDENT_UNAVAILABLE
    # Provider configurato ma inesistente → stesso fail-closed.
    with _env(tmp_path / "missing", **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _write_file_provider(
            admin,
            headers,
            name="Fake gen missing",
            secret="sk-fake-gen-missing",
            verify_json=VERIFY_FAIL,
        )
        run_id = _auto_run(operator, headers, project["id"], verifier={"provider_id": "prov_inesistente"})
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        assert run["verification"]["status"] == "unverified"
        assert run["verification"]["verifier"] == VERIFIER_INDEPENDENT_UNAVAILABLE
        assert [step for step in _steps(container, run_id) if step.kind == "verify"] == []


def test_require_independent_is_enforced(tmp_path: Path) -> None:
    # Require independence senza alcun verifier configurato → fail-closed pre-call.
    with _env(tmp_path / "unconfigured", verifier_require_independent=True, **TIMING) as (
        container,
        admin,
        operator,
        headers,
        ws,
    ):
        project = _make_project(operator, headers, ws)
        _write_file_provider(
            admin,
            headers,
            name="Fake gen req",
            secret="sk-fake-gen-req",
            verify_json=VERIFY_OK,
        )
        run_id = _auto_run(operator, headers, project["id"])
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        verification = run["verification"]
        assert verification["status"] == "unverified"
        assert verification["verifier"] == VERIFIER_INDEPENDENT_UNAVAILABLE
        assert "non configurato" in (verification["feedback"] or "")
        assert [step for step in _steps(container, run_id) if step.kind == "verify"] == []
        audits = _audit_actions(container)
        unavailable = [row for row in audits if row.action == "run.verifier.unavailable"]
        assert unavailable[-1].details["reason"] == "verifier_not_configured"
    # Require independence con verifier configurato uguale al generatore → fail-closed.
    with _env(tmp_path / "same", **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        gen_id = _write_file_provider(
            admin,
            headers,
            name="Fake gen same",
            secret="sk-fake-gen-same",
            verify_json=VERIFY_OK,
        )
        run_id = _auto_run(
            operator,
            headers,
            project["id"],
            verifier={"provider_id": gen_id, "require_independent": True},
        )
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        verification = run["verification"]
        assert verification["status"] == "unverified"
        assert verification["verifier"] == VERIFIER_INDEPENDENT_UNAVAILABLE
        assert "provider/modello del generatore" in (verification["feedback"] or "")
        # Il verdetto "verified" del (auto)revisore viene scartato: nessun falso verified.
        assert "Verifica (verified)" not in run["result"]["text"]
        assert [step for step in _steps(container, run_id) if step.kind == "verify"] == []
        audits = _audit_actions(container)
        unavailable = [row for row in audits if row.action == "run.verifier.unavailable"]
        details = unavailable[-1].details
        assert details["reason"] == "verifier_not_independent"
        assert details["generator_provider_id"] == gen_id
        assert details["verifier_provider_id"] == gen_id


# ===================================================================== evidenze/parse
def test_independent_invalid_json_is_unverified(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _write_file_provider(
            admin,
            headers,
            name="Fake gen invalid",
            secret="sk-fake-gen-invalid",
            verify_json=VERIFY_FAIL,
        )
        verifier_id = _provider(
            admin,
            headers,
            name="Fake verifier invalid",
            secret="sk-fake-verifier-invalid",
            verify_json="non e' JSON",
        )
        run_id = _auto_run(operator, headers, project["id"], verifier={"provider_id": verifier_id})
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        verification = run["verification"]
        assert verification["status"] == "unverified"
        assert verification["status"] != "verified"
        assert verification["verifier"] == VERIFIER_INDEPENDENT
        assert "non parsabile" in verification["summary"]
        # Reviewer non parsabile → nessuna evidenza reviewer; resta solo quella reale.
        assert [item["kind"] for item in verification["evidence"]] == ["file"]
        assert "Verifica (unverified)" in run["result"]["text"]
        events = _events(container, run_id)
        assert _of_type(events, "verification.updated") == [
            {
                "run_id": run_id,
                "status": "unverified",
                "evidence_count": 1,
                "verifier": VERIFIER_INDEPENDENT,
                "round": 1,
            }
        ]
        assert [data["outcome"] for data in _of_type(events, "loop.round.finished")] == ["needs_work"]


def test_independent_evidence_rules_unchanged(tmp_path: Path) -> None:
    # Nessuna evidenza reale (solo fs.list R0) → unverified anche se il revisore dice verified.
    with _env(tmp_path / "no-real", **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name="Fake gen no-real",
            secret="sk-fake-gen-no-real",
            plan_json=PLAN_1,
            verify_json=VERIFY_FAIL,
            tool_plan=[{"tool": "fs.list", "arguments": {"path": "."}}],
            final_text="Elenco.",
        )
        verifier_id = _provider(
            admin,
            headers,
            name="Fake verifier no-real",
            secret="sk-fake-verifier-no-real",
            verify_json=VERIFY_OK,
        )
        run_id = _auto_run(operator, headers, project["id"], verifier={"provider_id": verifier_id})
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        verification = run["verification"]
        assert verification["status"] == "unverified"
        assert verification["verifier"] == VERIFIER_INDEPENDENT
        assert [item["kind"] for item in verification["evidence"]] == ["reviewer"]
        assert "nessuna evidenza reale passed=true" in verification["summary"]
        events = _events(container, run_id)
        assert _of_type(events, "verification.updated")[0]["status"] == "unverified"
    # Comando fallito (exit 3) → failed anche con revisore indipendente che dice verified.
    with _env(tmp_path / "cmd-fail", **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name="Fake gen cmd-fail",
            secret="sk-fake-gen-cmd-fail",
            plan_json=PLAN_1,
            verify_json=VERIFY_FAIL,
            tool_plan=[{"tool": "shell.exec", "arguments": {"argv": ["sh", "-c", "exit 3"]}}],
            final_text="Comando fallito.",
        )
        verifier_id = _provider(
            admin,
            headers,
            name="Fake verifier cmd-fail",
            secret="sk-fake-verifier-cmd-fail",
            verify_json=VERIFY_OK,
        )
        run_id = _auto_run(operator, headers, project["id"], verifier={"provider_id": verifier_id})
        _wait(operator, headers, run_id, target="waiting_approval")
        _approve_pending(operator, headers, run_id)
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        verification = run["verification"]
        assert verification["status"] == "failed"
        assert verification["status"] != "verified"
        assert verification["verifier"] == VERIFIER_INDEPENDENT
        assert verification["summary"].startswith("Evidenza reale fallita:")
        evidence = verification["evidence"]
        assert [item["kind"] for item in evidence] == ["command", "reviewer"]
        assert evidence[0]["passed"] is False
        assert evidence[1]["passed"] is True
        assert "Verifica (failed)" in run["result"]["text"]
        events = _events(container, run_id)
        assert [data["outcome"] for data in _of_type(events, "loop.round.finished")] == ["needs_work"]


# ===================================================================== usage/budget
def test_independent_verifier_usage_and_budget(tmp_path: Path) -> None:
    # a) usage/costo del verifier contano nel run e sono registrati sul provider verifier.
    with _env(tmp_path / "usage", **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _write_file_provider(
            admin,
            headers,
            name="Fake gen usage",
            secret="sk-fake-gen-usage",
            verify_json=VERIFY_FAIL,
        )
        verifier_id = _provider(
            admin,
            headers,
            name="Fake verifier usage",
            secret="sk-fake-verifier-usage",
            verify_json=VERIFY_OK,
        )
        run_id = _auto_run(operator, headers, project["id"], verifier={"provider_id": verifier_id})
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        assert run["verification"]["status"] == "verified"
        verify_step = next(step for step in _steps(container, run_id) if step.kind == "verify")
        usage = _usage(operator, headers, run_id)
        verify_usage = [item for item in usage if item["step_id"] == verify_step.id]
        assert len(verify_usage) == 1
        assert verify_usage[0]["provider_id"] == verifier_id
        assert int(verify_usage[0]["tokens_in"]) > 0 and int(verify_usage[0]["tokens_out"]) > 0
        assert Decimal(verify_usage[0]["cost_usd"]) > 0
        total_tokens_in = sum(int(item["tokens_in"]) for item in usage)
        total_tokens_out = sum(int(item["tokens_out"]) for item in usage)
        total_cost = sum((Decimal(item["cost_usd"]) for item in usage), Decimal("0"))
        assert int(run["usage"]["tokens_in"]) == total_tokens_in
        assert int(run["usage"]["tokens_out"]) == total_tokens_out
        assert Decimal(run["usage"]["cost_usd"]) == total_cost
        assert int(run["usage"]["tokens_in"]) > int(verify_usage[0]["tokens_in"])
        # b) il verifier consuma una iterazione del budget (bloccato prima della chiamata).
    with _env(tmp_path / "iterations", **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _write_file_provider(
            admin,
            headers,
            name="Fake gen iter",
            secret="sk-fake-gen-iter",
            verify_json=VERIFY_FAIL,
        )
        verifier_id = _provider(
            admin,
            headers,
            name="Fake verifier iter",
            secret="sk-fake-verifier-iter",
            verify_json=VERIFY_OK,
        )
        # plan(1) + task tool(2) + task final(3) → il verifier sarebbe la 4ª chiamata.
        run_id = _auto_run(
            operator,
            headers,
            project["id"],
            verifier={"provider_id": verifier_id},
            budget={"max_iterations": 3, "max_loop_rounds": 1},
        )
        run = _wait(operator, headers, run_id)
        assert run["status"] == "budget_exhausted", run
        assert run["error"]["code"] == "budget_exhausted"
        assert run["counters"]["iterations"] == 3
        assert run["verification"]["status"] != "verified"
        assert [step for step in _steps(container, run_id) if step.kind == "verify"] == []
        events = _events(container, run_id)
        assert _of_type(events, "verification.updated") == []
        assert [data["outcome"] for data in _of_type(events, "loop.round.finished")] == ["budget"]
    # c) il costo del verifier indipendente conta in max_cost_usd.
    huge_pricing = {
        "id": "fake-chat",
        "pricing": {"input_per_mtok": "1000000", "output_per_mtok": "1000000"},
    }
    with _env(tmp_path / "cost", **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _write_file_provider(
            admin,
            headers,
            name="Fake gen cost",
            secret="sk-fake-gen-cost",
            verify_json=VERIFY_FAIL,
        )
        verifier_id = _provider(
            admin,
            headers,
            name="Fake verifier cost",
            secret="sk-fake-verifier-cost",
            verify_json=VERIFY_FAIL,
            models=[huge_pricing],
        )
        run_id = _auto_run(
            operator,
            headers,
            project["id"],
            verifier={"provider_id": verifier_id},
            budget={"max_loop_rounds": 2, "max_iterations": 14, "max_cost_usd": "1"},
        )
        run = _wait(operator, headers, run_id)
        assert run["status"] == "budget_exhausted", run
        assert run["error"]["code"] == "budget_exhausted"
        # Il verifier (round 1) è stato chiamato e il suo costo ha sforato il budget
        # prima del replan del round 2.
        assert Decimal(run["usage"]["cost_usd"]) >= Decimal("1")
        assert [step for step in _steps(container, run_id) if step.kind == "verify"]
        assert run["verification"]["verifier"] == VERIFIER_INDEPENDENT
        assert run["verification"]["status"] == "failed"
        events = _events(container, run_id)
        assert [data["outcome"] for data in _of_type(events, "loop.round.finished")] == [
            "needs_work",
            "budget",
        ]
        assert [data["verifier"] for data in _of_type(events, "verification.updated")] == [
            VERIFIER_INDEPENDENT
        ]


# ===================================================================== validazione override
def test_run_input_verifier_override_validation_errors(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (_container, _admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        invalid_inputs: list[dict[str, Any]] = [
            {"task": "x", "auto_prompt": True, "verifier": "non-oggetto"},
            {"task": "x", "auto_prompt": True, "verifier": ["provider_id"]},
            {"task": "x", "auto_prompt": True, "verifier": {"provider_id": "p", "altro": 1}},
            {"task": "x", "auto_prompt": True, "verifier": {"provider_id": ""}},
            {"task": "x", "auto_prompt": True, "verifier": {"provider_id": 123}},
            {"task": "x", "auto_prompt": True, "verifier": {"provider_id": "p" * 201}},
            {"task": "x", "auto_prompt": True, "verifier": {"model": "  "}},
            {"task": "x", "auto_prompt": True, "verifier": {"require_independent": "si"}},
            # Override senza auto_prompt → rifiutato, non ignorato in silenzio.
            {"task": "x", "verifier": {"provider_id": "p"}},
        ]
        for input_data in invalid_inputs:
            response = operator.post(
                "/api/v1/runs",
                json={"kind": "agent", "project_id": project["id"], "input": input_data},
                headers=idem_headers(headers),
            )
            assert response.status_code == 400, (input_data, response.text)
            assert response.json()["code"] == "validation_error", response.text
