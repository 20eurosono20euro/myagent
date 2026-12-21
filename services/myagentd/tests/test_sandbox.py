"""Sandbox R2 (bubblewrap) + allowlist + fail-safe policy (A-03)."""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from myagentd.api.app import create_admin_app, create_operator_app
from myagentd.core.container import AppContainer, build_container
from myagentd.db.models import Approval, AuditEvent, RunStep
from myagentd.policy.engine import Decision, PolicyEngine
from myagentd.sandbox import BubblewrapSandbox
from myagentd.tools.registry import RiskClass
from sqlalchemy import select

from conftest import ADMIN_BASE_URL, LOOPBACK_PEER, OPERATOR_BASE_URL, idem_headers, make_settings
from test_auth import bearer, do_bootstrap
from test_harness import _make_fake_provider, _make_project, _start_run, _wait

TIMING = {"event_poll_seconds": 0.03, "event_stream_max_seconds": 0.6, "event_heartbeat_seconds": 1.0}


class FakeSandbox:
    """Sandbox finta disponibile: registra i comandi e li lascia eseguire (flusso)."""

    kind = "fake"

    def __init__(self, available: bool = True) -> None:
        self._available = available
        self.reason: str | None = None if available else "fake non disponibile"
        self.calls: list[tuple[list[str], Path]] = []

    @property
    def available(self) -> bool:
        return self._available

    def build_command(self, argv: list[str], root: Path) -> list[str]:
        self.calls.append((list(argv), root))
        return list(argv)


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


def _approve_pending(operator: TestClient, headers: dict[str, str], run_id: str) -> None:
    approvals = operator.get(f"/api/v1/approvals?run_id={run_id}&status=pending", headers=headers).json()[
        "items"
    ]
    assert len(approvals) == 1, approvals
    approval = approvals[0]
    response = operator.post(
        f"/api/v1/approvals/{approval['id']}/decision",
        json={"decision": "approve", "expected_hash": approval["hash"]},
        headers=idem_headers(headers),
    )
    assert response.status_code == 200, response.text


def _tool_steps(container: AppContainer, run_id: str) -> list[RunStep]:
    with container.db.session() as session:
        return list(
            session.scalars(
                select(RunStep)
                .where(RunStep.run_id == run_id, RunStep.kind == "tool")
                .order_by(RunStep.index.asc())
            )
        )


# ===================================================================== policy
def test_policy_r2_matrix_with_sandbox_and_allowlist() -> None:
    policy = PolicyEngine()
    argv = ["pytest", "-q"]

    def r2(autonomy: str, **kwargs: Any) -> Decision:
        return policy.decide(RiskClass.R2_EXECUTE, autonomy, **kwargs)

    # Manuale/Assistita: sempre ask, anche con sandbox+allowlist
    for mode in ("manual", "assisted"):
        assert (
            r2(
                mode,
                tool_name="shell.exec",
                arguments={"argv": argv},
                sandbox_available=True,
                allowlist={"pytest"},
            )
            is Decision.ASK
        )
    # Autonoma: allow solo con sandbox attiva + eseguibile in allowlist
    assert (
        r2(
            "autonomous",
            tool_name="shell.exec",
            arguments={"argv": argv},
            sandbox_available=True,
            allowlist={"pytest"},
        )
        is Decision.ALLOW
    )
    assert (
        r2(
            "autonomous",
            tool_name="shell.exec",
            arguments={"argv": ["/usr/bin/pytest", "-q"]},
            sandbox_available=True,
            allowlist={"pytest"},
        )
        is Decision.ALLOW
    )
    # Fail-safe: senza sandbox, senza allowlist, comando non in allowlist, tool diverso
    assert (
        r2(
            "autonomous",
            tool_name="shell.exec",
            arguments={"argv": argv},
            sandbox_available=False,
            allowlist={"pytest"},
        )
        is Decision.ASK
    )
    assert (
        r2(
            "autonomous",
            tool_name="shell.exec",
            arguments={"argv": argv},
            sandbox_available=True,
            allowlist=(),
        )
        is Decision.ASK
    )
    assert (
        r2(
            "autonomous",
            tool_name="shell.exec",
            arguments={"argv": ["rm", "-rf", "/"]},
            sandbox_available=True,
            allowlist={"pytest"},
        )
        is Decision.ASK
    )
    assert (
        r2(
            "autonomous",
            tool_name="other",
            arguments={"argv": argv},
            sandbox_available=True,
            allowlist={"pytest"},
        )
        is Decision.ASK
    )
    assert (
        r2(
            "autonomous",
            tool_name="shell.exec",
            arguments={},
            sandbox_available=True,
            allowlist={"pytest"},
        )
        is Decision.ASK
    )
    # R0/R1/R3+ invariate
    assert policy.decide(RiskClass.R0_READ, "manual") is Decision.ALLOW
    assert policy.decide(RiskClass.R1_LOCAL_WRITE, "manual") is Decision.ASK
    assert policy.decide(RiskClass.R1_LOCAL_WRITE, "assisted") is Decision.ALLOW
    assert policy.decide(RiskClass.R1_LOCAL_WRITE, "autonomous") is Decision.ALLOW
    for risk in (
        RiskClass.R3_NETWORK,
        RiskClass.R4_SENSITIVE,
        RiskClass.R5_DESTRUCTIVE,
        RiskClass.R6_SYSTEM,
    ):
        assert policy.decide(risk, "autonomous", sandbox_available=True, allowlist={"sh"}) is Decision.ASK


# ===================================================================== adapter bubblewrap
def test_bubblewrap_build_command_and_availability(tmp_path: Path) -> None:
    disabled = BubblewrapSandbox(enabled=False)
    assert disabled.available is False
    assert "disabilitata" in (disabled.reason or "")
    missing = BubblewrapSandbox(which=lambda name: None)
    assert missing.available is False
    assert "non installato" in (missing.reason or "")

    script = tmp_path / "bwrap"
    script.write_text('#!/bin/sh\nfor last in "$@"; do :; done\nexec "$last"\n', encoding="utf-8")
    script.chmod(0o755)
    fake_which = lambda name: str(script) if name == str(script) else shutil.which(name)  # noqa: E731
    sandbox = BubblewrapSandbox(bwrap_path=str(script), which=fake_which)
    assert sandbox.available is True
    assert sandbox.binary == str(script)

    root = tmp_path / "proj"
    root.mkdir()
    command = sandbox.build_command(["echo", "ciao"], root)
    assert command[0] == str(script)
    for flag in ("--die-with-parent", "--unshare-all", "--new-session", "--clearenv"):
        assert flag in command
    assert "--share-net" not in command
    assert command[command.index("--proc") : command.index("--proc") + 2] == ["--proc", "/proc"]
    assert command[command.index("--dev") : command.index("--dev") + 2] == ["--dev", "/dev"]
    assert command[command.index("--tmpfs") : command.index("--tmpfs") + 2] == ["--tmpfs", "/tmp"]
    bind_at = command.index("--bind")
    assert command[bind_at : bind_at + 3] == ["--bind", str(root.resolve()), str(root.resolve())]
    chdir_at = command.index("--chdir")
    assert command[chdir_at : chdir_at + 2] == ["--chdir", str(root.resolve())]
    assert command[-3:] == ["--", "echo", "ciao"]
    # directory antenate della root ricreate dopo tmpfs /tmp (la root è sotto tmp)
    assert "--dir" in command and str(root.resolve().parent) in command
    # env minimale con HOME=root
    setenv_at = command.index("--setenv")
    assert command[setenv_at : setenv_at + 3] == ["--setenv", "PATH", "/usr/local/bin:/usr/bin:/bin"]
    assert ["--setenv", "HOME", str(root.resolve())] == command[
        command.index("--setenv", setenv_at + 1) : command.index("--setenv", setenv_at + 1) + 3
    ]
    if Path("/usr").exists():
        assert "--ro-bind" in command

    bad = tmp_path / "bwrap-bad"
    bad.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    bad.chmod(0o755)
    failing = BubblewrapSandbox(
        bwrap_path=str(bad),
        which=lambda name: str(bad) if name == str(bad) else shutil.which(name),
    )
    assert failing.available is False
    assert "non utilizzabile" in (failing.reason or "")

    injected = BubblewrapSandbox(probe=lambda: True, which=lambda name: "/opt/finto/bwrap")
    assert injected.available is True
    assert injected.reason is None


def test_real_bwrap_sandbox_if_available(tmp_path: Path) -> None:
    sandbox = BubblewrapSandbox()
    if not sandbox.available:
        pytest.skip(f"bwrap non utilizzabile in questo ambiente: {sandbox.reason}")
    root = tmp_path / "proj"
    root.mkdir()
    (root / "nota.txt").write_text("contenuto root\n", encoding="utf-8")
    sentinel = tmp_path / "segreto.txt"
    sentinel.write_text("fuori root\n", encoding="utf-8")
    command = sandbox.build_command(
        [
            "sh",
            "-c",
            f"cat nota.txt > copia.txt; (cat '{sentinel}' 2>/dev/null && echo LEAK) || echo NOSECRET",
        ],
        root,
    )
    completed = subprocess.run(command, capture_output=True, text=True, timeout=20, check=False)
    assert completed.returncode == 0, completed.stderr
    assert "NOSECRET" in completed.stdout and "LEAK" not in completed.stdout
    assert "fuori root" not in completed.stdout
    assert (root / "copia.txt").read_text(encoding="utf-8") == "contenuto root\n"
    # HOME dentro la sandbox = root del progetto (niente home dell'utente)
    home = subprocess.run(
        sandbox.build_command(["sh", "-c", "echo $HOME"], root),
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    ).stdout.strip()
    assert home == str(root.resolve())
    # il file sentinel esiste ancora fuori dalla sandbox
    assert sentinel.read_text(encoding="utf-8") == "fuori root\n"


# ===================================================================== e2e: policy + esecuzione
def test_r2_autonomous_allowed_with_sandbox_and_allowlist(tmp_path: Path) -> None:
    fake = FakeSandbox(True)
    with _env_sandbox(tmp_path, sandbox=fake, shell_allowlist="sh", **TIMING) as (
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
            name="Fake sandbox ok",
            tool_plan=[{"tool": "shell.exec", "arguments": {"argv": ["sh", "-c", "echo sandbox > out.txt"]}}],
            final_text="Fatto.",
            secret="sk-fake-sandbox-ok",
        )
        run_id = _start_run(operator, headers, project["id"], task="Scrivi out.txt", autonomy="autonomous")
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        assert run["result"] == {"text": "Fatto."}
        assert run["counters"]["tool_calls"] == 1
        assert (ws / "out.txt").read_text(encoding="utf-8") == "sandbox\n"
        # Nessuna approvazione: R2 in Autonoma consentito perché sandbox+allowlist
        assert operator.get(f"/api/v1/approvals?run_id={run_id}", headers=headers).json()["items"] == []
        # Il comando è passato dalla sandbox
        assert fake.calls == [(["sh", "-c", "echo sandbox > out.txt"], ws.resolve())]
        steps = _tool_steps(container, run_id)
        assert len(steps) == 1
        assert steps[0].status == "completed"
        assert (steps[0].output or {}).get("sandboxed") is True
        with container.db.session() as session:
            audits = list(
                session.scalars(
                    select(AuditEvent).where(
                        AuditEvent.action == "tool.executed", AuditEvent.target_id == run_id
                    )
                )
            )
        assert len(audits) == 1
        assert audits[0].details["sandboxed"] is True
        assert audits[0].details["tool"] == "shell.exec"


def test_r2_asks_without_sandbox_or_allowlist_and_runs_approved(tmp_path: Path) -> None:
    scenarios: list[tuple[str, Any, dict[str, Any], str, bool]] = [
        # (nome, sandbox, opzioni settings, autonomia, il comando approvato gira sandboxed?)
        ("allowlist-mancata", FakeSandbox(True), {"shell_allowlist": "pytest"}, "autonomous", True),
        ("sandbox-assente", FakeSandbox(False), {"shell_allowlist": "sh"}, "autonomous", False),
        ("manuale", FakeSandbox(True), {"shell_allowlist": "sh"}, "manual", True),
        ("assistita", FakeSandbox(True), {"shell_allowlist": "sh"}, "assisted", True),
        (
            "sandbox-disabilitata",
            None,
            {"sandbox_mode": "disabled", "shell_allowlist": "sh"},
            "autonomous",
            False,
        ),
    ]
    for index, (label, sandbox, overrides, autonomy, expect_sandboxed) in enumerate(scenarios):
        with _env_sandbox(tmp_path / f"s{index}", sandbox=sandbox, **overrides, **TIMING) as (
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
                name=f"Fake sandbox {label}",
                tool_plan=[{"tool": "shell.exec", "arguments": {"argv": ["sh", "-c", "echo ok > out.txt"]}}],
                final_text="Fatto.",
                secret=f"sk-fake-sandbox-{index}",
            )
            run_id = _start_run(operator, headers, project["id"], task="Scrivi out.txt", autonomy=autonomy)
            run = _wait(operator, headers, run_id, target="waiting_approval")
            assert run["status"] == "waiting_approval", (label, run["status"])
            assert run["counters"]["approvals_pending"] == 1
            _approve_pending(operator, headers, run_id)
            done = _wait(operator, headers, run_id)
            assert done["status"] == "completed", (label, done)
            assert (ws / "out.txt").read_text(encoding="utf-8") == "ok\n"
            if sandbox is not None:
                assert bool(sandbox.calls) is expect_sandboxed, label
            steps = _tool_steps(container, run_id)
            assert len(steps) == 1
            assert (steps[0].output or {}).get("sandboxed") is expect_sandboxed, label
            with container.db.session() as session:
                audits = [
                    row
                    for row in session.scalars(
                        select(AuditEvent).where(
                            AuditEvent.action == "tool.executed", AuditEvent.target_id == run_id
                        )
                    )
                ]
                approvals = list(session.scalars(select(Approval).where(Approval.run_id == run_id)))
            assert len(approvals) == 1 and approvals[0].status == "approved", label
            assert audits[0].details["sandboxed"] is expect_sandboxed, label
            assert audits[0].details["approved"] is True


def test_real_container_autonomous_sandbox_blocks_outside_root(tmp_path: Path) -> None:
    sentinel = tmp_path / "segreto.txt"
    sentinel.write_text("fuori root\n", encoding="utf-8")
    with _env_sandbox(tmp_path, shell_allowlist="sh", **TIMING) as (container, admin, operator, headers, ws):
        if not container.sandbox.available:
            pytest.skip(f"bwrap non utilizzabile in questo ambiente: {container.sandbox.reason}")
        project = _make_project(operator, headers, ws)
        _make_fake_provider(
            admin,
            headers,
            name="Fake real sandbox",
            tool_plan=[
                {"tool": "shell.exec", "arguments": {"argv": ["sh", "-c", "echo dentro > dentro.txt"]}},
                {"tool": "shell.exec", "arguments": {"argv": ["sh", "-c", f"cat '{sentinel}'"]}},
            ],
            final_text="Fatto.",
            secret="sk-fake-real-sandbox",
        )
        run_id = _start_run(
            operator, headers, project["id"], task="Test sandbox reale", autonomy="autonomous"
        )
        run = _wait(operator, headers, run_id)
        assert run["status"] == "completed", run
        assert (ws / "dentro.txt").read_text(encoding="utf-8") == "dentro\n"
        steps = _tool_steps(container, run_id)
        assert [step.status for step in steps] == ["completed", "failed"]
        assert all((step.output or {}).get("sandboxed") is True for step in steps)
        # Il comando fuori root fallisce dentro la sandbox (sentinel non è visibile)
        assert "fuori root" not in str(steps[1].output)
        assert sentinel.read_text(encoding="utf-8") == "fuori root\n"
        assert operator.get(f"/api/v1/approvals?run_id={run_id}", headers=headers).json()["items"] == []
