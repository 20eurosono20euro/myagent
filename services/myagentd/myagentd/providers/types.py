"""Modello canonico dei provider e classificazione errori (B-05, architettura §6.1).

L'adapter traduce le richieste nel dialetto reale e restituisce risultati/eventi
normalizzati; gli errori sono classificati per adapter (`ErrorClass`), non con
una tabella universale. Nessun segreto compare in messaggi o eccezioni.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from typing import Any, Literal


class ErrorClass(StrEnum):
    AUTH = "auth"  # 401/403 (chiave non valida/permessi)
    RATE_LIMIT = "rate_limit"  # 429 / rate limit
    QUOTA = "quota"  # 402 / quota esaurita
    BUDGET = "budget"  # 403 budget/spending cap
    INVALID_REQUEST = "invalid_request"  # 400/404/422: nessun retry
    SERVER = "server"  # 5xx/529: ritentabile su altra credenziale
    TIMEOUT = "timeout"
    NETWORK = "network"
    UNAVAILABLE = "unavailable"
    UNKNOWN = "unknown"

    @property
    def retryable(self) -> bool:
        return self in {
            ErrorClass.RATE_LIMIT,
            ErrorClass.SERVER,
            ErrorClass.TIMEOUT,
            ErrorClass.NETWORK,
            ErrorClass.UNAVAILABLE,
        }


class ProviderError(Exception):
    """Errore normalizzato di un provider (messaggio redatto, senza segreti)."""

    def __init__(
        self,
        error_class: ErrorClass,
        message: str,
        *,
        status_code: int | None = None,
        retry_after_s: float | None = None,
        upstream_code: str | None = None,
    ) -> None:
        self.error_class = error_class
        self.message = message[:300]
        self.status_code = status_code
        self.retry_after_s = retry_after_s
        self.upstream_code = upstream_code
        super().__init__(f"{error_class.value}: {self.message}")

    @property
    def retryable(self) -> bool:
        return self.error_class.retryable


@dataclass(frozen=True, slots=True)
class ModelCapabilities:
    chat: bool = False
    streaming: bool = False
    tools: bool = False
    structured: bool = False
    vision: bool = False
    embeddings: bool = False
    context_window: int | None = None
    max_output: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "chat": self.chat,
            "streaming": self.streaming,
            "tools": self.tools,
            "structured": self.structured,
            "vision": self.vision,
            "embeddings": self.embeddings,
            "context_window": self.context_window,
            "max_output": self.max_output,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> ModelCapabilities:
        return cls(
            chat=bool(data.get("chat", False)),
            streaming=bool(data.get("streaming", False)),
            tools=bool(data.get("tools", False)),
            structured=bool(data.get("structured", False)),
            vision=bool(data.get("vision", False)),
            embeddings=bool(data.get("embeddings", False)),
            context_window=_opt_int(data.get("context_window")),
            max_output=_opt_int(data.get("max_output")),
        )


def _opt_int(value: object) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        result = int(value) if isinstance(value, (int, float, str)) else None
    except (TypeError, ValueError):
        return None
    return result if result is not None and result > 0 else None


@dataclass(frozen=True, slots=True)
class ModelInfo:
    model_id: str
    display_name: str
    capabilities: ModelCapabilities


@dataclass(frozen=True, slots=True)
class ToolCall:
    """Chiamata a tool richiesta dal modello (id opaco, nome, argomenti JSON)."""

    id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True, slots=True)
class ToolSpec:
    """Descrizione di un tool passata al modello (JSON Schema degli argomenti)."""

    name: str
    description: str
    parameters: dict[str, Any]


@dataclass(frozen=True, slots=True)
class ChatMessage:
    """Messaggio canonico: system/user/assistant/tool (tool_call_id per i risultati)."""

    role: str
    content: str
    tool_calls: tuple[ToolCall, ...] = ()
    tool_call_id: str | None = None
    name: str | None = None


@dataclass(frozen=True, slots=True)
class CompletionRequest:
    model: str
    messages: tuple[ChatMessage, ...]
    max_tokens: int | None = None
    temperature: float | None = None
    stream: bool = False
    tools: tuple[ToolSpec, ...] = ()
    options: dict[str, Any] = field(default_factory=dict)

    def prompt_text(self) -> str:
        return "\n".join(message.content for message in self.messages)


@dataclass(frozen=True, slots=True)
class Usage:
    tokens_in: int = 0
    tokens_out: int = 0
    tokens_cache: int = 0

    def to_dict(self) -> dict[str, int]:
        return {
            "tokens_in": self.tokens_in,
            "tokens_out": self.tokens_out,
            "tokens_cache": self.tokens_cache,
        }


@dataclass(frozen=True, slots=True)
class CompletionResult:
    text: str
    model: str
    usage: Usage
    finish_reason: str | None = None
    raw_id: str | None = None
    cost_usd: Decimal | None = None
    tool_calls: tuple[ToolCall, ...] = ()


@dataclass(frozen=True, slots=True)
class StreamEvent:
    """Evento normalizzato dello stream (usato da B-07 per l'SSE)."""

    type: Literal[
        "text_delta",
        "reasoning_delta",
        "tool_call_start",
        "tool_call_delta",
        "tool_call_end",
        "done",
        "error",
    ]
    data: dict[str, Any]


__all__ = [
    "ChatMessage",
    "CompletionRequest",
    "CompletionResult",
    "ErrorClass",
    "ModelCapabilities",
    "ModelInfo",
    "ProviderError",
    "StreamEvent",
    "ToolCall",
    "ToolSpec",
    "Usage",
]
