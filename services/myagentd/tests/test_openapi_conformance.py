"""Gate di conformità OpenAPI ↔ implementazione (task A1).

Il gate ha due livelli:

1. **Statico** (nessun avvio del runtime): ogni route FastAPI implementata deve
   esistere in ``docs/api/openapi.yaml``; le operazioni taggate ``admin`` devono
   essere servite solo sul listener admin; le operazioni non-admin implementate
   devono essere sul listener operatore; lo status di successo dichiarato dalla
   route deve comparire tra le risposte 2xx dello spec.
2. **Runtime** (TestClient con provider ``fake``): un campione rappresentativo
   delle operazioni viene eseguito e ogni risposta viene validata contro lo
   schema JSON dichiarato in OpenAPI (status, header obbligatori, JSON Schema),
   inclusi replay e conflitti di ``Idempotency-Key``.

Se questo file fallisce, il contratto e il codice sono di nuovo divergenti:
correggere l'uno o l'altro e aggiornare i test che fissano il vecchio
comportamento. I test usano solo loopback, directory temporanee e provider fake.
"""

from __future__ import annotations

import re
import uuid
from pathlib import Path
from typing import Any

import yaml
from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator
from myagentd.core.version import API_PREFIX
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

from test_auto_prompt import PLAN_1, VERIFY_OK
from test_harness import _env, _wait, _wait_approval

SPEC_PATH = Path(__file__).resolve().parents[3] / "docs" / "api" / "openapi.yaml"
SPEC: dict[str, Any] = yaml.safe_load(SPEC_PATH.read_text(encoding="utf-8"))
SPEC_URI = "urn:myagent:openapi"
REGISTRY: Registry[Any] = Registry().with_resource(
    SPEC_URI, Resource(contents=SPEC, specification=DRAFT202012)
)
METHODS = ("get", "post", "put", "patch", "delete")
ADMIN_TAG = "admin"

MANUAL_PLAN: dict[str, Any] = {
    "summary": "Piano manuale di conformità",
    "assumptions": ["scritto dal revisore"],
    "verification_criteria": ["task eseguito"],
    "tasks": [
        {
            "id": "m1",
            "title": "Primo manuale",
            "status": "pending",
            "acceptance": ["ok"],
        }
    ],
}


# =========================================================================
# Helper statici
# =========================================================================
def _spec_operations() -> dict[tuple[str, str], dict[str, Any]]:
    operations: dict[tuple[str, str], dict[str, Any]] = {}
    for path, item in SPEC["paths"].items():
        for method, operation in item.items():
            if method in METHODS:
                operations[(method.upper(), path)] = operation
    return operations


def _iter_api_routes(routes: Any, prefix: str = "") -> Any:
    """Itera le APIRoute, sciogliendo gli ``_IncludedRouter`` di FastAPI recente."""

    for route in routes:
        if isinstance(route, APIRoute):
            yield route, prefix
        elif hasattr(route, "original_router"):
            context = getattr(route, "include_context", None)
            sub_prefix = prefix + (getattr(context, "prefix", "") or "")
            yield from _iter_api_routes(route.original_router.routes, sub_prefix)


def _route_operations(app: FastAPI) -> set[tuple[str, str]]:
    operations: set[tuple[str, str]] = set()
    for route, prefix in _iter_api_routes(app.routes):
        path = (prefix + route.path).removeprefix(API_PREFIX)
        for method in route.methods:
            operations.add((method.upper(), path))
    return operations


def _is_admin(operation: dict[str, Any]) -> bool:
    return ADMIN_TAG in (operation.get("tags") or [])


# =========================================================================
# 1. Gate statico
# =========================================================================
def test_implemented_routes_are_documented(operator_app: FastAPI, admin_app: FastAPI) -> None:
    spec_ops = _spec_operations()
    operator_ops = _route_operations(operator_app)
    admin_ops = _route_operations(admin_app)

    extra_operator = operator_ops - set(spec_ops)
    assert not extra_operator, f"route operate non presenti in OpenAPI: {sorted(extra_operator)}"
    extra_admin = admin_ops - set(spec_ops)
    assert not extra_admin, f"route admin non presenti in OpenAPI: {sorted(extra_admin)}"
    # Il listener admin include tutte le route comuni.
    assert operator_ops <= admin_ops, f"route solo operatore inattese: {sorted(operator_ops - admin_ops)}"


def test_admin_operations_only_on_admin_listener(operator_app: FastAPI, admin_app: FastAPI) -> None:
    spec_ops = _spec_operations()
    operator_ops = _route_operations(operator_app)
    admin_ops = _route_operations(admin_app)

    for key in operator_ops:
        assert not _is_admin(spec_ops[key]), (
            f"{key[0]} {key[1]} ha tag admin ma è servita sul listener operatore"
        )
    for key in admin_ops:
        if not _is_admin(spec_ops[key]):
            assert key in operator_ops, (
                f"{key[0]} {key[1]} non è taggata admin ma manca sul listener operatore"
            )

    # POST /models/refresh è implementata solo sull'admin listener (404 sull'operatore).
    assert _is_admin(spec_ops[("POST", "/models/refresh")])
    assert ("POST", "/models/refresh") in admin_ops
    assert ("POST", "/models/refresh") not in operator_ops


def test_route_success_status_codes_match_openapi(operator_app: FastAPI, admin_app: FastAPI) -> None:
    spec_ops = _spec_operations()
    for app in (operator_app, admin_app):
        for route, prefix in _iter_api_routes(app.routes):
            path = (prefix + route.path).removeprefix(API_PREFIX)
            for method in route.methods:
                operation = spec_ops[(method, path)]
                documented = {code for code in operation["responses"] if code.startswith("2")}
                declared = route.status_code or 200
                assert str(declared) in documented, (
                    f"{method} {path}: la route dichiara {declared}, OpenAPI documenta {sorted(documented)}"
                )


def test_admin_operations_return_404_on_operator_listener(
    operator_client: TestClient, operator_app: FastAPI, admin_app: FastAPI
) -> None:
    """Tutte le route admin-only implementate non esistono sul listener operatore."""

    operator_ops = _route_operations(operator_app)
    admin_only = _route_operations(admin_app) - operator_ops
    assert admin_only, "attese route solo admin"
    for method, path in sorted(admin_only):
        concrete = re.sub(r"\{[^}]+\}", "x_inesistente", path)
        response = operator_client.request(
            method,
            f"{API_PREFIX}{concrete}",
            json={} if method in ("POST", "PUT", "PATCH") else None,
        )
        assert response.status_code == 404, (
            f"{method} {path} raggiungibile sul listener operatore: {response.status_code}"
        )
        assert response.json().get("code") == "not_found"


# =========================================================================
# 2. Gate runtime
# =========================================================================
def _pointer(part: str) -> str:
    return part.replace("~", "~0").replace("/", "~1")


def _response_schema(path: str, method: str, status: int) -> dict[str, Any] | None:
    operation = SPEC["paths"][path][method.lower()]
    response = operation["responses"].get(str(status))
    if not isinstance(response, dict):
        return None
    content = response.get("content") or {}
    for media_type in ("application/json", "application/problem+json"):
        if media_type in content and "schema" in content[media_type]:
            pointer = (
                f"/paths/{_pointer(path)}/{method.lower()}/responses/{status}"
                f"/content/{_pointer(media_type)}/schema"
            )
            return {"$ref": f"{SPEC_URI}#{pointer}"}
    return None


def _check(
    response: Any,
    method: str,
    path: str,
    expected_status: int,
    *,
    headers: tuple[str, ...] = (),
) -> dict[str, Any] | None:
    """Verifica status, header e validità JSON Schema contro OpenAPI."""

    assert response.status_code == expected_status, (
        f"{method} {path}: atteso {expected_status}, ricevuto {response.status_code}: {response.text[:500]}"
    )
    for header in headers:
        assert header in response.headers, f"{method} {path}: header {header} mancante"
    schema = _response_schema(path, method, expected_status)
    if schema is None:
        return None
    body = response.json()
    errors = sorted(
        Draft202012Validator(schema, registry=REGISTRY).iter_errors(body),
        key=lambda error: list(error.absolute_path),
    )
    assert not errors, f"{method} {path} ({expected_status}) non valido contro OpenAPI: " + "; ".join(
        f"{'/'.join(map(str, error.absolute_path)) or '<root>'}: {error.message}" for error in errors[:5]
    )
    return body


def _idem() -> dict[str, str]:
    return {"Idempotency-Key": str(uuid.uuid4())}


def _provider_payload(name: str, options: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": name,
        "kind": "fake",
        "default_model": "fake-chat",
        "adapter_options": options,
    }


def _make_provider(
    admin: TestClient,
    headers: dict[str, str],
    *,
    name: str,
    options: dict[str, Any],
    secret: str,
) -> str:
    created = admin.post(
        "/api/v1/providers", json=_provider_payload(name, options), headers={**headers, **_idem()}
    )
    _check(created, "POST", "/providers", 201, headers=("Location", "ETag"))
    provider_id = str(created.json()["id"])
    credential = admin.post(
        f"/api/v1/providers/{provider_id}/credentials",
        json={"label": f"chiave {name}", "secret": secret},
        headers={**headers, **_idem()},
    )
    _check(credential, "POST", "/providers/{provider_id}/credentials", 201, headers=("Location", "ETag"))
    return provider_id


def test_runtime_responses_conform_to_openapi(tmp_path: Path) -> None:
    with _env(tmp_path) as (_container, admin, operator, headers, ws):
        # --- base ---------------------------------------------------------
        _check(operator.get("/api/v1/health"), "GET", "/health", 200)
        _check(operator.get("/api/v1/status", headers=headers), "GET", "/status", 200)
        _check(operator.get("/api/v1/auth/me", headers=headers), "GET", "/auth/me", 200)

        # --- audience: le route admin rispondono 404 sul listener operatore
        assert operator.get("/api/v1/devices", headers=headers).status_code == 404
        assert operator.post("/api/v1/models/refresh", headers=headers).status_code == 404
        _check(admin.get("/api/v1/devices", headers=headers), "GET", "/devices", 200)
        _check(admin.get("/api/v1/providers", headers=headers), "GET", "/providers", 200)

        # --- provider + Idempotency-Key opzionale + ETag -------------------
        provider_payload = _provider_payload(
            "Fake conformance",
            {"final_text": "Fatto.", "tool_plan": [{"tool": "fs.list", "arguments": {"path": "."}}]},
        )
        key = str(uuid.uuid4())
        first = admin.post(
            "/api/v1/providers", json=provider_payload, headers={**headers, "Idempotency-Key": key}
        )
        _check(first, "POST", "/providers", 201, headers=("Location", "ETag"))
        provider_id = str(first.json()["id"])
        replay = admin.post(
            "/api/v1/providers", json=provider_payload, headers={**headers, "Idempotency-Key": key}
        )
        _check(replay, "POST", "/providers", 201, headers=("Location", "ETag"))
        assert replay.json()["id"] == provider_id
        assert replay.headers["Location"] == first.headers["Location"]
        assert replay.headers["ETag"] == first.headers["ETag"]
        conflict = admin.post(
            "/api/v1/providers",
            json={**provider_payload, "name": "Altro provider"},
            headers={**headers, "Idempotency-Key": key},
        )
        assert conflict.status_code == 409 and conflict.json()["code"] == "idempotency_conflict"
        _check(
            admin.get(f"/api/v1/providers/{provider_id}", headers=headers),
            "GET",
            "/providers/{provider_id}",
            200,
            headers=("ETag",),
        )
        credential = admin.post(
            f"/api/v1/providers/{provider_id}/credentials",
            json={"label": "chiave conf", "secret": "sk-conf-1234567890"},
            headers={**headers, **_idem()},
        )
        _check(
            credential,
            "POST",
            "/providers/{provider_id}/credentials",
            201,
            headers=("Location", "ETag"),
        )
        _check(
            admin.get(f"/api/v1/providers/{provider_id}/credentials", headers=headers),
            "GET",
            "/providers/{provider_id}/credentials",
            200,
        )
        _check(admin.get("/api/v1/models", headers=headers), "GET", "/models", 200)
        _check(operator.get("/api/v1/models", headers=headers), "GET", "/models", 200)
        refreshed = admin.post("/api/v1/models/refresh", headers={**headers, **_idem()})
        _check(refreshed, "POST", "/models/refresh", 200)

        # --- progetto + conversazione (Idempotency-Key opzionale) ----------
        project = operator.post(
            "/api/v1/projects",
            json={"name": "Demo conf", "root_path": str(ws)},
            headers={**headers, **_idem()},
        )
        _check(project, "POST", "/projects", 201, headers=("Location", "ETag"))
        project_id = str(project.json()["id"])
        conv = operator.post(
            "/api/v1/conversations",
            json={"title": "Conformità", "project_id": project_id},
            headers={**headers, **_idem()},
        )
        _check(conv, "POST", "/conversations", 201, headers=("Location",))
        conversation_id = str(conv.json()["id"])
        _check(operator.get("/api/v1/conversations", headers=headers), "GET", "/conversations", 200)
        _check(
            operator.get(f"/api/v1/conversations/{conversation_id}", headers=headers),
            "GET",
            "/conversations/{conversation_id}",
            200,
        )

        # --- ticket SSE: 201 + Cache-Control no-store ----------------------
        ticket = operator.post("/api/v1/events/ticket", headers=headers)
        _check(ticket, "POST", "/events/ticket", 201, headers=("Cache-Control",))
        assert ticket.headers["Cache-Control"] == "no-store"

        # --- turno chat: Idempotency-Key obbligatoria ----------------------
        chat_payload = {"client_message_id": str(uuid.uuid4()), "content": "Ciao", "mode": "chat"}
        missing = operator.post(
            f"/api/v1/conversations/{conversation_id}/messages",
            json={**chat_payload, "client_message_id": str(uuid.uuid4())},
            headers=headers,
        )
        assert missing.status_code == 400 and missing.json()["code"] == "validation_error"
        turn = operator.post(
            f"/api/v1/conversations/{conversation_id}/messages",
            json=chat_payload,
            headers={**headers, **_idem()},
        )
        _check(turn, "POST", "/conversations/{conversation_id}/messages", 202)
        _wait(operator, headers, turn.json()["run_id"])
        _check(
            operator.get(f"/api/v1/conversations/{conversation_id}/messages", headers=headers),
            "GET",
            "/conversations/{conversation_id}/messages",
            200,
        )

        # --- turno agent con tool: blocchi tool_call/tool_result persistiti ---
        agent_payload = {
            "client_message_id": str(uuid.uuid4()),
            "content": "Elenca i file",
            "mode": "agent",
        }
        turn_agent = operator.post(
            f"/api/v1/conversations/{conversation_id}/messages",
            json=agent_payload,
            headers={**headers, **_idem()},
        )
        _check(turn_agent, "POST", "/conversations/{conversation_id}/messages", 202)
        _wait(operator, headers, turn_agent.json()["run_id"])
        page = _check(
            operator.get(f"/api/v1/conversations/{conversation_id}/messages", headers=headers),
            "GET",
            "/conversations/{conversation_id}/messages",
            200,
        )
        assert page is not None
        assistant = next(
            item for item in page["items"] if item["id"] == turn_agent.json()["assistant_message_id"]
        )
        block_types = [block["type"] for block in assistant["content"]]
        assert "tool_call" in block_types and "tool_result" in block_types
        assert block_types[-1] == "text"

        # --- usage: serie, requests, display name --------------------------
        summary = _check(operator.get("/api/v1/usage/summary", headers=headers), "GET", "/usage/summary", 200)
        assert summary is not None
        assert summary["series"], "la serie giornaliera deve avere almeno un bucket"
        assert summary["totals"]["requests"] >= 1
        assert all("display_name" in item for item in summary["by_provider"])
        assert all("display_name" in item and "provider_name" in item for item in summary["by_model"])
        _check(operator.get("/api/v1/usage/events", headers=headers), "GET", "/usage/events", 200)

        # --- run standalone: Idempotency-Key obbligatoria, 202 + Location ---
        run_payload = {"kind": "agent", "project_id": project_id, "input": {"task": "Elenca i file"}}
        assert operator.post("/api/v1/runs", json=run_payload, headers=headers).status_code == 400
        run_key = str(uuid.uuid4())
        created = operator.post(
            "/api/v1/runs", json=run_payload, headers={**headers, "Idempotency-Key": run_key}
        )
        _check(created, "POST", "/runs", 202, headers=("Location",))
        run_id = str(created.json()["id"])
        assert created.headers["Location"] == f"/api/v1/runs/{run_id}"
        replay_run = operator.post(
            "/api/v1/runs", json=run_payload, headers={**headers, "Idempotency-Key": run_key}
        )
        _check(replay_run, "POST", "/runs", 202, headers=("Location",))
        assert replay_run.json()["id"] == run_id
        assert replay_run.headers["Location"] == created.headers["Location"]
        _wait(operator, headers, run_id)
        got = operator.get(f"/api/v1/runs/{run_id}", headers=headers)
        run_body = _check(got, "GET", "/runs/{run_id}", 200, headers=("ETag",))
        assert run_body is not None
        assert got.headers["ETag"] == f'"{run_body["plan_version"]}"'
        _check(
            operator.get("/api/v1/runs?since=2020-01-01T00:00:00Z", headers=headers),
            "GET",
            "/runs",
            200,
        )
        bad_since = operator.get("/api/v1/runs?since=non-una-data", headers=headers)
        assert bad_since.status_code == 400 and bad_since.json()["code"] == "validation_error"
        _check(
            operator.get(f"/api/v1/runs/{run_id}/trace", headers=headers),
            "GET",
            "/runs/{run_id}/trace",
            200,
        )
        _check(
            operator.get(f"/api/v1/runs/{run_id}/checkpoints", headers=headers),
            "GET",
            "/runs/{run_id}/checkpoints",
            200,
        )

        # --- approvazioni: pause/resume/cancel 202, decisione con chiave ---
        shell_provider = _make_provider(
            admin,
            headers,
            name="Fake shell conf",
            options={
                "final_text": "Fine.",
                "tool_plan": [{"tool": "shell.exec", "arguments": {"argv": ["echo", "x"]}}],
            },
            secret="sk-conf-shell-1234567890",
        )
        shell_run = operator.post(
            "/api/v1/runs",
            json={
                "kind": "agent",
                "project_id": project_id,
                "input": {"task": "Esegui echo", "provider_id": shell_provider},
            },
            headers={**headers, **_idem()},
        )
        _check(shell_run, "POST", "/runs", 202, headers=("Location",))
        shell_run_id = str(shell_run.json()["id"])
        approval = _wait_approval(operator, headers, shell_run_id)
        paused = operator.post(f"/api/v1/runs/{shell_run_id}/pause", headers=headers)
        _check(paused, "POST", "/runs/{run_id}/pause", 202)
        assert paused.json()["status"] == "paused"
        resumed = operator.post(f"/api/v1/runs/{shell_run_id}/resume", headers=headers)
        _check(resumed, "POST", "/runs/{run_id}/resume", 202)
        _wait(operator, headers, shell_run_id, target="waiting_approval")
        _check(operator.get("/api/v1/approvals", headers=headers), "GET", "/approvals", 200)
        _check(
            operator.get(f"/api/v1/approvals/{approval['id']}", headers=headers),
            "GET",
            "/approvals/{approval_id}",
            200,
        )
        decision_body = {"decision": "approve", "expected_hash": approval["hash"]}
        missing_decision = operator.post(
            f"/api/v1/approvals/{approval['id']}/decision", json=decision_body, headers=headers
        )
        assert missing_decision.status_code == 400 and missing_decision.json()["code"] == "validation_error"
        decision_key = str(uuid.uuid4())
        decided = operator.post(
            f"/api/v1/approvals/{approval['id']}/decision",
            json=decision_body,
            headers={**headers, "Idempotency-Key": decision_key},
        )
        _check(decided, "POST", "/approvals/{approval_id}/decision", 200)
        decision_replay = operator.post(
            f"/api/v1/approvals/{approval['id']}/decision",
            json=decision_body,
            headers={**headers, "Idempotency-Key": decision_key},
        )
        _check(decision_replay, "POST", "/approvals/{approval_id}/decision", 200)
        assert decision_replay.json() == decided.json()
        decision_conflict = operator.post(
            f"/api/v1/approvals/{approval['id']}/decision",
            json={"decision": "deny", "expected_hash": approval["hash"]},
            headers={**headers, "Idempotency-Key": decision_key},
        )
        assert (
            decision_conflict.status_code == 409
            and decision_conflict.json()["code"] == "idempotency_conflict"
        )
        final = _wait(operator, headers, shell_run_id)
        assert final["status"] == "completed"

        # --- Plan Review: ETag su GET run/PATCH plan, cancel 202 ----------
        plan_provider = _make_provider(
            admin,
            headers,
            name="Fake plan conf",
            options={
                "final_text": "Finito.",
                "tool_plan": [{"tool": "fs.list", "arguments": {"path": "."}}],
                "plan_json": PLAN_1,
                "verify_json": VERIFY_OK,
            },
            secret="sk-conf-plan-1234567890",
        )
        plan_run = operator.post(
            "/api/v1/runs",
            json={
                "kind": "agent",
                "project_id": project_id,
                "input": {
                    "task": "Elenca i file",
                    "auto_prompt": True,
                    "plan_review": True,
                    "provider_id": plan_provider,
                },
            },
            headers={**headers, **_idem()},
        )
        _check(plan_run, "POST", "/runs", 202, headers=("Location",))
        plan_run_id = str(plan_run.json()["id"])
        paused_plan = _wait(operator, headers, plan_run_id, target="paused")
        assert paused_plan["pause_reason"] == "plan_review" and paused_plan["plan_version"] == 1
        current = operator.get(f"/api/v1/runs/{plan_run_id}", headers=headers)
        _check(current, "GET", "/runs/{run_id}", 200, headers=("ETag",))
        assert current.headers["ETag"] == '"1"'
        patched = operator.patch(
            f"/api/v1/runs/{plan_run_id}/plan",
            json={"plan": MANUAL_PLAN, "reason": "conformance"},
            headers={**headers, "If-Match": current.headers["ETag"]},
        )
        patch_body = _check(patched, "PATCH", "/runs/{run_id}/plan", 200, headers=("ETag",))
        assert patch_body is not None
        assert patched.headers["ETag"] == f'"{patch_body["plan_version"]}"' == '"2"'
        cancelled = operator.post(f"/api/v1/runs/{plan_run_id}/cancel", headers=headers)
        _check(cancelled, "POST", "/runs/{run_id}/cancel", 202)
        assert cancelled.json()["status"] == "cancelled"
