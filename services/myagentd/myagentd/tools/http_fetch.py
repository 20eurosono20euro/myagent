"""Tool `http.fetch` (TOOL-05, classe R3): scarica una risorsa esterna in modo controllato.

Regole di sicurezza (docs/03-security.md §8.3):

- solo GET/HEAD, mai POST/PUT/DELETE; nessun header arbitrario, cookie o
  credenziale inviata;
- validazione SSRF con risoluzione DNS e blocco di loopback/privati/link-local/
  metadata/CGNAT, salvo host esplicitamente in allowlist;
- redirect non seguiti (`follow_redirects=False`); un 3xx viene restituito
  senza seguirlo;
- timeout e limite di byte configurabili; contenuto troncato con flag;
- il contenuto scaricato è **contenuto non fidato**: il runtime lo marca
  `provenance=untrusted`; non diventa mai un'istruzione di sistema;
- nessun contenuto, header o query finisce in audit/log: solo host, status e
  dimensione.
"""

from __future__ import annotations

import re
import time
from collections.abc import Mapping
from typing import Any

import httpx

from myagentd.core.netguard import validate_fetch_url
from myagentd.tools.registry import ToolContext, ToolError, ToolResult

_CHARSET_RE = re.compile(r"charset=([A-Za-z0-9._-]+)", re.IGNORECASE)
_MAX_ALLOWED_BYTES = 1024 * 1024
_MAX_ALLOWED_TIMEOUT = 60
_USER_AGENT = "myagentd/0.1 (+local-first; http.fetch)"


class _HttpDeadlineExceeded(Exception):
    """Segnale interno: la deadline totale della richiesta è scaduta (F-12)."""


def _bounded_int(raw: Any, *, default: int, minimum: int, maximum: int, field: str) -> int:
    if raw is None:
        return default
    if isinstance(raw, bool) or not isinstance(raw, int):
        raise ToolError(f"`{field}` deve essere un intero tra {minimum} e {maximum}.")
    if raw < minimum or raw > maximum:
        raise ToolError(f"`{field}` deve essere tra {minimum} e {maximum}.")
    return raw


def tool_http_fetch(args: Mapping[str, Any], ctx: ToolContext) -> ToolResult:
    url = args.get("url")
    if not isinstance(url, str) or not url.strip():
        raise ToolError("`url` obbligatorio (stringa http:// o https://).")
    method = args.get("method", "GET")
    if method not in ("GET", "HEAD"):
        raise ToolError("`method` ammesso: GET o HEAD.")
    max_bytes = _bounded_int(
        args.get("max_bytes"),
        default=min(ctx.http_max_bytes, _MAX_ALLOWED_BYTES),
        minimum=1,
        maximum=_MAX_ALLOWED_BYTES,
        field="max_bytes",
    )
    timeout_seconds = _bounded_int(
        args.get("timeout_seconds"),
        default=min(ctx.http_timeout_seconds, _MAX_ALLOWED_TIMEOUT),
        minimum=1,
        maximum=_MAX_ALLOWED_TIMEOUT,
        field="timeout_seconds",
    )
    started = time.monotonic()
    deadline = started + timeout_seconds
    try:
        # F-12: la deadline totale copre anche la risoluzione DNS (timeout
        # limitato al tempo restante, con tetto di 5s).
        dns_budget = max(0.05, min(5.0, deadline - time.monotonic()))
        normalized, host = validate_fetch_url(
            url,
            allowlist=ctx.http_allowlist | ctx.http_approved_hosts,
            dns_timeout_seconds=dns_budget,
        )
    except ValueError as exc:
        raise ToolError(f"URL non consentito: {exc}") from exc

    remaining = deadline - time.monotonic()
    if remaining <= 0:
        return ToolResult(
            ok=False,
            error="timeout della richiesta HTTP",
            metadata={"http_host": host, "http_status": None, "http_bytes": 0},
        )
    headers = {"User-Agent": _USER_AGENT, "Accept": "*/*"}
    client_kwargs: dict[str, Any] = {
        "timeout": httpx.Timeout(max(0.1, remaining)),
        "follow_redirects": False,
        "trust_env": False,
    }
    if ctx.http_transport is not None:
        client_kwargs["transport"] = ctx.http_transport
    try:
        with (
            httpx.Client(**client_kwargs) as client,
            client.stream(method, normalized, headers=headers) as response,
        ):
            status = response.status_code
            content_type = response.headers.get("content-type", "")
            raw = b""
            truncated = False
            if method != "HEAD":
                for chunk in response.iter_bytes():
                    # Deadline totale: un server a goccia lenta non può tenere
                    # occupato il worker oltre `timeout_seconds`.
                    if time.monotonic() > deadline:
                        raise _HttpDeadlineExceeded
                    if not chunk:
                        continue
                    remaining = max_bytes - len(raw)
                    if remaining <= 0:
                        truncated = True
                        break
                    if len(chunk) > remaining:
                        raw += chunk[:remaining]
                        truncated = True
                        break
                    raw += chunk
    except _HttpDeadlineExceeded:
        return ToolResult(
            ok=False,
            error="timeout della richiesta HTTP",
            metadata={"http_host": host, "http_status": None, "http_bytes": 0},
        )
    except httpx.TimeoutException:
        return ToolResult(
            ok=False,
            error="timeout della richiesta HTTP",
            metadata={"http_host": host, "http_status": None, "http_bytes": 0},
        )
    except httpx.HTTPError as exc:
        return ToolResult(
            ok=False,
            error=f"errore di rete: {type(exc).__name__}",
            metadata={"http_host": host, "http_status": None, "http_bytes": 0},
        )

    charset = "utf-8"
    match = _CHARSET_RE.search(content_type)
    if match:
        charset = match.group(1)
    try:
        text = raw.decode(charset, errors="replace")
    except LookupError:
        text = raw.decode("utf-8", errors="replace")

    metadata: dict[str, Any] = {
        "http_host": host,
        "http_status": status,
        "http_bytes": len(raw),
        "content_type": content_type[:200] or None,
        "redirect_not_followed": bool(300 <= status < 400),
        "untrusted": True,
    }
    return ToolResult(ok=True, output=text, truncated=truncated, metadata=metadata)


__all__ = ["tool_http_fetch"]
