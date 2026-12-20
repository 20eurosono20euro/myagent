"""Token opachi di sessione, hash e contesto di autenticazione (B-04)."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime

ADMIN_SCOPES: tuple[str, ...] = ("read", "write", "approve", "admin")
OPERATOR_SCOPES: tuple[str, ...] = ("read", "write", "approve")
KNOWN_SCOPES: tuple[str, ...] = ("read", "write", "approve", "admin")

ACCESS_TOKEN_PREFIX = "at_"
REFRESH_TOKEN_PREFIX = "rt_"


def new_access_token() -> str:
    """Access token opaco ad alta entropia (solo in memoria/risposta, mai in DB)."""

    return ACCESS_TOKEN_PREFIX + secrets.token_urlsafe(32)


def new_refresh_token() -> str:
    """Refresh token opaco ad alta entropia, monouso e rotante."""

    return REFRESH_TOKEN_PREFIX + secrets.token_urlsafe(48)


def hash_token(token: str) -> str:
    """Hash a riposo di token/nonce ad alta entropia (`sha256` esadecimale)."""

    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def tokens_equal(a: str, b: str) -> bool:
    """Confronto a tempo costante tra due hash/nonce."""

    return hmac.compare_digest(a, b)


@dataclass(frozen=True, slots=True)
class AuthContext:
    """Identità autenticata di una richiesta (dispositivo + sessione)."""

    device_id: str
    session_id: str
    family_id: str
    workspace_id: str
    scopes: tuple[str, ...]
    device_name: str
    platform: str
    authenticated_at: datetime
    session_expires_at: datetime

    @property
    def is_admin(self) -> bool:
        return "admin" in self.scopes

    def has_scope(self, scope: str) -> bool:
        return scope in self.scopes


__all__ = [
    "ACCESS_TOKEN_PREFIX",
    "ADMIN_SCOPES",
    "KNOWN_SCOPES",
    "OPERATOR_SCOPES",
    "REFRESH_TOKEN_PREFIX",
    "AuthContext",
    "hash_token",
    "new_access_token",
    "new_refresh_token",
    "tokens_equal",
]
