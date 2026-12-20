"""Autenticazione, pairing, dispositivi e sessioni (B-04, docs/03-security.md §3)."""

from __future__ import annotations

from myagentd.auth.identity import ServerIdentity
from myagentd.auth.rate_limit import RateLimiter, RateLimitResult, rate_limit_headers
from myagentd.auth.service import AuthService
from myagentd.auth.tokens import (
    ADMIN_SCOPES,
    KNOWN_SCOPES,
    OPERATOR_SCOPES,
    AuthContext,
    hash_token,
    new_access_token,
    new_refresh_token,
    tokens_equal,
)

__all__ = [
    "ADMIN_SCOPES",
    "KNOWN_SCOPES",
    "OPERATOR_SCOPES",
    "AuthContext",
    "AuthService",
    "RateLimitResult",
    "RateLimiter",
    "ServerIdentity",
    "hash_token",
    "new_access_token",
    "new_refresh_token",
    "rate_limit_headers",
    "tokens_equal",
]
