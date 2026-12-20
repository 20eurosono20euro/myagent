"""B-05: adapter provider, fake, CRUD provider/credenziali via vault, test/probe, catalogo modelli."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from myagentd.api.app import create_admin_app, create_operator_app
from myagentd.core.container import AppContainer, build_container
from myagentd.core.netguard import validate_provider_base_url
from myagentd.core.redaction import fingerprint_secret, mask_secret
from myagentd.db.models import AuditEvent, Credential, CredentialSecret, UsageEvent
from myagentd.providers.adapters import (
    AdapterCall,
    AnthropicMessagesAdapter,
    FakeAdapter,
    GeminiAdapter,
    OpenAIChatAdapter,
    OpenAIResponsesAdapter,
)
from myagentd.providers.types import (
    ChatMessage,
    CompletionRequest,
    ErrorClass,
    ProviderError,
    Usage,
)
from myagentd.secrets.repository import CredentialSecretRepository
from sqlalchemy import select

from conftest import ADMIN_BASE_URL, LOOPBACK_PEER, OPERATOR_BASE_URL, make_settings
from test_auth import bearer, do_bootstrap

SECRET = "sk-prova-abcdefghijklmnop-1234"


# --------------------------------------------------------------------- helper
@contextmanager
def _env(
    tmp_path: Path, *, transport: Any = None, **overrides: Any
) -> Iterator[tuple[AppContainer, TestClient, TestClient]]:
    settings = make_settings(tmp_path, enable_fake_provider=True, **overrides)
    container = build_container(settings, configure_logs=False, http_transport=transport)
    admin = TestClient(create_admin_app(container), base_url=ADMIN_BASE_URL, client=LOOPBACK_PEER)
    operator = TestClient(create_operator_app(container), base_url=OPERATOR_BASE_URL, client=LOOPBACK_PEER)
    container.runtime.start_worker()
    with admin, operator:
        try:
            yield container, admin, operator
        finally:
            container.close()


def _admin_headers(admin: TestClient, container: AppContainer) -> dict[str, str]:
    tokens = do_bootstrap(admin, container)
    return bearer(tokens)


def _create_provider(admin: TestClient, headers: dict[str, str], **body: Any) -> dict[str, Any]:
    payload = {"name": "Fake provider", "kind": "fake"}
    payload.update(body)
    response = admin.post("/api/v1/providers", json=payload, headers=headers)
    assert response.status_code == 201, response.text
    result: dict[str, Any] = response.json()
    return result


def _create_credential(
    admin: TestClient, headers: dict[str, str], provider_id: str, **body: Any
) -> dict[str, Any]:
    payload = {"label": "chiave 1", "secret": SECRET}
    payload.update(body)
    response = admin.post(f"/api/v1/providers/{provider_id}/credentials", json=payload, headers=headers)
    assert response.status_code == 201, response.text
    result: dict[str, Any] = response.json()
    return result


def _checkpoint(container: AppContainer) -> Path:
    con = sqlite3.connect(container.db.db_path)
    try:
        con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally:
        con.close()
    return container.db.db_path


# ===================================================================== netguard
def test_netguard_policy() -> None:
    # ok: default cloud https, loopback http, locale con default
    assert validate_provider_base_url("openai_chat", None, {}, default_base_url="https://api.openai.com/v1")
    assert validate_provider_base_url("openai_compatible", "https://api.example.test/v1", {})
    assert validate_provider_base_url("openai_compatible", "http://127.0.0.1:8000/v1", {})
    assert validate_provider_base_url("ollama", None, {}, default_base_url="http://127.0.0.1:11434/v1")
    assert validate_provider_base_url("fake", None, {}) is None

    bad_cases: list[tuple[str, str | None, dict[str, Any]]] = [
        ("openai_compatible", None, {}),  # base_url obbligatorio
        ("openai_chat", "ftp://api.example.test/v1", {}),
        ("openai_chat", "https://user:pass@api.example.test/v1", {}),
        ("openai_chat", "https://api.example.test/v1?x=1", {}),
        ("openai_chat", "https://api.example.test/v1#frag", {}),
        ("openai_chat", "http://api.example.test/v1", {}),  # http pubblico
        ("openai_chat", "http://169.254.169.254/latest", {}),  # metadata
        ("openai_chat", "http://metadata.google.internal/", {}),
        ("openai_compatible", "http://100.64.0.1/v1", {}),  # CGNAT
        (
            "openai_compatible",
            "http://192.168.1.10:8000/v1",
            {"allow_private_endpoints": True},
        ),  # http privato
        ("openai_compatible", "http://192.168.1.10:8000/v1", {}),  # privato senza opt-in
        ("openai_compatible", "http://ollama-box:8000/v1", {}),  # nome senza punto non loopback
        ("fake", "https://x.test", {}),
    ]
    for kind, url, options in bad_cases:
        default = None if (kind, url) == ("openai_compatible", None) else "https://api.openai.com/v1"
        with pytest.raises(ValueError):
            validate_provider_base_url(kind, url, options, default_base_url=default)
    # opt-in esplicito per endpoint privati
    assert validate_provider_base_url(
        "openai_compatible",
        "https://192.168.1.10:8443/v1",
        {"allow_private_endpoints": True},
    )
    assert validate_provider_base_url(
        "openai_compatible",
        "http://192.168.1.10:8000/v1",
        {"allow_private_endpoints": True, "allow_insecure_http": True},
    )
    with pytest.raises(ValueError):
        validate_provider_base_url("ollama", "http://192.168.1.10:11434/v1", {})
    assert validate_provider_base_url("ollama", "http://192.168.1.10:11434/v1", {"allow_insecure_http": True})


# ===================================================================== fake adapter
def _call(secret: str = "fake-key", options: dict[str, Any] | None = None) -> AdapterCall:
    return AdapterCall(secret=secret, base_url=None, auth_scheme="bearer", options=options or {}, timeout=2.0)


def test_fake_adapter_is_deterministic() -> None:
    adapter = FakeAdapter()
    models = adapter.list_models(_call())
    assert [model.model_id for model in models] == ["fake-chat", "fake-fast"]
    request = CompletionRequest(model="fake-chat", messages=(ChatMessage("user", "ciao"),), max_tokens=16)
    first = adapter.complete(_call(), request)
    second = adapter.complete(_call(), request)
    assert first.text == second.text == "fake:fake-chat:ciao"
    assert first.usage == second.usage
    assert first.usage.tokens_in >= 1 and first.usage.tokens_out >= 1
    assert first.finish_reason == "stop"
    assert first.cost_usd is not None and first.cost_usd > 0
    events = list(adapter.stream(_call(), request))
    text = "".join(str(event.data["delta"]) for event in events if event.type == "text_delta")
    assert text == first.text
    assert events[-1].type == "done"
    assert events[-1].data["usage"] == first.usage.to_dict()


def test_fake_adapter_error_simulation() -> None:
    adapter = FakeAdapter()
    request = CompletionRequest(model="fake-chat", messages=(ChatMessage("user", "x"),))
    with pytest.raises(ProviderError) as excinfo:
        adapter.complete(_call("fake__err:rate_limit:2"), request)
    assert excinfo.value.error_class is ErrorClass.RATE_LIMIT
    assert excinfo.value.retry_after_s == 2.0
    assert excinfo.value.retryable is True
    with pytest.raises(ProviderError) as excinfo:
        adapter.complete(_call("fake__err:invalid_request"), request)
    assert excinfo.value.error_class is ErrorClass.INVALID_REQUEST
    assert excinfo.value.retryable is False
    with pytest.raises(ProviderError) as excinfo:
        adapter.complete(_call(), CompletionRequest(model="ignoto", messages=(ChatMessage("user", "x"),)))
    assert excinfo.value.error_class is ErrorClass.INVALID_REQUEST


# ===================================================================== adapter reali (MockTransport)
def _openai_chat_request() -> CompletionRequest:
    return CompletionRequest(
        model="gpt-x",
        messages=(ChatMessage("system", "sis"), ChatMessage("user", "ciao")),
        max_tokens=32,
        temperature=0.1,
    )


def test_openai_chat_adapter_complete_and_models() -> None:
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["auth"] = request.headers.get("authorization")
        if request.method == "GET" and request.url.path == "/v1/models":
            return httpx.Response(200, json={"data": [{"id": "gpt-x"}, {"id": "gpt-y", "name": "GPT Y"}]})
        body = json.loads(request.content)
        seen["body"] = body
        return httpx.Response(
            200,
            json={
                "id": "chatcmpl-1",
                "model": "gpt-x-2026",
                "choices": [{"message": {"role": "assistant", "content": "Ciao!"}, "finish_reason": "stop"}],
                "usage": {
                    "prompt_tokens": 5,
                    "completion_tokens": 2,
                    "prompt_tokens_details": {"cached_tokens": 1},
                },
            },
        )

    adapter = OpenAIChatAdapter()
    transport = httpx.MockTransport(handler)
    call = AdapterCall(
        secret=SECRET,
        base_url="https://api.example.test/v1",
        auth_scheme="bearer",
        options={},
        timeout=5.0,
        transport=transport,
    )
    models = adapter.list_models(call)
    assert [model.model_id for model in models] == ["gpt-x", "gpt-y"]
    assert models[0].capabilities.chat is True and models[0].capabilities.streaming is True
    assert models[0].capabilities.tools is False  # fail-closed

    result = adapter.complete(call, _openai_chat_request())
    assert seen["path"] == "/v1/chat/completions"
    assert seen["auth"] == f"Bearer {SECRET}"
    assert seen["body"]["model"] == "gpt-x"
    assert seen["body"]["messages"][0] == {"role": "system", "content": "sis"}
    assert seen["body"]["max_tokens"] == 32
    assert seen["body"]["stream"] is False
    assert result.text == "Ciao!"
    assert result.model == "gpt-x-2026"
    assert result.usage == Usage(tokens_in=5, tokens_out=2, tokens_cache=1)
    assert result.finish_reason == "stop"
    assert result.raw_id == "chatcmpl-1"


def test_openai_chat_adapter_error_mapping() -> None:
    adapter = OpenAIChatAdapter()

    cases: list[tuple[httpx.Response, ErrorClass, bool]] = [
        (httpx.Response(401, json={"error": {"message": "invalid key"}}), ErrorClass.AUTH, False),
        (httpx.Response(403, json={"error": {"message": "insufficient budget"}}), ErrorClass.BUDGET, False),
        (httpx.Response(403, json={"error": {"message": "forbidden"}}), ErrorClass.AUTH, False),
        (httpx.Response(402, json={"error": {"message": "quota"}}), ErrorClass.QUOTA, False),
        (httpx.Response(400, json={"error": {"message": "bad model"}}), ErrorClass.INVALID_REQUEST, False),
        (httpx.Response(500, text="boom"), ErrorClass.SERVER, True),
        (httpx.Response(529, json={"error": {"message": "overloaded"}}), ErrorClass.SERVER, True),
        (httpx.Response(302, headers={"Location": "https://evil.test/"}), ErrorClass.UNKNOWN, False),
    ]
    for response, expected_class, expected_retryable in cases:
        transport = httpx.MockTransport(lambda request, r=response: r)
        call = AdapterCall(
            secret=SECRET,
            base_url="https://api.example.test/v1",
            auth_scheme="bearer",
            options={},
            timeout=5.0,
            transport=transport,
        )
        with pytest.raises(ProviderError) as excinfo:
            adapter.complete(call, _openai_chat_request())
        assert excinfo.value.error_class is expected_class, response.status_code
        assert excinfo.value.retryable is expected_retryable
        assert SECRET not in str(excinfo.value)

    # 429 con Retry-After
    transport = httpx.MockTransport(
        lambda request: httpx.Response(429, headers={"Retry-After": "7"}, json={"error": {"message": "slow"}})
    )
    call = AdapterCall(
        secret=SECRET,
        base_url="https://api.example.test/v1",
        auth_scheme="bearer",
        options={},
        timeout=5.0,
        transport=transport,
    )
    with pytest.raises(ProviderError) as excinfo:
        adapter.complete(call, _openai_chat_request())
    assert excinfo.value.error_class is ErrorClass.RATE_LIMIT
    assert excinfo.value.retry_after_s == 7.0
    assert excinfo.value.status_code == 429

    # Errori di rete/timeout
    def raising(error: Exception) -> httpx.MockTransport:
        def handler(request: httpx.Request) -> httpx.Response:
            raise error

        return httpx.MockTransport(handler)

    for error, expected in (
        (httpx.ConnectError("rifiutata"), ErrorClass.NETWORK),
        (httpx.ReadTimeout("lento"), ErrorClass.TIMEOUT),
    ):
        call = AdapterCall(
            secret=SECRET,
            base_url="https://api.example.test/v1",
            auth_scheme="bearer",
            options={},
            timeout=5.0,
            transport=raising(error),
        )
        with pytest.raises(ProviderError) as excinfo:
            adapter.complete(call, _openai_chat_request())
        assert excinfo.value.error_class is expected
        assert SECRET not in str(excinfo.value)


def test_openai_chat_adapter_stream() -> None:
    sse = (
        'data: {"id":"1","model":"gpt-x","choices":[{"delta":{"content":"Ciao"},"finish_reason":null}]}\n\n'
        'data: {"id":"1","model":"gpt-x","choices":[{"delta":{"content":" mondo"},"finish_reason":"stop"}]}\n\n'
        'data: {"id":"1","model":"gpt-x","choices":[],"usage":{"prompt_tokens":3,"completion_tokens":2}}\n\n'
        "data: [DONE]\n\n"
    )

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["stream"] is True
        return httpx.Response(200, content=sse.encode(), headers={"content-type": "text/event-stream"})

    adapter = OpenAIChatAdapter()
    call = AdapterCall(
        secret=SECRET,
        base_url="https://api.example.test/v1",
        auth_scheme="bearer",
        options={},
        timeout=5.0,
        transport=httpx.MockTransport(handler),
    )
    events = list(adapter.stream(call, _openai_chat_request()))
    assert [event.type for event in events] == ["text_delta", "text_delta", "done"]
    assert "".join(str(event.data["delta"]) for event in events[:-1]) == "Ciao mondo"
    assert events[-1].data["usage"] == {"tokens_in": 3, "tokens_out": 2, "tokens_cache": 0}
    assert events[-1].data["finish_reason"] == "stop"


def test_anthropic_adapter_complete_and_models() -> None:
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["x_api_key"] = request.headers.get("x-api-key")
        seen["version"] = request.headers.get("anthropic-version")
        if request.method == "GET":
            return httpx.Response(200, json={"data": [{"id": "claude-x", "display_name": "Claude X"}]})
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "id": "msg_1",
                "model": "claude-x",
                "content": [{"type": "text", "text": "Salve "}, {"type": "text", "text": "a tutti"}],
                "stop_reason": "end_turn",
                "usage": {"input_tokens": 4, "output_tokens": 3, "cache_read_input_tokens": 1},
            },
        )

    adapter = AnthropicMessagesAdapter()
    call = AdapterCall(
        secret=SECRET,
        base_url="https://api.anthropic.test",
        auth_scheme="x-api-key",
        options={},
        timeout=5.0,
        transport=httpx.MockTransport(handler),
    )
    models = adapter.list_models(call)
    assert [model.model_id for model in models] == ["claude-x"]
    assert models[0].capabilities.streaming is False
    result = adapter.complete(call, _openai_chat_request())
    assert seen["path"] == "/v1/messages"
    assert seen["x_api_key"] == SECRET
    assert seen["version"] == "2023-06-01"
    assert seen["body"]["system"] == "sis"
    assert seen["body"]["messages"] == [{"role": "user", "content": "ciao"}]
    assert result.text == "Salve a tutti"
    assert result.usage == Usage(tokens_in=4, tokens_out=3, tokens_cache=1)


def test_gemini_adapter_complete_and_models() -> None:
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["key"] = request.headers.get("x-goog-api-key")
        if request.method == "GET":
            return httpx.Response(
                200,
                json={
                    "models": [
                        {
                            "name": "models/gemini-x",
                            "displayName": "Gemini X",
                            "inputTokenLimit": 1000,
                            "outputTokenLimit": 100,
                            "supportedGenerationMethods": ["generateContent"],
                        },
                        {
                            "name": "models/embed-1",
                            "displayName": "Embed",
                            "supportedGenerationMethods": ["embedContent"],
                        },
                    ]
                },
            )
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "modelVersion": "gemini-x-001",
                "candidates": [
                    {
                        "content": {"parts": [{"text": "Risposta"}, {"text": " Gemini"}]},
                        "finishReason": "STOP",
                    }
                ],
                "usageMetadata": {
                    "promptTokenCount": 6,
                    "candidatesTokenCount": 2,
                    "cachedContentTokenCount": 1,
                },
            },
        )

    adapter = GeminiAdapter()
    call = AdapterCall(
        secret=SECRET,
        base_url="https://generativelanguage.test",
        auth_scheme="x-goog-api-key",
        options={},
        timeout=5.0,
        transport=httpx.MockTransport(handler),
    )
    models = adapter.list_models(call)
    assert [model.model_id for model in models] == ["gemini-x"]
    assert models[0].capabilities.context_window == 1000
    assert models[0].capabilities.max_output == 100
    result = adapter.complete(call, _openai_chat_request())
    assert seen["path"] == "/v1beta/models/gpt-x:generateContent"
    assert seen["key"] == SECRET
    assert seen["body"]["contents"] == [{"role": "user", "parts": [{"text": "ciao"}]}]
    assert seen["body"]["systemInstruction"] == {"parts": [{"text": "sis"}]}
    assert result.text == "Risposta Gemini"
    assert result.usage == Usage(tokens_in=6, tokens_out=2, tokens_cache=1)


def test_openai_responses_adapter_complete() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/responses"
        body = json.loads(request.content)
        assert body["model"] == "gpt-x"
        assert body["input"][0]["content"][0] == {"type": "input_text", "text": "sis"}
        return httpx.Response(
            200,
            json={
                "id": "resp_1",
                "model": "gpt-x",
                "status": "completed",
                "output_text": "Testo responses",
                "usage": {"input_tokens": 7, "output_tokens": 4},
            },
        )

    adapter = OpenAIResponsesAdapter()
    call = AdapterCall(
        secret=SECRET,
        base_url="https://api.example.test/v1",
        auth_scheme="bearer",
        options={},
        timeout=5.0,
        transport=httpx.MockTransport(handler),
    )
    result = adapter.complete(call, _openai_chat_request())
    assert result.text == "Testo responses"
    assert result.usage == Usage(tokens_in=7, tokens_out=4, tokens_cache=0)


# ===================================================================== API provider CRUD
def test_provider_crud_and_etag(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator):
        headers = _admin_headers(admin, container)
        created = admin.post(
            "/api/v1/providers",
            json={"name": "Fake", "kind": "fake", "strategy": "round_robin"},
            headers=headers,
        )
        assert created.status_code == 201, created.text
        assert created.headers["ETag"] == '"1"'
        provider = created.json()
        assert created.headers["Location"] == f"/api/v1/providers/{provider['id']}"
        assert provider["id"].startswith("prov_")
        assert provider["kind"] == "fake"
        assert provider["enabled"] is True
        assert provider["strategy"] == "round_robin"
        assert provider["adapter_version"]
        assert provider["health"]["status"] == "unknown"
        assert provider["credential_counts"] == {
            "total": 0,
            "healthy": 0,
            "cooldown": 0,
            "disabled": 0,
            "quarantined": 0,
        }
        assert provider["etag"] == '"1"'

        # Duplicato → 409; tipo sconosciuto → 400
        assert (
            admin.post(
                "/api/v1/providers", json={"name": "Fake", "kind": "fake"}, headers=headers
            ).status_code
            == 409
        )
        bad_kind = admin.post("/api/v1/providers", json={"name": "X", "kind": "sconosciuto"}, headers=headers)
        assert bad_kind.status_code == 400
        assert bad_kind.json()["code"] == "validation_error"

        # Validazione base_url / SSRF via API
        for body in (
            {"name": "Compat", "kind": "openai_compatible"},
            {"name": "Compat2", "kind": "openai_compatible", "base_url": "http://api.example.test/v1"},
            {"name": "Compat3", "kind": "openai_compatible", "base_url": "http://169.254.169.254/latest"},
        ):
            response = admin.post("/api/v1/providers", json=body, headers=headers)
            assert response.status_code == 400, body
            assert response.json()["code"] == "validation_error"

        # Elenco paginato
        for name in ("P2", "P3"):
            admin.post(
                "/api/v1/providers",
                json={"name": name, "kind": "openai_compatible", "base_url": "https://api.example.test/v1"},
                headers=headers,
            )
        page = admin.get("/api/v1/providers", headers=headers).json()
        assert [item["name"] for item in page["items"]] == ["P3", "P2", "Fake"]
        assert page["next_cursor"] is None
        first_page = admin.get("/api/v1/providers?limit=2", headers=headers).json()
        assert len(first_page["items"]) == 2 and first_page["next_cursor"]
        second_page = admin.get(
            f"/api/v1/providers?limit=2&after={first_page['next_cursor']}", headers=headers
        ).json()
        assert [item["name"] for item in second_page["items"]] == ["Fake"]
        assert second_page["next_cursor"] is None

        # PATCH con If-Match
        pid = provider["id"]
        no_match = admin.patch(f"/api/v1/providers/{pid}", json={"strategy": "priority"}, headers=headers)
        assert no_match.status_code == 412
        assert no_match.json()["code"] == "precondition_failed"
        stale = admin.patch(
            f"/api/v1/providers/{pid}",
            json={"strategy": "priority"},
            headers={**headers, "If-Match": '"99"'},
        )
        assert stale.status_code == 412
        updated = admin.patch(
            f"/api/v1/providers/{pid}",
            json={"strategy": "priority", "default_model": "fake-chat"},
            headers={**headers, "If-Match": '"1"'},
        )
        assert updated.status_code == 200, updated.text
        assert updated.headers["ETag"] == '"2"'
        body = updated.json()
        assert body["strategy"] == "priority"
        assert body["default_model"] == "fake-chat"
        assert body["etag"] == '"2"'
        assert (
            admin.patch(
                f"/api/v1/providers/{pid}",
                json={"kind": "openai_chat"},
                headers={**headers, "If-Match": '"2"'},
            ).status_code
            == 400
        )

        # Enable/disable
        disabled = admin.post(f"/api/v1/providers/{pid}/disable", headers=headers)
        assert disabled.status_code == 200
        assert disabled.json()["enabled"] is False
        assert disabled.json()["etag"] == '"3"'
        enabled = admin.post(f"/api/v1/providers/{pid}/enable", headers=headers)
        assert enabled.json()["enabled"] is True

        # DELETE con If-Match
        pid2 = page["items"][0]["id"]
        assert admin.delete(f"/api/v1/providers/{pid2}", headers=headers).status_code == 412
        assert (
            admin.delete(f"/api/v1/providers/{pid2}", headers={**headers, "If-Match": '"1"'}).status_code
            == 204
        )
        assert admin.get(f"/api/v1/providers/{pid2}", headers=headers).status_code == 404

        # Permessi/audience: token operatore → 403 sull'admin; listener operatore → 404
        pair_token = _pair_operator(admin, operator, headers)
        assert admin.get("/api/v1/providers", headers=bearer(pair_token)).status_code == 403
        assert operator.get("/api/v1/providers", headers=headers).status_code == 404
        assert (
            operator.post(
                "/api/v1/providers", json={"name": "Y", "kind": "fake"}, headers=headers
            ).status_code
            == 404
        )


def _pair_operator(admin: TestClient, operator: TestClient, admin_headers: dict[str, str]) -> dict[str, Any]:
    start = admin.post(
        "/api/v1/auth/pairing/start",
        json={"ttl_seconds": 120},
        headers={**admin_headers, "Idempotency-Key": "prov-pair-start"},
    ).json()
    nonce = "nonce-provider-test-123456"
    operator.post(
        "/api/v1/auth/pairing/complete",
        json={
            "pairing_id": start["pairing_id"],
            "code": start["code"],
            "device": {"name": "operatore-b05", "platform": "android", "app_version": "1.0"},
            "client_nonce": nonce,
        },
        headers={"Idempotency-Key": "prov-pair-complete"},
    )
    admin.post(f"/api/v1/auth/pairings/{start['pairing_id']}/confirm", headers=admin_headers)
    claim = operator.post(
        f"/api/v1/auth/pairings/{start['pairing_id']}/claim",
        json={"code": start["code"], "client_nonce": nonce},
        headers={"Idempotency-Key": "prov-pair-claim"},
    )
    assert claim.status_code == 200, claim.text
    return claim.json()


def test_credential_lifecycle_vault_and_no_raw_key(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, _operator):
        headers = _admin_headers(admin, container)
        provider = _create_provider(admin, headers)
        pid = provider["id"]

        created = admin.post(
            f"/api/v1/providers/{pid}/credentials",
            json={
                "label": "chiave ufficio",
                "secret": SECRET,
                "priority": 2,
                "weight": 3,
                "rpm_limit": 30,
                "tpm_limit": 20000,
                "budget": {"max_cost_usd": "5.50", "window": "month"},
                "models": ["fake-chat"],
            },
            headers=headers,
        )
        assert created.status_code == 201, created.text
        assert created.headers["ETag"] == '"1"'
        assert created.headers["Location"].endswith(f"/providers/{pid}/credentials/{created.json()['id']}")
        credential = created.json()
        cid = credential["id"]
        assert credential["label"] == "chiave ufficio"
        assert credential["masked"] == mask_secret(SECRET)
        assert credential["fingerprint"] == fingerprint_secret(SECRET)
        assert credential["priority"] == 2
        assert credential["weight"] == 3
        assert credential["enabled"] is True
        assert credential["state"] == "active"
        assert credential["limits"] == {
            "rpm_limit": 30,
            "tpm_limit": 20000,
            "budget": {"max_cost_usd": "5.5", "window": "month"},
        }
        assert credential["usage"] == {
            "requests": 0,
            "tokens_in": 0,
            "tokens_out": 0,
            "tokens_cache": 0,
            "cost_usd": "0",
        }
        assert SECRET not in created.text

        # Lista e dettaglio non contengono mai il segreto
        listing = admin.get(f"/api/v1/providers/{pid}/credentials", headers=headers)
        assert listing.status_code == 200
        assert SECRET not in listing.text
        assert listing.json()["items"][0]["masked"] == mask_secret(SECRET)
        detail = admin.get(f"/api/v1/providers/{pid}", headers=headers).json()
        assert detail["credential_counts"]["total"] == 1
        assert detail["credential_counts"]["healthy"] == 1

        # Chiave duplicata (stesso fingerprint) → 409
        duplicate = admin.post(
            f"/api/v1/providers/{pid}/credentials",
            json={"label": "dup", "secret": SECRET},
            headers=headers,
        )
        assert duplicate.status_code == 409
        assert duplicate.json()["code"] == "conflict"

        # Il segreto esiste solo cifrato: riga vault + nessun plaintext su disco
        with container.db.session() as session:
            secrets_rows = list(session.scalars(select(CredentialSecret)))
            assert len(secrets_rows) == 1
            assert SECRET.encode() not in bytes(secrets_rows[0].ciphertext)
            revealed = CredentialSecretRepository(session, container.vault).reveal(
                workspace_id="ws_local", provider_id=pid, credential_id=cid
            )
            assert revealed == SECRET
        raw = _checkpoint(container).read_bytes()
        assert SECRET.encode() not in raw

        # PATCH metadati con If-Match; rpm_limit null rimuove il limite
        assert (
            admin.patch(
                f"/api/v1/providers/{pid}/credentials/{cid}", json={"label": "x"}, headers=headers
            ).status_code
            == 412
        )
        patched = admin.patch(
            f"/api/v1/providers/{pid}/credentials/{cid}",
            json={
                "label": "chiave rinominata",
                "priority": 1,
                "rpm_limit": None,
                "egress": "http://proxy.local:8080",
            },
            headers={**headers, "If-Match": '"1"'},
        )
        assert patched.status_code == 200, patched.text
        body = patched.json()
        assert body["label"] == "chiave rinominata"
        assert body["priority"] == 1
        assert "rpm_limit" not in body["limits"]
        assert body["limits"]["tpm_limit"] == 20000
        assert body["egress"] == {"proxy": "http://proxy.local:8080"}
        assert body["etag"] == '"2"'
        assert (
            admin.patch(
                f"/api/v1/providers/{pid}/credentials/{cid}",
                json={"secret": "sk-altro-segreto-999999"},
                headers={**headers, "If-Match": '"2"'},
            ).status_code
            == 400
        )

        # Rotazione: nuova versione nel vault, masked/fingerprint aggiornati, vecchia versione ancora decifrabile
        new_secret = "sk-nuova-chiave-zzzz9999"
        rotated = admin.post(
            f"/api/v1/providers/{pid}/credentials/{cid}/rotate",
            json={"secret": new_secret},
            headers=headers,
        )
        assert rotated.status_code == 200, rotated.text
        rotated_body = rotated.json()
        assert rotated_body["masked"] == mask_secret(new_secret)
        assert rotated_body["fingerprint"] == fingerprint_secret(new_secret)
        assert rotated_body["etag"] == '"3"'
        assert new_secret not in rotated.text
        with container.db.session() as session:
            cred_row = session.get(Credential, cid)
            assert cred_row is not None and cred_row.secret_version == 2
            repo = CredentialSecretRepository(session, container.vault)
            assert repo.reveal(workspace_id="ws_local", provider_id=pid, credential_id=cid) == new_secret
            assert (
                repo.reveal(workspace_id="ws_local", provider_id=pid, credential_id=cid, version=1) == SECRET
            )

        # Disable/enable (kill switch)
        disabled = admin.post(f"/api/v1/providers/{pid}/credentials/{cid}/disable", headers=headers)
        assert disabled.status_code == 200
        assert disabled.json()["enabled"] is False
        assert disabled.json()["state"] == "disabled"
        counts = admin.get(f"/api/v1/providers/{pid}", headers=headers).json()["credential_counts"]
        assert counts["disabled"] == 1 and counts["healthy"] == 0
        enabled = admin.post(f"/api/v1/providers/{pid}/credentials/{cid}/enable", headers=headers)
        assert enabled.json()["enabled"] is True
        assert enabled.json()["state"] == "active"

        # DELETE con If-Match rimuove credenziale e ciphertext
        etag = enabled.json()["etag"]
        assert admin.delete(f"/api/v1/providers/{pid}/credentials/{cid}", headers=headers).status_code == 412
        assert (
            admin.delete(
                f"/api/v1/providers/{pid}/credentials/{cid}", headers={**headers, "If-Match": etag}
            ).status_code
            == 204
        )
        assert admin.get(f"/api/v1/providers/{pid}/credentials", headers=headers).json()["items"] == []
        with container.db.session() as session:
            assert list(session.scalars(select(CredentialSecret))) == []
            assert list(session.scalars(select(Credential))) == []
        with container.db.session() as session:
            actions = [event.action for event in session.scalars(select(AuditEvent).order_by(AuditEvent.seq))]
        for expected in (
            "provider.created",
            "provider.credential.created",
            "provider.credential.updated",
            "provider.credential.rotated",
            "provider.credential.disabled",
            "provider.credential.enabled",
            "provider.credential.deleted",
        ):
            assert expected in actions, expected


def test_credential_requires_vault(tmp_path: Path) -> None:
    with _env(tmp_path, vault_mode="disabled") as (container, admin, _operator):
        headers = _admin_headers(admin, container)
        provider = _create_provider(admin, headers)
        response = admin.post(
            f"/api/v1/providers/{provider['id']}/credentials",
            json={"label": "k", "secret": SECRET},
            headers=headers,
        )
        assert response.status_code == 503
        assert response.json()["code"] == "internal_error"
        assert "vault" in response.json()["detail"].lower()
        assert SECRET not in response.text
        with container.db.session() as session:
            assert list(session.scalars(select(Credential))) == []
            assert list(session.scalars(select(CredentialSecret))) == []


# ===================================================================== test/probe/catalogo (fake)
def test_provider_test_probe_and_models_with_fake(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator):
        headers = _admin_headers(admin, container)
        provider = _create_provider(admin, headers, name="Fake principale")
        pid = provider["id"]
        good = _create_credential(admin, headers, pid, label="buona", secret="sk-fake-buona-11111111")
        gid = good["id"]

        # Test provider: fake non usa la rete → nessun consenso richiesto
        tested = admin.post(f"/api/v1/providers/{pid}/test", headers=headers)
        assert tested.status_code == 200, tested.text
        result = tested.json()
        assert result["ok"] is True
        assert result["network_used"] is False
        assert [model["model_id"] for model in result["models"]] == ["fake-chat", "fake-fast"]
        assert result["models"][0]["capabilities"]["chat"] is True
        assert result["error_class"] is None
        detail = admin.get(f"/api/v1/providers/{pid}", headers=headers).json()
        assert detail["health"]["status"] == "healthy"
        assert detail["capabilities_cache"]["model_count"] == 2

        # Test filtrato su un modello
        filtered = admin.post(f"/api/v1/providers/{pid}/test", json={"model": "fake-fast"}, headers=headers)
        assert filtered.json()["ok"] is True
        assert [model["model_id"] for model in filtered.json()["models"]] == ["fake-fast"]
        missing = admin.post(f"/api/v1/providers/{pid}/test", json={"model": "ignoto"}, headers=headers)
        assert missing.json()["ok"] is False
        assert missing.json()["error_class"] == "invalid_request"

        # Probe: usa il modello di default o fake-chat; registra usage e costo stimato
        probed = admin.post(f"/api/v1/providers/{pid}/credentials/{gid}/probe", headers=headers)
        assert probed.status_code == 200, probed.text
        probe = probed.json()
        assert probe["ok"] is True
        assert probe["error_class"] is None
        assert probe["usage"]["tokens_in"] >= 1
        assert probe["usage"]["tokens_out"] >= 1
        assert probe["cost_estimate"] is not None and float(probe["cost_estimate"]) >= 0
        assert probe["latency_ms"] is not None and probe["latency_ms"] >= 0
        creds = admin.get(f"/api/v1/providers/{pid}/credentials", headers=headers).json()["items"]
        cred_view = next(item for item in creds if item["id"] == gid)
        assert cred_view["state"] == "active"
        assert cred_view["last_used_at"] is not None
        assert cred_view["usage"]["requests"] == 1
        assert cred_view["usage"]["tokens_in"] == probe["usage"]["tokens_in"]
        with container.db.session() as session:
            events = list(session.scalars(select(UsageEvent)))
            assert len(events) == 1
            assert events[0].credential_id == gid

        # Credenziale che simula 429 con Retry-After 5 → cooldown e health degraded
        bad = _create_credential(
            admin, headers, pid, label="limitata", secret="sk-fake__err:rate_limit:5", priority=99
        )
        assert bad["state"] == "active"
        # Il probe esplicito su questa credenziale
        failed = admin.post(f"/api/v1/providers/{pid}/credentials/{bad['id']}/probe", headers=headers)
        assert failed.status_code == 200
        fbody = failed.json()
        assert fbody["ok"] is False
        assert fbody["error_class"] == "rate_limit"
        creds = admin.get(f"/api/v1/providers/{pid}/credentials", headers=headers).json()["items"]
        bad_view = next(item for item in creds if item["id"] == bad["id"])
        assert bad_view["state"] == "cooldown"
        assert bad_view["last_error_class"] == "rate_limit"
        cooldown_until = datetime.fromisoformat(bad_view["cooldown_until"].replace("Z", "+00:00"))
        assert cooldown_until > datetime.now(UTC)
        assert cooldown_until <= datetime.now(UTC) + timedelta(seconds=10)
        assert admin.get(f"/api/v1/providers/{pid}", headers=headers).json()["health"]["status"] == "degraded"

        # Rotazione della chiave problematica la riporta attiva
        rotated = admin.post(
            f"/api/v1/providers/{pid}/credentials/{bad['id']}/rotate",
            json={"secret": "sk-fake-ripristinata-22222222"},
            headers=headers,
        )
        assert rotated.status_code == 200
        assert rotated.json()["state"] == "active"
        assert rotated.json()["cooldown_until"] is None

        # Catalogo modelli (operatore autenticato): refresh da tutti i provider abilitati
        refreshed = admin.post("/api/v1/models/refresh", headers=headers)
        assert refreshed.status_code == 200, refreshed.text
        rbody = refreshed.json()
        assert rbody["refreshed_at"].endswith("Z")
        assert rbody["providers"][0]["provider_id"] == pid
        assert rbody["providers"][0]["ok"] is True
        assert rbody["providers"][0]["models_seen"] == 2

        pair_token = _pair_operator(admin, operator, headers)
        op_headers = bearer(pair_token)
        models = operator.get("/api/v1/models", headers=op_headers)
        assert models.status_code == 200, models.text
        page = models.json()
        assert [item["model_id"] for item in page["items"]] == ["fake-fast", "fake-chat"] or sorted(
            item["model_id"] for item in page["items"]
        ) == ["fake-chat", "fake-fast"]
        chat_models = operator.get("/api/v1/models?capability=chat", headers=op_headers).json()
        assert len(chat_models["items"]) == 2
        vision_models = operator.get("/api/v1/models?capability=vision", headers=op_headers).json()
        assert vision_models["items"] == []
        searched = operator.get("/api/v1/models?q=fast", headers=op_headers).json()
        assert [item["model_id"] for item in searched["items"]] == ["fake-fast"]
        bad_cap = operator.get("/api/v1/models?capability=nope", headers=op_headers)
        assert bad_cap.status_code == 400
        # Refresh: admin only (token operatore → 403); sul listener operatore la rotta non esiste (404)
        assert operator.post("/api/v1/models/refresh", headers=op_headers).status_code == 404
        assert admin.post("/api/v1/models/refresh", headers=op_headers).status_code == 403
        assert admin.post("/api/v1/models/refresh", headers=headers).status_code == 200


# ===================================================================== adapter reali via API (consenso + MockTransport)
def test_real_adapter_via_api_requires_consent_and_maps_errors(tmp_path: Path) -> None:
    state = {"status": 200, "body": {"value": "ok"}}

    def handler(request: httpx.Request) -> httpx.Response:
        status = state["status"]
        if request.url.path == "/v1/models":
            if status != 200:
                return httpx.Response(status, json={"error": {"message": "errore upstream"}})
            return httpx.Response(200, json={"data": [{"id": "gpt-test"}, {"id": "gpt-test-2"}]})
        if status == 200:
            return httpx.Response(
                200,
                json={
                    "id": "chatcmpl-x",
                    "model": "gpt-test",
                    "choices": [{"message": {"role": "assistant", "content": "ok"}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 2, "completion_tokens": 1},
                },
            )
        if status == 429:
            return httpx.Response(
                429, headers={"Retry-After": "4"}, json={"error": {"message": "rate limited"}}
            )
        return httpx.Response(status, json={"error": {"message": "errore"}})

    transport = httpx.MockTransport(handler)
    with _env(tmp_path, transport=transport) as (container, admin, _operator):
        headers = _admin_headers(admin, container)
        provider = admin.post(
            "/api/v1/providers",
            json={
                "name": "Compat locale",
                "kind": "openai_compatible",
                "base_url": "http://127.0.0.1:9999/v1",
                "adapter_options": {
                    "allow_private_endpoints": True,
                    "allow_insecure_http": True,
                },
            },
            headers=headers,
        )
        assert provider.status_code == 201, provider.text
        pid = provider.json()["id"]
        credential = _create_credential(
            admin, headers, pid, label="chiave", secret="sk-locale-segreta-123456", priority=1
        )
        cid = credential["id"]

        # Senza consenso → 403 policy_denied (test e probe reali)
        no_consent = admin.post(f"/api/v1/providers/{pid}/test", headers=headers)
        assert no_consent.status_code == 403
        assert no_consent.json()["code"] == "policy_denied"
        no_consent_probe = admin.post(f"/api/v1/providers/{pid}/credentials/{cid}/probe", headers=headers)
        assert no_consent_probe.status_code == 403
        assert no_consent_probe.json()["code"] == "policy_denied"

        # Con consenso: test elenca i modelli e li salva nel catalogo
        tested = admin.post(f"/api/v1/providers/{pid}/test", json={"consent": True}, headers=headers)
        assert tested.status_code == 200, tested.text
        assert tested.json()["ok"] is True
        assert tested.json()["network_used"] is True
        assert [model["model_id"] for model in tested.json()["models"]] == ["gpt-test", "gpt-test-2"]
        # Fail-closed: capabilities non verificate restano false
        assert tested.json()["models"][0]["capabilities"]["tools"] is False
        assert tested.json()["models"][0]["capabilities"]["chat"] is True

        # Probe con successo (fake upstream): ok, usage; modello default richiesto
        need_model = admin.post(
            f"/api/v1/providers/{pid}/credentials/{cid}/probe",
            json={"consent": True},
            headers=headers,
        )
        assert need_model.status_code == 400
        ok_probe = admin.post(
            f"/api/v1/providers/{pid}/credentials/{cid}/probe",
            json={"consent": True, "model": "gpt-test"},
            headers=headers,
        )
        assert ok_probe.status_code == 200, ok_probe.text
        assert ok_probe.json()["ok"] is True
        assert ok_probe.json()["usage"]["tokens_in"] == 2

        # Upstream 429 → probe ok=false, classe rate_limit, cooldown
        state["status"] = 429
        failed = admin.post(
            f"/api/v1/providers/{pid}/credentials/{cid}/probe",
            json={"consent": True, "model": "gpt-test"},
            headers=headers,
        )
        assert failed.json()["ok"] is False
        assert failed.json()["error_class"] == "rate_limit"
        creds = admin.get(f"/api/v1/providers/{pid}/credentials", headers=headers).json()["items"]
        assert creds[0]["state"] == "cooldown"
        assert creds[0]["last_error_class"] == "rate_limit"
        # L'errore restituito non contiene il segreto
        assert "sk-locale-segreta-123456" not in failed.text
        # Test provider con upstream in errore → ok=false, health degraded, nessuna eccezione 500
        state["status"] = 500
        failed_test = admin.post(f"/api/v1/providers/{pid}/test", json={"consent": True}, headers=headers)
        assert failed_test.status_code == 200
        assert failed_test.json()["ok"] is False
        assert failed_test.json()["error_class"] == "server"
        assert admin.get(f"/api/v1/providers/{pid}", headers=headers).json()["health"]["status"] == "degraded"


def test_quota_group_alias_and_unknown(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, _operator):
        headers = _admin_headers(admin, container)
        # Alfabeto: i body accettano quota_group_id e l'alias quota_group
        bad = admin.post(
            "/api/v1/providers",
            json={"name": "Q", "kind": "fake", "quota_group_id": "qg_x", "quota_group": "qg_y"},
            headers=headers,
        )
        assert bad.status_code == 400
        unknown = admin.post(
            "/api/v1/providers",
            json={"name": "Q", "kind": "fake", "quota_group_id": "qg_ignoto"},
            headers=headers,
        )
        assert unknown.status_code == 400
        assert unknown.json()["code"] == "validation_error"
