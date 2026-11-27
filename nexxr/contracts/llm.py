"""LLM provider contract.

Every agent role depends on this interface, not on a concrete SDK. A provider turns
a request (system prompt + messages + tool schemas + caps) into either a single
completion or a stream of events, and reports token usage for the engine's budget
accounting. That indirection is what lets a profile fail over between providers
mid-task.

Implementations live in `nexxr/runtime/providers/` (one per backend).
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol, runtime_checkable

Role = Literal["system", "user", "assistant", "tool"]


@dataclass(frozen=True)
class Message:
    """One conversation turn. `content` is text or a list of content blocks
    (text / tool_use / tool_result / image), so multimodal observations survive
    losslessly across turns and process restarts."""

    role: Role
    content: str | list[dict[str, Any]]
    name: str = ""


@dataclass(frozen=True)
class ToolSchema:
    """A tool advertised to the model. `input_schema` is JSON Schema."""

    name: str
    description: str
    input_schema: dict[str, Any]


@dataclass(frozen=True)
class Usage:
    """Token accounting, including cache reads/writes, for budget enforcement."""

    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0


@dataclass(frozen=True)
class LLMRequest:
    system: str
    messages: Sequence[Message]
    tools: Sequence[ToolSchema] = ()
    max_tokens: int | None = None       # None = provider/profile default
    temperature: float | None = None
    stop: Sequence[str] = ()
    extra: dict[str, Any] = field(default_factory=dict)  # per-provider knobs


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class LLMResponse:
    text: str
    tool_calls: list[ToolCall]
    usage: Usage
    stop_reason: str                     # "end_turn" | "tool_use" | "max_tokens" | ...
    raw: dict[str, Any] = field(default_factory=dict)  # for the llm-records view


@dataclass(frozen=True)
class TextDelta:
    text: str


@dataclass(frozen=True)
class ToolCallDelta:
    index: int
    id: str | None
    name: str | None
    arguments_delta: str


@dataclass(frozen=True)
class StreamDone:
    response: LLMResponse


StreamEvent = TextDelta | ToolCallDelta | StreamDone


class ProviderError(Exception):
    """Transport/provider failure. `retryable` separates external jitter (the engine
    reruns with backoff) from a deterministic refusal that must not be replayed."""

    def __init__(self, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.retryable = retryable


@runtime_checkable
class LLMProvider(Protocol):
    name: str

    async def complete(self, request: LLMRequest) -> LLMResponse:
        """Non-streaming call."""
        ...

    def stream(self, request: LLMRequest) -> AsyncIterator[StreamEvent]:
        """Streaming call: yields deltas then a final `StreamDone`."""
        ...
