"""Avvio dei due listener (operatore + admin) nello stesso processo.

Uvicorn viene eseguito in un thread per listener: `capture_signals` di uvicorn
installa handler solo nel thread principale, quindi i due server non si
sovrascrivono i signal handler; il thread principale installa SIGINT/SIGTERM e
richiede lo shutdown cooperativo di entrambi.

- listener operatore: `settings.operator_host:operator_port` (default
  127.0.0.1:8765), raggiungibile in remoto solo via Tailscale Serve / proxy TLS;
- listener admin: `settings.admin_host:admin_port` (default 127.0.0.1:8766),
  solo loopback, disattivabile con `admin_enabled=false` (ADR-0012).
"""

from __future__ import annotations

import contextlib
import signal
import threading
import time
from types import FrameType
from typing import Any

import uvicorn

from myagentd.api.app import create_admin_app, create_operator_app
from myagentd.core.container import AppContainer
from myagentd.core.daemon_lock import DaemonLock, DaemonLockError
from myagentd.core.logging import get_logger
from myagentd.core.paths import ensure_directories
from myagentd.core.settings import Settings


def _make_server(app: object, *, host: str, port: int) -> uvicorn.Server:
    config = uvicorn.Config(
        app,  # type: ignore[arg-type]
        host=host,
        port=port,
        log_config=None,  # usa il logging strutturato di myagentd
        access_log=False,
        server_header=False,
        proxy_headers=False,  # Host allowlist esplicita, niente fiducia in X-Forwarded-*
        lifespan="off",
    )
    return uvicorn.Server(config)


def build_servers(container: AppContainer) -> list[uvicorn.Server]:
    """Crea i server uvicorn per i listener abilitati (senza avviarli)."""

    settings = container.settings
    servers = [
        _make_server(
            create_operator_app(container),
            host=settings.operator_host,
            port=settings.operator_port,
        )
    ]
    if settings.admin_enabled:
        servers.append(
            _make_server(
                create_admin_app(container),
                host=settings.admin_host,
                port=settings.admin_port,
            )
        )
    return servers


def serve(
    settings: Settings,
    *,
    container: AppContainer | None = None,
    max_wait_seconds: float = 15.0,
) -> int:
    """Avvia i listener e blocca fino a SIGINT/SIGTERM; ritorna l'exit code."""

    log = get_logger("myagentd.serve")
    paths = ensure_directories(settings.resolve_paths())
    # Single writer (B-14): il lock va preso prima di aprire DB e listener.
    lock = DaemonLock(paths.data_dir)
    try:
        lock.acquire()
    except DaemonLockError as exc:
        log.error("avvio rifiutato: data directory già in uso", path=str(exc.path), pid=exc.pid)
        raise
    try:
        return _serve_locked(settings, container=container, max_wait_seconds=max_wait_seconds)
    finally:
        lock.release()


def _serve_locked(
    settings: Settings,
    *,
    container: AppContainer | None = None,
    max_wait_seconds: float = 15.0,
) -> int:
    log = get_logger("myagentd.serve")
    if container is None:
        from myagentd.core.container import build_container

        container = build_container(settings)
    servers = build_servers(container)
    results: list[int] = [0] * len(servers)

    def _run(index: int, server: uvicorn.Server) -> None:
        try:
            server.run()
        except SystemExit as exc:  # bind fallito, ecc.
            results[index] = int(exc.code or 1)
        except Exception:
            get_logger("myagentd.serve").exception("server terminato con errore", server=str(index))
            results[index] = 1

    threads = [
        threading.Thread(target=_run, args=(index, server), name=f"myagentd-listener-{index}", daemon=True)
        for index, server in enumerate(servers)
    ]
    stop_requested = threading.Event()

    def _handle_signal(signum: int, frame: FrameType | None) -> None:
        if not stop_requested.is_set():
            stop_requested.set()
            log.info("segnale ricevuto: arresto richiesto", signal=signum)
        for server in servers:
            server.should_exit = True

    previous_handlers: dict[signal.Signals, Any] = {}
    for sig in (signal.SIGINT, signal.SIGTERM):
        # Avvio da thread non principale (test): nessun handler di segnale.
        with contextlib.suppress(ValueError, OSError):
            previous_handlers[sig] = signal.signal(sig, _handle_signal)

    container.runtime.start_worker()
    log.info(
        "listener in avvio",
        operator=f"{settings.operator_host}:{settings.operator_port}",
        admin=f"{settings.admin_host}:{settings.admin_port}" if settings.admin_enabled else "disabled",
        vault_state=str(container.vault.status.state),
    )
    for thread in threads:
        thread.start()

    exit_code = 0
    try:
        while any(thread.is_alive() for thread in threads):
            time.sleep(0.2)
            # Se un listener termina (errore di bind, crash), ferma anche gli altri.
            if any(not thread.is_alive() for thread in threads):
                for server in servers:
                    server.should_exit = True
                break
        deadline = time.monotonic() + max_wait_seconds
        for thread in threads:
            remaining = max(0.0, deadline - time.monotonic())
            thread.join(timeout=remaining)
    except KeyboardInterrupt:  # pragma: no cover - dipende dal terminale
        for server in servers:
            server.should_exit = True
    finally:
        for server in servers:
            server.should_exit = True
        for sig, handler in previous_handlers.items():
            with contextlib.suppress(ValueError, OSError):
                signal.signal(sig, handler)
        container.close()

    exit_code = next((code for code in results if code), 0)
    log.info("listener arrestati", exit_code=exit_code)
    return exit_code


__all__ = ["build_servers", "serve"]
