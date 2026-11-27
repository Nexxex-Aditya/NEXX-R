"""Anthropic (and Anthropic-compatible) provider.

Integration-gated: ``anthropic`` is imported lazily, so this module imports without the
SDK present. Construct ``AnthropicProvider`` only when the SDK and an API key exist.
Exercised by opt-in real-model tests, never by the default suite.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from ...contracts.llm import (
    LLMRequest,
    LLMResponse,
    ProviderError,
    StreamDone,
    StreamEvent,
    ToolCall,
    Usage,
)
from ._translate import anthropic_tools, to_anthropic_messages


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, model: str, *, api_key: str = "", base_url: str = "", client=None) -> None:
        self.model = model
        self._api_key = api_key
        self._base_url = base_url
        self._client = client

    def _get_client(self):
        if self._client is not None:
            return self._client
        try:
            import anthropic
        except ImportError as exc:  # pragma: no cover - env-dependent
            raise RuntimeError("the 'anthropic' package is required for AnthropicProvider") from exc
        kwargs: dict = {}
        if self._api_key:
            kwargs["api_key"] = self._api_key
        if self._base_url:
            kwargs["base_url"] = self._base_url
        self._client = anthropic.AsyncAnthropic(**kwargs)
        return self._client

    async def complete(self, request: LLMRequest) -> LLMResponse:
        client = self._get_client()
        try:
            resp = await client.messages.create(
                model=self.model,
                system=request.system or None,
                messages=to_anthropic_messages(request.messages),
                tools=anthropic_tools(request.tools),
                max_tokens=request.max_tokens or 4096,
                **({"temperature": request.temperature} if request.temperature is not None else {}),
            )
        except Exception as exc:  # pragma: no cover - network
            raise ProviderError(str(exc), retryable=True) from exc
        return _from_anthropic(resp)

    async def stream(self, request: LLMRequest) -> AsyncIterator[StreamEvent]:  # pragma: no cover
        # Minimal: fall back to a single completion framed as one StreamDone.
        yield StreamDone(await self.complete(request))


def _from_anthropic(resp) -> LLMResponse:  # pragma: no cover - needs the SDK
    text_parts: list[str] = []
    tool_calls: list[ToolCall] = []
    for block in getattr(resp, "content", []) or []:
        btype = getattr(block, "type", None)
        if btype == "text":
            text_parts.append(getattr(block, "text", ""))
        elif btype == "tool_use":
            tool_calls.append(
                ToolCall(id=block.id, name=block.name, arguments=dict(block.input or {}))
            )
    usage = getattr(resp, "usage", None)
    return LLMResponse(
        text="".join(text_parts),
        tool_calls=tool_calls,
        usage=Usage(
            input_tokens=getattr(usage, "input_tokens", 0) if usage else 0,
            output_tokens=getattr(usage, "output_tokens", 0) if usage else 0,
        ),
        stop_reason=getattr(resp, "stop_reason", "end_turn") or "end_turn",
    )
