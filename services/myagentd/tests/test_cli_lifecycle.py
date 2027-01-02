"""CLI ciclo di vita (B-14): lock single-writer, status/start/stop, fallback processo."""

from __future__ import annotations

import json
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import httpx
import pytest
from myagentd.cli import lifecycle
from myagentd.cli.main import EXIT_LOCKED, EXIT_OK, main
from myagentd.core.daemon_lock import DaemonLock, DaemonLockError, lock_state

EXIT_NOT_RUNNING = lifecycle.EXIT_NOT_RUNNING

MODULE_DIR = Path(__file__).resolve().parents[1]
PASSPHRASE = "passphrase-b14-lunga-abbastanza"


_ISSUED_PORTS: set[int] = set()


def _free_port() -> int:
    """Porta loopback libera e distinta da quelle gia' assegnate in questo modulo.

    Il kernel puo' riassegnare subito una porta effimera appena chiusa: due
    chiamate consecutive potevano restituire lo stesso numero e rendere
    `operator_port == admin_port` (400/EXIT_USAGE in build_settings).
    """
    for _ in range(100):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind(("127.0.0.1", 0))
            port = int(sock.getsockname()[1])
        if port not in _ISSUED_PORTS:
            _ISSUED_PORTS.add(port)
            return port
    raise RuntimeError("nessuna porta loopback libera e distinta disponibile")


def _paths(tmp_path: Path, operator_port: int, admin_port: int) -> list[str]:
    return [
        "--data-dir",
        str(tmp_path / "data"),
        "--config-dir",
        str(tmp_path / "config"),
        "--runtime-dir",
        str(tmp_path / "run"),
        "--log-dir",
        str(tmp_path / "logs"),
        "--operator-port",
        str(operator_port),
        "--admin-port",
        str(admin_port),
    ]


# ===================================================================== lock
def test_daemon_lock_excludes_second_instance_and_release(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    first = DaemonLock(data_dir)
    first.acquire()
    try:
        assert (data_dir / "myagentd.lock").exists()
        assert (data_dir / "myagentd.lock").stat().st_mode & 0o777 == 0o600
        state = lock_state(data_dir)
        assert state["held"] is True and state["pid"] == os.getpid()
        with pytest.raises(DaemonLockError) as excinfo:
            DaemonLock(data_dir).acquire()
        assert str(data_dir / "myagentd.lock") in str(excinfo.value)
        # Un'altra data directory non è bloccata.
        other = DaemonLock(tmp_path / "altra")
        other.acquire()
        other.release()
    finally:
        first.release()
    assert lock_state(data_dir)["held"] is False
    # Riacquisibile dopo il rilascio; il file obsoleto è innocuo.
    again = DaemonLock(data_dir)
    again.acquire()
    again.release()
    assert lock_state(data_dir)["held"] is False


def test_serve_second_instance_on_same_data_dir_exits_locked(tmp_path: Path) -> None:
    operator_port = _free_port()
    admin_port = _free_port()
    passphrase_file = tmp_path / "pass.txt"
    passphrase_file.write_text(PASSPHRASE, encoding="utf-8")
    passphrase_file.chmod(0o600)
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith("MYAGENTD_")}
    env["PYTHONUNBUFFERED"] = "1"
    args = [
        *_paths(tmp_path, operator_port, admin_port),
        "--vault-mode",
        "passphrase",
        "--passphrase-file",
        str(passphrase_file),
    ]
    first = subprocess.Popen(
        [sys.executable, "-m", "myagentd", "serve", *args],
        cwd=str(MODULE_DIR),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        url = f"http://127.0.0.1:{operator_port}/api/v1/health"
        deadline = time.monotonic() + 30
        health_ok = False
        while time.monotonic() < deadline:
            if first.poll() is not None:
                break
            try:
                if httpx.get(url, timeout=1.0).status_code == 200:
                    health_ok = True
                    break
            except httpx.HTTPError:
                pass
            time.sleep(0.1)
        if not health_ok:
            stdout, stderr = first.communicate(timeout=5)
            raise AssertionError(f"primo serve non pronto: {first.returncode}\n{stdout}\n{stderr}")

        second = subprocess.run(
            [
                sys.executable,
                "-m",
                "myagentd",
                "serve",
                *_paths(tmp_path, _free_port(), _free_port()),
                "--vault-mode",
                "passphrase",
                "--passphrase-file",
                str(passphrase_file),
            ],
            cwd=str(MODULE_DIR),
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        assert second.returncode == EXIT_LOCKED, (second.returncode, second.stdout, second.stderr)
        assert "già in esecuzione" in second.stderr
        assert lock_state(tmp_path / "data")["held"] is True
    finally:
        if first.poll() is None:
            first.send_signal(signal.SIGTERM)
            try:
                first.wait(timeout=10)
            except subprocess.TimeoutExpired:
                first.kill()
                first.wait(timeout=5)
    # Dopo l'arresto il lock è rilasciato.
    assert lock_state(tmp_path / "data")["held"] is False


# ===================================================================== status/start/stop (fallback processo)
def test_status_start_stop_process_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    operator_port = _free_port()
    admin_port = _free_port()
    monkeypatch.setenv("MYAGENTD_VAULT_PASSPHRASE", PASSPHRASE)
    monkeypatch.setenv("MYAGENTD_CLI_BACKEND", "process")
    paths = _paths(tmp_path, operator_port, admin_port)

    # status prima dell'avvio: non in esecuzione, lock libero, salute assente.
    assert main(["status", "--json", *paths]) == EXIT_NOT_RUNNING
    report = json.loads(capsys.readouterr().out)
    assert report["running"] is False and report["backend"] == "process"
    assert report["health"]["ok"] is False
    assert report["lock"]["held"] is False

    try:
        assert main(["start", *paths, "--timeout", "20"]) == EXIT_OK
        out = capsys.readouterr().out
        assert "avviato" in out

        # start di nuovo: già in esecuzione, nessun secondo processo.
        assert main(["start", *paths, "--timeout", "5"]) == EXIT_OK
        assert "già in esecuzione" in capsys.readouterr().out

        assert main(["status", "--json", *paths]) == EXIT_OK
        report = json.loads(capsys.readouterr().out)
        assert report["running"] is True
        assert report["health"]["ok"] is True
        assert report["health"]["api_version"] == "v1"
        assert report["lock"]["held"] is True
        pid = report["process"]["pid"]
        assert isinstance(pid, int) and pid > 0
        assert (tmp_path / "run" / "myagentd.pid").stat().st_mode & 0o777 == 0o600
        assert (tmp_path / "logs" / "daemon.log").exists()

        # stato in testo: parole chiave oneste, nessun segreto.
        assert main(["status", *paths]) == EXIT_OK
        text = capsys.readouterr().out
        assert "in esecuzione" in text and "salute: ok" in text and "lock single-writer: in uso" in text
        assert PASSPHRASE not in text
    finally:
        code = main(["stop", *paths, "--timeout", "10"])
        stopped = capsys.readouterr()
    assert code == EXIT_OK, stopped.err
    assert "arrestato" in stopped.out
    assert lock_state(tmp_path / "data")["held"] is False
    assert not (tmp_path / "run" / "myagentd.pid").exists()
    assert main(["status", "--json", *paths]) == EXIT_NOT_RUNNING
    assert json.loads(capsys.readouterr().out)["running"] is False


def test_start_when_lock_held_reports_already_running(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("MYAGENTD_CLI_BACKEND", "process")
    paths = _paths(tmp_path, _free_port(), _free_port())
    lock = DaemonLock(tmp_path / "data")
    lock.acquire()
    try:
        assert main(["start", *paths, "--timeout", "2"]) == EXIT_OK
        assert "già in esecuzione" in capsys.readouterr().out
        assert not (tmp_path / "run" / "myagentd.pid").exists()
    finally:
        lock.release()


def test_stop_stale_pidfile_and_pid_reuse_safety(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("MYAGENTD_CLI_BACKEND", "process")
    paths = _paths(tmp_path, _free_port(), _free_port())
    run_dir = tmp_path / "run"
    run_dir.mkdir(parents=True, exist_ok=True)
    pidfile = run_dir / "myagentd.pid"

    # PID inesistente: pidfile rimosso, nessun errore.
    pidfile.write_text(json.dumps({"pid": 2_000_000}) + "\n", encoding="utf-8")
    assert main(["stop", *paths]) == EXIT_OK
    assert "non è in esecuzione" in capsys.readouterr().out
    assert not pidfile.exists()

    # PID riutilizzato (il processo di test non è myagentd): nessun segnale inviato.
    pidfile.write_text(json.dumps({"pid": os.getpid()}) + "\n", encoding="utf-8")
    assert main(["stop", *paths]) == 1
    out = capsys.readouterr()
    assert "non sembra myagentd" in out.err
    assert not pidfile.exists()


# ===================================================================== systemd (finto)
def test_systemd_backend_uses_fixed_args(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    calls: list[list[str]] = []

    class _Result:
        returncode = 0
        stdout = "LoadState=loaded\nActiveState=active\nSubState=running\nMainPID=4242\n"
        stderr = ""

    def fake_systemctl(args: list[str], *, timeout: float = 10.0) -> Any:
        calls.append(args)
        return _Result()

    monkeypatch.setenv("MYAGENTD_CLI_BACKEND", "systemd")
    monkeypatch.setattr(lifecycle, "_systemctl", fake_systemctl)
    monkeypatch.setattr(
        lifecycle,
        "_health",
        lambda settings, timeout=1.5: {"version": "0.1.0.dev0", "api_version": "v1", "uptime_s": 3},
    )
    paths = _paths(tmp_path, _free_port(), _free_port())

    assert main(["start", *paths]) == EXIT_OK
    assert ["start", lifecycle.SYSTEMD_UNIT] in calls
    assert "systemd --user" in capsys.readouterr().out

    assert main(["status", "--json", *paths]) == EXIT_OK
    report = json.loads(capsys.readouterr().out)
    assert report["backend"] == "systemd"
    assert report["running"] is True
    assert report["unit"]["unit"] == lifecycle.SYSTEMD_UNIT
    assert report["unit"]["main_pid"] == 4242
    show_call = next(call for call in calls if call and call[0] == "show" and "--value" not in call)
    assert show_call[-1] == lifecycle.SYSTEMD_UNIT
    assert all(
        arg in {"show", "start", "stop", lifecycle.SYSTEMD_UNIT} or arg.startswith("-p=")
        for call in calls
        for arg in call
    )

    assert main(["stop", *paths]) == EXIT_OK
    assert calls[-1] == ["stop", lifecycle.SYSTEMD_UNIT]
    assert "systemd --user" in capsys.readouterr().out


def test_cli_backend_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MYAGENTD_CLI_BACKEND", "process")
    assert lifecycle.cli_backend() == "process"
    monkeypatch.setenv("MYAGENTD_CLI_BACKEND", "systemd")
    assert lifecycle.cli_backend() == "systemd"
    monkeypatch.setenv("MYAGENTD_CLI_BACKEND", "strano")
    # Valore sconosciuto: torna al rilevamento automatico (bool).
    assert lifecycle.cli_backend() in ("process", "systemd")


def test_serve_command_never_uses_shell_and_forwards_paths(tmp_path: Path) -> None:
    from myagentd.core.settings import build_settings

    settings = build_settings(
        data_dir=tmp_path / "data",
        config_dir=tmp_path / "config",
        runtime_dir=tmp_path / "run",
        log_dir=tmp_path / "logs",
        vault_mode="passphrase",
        vault_passphrase=PASSPHRASE,
        operator_port=18965,
        admin_port=18966,
    )
    cmd = lifecycle._serve_command(settings, settings.resolve_paths(), passphrase_file="/tmp/pass.txt")
    assert cmd[:4] == [sys.executable, "-m", "myagentd", "serve"]
    assert "--operator-port" in cmd and "18965" in cmd
    assert cmd[-2:] == ["--passphrase-file", "/tmp/pass.txt"]
    assert isinstance(cmd, list)
