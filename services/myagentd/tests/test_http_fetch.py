"""Tool `http.fetch` (TOOL-05, R3): allowlist, SSRF, contenuto non fidato, audit."""

from __future__ import annotations

import socket
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from myagentd.api.app import create_admin_app, create_operator_app
from myagentd.core.container import AppContainer, build_container
from myagentd.core.netguard import host_in_allowlist, validate_fetch_url
from myagentd.db.models import Approval, AuditEvent, RunStep
from myagentd.policy.engine import Decision, PolicyEngine
from myagentd.tools.http_fetch import tool_http_fetch
from myagentd.tools.registry import RiskClass, ToolContext, ToolError
from sqlalchemy import select

from conftest import ADMIN_BASE_URL, LOOPBACK_PEER, OPERATOR_BASE_URL, idem_headers, make_settings
from test_auth import bearer, do_bootstrap
from test_harness import _make_fake_provider, _make_project, _start_run, _wait

POLL_TIMEOUT = 8.0


def _public_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    """Risolve i nomi di test a IP pubblici/privati senza rete reale."""

    table = {
        "docs.example.com": ["93.184.216.34"],
        "local.test": ["10.0.0.5"],
        "evil.example": ["127.0.0.1"],
        "mixed.example": ["93.184.216.34", "192.168.1.10"],
    }

    def fake_getaddrinfo(host: str, port: Any, *args: Any, **kwargs: Any) -> list[Any]:
        ips = table.get(host)
        if ips is None:
            raise socket.gaierror(socket.EAI_NONAME, "not found")
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port or 443)) for ip in ips]

    monkeypatch.setattr("myagentd.core.netguard.socket.getaddrinfo", fake_getaddrinfo)


# ===================================================================== policy
def test_policy_r3_matrix_with_allowlist() -> None:
    policy = PolicyEngine()
    url = "https://docs.example.com/page"

    def r3(autonomy: str, *, tool: str = "http.fetch", target: str = url, allowlist: Any = ()) -> Decision:
        return policy.decide(
            RiskClass.R3_NETWORK,
            autonomy,
            tool_name=tool,
            arguments={"url": target},
            network_allowlist=allowlist,
        )

    # Manuale: sempre ask, anche con allowlist
    assert r3("manual", allowlist={"example.com"}) is Decision.ASK
    # Assistita/Autonoma: allow solo con host in allowlist
    for mode in ("assisted", "autonomous"):
        assert r3(mode) is Decision.ASK
        assert r3(mode, allowlist={"example.com"}) is Decision.ALLOW
        # suffisso di dominio valido, ma non un hostname che contiene il dominio
        assert r3(mode, allowlist={"example.com"}) is Decision.ALLOW
        assert r3(mode, target="https://evil-example.com/x", allowlist={"example.com"}) is Decision.ASK
        # altro tool R3 → ask
        assert r3(mode, tool="web.search", allowlist={"example.com"}) is Decision.ASK
        # allowlist con wildcard ignorata
        assert r3(mode, allowlist={"*.example.com"}) is Decision.ASK
        # URL non valido → ask
        assert r3(mode, target="non-un-url", allowlist={"example.com"}) is Decision.ASK


def test_host_allowlist_matching_rules() -> None:
    assert host_in_allowlist("docs.example.com", {"example.com"})
    assert host_in_allowlist("example.com", {"example.com"})
    assert not host_in_allowlist("evil-example.com", {"example.com"})
    assert not host_in_allowlist("127.0.0.1", {"127.0.0.1"})
    assert not host_in_allowlist("docs.example.com", {"*.example.com", "http://example.com"})


# ===================================================================== netguard
def test_validate_fetch_url_blocks_ssrf(monkeypatch: pytest.MonkeyPatch) -> None:
    _public_dns(monkeypatch)
    # metadata/link-local sempre rifiutati
    for bad in (
        "http://169.254.169.254/latest/meta-data/",
        "http://metadata.google.internal/",
        "http://[fd00:ec2::254]/",
        "http://100.64.0.1/",
    ):
        with pytest.raises(ValueError):
            validate_fetch_url(bad)
    # http pubblico rifiutato (serve https)
    with pytest.raises(ValueError):
        validate_fetch_url("http://docs.example.com/page")
    # https pubblico consentito
    url, host = validate_fetch_url("https://docs.example.com/page?q=1")
    assert url == "https://docs.example.com/page?q=1" and host == "docs.example.com"
    # host che risolve a IP privato/loopback richiede allowlist
    with pytest.raises(ValueError):
        validate_fetch_url("https://local.test/")
    with pytest.raises(ValueError):
        validate_fetch_url("https://evil.example/")
    # un solo indirizzo privato tra i risolti basta a rifiutare
    with pytest.raises(ValueError):
        validate_fetch_url("https://mixed.example/")
    # allowlist esplicita ammette privati e http
    assert validate_fetch_url("http://local.test/x", allowlist={"local.test"})[1] == "local.test"
    assert validate_fetch_url("http://evil.example/", allowlist={"evil.example"})[1] == "evil.example"
    # IP letterale non consentito, anche pubblico
    with pytest.raises(ValueError):
        validate_fetch_url("https://93.184.216.34/")
    # utente/password vietati
    with pytest.raises(ValueError):
        validate_fetch_url("https://user:pass@docs.example.com/")


# ===================================================================== handler
def _transport() -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/redirect":
            return httpx.Response(302, headers={"location": "https://elsewhere.example/"})
        if request.url.path == "/big":
            return httpx.Response(200, text="abcdefghij", headers={"content-type": "text/plain"})
        if request.url.path == "/missing":
            return httpx.Response(404, text="nope", headers={"content-type": "text/plain"})
        return httpx.Response(
            200,
            text="ciao mondo",
            headers={"content-type": "text/plain; charset=utf-8"},
        )

    return httpx.MockTransport(handler)


def _ctx(tmp_path: Path, **overrides: Any) -> ToolContext:
    values: dict[str, Any] = {
        "root": tmp_path,
        "http_allowlist": frozenset({"localhost"}),
        "http_timeout_seconds": 5,
        "http_max_bytes": 1024,
        "http_transport": _transport(),
    }
    values.update(overrides)
    return ToolContext(**values)


def test_http_fetch_handler_get_truncate_head_and_redirect(tmp_path: Path) -> None:
    ctx = _ctx(tmp_path)
    result = tool_http_fetch({"url": "http://localhost/doc?token=abc"}, ctx)
    assert result.ok and result.output == "ciao mondo"
    assert result.metadata["http_host"] == "localhost"
    assert result.metadata["http_status"] == 200
    assert result.metadata["http_bytes"] == 10
    assert result.metadata["content_type"].startswith("text/plain")
    assert result.metadata["untrusted"] is True
    assert result.truncated is False

    small = tool_http_fetch({"url": "http://localhost/big", "max_bytes": 4}, ctx)
    assert small.ok and small.output == "abcd" and small.truncated is True
    assert small.metadata["http_bytes"] == 4

    head = tool_http_fetch({"url": "http://localhost/big", "method": "HEAD"}, ctx)
    assert head.ok and head.output == "" and head.metadata["http_bytes"] == 0

    redirect = tool_http_fetch({"url": "http://localhost/redirect"}, ctx)
    assert redirect.ok and redirect.metadata["http_status"] == 302
    assert redirect.metadata["redirect_not_followed"] is True
    assert "elsewhere" not in redirect.output

    missing = tool_http_fetch({"url": "http://localhost/missing"}, ctx)
    assert missing.ok and missing.metadata["http_status"] == 404 and missing.output == "nope"


def test_http_fetch_handler_rejects_ssrf_and_bad_args(tmp_path: Path) -> None:
    ctx = _ctx(tmp_path, http_allowlist=frozenset())
    with pytest.raises(ToolError):
        tool_http_fetch({"url": "http://localhost/doc"}, ctx)
    with pytest.raises(ToolError):
        tool_http_fetch({"url": "http://169.254.169.254/latest"}, ctx)
    with pytest.raises(ToolError):
        tool_http_fetch({"url": "http://localhost/doc", "method": "POST"}, _ctx(tmp_path))
    with pytest.raises(ToolError):
        tool_http_fetch({"url": "http://localhost/doc", "max_bytes": 0}, _ctx(tmp_path))
    with pytest.raises(ToolError):
        tool_http_fetch({"url": "not-a-url"}, _ctx(tmp_path))


def test_http_fetch_handler_reports_timeout_and_network_error(tmp_path: Path) -> None:
    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timeout", request=request)

    ctx = _ctx(tmp_path, http_transport=httpx.MockTransport(timeout_handler))
    result = tool_http_fetch({"url": "http://localhost/doc"}, ctx)
    assert result.ok is False and result.error and "timeout" in result.error
    assert result.metadata["http_status"] is None

    def error_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("boom", request=request)

    ctx = _ctx(tmp_path, http_transport=httpx.MockTransport(error_handler))
    result = tool_http_fetch({"url": "http://localhost/doc"}, ctx)
    assert result.ok is False and "errore di rete" in (result.error or "")


# ===================================================================== end-to-end
@contextmanager
def _env(
    tmp_path: Path, *, transport: Any = None, **overrides: Any
) -> Iterator[tuple[AppContainer, TestClient, TestClient, dict[str, str], Path]]:
    ws = tmp_path / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    (ws / "README.md").write_text("# Demo\n", encoding="utf-8")
    settings = make_settings(tmp_path, enable_fake_provider=True, **overrides)
    container = build_container(settings, configure_logs=False, http_transport=transport)
    container.runtime.start_worker()
    admin = TestClient(create_admin_app(container), base_url=ADMIN_BASE_URL, client=LOOPBACK_PEER)
    operator = TestClient(create_operator_app(container), base_url=OPERATOR_BASE_URL, client=LOOPBACK_PEER)
    with admin, operator:
        try:
            tokens = do_bootstrap(admin, container)
            yield container, admin, operator, bearer(tokens), ws
        finally:
            container.close()


def test_http_fetch_requires_approval_without_allowlist(tmp_path: Path) -> None:
    with _env(tmp_path, transport=_transport(), http_allowlist="") as (
        container,
        admin,
        operator,
        headers,
        ws,
    ):
        project = _make_project(operator, headers, ws)
        _make_fake_provider(
            admin,
            headers,
            tool_plan=[{"tool": "http.fetch", "arguments": {"url": "http://localhost/doc?token=segreto"}}],
            final_text="Fatto.",
            secret="sk-fake-http-1",
        )
        run_id = _start_run(operator, headers, project["id"], task="Scarica doc", autonomy="assisted")
        run = _wait(operator, headers, run_id, target="waiting_approval")
        assert run["status"] == "waiting_approval"
        with container.db.session() as session:
            approvals = list(session.scalars(select(Approval).where(Approval.run_id == run_id)))
            assert len(approvals) == 1
            assert approvals[0].tool_name == "http.fetch"
            assert "http://localhost/doc" in approvals[0].effect
            approval_id = approvals[0].id
            args_hash = approvals[0].args_hash
        response = operator.post(
            f"/api/v1/approvals/{approval_id}/decision",
            json={"decision": "approve", "expected_hash": args_hash},
            headers=idem_headers(headers),
        )
        assert response.status_code == 200, response.text
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        assert run["counters"]["tool_calls"] == 1
        with container.db.session() as session:
            tool_steps = list(
                session.scalars(
                    select(RunStep)
                    .where(RunStep.run_id == run_id, RunStep.kind == "tool")
                    .order_by(RunStep.index.asc())
                )
            )
            assert len(tool_steps) == 1
            output = tool_steps[0].output or {}
            assert output["ok"] is True
            assert output["http_host"] == "localhost"
            assert output["http_status"] == 200
            assert output["http_bytes"] == 10
            assert "ciao mondo" in output["output_preview"]
            audit = list(
                session.scalars(
                    select(AuditEvent).where(
                        AuditEvent.action == "tool.executed", AuditEvent.target_id == run_id
                    )
                )
            )
            assert len(audit) == 1
            details = audit[0].details or {}
            assert details["tool"] == "http.fetch"
            assert details["http_host"] == "localhost"
            assert details["http_status"] == 200
            assert "token=segreto" not in str(details)
            assert "ciao mondo" not in str(details)


def test_http_fetch_autonomous_with_allowlist_skips_approval(tmp_path: Path) -> None:
    with _env(tmp_path, transport=_transport(), http_allowlist="localhost") as (
        container,
        admin,
        operator,
        headers,
        ws,
    ):
        project = _make_project(operator, headers, ws)
        _make_fake_provider(
            admin,
            headers,
            tool_plan=[{"tool": "http.fetch", "arguments": {"url": "http://localhost/doc?token=abc"}}],
            final_text="Fatto.",
            secret="sk-fake-http-2",
        )
        run_id = _start_run(operator, headers, project["id"], task="Scarica doc", autonomy="autonomous")
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        assert run["counters"]["approvals_requested"] == 0
        with container.db.session() as session:
            assertions = list(session.scalars(select(Approval).where(Approval.run_id == run_id)))
            assert assertions == []
            events = list(
                session.scalars(
                    select(AuditEvent).where(
                        AuditEvent.action == "tool.executed", AuditEvent.target_id == run_id
                    )
                )
            )
            assert events and "token=abc" not in str(events[0].details)
            # l'anteprima evento non deve contenere la query
            from myagentd.db.models import EventRecord

            rows = list(session.scalars(select(EventRecord).where(EventRecord.run_id == run_id)))
            assert any(row.type == "tool_call.start" for row in rows)
            for row in rows:
                assert "token=abc" not in str(row.data)


def test_http_fetch_ssrf_is_rejected_in_run(tmp_path: Path) -> None:
    with _env(tmp_path, transport=_transport(), http_allowlist="localhost") as (
        container,
        admin,
        operator,
        headers,
        ws,
    ):
        project = _make_project(operator, headers, ws)
        _make_fake_provider(
            admin,
            headers,
            tool_plan=[{"tool": "http.fetch", "arguments": {"url": "http://169.254.169.254/latest"}}],
            final_text="Finito.",
            secret="sk-fake-http-3",
        )
        run_id = _start_run(operator, headers, project["id"], task="Prova SSRF", autonomy="autonomous")
        # L'host non è in allowlist e viene comunque approvato: il tool deve rifiutare.
        run = _wait(operator, headers, run_id, target="waiting_approval")
        assert run["status"] == "waiting_approval"
        with container.db.session() as session:
            approval = session.scalar(select(Approval).where(Approval.run_id == run_id))
            assert approval is not None
            approval_id, args_hash = approval.id, approval.args_hash
        operator.post(
            f"/api/v1/approvals/{approval_id}/decision",
            json={"decision": "approve", "expected_hash": args_hash},
            headers=idem_headers(headers),
        )
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        with container.db.session() as session:
            step = session.scalar(select(RunStep).where(RunStep.run_id == run_id, RunStep.kind == "tool"))
            assert step is not None
            output = step.output or {}
            assert output["ok"] is False
            assert output["http_status"] is None
