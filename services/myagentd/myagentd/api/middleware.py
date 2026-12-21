"""Middleware ASGI: Host/Origin allowlist, trace_id, header di sicurezza, CORS minimale,
limite del corpo delle richieste.

È un middleware ASGI puro (non `BaseHTTPMiddleware`) per non interferire con lo
streaming SSE. Ordine dei controlli:

1. `Host` deve essere nell'allowlist → altrimenti 400 `forbidden`;
2. `Origin`, se presente, deve essere nell'allowlist → altrimenti 403
   `forbidden`; se consentita, si aggiungono gli header CORS e si risponde ai
   preflight `OPTIONS`;
3. viene assegnato un `trace_id` (riusa `X-Request-Id` se ha forma sicura),
   salvato in `request.state.trace_id` e nel contextvar del logging;
4. il corpo della richiesta non supera `max_body_bytes` (se configurato):
   `Content-Length` dichiarato troppo grande oppure body chunked che supera il
   limite → 413 `payload_too_large` problem+json. Il body non viene bufferizzato:
   si contano i chunk mentre l'app li legge, quindi lo streaming SSE in uscita
   non è toccato (le richieste SSE non hanno body);
5. ogni risposta riceve `X-Request-Id` e gli header di sicurezza.
"""

from __future__ import annotations

import json
from collections.abc import Sequence

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from myagentd.core.errors import PROBLEM_JSON, PROBLEM_TYPE_BASE, title_for_code
from myagentd.core.http import host_allowed, origin_allowed
from myagentd.core.ids import is_valid_request_id, new_trace_id
from myagentd.core.logging import get_logger, reset_trace_id, set_trace_id
from myagentd.core.redaction import Redactor, default_redactor

SECURITY_HEADERS: tuple[tuple[str, str], ...] = (
    ("X-Content-Type-Options", "nosniff"),
    ("Referrer-Policy", "no-referrer"),
    ("X-Frame-Options", "DENY"),
    ("Permissions-Policy", "geolocation=(), microphone=(), camera=()"),
    ("Cache-Control", "no-store"),
)

_ALLOW_METHODS = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
_ALLOW_HEADERS = "Authorization, Content-Type, Idempotency-Key, If-Match, Last-Event-ID, X-Request-Id"
_EXPOSE_HEADERS = "X-Request-Id, X-RateLimit-Limit, X-RateLimit-Remaining, X-RateLimit-Reset, Retry-After"


class _BodyTooLarge(Exception):
    """Segnale interno: il body in ingresso ha superato `max_body_bytes`."""


def _problem_body(
    *, code: str, status: int, detail: str, trace_id: str, instance: str, title: str | None = None
) -> bytes:
    payload = {
        "type": PROBLEM_TYPE_BASE + code.replace("_", "-"),
        "title": title or title_for_code(code),
        "status": status,
        "detail": detail,
        "code": code,
        "instance": instance,
        "trace_id": trace_id,
    }
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


class RequestContextMiddleware:
    """Applica allowlist Host/Origin, tracing e header di sicurezza."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        role: str,
        trusted_hosts: Sequence[str],
        cors_allow_origins: Sequence[str],
        redactor: Redactor | None = None,
        max_body_bytes: int | None = None,
    ) -> None:
        self.app = app
        self.role = role
        self.trusted_hosts = tuple(trusted_hosts)
        self.cors_allow_origins = tuple(cors_allow_origins)
        self.redactor = redactor or default_redactor
        self.max_body_bytes = max_body_bytes
        self.log = get_logger("myagentd.api", redactor=self.redactor)

    async def _send_problem(
        self,
        send: Send,
        *,
        code: str,
        status: int,
        detail: str,
        trace_id: str,
        instance: str,
        cors_origin: str | None = None,
        title: str | None = None,
    ) -> None:
        body = _problem_body(
            code=code,
            status=status,
            detail=detail,
            trace_id=trace_id,
            instance=instance,
            title=title,
        )
        headers: list[tuple[bytes, bytes]] = [
            (b"content-type", PROBLEM_JSON.encode("ascii")),
            (b"content-length", str(len(body)).encode("ascii")),
        ]
        for name, value in SECURITY_HEADERS:
            headers.append((name.lower().encode("ascii"), value.encode("ascii")))
        headers.append((b"x-request-id", trace_id.encode("ascii")))
        if cors_origin is not None:
            headers.append((b"access-control-allow-origin", cors_origin.encode("ascii")))
            headers.append((b"vary", b"Origin"))
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": body, "more_body": False})

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        host = headers.get("host", "")
        incoming_request_id = headers.get("x-request-id")
        trace_id = (
            incoming_request_id
            if incoming_request_id and is_valid_request_id(incoming_request_id)
            else new_trace_id()
        )
        path = str(scope.get("path", ""))
        method = str(scope.get("method", "GET")).upper()
        origin = headers.get("origin")
        cors_origin: str | None = None

        if not host_allowed(host, self.trusted_hosts):
            await self._send_problem(
                send,
                code="forbidden",
                status=400,
                detail="Host non consentito per questo listener.",
                trace_id=trace_id,
                instance=path,
            )
            return

        if origin is not None:
            if not origin_allowed(origin, self.cors_allow_origins):
                await self._send_problem(
                    send,
                    code="forbidden",
                    status=403,
                    detail="Origin non consentita per questo listener.",
                    trace_id=trace_id,
                    instance=path,
                )
                return
            cors_origin = origin
            if method == "OPTIONS" and headers.get("access-control-request-method"):
                preflight_headers: list[tuple[bytes, bytes]] = [
                    (b"access-control-allow-origin", cors_origin.encode("ascii")),
                    (b"access-control-allow-methods", _ALLOW_METHODS.encode("ascii")),
                    (b"access-control-allow-headers", _ALLOW_HEADERS.encode("ascii")),
                    (b"access-control-max-age", b"600"),
                    (b"vary", b"Origin"),
                    (b"content-length", b"0"),
                    (b"x-request-id", trace_id.encode("ascii")),
                ]
                await send({"type": "http.response.start", "status": 204, "headers": preflight_headers})
                await send({"type": "http.response.body", "body": b"", "more_body": False})
                return

        state = scope.setdefault("state", {})
        if isinstance(state, dict):
            state["trace_id"] = trace_id
        token = set_trace_id(trace_id)

        response_started = False

        max_body_bytes = self.max_body_bytes
        received_bytes = 0

        async def receive_with_limit() -> Message:
            nonlocal received_bytes
            message = await receive()
            if message["type"] == "http.request" and max_body_bytes is not None:
                chunk = message.get("body", b"")
                if chunk:
                    received_bytes += len(chunk)
                    if received_bytes > max_body_bytes:
                        raise _BodyTooLarge
            return message

        async def send_with_headers(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
                mutable = MutableHeaders(scope=message)
                mutable["X-Request-Id"] = trace_id
                for name, value in SECURITY_HEADERS:
                    if name not in mutable:
                        mutable[name] = value
                if cors_origin is not None:
                    mutable["Access-Control-Allow-Origin"] = cors_origin
                    mutable["Access-Control-Expose-Headers"] = _EXPOSE_HEADERS
                    mutable.add_vary_header("Origin")
            await send(message)

        try:
            if max_body_bytes is not None:
                declared_raw = headers.get("content-length")
                declared: int | None = None
                if declared_raw is not None:
                    try:
                        declared = int(declared_raw.strip())
                    except ValueError:
                        declared = None
                if declared is not None and declared > max_body_bytes:
                    await self._send_problem(
                        send,
                        code="payload_too_large",
                        status=413,
                        title="Richiesta troppo grande",
                        detail="Il corpo della richiesta supera il limite consentito dal server.",
                        trace_id=trace_id,
                        instance=path,
                        cors_origin=cors_origin,
                    )
                    return
            await self.app(scope, receive_with_limit, send_with_headers)
        except _BodyTooLarge:
            if response_started:
                # La risposta è già iniziata: non si può sostituirla.
                raise
            await self._send_problem(
                send,
                code="payload_too_large",
                status=413,
                title="Richiesta troppo grande",
                detail="Il corpo della richiesta supera il limite consentito dal server.",
                trace_id=trace_id,
                instance=path,
                cors_origin=cors_origin,
            )
        except Exception as exc:
            if response_started:
                # La risposta è già iniziata (es. stream SSE): non si può
                # sostituirla; l'eccezione risale a Starlette che chiude il stream.
                raise
            self.log.exception(
                "errore non gestito",
                method=method,
                path=path,
                error_type=type(exc).__name__,
            )
            await self._send_problem(
                send,
                code="internal_error",
                status=500,
                detail=("Si è verificato un errore interno. Riprova; se persiste, esporta la diagnostica."),
                trace_id=trace_id,
                instance=path,
                cors_origin=cors_origin,
            )
        finally:
            reset_trace_id(token)


__all__ = ["SECURITY_HEADERS", "RequestContextMiddleware"]
