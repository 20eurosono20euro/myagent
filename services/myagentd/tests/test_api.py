"""API: health, Problem Details, allowlist Host/Origin, header, due listener."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
from myagentd.api.app import create_operator_app
from myagentd.core.container import AppContainer, build_container
from myagentd.core.errors import AppError
from myagentd.core.redaction import REDACTED, Redactor

from conftest import OPERATOR_BASE_URL, make_settings

SECRET = "sk-api-segreto-abcdef1234567890"


# ------------------------------------------------------------------- health
def test_health_minimal_shape(operator_client: TestClient) -> None:
    response = operator_client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    body = response.json()
    assert set(body) == {"status", "version", "api_version", "uptime_s"}
    assert body["status"] == "ok"
    assert body["api_version"] == "v1"
    assert isinstance(body["uptime_s"], int)
    assert body["uptime_s"] >= 0
    # Nessun dettaglio interno
    text = response.text.lower()
    for forbidden in ("vault", "sqlite", "provider", "secret", "database"):
        assert forbidden not in text


def test_health_on_both_listeners(operator_client: TestClient, admin_client: TestClient) -> None:
    assert operator_client.get("/api/v1/health").status_code == 200
    assert admin_client.get("/api/v1/health").status_code == 200
    assert operator_client.app.state.role == "operator"  # type: ignore[attr-defined]
    assert admin_client.app.state.role == "admin"  # type: ignore[attr-defined]


def test_security_headers_present(operator_client: TestClient) -> None:
    response = operator_client.get("/api/v1/health")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["Referrer-Policy"] == "no-referrer"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert "Cache-Control" in response.headers
    assert "X-Request-Id" in response.headers


def test_request_id_echo_and_generation(operator_client: TestClient) -> None:
    custom = "req_client-12345"
    response = operator_client.get("/api/v1/health", headers={"X-Request-Id": custom})
    assert response.headers["X-Request-Id"] == custom

    generated = operator_client.get("/api/v1/health", headers={"X-Request-Id": "bad id!"})
    assert generated.headers["X-Request-Id"].startswith("tr_")
    assert generated.headers["X-Request-Id"] != "bad id!"


# ------------------------------------------------------------------- errori
def test_unknown_route_problem_details(operator_client: TestClient) -> None:
    response = operator_client.get("/api/v1/inesistente")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["code"] == "not_found"
    assert body["status"] == 404
    assert body["type"] == "https://myagent.dev/problems/not-found"
    assert body["instance"] == "/api/v1/inesistente"
    assert body["title"] == "Risorsa non trovata"
    assert body["detail"] == "Risorsa non trovata."
    assert body["trace_id"] == response.headers["X-Request-Id"]
    assert body.get("errors") == []


def test_method_not_allowed_problem(operator_client: TestClient) -> None:
    response = operator_client.post("/api/v1/health")
    assert response.status_code == 405
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["code"] == "method_not_allowed"
    assert body["status"] == 405
    assert body["type"] == "https://myagent.dev/problems/method-not-allowed"
    assert "GET" in response.headers.get("allow", "")


def test_validation_error_hides_input(operator_client: TestClient) -> None:
    app = operator_client.app
    assert isinstance(app, FastAPI)

    @app.get("/api/v1/_test/validate")
    def _validate(count: int = 0) -> dict[str, int]:
        return {"count": count}

    secret_like = "SUPERSECRET-INPUT-VALUE"
    response = operator_client.get(f"/api/v1/_test/validate?count={secret_like}")
    assert response.status_code == 400
    body = response.json()
    assert body["code"] == "validation_error"
    assert body["status"] == 400
    assert body["errors"]
    assert body["errors"][0]["field"] == "query.count"
    assert secret_like not in response.text

    ok = operator_client.get("/api/v1/_test/validate?count=5")
    assert ok.status_code == 200
    assert ok.json() == {"count": 5}


def test_app_error_problem_and_redaction(container: AppContainer) -> None:
    container.redactor.register(SECRET)
    app = create_operator_app(container)

    @app.get("/api/v1/_test/app-error")
    def _raise_error() -> dict[str, str]:
        raise AppError(
            "approval_expired",
            detail=f"Approvazione scaduta per chiave {SECRET}",
            action="Richiedi una nuova approvazione.",
            cause="ttl",
        )

    with TestClient(app, base_url=OPERATOR_BASE_URL) as client:
        response = client.get("/api/v1/_test/app-error")
    assert response.status_code == 409
    body = response.json()
    assert body["code"] == "approval_expired"
    assert body["type"] == "https://myagent.dev/problems/approval-expired"
    assert SECRET not in response.text
    assert REDACTED in body["detail"]
    assert body["action"] == "Richiedi una nuova approvazione."
    assert body["cause"] == "ttl"
    assert body["trace_id"] == response.headers["X-Request-Id"]
    assert body["instance"] == "/api/v1/_test/app-error"
    assert body["errors"] == []


def test_unexpected_error_returns_generic_problem(container: AppContainer) -> None:
    container.redactor.register(SECRET)
    app = create_operator_app(container)

    @app.get("/api/v1/_test/crash")
    def _crash() -> dict[str, str]:
        raise RuntimeError(f"boom con {SECRET} e dettagli interni")

    with TestClient(app, base_url=OPERATOR_BASE_URL, raise_server_exceptions=False) as client:
        response = client.get("/api/v1/_test/crash")
    assert response.status_code == 500
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["code"] == "internal_error"
    assert body["status"] == 500
    assert body["trace_id"] == response.headers["X-Request-Id"]
    assert "boom" not in response.text
    assert SECRET not in response.text
    assert "Traceback" not in response.text
    assert "RuntimeError" not in response.text


# ------------------------------------------------------------------- Host/Origin
def test_host_allowlist(operator_client: TestClient) -> None:
    assert operator_client.get("/api/v1/health", headers={"Host": "127.0.0.1:8765"}).status_code == 200
    assert operator_client.get("/api/v1/health", headers={"Host": "localhost:8765"}).status_code == 200
    assert operator_client.get("/api/v1/health", headers={"Host": "[::1]:8765"}).status_code == 200

    for bad_host in ("evil.example", "127.0.0.1.evil.example", "192.168.1.5:8765", ""):
        response = operator_client.get("/api/v1/health", headers={"Host": bad_host})
        assert response.status_code == 400, bad_host
        assert response.headers["content-type"].startswith("application/problem+json")
        body = response.json()
        assert body["code"] == "forbidden"
        assert body["status"] == 400
        assert body["trace_id"] == response.headers["X-Request-Id"]


def test_wildcard_trusted_host_for_tailnet(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, trusted_hosts=["127.0.0.1", "*.ts.net"])
    container = build_container(settings, configure_logs=False)
    try:
        app = create_operator_app(container)
        with TestClient(app, base_url="http://fedora.tailnet.ts.net") as client:
            ok = client.get("/api/v1/health")
            assert ok.status_code == 200
        with TestClient(app, base_url="http://evil.ts.net.attacker.example") as client:
            denied = client.get("/api/v1/health")
            assert denied.status_code == 400
    finally:
        container.close()


def test_origin_disallowed_is_rejected(operator_client: TestClient) -> None:
    response = operator_client.get("/api/v1/health", headers={"Origin": "https://evil.example"})
    assert response.status_code == 403
    assert response.json()["code"] == "forbidden"
    assert "access-control-allow-origin" not in {key.lower() for key in response.headers}
    assert "evil.example" not in response.headers.get("Access-Control-Allow-Origin", "")


def test_allowed_origin_cors_and_preflight(operator_client: TestClient) -> None:
    response = operator_client.get("/api/v1/health", headers={"Origin": "tauri://localhost"})
    assert response.status_code == 200
    assert response.headers["Access-Control-Allow-Origin"] == "tauri://localhost"
    assert "Origin" in response.headers.get("Vary", "")

    preflight = operator_client.options(
        "/api/v1/conversations",
        headers={
            "Origin": "http://127.0.0.1:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization, content-type",
        },
    )
    # 5173 non è nell'allowlist di default (solo origini Tauri)
    assert preflight.status_code == 403

    tauri_preflight = operator_client.options(
        "/api/v1/conversations",
        headers={
            "Origin": "http://tauri.localhost",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert tauri_preflight.status_code == 204
    assert tauri_preflight.headers["Access-Control-Allow-Origin"] == "http://tauri.localhost"
    assert "POST" in tauri_preflight.headers["Access-Control-Allow-Methods"]
    assert "Authorization" in tauri_preflight.headers["Access-Control-Allow-Headers"]


def test_dev_origin_can_be_allowed(tmp_path: Path) -> None:
    settings = make_settings(
        tmp_path,
        cors_allow_origins=["http://127.0.0.1:5173", "tauri://localhost"],
    )
    container = build_container(settings, configure_logs=False)
    try:
        app = create_operator_app(container)
        with TestClient(app, base_url=OPERATOR_BASE_URL) as client:
            preflight = client.options(
                "/api/v1/conversations",
                headers={
                    "Origin": "http://127.0.0.1:5173",
                    "Access-Control-Request-Method": "POST",
                },
            )
            assert preflight.status_code == 204
            assert preflight.headers["Access-Control-Allow-Origin"] == "http://127.0.0.1:5173"
    finally:
        container.close()


def test_host_and_origin_checks_on_admin_listener(admin_client: TestClient) -> None:
    assert admin_client.get("/api/v1/health").status_code == 200
    denied = admin_client.get("/api/v1/health", headers={"Host": "fedora.tailnet.ts.net"})
    assert denied.status_code == 400


# ------------------------------------------------------------------- route non esposte
def test_openapi_and_docs_behaviour(operator_client: TestClient) -> None:
    # Docs interattive disabilitate; lo schema OpenAPI richiede auth (contratto §2).
    for path in ("/openapi.json", "/docs", "/redoc"):
        response = operator_client.get(path)
        assert response.status_code == 404, path
        assert response.json()["code"] == "not_found"
    protected = operator_client.get("/api/v1/openapi.json")
    assert protected.status_code == 401
    assert protected.json()["code"] == "unauthenticated"


def test_admin_routes_are_not_on_operator_app(operator_client: TestClient) -> None:
    # B-13: le route admin esistono solo sull'admin listener; sull'operatore
    # rispondono 404 (non rivelano la loro esistenza), anche con token admin.
    for path in (
        "/api/v1/auth/bootstrap",
        "/api/v1/auth/pairing/start",
        "/api/v1/auth/pairings",
        "/api/v1/devices",
        "/api/v1/providers",
        "/api/v1/settings",
    ):
        response = operator_client.get(path)
        assert response.status_code == 404, path
        assert response.json()["code"] == "not_found"


def test_admin_routes_exist_on_admin_app(admin_client: TestClient) -> None:
    # Senza autenticazione: 401 (non 404) sulle route admin protette.
    for path in ("/api/v1/auth/pairing/start", "/api/v1/auth/pairings", "/api/v1/devices"):
        response = admin_client.get(path)
        assert response.status_code in (401, 405), path
    assert admin_client.post("/api/v1/auth/pairing/start", json={"ttl_seconds": 60}).status_code == 401


def test_problem_body_is_valid_json_utf8(operator_client: TestClient) -> None:
    response = operator_client.get("/api/v1/sconosciuto")
    parsed = json.loads(response.content.decode("utf-8"))
    assert parsed["code"] == "not_found"


def test_redactor_fixture_isolated() -> None:
    """Il Redactor di default non trattiene segreti tra un test e l'altro."""

    redactor = Redactor()
    redactor.register(SECRET)
    assert SECRET not in redactor.redact_text(SECRET)
