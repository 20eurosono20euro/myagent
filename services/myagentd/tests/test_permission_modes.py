"""Modalità di permesso: matrice policy R0–R6, read-only sandbox, danger-full-access,
auto-review, precedenza/conflitti API, default, subagenti legacy.

Provider fake deterministico, zero rete. Le prove con bwrap reale vengono
saltate se bubblewrap non è utilizzabile nell'ambiente.
"""

from __future__ import annotations

import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from myagentd.api.app import create_admin_app, create_operator_app
from myagentd.core.container import AppContainer, build_container
from myagentd.db.models import Approval, AuditEvent, EventRecord, Run, RunStep
from myagentd.policy.engine import Decision, PolicyEngine
from myagentd.policy.modes import (
    DEFAULT_PERMISSION_MODE,
    SELECTABLE_PERMISSION_MODES,
    approval_policy_for,
    autonomy_for_mode,
    effective_permission_mode,
    normalize_permission_mode,
    permission_mode_spec,
)
from myagentd.sandbox import BubblewrapSandbox
from myagentd.tools.registry import RiskClass
from sqlalchemy import select

from conftest import ADMIN_BASE_URL, LOOPBACK_PEER, OPERATOR_BASE_URL, idem_headers, make_settings
from test_auth import bearer, do_bootstrap
from test_harness import _env, _make_project, _wait, _wait_approval
from test_plan_review import _provider

TIMING = {"event_poll_seconds": 0.03, "event_stream_max_seconds": 0.6, "event_heartbeat_seconds": 1.0}
HTTP_URL = "https://example.com/dati"


def _events(container: AppContainer, run_id: str) -> list[EventRecord]:
    with container.db.session() as session:
        return list(
            session.scalars(
                select(EventRecord).where(EventRecord.run_id == run_id).order_by(EventRecord.seq.asc())
            )
        )


def _of_type(events: list[EventRecord], event_type: str) -> list[dict[str, Any]]:
    return [event.data for event in events if event.type == event_type]


def _audits(container: AppContainer, action: str | None = None) -> list[AuditEvent]:
    with container.db.session() as session:
        stmt = select(AuditEvent).order_by(AuditEvent.seq.asc())
        rows = list(session.scalars(stmt))
    if action is not None:
        return [row for row in rows if row.action == action]
    return rows


def _steps(container: AppContainer, run_id: str) -> list[RunStep]:
    with container.db.session() as session:
        return list(
            session.scalars(select(RunStep).where(RunStep.run_id == run_id).order_by(RunStep.index.asc()))
        )


def _run_row(container: AppContainer, run_id: str) -> Run:
    with container.db.session() as session:
        row = session.get(Run, run_id)
        assert row is not None
        return row


def _approvals(container: AppContainer, run_id: str) -> list[Approval]:
    with container.db.session() as session:
        return list(session.scalars(select(Approval).where(Approval.run_id == run_id)))


def _create_run(
    operator: TestClient,
    headers: dict[str, str],
    project_id: str,
    *,
    task: str = "Esegui il compito.",
    permission_mode: str | None = None,
    autonomy: str | None = None,
    budget: dict[str, Any] | None = None,
    extra_input: dict[str, Any] | None = None,
) -> Any:
    payload: dict[str, Any] = {"kind": "agent", "project_id": project_id, "input": {"task": task}}
    if permission_mode is not None:
        payload["permission_mode"] = permission_mode
    if autonomy is not None:
        payload["autonomy"] = autonomy
    if budget is not None:
        payload["budget"] = budget
    if extra_input:
        payload["input"].update(extra_input)
    return operator.post("/api/v1/runs", json=payload, headers=idem_headers(headers))


def _start(
    operator: TestClient,
    headers: dict[str, str],
    project_id: str,
    *,
    task: str = "Esegui il compito.",
    permission_mode: str | None = None,
    autonomy: str | None = None,
    budget: dict[str, Any] | None = None,
    extra_input: dict[str, Any] | None = None,
) -> str:
    response = _create_run(
        operator,
        headers,
        project_id,
        task=task,
        permission_mode=permission_mode,
        autonomy=autonomy,
        budget=budget,
        extra_input=extra_input,
    )
    assert response.status_code == 202, response.text
    return str(response.json()["id"])


def _approve(operator: TestClient, headers: dict[str, str], approval: dict[str, Any]) -> None:
    response = operator.post(
        f"/api/v1/approvals/{approval['id']}/decision",
        json={"decision": "approve", "expected_hash": approval["hash"]},
        headers=idem_headers(headers),
    )
    assert response.status_code == 200, response.text


def _reject(operator: TestClient, headers: dict[str, str], approval: dict[str, Any]) -> None:
    response = operator.post(
        f"/api/v1/approvals/{approval['id']}/decision",
        json={"decision": "deny", "expected_hash": approval["hash"]},
        headers=idem_headers(headers),
    )
    assert response.status_code == 200, response.text


class RecordingSandbox:
    """Sandbox finta: registra (argv, root, read_only) e lascia eseguire argv (o un comando fisso)."""

    kind = "fake"

    def __init__(self, available: bool = True, *, fixed_argv: list[str] | None = None) -> None:
        self._available = available
        self.reason: str | None = None if available else "fake non disponibile"
        self.calls: list[tuple[list[str], Path, bool]] = []
        self.fixed_argv = fixed_argv

    @property
    def available(self) -> bool:
        return self._available

    def build_command(self, argv: list[str], root: Path, *, read_only: bool = False) -> list[str]:
        self.calls.append((list(argv), root, read_only))
        return list(self.fixed_argv if self.fixed_argv is not None else argv)


@contextmanager
def _env_sandbox(
    tmp_path: Path, *, sandbox: Any = None, **overrides: Any
) -> Iterator[tuple[AppContainer, TestClient, TestClient, dict[str, str], Path]]:
    ws = tmp_path / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    (ws / "README.md").write_text("# Demo\ncontenuto di prova\n", encoding="utf-8")
    settings = make_settings(tmp_path, enable_fake_provider=True, **overrides)
    container = build_container(settings, configure_logs=False, sandbox=sandbox)
    container.runtime.start_worker()
    admin = TestClient(create_admin_app(container), base_url=ADMIN_BASE_URL, client=LOOPBACK_PEER)
    operator = TestClient(create_operator_app(container), base_url=OPERATOR_BASE_URL, client=LOOPBACK_PEER)
    with admin, operator:
        try:
            tokens = do_bootstrap(admin, container)
            yield container, admin, operator, bearer(tokens), ws
        finally:
            container.close()


# ===================================================================== helpers/modes
def test_mode_helpers_normalize_alias_and_effective() -> None:
    assert DEFAULT_PERMISSION_MODE == "workspace-write"
    assert SELECTABLE_PERMISSION_MODES == (
        "read-only",
        "workspace-write",
        "danger-full-access",
        "auto-review",
    )
    assert normalize_permission_mode("auto") == "auto-review"
    assert normalize_permission_mode(" AUTO ") == "auto-review"
    assert normalize_permission_mode(None) == "workspace-write"
    assert normalize_permission_mode("read-only") == "read-only"
    for bad in ("custom", "boh", "", 123):
        with pytest.raises(ValueError):
            normalize_permission_mode(bad)
    assert autonomy_for_mode("read-only") == "assisted"
    assert autonomy_for_mode("workspace-write") == "assisted"
    assert autonomy_for_mode("danger-full-access") == "autonomous"
    assert autonomy_for_mode("auto-review") == "assisted"
    assert approval_policy_for("danger-full-access") == "never"
    for mode in ("read-only", "workspace-write", "auto-review", "custom"):
        assert approval_policy_for(mode) == "ask"
    assert permission_mode_spec("auto-review").review is True
    assert permission_mode_spec("read-only").sandbox == "read-only"
    assert permission_mode_spec("custom").selectable is False
    assert permission_mode_spec("auto").id == "auto-review"

    class _FakeRun:
        def __init__(self, permission_mode: str | None, autonomy: str) -> None:
            self.permission_mode = permission_mode
            self.autonomy = autonomy

    assert effective_permission_mode(_FakeRun("read-only", "assisted")) == "read-only"
    assert effective_permission_mode(_FakeRun(None, "assisted")) == "workspace-write"
    assert effective_permission_mode(_FakeRun(None, "manual")) == "custom"
    assert effective_permission_mode(_FakeRun(None, "autonomous")) == "custom"
    assert effective_permission_mode(_FakeRun("boh", "assisted")) == "custom"


# ===================================================================== matrice policy
def test_policy_matrix_r0_r6_by_mode() -> None:
    policy = PolicyEngine()
    argv = ["pytest", "-q"]
    network = {"example.com"}

    def decide(risk: RiskClass, mode: str | None, **kwargs: Any) -> Decision:
        return policy.decide(risk, "manual", permission_mode=mode, **kwargs)

    # read-only: R0 allow; R1 deny; R2 ask solo con sandbox; R3 ask; R4–R6 deny.
    assert decide(RiskClass.R0_READ, "read-only") is Decision.ALLOW
    assert decide(RiskClass.R1_LOCAL_WRITE, "read-only") is Decision.DENY
    assert (
        decide(
            RiskClass.R2_EXECUTE,
            "read-only",
            tool_name="shell.exec",
            arguments={"argv": argv},
            sandbox_available=True,
            allowlist={"pytest"},
        )
        is Decision.ASK
    )
    assert (
        decide(
            RiskClass.R2_EXECUTE,
            "read-only",
            tool_name="shell.exec",
            arguments={"argv": argv},
            sandbox_available=False,
            allowlist={"pytest"},
        )
        is Decision.DENY
    )
    assert (
        decide(
            RiskClass.R3_NETWORK,
            "read-only",
            tool_name="http.fetch",
            arguments={"url": HTTP_URL},
            network_allowlist=network,
        )
        is Decision.ASK
    )
    for risk in (RiskClass.R4_SENSITIVE, RiskClass.R5_DESTRUCTIVE, RiskClass.R6_SYSTEM):
        assert decide(risk, "read-only") is Decision.DENY

    # workspace-write = matrice assisted: R0/R1 allow, R2 ask, R3 allowlist, R4–R6 ask.
    assert decide(RiskClass.R0_READ, "workspace-write") is Decision.ALLOW
    assert decide(RiskClass.R1_LOCAL_WRITE, "workspace-write") is Decision.ALLOW
    for sandbox_available in (False, True):
        assert (
            decide(
                RiskClass.R2_EXECUTE,
                "workspace-write",
                tool_name="shell.exec",
                arguments={"argv": argv},
                sandbox_available=sandbox_available,
                allowlist={"pytest"},
            )
            is Decision.ASK
        )
    assert (
        decide(
            RiskClass.R3_NETWORK,
            "workspace-write",
            tool_name="http.fetch",
            arguments={"url": HTTP_URL},
            network_allowlist=network,
        )
        is Decision.ALLOW
    )
    assert (
        decide(
            RiskClass.R3_NETWORK,
            "workspace-write",
            tool_name="http.fetch",
            arguments={"url": HTTP_URL},
            network_allowlist=(),
        )
        is Decision.ASK
    )
    assert (
        decide(
            RiskClass.R3_NETWORK,
            "workspace-write",
            tool_name="altro",
            arguments={"url": HTTP_URL},
            network_allowlist=network,
        )
        is Decision.ASK
    )
    for risk in (RiskClass.R4_SENSITIVE, RiskClass.R5_DESTRUCTIVE, RiskClass.R6_SYSTEM):
        assert decide(risk, "workspace-write") is Decision.ASK

    # danger-full-access: R0–R3 allow (R3 senza allowlist), R4–R6 deny, approval never.
    assert approval_policy_for("danger-full-access") == "never"
    for risk in (
        RiskClass.R0_READ,
        RiskClass.R1_LOCAL_WRITE,
        RiskClass.R2_EXECUTE,
        RiskClass.R3_NETWORK,
    ):
        assert (
            decide(
                risk,
                "danger-full-access",
                tool_name="shell.exec",
                arguments={"argv": argv},
                sandbox_available=False,
                allowlist=(),
                network_allowlist=(),
            )
            is Decision.ALLOW
        )
    assert (
        decide(
            RiskClass.R3_NETWORK,
            "danger-full-access",
            tool_name="http.fetch",
            arguments={"url": HTTP_URL},
            network_allowlist=(),
        )
        is Decision.ALLOW
    )
    for risk in (RiskClass.R4_SENSITIVE, RiskClass.R5_DESTRUCTIVE, RiskClass.R6_SYSTEM):
        assert decide(risk, "danger-full-access") is Decision.DENY

    # auto-review: R0–R3 allow deterministico, R4/R5 ask umano, R6 deny.
    for risk in (
        RiskClass.R0_READ,
        RiskClass.R1_LOCAL_WRITE,
        RiskClass.R2_EXECUTE,
        RiskClass.R3_NETWORK,
    ):
        assert (
            decide(
                risk,
                "auto-review",
                tool_name="shell.exec",
                arguments={"argv": argv},
                sandbox_available=False,
                allowlist=(),
                network_allowlist=(),
            )
            is Decision.ALLOW
        )
    assert decide(RiskClass.R3_NETWORK, "auto-review", tool_name="http.fetch") is Decision.ALLOW
    assert decide(RiskClass.R4_SENSITIVE, "auto-review") is Decision.ASK
    assert decide(RiskClass.R5_DESTRUCTIVE, "auto-review") is Decision.ASK
    assert decide(RiskClass.R6_SYSTEM, "auto-review") is Decision.DENY

    # alias `auto` accettato anche dal PolicyEngine
    assert decide(RiskClass.R1_LOCAL_WRITE, "auto") is Decision.ALLOW
    assert decide(RiskClass.R6_SYSTEM, "auto") is Decision.DENY


def test_policy_legacy_custom_none_and_autonomy() -> None:
    policy = PolicyEngine()
    assert policy.decide(RiskClass.R0_READ, "manual", permission_mode="custom") is Decision.ALLOW
    assert policy.decide(RiskClass.R1_LOCAL_WRITE, "manual", permission_mode="custom") is Decision.ASK
    assert policy.decide(RiskClass.R1_LOCAL_WRITE, "assisted", permission_mode="custom") is Decision.ALLOW
    assert policy.decide(RiskClass.R1_LOCAL_WRITE, "autonomous", permission_mode=None) is Decision.ALLOW
    # Autonoma legacy: R2 allow solo sandbox+allowlist.
    assert (
        policy.decide(
            RiskClass.R2_EXECUTE,
            "autonomous",
            tool_name="shell.exec",
            arguments={"argv": ["pytest"]},
            sandbox_available=True,
            allowlist={"pytest"},
            permission_mode="custom",
        )
        is Decision.ALLOW
    )
    assert (
        policy.decide(
            RiskClass.R2_EXECUTE,
            "autonomous",
            tool_name="shell.exec",
            arguments={"argv": ["pytest"]},
            sandbox_available=False,
            allowlist={"pytest"},
            permission_mode="custom",
        )
        is Decision.ASK
    )
    # R4–R6 restano ask nel percorso legacy.
    for risk in (RiskClass.R4_SENSITIVE, RiskClass.R5_DESTRUCTIVE, RiskClass.R6_SYSTEM):
        assert policy.decide(risk, "manual", permission_mode="custom") is Decision.ASK
        assert policy.decide(risk, "assisted", permission_mode=None) is Decision.ASK


# ===================================================================== bwrap read-only
def test_bubblewrap_read_only_command_flags(tmp_path: Path) -> None:
    script = tmp_path / "bwrap"
    script.write_text('#!/bin/sh\nfor last in "$@"; do :; done\nexec "$last"\n', encoding="utf-8")
    script.chmod(0o755)
    import shutil

    fake_which = lambda name: str(script) if name == str(script) else shutil.which(name)  # noqa: E731
    sandbox = BubblewrapSandbox(bwrap_path=str(script), which=fake_which)
    root = tmp_path / "proj"
    root.mkdir()

    rw = sandbox.build_command(["echo", "ciao"], root)
    bind_at = rw.index("--bind")
    assert rw[bind_at : bind_at + 3] == ["--bind", str(root.resolve()), str(root.resolve())]
    assert "--ro-bind" in rw  # directory di sistema
    assert "--remount-ro" not in rw

    ro = sandbox.build_command(["echo", "ciao"], root, read_only=True)
    ro_bind_at = ro.index("--ro-bind", ro.index("--tmpfs"))
    assert ro[ro_bind_at : ro_bind_at + 3] == [
        "--ro-bind",
        str(root.resolve()),
        str(root.resolve()),
    ]
    # la root non è montata in scrittura
    assert "--bind" not in ro
    tmpfs_at = ro.index("--tmpfs")
    assert ro[tmpfs_at : tmpfs_at + 2] == ["--tmpfs", "/tmp"]
    remount_at = ro.index("--remount-ro")
    assert ro[remount_at : remount_at + 2] == ["--remount-ro", "/tmp"]
    assert remount_at > tmpfs_at
    chdir_at = ro.index("--chdir")
    assert ro[chdir_at : chdir_at + 2] == ["--chdir", str(root.resolve())]
    assert ro[-3:] == ["--", "echo", "ciao"]


def test_real_bwrap_read_only_blocks_writes_if_available(tmp_path: Path) -> None:
    sandbox = BubblewrapSandbox()
    if not sandbox.available:
        pytest.skip(f"bwrap non utilizzabile in questo ambiente: {sandbox.reason}")
    root = tmp_path / "proj"
    root.mkdir()
    (root / "nota.txt").write_text("contenuto root\n", encoding="utf-8")
    command = sandbox.build_command(
        [
            "sh",
            "-c",
            "cat nota.txt; echo x > nuovo.txt; echo y > /tmp/ro-test.txt; echo fine",
        ],
        root,
        read_only=True,
    )
    completed = subprocess.run(command, capture_output=True, text=True, timeout=20, check=False)
    assert "contenuto root" in completed.stdout
    assert "Read-only file system" in completed.stderr
    assert not (root / "nuovo.txt").exists()
    assert not Path("/tmp/ro-test.txt").exists()


# ===================================================================== read-only e2e
def test_read_only_denies_r1_and_r2_without_sandbox(tmp_path: Path) -> None:
    fake = RecordingSandbox(False)
    with _env_sandbox(tmp_path, sandbox=fake, **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name="Fake readonly no sandbox",
            secret="sk-fake-readonly-nosandbox",
            tool_plan=[
                {"tool": "fs.write", "arguments": {"path": "out.txt", "content": "x\n"}},
                {"tool": "shell.exec", "arguments": {"argv": ["sh", "-c", "echo x > shell.txt"]}},
            ],
            final_text="Fatto.",
        )
        run_id = _start(operator, headers, project["id"], permission_mode="read-only")
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        assert run["permission_mode"] == "read-only"
        assert run["autonomy"] == "assisted"
        assert not (ws / "out.txt").exists()
        assert not (ws / "shell.txt").exists()
        assert fake.calls == []
        assert _approvals(container, run_id) == []
        assert run["counters"]["tool_calls"] == 0
        assert _of_type(_events(container, run_id), "approval.requested") == []
        messages = (_run_row(container, run_id).checkpoint or {}).get("messages", [])
        tool_messages = [m["content"] for m in messages if m.get("role") == "tool"]
        assert len(tool_messages) == 2
        assert all("policy_denied" in content for content in tool_messages)


def test_read_only_shell_approval_uses_read_only_sandbox(tmp_path: Path) -> None:
    fake = RecordingSandbox(True, fixed_argv=["sh", "-c", "echo sandbox-ro"])
    with _env_sandbox(tmp_path, sandbox=fake, **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name="Fake readonly sandbox",
            secret="sk-fake-readonly-sandbox",
            tool_plan=[{"tool": "shell.exec", "arguments": {"argv": ["sh", "-c", "echo x > out.txt"]}}],
            final_text="Fatto.",
        )
        run_id = _start(operator, headers, project["id"], permission_mode="read-only")
        approval = _wait_approval(operator, headers, run_id)
        assert approval["source"] == "policy"
        assert approval["review"] is None
        assert approval["risk_class"] == "R2_execute"
        _approve(operator, headers, approval)
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        assert not (ws / "out.txt").exists()
        assert fake.calls == [(["sh", "-c", "echo x > out.txt"], ws.resolve(), True)]
        tool_steps = [step for step in _steps(container, run_id) if step.kind == "tool"]
        assert len(tool_steps) == 1
        assert (tool_steps[0].output or {}).get("sandboxed") is True
        assert "sandbox-ro" in str(tool_steps[0].output)


def test_read_only_real_bwrap_shell_blocks_writes(tmp_path: Path) -> None:
    with _env_sandbox(tmp_path, **TIMING) as (container, admin, operator, headers, ws):
        if not container.sandbox.available:
            pytest.skip(f"bwrap non utilizzabile in questo ambiente: {container.sandbox.reason}")
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name="Fake readonly real bwrap",
            secret="sk-fake-readonly-real",
            tool_plan=[
                {
                    "tool": "shell.exec",
                    "arguments": {
                        "argv": [
                            "sh",
                            "-c",
                            "cat README.md; echo x > out.txt; echo y > /tmp/ro-e2e.txt; echo fine",
                        ]
                    },
                }
            ],
            final_text="Fatto.",
        )
        run_id = _start(operator, headers, project["id"], permission_mode="read-only")
        approval = _wait_approval(operator, headers, run_id)
        _approve(operator, headers, approval)
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        assert not (ws / "out.txt").exists()
        tool_steps = [step for step in _steps(container, run_id) if step.kind == "tool"]
        assert len(tool_steps) == 1
        assert (tool_steps[0].output or {}).get("sandboxed") is True
        assert "Read-only file system" in str(tool_steps[0].output)
        assert "contenuto di prova" in str(tool_steps[0].output)


# ===================================================================== workspace-write / danger
def test_workspace_write_uses_sandbox_and_asks_r2(tmp_path: Path) -> None:
    fake = RecordingSandbox(True)
    with _env_sandbox(tmp_path, sandbox=fake, shell_allowlist="sh", **TIMING) as (
        container,
        admin,
        operator,
        headers,
        ws,
    ):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name="Fake ww sandbox",
            secret="sk-fake-ww-sandbox",
            tool_plan=[{"tool": "shell.exec", "arguments": {"argv": ["sh", "-c", "echo ww > out.txt"]}}],
            final_text="Fatto.",
        )
        run_id = _start(operator, headers, project["id"], permission_mode="workspace-write")
        approval = _wait_approval(operator, headers, run_id)
        assert approval["source"] == "policy"
        _approve(operator, headers, approval)
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        assert run["permission_mode"] == "workspace-write"
        assert run["autonomy"] == "assisted"
        # sandbox chiamata senza read_only (root scrivibile)
        assert fake.calls == [(["sh", "-c", "echo ww > out.txt"], ws.resolve(), False)]
        tool_steps = [step for step in _steps(container, run_id) if step.kind == "tool"]
        assert (tool_steps[0].output or {}).get("sandboxed") is True


def test_danger_full_access_runs_shell_without_sandbox_and_no_approvals(tmp_path: Path) -> None:
    fake = RecordingSandbox(True)
    with _env_sandbox(tmp_path, sandbox=fake, **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name="Fake danger",
            secret="sk-fake-danger",
            tool_plan=[
                {"tool": "fs.write", "arguments": {"path": "scritto.txt", "content": "ciao\n"}},
                {"tool": "shell.exec", "arguments": {"argv": ["sh", "-c", "echo host > host.txt"]}},
            ],
            final_text="Fatto.",
        )
        run_id = _start(operator, headers, project["id"], permission_mode="danger-full-access")
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        assert run["permission_mode"] == "danger-full-access"
        assert run["autonomy"] == "autonomous"
        assert (ws / "scritto.txt").read_text(encoding="utf-8") == "ciao\n"
        assert (ws / "host.txt").read_text(encoding="utf-8") == "host\n"
        # Nessuna sandbox, nessuna approvazione.
        assert fake.calls == []
        assert _approvals(container, run_id) == []
        assert _of_type(_events(container, run_id), "approval.requested") == []
        tool_steps = [step for step in _steps(container, run_id) if step.kind == "tool"]
        assert len(tool_steps) == 2
        assert all((step.output or {}).get("sandboxed") is False for step in tool_steps)
        assert run["counters"]["tool_calls"] == 2


def test_danger_full_access_approval_never_denies_deterministically(tmp_path: Path, monkeypatch: Any) -> None:
    from myagentd.policy.engine import PolicyEngine as _PolicyEngine

    original = _PolicyEngine.decide

    def force_ask(self: _PolicyEngine, risk: RiskClass, autonomy: str, **kwargs: Any) -> Decision:
        if kwargs.get("permission_mode") == "danger-full-access" and risk is RiskClass.R2_EXECUTE:
            return Decision.ASK
        return original(self, risk, autonomy, **kwargs)

    monkeypatch.setattr(_PolicyEngine, "decide", force_ask)
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name="Fake danger never",
            secret="sk-fake-danger-never",
            tool_plan=[{"tool": "shell.exec", "arguments": {"argv": ["sh", "-c", "echo x > out.txt"]}}],
            final_text="Fatto.",
        )
        run_id = _start(operator, headers, project["id"], permission_mode="danger-full-access")
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        assert not (ws / "out.txt").exists()
        assert _approvals(container, run_id) == []
        assert run["counters"]["tool_calls"] == 0
        messages = (_run_row(container, run_id).checkpoint or {}).get("messages", [])
        tool_messages = [m["content"] for m in messages if m.get("role") == "tool"]
        assert any("policy_denied" in content for content in tool_messages)
        denied = _audits(container, "policy.denied")
        assert len(denied) == 1
        assert denied[0].details["tool"] == "shell.exec"
        assert denied[0].details["permission_mode"] == "danger-full-access"
        assert denied[0].details["reason"] == "approval_never"


# ===================================================================== default / precedenza / conflict
def test_default_no_fields_and_audit(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (container, _admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        response = _create_run(operator, headers, project["id"])
        assert response.status_code == 202, response.text
        view = response.json()
        assert view["permission_mode"] == "workspace-write"
        assert view["autonomy"] == "assisted"
        row = _run_row(container, view["id"])
        assert row.permission_mode == "workspace-write"
        created = [row for row in _audits(container, "run.created") if row.target_id == view["id"]]
        assert len(created) == 1
        assert created[0].details["permission_mode"] == "workspace-write"


def test_settings_default_permission_mode_from_env(tmp_path: Path, monkeypatch: Any) -> None:
    from pydantic import ValidationError

    from conftest import make_settings as _mk

    monkeypatch.setenv("MYAGENTD_PERMISSION_MODE", "auto")
    settings = _mk(tmp_path / "env1")
    assert settings.permission_mode == "auto-review"
    monkeypatch.setenv("MYAGENTD_PERMISSION_MODE", "read-only")
    settings2 = _mk(tmp_path / "env2")
    assert settings2.permission_mode == "read-only"
    with pytest.raises(ValidationError):
        _mk(tmp_path / "env3", permission_mode="boh")
    with pytest.raises(ValidationError):
        _mk(tmp_path / "env4", permission_mode="custom")

    # Default da Settings usato quando la richiesta non specifica nulla.
    with _env(tmp_path / "d", permission_mode="read-only", **TIMING) as (
        container,
        _admin,
        operator,
        headers,
        ws,
    ):
        project = _make_project(operator, headers, ws)
        response = _create_run(operator, headers, project["id"])
        assert response.status_code == 202, response.text
        view = response.json()
        assert view["permission_mode"] == "read-only"
        assert view["autonomy"] == "assisted"
        assert _run_row(container, view["id"]).permission_mode == "read-only"


def test_only_permission_mode_and_alias_and_autonomy_derived(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (container, _admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        cases = [
            ("read-only", "read-only", "assisted"),
            ("workspace-write", "workspace-write", "assisted"),
            ("danger-full-access", "danger-full-access", "autonomous"),
            ("auto-review", "auto-review", "assisted"),
            ("auto", "auto-review", "assisted"),
        ]
        for requested, stored, expected_autonomy in cases:
            response = _create_run(operator, headers, project["id"], permission_mode=requested)
            assert response.status_code == 202, (requested, response.text)
            view = response.json()
            assert view["permission_mode"] == stored, requested
            assert view["autonomy"] == expected_autonomy, requested
            row = _run_row(container, view["id"])
            assert row.permission_mode == stored
            assert row.autonomy == expected_autonomy


def test_only_autonomy_legacy_keeps_permission_mode_null_and_view_custom(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (container, _admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        for autonomy, expected_view in (
            ("manual", "custom"),
            ("autonomous", "custom"),
            ("assisted", "workspace-write"),
        ):
            response = _create_run(operator, headers, project["id"], autonomy=autonomy)
            assert response.status_code == 202, (autonomy, response.text)
            view = response.json()
            assert view["autonomy"] == autonomy
            assert view["permission_mode"] == expected_view
            row = _run_row(container, view["id"])
            assert row.permission_mode is None


def test_conflicts_and_invalid_permission_mode_are_400(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (_container, _admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)

        # Unica coppia equivalente accettata.
        ok = _create_run(
            operator,
            headers,
            project["id"],
            permission_mode="workspace-write",
            autonomy="assisted",
        )
        assert ok.status_code == 202, ok.text
        assert ok.json()["permission_mode"] == "workspace-write"
        assert ok.json()["autonomy"] == "assisted"

        for permission_mode, autonomy in (
            ("workspace-write", "manual"),
            ("workspace-write", "autonomous"),
            ("danger-full-access", "autonomous"),
            ("danger-full-access", "assisted"),
            ("read-only", "assisted"),
            ("auto-review", "assisted"),
            ("auto", "assisted"),
        ):
            response = _create_run(
                operator,
                headers,
                project["id"],
                permission_mode=permission_mode,
                autonomy=autonomy,
            )
            assert response.status_code == 400, (permission_mode, autonomy, response.text)
            assert response.json()["code"] == "validation_error"

        for bad in ("custom", "boh", "", "x" * 33):
            response = _create_run(operator, headers, project["id"], permission_mode=bad)
            assert response.status_code == 400, (bad, response.text)
            assert response.json()["code"] == "validation_error"

        # input.permission_mode vietato (canale policy dentro input libero).
        response = operator.post(
            "/api/v1/runs",
            json={
                "kind": "agent",
                "project_id": project["id"],
                "input": {"task": "x", "permission_mode": "workspace-write"},
            },
            headers=idem_headers(headers),
        )
        assert response.status_code == 400, response.text
        assert response.json()["code"] == "validation_error"


def test_retry_copies_permission_mode_and_autonomy(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (container, _admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        run_id = _start(
            operator,
            headers,
            project["id"],
            permission_mode="read-only",
            budget={"max_tokens": 0},
        )
        run = _wait(operator, headers, run_id)
        assert run["status"] == "budget_exhausted", run
        response = operator.post(f"/api/v1/runs/{run_id}/retry", headers=headers)
        assert response.status_code == 202, response.text
        retried = response.json()
        assert retried["permission_mode"] == "read-only"
        assert retried["autonomy"] == "assisted"
        assert retried["retry_of_run_id"] == run_id
        row = _run_row(container, retried["id"])
        assert row.permission_mode == "read-only"
        assert row.autonomy == "assisted"


# ===================================================================== subagenti legacy
def test_subagents_do_not_inherit_permission_mode(tmp_path: Path) -> None:
    with _env(tmp_path, **TIMING) as (container, admin, operator, headers, ws):
        project = _make_project(operator, headers, ws)
        _provider(
            admin,
            headers,
            name="Fake subagent modes",
            secret="sk-fake-subagent-modes",
            tool_plan=[
                {
                    "tool": "subagent",
                    "arguments": {"task": "Leggi notes.txt", "profile": "researcher"},
                }
            ],
            final_text="Padre: fatto.",
            subagent_tool_plan=[{"tool": "fs.read", "arguments": {"path": "README.md"}}],
            subagent_final_text="Figlio: fatto.",
        )
        run_id = _start(operator, headers, project["id"], permission_mode="auto-review")
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        assert run["permission_mode"] == "auto-review"
        assert run["counters"]["auto_reviews"] == 0
        started = _of_type(_events(container, run_id), "subagent.started")
        assert started, "nessun subagent.started"
        child_id = started[0]["child_run_id"]
        child_view = operator.get(f"/api/v1/runs/{child_id}", headers=headers).json()
        assert child_view["permission_mode"] == "custom"
        assert child_view["autonomy"] == "manual"
        child_row = _run_row(container, child_id)
        assert child_row.permission_mode is None
        assert child_row.autonomy == "manual"
        # Nessun revisore chiamato nel parent né nel figlio.
        steps = _steps(container, run_id)
        assert not any(step.kind == "review" for step in steps)
        assert _of_type(_events(container, run_id), "auto_review.decided") == []
        assert _of_type(_events(container, run_id), "auto_review.failed") == []
