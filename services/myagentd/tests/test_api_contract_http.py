"""Contratto HTTP: status, header e idempotenza delle operazioni (task-1).

Copre:
- `POST /events/ticket` → 201 + `Cache-Control: no-store`;
- `POST /runs/{id}/pause|resume|cancel` → 202 con body JSON invariato;
- `POST /runs` → Idempotency-Key obbligatoria, 202 + `Location` (anche replay);
- `POST /runs/{id}/retry` → Idempotency-Key opzionale, 202 + `Location`;
- `POST /approvals/{id}/decision` → Idempotency-Key obbligatoria via run_action;
- ETag `"<plan_version>"` su `GET /runs/{id}` e `PATCH /runs/{id}/plan`;
- idempotenza opzionale su tutte le POST che la dichiarano in OpenAPI;
- `since` su `GET /runs`; `step_id` nell'EventEnvelope SSE.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from myagentd.core.container import AppContainer
from myagentd.core.logging import iso_z, utc_now
from myagentd.db.models import IdempotencyKey

from test_auto_prompt import PLAN_1, VERIFY_OK
from test_harness import _env, _make_fake_provider, _make_project, _wait, _wait_approval
from test_plan_review import MANUAL_PLAN, _provider

TIMING = {"event_poll_seconds": 0.03, "event_stream_max_seconds": 0.6, "event_heartbeat_seconds": 1.0}
WORKFLOW_YAML = (
    "name: Revisione idem\n"
    "nodes:\n"
    "  - id: start\n"
    "    type: start\n"
    "    next: done\n"
    "  - id: done\n"
    "    type: end\n"
)
_UNSET = object()


# --------------------------------------------------------------------- helper
def _auth(
    headers: dict[str, str], key: str | None = None, extra: dict[str, str] | None = None
) -> dict[str, str]:
    merged = dict(headers)
    if key is not None:
        merged["Idempotency-Key"] = key
    if extra:
        merged.update(extra)
    return merged


def _call(
    client: TestClient,
    method: str,
    url: str,
    *,
    headers: dict[str, str],
    key: str | None = None,
    json_body: Any = _UNSET,
    extra: dict[str, str] | None = None,
) -> Any:
    kwargs: dict[str, Any] = {"headers": _auth(headers, key, extra)}
    if json_body is not _UNSET:
        kwargs["json"] = json_body
    return client.request(method, url, **kwargs)


def _run_payload(
    project_id: str,
    *,
    task: str = "Leggi README.md e riassumi.",
    autonomy: str | None = None,
    budget: dict[str, Any] | None = None,
    **extra_input: Any,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "kind": "agent",
        "project_id": project_id,
        "input": {"task": task, **extra_input},
    }
    if autonomy is not None:
        payload["autonomy"] = autonomy
    if budget is not None:
        payload["budget"] = budget
    return payload


def _start_run(
    operator: TestClient,
    headers: dict[str, str],
    payload: dict[str, Any],
    *,
    key: str | None = None,
) -> Any:
    return _call(operator, "POST", "/api/v1/runs", headers=headers, key=key, json_body=payload)


def _start_run_ok(
    operator: TestClient,
    headers: dict[str, str],
    payload: dict[str, Any],
    *,
    key: str | None = None,
) -> str:
    response = _start_run(operator, headers, payload, key=key)
    assert response.status_code == 202, response.text
    run_id: str = response.json()["id"]
    return run_id


def _assert_replay(
    client: TestClient,
    method: str,
    url: str,
    *,
    headers: dict[str, str],
    key: str,
    expected_status: int,
    json_body: Any = _UNSET,
    expected_headers: tuple[str, ...] = (),
) -> Any:
    first = _call(client, method, url, headers=headers, key=key, json_body=json_body)
    assert first.status_code == expected_status, first.text
    replay = _call(client, method, url, headers=headers, key=key, json_body=json_body)
    assert replay.status_code == expected_status, replay.text
    assert replay.json() == first.json()
    for name in expected_headers:
        assert first.headers.get(name), f"{name} mancante nella risposta originale"
        assert replay.headers.get(name) == first.headers[name], f"{name} diverso nel replay"
    return first


def _assert_conflict(
    client: TestClient,
    method: str,
    url: str,
    *,
    headers: dict[str, str],
    key: str,
    json_body: Any = _UNSET,
) -> None:
    response = _call(client, method, url, headers=headers, key=key, json_body=json_body)
    assert response.status_code == 409, response.text
    assert response.json()["code"] == "idempotency_conflict"


def _parse_sse(text: str) -> list[dict[str, Any]]:
    frames: list[dict[str, Any]] = []
    for block in text.strip().split("\n\n"):
        if not block.strip() or block.startswith(":"):
            continue
        event: str | None = None
        data: dict[str, Any] | None = None
        for line in block.splitlines():
            if line.startswith("event: "):
                event = line[len("event: ") :]
            elif line.startswith("data: "):
                data = json.loads(line[len("data: ") :])
        if event is not None and data is not None:
            frames.append({"event": event, "data": data})
    return frames


def _idem_row(container: AppContainer, scope: str, key: str) -> IdempotencyKey | None:
    with container.db.session() as session:
        return session.get(IdempotencyKey, (scope, key))


# ============================================================== ticket SSE
def test_events_ticket_returns_201_and_no_store(tmp_path: Path) -> None:
    with _env(tmp_path) as (_container, _admin, operator, headers, _ws):
        ticket = operator.post("/api/v1/events/ticket", headers=headers)
        assert ticket.status_code == 201, ticket.text
        assert ticket.headers["cache-control"] == "no-store"
        assert ticket.headers["content-type"].startswith("application/json")
        body = ticket.json()
        assert body["ticket"].startswith("tkt_")
        assert body["expires_at"].endswith("Z")


# ============================================================== pause/resume/cancel
def test_pause_resume_cancel_return_202_with_json_body(tmp_path: Path) -> None:
    with _env(tmp_path) as (_container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _make_fake_provider(
            admin,
            headers,
            tool_plan=[{"tool": "shell.exec", "arguments": {"argv": ["echo", "x"]}}],
            final_text="Fine.",
            secret="sk-fake-contract-pause-11111111",
        )
        run_id = _start_run_ok(operator, headers, _run_payload(project["id"]), key="contract-pause-run")
        _wait_approval(operator, headers, run_id)

        paused = operator.post(f"/api/v1/runs/{run_id}/pause", headers=headers)
        assert paused.status_code == 202, paused.text
        assert paused.headers["content-type"].startswith("application/json")
        pbody = paused.json()
        assert pbody["id"] == run_id and pbody["status"] == "paused"
        assert pbody["pause_reason"] == "user"
        assert isinstance(pbody["steps"], list) and "counters" in pbody

        resumed = operator.post(f"/api/v1/runs/{run_id}/resume", headers=headers)
        assert resumed.status_code == 202, resumed.text
        assert resumed.headers["content-type"].startswith("application/json")
        rbody = resumed.json()
        assert rbody["id"] == run_id and rbody["status"] == "queued"
        assert rbody["pause_reason"] is None
        _wait_approval(operator, headers, run_id)

        cancelled = operator.post(f"/api/v1/runs/{run_id}/cancel", json={"reason": "basta"}, headers=headers)
        assert cancelled.status_code == 202, cancelled.text
        assert cancelled.headers["content-type"].startswith("application/json")
        cbody = cancelled.json()
        assert cbody["id"] == run_id and cbody["status"] == "cancelled"
        assert "steps" in cbody and "counters" in cbody


# ============================================================== POST /runs
def test_runs_create_requires_idempotency_location_and_replay(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _make_fake_provider(
            admin,
            headers,
            tool_plan=[{"tool": "fs.read", "arguments": {"path": "README.md"}}],
            final_text="Letto.",
            secret="sk-fake-contract-runs-11111111",
        )
        payload = _run_payload(project["id"])

        missing = operator.post("/api/v1/runs", json=payload, headers=headers)
        assert missing.status_code == 400, missing.text
        assert missing.json()["code"] == "validation_error"
        assert operator.get("/api/v1/runs", headers=headers).json()["items"] == []

        first = operator.post("/api/v1/runs", json=payload, headers=_auth(headers, "contract-runs-create-1"))
        assert first.status_code == 202, first.text
        run_id = first.json()["id"]
        assert first.headers["location"] == f"/api/v1/runs/{run_id}"

        replay = operator.post("/api/v1/runs", json=payload, headers=_auth(headers, "contract-runs-create-1"))
        assert replay.status_code == 202, replay.text
        assert replay.json() == first.json()
        assert replay.headers["location"] == first.headers["location"]
        assert _idem_row(container, "runs.create", "contract-runs-create-1") is not None
        items = operator.get("/api/v1/runs", headers=headers).json()["items"]
        assert [item["id"] for item in items] == [run_id]

        conflict = operator.post(
            "/api/v1/runs",
            json=_run_payload(project["id"], task="Un altro compito"),
            headers=_auth(headers, "contract-runs-create-1"),
        )
        assert conflict.status_code == 409, conflict.text
        assert conflict.json()["code"] == "idempotency_conflict"
        assert len(operator.get("/api/v1/runs", headers=headers).json()["items"]) == 1


# ============================================================== retry
def test_run_retry_optional_idempotency_and_location(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _make_fake_provider(
            admin,
            headers,
            tool_plan=[{"tool": "fs.list", "arguments": {"path": "."}}],
            final_text="non raggiunto",
            secret="sk-fake-contract-retry-11111111",
        )
        payload = _run_payload(project["id"], task="Budget", budget={"max_iterations": 1})
        run1 = _start_run_ok(operator, headers, payload, key="contract-retry-seed-1")
        run2 = _start_run_ok(operator, headers, payload, key="contract-retry-seed-2")
        assert _wait(operator, headers, run1)["status"] == "budget_exhausted"
        assert _wait(operator, headers, run2)["status"] == "budget_exhausted"

        # Senza header: opzionale, 202 + Location del nuovo run.
        plain = operator.post(f"/api/v1/runs/{run1}/retry", headers=headers)
        assert plain.status_code == 202, plain.text
        assert plain.headers["location"] == f"/api/v1/runs/{plain.json()['id']}"

        # Con header: replay identico (status, body, Location).
        keyed = operator.post(f"/api/v1/runs/{run2}/retry", headers=_auth(headers, "contract-runs-retry-1"))
        assert keyed.status_code == 202, keyed.text
        new_id = keyed.json()["id"]
        assert new_id != run2
        assert keyed.headers["location"] == f"/api/v1/runs/{new_id}"
        replay = operator.post(f"/api/v1/runs/{run2}/retry", headers=_auth(headers, "contract-runs-retry-1"))
        assert replay.status_code == 202, replay.text
        assert replay.json() == keyed.json()
        assert replay.headers["location"] == keyed.headers["location"]
        row = _idem_row(container, "runs.retry", "contract-runs-retry-1")
        assert row is not None and row.response_status == 202

        # Stessa chiave su un altro run → conflict (run_id incluso nel body hash).
        _assert_conflict(
            operator,
            "POST",
            f"/api/v1/runs/{run1}/retry",
            headers=headers,
            key="contract-runs-retry-1",
        )


# ============================================================== approvals decision
def test_approval_decision_idempotency_required_replay_and_conflict(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _make_fake_provider(
            admin,
            headers,
            tool_plan=[{"tool": "shell.exec", "arguments": {"argv": ["echo", "ok"]}}],
            final_text="Fatto.",
            secret="sk-fake-contract-decision-11111111",
        )
        run_id = _start_run_ok(operator, headers, _run_payload(project["id"]), key="contract-decision-run")
        approval = _wait_approval(operator, headers, run_id)
        url = f"/api/v1/approvals/{approval['id']}/decision"
        body = {"decision": "approve", "expected_hash": approval["hash"], "note": "ok"}

        missing = operator.post(url, json=body, headers=headers)
        assert missing.status_code == 400, missing.text
        assert missing.json()["code"] == "validation_error"
        assert (
            operator.get(f"/api/v1/approvals/{approval['id']}", headers=headers).json()["status"] == "pending"
        )

        first = operator.post(url, json=body, headers=_auth(headers, "contract-decision-1"))
        assert first.status_code == 200, first.text
        assert first.headers["content-type"].startswith("application/json")
        assert first.json()["status"] == "approved"

        replay = operator.post(url, json=body, headers=_auth(headers, "contract-decision-1"))
        assert replay.status_code == 200, replay.text
        assert replay.json() == first.json()

        conflict = operator.post(
            url,
            json={**body, "decision": "deny"},
            headers=_auth(headers, "contract-decision-1"),
        )
        assert conflict.status_code == 409, conflict.text
        assert conflict.json()["code"] == "idempotency_conflict"
        row = _idem_row(container, "approvals.decision", "contract-decision-1")
        assert row is not None and row.response_status == 200


# ============================================================== ETag run/piano
def test_run_get_etag_and_plan_patch_etag(tmp_path: Path) -> None:
    with _env(tmp_path) as (_container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name="Fake contract etag",
            secret="sk-fake-contract-etag-11111111",
            tool_plan=[{"tool": "fs.write", "arguments": {"path": "esito.txt", "content": "fatto\n"}}],
            final_text="Fatto.",
            plan_json=PLAN_1,
            verify_json=VERIFY_OK,
        )
        run_id = _start_run_ok(
            operator,
            headers,
            _run_payload(
                project["id"],
                task="Elenca i file della root",
                auto_prompt=True,
                plan_review=True,
            ),
            key="contract-etag-run",
        )
        run = _wait(operator, headers, run_id, target="paused")
        assert run["status"] == "paused" and run["pause_reason"] == "plan_review"
        assert run["plan_version"] == 1

        got = operator.get(f"/api/v1/runs/{run_id}", headers=headers)
        assert got.status_code == 200
        assert got.headers["etag"] == '"1"'
        assert got.json()["plan_version"] == 1

        url = f"/api/v1/runs/{run_id}/plan"
        plan_body = {"plan": MANUAL_PLAN, "reason": "aggiungo due task"}
        patched = operator.patch(url, json=plan_body, headers=_auth(headers, None, {"If-Match": '"1"'}))
        assert patched.status_code == 200, patched.text
        assert patched.headers["etag"] == '"2"'
        assert patched.json()["plan_version"] == 2
        assert operator.get(f"/api/v1/runs/{run_id}", headers=headers).headers["etag"] == '"2"'

        # Semantica If-Match invariata: `N`, `W/"N"`, `*`.
        for if_match, expected_version in (("2", 3), ('W/"3"', 4), ("*", 5)):
            response = operator.patch(
                url,
                json={"plan": MANUAL_PLAN},
                headers=_auth(headers, None, {"If-Match": if_match}),
            )
            assert response.status_code == 200, response.text
            assert response.headers["etag"] == f'"{expected_version}"'
            assert response.json()["plan_version"] == expected_version

        missing = operator.patch(url, json={"plan": MANUAL_PLAN}, headers=headers)
        assert missing.status_code == 412
        assert missing.json()["code"] == "precondition_failed"
        wrong = operator.patch(
            url, json={"plan": MANUAL_PLAN}, headers=_auth(headers, None, {"If-Match": '"99"'})
        )
        assert wrong.status_code == 409
        assert wrong.json()["code"] == "plan_version_conflict"


# ============================================================== GET /runs since
def test_list_runs_since_filter_and_validation(tmp_path: Path) -> None:
    with _env(tmp_path) as (_container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _make_fake_provider(
            admin,
            headers,
            tool_plan=[
                {
                    "tool": "ask",
                    "arguments": {"question": "Quale file?", "options": ["README.md", "notes.txt"]},
                }
            ],
            final_text="Fatto.",
            secret="sk-fake-contract-since-11111111",
        )
        payload = _run_payload(project["id"], autonomy="autonomous")
        run1 = _start_run_ok(operator, headers, payload, key="contract-since-run-1")
        _wait(operator, headers, run1, target="waiting_input")
        marker = iso_z(utc_now())
        time.sleep(0.01)
        run2 = _start_run_ok(
            operator,
            headers,
            _run_payload(project["id"], autonomy="autonomous", task="Secondo"),
            key="contract-since-run-2",
        )
        _wait(operator, headers, run2, target="waiting_input")

        filtered = operator.get("/api/v1/runs", params={"since": marker}, headers=headers)
        assert filtered.status_code == 200, filtered.text
        assert [item["id"] for item in filtered.json()["items"]] == [run2]
        all_runs = operator.get("/api/v1/runs", headers=headers)
        assert all_runs.status_code == 200
        assert {run1, run2} <= {item["id"] for item in all_runs.json()["items"]}

        invalid = operator.get("/api/v1/runs", params={"since": "non-una-data"}, headers=headers)
        assert invalid.status_code == 400, invalid.text
        assert invalid.json()["code"] == "validation_error"


# ============================================================== EventEnvelope step_id
def test_event_envelope_includes_step_id_and_keeps_project_id(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (_container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _make_fake_provider(
            admin,
            headers,
            tool_plan=[
                {
                    "tool": "ask",
                    "arguments": {"question": "Quale file?", "options": ["README.md"]},
                }
            ],
            final_text="Fatto.",
            secret="sk-fake-contract-sse-11111111",
        )
        run_id = _start_run_ok(
            operator,
            headers,
            _run_payload(project["id"], autonomy="autonomous"),
            key="contract-sse-run",
        )
        _wait(operator, headers, run_id, target="waiting_input")

        stream = operator.get(f"/api/v1/events?run_id={run_id}", headers=headers)
        assert stream.status_code == 200, stream.text
        frames = _parse_sse(stream.text)
        assert frames, stream.text
        envelopes = [frame["data"] for frame in frames]
        with_step = [
            envelope
            for envelope in envelopes
            if isinstance(envelope["data"].get("step_id"), str) and envelope["data"]["step_id"]
        ]
        assert with_step, [frame["event"] for frame in frames]
        for envelope in with_step:
            assert envelope["step_id"] == envelope["data"]["step_id"]
        assert all(envelope.get("project_id") == project["id"] for envelope in envelopes)
        run_status = [frame["data"] for frame in frames if frame["event"] == "run.status"]
        assert run_status
        assert all("step_id" not in envelope for envelope in run_status)

        # POST /runs/{id}/input resta idempotente (opzionale): replay e conflict.
        run = operator.get(f"/api/v1/runs/{run_id}", headers=headers).json()
        pending = run["pending_input"]
        input_url = f"/api/v1/runs/{run_id}/input"
        input_body = {"input_id": pending["input_id"], "text": "README.md"}
        first = operator.post(input_url, json=input_body, headers=_auth(headers, "contract-input-1"))
        assert first.status_code == 202, first.text
        replay = operator.post(input_url, json=input_body, headers=_auth(headers, "contract-input-1"))
        assert replay.status_code == 202, replay.text
        assert replay.json() == first.json()
        assert replay.headers.get("location") == first.headers.get("location")
        conflict = operator.post(
            input_url,
            json={**input_body, "text": "notes.txt"},
            headers=_auth(headers, "contract-input-1"),
        )
        assert conflict.status_code == 409
        assert conflict.json()["code"] == "idempotency_conflict"


# ============================================================== idempotenza opzionale: provider
def _provider_payload(name: str) -> dict[str, Any]:
    return {
        "name": name,
        "kind": "fake",
        "default_model": "fake-chat",
        "adapter_options": {"final_text": "Fatto."},
    }


def test_optional_idempotency_providers_credentials_models_quotas(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, _ws):
        # POST /providers
        provider = _assert_replay(
            admin,
            "POST",
            "/api/v1/providers",
            headers=headers,
            key="contract-provider-1",
            expected_status=201,
            json_body=_provider_payload("Fake idem 1"),
            expected_headers=("ETag", "Location"),
        )
        pid1 = provider.json()["id"]
        assert provider.headers["location"] == f"/api/v1/providers/{pid1}"
        _assert_conflict(
            admin,
            "POST",
            "/api/v1/providers",
            headers=headers,
            key="contract-provider-1",
            json_body=_provider_payload("Fake idem altro"),
        )
        p2 = admin.post(
            "/api/v1/providers",
            json=_provider_payload("Fake idem 2"),
            headers=_auth(headers, "contract-provider-2"),
        )
        assert p2.status_code == 201, p2.text
        pid2 = p2.json()["id"]

        # POST /providers/{id}/credentials
        cred_body = {"label": "chiave idem 1", "secret": "sk-fake-contract-idem-11111111"}
        cred = _assert_replay(
            admin,
            "POST",
            f"/api/v1/providers/{pid1}/credentials",
            headers=headers,
            key="contract-cred-1",
            expected_status=201,
            json_body=cred_body,
            expected_headers=("ETag", "Location"),
        )
        cid1 = cred.json()["id"]
        assert cred.headers["location"] == f"/api/v1/providers/{pid1}/credentials/{cid1}"
        _assert_conflict(
            admin,
            "POST",
            f"/api/v1/providers/{pid2}/credentials",
            headers=headers,
            key="contract-cred-1",
            json_body=cred_body,
        )
        c2 = admin.post(
            f"/api/v1/providers/{pid1}/credentials",
            json={"label": "chiave idem 2", "secret": "sk-fake-contract-idem-22222222"},
            headers=_auth(headers, "contract-cred-2"),
        )
        assert c2.status_code == 201, c2.text
        cid2 = c2.json()["id"]
        creds = admin.get(f"/api/v1/providers/{pid1}/credentials", headers=headers).json()["items"]
        assert len(creds) == 2

        # POST /providers/{id}/test
        _assert_replay(
            admin,
            "POST",
            f"/api/v1/providers/{pid1}/test",
            headers=headers,
            key="contract-test-1",
            expected_status=200,
        )
        _assert_conflict(
            admin,
            "POST",
            f"/api/v1/providers/{pid2}/test",
            headers=headers,
            key="contract-test-1",
        )

        # POST /providers/{id}/credentials/{cid}/rotate
        rotated = _assert_replay(
            admin,
            "POST",
            f"/api/v1/providers/{pid1}/credentials/{cid1}/rotate",
            headers=headers,
            key="contract-rotate-1",
            expected_status=200,
            json_body={"secret": "sk-fake-contract-rotated-33333333"},
            expected_headers=("ETag",),
        )
        assert rotated.json()["id"] == cid1
        _assert_conflict(
            admin,
            "POST",
            f"/api/v1/providers/{pid1}/credentials/{cid2}/rotate",
            headers=headers,
            key="contract-rotate-1",
            json_body={"secret": "sk-fake-contract-rotated-33333333"},
        )

        # POST /providers/{id}/credentials/{cid}/probe
        _assert_replay(
            admin,
            "POST",
            f"/api/v1/providers/{pid1}/credentials/{cid2}/probe",
            headers=headers,
            key="contract-probe-1",
            expected_status=200,
            json_body={},
        )
        _assert_conflict(
            admin,
            "POST",
            f"/api/v1/providers/{pid1}/credentials/{cid1}/probe",
            headers=headers,
            key="contract-probe-1",
            json_body={},
        )

        # POST /models/refresh (admin-only; listener operatore → 404)
        _assert_replay(
            admin,
            "POST",
            "/api/v1/models/refresh",
            headers=headers,
            key="contract-refresh-1",
            expected_status=200,
            json_body={"provider_id": pid1},
        )
        _assert_conflict(
            admin,
            "POST",
            "/api/v1/models/refresh",
            headers=headers,
            key="contract-refresh-1",
            json_body={"provider_id": pid2},
        )
        assert operator.post("/api/v1/models/refresh", headers=headers).status_code == 404

        # POST /quota-groups
        quota = _assert_replay(
            admin,
            "POST",
            "/api/v1/quota-groups",
            headers=headers,
            key="contract-quota-1",
            expected_status=201,
            json_body={"name": "qg-idem", "window": "minute", "rpm_limit": 5},
            expected_headers=("ETag", "Location"),
        )
        qid = quota.json()["id"]
        assert quota.headers["location"] == f"/api/v1/quota-groups/{qid}"
        _assert_conflict(
            admin,
            "POST",
            "/api/v1/quota-groups",
            headers=headers,
            key="contract-quota-1",
            json_body={"name": "qg-altro", "window": "minute", "rpm_limit": 5},
        )
        assert _idem_row(container, "providers.create", "contract-provider-1") is not None
        assert _idem_row(container, "quota_groups.create", "contract-quota-1") is not None


# ============================================================== idempotenza opzionale: workspace
def test_optional_idempotency_projects_and_conversations(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, _admin, operator, headers, ws):
        project = _assert_replay(
            operator,
            "POST",
            "/api/v1/projects",
            headers=headers,
            key="contract-project-1",
            expected_status=201,
            json_body={"name": "Demo idem", "root_path": str(ws)},
            expected_headers=("ETag", "Location"),
        )
        pid = project.json()["id"]
        assert project.headers["location"] == f"/api/v1/projects/{pid}"
        _assert_conflict(
            operator,
            "POST",
            "/api/v1/projects",
            headers=headers,
            key="contract-project-1",
            json_body={"name": "Demo altro", "root_path": str(ws)},
        )
        assert len(operator.get("/api/v1/projects", headers=headers).json()["items"]) == 1

        conv_body = {"project_id": pid, "title": "Conversazione idem"}
        conversation = _assert_replay(
            operator,
            "POST",
            "/api/v1/conversations",
            headers=headers,
            key="contract-conversation-1",
            expected_status=201,
            json_body=conv_body,
            expected_headers=("Location",),
        )
        cid = conversation.json()["id"]
        assert conversation.headers["location"] == f"/api/v1/conversations/{cid}"
        _assert_conflict(
            operator,
            "POST",
            "/api/v1/conversations",
            headers=headers,
            key="contract-conversation-1",
            json_body={"project_id": pid, "title": "Altra conversazione"},
        )
        assert len(operator.get("/api/v1/conversations", headers=headers).json()["items"]) == 1
        assert _idem_row(container, "conversations.create", "contract-conversation-1") is not None


# ============================================================== idempotenza opzionale: definizioni
def test_optional_idempotency_agents_teams_workflows(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, _operator, headers, _ws):
        agent_body = {
            "name": "Ricercatore idem",
            "role": "researcher",
            "instructions": "Cita le fonti.",
        }
        agent = _assert_replay(
            admin,
            "POST",
            "/api/v1/agents",
            headers=headers,
            key="contract-agent-1",
            expected_status=201,
            json_body=agent_body,
            expected_headers=("ETag", "Location"),
        )
        aid = agent.json()["id"]
        assert agent.headers["location"] == f"/api/v1/agents/{aid}"
        _assert_conflict(
            admin,
            "POST",
            "/api/v1/agents",
            headers=headers,
            key="contract-agent-1",
            json_body={**agent_body, "name": "Ricercatore altro"},
        )

        team_body = {"name": "Team idem", "members": [{"agent_id": aid, "role": "researcher"}]}
        team = _assert_replay(
            admin,
            "POST",
            "/api/v1/teams",
            headers=headers,
            key="contract-team-1",
            expected_status=201,
            json_body=team_body,
            expected_headers=("ETag", "Location"),
        )
        tid = team.json()["id"]
        assert team.headers["location"] == f"/api/v1/teams/{tid}"
        _assert_conflict(
            admin,
            "POST",
            "/api/v1/teams",
            headers=headers,
            key="contract-team-1",
            json_body={"name": "Team altro", "members": [{"agent_id": aid, "role": "researcher"}]},
        )

        workflow_body = {"name": "Workflow idem", "yaml": WORKFLOW_YAML}
        workflow = _assert_replay(
            admin,
            "POST",
            "/api/v1/workflows",
            headers=headers,
            key="contract-workflow-1",
            expected_status=201,
            json_body=workflow_body,
            expected_headers=("ETag", "Location"),
        )
        wid = workflow.json()["id"]
        assert workflow.headers["location"] == f"/api/v1/workflows/{wid}"
        _assert_conflict(
            admin,
            "POST",
            "/api/v1/workflows",
            headers=headers,
            key="contract-workflow-1",
            json_body={"name": "Workflow altro", "yaml": WORKFLOW_YAML},
        )
        assert len(admin.get("/api/v1/agents", headers=headers).json()["items"]) == 1
        assert len(admin.get("/api/v1/teams", headers=headers).json()["items"]) == 1
        assert len(admin.get("/api/v1/workflows", headers=headers).json()["items"]) == 1
        assert _idem_row(container, "agents.create", "contract-agent-1") is not None
        assert _idem_row(container, "teams.create", "contract-team-1") is not None
        assert _idem_row(container, "workflows.create", "contract-workflow-1") is not None
