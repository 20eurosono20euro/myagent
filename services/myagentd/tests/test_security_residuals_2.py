"""Regressioni sui residui di sicurezza del batch 2 (F-05, F-10, F-15, F-16).

Nessun segreto reale, nessuna rete: DNS dei provider con `getaddrinfo`
monkeypatched, provider fake deterministico e trasporti in memoria.
"""

from __future__ import annotations

import socket
import time
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from myagentd.auth.tokens import hash_token
from myagentd.core.logging import utc_now
from myagentd.core.netguard import validate_provider_base_url
from myagentd.core.redaction import REDACTED
from myagentd.db.models import PairingRequest, Workspace

from conftest import idem_headers
from test_api_security import _clients
from test_auth import bearer, create_direct_session
from test_chat import _conv, _turn
from test_harness import _env, _wait
from test_plan_review import _provider
from test_streaming import _deltas, _events

SECRET = "batch2-segreto-0123456789abcdef"
SK_SECRET = "sk-batch2-0123456789abcdef"


# =====================================================================
# F-05: segreti spezzati su più delta SSE
# =====================================================================
def _stream_chat(
    tmp_path: Path,
    *,
    final_text: str,
    chunk_size: int,
    tag: str,
    register: str | None = None,
) -> tuple[list[str], str, dict[str, Any]]:
    """Esegue una chat in streaming e ritorna (delta, testo finale, run)."""

    with _env(tmp_path) as (container, admin, operator, headers, _ws):
        if register is not None:
            container.redactor.register(register)
        _provider(
            admin,
            headers,
            name=f"Fake {tag}",
            final_text=final_text,
            stream_chunk_size=chunk_size,
            secret="sk-fake-batch2-11111111",
        )
        conv = _conv(operator, headers, title=f"Stream {tag}")
        accepted = _turn(
            operator,
            headers,
            conv["id"],
            content="Ciao",
            mode="chat",
            idem=f"batch2-{tag}",
            client_message_id=f"22222222-2222-4222-8222-{abs(hash(tag)) % 10**12:012d}",
        )
        assert accepted.status_code == 202, accepted.text
        run_id = accepted.json()["run_id"]
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        events = _events(container, run_id)
        deltas = _deltas(events)
        messages = operator.get(f"/api/v1/conversations/{conv['id']}/messages", headers=headers).json()[
            "items"
        ]
        assistant = messages[1]
        return deltas, str(assistant["content"][0]["text"]), run


def test_streaming_registered_secret_split_across_deltas_is_not_emitted(tmp_path: Path) -> None:
    final_text = "abc" + SECRET + " fine"
    deltas, content, run = _stream_chat(
        tmp_path, final_text=final_text, chunk_size=8, tag="registered", register=SECRET
    )
    expected = "abc" + REDACTED + " fine"
    assert run["result"] == {"text": expected}
    assert content == expected
    # Nessun frammento del segreto registrato compare in un delta già emesso.
    assert "".join(deltas) == expected
    assert all(SECRET[:6] not in delta for delta in deltas)
    assert all(SK_SECRET not in delta for delta in deltas)
    assert REDACTED in "".join(deltas)


def test_streaming_sk_token_split_mid_token_is_not_emitted(tmp_path: Path) -> None:
    # Con chunk da 8 il primo delta finisce con " sk": la chunk successiva
    # completa "-<token>". Il buffer trattiene la coda e non emette frammenti.
    final_text = "abcde " + SK_SECRET + " fine"
    deltas, content, run = _stream_chat(
        tmp_path, final_text=final_text, chunk_size=8, tag="sk-token", register=SK_SECRET
    )
    expected = "abcde " + REDACTED + " fine"
    assert run["result"] == {"text": expected}
    assert content == expected
    assert "".join(deltas) == expected
    assert all("sk-" not in delta and "0123456789" not in delta for delta in deltas)


def test_streaming_password_and_bearer_split_are_not_emitted(tmp_path: Path) -> None:
    password_text = "password=supersegreto123 fine"
    deltas, content, _run = _stream_chat(
        tmp_path / "password", final_text=password_text, chunk_size=8, tag="password"
    )
    assert content == "password=" + REDACTED + " fine"
    assert "".join(deltas) == content
    assert all("supersegreto" not in delta for delta in deltas)

    bearer_text = "Bearer abcdefghijklmnop fine"
    deltas, content, _run = _stream_chat(
        tmp_path / "bearer", final_text=bearer_text, chunk_size=8, tag="bearer"
    )
    assert content == "Bearer " + REDACTED + " fine"
    assert "".join(deltas) == content
    assert all("abcdefghijklmnop" not in delta for delta in deltas)


# =====================================================================
# F-15: pairing (cancel autorevole, list per workspace, hint step-up)
# =====================================================================
def test_cancel_pairing_requires_admin_or_code_nonce(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, operator, _headers, _ws):
        admin_tokens = create_direct_session(
            container,
            device_id="dev_batch2_admin",
            scopes=["read", "write", "approve", "admin"],
            token="at_batch2_admin_0123456789abcdef",
            refresh="rt_batch2_admin_0123456789abcdef",
        )
        admin_headers = bearer(admin_tokens)
        other = create_direct_session(
            container,
            device_id="dev_batch2_other",
            scopes=["read", "write", "approve"],
            token="at_batch2_other_0123456789abcdef",
            refresh="rt_batch2_other_0123456789abcdef",
        )
        other_headers = bearer(other)
        started = admin.post(
            "/api/v1/auth/pairing/start",
            json={"ttl_seconds": 120},
            headers=idem_headers(admin_headers, "batch2-start"),
        )
        assert started.status_code == 201, started.text
        pairing = started.json()
        pid = pairing["pairing_id"]
        code = pairing["code"]
        nonce = "nonce-batch2-cancel-1234567890"

        # Un dispositivo operatore dello stesso workspace NON può annullare
        # senza code+nonce (prima qualsiasi sessione autenticata poteva).
        denied = operator.post(
            f"/api/v1/auth/pairings/{pid}/cancel",
            headers=other_headers,
        )
        assert denied.status_code == 403, denied.text
        assert denied.json()["code"] == "forbidden"
        still = admin.get("/api/v1/auth/pairings", headers=admin_headers).json()["items"]
        assert any(item["pairing_id"] == pid for item in still)

        # complete (pending_confirmation) poi cancel dal richiedente con code+nonce
        completed = operator.post(
            "/api/v1/auth/pairing/complete",
            json={
                "pairing_id": pid,
                "code": code,
                "device": {"name": "batch2", "platform": "android", "app_version": "1"},
                "client_nonce": nonce,
            },
            headers={"Idempotency-Key": "batch2-complete"},
        )
        assert completed.status_code == 200, completed.text
        wrong = operator.post(
            f"/api/v1/auth/pairings/{pid}/cancel",
            json={"code": code, "client_nonce": "nonce-sbagliato-1234567890"},
            headers=other_headers,
        )
        assert wrong.status_code == 403, wrong.text
        ok = operator.post(
            f"/api/v1/auth/pairings/{pid}/cancel",
            json={"code": code, "client_nonce": nonce},
            headers=other_headers,
        )
        assert ok.status_code == 204, ok.text

        # admin: annulla un pairing pending_confirmation senza code+nonce
        started2 = admin.post(
            "/api/v1/auth/pairing/start",
            json={"ttl_seconds": 120},
            headers=idem_headers(admin_headers, "batch2-start-2"),
        )
        assert started2.status_code == 201, started2.text
        pid2 = started2.json()["pairing_id"]
        admin_cancel = admin.post(
            f"/api/v1/auth/pairings/{pid2}/cancel",
            headers=admin_headers,
        )
        assert admin_cancel.status_code == 204, admin_cancel.text


def test_list_pairings_is_filtered_by_workspace(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, _operator, headers, _ws):
        started = admin.post(
            "/api/v1/auth/pairing/start",
            json={"ttl_seconds": 120},
            headers=idem_headers(headers, "batch2-list-start"),
        )
        assert started.status_code == 201, started.text
        pid = started.json()["pairing_id"]
        now = utc_now()
        with container.db.session() as session:
            session.add(Workspace(id="ws_batch2_altro", name="Altro workspace"))
            session.flush()
            session.add(
                PairingRequest(
                    id="pair_batch2_altrui",
                    workspace_id="ws_batch2_altro",
                    code_hash="x",
                    label="altrui",
                    status="pending",
                    require_confirmation=True,
                    created_at=now,
                    expires_at=now + timedelta(seconds=120),
                )
            )
        items = admin.get("/api/v1/auth/pairings", headers=headers).json()["items"]
        ids = {item["pairing_id"] for item in items}
        assert pid in ids
        assert "pair_batch2_altrui" not in ids


def test_assert_admin_freshness_hint_points_to_admin_token_and_step_up(tmp_path: Path) -> None:
    with _env(tmp_path) as (container, admin, _operator, _headers, _ws):
        stale = create_direct_session(
            container,
            device_id="dev_batch2_stale",
            scopes=["read", "write", "approve", "admin"],
            token="at_batch2_stale_0123456789abcdef",
            refresh="rt_batch2_stale_0123456789abcdef",
            authenticated_at=utc_now() - timedelta(seconds=container.settings.admin_recent_seconds + 120),
        )
        response = admin.get("/api/v1/devices", headers=bearer(stale))
        assert response.status_code == 403, response.text
        body = response.json()
        assert body["code"] == "forbidden"
        assert "myagentd admin-token" in body["action"]
        assert "/auth/step-up" in body["action"]
        assert "/auth/refresh" not in body["action"]


# =====================================================================
# F-10: unknown token/ID dietro peer condiviso
# =====================================================================
def _shard(value: str) -> int:
    return int(hash_token(value)[:8], 16) % 256


def test_unknown_refresh_tokens_do_not_share_the_peer_bucket(tmp_path: Path) -> None:
    token_a = "rt_batch2_uno"
    token_b = "rt_batch2_due"
    assert _shard(token_a) != _shard(token_b)
    with _clients(tmp_path, rate_limit_auth_per_minute=1) as (
        _container,
        _admin,
        operator,
        _headers,
        _tokens,
    ):
        # Il bootstrap ha esaurito il bucket del peer; i token sconosciuti non
        # lo usano più: ognuno ha il proprio shard e il primo tentativo passa (401).
        first_a = operator.post("/api/v1/auth/refresh", json={"refresh_token": token_a})
        assert first_a.status_code == 401, first_a.text
        second_a = operator.post("/api/v1/auth/refresh", json={"refresh_token": token_a})
        assert second_a.status_code == 429, second_a.text
        assert second_a.json()["code"] == "rate_limited"
        first_b = operator.post("/api/v1/auth/refresh", json={"refresh_token": token_b})
        assert first_b.status_code == 401, first_b.text


def test_unknown_pairing_ids_do_not_share_the_peer_bucket(tmp_path: Path) -> None:
    pid_a = "pair_batch2_uno"
    pid_b = "pair_batch2_due"
    assert _shard(pid_a) != _shard(pid_b)
    with _clients(tmp_path, rate_limit_auth_per_minute=1) as (
        _container,
        _admin,
        operator,
        _headers,
        _tokens,
    ):
        body = {
            "pairing_id": pid_a,
            "code": "ZZZZ-ZZZZ",
            "device": {"name": "x", "platform": "android", "app_version": "1"},
            "client_nonce": "nonce-batch2-1234567890",
        }
        first_a = operator.post(
            "/api/v1/auth/pairing/complete", json=body, headers={"Idempotency-Key": "batch2-pa-1"}
        )
        assert first_a.status_code == 410, first_a.text
        second_a = operator.post(
            "/api/v1/auth/pairing/complete", json=body, headers={"Idempotency-Key": "batch2-pa-2"}
        )
        assert second_a.status_code == 429, second_a.text
        assert second_a.json()["code"] == "rate_limited"
        first_b = operator.post(
            "/api/v1/auth/pairing/complete",
            json={**body, "pairing_id": pid_b},
            headers={"Idempotency-Key": "batch2-pb-1"},
        )
        assert first_b.status_code == 410, first_b.text


# =====================================================================
# F-16: provider base_url con risoluzione DNS
# =====================================================================
def _dns(hosts: dict[str, list[str]]) -> Any:
    def fake(host: str, port: Any, *args: Any, **kwargs: Any) -> list[Any]:
        addresses = hosts[host]
        return [
            (
                socket.AF_INET if ":" not in address else socket.AF_INET6,
                socket.SOCK_STREAM,
                6,
                "",
                (address, port),
            )
            for address in addresses
        ]

    return fake


def test_provider_base_url_dns_allows_public_and_rejects_private_loopback_metadata(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "myagentd.core.netguard.socket.getaddrinfo",
        _dns(
            {
                "public.example.test": ["93.184.216.34"],
                "private.example.test": ["10.0.0.7"],
                "loop.example.test": ["127.0.0.1"],
                "meta.example.test": ["169.254.169.254"],
                "mixed.example.test": ["93.184.216.34", "192.168.1.20"],
            }
        ),
    )

    # pubblico: ok (https)
    assert (
        validate_provider_base_url("openai_compatible", "https://public.example.test/v1", {})
        == "https://public.example.test/v1"
    )

    # privato/loopback: rifiutati per un provider non locale senza opt-in
    for host in ("private.example.test", "loop.example.test"):
        with pytest.raises(ValueError, match="privato/loopback"):
            validate_provider_base_url("openai_compatible", f"https://{host}/v1", {})
        # opt-in esplicito per endpoint privati
        assert validate_provider_base_url(
            "openai_compatible",
            f"https://{host}/v1",
            {"allow_private_endpoints": True},
        )
    # provider locale (ollama/lmstudio): loopback/privato è intenzionale
    assert (
        validate_provider_base_url("ollama", "http://loop.example.test:11434/v1", {})
        == "http://loop.example.test:11434/v1"
    )

    # link-local/metadata sempre rifiutati, anche per provider locale o con opt-in
    for kind, options in (
        ("openai_compatible", {}),
        ("openai_compatible", {"allow_private_endpoints": True}),
        ("ollama", {}),
    ):
        with pytest.raises(ValueError, match="non consentito"):
            validate_provider_base_url(
                "ollama" if kind == "ollama" else kind, "https://meta.example.test/v1", options
            )

    # misto pubblico+privato: rifiutato senza opt-in
    with pytest.raises(ValueError, match="privato/loopback"):
        validate_provider_base_url("openai_compatible", "https://mixed.example.test/v1", {})
    assert validate_provider_base_url(
        "openai_compatible", "https://mixed.example.test/v1", {"allow_private_endpoints": True}
    )

    # il loopback letterale resta ammesso (regola preesistente)
    assert validate_provider_base_url("openai_compatible", "http://127.0.0.1:8000/v1", {})


def test_provider_base_url_dns_timeout_and_unresolvable(monkeypatch: pytest.MonkeyPatch) -> None:
    def slow_getaddrinfo(host: str, port: Any, *args: Any, **kwargs: Any) -> list[Any]:
        time.sleep(0.5)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port or 443))]

    monkeypatch.setattr("myagentd.core.netguard.socket.getaddrinfo", slow_getaddrinfo)
    started = time.monotonic()
    with pytest.raises(ValueError, match="DNS"):
        validate_provider_base_url(
            "openai_compatible",
            "https://slow.example.test/v1",
            {},
            dns_timeout_seconds=0.05,
        )
    assert time.monotonic() - started < 0.4

    def nxdomain(host: str, port: Any, *args: Any, **kwargs: Any) -> list[Any]:
        raise socket.gaierror(-2, "Name or service not known")

    monkeypatch.setattr("myagentd.core.netguard.socket.getaddrinfo", nxdomain)
    # Residuo dichiarato: un nome non risolvibile al momento della validazione
    # è fail-open (la connessione fallirà finché non risolve).
    assert validate_provider_base_url("openai_compatible", "https://nx.example.test/v1", {})


def test_provider_create_rejects_base_url_resolving_to_private(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "myagentd.core.netguard.socket.getaddrinfo",
        _dns({"evil.example.test": ["127.0.0.1"], "ollama.example.test": ["127.0.0.1"]}),
    )
    with _env(tmp_path) as (_container, admin, _operator, headers, _ws):
        rejected = admin.post(
            "/api/v1/providers",
            json={
                "name": "Evil compat",
                "kind": "openai_compatible",
                "base_url": "https://evil.example.test/v1",
            },
            headers=headers,
        )
        assert rejected.status_code == 400, rejected.text
        assert rejected.json()["code"] == "validation_error"
        local = admin.post(
            "/api/v1/providers",
            json={
                "name": "Ollama locale",
                "kind": "ollama",
                "base_url": "http://ollama.example.test:11434/v1",
            },
            headers=headers,
        )
        assert local.status_code == 201, local.text
