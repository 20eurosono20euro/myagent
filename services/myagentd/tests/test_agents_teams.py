"""M-01 parte 1: profili agente e team (definizioni, validazione, ETag, audit)."""

from __future__ import annotations

import json
from typing import Any

from fastapi.testclient import TestClient
from myagentd.core.container import AppContainer
from myagentd.db.models import AuditEvent, Provider, TeamMember
from myagentd.db.repositories import LOCAL_WORKSPACE_ID, ProviderRepository
from myagentd.team.validation import (
    contains_secret,
    validate_agent_fields,
    validate_team_consistency,
    validate_team_fields,
)
from sqlalchemy import func, select

from test_auth import bearer, do_bootstrap, pair_device


# --------------------------------------------------------------------- helper
def _agent_payload(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "name": "Ricercatore",
        "role": "researcher",
        "instructions": "Cerca fonti affidabili e cita i documenti.",
    }
    payload.update(overrides)
    return payload


def _team_payload(member_ids: list[str], **overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "name": "Team ricerca",
        "members": [{"agent_id": agent_id, "role": "researcher"} for agent_id in member_ids],
    }
    payload.update(overrides)
    return payload


def _admin_headers(admin_client: TestClient, container: AppContainer) -> dict[str, str]:
    return bearer(do_bootstrap(admin_client, container))


def _create_agent(admin_client: TestClient, headers: dict[str, str], **overrides: Any) -> dict[str, Any]:
    response = admin_client.post("/api/v1/agents", json=_agent_payload(**overrides), headers=headers)
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


def _create_team(
    admin_client: TestClient, headers: dict[str, str], member_ids: list[str], **overrides: Any
) -> dict[str, Any]:
    response = admin_client.post(
        "/api/v1/teams", json=_team_payload(member_ids, **overrides), headers=headers
    )
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


def _audit_actions(container: AppContainer, prefix: str) -> list[AuditEvent]:
    with container.db.session() as session:
        return list(
            session.scalars(
                select(AuditEvent).where(AuditEvent.action.like(f"{prefix}.%")).order_by(AuditEvent.seq)
            )
        )


def _error_types(problem: dict[str, Any]) -> set[str]:
    return {str(item.get("type")) for item in problem.get("errors") or []}


def _error_fields(problem: dict[str, Any]) -> set[str]:
    return {str(item.get("field")) for item in problem.get("errors") or []}


def _create_provider(container: AppContainer) -> str:
    with container.db.session() as session:
        provider = ProviderRepository(session).create(
            workspace_id=LOCAL_WORKSPACE_ID, name="OpenAI", kind="openai"
        )
        return provider.id


# ============================================================== unit: validazione
def test_validate_agent_fields_unit() -> None:
    normalized, errors = validate_agent_fields(
        {
            "name": "  Ricercatore  ",
            "role": "researcher",
            "instructions": "",
            "tools": ["fs.read", "fs.read", "http.fetch"],
            "permissions": {"allowed_tools": ["fs.read"], "max_risk_class": "R1", "can_delegate": False},
            "budget": {"max_tokens": 1000, "max_cost_usd": "1.080"},
        },
        partial=False,
    )
    assert errors == []
    assert normalized["name"] == "Ricercatore"
    assert normalized["instructions"] == ""
    assert normalized["tools"] == ["fs.read", "http.fetch"]
    assert normalized["permissions"] == {
        "allowed_tools": ["fs.read"],
        "max_risk_class": "R1",
        "can_delegate": False,
    }
    assert normalized["budget"] == {"max_tokens": 1000, "max_cost_usd": "1.08"}
    assert normalized["description"] is None
    assert normalized["enabled"] is True

    missing, missing_errors = validate_agent_fields({"name": "Solo nome"}, partial=False)
    assert {"role", "instructions"} <= _error_fields({"errors": missing_errors})
    assert "required" in _error_types({"errors": missing_errors})
    assert missing.get("permissions") == {}

    bad, bad_errors = validate_agent_fields(
        {
            "name": "Agente",
            "role": "reviewer",
            "instructions": "Usa api_key=sk-1234567890abcdef per accedere.",
            "permissions": {"max_risk_class": "R9", "allowed_tools": ["ok", ""]},
            "budget": {"max_iterations": -1, "max_cost_usd": "abc", "sconosciuto": 1},
            "unknown": "x",
        },
        partial=False,
    )
    types = _error_types({"errors": bad_errors})
    fields = _error_fields({"errors": bad_errors})
    assert "secret_not_allowed" in types
    assert "instructions" in fields
    assert "invalid_risk_class" in types
    assert "permissions.max_risk_class" in fields
    assert "invalid_value" in types
    assert "permissions.allowed_tools[1]" in fields
    assert "out_of_range" in types
    assert "budget.max_iterations" in fields
    assert "invalid_decimal" in types
    assert "budget.max_cost_usd" in fields
    assert "unknown_field" in types
    assert "budget.sconosciuto" in fields and "unknown" in fields
    assert "unknown" not in bad

    partial, partial_errors = validate_agent_fields(
        {"budget": {"max_tokens": None}, "permissions": {"can_delegate": True}}, partial=True
    )
    assert partial_errors == []
    assert partial["budget"] == {"max_tokens": None}
    assert partial["permissions"] == {"can_delegate": True}
    # Un budget/permessi esplicitamente null non sono ammessi.
    _, null_errors = validate_agent_fields({"budget": None}, partial=True)
    assert _error_types({"errors": null_errors}) == {"invalid_type"}

    # provider_id vuoto normalizzato a None; description vuota a None.
    blanks, blank_errors = validate_agent_fields(
        {"description": "  ", "provider_id": "  ", "model": ""}, partial=True
    )
    assert blank_errors == []
    assert blanks == {"description": None, "provider_id": None, "model": None}

    # Troppi pochi decimali / valore fuori range.
    _, cost_errors = validate_agent_fields(
        {
            "name": "A",
            "role": "r",
            "instructions": "i",
            "budget": {"max_cost_usd": "1.1234567"},
        },
        partial=False,
    )
    assert _error_types({"errors": cost_errors}) == {"invalid_decimal"}
    _, big_errors = validate_agent_fields(
        {"name": "A", "role": "r", "instructions": "i", "budget": {"max_tokens": 10**13}},
        partial=False,
    )
    assert _error_types({"errors": big_errors}) == {"out_of_range"}


def test_validate_team_fields_and_consistency_unit() -> None:
    members = [{"agent_id": "agt_a", "role": "coordinator"}, {"agent_id": "agt_b"}]
    normalized, errors = validate_team_fields(
        {
            "name": "  Team  ",
            "members": members,
            "limits": {"max_agents": 3, "max_depth": 1, "max_tasks": 10},
            "budget": {"max_cost_usd": "2.5"},
        },
        partial=False,
    )
    assert errors == []
    assert normalized["name"] == "Team"
    assert normalized["strategy"] == "supervisor"
    assert normalized["coordinator_agent_id"] is None
    assert normalized["limits"] == {"max_agents": 3, "max_depth": 1, "max_tasks": 10}
    assert normalized["budget"] == {"max_cost_usd": "2.5"}
    assert normalized["enabled"] is True

    _, bad = validate_team_fields(
        {
            "name": "Team",
            "strategy": "sconosciuta",
            "members": [
                {"agent_id": "agt_a"},
                {"agent_id": "agt_a"},
                {"agent_id": "agt_b", "boh": 1},
            ],
            "limits": {"max_depth": 2, "max_tasks": 51, "max_agents": 0},
            "budget": {"max_seconds": 0, "boh": 1},
            "extra": True,
        },
        partial=False,
    )
    types = _error_types({"errors": bad})
    fields = _error_fields({"errors": bad})
    assert {
        "invalid_strategy",
        "duplicate_member",
        "unknown_field",
        "max_depth_not_supported",
        "out_of_range",
    } <= types
    assert "strategy" in fields
    assert "members[1].agent_id" in fields
    assert "members[2].boh" in fields
    assert "limits.max_depth" in fields
    assert "limits.max_tasks" in fields
    assert "budget.max_seconds" in fields
    assert "extra" in fields

    _, no_members = validate_team_fields({"name": "Vuoto", "members": []}, partial=False)
    assert _error_types({"errors": no_members}) == {"members_required"}
    _, missing = validate_team_fields({"name": "Vuoto"}, partial=False)
    assert {"members"} <= _error_fields({"errors": missing})

    _, secret_errors = validate_team_fields(
        {
            "name": "Team",
            "description": "Bearer abcdefghijklmnop",
            "members": [{"agent_id": "agt_a"}],
        },
        partial=False,
    )
    assert _error_types({"errors": secret_errors}) == {"secret_not_allowed"}
    assert _error_fields({"errors": secret_errors}) == {"description"}

    # Coerenza: max_agents >= membri, coordinatore membro.
    consistency = validate_team_consistency(
        [{"agent_id": "agt_a"}, {"agent_id": "agt_b"}],
        {"max_agents": 1},
        "agt_c",
    )
    fields = _error_fields({"errors": consistency})
    types = _error_types({"errors": consistency})
    assert "limits.max_agents" in fields and "max_agents_below_members" in types
    assert "coordinator_agent_id" in fields and "coordinator_not_member" in types
    assert validate_team_consistency([{"agent_id": "agt_a"}], {"max_agents": 1}, "agt_a") == []
    assert validate_team_consistency([], {}, None)[0]["type"] == "members_required"

    assert contains_secret("sk-1234567890abcdef") is True
    assert contains_secret("https://user:pass@example.com") is True
    assert contains_secret("https://api.example.com:443") is False
    assert contains_secret("Cerca fonti affidabili") is False


# ============================================================== API: agenti
def test_agent_crud_etag_validation_and_audit(admin_client: TestClient, container: AppContainer) -> None:
    tokens = do_bootstrap(admin_client, container)
    headers = bearer(tokens)
    marker = "SEGRETO-ISTRUZIONI-MARKER-7c1d"
    created = admin_client.post(
        "/api/v1/agents",
        json=_agent_payload(
            description="Agente di ricerca",
            instructions=f"Cerca fonti. {marker}",
            model="gpt-test",
            tools=["fs.read", "http.fetch"],
            permissions={
                "allowed_tools": ["fs.read", "http.fetch"],
                "max_risk_class": "R3",
                "can_delegate": False,
            },
            budget={
                "max_cost_usd": "5.50",
                "max_tokens": 1000,
                "max_iterations": 10,
                "max_tool_calls": 20,
            },
        ),
        headers=headers,
    )
    assert created.status_code == 201, created.text
    assert created.headers["etag"] == '"1"'
    body = created.json()
    agent_id = body["id"]
    assert agent_id.startswith("agt_")
    assert created.headers["location"] == f"/api/v1/agents/{agent_id}"
    assert body["name"] == "Ricercatore"
    assert body["role"] == "researcher"
    assert body["description"] == "Agente di ricerca"
    assert body["instructions"] == f"Cerca fonti. {marker}"
    assert body["model"] == "gpt-test"
    assert body["provider_id"] is None
    assert body["tools"] == ["fs.read", "http.fetch"]
    assert body["permissions"]["max_risk_class"] == "R3"
    assert body["budget"]["max_cost_usd"] == "5.5"
    assert body["budget"]["max_tokens"] == 1000
    assert body["enabled"] is True
    assert body["version"] == 1
    assert body["etag"] == '"1"'
    assert body["created_at"].endswith("Z")
    assert body["updated_at"].endswith("Z")

    url = f"/api/v1/agents/{agent_id}"
    got = admin_client.get(url, headers=headers)
    assert got.status_code == 200
    assert got.headers["etag"] == '"1"'
    page = admin_client.get("/api/v1/agents", headers=headers)
    assert [item["id"] for item in page.json()["items"]] == [agent_id]
    assert page.json()["next_cursor"] is None

    # Nome duplicato -> 409 conflict.
    duplicate = admin_client.post("/api/v1/agents", json=_agent_payload(), headers=headers)
    assert duplicate.status_code == 409
    assert duplicate.json()["code"] == "conflict"

    # Validazione: extra field (es. segreto) e pattern di segreto -> 400.
    extra_field = admin_client.post(
        "/api/v1/agents",
        json=_agent_payload(api_key="sk-1234567890abcdef"),
        headers=headers,
    )
    assert extra_field.status_code == 400
    assert extra_field.json()["code"] == "validation_error"
    assert "body.api_key" in _error_fields(extra_field.json())
    secret = admin_client.post(
        "/api/v1/agents",
        json=_agent_payload(name="Altro", instructions="token=abcdefgh12345678"),
        headers=headers,
    )
    assert secret.status_code == 400
    assert secret.json()["code"] == "validation_error"
    assert "secret_not_allowed" in _error_types(secret.json())
    assert "instructions" in _error_fields(secret.json())
    assert len(admin_client.get("/api/v1/agents", headers=headers).json()["items"]) == 1

    # If-Match obbligatorio, corretto e forte.
    patch1 = {
        "name": "Ricercatore bis",
        "description": None,
        "model": "gpt-bis",
        "permissions": {"denied_tools": ["shell.exec"]},
        "budget": {"max_tokens": 500},
    }
    missing = admin_client.patch(url, json=patch1, headers=headers)
    assert missing.status_code == 412
    assert missing.json()["code"] == "precondition_failed"
    assert missing.json()["errors"][0]["field"] == "header.If-Match"
    wrong = admin_client.patch(url, json=patch1, headers={**headers, "If-Match": '"99"'})
    assert wrong.status_code == 412
    assert wrong.json()["code"] == "precondition_failed"
    weak = admin_client.patch(url, json=patch1, headers={**headers, "If-Match": 'W/"1"'})
    assert weak.status_code == 412

    updated = admin_client.patch(url, json=patch1, headers={**headers, "If-Match": '"1"'})
    assert updated.status_code == 200, updated.text
    assert updated.headers["etag"] == '"2"'
    body2 = updated.json()
    assert body2["version"] == 2
    assert body2["name"] == "Ricercatore bis"
    assert body2["description"] is None
    assert body2["model"] == "gpt-bis"
    # I campi mappa si uniscono per chiave; le chiavi esistenti restano.
    assert body2["permissions"]["allowed_tools"] == ["fs.read", "http.fetch"]
    assert body2["permissions"]["max_risk_class"] == "R3"
    assert body2["permissions"]["denied_tools"] == ["shell.exec"]
    assert body2["budget"] == {
        "max_cost_usd": "5.5",
        "max_tokens": 500,
        "max_iterations": 10,
        "max_tool_calls": 20,
    }

    stale = admin_client.patch(url, json={"name": "Vecchio"}, headers={**headers, "If-Match": '"1"'})
    assert stale.status_code == 412

    # Il nome di un altro agente non si può riusare.
    other = _create_agent(admin_client, headers, name="Altro agente")
    conflict = admin_client.patch(
        f"/api/v1/agents/{agent_id}", json={"name": "Altro agente"}, headers={**headers, "If-Match": '"2"'}
    )
    assert conflict.status_code == 409
    assert conflict.json()["code"] == "conflict"
    assert admin_client.get(url, headers=headers).json()["version"] == 2
    assert other["name"] == "Altro agente"

    # Errori di validazione non cambiano versione né contenuto.
    for patch_body in (
        {"permissions": {"max_risk_class": "R9"}},
        {"budget": {"max_tokens": -5}},
        {"budget": {"max_cost_usd": "1.1234567"}},
        {"enabled": None},
        {"name": None},
    ):
        invalid = admin_client.patch(url, json=patch_body, headers={**headers, "If-Match": '"2"'})
        assert invalid.status_code == 400, (patch_body, invalid.text)
        assert invalid.json()["code"] == "validation_error"
        assert invalid.json()["errors"]
    empty_patch = admin_client.patch(url, json={}, headers={**headers, "If-Match": '"2"'})
    assert empty_patch.status_code == 400
    assert empty_patch.json()["code"] == "validation_error"
    unchanged = admin_client.get(url, headers=headers).json()
    assert unchanged["version"] == 2
    assert unchanged["name"] == "Ricercatore bis"
    assert unchanged["etag"] == '"2"'

    # Seconda modifica: null rimuove una chiave dalla mappa; enabled si aggiorna.
    updated2 = admin_client.patch(
        url,
        json={"budget": {"max_tokens": None}, "enabled": False},
        headers={**headers, "If-Match": '"2"'},
    )
    assert updated2.status_code == 200, updated2.text
    assert updated2.headers["etag"] == '"3"'
    body3 = updated2.json()
    assert body3["version"] == 3
    assert body3["enabled"] is False
    assert "max_tokens" not in body3["budget"]
    assert body3["budget"]["max_cost_usd"] == "5.5"

    # DELETE: If-Match obbligatorio e corrispondente; poi 404.
    assert admin_client.delete(url, headers=headers).status_code == 412
    assert admin_client.delete(url, headers={**headers, "If-Match": '"1"'}).status_code == 412
    deleted = admin_client.delete(url, headers={**headers, "If-Match": '"3"'})
    assert deleted.status_code == 204
    assert deleted.content == b""
    assert admin_client.get(url, headers=headers).status_code == 404
    assert admin_client.delete(url, headers={**headers, "If-Match": '"3"'}).status_code == 404
    assert (
        admin_client.patch(url, json={"name": "X"}, headers={**headers, "If-Match": '"3"'}).status_code == 404
    )

    # Audit: solo metadati, nessun contenuto delle istruzioni né segreti.
    events = _audit_actions(container, "agent")
    assert [event.action for event in events] == [
        "agent.created",
        "agent.updated",
        "agent.created",
        "agent.updated",
        "agent.deleted",
    ]
    assert all(event.target_type == "agent" for event in events)
    assert events[0].target_id == agent_id
    assert events[0].actor_id == tokens["device_id"]
    assert events[0].details == {"name": "Ricercatore", "version": 1}
    assert events[1].target_id == agent_id
    assert events[1].details == {
        "fields": ["budget", "description", "model", "name", "permissions"],
        "version": 2,
    }
    # Il secondo `agent.created` è "Altro agente".
    assert events[2].target_id == other["id"]
    assert events[2].details == {"name": "Altro agente", "version": 1}
    assert events[3].target_id == agent_id
    assert events[3].details == {"fields": ["budget", "enabled"], "version": 3}
    assert events[4].details == {"name": "Ricercatore bis", "version": 3}
    dumped = json.dumps([event.details for event in events], ensure_ascii=False)
    assert marker not in dumped
    assert "SEGRETO" not in dumped
    assert "sk-" not in dumped
    assert "fs.read" not in dumped


def test_agent_provider_reference_validation_and_set_null(
    admin_client: TestClient, container: AppContainer
) -> None:
    headers = _admin_headers(admin_client, container)
    provider_id = _create_provider(container)

    bad = admin_client.post(
        "/api/v1/agents", json=_agent_payload(provider_id="prov_inesistente"), headers=headers
    )
    assert bad.status_code == 400
    assert bad.json()["code"] == "validation_error"
    assert _error_types(bad.json()) == {"provider_not_found"}
    assert _error_fields(bad.json()) == {"provider_id"}

    created = admin_client.post(
        "/api/v1/agents", json=_agent_payload(provider_id=provider_id), headers=headers
    )
    assert created.status_code == 201, created.text
    agent_id = created.json()["id"]
    assert created.json()["provider_id"] == provider_id

    bad_patch = admin_client.patch(
        f"/api/v1/agents/{agent_id}",
        json={"provider_id": "prov_inesistente"},
        headers={**headers, "If-Match": '"1"'},
    )
    assert bad_patch.status_code == 400
    assert _error_types(bad_patch.json()) == {"provider_not_found"}
    assert admin_client.get(f"/api/v1/agents/{agent_id}", headers=headers).json()["version"] == 1

    # L'eliminazione del provider azzera il riferimento (ON DELETE SET NULL).
    with container.db.session() as session:
        provider = session.get(Provider, provider_id)
        assert provider is not None
        session.delete(provider)
        session.flush()
    after = admin_client.get(f"/api/v1/agents/{agent_id}", headers=headers)
    assert after.status_code == 200
    assert after.json()["provider_id"] is None


# ============================================================== API: team
def test_team_crud_etag_validation_and_audit(admin_client: TestClient, container: AppContainer) -> None:
    tokens = do_bootstrap(admin_client, container)
    headers = bearer(tokens)
    coordinator = _create_agent(admin_client, headers, name="Coordinatore", role="coordinator")
    researcher = _create_agent(admin_client, headers, name="Ricercatore", role="researcher")
    reviewer = _create_agent(admin_client, headers, name="Revisore", role="reviewer")
    disabled = _create_agent(admin_client, headers, name="Disabilitato", role="reviewer")
    off = admin_client.patch(
        f"/api/v1/agents/{disabled['id']}",
        json={"enabled": False},
        headers={**headers, "If-Match": '"1"'},
    )
    assert off.status_code == 200

    marker = "SEGRETO-DESCRIZIONE-TEAM-4b2e"
    created = admin_client.post(
        "/api/v1/teams",
        json={
            "name": "Team ricerca",
            "description": f"Team di prova. {marker}",
            "strategy": "supervisor",
            "members": [
                {"agent_id": coordinator["id"], "role": "coordinator"},
                {"agent_id": researcher["id"], "role": "researcher"},
            ],
            "limits": {
                "max_agents": 3,
                "max_concurrency": 2,
                "max_depth": 1,
                "timeout_seconds": 600,
                "max_tasks": 20,
                "max_messages": 100,
            },
            "budget": {
                "max_cost_usd": "10",
                "max_tokens": 50_000,
                "max_iterations": 30,
                "max_tool_calls": 100,
                "max_seconds": 900,
            },
        },
        headers=headers,
    )
    assert created.status_code == 201, created.text
    assert created.headers["etag"] == '"1"'
    body = created.json()
    team_id = body["id"]
    assert team_id.startswith("team_")
    assert created.headers["location"] == f"/api/v1/teams/{team_id}"
    assert body["name"] == "Team ricerca"
    assert body["description"] == f"Team di prova. {marker}"
    assert body["strategy"] == "supervisor"
    # Default del contratto: unico membro con ruolo `coordinator`.
    assert body["coordinator_agent_id"] == coordinator["id"]
    assert body["members"] == [
        {"agent_id": coordinator["id"], "role": "coordinator"},
        {"agent_id": researcher["id"], "role": "researcher"},
    ]
    assert body["limits"]["max_agents"] == 3
    assert body["limits"]["max_depth"] == 1
    assert body["budget"]["max_cost_usd"] == "10"
    assert body["budget"]["max_seconds"] == 900
    assert body["enabled"] is True
    assert body["version"] == 1
    assert body["etag"] == '"1"'
    assert body["created_at"].endswith("Z")
    assert body["updated_at"].endswith("Z")

    url = f"/api/v1/teams/{team_id}"
    got = admin_client.get(url, headers=headers)
    assert got.status_code == 200
    assert got.headers["etag"] == '"1"'
    page = admin_client.get("/api/v1/teams", headers=headers)
    assert [item["id"] for item in page.json()["items"]] == [team_id]
    assert page.json()["next_cursor"] is None

    duplicate = admin_client.post("/api/v1/teams", json=_team_payload([researcher["id"]]), headers=headers)
    assert duplicate.status_code == 409
    assert duplicate.json()["code"] == "conflict"

    # Validazione su POST: strategy, membri, coordinatore, limiti, budget.
    invalid_create = admin_client.post(
        "/api/v1/teams",
        json={
            "name": "Team invalido",
            "strategy": "sconosciuta",
            "members": [{"agent_id": "agt_inesistente"}],
            "limits": {"max_depth": 2, "max_tasks": 99},
        },
        headers=headers,
    )
    assert invalid_create.status_code == 400
    assert invalid_create.json()["code"] == "validation_error"
    assert invalid_create.json()["errors"]

    bad_strategy = admin_client.post(
        "/api/v1/teams",
        json=_team_payload([researcher["id"]], name="Team B", strategy="consensus_v2"),
        headers=headers,
    )
    assert bad_strategy.status_code == 400
    assert bad_strategy.json()["code"] == "validation_error"
    assert "strategy" in " ".join(_error_fields(bad_strategy.json()))

    missing_member = admin_client.post(
        "/api/v1/teams",
        json=_team_payload(["agt_inesistente"], name="Team C"),
        headers=headers,
    )
    assert missing_member.status_code == 400
    assert _error_types(missing_member.json()) == {"member_not_found"}
    assert _error_fields(missing_member.json()) == {"members[0].agent_id"}

    disabled_member = admin_client.post(
        "/api/v1/teams",
        json=_team_payload([disabled["id"]], name="Team D"),
        headers=headers,
    )
    assert disabled_member.status_code == 400
    assert _error_types(disabled_member.json()) == {"member_disabled"}

    duplicate_member = admin_client.post(
        "/api/v1/teams",
        json=_team_payload([researcher["id"], researcher["id"]], name="Team E"),
        headers=headers,
    )
    assert duplicate_member.status_code == 400
    assert _error_types(duplicate_member.json()) == {"duplicate_member"}

    no_members = admin_client.post("/api/v1/teams", json={"name": "Team F", "members": []}, headers=headers)
    assert no_members.status_code == 400
    assert _error_types(no_members.json()) == {"members_required"}

    bad_coordinator = admin_client.post(
        "/api/v1/teams",
        json=_team_payload([researcher["id"]], name="Team G", coordinator_agent_id=reviewer["id"]),
        headers=headers,
    )
    assert bad_coordinator.status_code == 400
    assert _error_types(bad_coordinator.json()) == {"coordinator_not_member"}
    assert _error_fields(bad_coordinator.json()) == {"coordinator_agent_id"}

    low_agents = admin_client.post(
        "/api/v1/teams",
        json=_team_payload(
            [researcher["id"], reviewer["id"]],
            name="Team H",
            limits={"max_agents": 1},
        ),
        headers=headers,
    )
    assert low_agents.status_code == 400
    assert _error_types(low_agents.json()) == {"max_agents_below_members"}
    assert _error_fields(low_agents.json()) == {"limits.max_agents"}

    # PATCH: If-Match obbligatorio, poi merge per chiave e sostituzione membri.
    patch_body = {
        "name": "Team ricerca bis",
        "description": None,
        "strategy": "pipeline",
        "coordinator_agent_id": researcher["id"],
        "members": [
            {"agent_id": researcher["id"], "role": "researcher"},
            {"agent_id": reviewer["id"], "role": "reviewer"},
        ],
        "limits": {"max_agents": 4},
        "budget": {"max_tokens": 4000},
    }
    assert admin_client.patch(url, json=patch_body, headers=headers).status_code == 412
    assert admin_client.patch(url, json=patch_body, headers={**headers, "If-Match": '"9"'}).status_code == 412
    updated = admin_client.patch(url, json=patch_body, headers={**headers, "If-Match": '"1"'})
    assert updated.status_code == 200, updated.text
    assert updated.headers["etag"] == '"2"'
    body2 = updated.json()
    assert body2["version"] == 2
    assert body2["name"] == "Team ricerca bis"
    assert body2["description"] is None
    assert body2["strategy"] == "pipeline"
    assert body2["coordinator_agent_id"] == researcher["id"]
    assert body2["members"] == [
        {"agent_id": researcher["id"], "role": "researcher"},
        {"agent_id": reviewer["id"], "role": "reviewer"},
    ]
    assert body2["limits"] == {
        "max_agents": 4,
        "max_concurrency": 2,
        "max_depth": 1,
        "timeout_seconds": 600,
        "max_tasks": 20,
        "max_messages": 100,
    }
    assert body2["budget"]["max_cost_usd"] == "10"
    assert body2["budget"]["max_tokens"] == 4000
    assert body2["budget"]["max_iterations"] == 30

    stale = admin_client.patch(url, json={"name": "Vecchio"}, headers={**headers, "If-Match": '"1"'})
    assert stale.status_code == 412

    # Errori semantici su PATCH: nessuna modifica, versione invariata.
    invalid_patches: list[tuple[dict[str, Any], set[str], set[str]]] = [
        (
            {"coordinator_agent_id": coordinator["id"]},
            {"coordinator_not_member"},
            {"coordinator_agent_id"},
        ),
        (
            {"members": [{"agent_id": "agt_inesistente"}]},
            {"member_not_found"},
            {"members[0].agent_id"},
        ),
        (
            {"members": [{"agent_id": disabled["id"]}]},
            {"member_disabled"},
            {"members[0].agent_id"},
        ),
        (
            {"members": [{"agent_id": researcher["id"]}, {"agent_id": researcher["id"]}]},
            {"duplicate_member"},
            {"members[1].agent_id"},
        ),
        (
            {"limits": {"max_coordinator_turns": 51}},
            {"out_of_range"},
            {"limits.max_coordinator_turns"},
        ),
        (
            {"limits": {"max_depth": 2}},
            {"max_depth_not_supported"},
            {"limits.max_depth"},
        ),
        (
            {"limits": {"max_tasks": 100}},
            {"out_of_range"},
            {"limits.max_tasks"},
        ),
        (
            {"budget": {"max_cost_usd": "1.1234567"}},
            {"invalid_decimal"},
            {"budget.max_cost_usd"},
        ),
        (
            {"strategy": "boh"},
            {"literal_error"},
            {"body.strategy"},
        ),
    ]
    for patch, expected_types, expected_fields in invalid_patches:
        response = admin_client.patch(url, json=patch, headers={**headers, "If-Match": '"2"'})
        assert response.status_code == 400, (patch, response.text)
        assert response.json()["code"] == "validation_error"
        assert _error_types(response.json()) == expected_types, (patch, response.json())
        assert _error_fields(response.json()) == expected_fields, (patch, response.json())
    # members vuoti e max_agents < membri sul PATCH.
    empty_members = admin_client.patch(url, json={"members": []}, headers={**headers, "If-Match": '"2"'})
    assert empty_members.status_code == 400
    assert _error_types(empty_members.json()) == {"members_required"}
    too_few = admin_client.patch(
        url,
        json={"limits": {"max_agents": 1}},
        headers={**headers, "If-Match": '"2"'},
    )
    assert too_few.status_code == 400
    assert _error_types(too_few.json()) == {"max_agents_below_members"}
    assert _error_fields(too_few.json()) == {"limits.max_agents"}
    empty_patch = admin_client.patch(url, json={}, headers={**headers, "If-Match": '"2"'})
    assert empty_patch.status_code == 400
    unchanged = admin_client.get(url, headers=headers).json()
    assert unchanged["version"] == 2
    assert unchanged["name"] == "Team ricerca bis"
    assert unchanged["etag"] == '"2"'

    # DELETE: If-Match obbligatorio e corrispondente; team_members rimosse; poi 404.
    assert admin_client.delete(url, headers=headers).status_code == 412
    assert admin_client.delete(url, headers={**headers, "If-Match": '"1"'}).status_code == 412
    deleted = admin_client.delete(url, headers={**headers, "If-Match": '"2"'})
    assert deleted.status_code == 204
    assert deleted.content == b""
    assert admin_client.get(url, headers=headers).status_code == 404
    assert admin_client.delete(url, headers={**headers, "If-Match": '"2"'}).status_code == 404
    with container.db.session() as session:
        members_left = session.scalar(
            select(func.count()).select_from(TeamMember).where(TeamMember.team_id == team_id)
        )
        assert members_left == 0

    # Audit team: solo created/updated/deleted, nessun contenuto né id dei membri.
    events = _audit_actions(container, "team")
    assert [event.action for event in events] == ["team.created", "team.updated", "team.deleted"]
    assert all(event.target_type == "team" for event in events)
    assert all(event.target_id == team_id for event in events)
    assert all(event.actor_id == tokens["device_id"] for event in events)
    assert events[0].details == {"name": "Team ricerca", "version": 1}
    assert events[1].details == {
        "fields": ["budget", "coordinator_agent_id", "description", "limits", "members", "name", "strategy"],
        "version": 2,
    }
    assert events[2].details == {"name": "Team ricerca bis", "version": 2}
    dumped = json.dumps([event.details for event in events], ensure_ascii=False)
    assert marker not in dumped
    assert "SEGRETO" not in dumped
    assert coordinator["id"] not in dumped
    assert researcher["id"] not in dumped
    assert "pipeline" not in dumped


def test_agent_delete_blocked_when_referenced_by_team(
    admin_client: TestClient, container: AppContainer
) -> None:
    headers = _admin_headers(admin_client, container)
    agent_a = _create_agent(admin_client, headers, name="Agente A")
    agent_b = _create_agent(admin_client, headers, name="Agente B")
    team = _create_team(
        admin_client,
        headers,
        [agent_a["id"]],
        name="Team condiviso",
        members=[{"agent_id": agent_a["id"], "role": "coordinator"}],
    )
    team_id = team["id"]
    assert team["coordinator_agent_id"] == agent_a["id"]

    blocked = admin_client.delete(f"/api/v1/agents/{agent_a['id']}", headers={**headers, "If-Match": '"1"'})
    assert blocked.status_code == 409
    problem = blocked.json()
    assert problem["code"] == "agent_in_use"
    assert problem["teams"] == [{"id": team_id, "name": "Team condiviso"}]
    # L'agente resta intatto (nessuna cancellazione parziale).
    still_there = admin_client.get(f"/api/v1/agents/{agent_a['id']}", headers=headers)
    assert still_there.status_code == 200
    assert still_there.json()["version"] == 1
    assert [event.action for event in _audit_actions(container, "agent")] == [
        "agent.created",
        "agent.created",
    ]

    # Rimuovere l'agente dal team lo rende eliminabile.
    swap = admin_client.patch(
        f"/api/v1/teams/{team_id}",
        json={
            "members": [{"agent_id": agent_b["id"], "role": "coordinator"}],
            "coordinator_agent_id": agent_b["id"],
        },
        headers={**headers, "If-Match": '"1"'},
    )
    assert swap.status_code == 200, swap.text
    assert swap.json()["members"] == [{"agent_id": agent_b["id"], "role": "coordinator"}]
    removed = admin_client.delete(f"/api/v1/agents/{agent_a['id']}", headers={**headers, "If-Match": '"1"'})
    assert removed.status_code == 204
    assert admin_client.get(f"/api/v1/agents/{agent_a['id']}", headers=headers).status_code == 404

    # Il coordinatore resta protetto finché è referenziato come coordinatore/membro.
    blocked_b = admin_client.delete(f"/api/v1/agents/{agent_b['id']}", headers={**headers, "If-Match": '"1"'})
    assert blocked_b.status_code == 409
    assert blocked_b.json()["code"] == "agent_in_use"


def test_agent_delete_blocked_by_coordinator_reference(
    admin_client: TestClient, container: AppContainer
) -> None:
    headers = _admin_headers(admin_client, container)
    agent = _create_agent(admin_client, headers, name="Coordinatore solo")
    team = _create_team(
        admin_client,
        headers,
        [agent["id"]],
        name="Team coordinato",
        coordinator_agent_id=agent["id"],
    )
    blocked = admin_client.delete(f"/api/v1/agents/{agent['id']}", headers={**headers, "If-Match": '"1"'})
    assert blocked.status_code == 409
    assert blocked.json()["code"] == "agent_in_use"
    # Sostituendo il coordinatore con un altro membro, l'agente torna eliminabile.
    other = _create_agent(admin_client, headers, name="Sostituto")
    patched = admin_client.patch(
        f"/api/v1/teams/{team['id']}",
        json={
            "members": [{"agent_id": other["id"], "role": "coordinator"}],
            "coordinator_agent_id": other["id"],
        },
        headers={**headers, "If-Match": '"1"'},
    )
    assert patched.status_code == 200, patched.text
    deleted = admin_client.delete(f"/api/v1/agents/{agent['id']}", headers={**headers, "If-Match": '"1"'})
    assert deleted.status_code == 204


def test_agents_and_teams_pagination_cursor(admin_client: TestClient, container: AppContainer) -> None:
    headers = _admin_headers(admin_client, container)
    agents: list[dict[str, Any]] = []
    for index in range(5):
        agents.append(_create_agent(admin_client, headers, name=f"Agente {index}"))

    first = admin_client.get("/api/v1/agents", params={"limit": 2}, headers=headers)
    assert first.status_code == 200
    first_body = first.json()
    assert len(first_body["items"]) == 2
    assert first_body["next_cursor"]
    second = admin_client.get(
        "/api/v1/agents",
        params={"limit": 2, "after": first_body["next_cursor"]},
        headers=headers,
    )
    assert second.status_code == 200
    second_body = second.json()
    assert len(second_body["items"]) == 2
    assert second_body["next_cursor"]
    third = admin_client.get(
        "/api/v1/agents",
        params={"limit": 2, "after": second_body["next_cursor"]},
        headers=headers,
    )
    assert third.status_code == 200
    third_body = third.json()
    assert len(third_body["items"]) == 1
    assert third_body["next_cursor"] is None
    all_ids = [item["id"] for page in (first_body, second_body, third_body) for item in page["items"]]
    assert len(all_ids) == len(set(all_ids)) == 5
    assert set(all_ids) == {agent["id"] for agent in agents}

    for index in range(5):
        _create_team(
            admin_client,
            headers,
            [agents[index]["id"]],
            name=f"Team {index}",
        )
    team_pages: list[dict[str, Any]] = []
    cursor: str | None = None
    while True:
        params: dict[str, Any] = {"limit": 2}
        if cursor:
            params["after"] = cursor
        response = admin_client.get("/api/v1/teams", params=params, headers=headers)
        assert response.status_code == 200
        page_body = response.json()
        team_pages.append(page_body)
        cursor = page_body["next_cursor"]
        if cursor is None:
            break
    team_ids = [item["id"] for page in team_pages for item in page["items"]]
    assert len(team_ids) == len(set(team_ids)) == 5
    assert {item["name"] for page in team_pages for item in page["items"]} == {
        f"Team {index}" for index in range(5)
    }
    # Pagina 2 di team include i membri (nessuna N+1 che perda dati).
    for page in team_pages:
        for item in page["items"]:
            assert len(item["members"]) == 1

    bad_cursor = admin_client.get("/api/v1/agents", params={"after": "non-un-cursore"}, headers=headers)
    assert bad_cursor.status_code == 400
    assert bad_cursor.json()["code"] == "validation_error"
    bad_limit = admin_client.get("/api/v1/agents", params={"limit": 0}, headers=headers)
    assert bad_limit.status_code == 400
    assert bad_limit.json()["code"] == "validation_error"
    bad_limit_teams = admin_client.get("/api/v1/teams", params={"limit": 0}, headers=headers)
    assert bad_limit_teams.status_code == 400


def test_agent_team_routes_are_admin_only(
    admin_client: TestClient, operator_client: TestClient, container: AppContainer
) -> None:
    tokens = do_bootstrap(admin_client, container)
    headers = bearer(tokens)
    agent = _create_agent(admin_client, headers)
    agent_id = agent["id"]
    team = _create_team(admin_client, headers, [agent_id])
    team_id = team["id"]

    assert admin_client.get("/api/v1/agents").status_code == 401
    assert admin_client.get("/api/v1/teams").status_code == 401
    assert admin_client.get("/api/v1/agents", headers=headers).status_code == 200
    assert admin_client.get("/api/v1/teams", headers=headers).status_code == 200

    # Token operatore (paired): 403 sul listener admin.
    _paired, operator_tokens, _nonce = pair_device(
        admin_client, operator_client, tokens, name="telefono-team", tag="tm1"
    )
    operator_headers = bearer(operator_tokens)
    for method, path, payload in (
        ("GET", "/api/v1/agents", None),
        ("POST", "/api/v1/agents", _agent_payload(name="X")),
        ("GET", "/api/v1/teams", None),
        ("POST", "/api/v1/teams", _team_payload([agent_id], name="X")),
    ):
        response = admin_client.request(method, path, json=payload, headers=operator_headers)
        assert response.status_code == 403, (method, path, response.text)
        assert response.json()["code"] == "forbidden"

    # Sul listener operatore le route non esistono: 404 anche con token admin.
    cases: list[tuple[str, str, dict[str, Any] | None]] = [
        ("GET", "/api/v1/agents", None),
        ("POST", "/api/v1/agents", _agent_payload(name="X")),
        ("GET", f"/api/v1/agents/{agent_id}", None),
        ("PATCH", f"/api/v1/agents/{agent_id}", {"name": "X"}),
        ("DELETE", f"/api/v1/agents/{agent_id}", None),
        ("GET", "/api/v1/teams", None),
        ("POST", "/api/v1/teams", _team_payload([agent_id], name="X")),
        ("GET", f"/api/v1/teams/{team_id}", None),
        ("PATCH", f"/api/v1/teams/{team_id}", {"name": "X"}),
        ("DELETE", f"/api/v1/teams/{team_id}", None),
    ]
    for method, path, payload in cases:
        response = operator_client.request(method, path, json=payload, headers=headers)
        assert response.status_code == 404, (method, path, response.text)
        assert response.json()["code"] == "not_found"

    # Le risorse non sono cambiate dopo i tentativi respinti.
    assert admin_client.get(f"/api/v1/agents/{agent_id}", headers=headers).json()["version"] == 1
    assert admin_client.get(f"/api/v1/teams/{team_id}", headers=headers).json()["version"] == 1
