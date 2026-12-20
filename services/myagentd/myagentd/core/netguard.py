"""Validazione di base degli URL dei provider contro SSRF (B-05, docs/03-security.md §10).

Regole conservative (fail-closed):

- schema `http` o `https`; niente userinfo (`user:pass@`), query o frammenti;
- host obbligatorio; IP letterali e nomi di metadata cloud sono controllati
  localmente: link-local (169.254.0.0/16, fe80::/10), metadata, unspecified,
  multicast, reserved e CGNAT (100.64.0.0/10) sono sempre rifiutati;
- loopback (`127.0.0.1`, `::1`, `localhost`) è ammesso con http o https;
- host privati (RFC1918, ULA, `.local`, `.internal`, hostname senza punto)
  richiedono `adapter_options.allow_private_endpoints=true` oppure un adapter
  locale (`ollama`, `lmstudio`);
- host pubblici richiedono **https** (mai chiavi in chiaro su Internet);
- `http` su host non loopback richiede `adapter_options.allow_insecure_http=true`.

Limite dichiarato: non si risolve il DNS qui (niente lookup di rete nella
validazione); la protezione da DNS rebinding/redirect è completata in B-10 con
il resolver/pinning al momento della connessione. I redirect non vengono seguiti
(`follow_redirects=False` negli adapter).
"""

from __future__ import annotations

import ipaddress
from collections.abc import Mapping
from typing import Any
from urllib.parse import urlsplit

LOCAL_KINDS = frozenset({"ollama", "lmstudio", "fake"})
_METADATA_HOSTS = frozenset(
    {
        "metadata",
        "metadata.google.internal",
        "metadata.google.internal.",
        "instance-data",
        "169.254.169.254",
        "fd00:ec2::254",
    }
)
_CGNAT = ipaddress.ip_network("100.64.0.0/10")


def _is_loopback_name(host: str) -> bool:
    return host in {"127.0.0.1", "::1", "localhost", "[::1]"}


def _literal_ip(host: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    candidate = host.strip("[]")
    try:
        return ipaddress.ip_address(candidate)
    except ValueError:
        return None


def validate_provider_base_url(
    kind: str,
    base_url: str | None,
    adapter_options: Mapping[str, Any],
    *,
    default_base_url: str | None = None,
) -> str | None:
    """Valida e normalizza il `base_url` di un provider; `ValueError` se non sicuro."""

    if kind == "fake":
        if base_url:
            raise ValueError("l'adapter `fake` non usa base_url")
        return None

    candidate = (base_url or default_base_url or "").strip().rstrip("/")
    if not candidate:
        raise ValueError(f"base_url obbligatorio per il provider di tipo `{kind}`")

    parsed = urlsplit(candidate)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("base_url deve usare http:// o https://")
    if parsed.username or parsed.password:
        raise ValueError("base_url non può contenere credenziali (user:pass@)")
    if parsed.query or parsed.fragment:
        raise ValueError("base_url non può contenere query o frammenti")
    if not parsed.hostname:
        raise ValueError("base_url senza host")
    host = parsed.hostname.lower()

    allow_private = bool(adapter_options.get("allow_private_endpoints")) or kind in LOCAL_KINDS
    allow_insecure = bool(adapter_options.get("allow_insecure_http"))

    if host in _METADATA_HOSTS:
        raise ValueError("host di metadata cloud non consentito")
    ip = _literal_ip(host)
    if ip is not None:
        if (
            ip.is_unspecified
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_link_local
            or (ip.version == 4 and ip in _CGNAT)
        ):
            raise ValueError("indirizzo IP non consentito (link-local/metadata/riservato)")
        is_loop = ip.is_loopback
    else:
        if host.endswith("."):
            host = host[:-1]
        is_loop = host == "localhost" or host.endswith(".localhost")
        is_private_name = host.endswith((".local", ".internal", ".lan", ".home.arpa")) or "." not in host
        if not is_loop and is_private_name and not allow_private:
            raise ValueError("host privato non consentito senza adapter_options.allow_private_endpoints=true")
        is_loop = is_loop or False

    is_private = False
    if ip is not None:
        is_private = bool(ip.is_private) and not ip.is_loopback
    elif not is_loop:
        is_private = host.endswith((".local", ".internal", ".lan", ".home.arpa")) or "." not in host

    if is_private and not allow_private:
        raise ValueError("endpoint privato non consentito senza adapter_options.allow_private_endpoints=true")
    if parsed.scheme == "http" and not is_loop and not allow_insecure:
        raise ValueError(
            "http non loopback richiede adapter_options.allow_insecure_http=true (preferire https)"
        )
    return candidate


__all__ = ["LOCAL_KINDS", "validate_provider_base_url"]
