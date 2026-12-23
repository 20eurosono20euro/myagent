"""Validazione di base degli URL dei provider contro SSRF (B-05, docs/03-security.md §10).

Regole conservative (fail-closed):

- schema `http` o `https`; niente userinfo (`user:pass@`), query o frammenti;
- host obbligatorio; IP letterali e nomi di metadata cloud sono controllati
  localmente: link-local (169.254.0.0/16, fe80::/10), metadata, unspecified,
  multicast, reserved e CGNAT (100.64.0.0/10) sono sempre rifiutati;
- loopback letterale (`127.0.0.1`, `::1`, `localhost`) è ammesso con http o https;
- host privati (RFC1918, ULA, `.local`, `.internal`, hostname senza punto)
  richiedono `adapter_options.allow_private_endpoints=true` oppure un adapter
  locale (`ollama`, `lmstudio`);
- host pubblici richiedono **https** (mai chiavi in chiaro su Internet);
- `http` su host non loopback richiede `adapter_options.allow_insecure_http=true`.

F-16: per gli hostname si risolve il DNS (con timeout, come `validate_fetch_url`)
e si rifiutano gli host che risolvono a loopback/privato/link-local/metadata/
riservato, a meno che il provider sia locale (`ollama`, `lmstudio`, `fake`) o
`adapter_options.allow_private_endpoints=true`; link-local/metadata/riservati
sono sempre rifiutati. I nomi `localhost`/`*.localhost` restano equiparati al
loopback letterale. Se il nome **non è risolvibile** al momento della
validazione non si può decidere (fail-open documentato): la configurazione è
accettata e la connessione fallirà finché il nome non risolve; resta la stessa
finestra di DNS rebinding dichiarata per `http.fetch` (nessun pinning TLS).
I redirect non vengono seguiti (`follow_redirects=False` negli adapter).
"""

from __future__ import annotations

import ipaddress
import socket
from collections.abc import Iterable, Mapping
from concurrent.futures import ThreadPoolExecutor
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
    dns_timeout_seconds: float = 5.0,
) -> str | None:
    """Valida e normalizza il `base_url` di un provider; `ValueError` se non sicuro.

    F-16: oltre ai controlli lessicali risolve il DNS con timeout e verifica
    tutti gli indirizzi. Un timeout DNS è fail-closed; un nome non risolvibile
    (NXDOMAIN/gaierror) è fail-open documentato nel docstring del modulo.
    """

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
    resolved: list[ipaddress.IPv4Address | ipaddress.IPv6Address] = []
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
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        try:
            infos = _getaddrinfo_with_timeout(host, port, dns_timeout_seconds)
        except OSError:
            # F-16: nome non risolvibile in questo momento → fail-open dichiarato.
            infos = []
        for info in infos:
            sockaddr = info[4] if len(info) > 4 else None
            if isinstance(sockaddr, tuple) and sockaddr:
                try:
                    resolved.append(ipaddress.ip_address(str(sockaddr[0]).split("%", 1)[0]))
                except ValueError:
                    raise ValueError("indirizzo risolto non valido") from None
        for address in resolved:
            if _blocked_ip(address):
                raise ValueError("host che risolve a un indirizzo non consentito")
        if allow_private and resolved and all(address.is_loopback for address in resolved):
            # Provider locale/opt-in che risolve a loopback: equivale al loopback
            # letterale anche per la regola su http (niente chiavi in chiaro su
            # Internet). Per un provider non locale resta rifiutato sotto.
            is_loop = True
        if not allow_private and not is_loop:
            for address in resolved:
                if address.is_loopback or address.is_private:
                    raise ValueError(
                        "host che risolve a un indirizzo privato/loopback non consentito senza "
                        "adapter_options.allow_private_endpoints=true o un adapter locale"
                    )

    is_private = False
    if ip is not None:
        is_private = bool(ip.is_private) and not ip.is_loopback
    elif not is_loop:
        is_private = host.endswith((".local", ".internal", ".lan", ".home.arpa")) or "." not in host
        if any(address.is_private and not address.is_loopback for address in resolved):
            is_private = True

    if is_private and not allow_private:
        raise ValueError("endpoint privato non consentito senza adapter_options.allow_private_endpoints=true")
    if parsed.scheme == "http" and not is_loop and not allow_insecure:
        raise ValueError(
            "http non loopback richiede adapter_options.allow_insecure_http=true (preferire https)"
        )
    return candidate


def host_in_allowlist(host: str, allowlist: Iterable[str]) -> bool:
    """Match esatto o suffisso `.dominio`; niente wildcard, niente IP."""

    candidate = host.strip().lower().rstrip(".")
    if not candidate or _literal_ip(candidate) is not None:
        return False
    for raw in allowlist:
        entry = str(raw).strip().lower().rstrip(".")
        if not entry or entry.startswith("*") or "/" in entry or ":" in entry:
            continue
        if _literal_ip(entry) is not None:
            continue
        if candidate == entry or candidate.endswith("." + entry):
            return True
    return False


def _blocked_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if ip.is_loopback:
        # Il loopback è regolato dall'allowlist esplicita, non da questo blocco
        # (::1 risulta anche "reserved" in alcune versioni di Python).
        return False
    if (
        ip.is_unspecified
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_link_local
        or (ip.version == 4 and ip in _CGNAT)
    ):
        return True
    # metadata cloud: 169.254.169.254 è già link-local; fd00:ec2::254 è ULA ma va bloccato sempre.
    return str(ip) == "fd00:ec2::254"


def _getaddrinfo_with_timeout(host: str, port: int, timeout_seconds: float) -> list[Any]:
    """`getaddrinfo` con deadline (F-12): un DNS lento non blocca il worker."""

    executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="myagentd-dns")
    future = executor.submit(socket.getaddrinfo, host, port)
    try:
        return list(future.result(timeout=max(0.01, timeout_seconds)))
    except TimeoutError as exc:
        future.cancel()
        raise ValueError("risoluzione DNS scaduta (timeout)") from exc
    finally:
        executor.shutdown(wait=False, cancel_futures=True)


def validate_fetch_url(
    url: str,
    *,
    allowlist: Iterable[str] = (),
    dns_timeout_seconds: float = 5.0,
) -> tuple[str, str]:
    """Valida un URL per `http.fetch` con protezione SSRF (TOOL-05).

    - solo http/https, niente credenziali nell'URL;
    - host di metadata sempre rifiutati;
    - risolve il DNS e verifica **tutti** gli indirizzi: se uno è privato,
      loopback, link-local, CGNAT o riservato l'URL è rifiutato, a meno che
      l'host sia esplicitamente nell'allowlist;
    - host in allowlist: sono ammessi anche loopback/privati (per test e servizi
      locali esplicitamente fidati);
    - http (in chiaro) è ammesso solo per host in allowlist; per gli altri serve https.

    Ritorna `(url_normalizzato, host)`. Limite dichiarato: la risoluzione avviene
    qui e la connessione usa il nome host; resta una finestra di DNS rebinding
    tra validazione e connessione (nessun pinning TLS in v1).
    """

    raw = (url or "").strip()
    parsed = urlsplit(raw)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("URL deve usare http:// o https://")
    if parsed.username or parsed.password:
        raise ValueError("URL non può contenere credenziali (user:pass@)")
    if not parsed.hostname:
        raise ValueError("URL senza host")
    host = parsed.hostname.lower().rstrip(".")
    if host in _METADATA_HOSTS:
        raise ValueError("host di metadata cloud non consentito")
    in_allowlist = host_in_allowlist(host, allowlist)
    ip = _literal_ip(host)
    if ip is not None:
        if _blocked_ip(ip):
            raise ValueError("indirizzo IP non consentito (link-local/metadata/riservato)")
        if not in_allowlist:
            raise ValueError("URL con IP letterale non consentito senza allowlist")
    else:
        try:
            infos = _getaddrinfo_with_timeout(
                host,
                parsed.port or (443 if parsed.scheme == "https" else 80),
                dns_timeout_seconds,
            )
        except ValueError:
            raise
        except OSError as exc:
            raise ValueError(f"host non risolvibile: {type(exc).__name__}") from exc
        addresses: list[str] = []
        for info in infos:
            sockaddr = info[4]
            if isinstance(sockaddr, tuple) and sockaddr:
                addresses.append(str(sockaddr[0]))
        if not addresses:
            raise ValueError("host senza indirizzi risolti")
        for raw_ip in addresses:
            try:
                resolved = ipaddress.ip_address(raw_ip.split("%", 1)[0])
            except ValueError:
                raise ValueError("indirizzo risolto non valido") from None
            if _blocked_ip(resolved):
                raise ValueError("host che risolve a un indirizzo non consentito")
            if (resolved.is_private or resolved.is_loopback) and not in_allowlist:
                raise ValueError("host che risolve a IP privato/loopback non consentito senza allowlist")
        if parsed.scheme == "http" and not in_allowlist:
            raise ValueError("http non consentito per host non in allowlist (usare https)")
    return raw, host


__all__ = ["LOCAL_KINDS", "host_in_allowlist", "validate_fetch_url", "validate_provider_base_url"]
