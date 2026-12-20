"""Controlli HTTP indipendenti dal framework: Host allowlist e Origin.

Regole (docs/03-security.md §10, docs/api/contract.md §1):

- l'API non usa cookie di sessione; le richieste browser con `Origin` sono
  ammesse solo se l'origine è nell'allowlist (Tauri e, in sviluppo, Vite);
- le richieste senza `Origin` (CLI, curl, TestClient, health check) sono
  ammesse se l'`Host` è consentito;
- `Host` deve corrispondere all'allowlist (`127.0.0.1`, `localhost`, `[::1]`,
  dominio tailnet configurato, wildcard `*.dominio`); il confronto ignora la
  porta e non distingue maiuscole/minuscole.
"""

from __future__ import annotations

from collections.abc import Sequence

LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1", "[::1]"})


def normalize_host(host_header: str) -> str:
    """Estrae l'host senza porta da un header `Host` (o URL host)."""

    value = host_header.strip().lower()
    if not value:
        return ""
    if value.startswith("["):
        end = value.find("]")
        if end == -1:
            return value
        return value[: end + 1]
    if value.count(":") == 1:
        name, _, port = value.partition(":")
        if port.isdigit():
            return name
    return value


def is_loopback_host(host: str) -> bool:
    """True per gli host loopback su cui il daemon può ascoltare."""

    return normalize_host(host) in LOOPBACK_HOSTS


def host_allowed(host_header: str, trusted_hosts: Sequence[str]) -> bool:
    """Verifica l'`Host` contro l'allowlist (esatti e wildcard `*.dominio`)."""

    host = normalize_host(host_header)
    if not host:
        return False
    for pattern in trusted_hosts:
        candidate = pattern.strip().lower()
        if not candidate:
            continue
        if candidate.startswith("*."):
            suffix = candidate[1:]  # ".esempio.test"
            if host.endswith(suffix) and len(host) > len(suffix):
                return True
        elif host == normalize_host(candidate):
            return True
    return False


def origin_allowed(origin: str, allowed_origins: Sequence[str]) -> bool:
    """True se l'`Origin` è esattamente in allowlist (o wildcard `*`)."""

    value = origin.strip().lower().rstrip("/")
    if not value or value == "null":
        return False
    for candidate in allowed_origins:
        item = candidate.strip().lower().rstrip("/")
        if item == "*":
            return True
        if item and value == item:
            return True
    return False


def format_host_header(host: str, port: int) -> str:
    """Compone un header Host (IPv6 tra parentesi) per test/diagnostica."""

    if ":" in host and not host.startswith("["):
        return f"[{host}]:{port}"
    return f"{host}:{port}"


__all__ = [
    "LOOPBACK_HOSTS",
    "format_host_header",
    "host_allowed",
    "is_loopback_host",
    "normalize_host",
    "origin_allowed",
]
