"""Provider: modello canonico, adapter per dialetto e registry (B-05)."""

from __future__ import annotations

from myagentd.providers.registry import AdapterRegistry, build_registry
from myagentd.providers.types import (
    ChatMessage,
    CompletionRequest,
    CompletionResult,
    ErrorClass,
    ModelCapabilities,
    ModelInfo,
    ProviderError,
    StreamEvent,
    ToolCall,
    ToolSpec,
    Usage,
)

__all__ = [
    "AdapterRegistry",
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
    "build_registry",
]
