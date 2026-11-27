"""OpenAI-compatible provider (also Ollama / vLLM via ``base_url``).

Integration-gated: ``openai`` is imported lazily. Construct ``OpenAIProvider`` only when
the SDK is present. Exercised by opt-in real-model tests, never by the default suite.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator

from ...contracts.llm import (
    LLMRequest,
    LLMResponse,
    Message,
    ProviderError,
    StreamDone,
    StreamEvent,
    ToolCall,
    Usage,
)
from ._translate import blocks, openai_tools


class OpenAIProvider:
    name = "openai"

    def __init__(self, model: str, *, api_key: str = "", base_url: str = "", client=None) -> None:
        self.model = model
        self._api_key = api_key
        self._base_url = base_url
        self._client = client

    def _get_client(self):
        if self._client is not None:
            return self._client
        try:
            import openai
        except ImportError as exc:  # pragma: no cover - env-dependent
            raise RuntimeError("the 'openai' package is required for OpenAIProvider") from exc
        kwargs: dict = {}
        if self._api_key:
            kwargs["api_key"] = self._api_key
        if self._base_url:
            kwargs["base_url"] = self._base_url
        self._client = openai.AsyncOpenAI(**kwargs)
        return self._client

    async def complete(self, request: LLMRequest) -> LLMResponse:
        client = self._get_client()
        messages = _to_openai_messages(request.system, request.messages)
        try:
            resp = await client.chat.completions.create(
                model=self.model,
                messages=messages,
                tools=openai_tools(request.tools) or None,
                max_tokens=request.max_tokens or None,
                **({"temperature": request.temperature} if request.temperature is not None else {}),
            )
        except Exception as exc:  # pragma: no cover - network
            raise ProviderError(str(exc), retryable=True) from exc
        return _from_openai(resp)

    async def stream(self, request: LLMRequest) -> AsyncIterator[StreamEvent]:  # pragma: no cover
        yield StreamDone(await self.complete(request))


def _to_openai_messages(system: str, messages) -> list[dict]:  # pragma: no cover - needs the SDK
    out: list[dict] = []
    if system:
        out.append({"role": "system", "content": system})
    for m in messages:
        # Flatten canonical blocks to OpenAI's shape (text joined; tool calls/results mapped).
        parts = blocks(m.content)
        if m.role == "assistant":
            text = "".join(p.get("text", "") for p in parts if p.get("type") == "text")
            tool_calls = [
                {"id": p["id"], "type": "function",
                 "function": {"name": p["name"], "arguments": json.dumps(p.get("input", {}))}}
                for p in parts if p.get("type") == "tool_use"
            ]
            msg: dict = {"role": "assistant", "content": text or None}
            if tool_calls:
                msg["tool_calls"] = tool_calls
            out.append(msg)
        elif any(p.get("type") == "tool_result" for p in parts):
            for p in parts:
                if p.get("type") == "tool_result":
                    out.append({"role": "tool", "tool_call_id": p["tool_use_id"],
                                "content": str(p.get("content", ""))})
        else:
            out.append({"role": "user",
                        "content": "".join(p.get("text", "") for p in parts if p.get("type") == "text")})
    return out


def _from_openai(resp) -> LLMResponse:  # pragma: no cover - needs the SDK
    choice = resp.choices[0]
    msg = choice.message
    tool_calls = [
        ToolCall(id=tc.id, name=tc.function.name, arguments=json.loads(tc.function.arguments or "{}"))
        for tc in (getattr(msg, "tool_calls", None) or [])
    ]
    usage = getattr(resp, "usage", None)
    return LLMResponse(
        text=msg.content or "",
        tool_calls=tool_calls,
        usage=Usage(
            input_tokens=getattr(usage, "prompt_tokens", 0) if usage else 0,
            output_tokens=getattr(usage, "completion_tokens", 0) if usage else 0,
        ),
        stop_reason=choice.finish_reason or "stop",
    )
