"""Ciclo di vita del daemon: `status`, `start`, `stop` (B-14).

Due backend, scelti in modo onesto:

- **systemd** (`MYAGENTD_CLI_BACKEND=systemd` o unità utente `myagentd.service`
  caricata da systemd --user): i comandi mappano su `systemctl --user ...` con
  argomenti fissi, mai una shell generica.
- **process** (fallback per container/test/host senza systemd --user):
  `start` avvia `python -m myagentd serve` in background con log in
  `log_dir/daemon.log` e pidfile 0600 in `runtime_dir/myagentd.pid`; `stop`
  invia SIGTERM e, se necessario, SIGKILL; `status` incrocia salute
  (`GET /api/v1/health`), lock single-writer (`core/daemon_lock.py`) e stato
  del servizio. Nessun segreto in output.
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from myagentd.core.daemon_lock import lock_state
from myagentd.core.logging import iso_z, utc_now
from myagentd.core.settings import Settings

SYSTEMD_UNIT = "myagentd.service"
PID_FILENAME = "myagentd.pid"
LOG_FILENAME = "daemon.log"
EXIT_NOT_RUNNING = 4
_READY_TIMEOUT_DEFAULT = 20.0
_STOP_TIMEOUT_DEFAULT = 15.0


# =========================================================================
# Helper
# =========================================================================
def _health_url(settings: Settings) -> str:
    return f"http://{settings.operator_host}:{settings.operator_port}/api/v1/health"


def _health(settings: Settings, *, timeout: float = 1.5) -> dict[str, Any] | None:
    """GET /health con bypass dei proxy d'ambiente (solo loopback)."""

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(_health_url(settings), timeout=timeout) as response:
            if response.status != 200:
                return None
            data = json.loads(response.read().decode("utf-8"))
            return data if isinstance(data, dict) else None
    except (OSError, ValueError, urllib.error.URLError):
        return None


def _systemctl(args: list[str], *, timeout: float = 10.0) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["systemctl", "--user", *args],
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def _systemd_unit_loaded() -> bool:
    if shutil.which("systemctl") is None:
        return False
    try:
        result = _systemctl(["show", "-p", "LoadState", "--value", SYSTEMD_UNIT], timeout=5.0)
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0 and result.stdout.strip() == "loaded"


def cli_backend() -> str:
    """`systemd` o `process`; `MYAGENTD_CLI_BACKEND` forza la scelta."""

    forced = os.environ.get("MYAGENTD_CLI_BACKEND", "").strip().lower()
    if forced in ("systemd", "process"):
        return forced
    return "systemd" if _systemd_unit_loaded() else "process"


def _pidfile(paths: Any) -> Path:
    return paths.runtime_dir / PID_FILENAME


def _logfile(paths: Any) -> Path:
    return paths.log_dir / LOG_FILENAME


def _write_pidfile(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(OSError):
        os.chmod(path.parent, 0o700)
    path.write_text(json.dumps(payload) + "\n", encoding="utf-8")
    os.chmod(path, 0o600)


def _read_pidfile(path: Path) -> dict[str, Any] | None:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if isinstance(raw, dict) and isinstance(raw.get("pid"), int):
        return raw
    if isinstance(raw, int):
        return {"pid": raw}
    return None


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    # Zombie: /proc/<pid>/stat mostra "Z" nello stato.
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
        rest = stat.rsplit(")", 1)[-1].strip()
        if rest.startswith("Z"):
            return False
    except OSError:
        pass
    return True


def _looks_like_myagentd(pid: int) -> bool:
    """Best effort su Linux: evita di colpire un PID riutilizzato."""

    try:
        raw = Path(f"/proc/{pid}/cmdline").read_bytes()
    except OSError:
        return True  # non-Linux o /proc assente: ci si fida del pidfile
    if not raw:
        return False
    return b"myagentd" in raw


def _unit_state() -> dict[str, Any] | None:
    names = ["LoadState", "ActiveState", "SubState", "MainPID"]
    try:
        result = _systemctl(["show", *[f"-p={name}" for name in names], SYSTEMD_UNIT], timeout=5.0)
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    values: dict[str, str] = {}
    for line in result.stdout.splitlines():
        key, sep, value = line.partition("=")
        if sep:
            values[key.strip()] = value.strip()
    main_pid: int | None = None
    try:
        raw_pid = int(values.get("MainPID", "0") or 0)
        main_pid = raw_pid or None
    except ValueError:
        main_pid = None
    return {
        "unit": SYSTEMD_UNIT,
        "load_state": values.get("LoadState"),
        "active_state": values.get("ActiveState"),
        "sub_state": values.get("SubState"),
        "main_pid": main_pid,
    }


def _wait_for_health(settings: Settings, *, timeout: float, proc: subprocess.Popen[Any] | None) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if _health(settings) is not None:
            return True
        if proc is not None and proc.poll() is not None:
            return False
        time.sleep(0.15)
    return False


def _wait_stopped(settings: Settings, *, timeout: float) -> bool:
    paths = settings.resolve_paths()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not lock_state(paths.data_dir)["held"] and _health(settings) is None:
            return True
        time.sleep(0.15)
    return False


def _tail(path: Path, *, lines: int = 8) -> str:
    try:
        content = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    return "\n".join(content[-lines:])


# =========================================================================
# Status
# =========================================================================
def status_report(settings: Settings) -> dict[str, Any]:
    paths = settings.resolve_paths()
    lock = lock_state(paths.data_dir)
    health = _health(settings)
    backend = cli_backend()
    unit = _unit_state() if backend == "systemd" else None
    pidfile = _pidfile(paths)
    pidfile_content = _read_pidfile(pidfile)
    pid: int | None = None
    if unit is not None and unit.get("main_pid"):
        pid = int(unit["main_pid"])
    elif pidfile_content is not None and _pid_alive(int(pidfile_content["pid"])):
        pid = int(pidfile_content["pid"])
    running = bool(health is not None or lock.get("held") or (unit or {}).get("active_state") == "active")
    return {
        "running": running,
        "backend": backend,
        "unit": unit,
        "process": {
            "pid": pid,
            "pidfile": str(pidfile),
            "pidfile_exists": pidfile.exists(),
        },
        "lock": lock,
        "health": {
            "url": _health_url(settings),
            "ok": health is not None,
            "version": health.get("version") if health else None,
            "api_version": health.get("api_version") if health else None,
            "uptime_s": health.get("uptime_s") if health else None,
        },
        "paths": {
            "data_dir": str(paths.data_dir),
            "runtime_dir": str(paths.runtime_dir),
            "log_dir": str(paths.log_dir),
        },
        "log_file": str(_logfile(paths)),
    }


def format_status(report: dict[str, Any]) -> str:
    lines: list[str] = []
    if report["running"]:
        lines.append("myagentd: in esecuzione")
    else:
        lines.append("myagentd: non in esecuzione")
    unit = report.get("unit")
    if unit:
        lines.append(
            f"  servizio: systemd --user {unit['unit']} "
            f"({unit.get('load_state') or '?'}/{unit.get('active_state') or '?'}/"
            f"{unit.get('sub_state') or '?'})"
        )
    elif report.get("backend") == "process":
        lines.append("  servizio: processo gestito dal CLI (fallback senza systemd --user)")
    health = report.get("health") or {}
    if health.get("ok"):
        lines.append(
            f"  salute: ok · versione {health.get('version')} · API {health.get('api_version')} · "
            f"uptime {health.get('uptime_s')}s · {health.get('url')}"
        )
    else:
        lines.append(f"  salute: non raggiungibile · {health.get('url')}")
    lock = report.get("lock") or {}
    lines.append(f"  lock single-writer: {'in uso' if lock.get('held') else 'libero'} · {lock.get('path')}")
    process = report.get("process") or {}
    if process.get("pid"):
        lines.append(f"  PID: {process['pid']}")
    lines.append(f"  log: {report.get('log_file')}")
    return "\n".join(lines)


# =========================================================================
# Start / stop
# =========================================================================
def _serve_command(settings: Settings, paths: Any, *, passphrase_file: str | None = None) -> list[str]:
    cmd = [
        sys.executable,
        "-m",
        "myagentd",
        "serve",
        "--data-dir",
        str(paths.data_dir),
        "--config-dir",
        str(paths.config_dir),
        "--runtime-dir",
        str(paths.runtime_dir),
        "--log-dir",
        str(paths.log_dir),
        "--operator-host",
        settings.operator_host,
        "--operator-port",
        str(settings.operator_port),
        "--admin-host",
        settings.admin_host,
        "--admin-port",
        str(settings.admin_port),
        "--vault-mode",
        settings.vault_mode,
    ]
    if settings.db_path is not None:
        cmd.extend(["--db-path", str(settings.db_path)])
    if not settings.admin_enabled:
        cmd.append("--no-admin")
    if passphrase_file is not None:
        cmd.extend(["--passphrase-file", passphrase_file])
    return cmd


def start_daemon(
    settings: Settings, *, timeout: float = _READY_TIMEOUT_DEFAULT, passphrase_file: str | None = None
) -> tuple[int, str]:
    """Avvia il daemon; ritorna `(exit_code, messaggio)`."""

    paths = settings.resolve_paths()
    backend = cli_backend()
    if backend == "systemd":
        try:
            result = _systemctl(["start", SYSTEMD_UNIT], timeout=timeout)
        except (OSError, subprocess.SubprocessError) as exc:
            return 1, f"errore nell'avvio via systemd --user: {exc}"
        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "").strip().splitlines()
            return 1, "avvio via systemd --user fallito" + (f": {detail[-1]}" if detail else "")
        if not _wait_for_health(settings, timeout=timeout, proc=None):
            return 1, f"systemctl --user start eseguito ma {_health_url(settings)} non risponde"
        report = status_report(settings)
        pid = (report.get("process") or {}).get("pid")
        return 0, "myagentd avviato via systemd --user" + (f" (PID {pid})" if pid else "")

    lock = lock_state(paths.data_dir)
    if lock.get("held") or _health(settings) is not None:
        return 0, "myagentd è già in esecuzione"
    pidfile = _pidfile(paths)
    existing = _read_pidfile(pidfile)
    if existing is not None and not _pid_alive(int(existing["pid"])):
        pidfile.unlink(missing_ok=True)
    paths.log_dir.mkdir(parents=True, exist_ok=True)
    log_path = _logfile(paths)
    cmd = _serve_command(settings, paths, passphrase_file=passphrase_file)
    with open(log_path, "ab") as log_handle:
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=log_handle,
            stderr=subprocess.STDOUT,
            start_new_session=True,
            close_fds=True,
        )
    _write_pidfile(
        pidfile,
        {
            "pid": proc.pid,
            "started_at": iso_z(utc_now()),
            "operator": f"{settings.operator_host}:{settings.operator_port}",
            "log_file": str(log_path),
        },
    )
    if _wait_for_health(settings, timeout=timeout, proc=proc):
        return 0, f"myagentd avviato (PID {proc.pid}); log: {log_path}"
    # Avvio fallito: non lasciare processi o pidfile orfani.
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
    pidfile.unlink(missing_ok=True)
    tail = _tail(log_path)
    message = f"avvio di myagentd fallito (exit {proc.returncode}); log: {log_path}"
    if tail:
        message += f"\n{tail}"
    return 1, message


def stop_daemon(settings: Settings, *, timeout: float = _STOP_TIMEOUT_DEFAULT) -> tuple[int, str]:
    """Arresta il daemon (SIGTERM cooperativo); ritorna `(exit_code, messaggio)`."""

    paths = settings.resolve_paths()
    backend = cli_backend()
    if backend == "systemd":
        try:
            result = _systemctl(["stop", SYSTEMD_UNIT], timeout=timeout)
        except (OSError, subprocess.SubprocessError) as exc:
            return 1, f"errore nell'arresto via systemd --user: {exc}"
        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "").strip().splitlines()
            return 1, "arresto via systemd --user fallito" + (f": {detail[-1]}" if detail else "")
        _wait_stopped(settings, timeout=timeout)
        return 0, "myagentd arrestato via systemd --user"

    pidfile = _pidfile(paths)
    entry = _read_pidfile(pidfile)
    if entry is None:
        if _health(settings) is not None or lock_state(paths.data_dir).get("held"):
            return 1, (
                "myagentd risulta attivo ma non esiste un pidfile gestito dal CLI "
                f"({pidfile}); arrestalo manualmente o via systemd --user."
            )
        return 0, "myagentd non è in esecuzione"
    pid = int(entry["pid"])
    if not _pid_alive(pid):
        pidfile.unlink(missing_ok=True)
        return 0, f"myagentd non è in esecuzione (pidfile obsoleto rimosso, PID {pid})"
    if not _looks_like_myagentd(pid):
        pidfile.unlink(missing_ok=True)
        return 1, (
            f"il PID {pid} del pidfile non sembra myagentd (PID riutilizzato?); pidfile rimosso, "
            "nessun segnale inviato."
        )
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        pidfile.unlink(missing_ok=True)
        return 0, "myagentd non è in esecuzione (terminato poco fa)"
    except OSError as exc:
        return 1, f"impossibile inviare SIGTERM a {pid}: {exc}"
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not _pid_alive(pid) and not lock_state(paths.data_dir).get("held"):
            pidfile.unlink(missing_ok=True)
            return 0, f"myagentd arrestato (PID {pid})"
        time.sleep(0.15)
    with contextlib.suppress(ProcessLookupError):
        os.kill(pid, signal.SIGKILL)
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline and _pid_alive(pid):
        time.sleep(0.1)
    pidfile.unlink(missing_ok=True)
    if _pid_alive(pid):
        return 1, f"myagentd (PID {pid}) non è terminato nemmeno dopo SIGKILL"
    return 0, f"myagentd forzato a terminare con SIGKILL (PID {pid})"


__all__ = [
    "EXIT_NOT_RUNNING",
    "SYSTEMD_UNIT",
    "cli_backend",
    "format_status",
    "start_daemon",
    "status_report",
    "stop_daemon",
]
