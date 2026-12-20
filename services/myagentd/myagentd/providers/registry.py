"""Registry degli adapter per `ProviderKind` (B-05)."""

from __future__ import annotations

from collections.abc import Mapping

from myagentd.providers.adapters import ADAPTER_CLASSES, ProviderAdapter
from myagentd.providers.types import ErrorClass, ProviderError

SUPPORTED_KINDS: tuple[str, ...] = (
    "openai_responses",
    "openai_chat",
    "anthropic_messages",
    "gemini",
    "openai_compatible",
    "ollama",
    "lmstudio",
)


class AdapterRegistry:
    """Instanze degli adapter indicizzate per kind; opzionalmente abilita `fake`."""

    def __init__(self, *, enable_fake: bool = False) -> None:
        self._adapters: dict[str, ProviderAdapter] = {}
        kinds = list(SUPPORTED_KINDS) + (["fake"] if enable_fake else [])
        for kind in kinds:
            adapter_class = ADAPTER_CLASSES[kind]
            self._adapters[kind] = adapter_class()
        self.enable_fake = enable_fake

    @property
    def kinds(self) -> tuple[str, ...]:
        return tuple(self._adapters)

    def get(self, kind: str) -> ProviderAdapter:
        adapter = self._adapters.get(kind)
        if adapter is None:
            raise ProviderError(ErrorClass.INVALID_REQUEST, f"tipo di provider non supportato: {kind}")
        return adapter

    def has(self, kind: str) -> bool:
        return kind in self._adapters

    def describe(self, kind: str) -> Mapping[str, object]:
        adapter = self.get(kind)
        return {
            "kind": adapter.kind,
            "adapter_version": adapter.adapter_version,
            "default_base_url": adapter.default_base_url,
            "default_auth_scheme": adapter.default_auth_scheme,
            "supports_streaming": adapter.supports_streaming,
        }


def build_registry(*, enable_fake: bool = False) -> AdapterRegistry:
    return AdapterRegistry(enable_fake=enable_fake)


__all__ = ["SUPPORTED_KINDS", "AdapterRegistry", "build_registry"]
