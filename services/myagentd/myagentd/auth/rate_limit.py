"""Rate limiter in memoria a finestra scorrevole per auth/pairing (B-04).

Limitazioni dichiarate: è per-processo e non distribuito (v1: un solo processo
`myagentd`); si azzera al riavvio. Protegge da brute force e abuso immediato di
pairing/login/refresh; il blocco persistente dei tentativi è delegato a un
rate-limit DB in una fase successiva.

F-10: le chiavi possono essere per dispositivo/sessione di pairing, peer
(solo bootstrap) oppure shard derivati da SHA-256 per token/ID sconosciuti
(`api/routers/auth.py`): nessun token in chiaro nelle chiavi e cardinalità dei
bucket sconosciuti limitata a 256 per tipo. Restano in memoria e non
persistenti tra riavvii.
"""

from __future__ import annotations

import math
import threading
import time
from collections import deque
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RateLimitResult:
    allowed: bool
    limit: int
    remaining: int
    reset_after: int


class RateLimiter:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._events: dict[tuple[str, str], deque[float]] = {}

    def _prune(self, bucket: str, key: str, cutoff: float) -> deque[float]:
        queue = self._events.setdefault((bucket, key), deque())
        while queue and queue[0] <= cutoff:
            queue.popleft()
        return queue

    def check(
        self,
        bucket: str,
        key: str,
        *,
        limit: int,
        window_seconds: int = 60,
        now: float | None = None,
        consume: bool = True,
    ) -> RateLimitResult:
        """Verifica il limite nella finestra corrente e, se `consume`, registra il tentativo.

        Con `consume=False` è una verifica pura (usata prima di contare i
        tentativi falliti con `record`, per non contare due volte).
        """

        current = time.monotonic() if now is None else now
        cutoff = current - window_seconds
        with self._lock:
            queue = self._prune(bucket, key, cutoff)
            allowed = len(queue) < limit
            if allowed and consume:
                queue.append(current)
            remaining = max(0, limit - len(queue))
            reset_after = 0
            if queue:
                reset_after = max(1, math.ceil(queue[0] + window_seconds - current))
            if not allowed:
                remaining = 0
        return RateLimitResult(allowed=allowed, limit=limit, remaining=remaining, reset_after=reset_after)

    def record(self, bucket: str, key: str, *, window_seconds: int = 60, now: float | None = None) -> None:
        """Registra un tentativo fallito (senza verifica del limite)."""

        current = time.monotonic() if now is None else now
        cutoff = current - window_seconds
        with self._lock:
            queue = self._prune(bucket, key, cutoff)
            queue.append(current)

    def reset(self) -> None:
        with self._lock:
            self._events.clear()


def rate_limit_headers(result: RateLimitResult, *, now_epoch: float | None = None) -> dict[str, str]:
    """Header X-RateLimit-* e Retry-After per risposte 429 (contratto §1)."""

    epoch = time.time() if now_epoch is None else now_epoch
    headers = {
        "X-RateLimit-Limit": str(result.limit),
        "X-RateLimit-Remaining": str(result.remaining),
        "X-RateLimit-Reset": str(int(epoch) + result.reset_after),
    }
    if not result.allowed:
        headers["Retry-After"] = str(max(1, result.reset_after))
    return headers


__all__ = ["RateLimitResult", "RateLimiter", "rate_limit_headers"]
