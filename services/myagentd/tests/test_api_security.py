"""Hardening API: limiti del body, scope dei token operatore, rate limit dietro proxy, SSE.

Nessun segreto reale: token/dispositivi sono creati in tmp_path. I test usano
TestClient con peer loopback (come dietro Tailscale Serve/reverse proxy, dove
tutte le richieste arrivano da 127.0.0.1).
"""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from myagentd.api.app import create_admin_app, create_operator_app
from myagentd.api.limits import StreamConnectionLimiter
from myagentd.api.middleware import RequestContextMiddleware
from myagentd.core.container import AppContainer, build_container
from myagentd.core.settings import Settings
from starlette.types import Message, Scope

from conftest import ADMIN_BASE_URL, LOOPBACK_PEER, OPERATOR_BASE_URL, idem_headers, make_settings
from test_auth import bearer, create_direct_session, do_bootstrap


@contextmanager
def _clients(
    tmp_path: Path, **overrides: object
) -> Iterator[tuple[AppContainer, TestClient, TestClient, dict[str, str], dict[str, Any]]]:
    settings = make_settings(tmp_path, **overrides)
    container = build_container(settings, configure_logs=False)
    try:
        admin_app = create_admin_app(container)
        operator_app = create_operator_app(container)
        with (
            TestClient(admin_app, base_url=ADMIN_BASE_URL, client=LOOPBACK_PEER) as admin,
            TestClient(operator_app, base_url=OPERATOR_BASE_URL, client=LOOPBACK_PEER) as operator,
        ):
            tokens = do_bootstrap(admin, container)
            yield container, admin, operator, bearer(tokens), tokens
    finally:
        container.close()


def _assert_forbidden(response: Any, *, action: str) -> None:
    assert response.status_code == 403, f"{action}: {response.status_code} {response.text}"
    body = response.json()
    assert body["code"] == "forbidden"
    assert body["status"] == 403
    assert body["trace_id"] == response.headers["x-request-id"]
    assert response.headers["content-type"].startswith("application/problem+json")


# =====================================================================
# Scope read / write / approve
# =====================================================================
def test_read_only_token_can_read_but_not_write_or_approve(
    admin_client: TestClient, operator_client: TestClient, container: AppContainer
) -> None:
    do_bootstrap(admin_client, container)
    read_only = create_direct_session(
        container,
        device_id="dev_read_only",
        scopes=["read"],
        token="at_read_only_0123456789abcdef",
        refresh="rt_read_only_0123456789abcdef",
    )
    headers = bearer(read_only)

    # Letture consentite (gerarchia: read è lo scope minimo).
    for path in (
        "/api/v1/status",
        "/api/v1/models",
        "/api/v1/projects",
        "/api/v1/runs",
        "/api/v1/conversations",
        "/api/v1/approvals",
        "/api/v1/usage/events",
        "/api/v1/usage/summary",
    ):
        response = operator_client.get(path, headers=headers)
        assert response.status_code == 200, f"GET {path}: {response.status_code} {response.text}"

    # I ticket SSE sono una capacità di lettura.
    ticket = operator_client.post("/api/v1/events/ticket", headers=headers)
    assert ticket.status_code == 201, ticket.text

    # Mutazioni: richiedono `write` → 403.
    mutations = (
        ("POST", "/api/v1/projects", {"name": "X", "root_path": "/tmp/x"}),
        (
            "POST",
            "/api/v1/runs",
            {"kind": "agent", "project_id": "proj_x", "input": {"task": "ciao"}},
        ),
        ("POST", "/api/v1/conversations", {"title": "non consentita"}),
        ("POST", "/api/v1/runs/run_x/cancel", {"reason": "stop"}),
        ("POST", "/api/v1/runs/run_x/rewind", {"checkpoint_id": "ckpt_x", "confirm": True}),
        (
            "PATCH",
            "/api/v1/runs/run_x/plan",
            {"plan": {"tasks": [{"id": "t1", "title": "Titolo"}]}},
        ),
    )
    for method, path, payload in mutations:
        response = operator_client.request(method, path, json=payload, headers=headers)
        _assert_forbidden(response, action=f"{method} {path}")

    # Decisioni e approvazione del piano: richiedono `approve` → 403.
    approvals = (
        (
            "POST",
            "/api/v1/approvals/apr_x/decision",
            {"decision": "approve", "expected_hash": "0123456789abcdef"},
        ),
        ("POST", "/api/v1/runs/run_x/plan/approve", {"plan_version": 1}),
    )
    for method, path, payload in approvals:
        response = operator_client.request(method, path, json=payload, headers=headers)
        _assert_forbidden(response, action=f"{method} {path}")


def test_write_implies_read_but_not_approve_and_approve_implies_write(
    admin_client: TestClient, operator_client: TestClient, container: AppContainer
) -> None:
    admin_tokens = do_bootstrap(admin_client, container)
    write_only = create_direct_session(
        container,
        device_id="dev_write_only",
        scopes=["write"],
        token="at_write_only_0123456789abcdef",
        refresh="rt_write_only_0123456789abcdef",
    )
    write_headers = bearer(write_only)

    # `write` soddisfa anche `read` (gerarchia cumulativa).
    assert operator_client.get("/api/v1/status", headers=write_headers).status_code == 200
    created = operator_client.post(
        "/api/v1/conversations", json={"title": "scrittura consentita"}, headers=write_headers
    )
    assert created.status_code == 201, created.text
    conversation_id = created.json()["id"]
    patched = operator_client.patch(
        f"/api/v1/conversations/{conversation_id}",
        json={"title": "aggiornata"},
        headers=write_headers,
    )
    assert patched.status_code == 200, patched.text

    # Ma `write` non basta per approvare.
    decision = operator_client.post(
        "/api/v1/approvals/apr_x/decision",
        json={"decision": "approve", "expected_hash": "0123456789abcdef"},
        headers=write_headers,
    )
    _assert_forbidden(decision, action="decision con write")

    approve_only = create_direct_session(
        container,
        device_id="dev_approve_only",
        scopes=["approve"],
        token="at_approve_only_0123456789abcdef",
        refresh="rt_approve_only_0123456789abcdef",
    )
    approve_headers = bearer(approve_only)
    # `approve` soddisfa anche `write` e `read`: supera lo scope e arriva al
    # servizio (risorsa inesistente → 404, non 403).
    decision = operator_client.post(
        "/api/v1/approvals/apr_x/decision",
        json={"decision": "approve", "expected_hash": "0123456789abcdef"},
        headers=idem_headers(approve_headers),
    )
    assert decision.status_code == 404, decision.text
    plan_approve = operator_client.post(
        "/api/v1/runs/run_x/plan/approve", json={"plan_version": 1}, headers=approve_headers
    )
    assert plan_approve.status_code == 404, plan_approve.text
    approve_write = operator_client.post(
        "/api/v1/conversations", json={"title": "scrittura da approve"}, headers=approve_headers
    )
    assert approve_write.status_code == 201, approve_write.text

    # Senza scope niente letture né scritture.
    no_scopes = create_direct_session(
        container,
        device_id="dev_no_scopes",
        scopes=[],
        token="at_no_scopes_0123456789abcdef",
        refresh="rt_no_scopes_0123456789abcdef",
    )
    assert operator_client.get("/api/v1/status", headers=bearer(no_scopes)).status_code == 403
    assert (
        operator_client.post(
            "/api/v1/conversations", json={"title": "no"}, headers=bearer(no_scopes)
        ).status_code
        == 403
    )

    # Il dispositivo admin (bootstrap) ha tutti gli scope: può approvare e scrivere.
    assert set(admin_tokens["scopes"]) >= {"read", "write", "approve", "admin"}
    assert (
        operator_client.post(
            "/api/v1/approvals/apr_x/decision",
            json={"decision": "approve", "expected_hash": "0123456789abcdef"},
            headers=idem_headers(bearer(admin_tokens)),
        ).status_code
        == 404
    )


# =====================================================================
# Limite del corpo della richiesta (413 problem+json)
# =====================================================================
def test_max_body_bytes_env_and_default(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert make_settings(tmp_path).max_body_bytes == 1024 * 1024
    monkeypatch.setenv("MYAGENTD_MAX_BODY_BYTES", "4096")
    assert make_settings(tmp_path).max_body_bytes == 4096
    with pytest.raises(ValueError):
        Settings(max_body_bytes=10)


def test_body_limit_413_keeps_json_and_sse_working(tmp_path: Path) -> None:
    limit = 1024
    with _clients(tmp_path, max_body_bytes=limit, event_stream_max_seconds=0.2) as (
        _container,
        _admin,
        operator,
        headers,
        _tokens,
    ):
        ws = tmp_path / "ws"
        ws.mkdir()
        # JSON piccolo normale: nessuna regressione.
        project = operator.post(
            "/api/v1/projects",
            json={"name": "Demo", "root_path": str(ws)},
            headers=headers,
        )
        assert project.status_code == 201, project.text

        # Confine esatto: un body lungo esattamente `limit` (JSON valido + spazi
        # in coda) passa il middleware e viene parsato.
        payload = json.dumps({"title": "confine"}).encode("utf-8")
        at_limit = payload + b" " * (limit - len(payload))
        assert len(at_limit) == limit
        boundary = operator.post(
            "/api/v1/conversations",
            content=at_limit,
            headers={**headers, "Content-Type": "application/json"},
        )
        assert boundary.status_code == 201, boundary.text

        # Un byte oltre il limite (Content-Length dichiarato) → 413 problem+json
        # generico: nessun eco del body, niente stack trace o segreti.
        over = payload + b" " * (limit - len(payload) + 1)
        marker = "SEGRETO-NON-DEVE-TORNARE"
        over_body = json.dumps({"title": "x", "padding": marker + "A" * limit}).encode("utf-8")
        response = operator.post(
            "/api/v1/conversations",
            content=over_body,
            headers={**headers, "Content-Type": "application/json"},
        )
        assert response.status_code == 413, response.text
        body = response.json()
        assert body["code"] == "payload_too_large"
        assert body["status"] == 413
        assert body["title"] == "Richiesta troppo grande"
        assert body["instance"] == "/api/v1/conversations"
        assert body["trace_id"] == response.headers["x-request-id"]
        assert response.headers["content-type"].startswith("application/problem+json")
        assert response.headers["x-content-type-options"] == "nosniff"
        assert marker not in response.text
        assert "Traceback" not in response.text
        assert len(over) > limit
        # Anche un body non-JSON enorme viene fermato prima del parser.
        garbage = operator.post(
            "/api/v1/conversations",
            content=b"x" * (limit * 2),
            headers={**headers, "Content-Type": "application/json"},
        )
        assert garbage.status_code == 413
        assert garbage.json()["code"] == "payload_too_large"

        # Lo streaming SSE in risposta non è toccato dal limite sul body.
        events = operator.get("/api/v1/events", headers=headers)
        assert events.status_code == 200
        assert events.headers["content-type"].startswith("text/event-stream")


def _asgi_call(middleware: RequestContextMiddleware, chunks: list[bytes]) -> tuple[int, bytes, list[Message]]:
    sent: list[Message] = []
    iterator = iter(chunks)
    request_complete = False

    async def receive() -> Message:
        nonlocal request_complete
        if request_complete:
            return {"type": "http.disconnect"}
        try:
            chunk = next(iterator)
        except StopIteration:
            request_complete = True
            return {"type": "http.request", "body": b"", "more_body": False}
        return {"type": "http.request", "body": chunk, "more_body": True}

    async def send(message: Message) -> None:
        sent.append(message)

    scope: Scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/v1/conversations",
        "headers": [(b"host", b"127.0.0.1")],
        "state": {},
    }
    asyncio.run(middleware(scope, receive, send))
    start = next(message for message in sent if message["type"] == "http.response.start")
    body = b"".join(message.get("body", b"") for message in sent if message["type"] == "http.response.body")
    return int(start["status"]), body, sent


def test_body_limit_enforced_on_chunked_body_without_content_length() -> None:
    def make_middleware(app: Any, limit: int) -> RequestContextMiddleware:
        return RequestContextMiddleware(
            app,
            role="operator",
            trusted_hosts=["127.0.0.1"],
            cors_allow_origins=[],
            max_body_bytes=limit,
        )

    async def ok_app(scope: Scope, receive: Any, send: Any) -> None:
        while True:
            message = await receive()
            if message["type"] != "http.request" or not message.get("more_body"):
                break
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok", "more_body": False})

    async def failed_app(scope: Scope, receive: Any, send: Any) -> None:
        # Legge il body: il wrapper del middleware solleva oltre il limite.
        while True:
            message = await receive()
            if message["type"] != "http.request" or not message.get("more_body"):
                break
        raise AssertionError("l'app non deve completare oltre il limite")  # pragma: no cover

    # Body chunked (nessun Content-Length) esattamente al limite → passa.
    status, body, _ = _asgi_call(make_middleware(ok_app, 30), [b"a" * 10, b"b" * 10, b"c" * 10])
    assert status == 200 and body == b"ok"

    # Un chunk in più supera il limite → 413 problem+json.
    status, body, sent = _asgi_call(make_middleware(failed_app, 30), [b"a" * 10, b"b" * 10, b"c" * 10, b"d"])
    assert status == 413
    problem = json.loads(body)
    assert problem["code"] == "payload_too_large"
    assert problem["status"] == 413
    assert problem["detail"]
    start = next(message for message in sent if message["type"] == "http.response.start")
    header_names = {name.decode().lower() for name, _value in start["headers"]}
    assert "x-request-id" in header_names
    assert "x-content-type-options" in header_names


# =====================================================================
# Rate limit dietro reverse proxy (peer condiviso 127.0.0.1)
# =====================================================================
def test_refresh_rate_limit_is_per_device_behind_shared_proxy(tmp_path: Path) -> None:
    with _clients(tmp_path, rate_limit_auth_per_minute=1) as (
        container,
        _admin,
        operator,
        _headers,
        _tokens,
    ):
        # Il bootstrap ha esaurito il bucket del peer 127.0.0.1 (condiviso da
        # tutti i client dietro Tailscale Serve/reverse proxy).
        device_a = create_direct_session(
            container,
            device_id="dev_refresh_a",
            scopes=["read", "write", "approve"],
            token="at_refresh_a_0123456789abcdef",
            refresh="rt_refresh_a_0123456789abcdef",
        )
        device_b = create_direct_session(
            container,
            device_id="dev_refresh_b",
            scopes=["read", "write", "approve"],
            token="at_refresh_b_0123456789abcdef",
            refresh="rt_refresh_b_0123456789abcdef",
        )
        # A ruota nonostante il bucket del peer sia pieno: il suo bucket è per device.
        first = operator.post("/api/v1/auth/refresh", json={"refresh_token": device_a["refresh_token"]})
        assert first.status_code == 200, first.text
        rotated_a = first.json()["refresh_token"]
        # Il secondo refresh di A (stesso device, token ruotato) esaurisce il limite.
        second = operator.post("/api/v1/auth/refresh", json={"refresh_token": rotated_a})
        assert second.status_code == 429, second.text
        assert second.json()["code"] == "rate_limited"
        assert second.headers["X-RateLimit-Limit"] == "1"
        assert "Retry-After" in second.headers
        # B, dietro lo stesso proxy, ha un bucket separato e può ruotare.
        other = operator.post("/api/v1/auth/refresh", json={"refresh_token": device_b["refresh_token"]})
        assert other.status_code == 200, other.text
        # Un token sconosciuto non ricade più sul bucket del peer (F-10): va in
        # uno shard derivato dall'hash del token, quindi il primo tentativo non
        # è bloccato dal bootstrap; lo stesso token resta limitato (429).
        unknown = operator.post("/api/v1/auth/refresh", json={"refresh_token": "rt_sconosciuto"})
        assert unknown.status_code == 401, unknown.text
        assert unknown.json()["code"] == "unauthenticated"
        again = operator.post("/api/v1/auth/refresh", json={"refresh_token": "rt_sconosciuto"})
        assert again.status_code == 429, again.text
        assert again.json()["code"] == "rate_limited"
        # Un altro token sconosciuto ha un proprio shard e non è bloccato dal primo.
        other_unknown = operator.post(
            "/api/v1/auth/refresh", json={"refresh_token": "rt_sconosciuto-diverso"}
        )
        assert other_unknown.status_code == 401, other_unknown.text


def test_pairing_rate_limit_is_per_pairing_behind_shared_proxy(tmp_path: Path) -> None:
    with _clients(tmp_path, rate_limit_auth_per_minute=1, rate_limit_pairing_attempts=5) as (
        _container,
        admin,
        operator,
        headers,
        _tokens,
    ):
        # Bucket del peer già esaurito dal bootstrap.
        sessions = []
        for index in range(2):
            started = admin.post(
                "/api/v1/auth/pairing/start",
                json={"ttl_seconds": 120},
                headers={**headers, "Idempotency-Key": f"start-proxy-{index}"},
            )
            assert started.status_code == 201, started.text
            sessions.append(started.json())
        pid_a = sessions[0]["pairing_id"]
        pid_b = sessions[1]["pairing_id"]
        body_a = {
            "pairing_id": pid_a,
            "code": "ZZZZ-ZZZZ",
            "device": {"name": "x", "platform": "android", "app_version": "1"},
            "client_nonce": "nonce-proxy-1234567890-a",
        }
        first_a = operator.post(
            "/api/v1/auth/pairing/complete", json=body_a, headers={"Idempotency-Key": "proxy-a1"}
        )
        assert first_a.status_code == 410, first_a.text
        # Secondo tentativo sulla stessa sessione: bucket auth del pairing esaurito.
        second_a = operator.post(
            "/api/v1/auth/pairing/complete", json=body_a, headers={"Idempotency-Key": "proxy-a2"}
        )
        assert second_a.status_code == 429, second_a.text
        assert second_a.json()["code"] == "rate_limited"
        # Un'altra sessione di pairing dietro lo stesso peer non è bloccata.
        body_b = {**body_a, "pairing_id": pid_b, "client_nonce": "nonce-proxy-1234567890-b"}
        first_b = operator.post(
            "/api/v1/auth/pairing/complete", json=body_b, headers={"Idempotency-Key": "proxy-b1"}
        )
        assert first_b.status_code == 410, first_b.text
        # Un pairing_id inesistente non ricade sul bucket del peer (F-10): va in
        # uno shard derivato dall'hash dell'ID. Il primo tentativo non è
        # bloccato dal bootstrap; lo stesso ID resta limitato (429) e un altro
        # ID sconosciuto non è bloccato dal primo.
        unknown = operator.post(
            "/api/v1/auth/pairing/complete",
            json={**body_a, "pairing_id": "pair_inesistente"},
            headers={"Idempotency-Key": "proxy-unknown"},
        )
        assert unknown.status_code == 410, unknown.text
        assert unknown.json()["code"] == "pairing_expired"
        again = operator.post(
            "/api/v1/auth/pairing/complete",
            json={**body_a, "pairing_id": "pair_inesistente"},
            headers={"Idempotency-Key": "proxy-unknown-2"},
        )
        assert again.status_code == 429, again.text
        assert again.json()["code"] == "rate_limited"
        other_unknown = operator.post(
            "/api/v1/auth/pairing/complete",
            json={**body_a, "pairing_id": "pair_inesistente-diverso"},
            headers={"Idempotency-Key": "proxy-unknown-3"},
        )
        assert other_unknown.status_code == 410, other_unknown.text


# =====================================================================
# SSE: limite connessioni, rilascio e rate limit dei ticket
# =====================================================================
def test_stream_connection_limiter_unit() -> None:
    limiter = StreamConnectionLimiter()
    assert limiter.try_acquire("device:a", limit=2)
    assert limiter.try_acquire("device:a", limit=2)
    assert not limiter.try_acquire("device:a", limit=2)
    assert limiter.active("device:a") == 2
    # Chiavi indipendenti.
    assert limiter.try_acquire("device:b", limit=2)
    assert limiter.active("device:b") == 1
    # Il rilascio riapre uno slot.
    limiter.release("device:a")
    assert limiter.active("device:a") == 1
    assert limiter.try_acquire("device:a", limit=2)
    limiter.release("device:a")
    limiter.release("device:a")
    assert limiter.active("device:a") == 0
    # Rilascio idempotente su chiave assente.
    limiter.release("device:inesistente")
    assert limiter.active("device:inesistente") == 0


def test_sse_connection_limit_per_device_and_release(tmp_path: Path) -> None:
    with _clients(
        tmp_path,
        event_max_connections_per_device=2,
        event_stream_max_seconds=1.0,
        event_poll_seconds=0.05,
        event_heartbeat_seconds=1.0,
    ) as (container, _admin, operator, headers, tokens):
        key = f"device:{tokens['device_id']}"
        limiter: StreamConnectionLimiter = operator.app.state.stream_limiter  # type: ignore[attr-defined]
        with operator.stream("GET", "/api/v1/events", headers=headers) as first:
            assert first.status_code == 200
            assert first.headers["content-type"].startswith("text/event-stream")
            with operator.stream("GET", "/api/v1/events", headers=headers) as second:
                assert second.status_code == 200
                assert limiter.active(key) == 2
                # Terza connessione dello stesso dispositivo → 429.
                third = operator.get("/api/v1/events", headers=headers)
                assert third.status_code == 429, third.text
                assert third.json()["code"] == "rate_limited"
                assert third.json()["status"] == 429
                assert "Retry-After" in third.headers
                # Un altro dispositivo non è bloccato dal limite del primo.
                other = create_direct_session(
                    container,
                    device_id="dev_sse_other",
                    scopes=["read"],
                    token="at_sse_other_0123456789abcdef",
                    refresh="rt_sse_other_0123456789abcdef",
                )
                with operator.stream("GET", "/api/v1/events", headers=bearer(other)) as other_stream:
                    assert other_stream.status_code == 200
        # Chiusi gli stream, gli slot vengono rilasciati (finally della risposta).
        deadline = time.monotonic() + 3.0
        while limiter.active(key) > 0 and time.monotonic() < deadline:
            time.sleep(0.02)
        assert limiter.active(key) == 0
        # Lo slot è riutilizzabile.
        final = operator.get("/api/v1/events", headers=headers)
        assert final.status_code == 200, final.text


def test_sse_ticket_rate_limit_per_device(tmp_path: Path) -> None:
    with _clients(
        tmp_path,
        rate_limit_event_ticket_per_minute=1,
        event_stream_max_seconds=0.2,
    ) as (container, _admin, operator, headers, _tokens):
        first = operator.post("/api/v1/events/ticket", headers=headers)
        assert first.status_code == 201, first.text
        second = operator.post("/api/v1/events/ticket", headers=headers)
        assert second.status_code == 429, second.text
        body = second.json()
        assert body["code"] == "rate_limited"
        assert body["status"] == 429
        assert second.headers["X-RateLimit-Limit"] == "1"
        assert "Retry-After" in second.headers
        # Un altro dispositivo ha il proprio bucket.
        other = create_direct_session(
            container,
            device_id="dev_ticket_other",
            scopes=["read"],
            token="at_ticket_other_0123456789abcdef",
            refresh="rt_ticket_other_0123456789abcdef",
        )
        third = operator.post("/api/v1/events/ticket", headers=bearer(other))
        assert third.status_code == 201, third.text
