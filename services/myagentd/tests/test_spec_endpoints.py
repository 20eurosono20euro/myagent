"""Endpoint del contratto già dichiarati in OpenAPI: `/commands`, `/workspace`,
`/projects/{project_id}/instructions`, `GET/PATCH /settings`.

I test validano le risposte contro i JSON Schema di `docs/api/openapi.yaml`
(stesso registry del gate `test_openapi_conformance.py`), oltre ad autenticazione,
scope, audience admin, paginazione, onestà del registro comandi, precedenza e
provenienza delle istruzioni, ETag/If-Match, merge parziale, validazione 400,
audit redatto e persistenza dopo riavvio del container. Solo loopback, tmp_path
e provider fake.
"""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from myagentd.api.app import create_admin_app
from myagentd.core.container import build_container
from myagentd.core.logging import utc_now
from myagentd.db.models import AppSetting, AuditEvent, Project
from sqlalchemy import select

from conftest import ADMIN_BASE_URL, LOOPBACK_PEER, idem_headers, make_settings
from test_auth import bearer, create_direct_session
from test_harness import _env
from test_openapi_conformance import _check

EXPECTED_COMMANDS = [
    "/help",
    "/nuova",
    "/conversazioni",
    "/provider",
    "/utilizzo",
    "/stato",
    "/compact",
    "/export",
    "/import",
    "/files",
    "/memory",
]
AVAILABLE_COMMANDS = {"/help", "/nuova", "/conversazioni", "/provider", "/utilizzo", "/stato"}
PLANNED_COMMANDS = {"/compact", "/export", "/import", "/files", "/memory"}


def _read_only_headers(container: Any) -> dict[str, str]:
    tokens = create_direct_session(
        container,
        device_id="dev_readonly_spec",
        scopes=["read"],
        token="at_spec_read_only_0123456789",
        refresh="rt_spec_read_only_0123456789",
    )
    return bearer(tokens)


def _create_project(
    operator: TestClient,
    headers: dict[str, str],
    *,
    name: str,
    root: Path,
    instructions: str | None = None,
) -> str:
    payload: dict[str, Any] = {"name": name, "root_path": str(root)}
    if instructions is not None:
        payload["instructions"] = instructions
    response = operator.post("/api/v1/projects", json=payload, headers=idem_headers(headers))
    assert response.status_code == 201, response.text
    project_id: str = response.json()["id"]
    return project_id


# =========================================================================
# GET /commands
# =========================================================================
def test_commands_registry_pagination_and_honesty(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        _ = ws
        unauthenticated = operator.get("/api/v1/commands")
        assert unauthenticated.status_code == 401
        assert unauthenticated.json()["code"] == "unauthenticated"

        read_only = _read_only_headers(container)
        first = operator.get("/api/v1/commands?limit=3", headers=read_only)
        body = _check(first, "GET", "/commands", 200)
        assert body is not None
        assert len(body["items"]) == 3
        assert body["next_cursor"]
        names = [item["name"] for item in body["items"]]

        cursor = body["next_cursor"]
        pages = 1
        while cursor:
            page = _check(
                operator.get(f"/api/v1/commands?limit=3&after={cursor}", headers=read_only),
                "GET",
                "/commands",
                200,
            )
            assert page is not None
            names.extend(item["name"] for item in page["items"])
            cursor = page["next_cursor"]
            pages += 1
        assert pages == 4, "11 comandi con limite 3 → 4 pagine"
        assert names == EXPECTED_COMMANDS
        assert len(names) == len(set(names))

        full = _check(operator.get("/api/v1/commands", headers=headers), "GET", "/commands", 200)
        assert full is not None
        assert [item["name"] for item in full["items"]] == EXPECTED_COMMANDS
        assert full["next_cursor"] is None

        # Onestà: available solo con azione reale; planned sempre con motivo.
        by_name = {item["name"]: item for item in full["items"]}
        for name in AVAILABLE_COMMANDS:
            item = by_name[name]
            assert item["availability"] == "available"
            assert item["available"] is True
            assert item["reason"] is None
        for name in PLANNED_COMMANDS:
            item = by_name[name]
            assert item["availability"] == "planned"
            assert item["available"] is False
            assert isinstance(item["reason"], str) and item["reason"].strip()
        for item in full["items"]:
            assert (item["availability"] == "available") is item["available"]
            assert item["origin"] == "builtin"
            assert item["plugin_id"] is None
            assert item["id"] and item["description"] and item["category"]
        assert len({item["id"] for item in full["items"]}) == len(full["items"])

        # Cursore non valido e limiti fuori range → 400 validation_error.
        bad_cursor = operator.get("/api/v1/commands?after=non-un-cursore", headers=read_only)
        _check(bad_cursor, "GET", "/commands", 400)
        assert bad_cursor.json()["code"] == "validation_error"
        assert operator.get("/api/v1/commands?limit=0", headers=read_only).status_code == 400
        assert operator.get("/api/v1/commands?limit=201", headers=read_only).status_code == 400

        # Anche il listener admin serve il registro.
        _check(admin.get("/api/v1/commands", headers=headers), "GET", "/commands", 200)


# =========================================================================
# GET /workspace
# =========================================================================
def test_workspace_current_and_truthful_limits(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        _ = ws
        assert operator.get("/api/v1/workspace").status_code == 401
        read_only = _read_only_headers(container)

        response = operator.get("/api/v1/workspace", headers=read_only)
        body = _check(response, "GET", "/workspace", 200)
        assert body is not None
        assert body["id"] == "ws_local"
        assert body["name"] == "Workspace locale"
        assert body["schema_version"] == "1"
        assert body["created_at"].endswith("Z")
        assert body["updated_at"].endswith("Z")

        limits = body["limits"]
        daemon = container.settings
        assert limits["max_concurrent_runs"] == 1  # un solo worker v1
        assert limits["max_upload_bytes"] == daemon.max_body_bytes
        assert limits["run_timeout_seconds"] == daemon.run_timeout_seconds
        assert limits["max_sse_connections_per_device"] == daemon.event_max_connections_per_device
        assert limits["max_instructions_bytes"] == 16_000
        assert limits["max_agent_iterations"] == daemon.max_agent_iterations
        assert limits["max_tool_calls"] == daemon.max_tool_calls
        assert limits["max_loop_rounds"] == daemon.max_loop_rounds_cap
        # Limiti non applicati dal runtime: omessi, mai inventati.
        for unknown in ("max_projects", "max_devices", "max_context_tokens"):
            assert unknown not in limits

        _check(admin.get("/api/v1/workspace", headers=headers), "GET", "/workspace", 200)


# =========================================================================
# GET /projects/{project_id}/instructions
# =========================================================================
def test_project_instructions_precedence_provenance_and_truncation(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        _ = admin
        read_only = _read_only_headers(container)
        (ws / "AGENTS.md").write_text("Regole AGENTS del repository.\n", encoding="utf-8")
        (ws / "CLAUDE.md").write_text("Regole CLAUDE del repository.\n", encoding="utf-8")
        project_id = _create_project(
            operator, headers, name="Istruzioni", root=ws, instructions="Istruzioni native del dispositivo."
        )

        assert operator.get(f"/api/v1/projects/{project_id}/instructions").status_code == 401
        body = _check(
            operator.get(f"/api/v1/projects/{project_id}/instructions", headers=read_only),
            "GET",
            "/projects/{project_id}/instructions",
            200,
        )
        assert body is not None
        assert body["project_id"] == project_id
        items = body["items"]
        assert [item["source"] for item in items] == ["native", "agents_md", "claude_md"]
        assert [item["precedence"] for item in items] == [1, 2, 3]
        assert all(item["provenance"] == "project_instructions" for item in items)
        assert all(item["truncated"] is False for item in items)
        assert items[0]["content"] == "Istruzioni native del dispositivo."
        assert "path" not in items[0]
        assert items[1]["path"] == "AGENTS.md"
        assert items[2]["path"] == "CLAUDE.md"
        assert items[1]["content"] == "Regole AGENTS del repository."
        assert items[2]["content"] == "Regole CLAUDE del repository."
        # Contenuto del repository delimitato come non fidato nell'assemblato.
        assembled = body["assembled"]
        assert "[project.instructions]" in assembled
        assert '<project_file source="AGENTS.md" trust="untrusted">' in assembled, (
            "AGENTS.md deve restare contenuto non fidato del repository"
        )
        assert '<project_file source="CLAUDE.md" trust="untrusted">' in assembled
        # Nessun path host del backend nella risposta.
        assert str(ws) not in json.dumps(body)

        # Progetto sconosciuto → 404 not_found (schema Problem).
        unknown = operator.get("/api/v1/projects/proj_inesistente/instructions", headers=read_only)
        _check(unknown, "GET", "/projects/{project_id}/instructions", 404)
        assert unknown.json()["code"] == "not_found"

        # Progetto eliminato (soft delete) → 404.
        with container.db.session() as session:
            project = session.get(Project, project_id)
            assert project is not None
            project.deleted_at = utc_now()
        deleted = operator.get(f"/api/v1/projects/{project_id}/instructions", headers=headers)
        assert deleted.status_code == 404
        assert deleted.json()["code"] == "not_found"

        # Nessuna istruzione (né native né file) → items vuoto, assembled omesso.
        empty_root = tmp_path / "empty_ws"
        empty_root.mkdir()
        empty_id = _create_project(operator, headers, name="Vuoto", root=empty_root)
        empty = _check(
            operator.get(f"/api/v1/projects/{empty_id}/instructions", headers=headers),
            "GET",
            "/projects/{project_id}/instructions",
            200,
        )
        assert empty is not None
        assert empty["items"] == []
        assert not empty.get("assembled")


def test_project_instructions_symlink_escape_and_cap(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        _ = (container, admin, ws)
        outside = tmp_path / "outside.md"
        outside.write_text("SEGRETO FUORI ROOT da non esporre\n", encoding="utf-8")
        escape_root = tmp_path / "escape_ws"
        escape_root.mkdir()
        (escape_root / "AGENTS.md").symlink_to(outside)
        (escape_root / "CLAUDE.md").write_text("Solo CLAUDE dentro la root.\n", encoding="utf-8")
        escape_id = _create_project(operator, headers, name="Escape", root=escape_root)
        body = _check(
            operator.get(f"/api/v1/projects/{escape_id}/instructions", headers=headers),
            "GET",
            "/projects/{project_id}/instructions",
            200,
        )
        assert body is not None
        assert [item["source"] for item in body["items"]] == ["claude_md"]
        assert "SEGRETO FUORI ROOT" not in json.dumps(body)

        # Cap a 16.000 caratteri per sorgente, con flag truncated.
        big_root = tmp_path / "big_ws"
        big_root.mkdir()
        (big_root / "AGENTS.md").write_text("a" * 20_000, encoding="utf-8")
        big_id = _create_project(operator, headers, name="Grande", root=big_root, instructions="n" * 20_000)
        capped = _check(
            operator.get(f"/api/v1/projects/{big_id}/instructions", headers=headers),
            "GET",
            "/projects/{project_id}/instructions",
            200,
        )
        assert capped is not None
        native = capped["items"][0]
        agents = capped["items"][1]
        assert native["source"] == "native" and native["truncated"] is True
        assert len(native["content"]) == 16_000
        assert agents["source"] == "agents_md" and agents["truncated"] is True
        assert len(agents["content"]) == 16_000


# =========================================================================
# GET/PATCH /settings (solo admin, admin recente, If-Match, audit)
# =========================================================================
def test_settings_audience_and_auth(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        _ = ws
        # Listener operatore: le route admin non esistono → 404 (ADR-0012).
        for response in (
            operator.get("/api/v1/settings", headers=headers),
            operator.patch(
                "/api/v1/settings",
                json={"general": {"theme": "dark"}},
                headers={**headers, "If-Match": '"1"'},
            ),
        ):
            assert response.status_code == 404
            assert response.json()["code"] == "not_found"

        # Senza auth → 401 (listener admin).
        unauthenticated = admin.get("/api/v1/settings")
        assert unauthenticated.status_code == 401
        assert unauthenticated.json()["code"] == "unauthenticated"

        # Token operatore (senza scope admin) → 403 forbidden.
        operator_tokens = create_direct_session(
            container,
            device_id="dev_operator_settings",
            scopes=["read", "write", "approve"],
            token="at_spec_operator_0123456789",
            refresh="rt_spec_operator_0123456789",
        )
        forbidden = admin.get("/api/v1/settings", headers=bearer(operator_tokens))
        _check(forbidden, "GET", "/settings", 403)
        assert forbidden.json()["code"] == "forbidden"

        # Sessione admin non recente → 403 forbidden (serve step-up).
        stale_admin = create_direct_session(
            container,
            device_id="dev_stale_admin_settings",
            scopes=["read", "write", "approve", "admin"],
            token="at_spec_stale_admin_0123456789",
            refresh="rt_spec_stale_admin_0123456789",
            authenticated_at=utc_now() - timedelta(hours=2),
        )
        stale = admin.get("/api/v1/settings", headers=bearer(stale_admin))
        _check(stale, "GET", "/settings", 403)
        assert stale.json()["code"] == "forbidden"
        assert "recente" in stale.json()["detail"]
        assert (
            admin.patch(
                "/api/v1/settings",
                json={"general": {"theme": "dark"}},
                headers={**bearer(stale_admin), "If-Match": '"1"'},
            ).status_code
            == 403
        )


def test_settings_get_patch_etag_merge_validation_audit(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        _ = ws
        # GET: default onesti, ETag forte in header e body.
        initial_response = admin.get("/api/v1/settings", headers=headers)
        initial = _check(initial_response, "GET", "/settings", 200, headers=("ETag",))
        assert initial is not None
        assert initial["etag"] == initial_response.headers["ETag"] == '"1"'
        assert initial["updated_at"].endswith("Z")
        general = initial["general"]
        assert general == {
            "language": "it",
            "theme": "system",
            "default_autonomy": "assisted",
            "autostart": False,
            "keep_server_running": False,
            "update_channel": "stable",
        }
        policy = initial["policy"]
        assert policy["default_approval_ttl_seconds"] == container.settings.approval_ttl_seconds
        assert policy["egress_allowlist"] == []
        assert policy["allow_remote_embeddings"] is False
        assert initial["notifications"] == {"desktop_enabled": False, "push_enabled": False}
        assert initial["telemetry"] == {"enabled": False}, "telemetria opt-in, false di default"
        assert "secret" not in json.dumps(initial).lower()

        # PATCH senza If-Match → 412 precondition_failed, nessuna modifica.
        missing = admin.patch("/api/v1/settings", json={"general": {"theme": "dark"}}, headers=headers)
        _check(missing, "PATCH", "/settings", 412)
        assert missing.json()["code"] == "precondition_failed"
        wrong = admin.patch(
            "/api/v1/settings",
            json={"general": {"theme": "dark"}},
            headers={**headers, "If-Match": '"99"'},
        )
        assert wrong.status_code == 412 and wrong.json()["code"] == "precondition_failed"
        unchanged = _check(admin.get("/api/v1/settings", headers=headers), "GET", "/settings", 200)
        assert unchanged is not None and unchanged["etag"] == '"1"'

        # Validazione 400 (schema Pydantic extra=forbid, null espliciti, vuoto).
        invalid_bodies: list[dict[str, Any]] = [
            {"general": {"theme": "neon"}},
            {"general": {"bogus": True}},
            {"bogus": {"x": 1}},
            {"general": {"theme": None}},
            {"general": {}},
            {},
            {"policy": {"egress_allowlist": ["http://example.com"]}},
            {"policy": {"egress_allowlist": ["*.example.com"]}},
            {"policy": {"default_approval_ttl_seconds": 0}},
            {"policy": {"default_approval_ttl_seconds": 999_999}},
            {"notifications": {"desktop_enabled": "yes"}},
            {"general": None},
        ]
        for body in invalid_bodies:
            invalid = admin.patch("/api/v1/settings", json=body, headers={**headers, "If-Match": '"1"'})
            _check(invalid, "PATCH", "/settings", 400)
            assert invalid.json()["code"] == "validation_error", body
        still = _check(admin.get("/api/v1/settings", headers=headers), "GET", "/settings", 200)
        assert still is not None and still["etag"] == '"1"', "richieste invalide non cambiano versione"

        # PATCH parziale: merge per sezione, campi non inviati preservati.
        first = admin.patch(
            "/api/v1/settings",
            json={"general": {"theme": "dark"}},
            headers={**headers, "If-Match": '"1"'},
        )
        first_body = _check(first, "PATCH", "/settings", 200, headers=("ETag",))
        assert first_body is not None
        assert first_body["etag"] == first.headers["ETag"] == '"2"'
        assert first_body["general"]["theme"] == "dark"
        assert first_body["general"]["language"] == "it"
        assert first_body["policy"] == initial["policy"]
        assert first_body["telemetry"] == {"enabled": False}

        # If-Match vecchio ora → 412.
        stale = admin.patch(
            "/api/v1/settings",
            json={"general": {"theme": "light"}},
            headers={**headers, "If-Match": '"1"'},
        )
        assert stale.status_code == 412 and stale.json()["code"] == "precondition_failed"

        # Policy sensibile + notifiche + telemetria opt-in + allowlist normalizzata.
        second = admin.patch(
            "/api/v1/settings",
            json={
                "general": {"language": "en"},
                "policy": {
                    "default_approval_ttl_seconds": 123,
                    "egress_allowlist": ["Example.COM", "api.example.org", "example.com"],
                    "allow_remote_embeddings": False,
                },
                "notifications": {"desktop_enabled": True},
                "telemetry": {"enabled": True},
            },
            headers={**headers, "If-Match": '"2"'},
        )
        second_body = _check(second, "PATCH", "/settings", 200, headers=("ETag",))
        assert second_body is not None
        assert second_body["etag"] == second.headers["ETag"] == '"3"'
        assert second_body["general"]["theme"] == "dark"
        assert second_body["general"]["language"] == "en"
        assert second_body["policy"] == {
            "default_approval_ttl_seconds": 123,
            "egress_allowlist": ["example.com", "api.example.org"],
            "allow_remote_embeddings": False,
        }
        assert second_body["notifications"] == {"desktop_enabled": True, "push_enabled": False}
        assert second_body["telemetry"] == {"enabled": True}

        # Stato persistito: GET vede le stesse impostazioni e lo stesso ETag.
        persisted = _check(
            admin.get("/api/v1/settings", headers=headers), "GET", "/settings", 200, headers=("ETag",)
        )
        assert persisted is not None
        assert persisted["etag"] == '"3"'
        assert persisted["general"]["theme"] == "dark"
        assert persisted["policy"]["egress_allowlist"] == ["example.com", "api.example.org"]
        assert persisted["telemetry"]["enabled"] is True

        # Valore che sembra un segreto: l'audit lo redige (nessun valore in chiaro).
        secret_like = "sk-abcdefgh1234"
        third = admin.patch(
            "/api/v1/settings",
            json={"general": {"language": secret_like}},
            headers={**headers, "If-Match": '"3"'},
        )
        third_body = _check(third, "PATCH", "/settings", 200, headers=("ETag",))
        assert third_body is not None and third_body["etag"] == '"4"'

        me = operator.get("/api/v1/auth/me", headers=headers)
        assert me.status_code == 200, me.text
        actor_id = me.json()["device_id"]
        with container.db.session() as session:
            row = session.get(AppSetting, "settings")
            assert row is not None
            assert row.version == 4
            assert row.value["general"]["language"] == secret_like
            assert row.value["policy"]["egress_allowlist"] == ["example.com", "api.example.org"]
            events = list(
                session.scalars(
                    select(AuditEvent).where(AuditEvent.action == "settings.updated").order_by(AuditEvent.seq)
                )
            )
        assert len(events) == 3, "un evento settings.updated per PATCH riuscito"
        assert all(event.actor_id == actor_id for event in events)
        assert all(event.target_type == "settings" and event.target_id == "settings" for event in events)
        first_event, second_event, third_event = events
        assert first_event.details["sections"] == {"general": ["theme"]}
        assert first_event.details["values"] == {"general": {"theme": "dark"}}
        assert set(second_event.details["sections"]) == {
            "general",
            "policy",
            "notifications",
            "telemetry",
        }
        assert second_event.details["values"]["policy"]["egress_allowlist"] == [
            "example.com",
            "api.example.org",
        ]
        # Redazione: il valore simile a una chiave non compare in chiaro nell'audit.
        serialized = json.dumps(third_event.details)
        assert secret_like not in serialized
        assert third_event.details["values"]["general"]["language"] == "[REDACTED]"

        # La telemetria è opt-in: si può riportare a false.
        off = admin.patch(
            "/api/v1/settings",
            json={"telemetry": {"enabled": False}},
            headers={**headers, "If-Match": '"4"'},
        )
        off_body = _check(off, "PATCH", "/settings", 200, headers=("ETag",))
        assert off_body is not None
        assert off_body["telemetry"] == {"enabled": False}
        assert off_body["etag"] == '"5"'


def test_settings_persist_across_daemon_restart(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, headers, ws):
        _ = (container, operator, ws)
        patched = _check(
            admin.patch(
                "/api/v1/settings",
                json={"general": {"theme": "dark"}, "policy": {"egress_allowlist": ["example.com"]}},
                headers={**headers, "If-Match": '"1"'},
            ),
            "PATCH",
            "/settings",
            200,
            headers=("ETag",),
        )
        assert patched is not None and patched["etag"] == '"2"'

    # Nuovo container sullo stesso data dir (riavvio del daemon): i valori e
    # l'ETag restano, la sessione admin esistente è ancora valida.
    settings = make_settings(tmp_path, enable_fake_provider=True)
    restarted = build_container(settings, configure_logs=False)
    restarted.runtime.start_worker()
    try:
        admin2 = TestClient(create_admin_app(restarted), base_url=ADMIN_BASE_URL, client=LOOPBACK_PEER)
        with admin2:
            after = _check(
                admin2.get("/api/v1/settings", headers=headers),
                "GET",
                "/settings",
                200,
                headers=("ETag",),
            )
            assert after is not None
            assert after["etag"] == '"2"'
            assert after["general"]["theme"] == "dark"
            assert after["policy"]["egress_allowlist"] == ["example.com"]
            # Vecchio ETag → 412; ETag corrente → nuovo PATCH.
            old = admin2.patch(
                "/api/v1/settings",
                json={"general": {"theme": "light"}},
                headers={**headers, "If-Match": '"1"'},
            )
            assert old.status_code == 412
            updated = _check(
                admin2.patch(
                    "/api/v1/settings",
                    json={"general": {"theme": "light"}},
                    headers={**headers, "If-Match": '"2"'},
                ),
                "PATCH",
                "/settings",
                200,
                headers=("ETag",),
            )
            assert updated is not None and updated["etag"] == '"3"'
    finally:
        restarted.close()
