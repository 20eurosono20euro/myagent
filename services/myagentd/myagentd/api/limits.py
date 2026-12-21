"""Limiti in-process per gli stream SSE (`/events`).

`StreamConnectionLimiter` conta le connessioni SSE concorrenti per chiave
(dispositivo autenticato oppure workspace per i ticket EventSource) con un lock
perché può essere toccato da thread diversi (TestClient/worker). `release` va
sempre chiamato: `LimitedStreamingResponse` lo fa nel `finally` della risposta,
così il contatore torna a zero anche se il client si disconnette o la risposta
non parte.

Limite dichiarato: è per-processo (v1: un solo processo `myagentd`) e si azzera
al riavvio; non è distribuito tra istanze.
"""

from __future__ import annotations

import threading
from collections.abc import AsyncIterator
from typing import Any

from starlette.responses import StreamingResponse
from starlette.types import Receive, Scope, Send


class StreamConnectionLimiter:
    """Contatore thread-safe di connessioni concorrenti per chiave."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counts: dict[str, int] = {}

    def try_acquire(self, key: str, *, limit: int) -> bool:
        """Prenota uno slot per `key`; False se il limite è già raggiunto."""

        with self._lock:
            current = self._counts.get(key, 0)
            if current >= limit:
                return False
            self._counts[key] = current + 1
            return True

    def release(self, key: str) -> None:
        """Rilascia uno slot; idempotente se la chiave non è presente."""

        with self._lock:
            current = self._counts.get(key, 0)
            if current <= 1:
                self._counts.pop(key, None)
            else:
                self._counts[key] = current - 1

    def active(self, key: str) -> int:
        """Numero di slot attualmente occupati per `key` (diagnostica/test)."""

        with self._lock:
            return self._counts.get(key, 0)

    def reset(self) -> None:
        with self._lock:
            self._counts.clear()


class LimitedStreamingResponse(StreamingResponse):
    """`StreamingResponse` che rilascia lo slot del limiter alla fine"""

    def __init__(
        self, content: AsyncIterator[str], *, limiter: StreamConnectionLimiter, key: str, **kwargs: Any
    ) -> None:
        super().__init__(content, **kwargs)
        self._limiter = limiter
        self._key = key

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            self._limiter.release(self._key)


__all__ = ["LimitedStreamingResponse", "StreamConnectionLimiter"]
