"""Fixture comuni dei test di myagentd.

Ogni test usa directory temporanee (`tmp_path`) e una passphrase di prova con
parametri Argon2id ridotti per velocità. Nessun segreto reale, nessuna rete
(eccezione: il test e2e avvia il daemon su porte loopback libere).
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from myagentd.api.app import create_admin_app, create_operator_app
from myagentd.core.container import AppContainer, build_container
from myagentd.core.redaction import Redactor
from myagentd.core.settings import Settings

TEST_PASSPHRASE = "passphrase-di-test-lunga-abbastanza"
OPERATOR_BASE_URL = "http://127.0.0.1:8765"
ADMIN_BASE_URL = "http://127.0.0.1:8766"
LOOPBACK_PEER = ("127.0.0.1", 50000)


@pytest.fixture(autouse=True)
def _clean_myagentd_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Isola i test da variabili MYAGENTD_* presenti nell'ambiente reale."""

    for key in list(os.environ):
        if key.upper().startswith("MYAGENTD_"):
            monkeypatch.delenv(key, raising=False)


def make_settings(tmp_path: Path, **overrides: object) -> Settings:
    values: dict[str, object] = {
        "data_dir": tmp_path / "data",
        "config_dir": tmp_path / "config",
        "runtime_dir": tmp_path / "run",
        "log_dir": tmp_path / "logs",
        "vault_mode": "passphrase",
        "vault_passphrase": TEST_PASSPHRASE,
        "vault_argon2_time_cost": 1,
        "vault_argon2_memory_kib": 8192,
        "vault_argon2_parallelism": 1,
        "log_json": True,
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


@pytest.fixture
def test_pasphrase() -> str:
    return TEST_PASSPHRASE


@pytest.fixture
def redactor() -> Redactor:
    return Redactor()


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return make_settings(tmp_path)


@pytest.fixture
def container(settings: Settings, redactor: Redactor) -> Iterator[AppContainer]:
    built = build_container(settings, redactor=redactor, configure_logs=False)
    built.runtime.start_worker()
    try:
        yield built
    finally:
        built.close()


@pytest.fixture
def operator_app(container: AppContainer) -> FastAPI:
    return create_operator_app(container)


def idem_headers(headers: dict[str, str], key: str | None = None) -> dict[str, str]:
    """Header di autenticazione + Idempotency-Key (nuova o esplicita)."""

    return {**headers, "Idempotency-Key": key or str(uuid.uuid4())}


@pytest.fixture
def admin_app(container: AppContainer) -> FastAPI:
    return create_admin_app(container)


@pytest.fixture
def operator_client(operator_app: FastAPI) -> Iterator[TestClient]:
    with TestClient(operator_app, base_url=OPERATOR_BASE_URL, client=LOOPBACK_PEER) as client:
        yield client


@pytest.fixture
def admin_client(admin_app: FastAPI) -> Iterator[TestClient]:
    with TestClient(admin_app, base_url=ADMIN_BASE_URL, client=LOOPBACK_PEER) as client:
        yield client


__all__ = [
    "ADMIN_BASE_URL",
    "LOOPBACK_PEER",
    "OPERATOR_BASE_URL",
    "TEST_PASSPHRASE",
    "idem_headers",
    "make_settings",
]
