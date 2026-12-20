"""Test end-to-end: processo `myagentd serve` reale con due listener loopback."""

from __future__ import annotations

import json
import os
import signal
import socket
import stat
import subprocess
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import httpx
import pytest
from myagentd.db.migrate import head_revision

MODULE_DIR = Path(__file__).resolve().parents[1]
PASSPHRASE = "passphrase-e2e-lunga-abbastanza"
SECRET = "sk-e2e-segreto-0123456789abcdef"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _clean_env() -> dict[str, str]:
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith("MYAGENTD_")}
    env["PYTHONUNBUFFERED"] = "1"
    return env


def _write_passphrase(tmp_path: Path, value: str = PASSPHRASE) -> Path:
    tmp_path.mkdir(parents=True, exist_ok=True)
    path = tmp_path / "passphrase.txt"
    path.write_text(value, encoding="utf-8")
    path.chmod(0o600)
    return path


def _serve_args(tmp_path: Path, *, operator_port: int, admin_port: int, passphrase_file: Path) -> list[str]:
    return [
        sys.executable,
        "-m",
        "myagentd",
        "serve",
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
        "--vault-mode",
        "passphrase",
        "--passphrase-file",
        str(passphrase_file),
        "--log-level",
        "INFO",
    ]


def _wait_health(url: str, proc: subprocess.Popen[str], timeout: float = 30.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    last_error: Exception | None = None
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            stdout, stderr = proc.communicate(timeout=5)
            raise AssertionError(
                f"myagentd è terminato prima di rispondere (code={proc.returncode})\n"
                f"stdout={stdout}\nstderr={stderr}"
            )
        try:
            response = httpx.get(url, timeout=2.0)
            if response.status_code == 200:
                return {
                    "status": response.status_code,
                    "body": response.json(),
                    "headers": dict(response.headers),
                }
        except httpx.HTTPError as exc:  # listener non ancora pronto
            last_error = exc
        time.sleep(0.15)
    raise AssertionError(f"timeout in attesa di {url}: {last_error}")


@contextmanager
def _running(args: list[str]) -> Iterator[subprocess.Popen[str]]:
    proc = subprocess.Popen(
        args,
        cwd=str(MODULE_DIR),
        env=_clean_env(),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        yield proc
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)


@pytest.mark.e2e
def test_serve_two_listeners_health_shutdown_and_logs(tmp_path: Path) -> None:
    operator_port = _free_port()
    admin_port = _free_port()
    assert operator_port != admin_port
    passphrase_file = _write_passphrase(tmp_path)

    args = _serve_args(
        tmp_path, operator_port=operator_port, admin_port=admin_port, passphrase_file=passphrase_file
    )
    with _running(args) as proc:
        operator_health = _wait_health(f"http://127.0.0.1:{operator_port}/api/v1/health", proc)
        admin_health = _wait_health(f"http://127.0.0.1:{admin_port}/api/v1/health", proc)

        for health in (operator_health, admin_health):
            body = health["body"]
            assert body["status"] == "ok"
            assert body["api_version"] == "v1"
            assert health["headers"]["x-request-id"].startswith("tr_")

        # Host non consentito sull'admin listener (es. nome tailnet) → 400 Problem
        denied = httpx.get(
            f"http://127.0.0.1:{admin_port}/api/v1/health",
            headers={"Host": "fedora.tailnet.ts.net"},
            timeout=5.0,
        )
        assert denied.status_code == 400
        assert denied.headers["content-type"].startswith("application/problem+json")
        assert denied.json()["code"] == "forbidden"

        # Rotta inesistente → 404 Problem Details con trace_id = X-Request-Id
        missing = httpx.get(f"http://127.0.0.1:{operator_port}/api/v1/nope", timeout=5.0)
        assert missing.status_code == 404
        assert missing.json()["code"] == "not_found"
        assert missing.json()["trace_id"] == missing.headers["x-request-id"]

        # Origin non consentita → 403
        bad_origin = httpx.get(
            f"http://127.0.0.1:{operator_port}/api/v1/health",
            headers={"Origin": "https://evil.example"},
            timeout=5.0,
        )
        assert bad_origin.status_code == 403
        assert bad_origin.json()["code"] == "forbidden"

        # File sensibili con permessi privati e senza segreti in chiaro
        db_path = tmp_path / "data" / "myagentd.sqlite3"
        vault_path = tmp_path / "data" / "vault.json"
        log_path = tmp_path / "logs" / "myagentd.log"
        for path in (db_path, vault_path, log_path):
            assert path.exists(), path
            assert stat.S_IMODE(path.stat().st_mode) == 0o600, path
        for path in (vault_path, log_path):
            text = path.read_text(encoding="utf-8")
            assert PASSPHRASE not in text
            assert SECRET not in text

        # Arresto cooperativo con SIGTERM
        proc.send_signal(signal.SIGTERM)
        stdout, stderr = proc.communicate(timeout=20)
        assert proc.returncode == 0, f"stdout={stdout}\nstderr={stderr}"
        assert PASSPHRASE not in stdout + stderr
        log_lines = [json.loads(line) for line in stderr.splitlines() if line.strip().startswith("{")]
        messages = [str(entry.get("msg", "")) for entry in log_lines]
        assert any("listener in avvio" in message for message in messages)
        assert any("listener arrestati" in message for message in messages)
        file_lines = [
            json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines() if line.strip()
        ]
        assert any(entry.get("level") == "INFO" for entry in file_lines)

    # `doctor` sull'installazione appena creata
    doctor = subprocess.run(
        [sys.executable, "-m", "myagentd", "doctor", "--data-dir", str(tmp_path / "data")],
        cwd=str(MODULE_DIR),
        env=_clean_env(),
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert doctor.returncode == 0, doctor.stderr
    report = json.loads(doctor.stdout)
    assert report["ok"] is True
    assert report["database"]["revision"] == head_revision()
    assert report["vault"]["provider"] == "passphrase"
    assert PASSPHRASE not in doctor.stdout

    # Passphrase sbagliata: il daemon rifiuta di partire con codice 1 e messaggio chiaro
    wrong_pass = _write_passphrase(tmp_path / "wrong", "passphrase-sbagliata-di-sicuro")
    wrong_args = _serve_args(
        tmp_path, operator_port=_free_port(), admin_port=_free_port(), passphrase_file=wrong_pass
    )
    wrong = subprocess.run(
        wrong_args, cwd=str(MODULE_DIR), env=_clean_env(), capture_output=True, text=True, timeout=30
    )
    assert wrong.returncode == 1
    assert "passphrase del vault errata" in wrong.stderr
    assert "Traceback" not in wrong.stderr


@pytest.mark.e2e
def test_serve_rejects_public_bind(tmp_path: Path) -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "myagentd", "serve", "--admin-host", "0.0.0.0"],
        cwd=str(MODULE_DIR),
        env=_clean_env(),
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 2
    assert "loopback" in proc.stderr
    assert "Traceback" not in proc.stderr


@pytest.mark.e2e
def test_serve_bind_failure_exits_nonzero_and_stops_other_listener(tmp_path: Path) -> None:
    # Occupa la porta operatore con un socket in ascolto
    blocker = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    blocker.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    blocker.bind(("127.0.0.1", 0))
    blocker.listen(1)
    occupied_port = int(blocker.getsockname()[1])
    admin_port = _free_port()
    passphrase_file = _write_passphrase(tmp_path)
    try:
        args = _serve_args(
            tmp_path, operator_port=occupied_port, admin_port=admin_port, passphrase_file=passphrase_file
        )
        proc = subprocess.run(
            args, cwd=str(MODULE_DIR), env=_clean_env(), capture_output=True, text=True, timeout=30
        )
        assert proc.returncode != 0
        assert "Traceback" not in proc.stderr
        # L'altro listener non è rimasto in ascolto
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.settimeout(1.0)
            assert probe.connect_ex(("127.0.0.1", admin_port)) != 0
    finally:
        blocker.close()


@pytest.mark.e2e
def test_serve_auth_bootstrap_and_audience_e2e(tmp_path: Path) -> None:
    """Flusso reale: bootstrap dal file runtime, token, /status, audience, riavvio."""

    operator_port = _free_port()
    admin_port = _free_port()
    passphrase_file = _write_passphrase(tmp_path)
    args = _serve_args(
        tmp_path, operator_port=operator_port, admin_port=admin_port, passphrase_file=passphrase_file
    )
    runtime_dir = tmp_path / "run"
    bootstrap_file = runtime_dir / "bootstrap.json"

    with _running(args) as proc:
        _wait_health(f"http://127.0.0.1:{operator_port}/api/v1/health", proc)
        _wait_health(f"http://127.0.0.1:{admin_port}/api/v1/health", proc)

        # Il segreto di bootstrap è nel runtime dir con permessi 0600
        assert bootstrap_file.exists()
        assert stat.S_IMODE(bootstrap_file.stat().st_mode) == 0o600
        token_cmd = subprocess.run(
            [sys.executable, "-m", "myagentd", "bootstrap-token", "--runtime-dir", str(runtime_dir)],
            cwd=str(MODULE_DIR),
            env=_clean_env(),
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert token_cmd.returncode == 0, token_cmd.stderr
        secret = token_cmd.stdout.strip()
        assert secret.startswith("bts_")

        # Sul listener operatore le route admin non esistono (404)
        for path in ("/api/v1/auth/bootstrap", "/api/v1/auth/pairing/start", "/api/v1/devices"):
            assert httpx.get(f"http://127.0.0.1:{operator_port}{path}", timeout=5.0).status_code == 404

        # Senza token /status e /openapi.json sono 401
        assert httpx.get(f"http://127.0.0.1:{operator_port}/api/v1/status", timeout=5.0).status_code == 401
        assert (
            httpx.get(f"http://127.0.0.1:{operator_port}/api/v1/openapi.json", timeout=5.0).status_code == 401
        )

        # Bootstrap locale sull'admin listener
        bootstrap = httpx.post(
            f"http://127.0.0.1:{admin_port}/api/v1/auth/bootstrap",
            json={
                "bootstrap_secret": secret,
                "device": {"name": "e2e-desktop", "platform": "linux", "app_version": "0.1.0"},
            },
            headers={"Idempotency-Key": "e2e-bootstrap"},
            timeout=10.0,
        )
        assert bootstrap.status_code == 200, bootstrap.text
        tokens = bootstrap.json()
        auth_headers = {"Authorization": f"Bearer {tokens['access_token']}"}
        assert not bootstrap_file.exists()

        # Token admin sul listener operatore: audience operator
        me = httpx.get(f"http://127.0.0.1:{operator_port}/api/v1/auth/me", headers=auth_headers, timeout=5.0)
        assert me.status_code == 200
        assert me.json()["audience"] == "operator"
        assert "admin" in me.json()["scopes"]

        # /status e /openapi.json autenticati
        status = httpx.get(
            f"http://127.0.0.1:{operator_port}/api/v1/status", headers=auth_headers, timeout=5.0
        )
        assert status.status_code == 200
        assert status.json()["database"]["ok"] is True
        openapi = httpx.get(
            f"http://127.0.0.1:{operator_port}/api/v1/openapi.json", headers=auth_headers, timeout=10.0
        )
        assert openapi.status_code == 200
        contract_paths = openapi.json()["paths"]
        assert openapi.json()["openapi"].startswith("3.1")
        assert "/auth/pairing/complete" in contract_paths
        assert "/auth/bootstrap" in contract_paths
        assert "/health" in contract_paths

        # Avvio pairing dall'admin listener
        start = httpx.post(
            f"http://127.0.0.1:{admin_port}/api/v1/auth/pairing/start",
            json={"ttl_seconds": 120, "label": "e2e-telefono"},
            headers={**auth_headers, "Idempotency-Key": "e2e-start"},
            timeout=10.0,
        )
        assert start.status_code == 201, start.text
        assert start.json()["qr_payload"]["v"] == 1
        assert (
            httpx.get(
                f"http://127.0.0.1:{admin_port}/api/v1/devices", headers=auth_headers, timeout=5.0
            ).json()["items"][0]["current"]
            is True
        )

        proc.send_signal(signal.SIGTERM)
        stdout, stderr = proc.communicate(timeout=20)
        assert proc.returncode == 0, f"stdout={stdout}\nstderr={stderr}"

    # Riavvio: esistono dispositivi → nessun nuovo segreto di bootstrap
    assert not bootstrap_file.exists()
    with _running(args) as proc2:
        _wait_health(f"http://127.0.0.1:{operator_port}/api/v1/health", proc2)
        _wait_health(f"http://127.0.0.1:{admin_port}/api/v1/health", proc2)
        assert not bootstrap_file.exists()
        cmd = subprocess.run(
            [sys.executable, "-m", "myagentd", "bootstrap-token", "--runtime-dir", str(runtime_dir)],
            cwd=str(MODULE_DIR),
            env=_clean_env(),
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert cmd.returncode == 1
        again = httpx.post(
            f"http://127.0.0.1:{admin_port}/api/v1/auth/bootstrap",
            json={"bootstrap_secret": "bts_qualsiasi"},
            timeout=10.0,
        )
        assert again.status_code == 409
        # Il token emesso prima del riavvio resta valido (sessione persistita in DB)
        me_again = httpx.get(
            f"http://127.0.0.1:{operator_port}/api/v1/auth/me", headers=auth_headers, timeout=5.0
        )
        assert me_again.status_code == 200
        proc2.send_signal(signal.SIGTERM)
        proc2.communicate(timeout=20)
