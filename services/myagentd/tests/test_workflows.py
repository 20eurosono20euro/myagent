"""Workflow E-06 (parte 1): validazione YAML e CRUD/ETag/admin-only delle definizioni."""

from __future__ import annotations

import json
from typing import Any

import pytest
import yaml
from fastapi.testclient import TestClient
from myagentd.core.container import AppContainer
from myagentd.db.models import AuditEvent
from myagentd.workflows.validation import (
    MAX_YAML_BYTES,
    SUPPORTED_NODE_TYPES,
    validate_workflow_yaml,
)
from sqlalchemy import select

from test_auth import bearer, do_bootstrap, pair_device


# --------------------------------------------------------------------- helper
def _yaml(nodes: list[dict[str, Any]], **root: Any) -> str:
    document: dict[str, Any] = dict(root)
    document["nodes"] = nodes
    return yaml.safe_dump(document, sort_keys=False, allow_unicode=True)


def _base_nodes() -> list[dict[str, Any]]:
    return [
        {"id": "start", "type": "start", "next": "plan"},
        {"id": "plan", "type": "agent", "config": {"goal": "prepara"}, "next": "check"},
        {"id": "check", "type": "condition", "on_true": "approve", "on_false": "done"},
        {"id": "approve", "type": "approval", "next": "tool"},
        {"id": "tool", "type": "tool", "config": {"name": "fs.list"}, "next": "done"},
        {"id": "done", "type": "end"},
    ]


def _simple_nodes() -> list[dict[str, Any]]:
    return [
        {"id": "start", "type": "start", "next": "done"},
        {"id": "done", "type": "end"},
    ]


VALID_YAML = _yaml(_base_nodes(), name="Revisione settimanale", description="definizione di prova")


def _codes(report: dict[str, Any]) -> set[str]:
    return {str(error.get("code")) for error in report["errors"]}


def _error(report: dict[str, Any], code: str) -> dict[str, Any]:
    for error in report["errors"]:
        if error.get("code") == code:
            return dict(error)
    raise AssertionError(f"codice {code!r} assente: {report['errors']}")


def _admin_headers(admin: TestClient, container: AppContainer) -> dict[str, str]:
    return bearer(do_bootstrap(admin, container))


# ============================================================== unit: validazione
def test_validate_accepts_supported_graph() -> None:
    report = validate_workflow_yaml(VALID_YAML)
    assert report["valid"] is True
    assert report["errors"] == []
    assert report["warnings"] == []
    assert isinstance(report["checked_at"], str)
    assert report["checked_at"].endswith("Z")
    assert {"start", "end", "agent", "tool", "approval", "condition"} == SUPPORTED_NODE_TYPES


@pytest.mark.parametrize(
    ("node_type", "code"),
    [
        ("team", "unsupported_node_type"),
        ("parallel", "unsupported_node_type"),
        ("loop", "unsupported_node_type"),
        ("subworkflow", "unsupported_node_type"),
        ("boh", "unknown_node_type"),
    ],
)
def test_validate_rejects_unsupported_or_unknown_node_types(node_type: str, code: str) -> None:
    nodes = [
        {"id": "start", "type": "start", "next": "special"},
        {"id": "special", "type": node_type, "next": "done"},
        {"id": "done", "type": "end"},
    ]
    report = validate_workflow_yaml(_yaml(nodes))
    assert report["valid"] is False
    error = _error(report, code)
    assert error["path"] == "/nodes/1/type"
    assert error["severity"] == "error"
    assert report["checked_at"].endswith("Z")


def test_validate_requires_exactly_one_start_and_at_least_one_end() -> None:
    no_start = validate_workflow_yaml(
        _yaml([{"id": "a", "type": "agent", "next": "done"}, {"id": "done", "type": "end"}])
    )
    assert no_start["valid"] is False
    assert "start_count" in _codes(no_start)

    two_starts = validate_workflow_yaml(
        _yaml(
            [
                {"id": "s1", "type": "start", "next": "done"},
                {"id": "s2", "type": "start", "next": "done"},
                {"id": "done", "type": "end"},
            ]
        )
    )
    assert "start_count" in _codes(two_starts)

    no_end = validate_workflow_yaml(_yaml([{"id": "start", "type": "start"}]))
    assert no_end["valid"] is False
    assert "end_required" in _codes(no_end)


def test_validate_detects_cycle() -> None:
    nodes = [
        {"id": "start", "type": "start", "next": "a"},
        {"id": "a", "type": "agent", "next": "b"},
        {"id": "b", "type": "agent", "next": ["a", "end"]},
        {"id": "end", "type": "end"},
    ]
    report = validate_workflow_yaml(_yaml(nodes))
    assert report["valid"] is False
    error = _error(report, "cycle_detected")
    assert "a, b" in error["message"]


def test_validate_node_ids_unique_and_bounded() -> None:
    duplicate = validate_workflow_yaml(
        _yaml(
            [
                {"id": "start", "type": "start", "next": "dup"},
                {"id": "dup", "type": "agent", "next": "end"},
                {"id": "dup", "type": "tool", "next": "end"},
                {"id": "end", "type": "end"},
            ]
        )
    )
    duplicate_error = _error(duplicate, "duplicate_id")
    assert duplicate_error["path"] == "/nodes/2/id"

    for bad_id in ("", "bad id", "bad.id", "x" * 65):
        report = validate_workflow_yaml(
            _yaml(
                [
                    {"id": "start", "type": "start", "next": "node"},
                    {"id": bad_id, "type": "agent", "next": "end"},
                    {"id": "end", "type": "end"},
                ]
            )
        )
        assert report["valid"] is False
        assert _error(report, "invalid_id")["path"] == "/nodes/1/id"

    long_id = "x" * 64
    ok = validate_workflow_yaml(
        _yaml(
            [
                {"id": "start", "type": "start", "next": long_id},
                {"id": long_id, "type": "agent", "next": "end"},
                {"id": "end", "type": "end"},
            ]
        )
    )
    assert ok["valid"] is True
    assert ok["errors"] == []


def test_validate_next_and_branch_rules() -> None:
    # next mancante su un nodo non-end, con path del nodo giusto
    missing_next = validate_workflow_yaml(
        _yaml(
            [
                {"id": "start", "type": "start", "next": "a"},
                {"id": "a", "type": "agent"},
                {"id": "end", "type": "end"},
            ]
        )
    )
    assert _error(missing_next, "next_required")["path"] == "/nodes/1/next"

    unknown = validate_workflow_yaml(
        _yaml(
            [
                {"id": "start", "type": "start", "next": "a"},
                {"id": "a", "type": "agent", "next": "ghost"},
                {"id": "end", "type": "end"},
            ]
        )
    )
    assert _error(unknown, "unknown_target")["path"] == "/nodes/1/next"

    self_loop = validate_workflow_yaml(
        _yaml(
            [
                {"id": "start", "type": "start", "next": "a"},
                {"id": "a", "type": "agent", "next": "a"},
                {"id": "end", "type": "end"},
            ]
        )
    )
    assert _error(self_loop, "self_loop")["path"] == "/nodes/1/next"

    branch_on_agent = validate_workflow_yaml(
        _yaml(
            [
                {"id": "start", "type": "start", "next": "a"},
                {"id": "a", "type": "agent", "next": "end", "on_true": "end"},
                {"id": "end", "type": "end"},
            ]
        )
    )
    assert _error(branch_on_agent, "unexpected_branch")["path"] == "/nodes/1"

    condition_with_next = validate_workflow_yaml(
        _yaml(
            [
                {"id": "start", "type": "start", "next": "c"},
                {"id": "c", "type": "condition", "next": "end", "on_true": "end", "on_false": "alt"},
                {"id": "alt", "type": "agent", "next": "end"},
                {"id": "end", "type": "end"},
            ]
        )
    )
    assert _error(condition_with_next, "condition_uses_branches")["path"] == "/nodes/1/next"

    missing_branch = validate_workflow_yaml(
        _yaml(
            [
                {"id": "start", "type": "start", "next": "c"},
                {"id": "c", "type": "condition", "on_true": "end"},
                {"id": "end", "type": "end"},
            ]
        )
    )
    assert _error(missing_branch, "branch_required")["path"] == "/nodes/1/on_false"

    bad_branch_type = validate_workflow_yaml(
        _yaml(
            [
                {"id": "start", "type": "start", "next": "c"},
                {"id": "c", "type": "condition", "on_true": 1, "on_false": "end"},
                {"id": "end", "type": "end"},
            ]
        )
    )
    assert _error(bad_branch_type, "branch_required")["path"] == "/nodes/1/on_true"

    end_with_next = validate_workflow_yaml(
        _yaml(
            [
                {"id": "start", "type": "start", "next": "end"},
                {"id": "end", "type": "end", "next": "start"},
            ]
        )
    )
    assert _error(end_with_next, "end_has_next")["path"] == "/nodes/1/next"

    end_with_branch = validate_workflow_yaml(
        _yaml(
            [
                {"id": "start", "type": "start", "next": "end"},
                {"id": "end", "type": "end", "on_true": "start"},
            ]
        )
    )
    assert _error(end_with_branch, "unexpected_branch")["path"] == "/nodes/1"

    duplicate_edge = validate_workflow_yaml(
        _yaml(
            [
                {"id": "start", "type": "start", "next": "a"},
                {"id": "a", "type": "agent", "next": ["end", "end"]},
                {"id": "end", "type": "end"},
            ]
        )
    )
    assert _error(duplicate_edge, "duplicate_edge")["path"] == "/nodes/1/next"

    for bad_next in (123, []):
        invalid_next = validate_workflow_yaml(
            _yaml(
                [
                    {"id": "start", "type": "start", "next": "a"},
                    {"id": "a", "type": "agent", "next": bad_next},
                    {"id": "end", "type": "end"},
                ]
            )
        )
        assert _error(invalid_next, "invalid_next")["path"] == "/nodes/1/next"


def test_validate_yaml_lexical_and_root_errors() -> None:
    empty = validate_workflow_yaml("")
    assert empty["valid"] is False
    assert _error(empty, "yaml_empty")["path"] == "/"

    blank = validate_workflow_yaml("   \n")
    assert _error(blank, "yaml_empty")["path"] == "/"

    too_large = validate_workflow_yaml("x" * (MAX_YAML_BYTES + 1))
    assert too_large["valid"] is False
    assert _error(too_large, "yaml_too_large")["path"] == "/"

    malformed = validate_workflow_yaml("nodes: [\n  - id: start\n")
    assert malformed["valid"] is False
    parse_error = _error(malformed, "yaml_parse_error")
    assert parse_error["path"] == "/"
    assert int(parse_error["line"]) >= 1
    assert int(parse_error["column"]) >= 1

    root_list = validate_workflow_yaml("- a\n- b\n")
    assert _error(root_list, "invalid_root")["path"] == "/"

    missing_nodes = validate_workflow_yaml("name: x\n")
    assert _error(missing_nodes, "nodes_required")["path"] == "/nodes"

    empty_nodes = validate_workflow_yaml("nodes: []\n")
    assert _error(empty_nodes, "nodes_required")["path"] == "/nodes"


def test_validate_root_node_fields_and_mixed_keys() -> None:
    # Chiavi non-stringa (interi) non devono far esplodere l'ordinamento degli errori.
    raw = """1: extra
foo: bar
name: 5
version: true
nodes:
  - id: start
    type: start
    next: end
    1: extra
    name: 7
    config: nope
  - id: end
    type: end
"""
    report = validate_workflow_yaml(raw)
    assert report["valid"] is False
    codes = _codes(report)
    assert "unknown_root_key" in codes
    assert "unknown_node_key" in codes
    assert "invalid_type" in codes
    assert "invalid_config" in codes
    paths = {str(error["path"]) for error in report["errors"]}
    assert "/name" in paths
    assert "/version" in paths
    assert "/nodes/0/name" in paths
    assert "/nodes/0/config" in paths


def test_validate_limits_nodes_edges_and_unreachable() -> None:
    too_many_nodes = validate_workflow_yaml(
        _yaml([{"id": f"n{i}", "type": "agent", "next": "end"} for i in range(101)])
    )
    assert too_many_nodes["valid"] is False
    assert _error(too_many_nodes, "too_many_nodes")["path"] == "/nodes"

    # 100 nodi validi ma 4950 archi (> MAX_EDGES=300), DAG senza duplicati.
    agents = [f"a{i}" for i in range(98)]
    nodes: list[dict[str, Any]] = [{"id": "start", "type": "start", "next": [*agents, "end"]}]
    for index, agent_id in enumerate(agents):
        nodes.append({"id": agent_id, "type": "agent", "next": [*agents[index + 1 :], "end"]})
    nodes.append({"id": "end", "type": "end"})
    too_many_edges = validate_workflow_yaml(_yaml(nodes))
    assert too_many_edges["valid"] is False
    assert _error(too_many_edges, "too_many_edges")["path"] == "/nodes"
    assert "too_many_nodes" not in _codes(too_many_edges)

    orphan = validate_workflow_yaml(
        _yaml(
            [
                {"id": "start", "type": "start", "next": "end"},
                {"id": "end", "type": "end"},
                {"id": "orfano", "type": "agent", "next": "end"},
            ]
        )
    )
    assert orphan["valid"] is True
    assert orphan["errors"] == []
    warning = next(w for w in orphan["warnings"] if w["code"] == "unreachable_node")
    assert warning["severity"] == "warning"
    assert warning["path"] == "/nodes/2"
    assert "orfano" in warning["message"]

    unreachable_end = validate_workflow_yaml(
        _yaml(
            [
                {"id": "start", "type": "start", "next": "end1"},
                {"id": "end1", "type": "end"},
                {"id": "end2", "type": "end"},
            ]
        )
    )
    assert unreachable_end["valid"] is True
    warning_codes = {warning["code"] for warning in unreachable_end["warnings"]}
    assert {"unreachable_node", "unreachable_end"} <= warning_codes


# ============================================================== API: CRUD/ETag/audit
def test_workflow_crud_etag_validation_and_audit(admin_client: TestClient, container: AppContainer) -> None:
    tokens = do_bootstrap(admin_client, container)
    headers = bearer(tokens)
    marker = "SEGRETO-YAML-MARKER-9f3a"
    yaml_create = _yaml(_base_nodes(), name="Revisione", description=marker)

    created = admin_client.post(
        "/api/v1/workflows",
        json={"name": "Revisione", "description": "descrizione", "yaml": yaml_create},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    assert created.headers["etag"] == '"1"'
    body = created.json()
    wf_id = body["id"]
    assert wf_id.startswith("wf_")
    assert created.headers["location"] == f"/api/v1/workflows/{wf_id}"
    assert body["name"] == "Revisione"
    assert body["description"] == "descrizione"
    assert body["version"] == 1
    assert body["yaml"] == yaml_create
    assert body["etag"] == '"1"'
    assert body["validation"]["valid"] is True
    assert body["validation"]["errors"] == []
    assert body["validation"]["warnings"] == []
    assert body["validation"]["checked_at"].endswith("Z")
    assert body["created_at"].endswith("Z")
    assert body["updated_at"].endswith("Z")

    url = f"/api/v1/workflows/{wf_id}"
    got = admin_client.get(url, headers=headers)
    assert got.status_code == 200
    assert got.headers["etag"] == '"1"'
    assert got.json()["yaml"] == yaml_create

    page = admin_client.get("/api/v1/workflows", headers=headers)
    assert page.status_code == 200
    assert [item["id"] for item in page.json()["items"]] == [wf_id]
    assert page.json()["next_cursor"] is None

    duplicate = admin_client.post(
        "/api/v1/workflows",
        json={"name": "Revisione", "yaml": yaml_create},
        headers=headers,
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["code"] == "conflict"

    invalid = admin_client.post(
        "/api/v1/workflows",
        json={"name": "Rotta", "yaml": "nodes: []\n"},
        headers=headers,
    )
    assert invalid.status_code == 400
    problem = invalid.json()
    assert problem["code"] == "validation_error"
    assert problem["errors"]
    assert all({"field", "message", "type"} <= set(item) for item in problem["errors"])
    assert any(item["type"] == "nodes_required" for item in problem["errors"])
    assert len(admin_client.get("/api/v1/workflows", headers=headers).json()["items"]) == 1

    yaml_update = _yaml(_base_nodes(), name="Revisione bis", description="aggiornata")
    patch_body = {"name": "Revisione bis", "description": None, "yaml": yaml_update}

    missing_if_match = admin_client.patch(url, json=patch_body, headers=headers)
    assert missing_if_match.status_code == 412
    assert missing_if_match.json()["code"] == "precondition_failed"
    assert missing_if_match.json()["errors"][0]["field"] == "header.If-Match"

    wrong_if_match = admin_client.patch(url, json=patch_body, headers={**headers, "If-Match": '"99"'})
    assert wrong_if_match.status_code == 412
    assert wrong_if_match.json()["code"] == "precondition_failed"

    weak_if_match = admin_client.patch(url, json=patch_body, headers={**headers, "If-Match": 'W/"1"'})
    assert weak_if_match.status_code == 412

    updated = admin_client.patch(url, json=patch_body, headers={**headers, "If-Match": '"1"'})
    assert updated.status_code == 200, updated.text
    assert updated.headers["etag"] == '"2"'
    updated_body = updated.json()
    assert updated_body["version"] == 2
    assert updated_body["name"] == "Revisione bis"
    assert updated_body["description"] is None
    assert updated_body["yaml"] == yaml_update
    assert updated_body["etag"] == '"2"'
    assert updated_body["validation"]["valid"] is True
    assert updated_body["validation"]["checked_at"].endswith("Z")

    stale = admin_client.patch(url, json={"name": "Vecchia"}, headers={**headers, "If-Match": '"1"'})
    assert stale.status_code == 412

    bad_update = admin_client.patch(
        url,
        json={"name": "NonDeveSalvare", "yaml": "nodes: []\n"},
        headers={**headers, "If-Match": '"2"'},
    )
    assert bad_update.status_code == 400
    assert bad_update.json()["code"] == "validation_error"
    after_bad = admin_client.get(url, headers=headers).json()
    assert after_bad["version"] == 2
    assert after_bad["name"] == "Revisione bis"
    assert after_bad["yaml"] == yaml_update
    assert after_bad["etag"] == '"2"'

    empty_patch = admin_client.patch(url, json={}, headers={**headers, "If-Match": '"2"'})
    assert empty_patch.status_code == 400
    assert empty_patch.json()["code"] == "validation_error"

    # validate: definizione salvata, bozza non valida, bozza valida, id inesistente
    saved_report = admin_client.post(f"{url}/validate", headers=headers)
    assert saved_report.status_code == 200
    saved_body = saved_report.json()
    assert saved_body["valid"] is True
    assert saved_body["errors"] == []
    assert saved_body["warnings"] == []
    assert saved_body["checked_at"].endswith("Z")

    draft_invalid = admin_client.post(f"{url}/validate", json={"yaml": "nodes: []\n"}, headers=headers)
    assert draft_invalid.status_code == 200
    draft_invalid_body = draft_invalid.json()
    assert draft_invalid_body["valid"] is False
    assert draft_invalid_body["errors"]
    assert draft_invalid_body["checked_at"].endswith("Z")

    draft_blank = admin_client.post(f"{url}/validate", json={"yaml": "   "}, headers=headers)
    assert draft_blank.status_code == 200
    assert draft_blank.json()["valid"] is False
    assert draft_blank.json()["errors"][0]["code"] == "yaml_empty"

    draft_valid = admin_client.post(f"{url}/validate", json={"yaml": VALID_YAML}, headers=headers)
    assert draft_valid.status_code == 200
    assert draft_valid.json()["valid"] is True

    missing_validate = admin_client.post(
        "/api/v1/workflows/wf_missing/validate", json={"yaml": VALID_YAML}, headers=headers
    )
    assert missing_validate.status_code == 404
    assert missing_validate.json()["code"] == "not_found"

    # La validazione di bozze non modifica la definizione salvata.
    unchanged = admin_client.get(url, headers=headers).json()
    assert unchanged["version"] == 2
    assert unchanged["yaml"] == yaml_update
    assert unchanged["etag"] == '"2"'

    # DELETE: If-Match obbligatorio e corrispondente; poi 404.
    assert admin_client.delete(url, headers=headers).status_code == 412
    assert admin_client.delete(url, headers={**headers, "If-Match": '"1"'}).status_code == 412
    deleted = admin_client.delete(url, headers={**headers, "If-Match": '"2"'})
    assert deleted.status_code == 204
    assert deleted.content == b""
    assert admin_client.get(url, headers=headers).status_code == 404
    assert admin_client.delete(url, headers={**headers, "If-Match": '"2"'}).status_code == 404

    # Audit: una riga per created/updated/deleted, nessun contenuto YAML nei dettagli.
    with container.db.session() as session:
        events = list(
            session.scalars(
                select(AuditEvent).where(AuditEvent.action.like("workflow.%")).order_by(AuditEvent.seq)
            )
        )
    assert [event.action for event in events] == [
        "workflow.created",
        "workflow.updated",
        "workflow.deleted",
    ]
    assert all(event.target_type == "workflow" for event in events)
    assert all(event.target_id == wf_id for event in events)
    assert all(event.actor_id == tokens["device_id"] for event in events)
    assert events[0].details == {"name": "Revisione", "version": 1}
    assert events[1].details == {"fields": ["description", "name", "yaml"], "version": 2}
    assert events[2].details == {"name": "Revisione bis", "version": 2}
    dumped = json.dumps([event.details for event in events], ensure_ascii=False)
    assert marker not in dumped
    assert "nodes:" not in dumped


def test_workflow_duplicate_name_conflict_on_update(
    admin_client: TestClient, container: AppContainer
) -> None:
    headers = _admin_headers(admin_client, container)
    first = admin_client.post("/api/v1/workflows", json={"name": "Alfa", "yaml": VALID_YAML}, headers=headers)
    second = admin_client.post(
        "/api/v1/workflows", json={"name": "Beta", "yaml": VALID_YAML}, headers=headers
    )
    assert first.status_code == 201
    assert second.status_code == 201
    beta_id = second.json()["id"]
    url = f"/api/v1/workflows/{beta_id}"

    conflict = admin_client.patch(url, json={"name": "Alfa"}, headers={**headers, "If-Match": '"1"'})
    assert conflict.status_code == 409
    assert conflict.json()["code"] == "conflict"

    unchanged = admin_client.get(url, headers=headers).json()
    assert unchanged["name"] == "Beta"
    assert unchanged["version"] == 1
    assert unchanged["etag"] == '"1"'

    same_name = admin_client.patch(url, json={"name": "Beta"}, headers={**headers, "If-Match": '"1"'})
    assert same_name.status_code == 200
    assert same_name.json()["version"] == 2
    assert same_name.headers["etag"] == '"2"'


def test_workflow_routes_are_admin_only(
    admin_client: TestClient, operator_client: TestClient, container: AppContainer
) -> None:
    tokens = do_bootstrap(admin_client, container)
    headers = bearer(tokens)
    created = admin_client.post(
        "/api/v1/workflows", json={"name": "Revisione", "yaml": VALID_YAML}, headers=headers
    )
    assert created.status_code == 201
    wf_id = created.json()["id"]

    assert admin_client.get("/api/v1/workflows").status_code == 401
    assert admin_client.get("/api/v1/workflows", headers=headers).status_code == 200

    # Token operatore (paired): 403 sul listener admin.
    _paired, operator_tokens, _nonce = pair_device(
        admin_client, operator_client, tokens, name="telefono-wf", tag="wf1"
    )
    operator_headers = bearer(operator_tokens)
    forbidden = admin_client.get("/api/v1/workflows", headers=operator_headers)
    assert forbidden.status_code == 403
    assert forbidden.json()["code"] == "forbidden"
    assert (
        admin_client.post(
            "/api/v1/workflows",
            json={"name": "X", "yaml": VALID_YAML},
            headers=operator_headers,
        ).status_code
        == 403
    )

    # Sul listener operatore le route non esistono: 404 anche con token admin.
    cases: list[tuple[str, str, dict[str, Any] | None]] = [
        ("GET", "/api/v1/workflows", None),
        ("POST", "/api/v1/workflows", {"name": "X", "yaml": VALID_YAML}),
        ("GET", f"/api/v1/workflows/{wf_id}", None),
        ("PATCH", f"/api/v1/workflows/{wf_id}", {"name": "X"}),
        ("DELETE", f"/api/v1/workflows/{wf_id}", None),
        ("POST", f"/api/v1/workflows/{wf_id}/validate", {}),
    ]
    for method, path, payload in cases:
        response = operator_client.request(method, path, json=payload, headers=headers)
        assert response.status_code == 404, (method, path, response.text)
        assert response.json()["code"] == "not_found"


def test_workflow_list_pagination_and_cursor(admin_client: TestClient, container: AppContainer) -> None:
    headers = _admin_headers(admin_client, container)
    for index in range(5):
        response = admin_client.post(
            "/api/v1/workflows",
            json={"name": f"WF {index}", "yaml": VALID_YAML},
            headers=headers,
        )
        assert response.status_code == 201, response.text

    first = admin_client.get("/api/v1/workflows", params={"limit": 2}, headers=headers)
    assert first.status_code == 200
    first_body = first.json()
    assert len(first_body["items"]) == 2
    assert first_body["next_cursor"]
    first_ids = [item["id"] for item in first_body["items"]]

    second = admin_client.get(
        "/api/v1/workflows",
        params={"limit": 2, "after": first_body["next_cursor"]},
        headers=headers,
    )
    assert second.status_code == 200
    second_body = second.json()
    assert len(second_body["items"]) == 2
    assert second_body["next_cursor"]
    second_ids = [item["id"] for item in second_body["items"]]

    third = admin_client.get(
        "/api/v1/workflows",
        params={"limit": 2, "after": second_body["next_cursor"]},
        headers=headers,
    )
    assert third.status_code == 200
    third_body = third.json()
    assert len(third_body["items"]) == 1
    assert third_body["next_cursor"] is None
    third_ids = [item["id"] for item in third_body["items"]]

    all_ids = first_ids + second_ids + third_ids
    assert len(all_ids) == len(set(all_ids)) == 5
    names = {item["name"] for page in (first_body, second_body, third_body) for item in page["items"]}
    assert names == {f"WF {index}" for index in range(5)}

    bad_cursor = admin_client.get("/api/v1/workflows", params={"after": "non-un-cursore"}, headers=headers)
    assert bad_cursor.status_code == 400
    assert bad_cursor.json()["code"] == "validation_error"

    bad_limit = admin_client.get("/api/v1/workflows", params={"limit": 0}, headers=headers)
    assert bad_limit.status_code == 400
    assert bad_limit.json()["code"] == "validation_error"
