"""Adapter per dialetto (B-05, architettura §6.1) + fake deterministico per CI.

Ogni adapter traduce il modello canonico nel dialetto reale, classifica gli
errori (`ProviderError`) e non segue redirect. Le capability non verificate
restano `False` (fail-closed): un modello non viene dichiarato capace di tool,
vision o structured output solo perché il dialetto potrebbe supportarli.

`fake` è un adapter deterministico per test/CI (abilitato solo con
`MYAGENTD_ENABLE_FAKE_PROVIDER=true`); non fa traffico di rete.
"""

from __future__ import annotations

import json
import time
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

import httpx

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
    Usage,
)


@dataclass(frozen=True, slots=True)
class AdapterCall:
    """Contesto di una chiamata adapter (segreto già risolto dal vault, mai loggato)."""

    secret: str | None
    base_url: str | None
    auth_scheme: str | None
    options: Mapping[str, Any]
    timeout: float = 20.0
    transport: httpx.BaseTransport | None = None


def _retry_after(response: httpx.Response) -> float | None:
    raw = response.headers.get("retry-after")
    if not raw:
        return None
    try:
        return max(0.0, float(raw))
    except ValueError:
        return None


def _extract_error_message(response: httpx.Response) -> tuple[str, str | None]:
    message = ""
    code: str | None = None
    try:
        data = response.json()
    except ValueError:
        data = None
    if isinstance(data, dict):
        error = data.get("error")
        if isinstance(error, dict):
            message = str(error.get("message") or "")
            code_value = error.get("code") or error.get("type")
            code = str(code_value) if code_value is not None else None
        elif isinstance(error, str):
            message = error
        elif isinstance(data.get("message"), str):
            message = data["message"]
    if not message:
        message = response.text[:200] if response.text else f"HTTP {response.status_code}"
    return message[:200], code


def error_from_response(response: httpx.Response) -> ProviderError:
    """Classificazione errore HTTP → `ErrorClass` (per dialetto, conservativa)."""

    status = response.status_code
    message, code = _extract_error_message(response)
    lowered = message.lower()
    if status == 402:
        cls = ErrorClass.QUOTA
    elif status == 429:
        cls = ErrorClass.RATE_LIMIT
    elif status == 401:
        cls = ErrorClass.AUTH
    elif status == 403:
        if any(word in lowered for word in ("budget", "spending", "insufficient", "billing")):
            cls = ErrorClass.BUDGET
        else:
            cls = ErrorClass.AUTH
    elif status in (400, 404, 405, 409, 413, 422):
        cls = ErrorClass.INVALID_REQUEST
    elif status == 529 or 500 <= status <= 599:
        cls = ErrorClass.SERVER
    elif 300 <= status < 400:
        cls = ErrorClass.UNKNOWN
        message = f"redirect non seguito (HTTP {status})"
    else:
        cls = ErrorClass.UNKNOWN
    return ProviderError(
        cls,
        f"HTTP {status}: {message}" if message else f"HTTP {status}",
        status_code=status,
        retry_after_s=_retry_after(response),
        upstream_code=code,
    )


class ProviderAdapter:
    """Interfaccia canonica degli adapter."""

    kind: str = "base"
    adapter_version: str = "1"
    default_base_url: str | None = None
    default_auth_scheme: str = "bearer"
    supports_streaming: bool = False

    def _base(self, call: AdapterCall) -> str:
        base = (call.base_url or self.default_base_url or "").rstrip("/")
        if not base:
            raise ProviderError(ErrorClass.INVALID_REQUEST, "base_url del provider mancante")
        return base

    def _auth_headers(self, call: AdapterCall) -> dict[str, str]:
        scheme = (call.auth_scheme or self.default_auth_scheme).lower()
        if scheme == "none":
            return {}
        if not call.secret:
            raise ProviderError(ErrorClass.AUTH, "credenziale senza segreto")
        if scheme == "bearer":
            return {"Authorization": f"Bearer {call.secret}"}
        if scheme == "x-api-key":
            return {"x-api-key": call.secret}
        if scheme == "x-goog-api-key":
            return {"x-goog-api-key": call.secret}
        raise ProviderError(ErrorClass.INVALID_REQUEST, f"schema di autenticazione non supportato: {scheme}")

    def _client(self, call: AdapterCall, headers: dict[str, str]) -> httpx.Client:
        return httpx.Client(
            timeout=httpx.Timeout(call.timeout),
            headers={"Accept": "application/json", **headers},
            transport=call.transport,
            follow_redirects=False,
        )

    @staticmethod
    def _request(client: httpx.Client, method: str, url: str, **kwargs: Any) -> httpx.Response:
        try:
            return client.request(method, url, **kwargs)
        except httpx.TimeoutException as exc:
            raise ProviderError(ErrorClass.TIMEOUT, "timeout della richiesta al provider") from exc
        except httpx.HTTPError as exc:
            raise ProviderError(ErrorClass.NETWORK, f"errore di rete: {type(exc).__name__}") from exc

    @staticmethod
    def _json(response: httpx.Response) -> Any:
        if not 200 <= response.status_code < 300:
            raise error_from_response(response)
        try:
            return response.json()
        except ValueError as exc:
            raise ProviderError(ErrorClass.UNKNOWN, "risposta del provider non JSON") from exc

    # --- interfaccia ---------------------------------------------------------
    def list_models(self, call: AdapterCall) -> list[ModelInfo]:
        raise NotImplementedError

    def complete(self, call: AdapterCall, request: CompletionRequest) -> CompletionResult:
        raise NotImplementedError

    def stream(self, call: AdapterCall, request: CompletionRequest) -> Iterator[StreamEvent]:
        """Fallback non-streaming: tutto il testo in un `text_delta`, tool call e usage in `done`.

        Gli adapter senza streaming vero ereditano questo metodo: testo e tool call
        restano completi (nessuna perdita) e il motore li tratta come stream.
        """

        result = self.complete(call, request)
        if result.text:
            yield StreamEvent("text_delta", {"delta": result.text})
        yield StreamEvent("done", _result_done_payload(result))


def _result_done_payload(result: CompletionResult) -> dict[str, Any]:
    """Payload canonico dell'evento `done` di uno stream (testo, tool call, usage, costo)."""

    return {
        "model": result.model,
        "finish_reason": result.finish_reason,
        "usage": result.usage.to_dict(),
        "cost_usd": str(result.cost_usd) if result.cost_usd is not None else None,
        "tool_calls": [
            {"id": call.id, "name": call.name, "arguments": dict(call.arguments)}
            for call in result.tool_calls
        ],
    }


# =========================================================================
# Fake deterministico (CI / test; nessuna rete)
# =========================================================================
class FakeAdapter(ProviderAdapter):
    kind = "fake"
    default_base_url = None
    default_auth_scheme = "bearer"
    supports_streaming = True

    DEFAULT_MODELS: tuple[dict[str, Any], ...] = (
        {
            "id": "fake-chat",
            "display_name": "Fake Chat",
            "capabilities": {
                "chat": True,
                "streaming": True,
                "tools": False,
                "structured": False,
                "vision": False,
                "embeddings": False,
                "context_window": 8192,
                "max_output": 1024,
            },
            "pricing": {"input_per_mtok": "1.00", "output_per_mtok": "2.00"},
        },
        {
            "id": "fake-fast",
            "display_name": "Fake Fast",
            "capabilities": {"chat": True, "streaming": True},
            "pricing": {"input_per_mtok": "0.50", "output_per_mtok": "1.00"},
        },
    )

    def _specs(self, options: Mapping[str, Any]) -> list[dict[str, Any]]:
        specs = options.get("models")
        if isinstance(specs, list) and specs:
            return [spec for spec in specs if isinstance(spec, dict) and spec.get("id")]
        return [dict(spec) for spec in self.DEFAULT_MODELS]

    def _spec(self, options: Mapping[str, Any], model: str) -> dict[str, Any]:
        for spec in self._specs(options):
            if str(spec["id"]) == model:
                return spec
        raise ProviderError(ErrorClass.INVALID_REQUEST, f"modello sconosciuto: {model}")

    @staticmethod
    def _maybe_error(secret: str | None) -> None:
        if not secret or "__err:" not in secret:
            return
        spec = secret.split("__err:", 1)[1]
        parts = spec.split(":")
        try:
            error_class = ErrorClass(parts[0])
        except ValueError as exc:
            raise ProviderError(
                ErrorClass.UNKNOWN, f"classe di errore simulata sconosciuta: {parts[0]}"
            ) from exc
        retry_after = float(parts[1]) if len(parts) > 1 and parts[1] else None
        raise ProviderError(
            error_class,
            f"errore simulato: {error_class.value}",
            retry_after_s=retry_after,
            status_code=429 if error_class is ErrorClass.RATE_LIMIT else 500,
        )

    def list_models(self, call: AdapterCall) -> list[ModelInfo]:
        self._maybe_error(call.secret)
        return [
            ModelInfo(
                model_id=str(spec["id"]),
                display_name=str(spec.get("display_name") or spec["id"]),
                capabilities=ModelCapabilities.from_dict(spec.get("capabilities") or {"chat": True}),
            )
            for spec in self._specs(call.options)
        ]

    def _result(self, call: AdapterCall, request: CompletionRequest) -> CompletionResult:
        self._maybe_error(call.secret)
        spec = self._spec(call.options, request.model)
        prompt = request.prompt_text()
        is_subagent = bool(request.options.get("subagent"))
        plan = call.options.get("tool_plan")
        if is_subagent and call.options.get("subagent_tool_plan") is not None:
            plan = call.options.get("subagent_tool_plan")
        final_option = call.options.get("final_text")
        if is_subagent and call.options.get("subagent_final_text") is not None:
            final_option = call.options.get("subagent_final_text")
        if request.tools and isinstance(plan, list):
            done = sum(1 for message in request.messages if message.role == "tool")
            if done < len(plan):
                step = plan[done] if isinstance(plan[done], dict) else {}
                tool_name = str(step.get("tool") or step.get("name") or "")
                arguments = step.get("arguments") or step.get("args") or {}
                if tool_name and isinstance(arguments, dict):
                    encoded = json.dumps(arguments, ensure_ascii=False, sort_keys=True)
                    usage = Usage(
                        tokens_in=max(1, len(prompt) // 4),
                        tokens_out=max(1, len(encoded) // 4),
                        tokens_cache=0,
                    )
                    return CompletionResult(
                        text="",
                        model=request.model,
                        usage=usage,
                        finish_reason="tool_calls",
                        raw_id=f"fake-tool-{done}",
                        cost_usd=None,
                        tool_calls=(
                            ToolCall(id=f"call_fake_{done}", name=tool_name, arguments=dict(arguments)),
                        ),
                    )
            final_text = str(final_option or f"fake: completato dopo {done} tool")
            usage = Usage(
                tokens_in=max(1, len(prompt) // 4),
                tokens_out=max(1, len(final_text) // 4),
                tokens_cache=0,
            )
            cost: Decimal | None = None
            pricing = spec.get("pricing")
            if isinstance(pricing, dict):
                try:
                    cost = (
                        Decimal(str(pricing.get("input_per_mtok", "0"))) * Decimal(usage.tokens_in)
                        + Decimal(str(pricing.get("output_per_mtok", "0"))) * Decimal(usage.tokens_out)
                    ) / Decimal(1_000_000)
                except Exception:
                    cost = None
            return CompletionResult(
                text=final_text,
                model=request.model,
                usage=usage,
                finish_reason="stop",
                raw_id="fake-final",
                cost_usd=cost,
            )
        purpose = request.options.get("purpose")
        round_no = int(request.options.get("round") or 1)
        if purpose == "plan":
            payload = call.options.get("plan_json")
            if round_no > 1 and call.options.get("replan_json") is not None:
                payload = call.options.get("replan_json")
            if payload is not None:
                text = json.dumps(payload, ensure_ascii=False)
            else:
                text = f"fake:{request.model}:{prompt[:200]}"
        elif purpose == "verify":
            payload = call.options.get("verify_json")
            if isinstance(payload, list):
                payload = payload[min(round_no - 1, len(payload) - 1)] if payload else None
            if payload is not None:
                text = json.dumps(payload, ensure_ascii=False)
            else:
                text = str(final_option or f"fake:{request.model}:{prompt[:200]}")
        elif purpose == "auto-review":
            # Risposta del revisore: `review_json` (dict singolo, lista indicizzata
            # da round_no/review_index 1-based, oppure stringa per output invalido).
            review_payload = call.options.get("review_json")
            if isinstance(review_payload, list):
                if review_payload:
                    index = min(max(round_no - 1, 0), len(review_payload) - 1)
                    review_payload = review_payload[index]
                else:
                    review_payload = None
            if isinstance(review_payload, str):
                text = review_payload
            elif review_payload is not None:
                text = json.dumps(review_payload, ensure_ascii=False)
            else:
                text = json.dumps({"risk": "low", "decision": "allow"})
        else:
            text = str(final_option or f"fake:{request.model}:{prompt[:200]}")
        tokens_in = max(1, len(prompt) // 4)
        tokens_out = max(1, len(text) // 4)
        usage = Usage(tokens_in=tokens_in, tokens_out=tokens_out, tokens_cache=0)
        final_cost: Decimal | None = None
        pricing = spec.get("pricing")
        if isinstance(pricing, dict):
            try:
                final_cost = (
                    Decimal(str(pricing.get("input_per_mtok", "0"))) * Decimal(tokens_in)
                    + Decimal(str(pricing.get("output_per_mtok", "0"))) * Decimal(tokens_out)
                ) / Decimal(1_000_000)
            except Exception:
                final_cost = None
        return CompletionResult(
            text=text,
            model=request.model,
            usage=usage,
            finish_reason="stop",
            raw_id="fake-completion",
            cost_usd=final_cost,
        )

    def complete(self, call: AdapterCall, request: CompletionRequest) -> CompletionResult:
        return self._result(call, request)

    def stream(self, call: AdapterCall, request: CompletionRequest) -> Iterator[StreamEvent]:
        """Stream deterministico a chunk (testo, tool_call_start/delta/end, done).

        Opzioni di test: `stream_chunk_size` (8), `stream_delay_seconds` (0),
        `stream_error` + `stream_error_after_chunks` per simulare un errore a metà stream.
        """

        result = self._result(call, request)
        chunk_size = max(1, int(call.options.get("stream_chunk_size") or 8))
        delay = float(call.options.get("stream_delay_seconds") or 0.0)
        error_spec = call.options.get("stream_error")
        error_after = int(call.options.get("stream_error_after_chunks") or 1)
        chunks = 0
        for index in range(0, len(result.text), chunk_size):
            if error_spec and chunks >= error_after:
                self._raise_stream_error(str(error_spec))
            if delay > 0:
                time.sleep(delay)
            yield StreamEvent("text_delta", {"delta": result.text[index : index + chunk_size]})
            chunks += 1
        if error_spec and chunks < error_after:
            self._raise_stream_error(str(error_spec))
        for position, tool_call in enumerate(result.tool_calls):
            if delay > 0:
                time.sleep(delay)
            yield StreamEvent(
                "tool_call_start",
                {"index": position, "id": tool_call.id, "name": tool_call.name},
            )
            encoded = json.dumps(tool_call.arguments, ensure_ascii=False)
            for offset in range(0, len(encoded), chunk_size):
                yield StreamEvent(
                    "tool_call_delta",
                    {"index": position, "id": tool_call.id, "delta": encoded[offset : offset + chunk_size]},
                )
            yield StreamEvent(
                "tool_call_end",
                {
                    "index": position,
                    "id": tool_call.id,
                    "name": tool_call.name,
                    "arguments": dict(tool_call.arguments),
                },
            )
        yield StreamEvent("done", _result_done_payload(result))

    def _raise_stream_error(self, spec: str) -> None:
        parts = spec.split(":")
        try:
            error_class = ErrorClass(parts[0])
        except ValueError as exc:
            raise ProviderError(
                ErrorClass.UNKNOWN, f"classe di errore stream simulata sconosciuta: {parts[0]}"
            ) from exc
        retry_after = float(parts[1]) if len(parts) > 1 and parts[1] else None
        raise ProviderError(
            error_class,
            f"errore simulato mid-stream: {error_class.value}",
            retry_after_s=retry_after,
            status_code=429 if error_class is ErrorClass.RATE_LIMIT else 500,
        )

    def estimate_cost(self, call: AdapterCall, request: CompletionRequest) -> Decimal | None:
        self._maybe_error(call.secret)
        spec = self._spec(call.options, request.model)
        pricing = spec.get("pricing")
        if not isinstance(pricing, dict):
            return None
        prompt = request.prompt_text()
        tokens_in = max(1, len(prompt) // 4)
        try:
            return (Decimal(str(pricing.get("input_per_mtok", "0"))) * Decimal(tokens_in)) / Decimal(
                1_000_000
            )
        except Exception:
            return None


# =========================================================================
# Dialetti OpenAI (Chat Completions / compatibili / locali / Responses)
# =========================================================================
def _openai_messages(messages: tuple[ChatMessage, ...]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for message in messages:
        if message.role == "tool":
            result.append(
                {
                    "role": "tool",
                    "tool_call_id": message.tool_call_id or "",
                    "content": message.content,
                }
            )
        elif message.role == "assistant" and message.tool_calls:
            result.append(
                {
                    "role": "assistant",
                    "content": message.content or None,
                    "tool_calls": [
                        {
                            "id": call.id,
                            "type": "function",
                            "function": {
                                "name": call.name,
                                "arguments": json.dumps(call.arguments, ensure_ascii=False),
                            },
                        }
                        for call in message.tool_calls
                    ],
                }
            )
        else:
            result.append({"role": message.role, "content": message.content})
    return result


class OpenAIChatAdapter(ProviderAdapter):
    kind = "openai_chat"
    default_base_url: str | None = "https://api.openai.com/v1"
    default_auth_scheme: str = "bearer"
    supports_streaming: bool = True

    def list_models(self, call: AdapterCall) -> list[ModelInfo]:
        with self._client(call, self._auth_headers(call)) as client:
            payload = self._json(self._request(client, "GET", f"{self._base(call)}/models"))
        data = payload.get("data") if isinstance(payload, dict) else None
        models: list[ModelInfo] = []
        for item in data or []:
            if not isinstance(item, dict) or not item.get("id"):
                continue
            model_id = str(item["id"])
            models.append(
                ModelInfo(
                    model_id=model_id,
                    display_name=str(item.get("name") or model_id),
                    capabilities=ModelCapabilities(chat=True, streaming=self.supports_streaming),
                )
            )
        return models

    def complete(self, call: AdapterCall, request: CompletionRequest) -> CompletionResult:
        body: dict[str, Any] = {
            "model": request.model,
            "messages": _openai_messages(request.messages),
            "stream": False,
        }
        if request.max_tokens is not None:
            body["max_tokens"] = request.max_tokens
        if request.temperature is not None:
            body["temperature"] = request.temperature
        if request.tools:
            body["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": tool.name,
                        "description": tool.description,
                        "parameters": tool.parameters,
                    },
                }
                for tool in request.tools
            ]
        with self._client(call, self._auth_headers(call)) as client:
            payload = self._json(
                self._request(
                    client,
                    "POST",
                    f"{self._base(call)}/chat/completions",
                    json=body,
                    headers={"Content-Type": "application/json"},
                )
            )
        if not isinstance(payload, dict):
            raise ProviderError(ErrorClass.UNKNOWN, "risposta del provider non valida")
        choices = payload.get("choices") or []
        if not choices or not isinstance(choices[0], dict):
            raise ProviderError(ErrorClass.UNKNOWN, "risposta senza choices")
        message = choices[0].get("message") or {}
        content = message.get("content") if isinstance(message, dict) else ""
        if isinstance(content, list):
            content = "".join(str(part.get("text", "")) for part in content if isinstance(part, dict))
        usage_raw = payload.get("usage") or {}
        details = usage_raw.get("prompt_tokens_details") or {}
        usage = Usage(
            tokens_in=int(usage_raw.get("prompt_tokens") or 0),
            tokens_out=int(usage_raw.get("completion_tokens") or 0),
            tokens_cache=int(details.get("cached_tokens") or usage_raw.get("prompt_cache_hit_tokens") or 0),
        )
        tool_calls: list[ToolCall] = []
        raw_tool_calls = message.get("tool_calls") if isinstance(message, dict) else None
        for item in raw_tool_calls or []:
            if not isinstance(item, dict):
                continue
            function = item.get("function") or {}
            raw_args = function.get("arguments") if isinstance(function, dict) else None
            try:
                parsed_args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args or {})
            except json.JSONDecodeError as exc:
                raise ProviderError(ErrorClass.UNKNOWN, "argomenti tool non JSON") from exc
            if not isinstance(parsed_args, dict):
                parsed_args = {}
            tool_calls.append(
                ToolCall(
                    id=str(item.get("id") or f"call_{len(tool_calls)}"),
                    name=str(function.get("name") or "") if isinstance(function, dict) else "",
                    arguments=parsed_args,
                )
            )
        return CompletionResult(
            text=str(content or ""),
            model=str(payload.get("model") or request.model),
            usage=usage,
            finish_reason=str(choices[0].get("finish_reason") or "") or None,
            raw_id=str(payload.get("id")) if payload.get("id") else None,
            tool_calls=tuple(tool_calls),
        )

    def stream(self, call: AdapterCall, request: CompletionRequest) -> Iterator[StreamEvent]:
        """Streaming Chat Completions con tool calling (accumulo delta `tool_calls`)."""

        body: dict[str, Any] = {
            "model": request.model,
            "messages": _openai_messages(request.messages),
            "stream": True,
        }
        if request.max_tokens is not None:
            body["max_tokens"] = request.max_tokens
        if request.temperature is not None:
            body["temperature"] = request.temperature
        if request.tools:
            body["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": tool.name,
                        "description": tool.description,
                        "parameters": tool.parameters,
                    },
                }
                for tool in request.tools
            ]
        if self.kind == "openai_chat":
            # Solo per il provider OpenAI canonico: usage nell'ultimo chunk.
            body["stream_options"] = {"include_usage": True}
        usage = Usage()
        finish_reason: str | None = None
        model = request.model
        tool_acc: dict[int, dict[str, str]] = {}
        try:
            with (
                self._client(call, self._auth_headers(call)) as client,
                client.stream(
                    "POST",
                    f"{self._base(call)}/chat/completions",
                    json=body,
                    headers={"Content-Type": "application/json"},
                ) as response,
            ):
                if not 200 <= response.status_code < 300:
                    response.read()
                    raise error_from_response(response)
                for line in response.iter_lines():
                    if not line or not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    if not isinstance(chunk, dict):
                        continue
                    if chunk.get("model"):
                        model = str(chunk["model"])
                    for choice in chunk.get("choices") or []:
                        if not isinstance(choice, dict):
                            continue
                        delta = choice.get("delta") or {}
                        if isinstance(delta, dict):
                            content = delta.get("content")
                            if content:
                                yield StreamEvent("text_delta", {"delta": str(content)})
                            raw_calls = delta.get("tool_calls")
                            if isinstance(raw_calls, list):
                                for item in raw_calls:
                                    if not isinstance(item, dict):
                                        continue
                                    index = int(item.get("index") or 0)
                                    entry = tool_acc.setdefault(
                                        index, {"id": "", "name": "", "arguments": ""}
                                    )
                                    first = not entry["id"] and not entry["name"] and not entry["arguments"]
                                    if item.get("id"):
                                        entry["id"] = str(item["id"])
                                    function = item.get("function") or {}
                                    if isinstance(function, dict):
                                        if function.get("name"):
                                            entry["name"] += str(function["name"])
                                        if function.get("arguments") is not None:
                                            piece = str(function["arguments"])
                                            entry["arguments"] += piece
                                            if piece:
                                                yield StreamEvent(
                                                    "tool_call_delta",
                                                    {
                                                        "index": index,
                                                        "id": entry["id"] or None,
                                                        "delta": piece,
                                                    },
                                                )
                                    if first:
                                        yield StreamEvent(
                                            "tool_call_start",
                                            {
                                                "index": index,
                                                "id": entry["id"] or None,
                                                "name": entry["name"],
                                            },
                                        )
                        if choice.get("finish_reason"):
                            finish_reason = str(choice["finish_reason"])
                    usage_raw = chunk.get("usage")
                    if isinstance(usage_raw, dict):
                        details = usage_raw.get("prompt_tokens_details")
                        cached = 0
                        if isinstance(details, dict):
                            cached = int(details.get("cached_tokens") or 0)
                        if not cached:
                            cached = int(usage_raw.get("prompt_cache_hit_tokens") or 0)
                        usage = Usage(
                            tokens_in=int(usage_raw.get("prompt_tokens") or 0),
                            tokens_out=int(usage_raw.get("completion_tokens") or 0),
                            tokens_cache=cached,
                        )
        except ProviderError:
            raise
        except httpx.TimeoutException as exc:
            raise ProviderError(ErrorClass.TIMEOUT, "timeout dello stream") from exc
        except httpx.HTTPError as exc:
            raise ProviderError(ErrorClass.NETWORK, f"errore di rete: {type(exc).__name__}") from exc
        tool_calls: list[ToolCall] = []
        for index in sorted(tool_acc):
            entry = tool_acc[index]
            raw_args = entry["arguments"]
            try:
                parsed_args = json.loads(raw_args) if raw_args.strip() else {}
            except json.JSONDecodeError as exc:
                raise ProviderError(ErrorClass.UNKNOWN, "argomenti tool non JSON") from exc
            if not isinstance(parsed_args, dict):
                parsed_args = {}
            tool_call = ToolCall(id=entry["id"] or f"call_{index}", name=entry["name"], arguments=parsed_args)
            tool_calls.append(tool_call)
            yield StreamEvent(
                "tool_call_end",
                {
                    "index": index,
                    "id": tool_call.id,
                    "name": tool_call.name,
                    "arguments": parsed_args,
                },
            )
        yield StreamEvent(
            "done",
            {
                "model": model,
                "finish_reason": finish_reason,
                "usage": usage.to_dict(),
                "cost_usd": None,
                "tool_calls": [
                    {"id": tool_call.id, "name": tool_call.name, "arguments": dict(tool_call.arguments)}
                    for tool_call in tool_calls
                ],
            },
        )


class OpenAICompatibleAdapter(OpenAIChatAdapter):
    kind = "openai_compatible"
    default_base_url: str | None = None
    default_auth_scheme: str = "bearer"


class OllamaAdapter(OpenAIChatAdapter):
    kind = "ollama"
    default_base_url: str | None = "http://127.0.0.1:11434/v1"
    default_auth_scheme: str = "none"


class LMStudioAdapter(OpenAIChatAdapter):
    kind = "lmstudio"
    default_base_url: str | None = "http://127.0.0.1:1234/v1"
    default_auth_scheme: str = "bearer"


class OpenAIResponsesAdapter(ProviderAdapter):
    kind = "openai_responses"
    default_base_url = "https://api.openai.com/v1"
    default_auth_scheme = "bearer"
    supports_streaming = False

    def list_models(self, call: AdapterCall) -> list[ModelInfo]:
        with self._client(call, self._auth_headers(call)) as client:
            payload = self._json(self._request(client, "GET", f"{self._base(call)}/models"))
        data = payload.get("data") if isinstance(payload, dict) else None
        return [
            ModelInfo(
                model_id=str(item["id"]),
                display_name=str(item.get("name") or item["id"]),
                capabilities=ModelCapabilities(chat=True, streaming=False),
            )
            for item in data or []
            if isinstance(item, dict) and item.get("id")
        ]

    def complete(self, call: AdapterCall, request: CompletionRequest) -> CompletionResult:
        if request.tools:
            raise ProviderError(
                ErrorClass.INVALID_REQUEST,
                "tool calling non supportato dall'adapter openai_responses in questa fase",
            )
        body: dict[str, Any] = {
            "model": request.model,
            "input": [
                {"role": message.role, "content": [{"type": "input_text", "text": message.content}]}
                for message in request.messages
            ],
        }
        if request.max_tokens is not None:
            body["max_output_tokens"] = request.max_tokens
        with self._client(call, self._auth_headers(call)) as client:
            payload = self._json(
                self._request(
                    client,
                    "POST",
                    f"{self._base(call)}/responses",
                    json=body,
                    headers={"Content-Type": "application/json"},
                )
            )
        if not isinstance(payload, dict):
            raise ProviderError(ErrorClass.UNKNOWN, "risposta del provider non valida")
        text = payload.get("output_text")
        if not isinstance(text, str) or not text:
            chunks: list[str] = []
            for item in payload.get("output") or []:
                if not isinstance(item, dict):
                    continue
                for part in item.get("content") or []:
                    if isinstance(part, dict) and part.get("type") == "output_text":
                        chunks.append(str(part.get("text", "")))
            text = "".join(chunks)
        usage_raw = payload.get("usage") or {}
        usage = Usage(
            tokens_in=int(usage_raw.get("input_tokens") or 0),
            tokens_out=int(usage_raw.get("output_tokens") or 0),
            tokens_cache=int((usage_raw.get("input_tokens_details") or {}).get("cached_tokens") or 0)
            if isinstance(usage_raw.get("input_tokens_details"), dict)
            else 0,
        )
        return CompletionResult(
            text=text,
            model=str(payload.get("model") or request.model),
            usage=usage,
            finish_reason=str(payload.get("status") or "") or None,
            raw_id=str(payload.get("id")) if payload.get("id") else None,
        )


# =========================================================================
# Anthropic Messages
# =========================================================================
class AnthropicMessagesAdapter(ProviderAdapter):
    kind = "anthropic_messages"
    default_base_url = "https://api.anthropic.com"
    default_auth_scheme = "x-api-key"
    supports_streaming = True
    ANTHROPIC_VERSION = "2023-06-01"

    def _headers(self, call: AdapterCall) -> dict[str, str]:
        headers = self._auth_headers(call)
        headers["anthropic-version"] = self.ANTHROPIC_VERSION
        return headers

    def list_models(self, call: AdapterCall) -> list[ModelInfo]:
        with self._client(call, self._headers(call)) as client:
            payload = self._json(self._request(client, "GET", f"{self._base(call)}/v1/models"))
        data = payload.get("data") if isinstance(payload, dict) else None
        return [
            ModelInfo(
                model_id=str(item["id"]),
                display_name=str(item.get("display_name") or item["id"]),
                capabilities=ModelCapabilities(chat=True, streaming=self.supports_streaming),
            )
            for item in data or []
            if isinstance(item, dict) and item.get("id")
        ]

    def _messages_request_body(self, request: CompletionRequest) -> dict[str, Any]:
        system_parts: list[str] = []
        messages: list[dict[str, Any]] = []
        for message in request.messages:
            if message.role == "system":
                system_parts.append(message.content)
            elif message.role == "tool":
                messages.append(
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "tool_result",
                                "tool_use_id": message.tool_call_id or "",
                                "content": message.content,
                            }
                        ],
                    }
                )
            elif message.role == "assistant" and message.tool_calls:
                blocks: list[dict[str, Any]] = []
                if message.content:
                    blocks.append({"type": "text", "text": message.content})
                for tc in message.tool_calls:
                    blocks.append({"type": "tool_use", "id": tc.id, "name": tc.name, "input": tc.arguments})
                messages.append({"role": "assistant", "content": blocks})
            else:
                messages.append(
                    {
                        "role": "assistant" if message.role == "assistant" else "user",
                        "content": message.content,
                    }
                )
        if not messages:
            raise ProviderError(ErrorClass.INVALID_REQUEST, "nessun messaggio utente per Anthropic")
        body: dict[str, Any] = {
            "model": request.model,
            "max_tokens": request.max_tokens or 256,
            "messages": messages,
        }
        if system_parts:
            body["system"] = "\n".join(system_parts)
        if request.temperature is not None:
            body["temperature"] = request.temperature
        if request.tools:
            body["tools"] = [
                {"name": tool.name, "description": tool.description, "input_schema": tool.parameters}
                for tool in request.tools
            ]
        return body

    def complete(self, call: AdapterCall, request: CompletionRequest) -> CompletionResult:
        body = self._messages_request_body(request)
        with self._client(call, self._headers(call)) as client:
            payload = self._json(
                self._request(
                    client,
                    "POST",
                    f"{self._base(call)}/v1/messages",
                    json=body,
                    headers={"Content-Type": "application/json"},
                )
            )
        if not isinstance(payload, dict):
            raise ProviderError(ErrorClass.UNKNOWN, "risposta del provider non valida")
        texts: list[str] = []
        tool_calls: list[ToolCall] = []
        for block in payload.get("content") or []:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "text":
                texts.append(str(block.get("text", "")))
            elif block.get("type") == "tool_use":
                tool_calls.append(
                    ToolCall(
                        id=str(block.get("id") or f"call_{len(tool_calls)}"),
                        name=str(block.get("name") or ""),
                        arguments=dict(block.get("input") or {}),
                    )
                )
        usage_raw = payload.get("usage") or {}
        usage = Usage(
            tokens_in=int(usage_raw.get("input_tokens") or 0),
            tokens_out=int(usage_raw.get("output_tokens") or 0),
            tokens_cache=int(usage_raw.get("cache_read_input_tokens") or 0),
        )
        return CompletionResult(
            text="".join(texts),
            model=str(payload.get("model") or request.model),
            usage=usage,
            finish_reason=str(payload.get("stop_reason") or "") or None,
            raw_id=str(payload.get("id")) if payload.get("id") else None,
            tool_calls=tuple(tool_calls),
        )

    def stream(self, call: AdapterCall, request: CompletionRequest) -> Iterator[StreamEvent]:
        """Streaming Messages API (SSE): delta testo, tool_use accumulato, usage."""

        body = self._messages_request_body(request)
        body["stream"] = True
        usage = Usage()
        model = request.model
        finish_reason: str | None = None
        tool_acc: dict[int, dict[str, Any]] = {}
        try:
            with (
                self._client(call, self._headers(call)) as client,
                client.stream(
                    "POST",
                    f"{self._base(call)}/v1/messages",
                    json=body,
                    headers={"Content-Type": "application/json", "Accept": "text/event-stream"},
                ) as response,
            ):
                if not 200 <= response.status_code < 300:
                    response.read()
                    raise error_from_response(response)
                for line in response.iter_lines():
                    if not line or not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if not data:
                        continue
                    try:
                        chunk = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    if not isinstance(chunk, dict):
                        continue
                    chunk_type = chunk.get("type")
                    if chunk_type == "message_start":
                        message = chunk.get("message") or {}
                        if isinstance(message, dict):
                            if message.get("model"):
                                model = str(message["model"])
                            u = message.get("usage") or {}
                            if isinstance(u, dict):
                                usage = Usage(
                                    tokens_in=int(u.get("input_tokens") or 0),
                                    tokens_out=int(u.get("output_tokens") or 0),
                                    tokens_cache=int(u.get("cache_read_input_tokens") or 0),
                                )
                    elif chunk_type == "content_block_start":
                        index = int(chunk.get("index") or 0)
                        block = chunk.get("content_block") or {}
                        if isinstance(block, dict):
                            if block.get("type") == "tool_use":
                                tool_id = str(block.get("id") or f"call_{index}")
                                name = str(block.get("name") or "")
                                initial = block.get("input")
                                tool_acc[index] = {
                                    "id": tool_id,
                                    "name": name,
                                    "input": dict(initial) if isinstance(initial, dict) else {},
                                    "json": "",
                                }
                                yield StreamEvent(
                                    "tool_call_start", {"index": index, "id": tool_id, "name": name}
                                )
                            elif block.get("type") == "text" and block.get("text"):
                                yield StreamEvent("text_delta", {"delta": str(block["text"])})
                    elif chunk_type == "content_block_delta":
                        index = int(chunk.get("index") or 0)
                        delta = chunk.get("delta") or {}
                        if not isinstance(delta, dict):
                            continue
                        delta_type = delta.get("type")
                        if delta_type == "text_delta" and delta.get("text"):
                            yield StreamEvent("text_delta", {"delta": str(delta["text"])})
                        elif delta_type == "input_json_delta" and index in tool_acc:
                            piece = str(delta.get("partial_json") or "")
                            if piece:
                                tool_acc[index]["json"] += piece
                                yield StreamEvent(
                                    "tool_call_delta",
                                    {
                                        "index": index,
                                        "id": tool_acc[index]["id"],
                                        "delta": piece,
                                    },
                                )
                        elif delta_type == "thinking_delta" and delta.get("thinking"):
                            yield StreamEvent("reasoning_delta", {"delta": str(delta["thinking"])})
                    elif chunk_type == "message_delta":
                        delta = chunk.get("delta") or {}
                        if isinstance(delta, dict) and delta.get("stop_reason"):
                            finish_reason = str(delta["stop_reason"])
                        u = chunk.get("usage") or {}
                        if isinstance(u, dict) and u.get("output_tokens") is not None:
                            usage = Usage(
                                tokens_in=usage.tokens_in,
                                tokens_out=int(u.get("output_tokens") or 0),
                                tokens_cache=usage.tokens_cache,
                            )
                    elif chunk_type == "error":
                        error = chunk.get("error") or {}
                        message_text = (
                            str(error.get("message") or "errore Anthropic")
                            if isinstance(error, dict)
                            else "errore Anthropic"
                        )
                        raise ProviderError(ErrorClass.UNKNOWN, message_text)
        except ProviderError:
            raise
        except httpx.TimeoutException as exc:
            raise ProviderError(ErrorClass.TIMEOUT, "timeout dello stream") from exc
        except httpx.HTTPError as exc:
            raise ProviderError(ErrorClass.NETWORK, f"errore di rete: {type(exc).__name__}") from exc
        tool_calls: list[ToolCall] = []
        for index in sorted(tool_acc):
            entry = tool_acc[index]
            raw_args = str(entry["json"])
            if raw_args.strip():
                try:
                    parsed = json.loads(raw_args)
                except json.JSONDecodeError as exc:
                    raise ProviderError(ErrorClass.UNKNOWN, "argomenti tool non JSON") from exc
                arguments = parsed if isinstance(parsed, dict) else {}
            else:
                arguments = dict(entry["input"])
            tool_call = ToolCall(id=entry["id"], name=entry["name"], arguments=arguments)
            tool_calls.append(tool_call)
            yield StreamEvent(
                "tool_call_end",
                {
                    "index": index,
                    "id": tool_call.id,
                    "name": tool_call.name,
                    "arguments": arguments,
                },
            )
        yield StreamEvent(
            "done",
            {
                "model": model,
                "finish_reason": finish_reason,
                "usage": usage.to_dict(),
                "cost_usd": None,
                "tool_calls": [
                    {"id": tool_call.id, "name": tool_call.name, "arguments": dict(tool_call.arguments)}
                    for tool_call in tool_calls
                ],
            },
        )


# =========================================================================
# Google Gemini (generateContent)
# =========================================================================
class GeminiAdapter(ProviderAdapter):
    kind = "gemini"
    default_base_url = "https://generativelanguage.googleapis.com"
    default_auth_scheme = "x-goog-api-key"
    supports_streaming = False

    def list_models(self, call: AdapterCall) -> list[ModelInfo]:
        with self._client(call, self._auth_headers(call)) as client:
            payload = self._json(
                self._request(client, "GET", f"{self._base(call)}/v1beta/models?pageSize=1000")
            )
        items = payload.get("models") if isinstance(payload, dict) else None
        models: list[ModelInfo] = []
        for item in items or []:
            if not isinstance(item, dict) or not item.get("name"):
                continue
            raw_name = str(item["name"])
            model_id = raw_name.split("/", 1)[1] if raw_name.startswith("models/") else raw_name
            methods = item.get("supportedGenerationMethods") or []
            chat_supported = not methods or "generateContent" in methods
            if not chat_supported:
                continue
            caps = ModelCapabilities(
                chat=True,
                streaming=False,
                context_window=_positive_int(item.get("inputTokenLimit")),
                max_output=_positive_int(item.get("outputTokenLimit")),
            )
            models.append(
                ModelInfo(
                    model_id=model_id,
                    display_name=str(item.get("displayName") or model_id),
                    capabilities=caps,
                )
            )
        return models

    def complete(self, call: AdapterCall, request: CompletionRequest) -> CompletionResult:
        contents: list[dict[str, Any]] = []
        system_parts: list[str] = []
        for message in request.messages:
            if message.role == "system":
                system_parts.append(message.content)
                continue
            if message.role == "tool":
                contents.append(
                    {
                        "role": "user",
                        "parts": [
                            {
                                "functionResponse": {
                                    "name": message.name or "tool",
                                    "response": {"result": message.content},
                                }
                            }
                        ],
                    }
                )
            elif message.role == "assistant" and message.tool_calls:
                parts: list[dict[str, Any]] = []
                if message.content:
                    parts.append({"text": message.content})
                for tc in message.tool_calls:
                    parts.append({"functionCall": {"name": tc.name, "args": tc.arguments}})
                contents.append({"role": "model", "parts": parts})
            else:
                contents.append(
                    {
                        "role": "model" if message.role == "assistant" else "user",
                        "parts": [{"text": message.content}],
                    }
                )
        if not contents:
            raise ProviderError(ErrorClass.INVALID_REQUEST, "nessun messaggio utente per Gemini")
        body: dict[str, Any] = {"contents": contents}
        if system_parts:
            body["systemInstruction"] = {"parts": [{"text": "\n".join(system_parts)}]}
        if request.max_tokens is not None:
            body["generationConfig"] = {"maxOutputTokens": request.max_tokens}
        if request.tools:
            body["tools"] = [
                {
                    "functionDeclarations": [
                        {
                            "name": tool.name,
                            "description": tool.description,
                            "parameters": tool.parameters,
                        }
                        for tool in request.tools
                    ]
                }
            ]
        with self._client(call, self._auth_headers(call)) as client:
            payload = self._json(
                self._request(
                    client,
                    "POST",
                    f"{self._base(call)}/v1beta/models/{request.model}:generateContent",
                    json=body,
                    headers={"Content-Type": "application/json"},
                )
            )
        if not isinstance(payload, dict):
            raise ProviderError(ErrorClass.UNKNOWN, "risposta del provider non valida")
        candidates = payload.get("candidates") or []
        texts: list[str] = []
        tool_calls: list[ToolCall] = []
        finish: str | None = None
        if candidates and isinstance(candidates[0], dict):
            finish = str(candidates[0].get("finishReason") or "") or None
            content = candidates[0].get("content") or {}
            if isinstance(content, dict):
                for part in content.get("parts") or []:
                    if not isinstance(part, dict):
                        continue
                    if "text" in part:
                        texts.append(str(part.get("text", "")))
                    elif "functionCall" in part:
                        function_call = part.get("functionCall") or {}
                        if isinstance(function_call, dict):
                            tool_calls.append(
                                ToolCall(
                                    id=str(function_call.get("id") or f"call_{len(tool_calls)}"),
                                    name=str(function_call.get("name") or ""),
                                    arguments=dict(function_call.get("args") or {}),
                                )
                            )
        usage_raw = payload.get("usageMetadata") or {}
        usage = Usage(
            tokens_in=int(usage_raw.get("promptTokenCount") or 0),
            tokens_out=int(usage_raw.get("candidatesTokenCount") or 0),
            tokens_cache=int(usage_raw.get("cachedContentTokenCount") or 0),
        )
        return CompletionResult(
            text="".join(texts),
            model=str(payload.get("modelVersion") or request.model),
            usage=usage,
            finish_reason=finish,
            raw_id=str(payload.get("responseId")) if payload.get("responseId") else None,
            tool_calls=tuple(tool_calls),
        )


def _positive_int(value: object) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = int(value) if isinstance(value, (int, float, str)) else None
    except (TypeError, ValueError):
        return None
    return number if number is not None and number > 0 else None


ADAPTER_CLASSES: dict[str, type[ProviderAdapter]] = {
    "openai_chat": OpenAIChatAdapter,
    "openai_responses": OpenAIResponsesAdapter,
    "openai_compatible": OpenAICompatibleAdapter,
    "anthropic_messages": AnthropicMessagesAdapter,
    "gemini": GeminiAdapter,
    "ollama": OllamaAdapter,
    "lmstudio": LMStudioAdapter,
    "fake": FakeAdapter,
}


def monotonic_ms() -> int:
    return int(time.monotonic() * 1000)


__all__ = [
    "ADAPTER_CLASSES",
    "AdapterCall",
    "AnthropicMessagesAdapter",
    "FakeAdapter",
    "GeminiAdapter",
    "LMStudioAdapter",
    "OllamaAdapter",
    "OpenAIChatAdapter",
    "OpenAICompatibleAdapter",
    "OpenAIResponsesAdapter",
    "ProviderAdapter",
    "error_from_response",
    "monotonic_ms",
]
