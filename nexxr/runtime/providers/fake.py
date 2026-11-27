"""A scripted, deterministic LLMProvider for tests and offline development.

Give it a list of ``LLMResponse`` (returned in order) or a callable
``(request, call_index) -> LLMResponse``. It records the requests it received so a test
can assert what the loop sent. No network, no keys.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Callable, Sequence

from ...contracts.llm import (
    LLMRequest,
    LLMResponse,
    ProviderError,
    StreamDone,
    StreamEvent,
    TextDelta,
    ToolCall,
    ToolCallDelta,
    Usage,
)

_DEFAULT_USAGE = Usage(input_tokens=10, output_tokens=10)

Script = Sequence[LLMResponse] | Callable[[LLMRequest, int], LLMResponse]


def text_response(text: str, *, usage: Usage = _DEFAULT_USAGE) -> LLMResponse:
    """An end-of-turn response with no tool calls."""
    return LLMResponse(text=text, tool_calls=[], usage=usage, stop_reason="end_turn")


def tool_response(
    name: str, arguments: dict, *, call_id: str = "call_1", text: str = "", usage: Usage = _DEFAULT_USAGE
) -> LLMResponse:
    """A response that asks to call one tool."""
    return LLMResponse(
        text=text,
        tool_calls=[ToolCall(id=call_id, name=name, arguments=arguments)],
        usage=usage,
        stop_reason="tool_use",
    )


class FakeProvider:
    name = "fake"

    def __init__(self, script: Script) -> None:
        self._script = script
        self._calls = 0
        self.requests: list[LLMRequest] = []

    @property
    def call_count(self) -> int:
        return self._calls

    async def complete(self, request: LLMRequest) -> LLMResponse:
        self.requests.append(request)
        index = self._calls
        self._calls += 1
        if callable(self._script):
            return self._script(request, index)
        if index >= len(self._script):
            raise ProviderError("fake provider script exhausted", retryable=False)
        return self._script[index]

    async def stream(self, request: LLMRequest) -> AsyncIterator[StreamEvent]:
        response = await self.complete(request)
        if response.text:
            yield TextDelta(response.text)
        for i, call in enumerate(response.tool_calls):
            yield ToolCallDelta(
                index=i, id=call.id, name=call.name, arguments_delta=json.dumps(call.arguments)
            )
        yield StreamDone(response)
