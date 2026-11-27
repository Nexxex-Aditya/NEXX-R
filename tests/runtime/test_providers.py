"""Provider adapters: canonical <-> wire translation, and the OpenAI adapter's request
build + response parse exercised against an injected fake client.

No network and no API keys: the real adapter code (`_to_openai_messages`, `openai_tools`,
`complete`, `_from_openai`) runs against a stub client, so the provider path is validated
without any paid call. Live-provider calls require a key and are intentionally not made here.
"""

from __future__ import annotations

from types import SimpleNamespace

from nexxr.contracts.llm import LLMRequest, Message, ToolCall, ToolSchema
from nexxr.runtime.providers._translate import (
    anthropic_tools,
    blocks,
    openai_tools,
    to_anthropic_messages,
)
from nexxr.runtime.providers.openai import OpenAIProvider


def test_blocks_normalises_text_and_list() -> None:
    assert blocks("hi") == [{"type": "text", "text": "hi"}]
    seq = [{"type": "tool_use", "id": "t1", "name": "x", "input": {}}]
    assert blocks(seq) == seq


def test_to_anthropic_messages_maps_roles_and_blocks() -> None:
    msgs = [
        Message(role="user", content="probe"),
        Message(role="assistant", content=[{"type": "text", "text": "ok"}]),
    ]
    assert to_anthropic_messages(msgs) == [
        {"role": "user", "content": [{"type": "text", "text": "probe"}]},
        {"role": "assistant", "content": [{"type": "text", "text": "ok"}]},
    ]


def test_tool_schemas_translate_per_provider() -> None:
    tools = [ToolSchema("add_finding", "record a finding", {"type": "object"})]
    assert anthropic_tools(tools) == [
        {"name": "add_finding", "description": "record a finding", "input_schema": {"type": "object"}}
    ]
    assert openai_tools(tools) == [
        {
            "type": "function",
            "function": {"name": "add_finding", "description": "record a finding", "parameters": {"type": "object"}},
        }
    ]


class _FakeCompletions:
    def __init__(self, captured: dict) -> None:
        self._captured = captured

    async def create(self, **kwargs):
        self._captured.update(kwargs)
        tc = SimpleNamespace(
            id="call_1", type="function",
            function=SimpleNamespace(name="add_finding", arguments='{"severity": "high"}'),
        )
        message = SimpleNamespace(content="done", tool_calls=[tc])
        choice = SimpleNamespace(message=message, finish_reason="tool_calls")
        usage = SimpleNamespace(prompt_tokens=11, completion_tokens=7)
        return SimpleNamespace(choices=[choice], usage=usage)


class _FakeClient:
    def __init__(self, captured: dict) -> None:
        self.chat = SimpleNamespace(completions=_FakeCompletions(captured))


async def test_openai_adapter_builds_request_and_parses_response() -> None:
    captured: dict = {}
    provider = OpenAIProvider("gpt-x", client=_FakeClient(captured))
    request = LLMRequest(
        system="you are a scanner",
        messages=[Message(role="user", content="probe /login")],
        tools=[ToolSchema("add_finding", "record", {"type": "object"})],
        max_tokens=256,
        temperature=0.0,
    )

    resp = await provider.complete(request)

    # request is built correctly from the canonical shape
    assert captured["model"] == "gpt-x"
    assert captured["messages"][0] == {"role": "system", "content": "you are a scanner"}
    assert captured["messages"][1] == {"role": "user", "content": "probe /login"}
    assert captured["tools"][0]["function"]["name"] == "add_finding"
    assert captured["max_tokens"] == 256
    assert captured["temperature"] == 0.0

    # response is parsed back into the canonical LLMResponse
    assert resp.text == "done"
    assert resp.tool_calls == [ToolCall(id="call_1", name="add_finding", arguments={"severity": "high"})]
    assert resp.usage.input_tokens == 11
    assert resp.usage.output_tokens == 7
    assert resp.stop_reason == "tool_calls"


async def test_openai_adapter_maps_tool_use_and_tool_result_turns() -> None:
    captured: dict = {}
    provider = OpenAIProvider("gpt-x", client=_FakeClient(captured))
    request = LLMRequest(
        system="",
        messages=[
            Message(role="assistant", content=[
                {"type": "text", "text": "calling"},
                {"type": "tool_use", "id": "call_9", "name": "http_get", "input": {"path": "/login"}},
            ]),
            Message(role="user", content=[
                {"type": "tool_result", "tool_use_id": "call_9", "content": "200 OK"},
            ]),
        ],
    )

    await provider.complete(request)

    sent = captured["messages"]
    assert sent[0]["role"] == "assistant"
    assert sent[0]["tool_calls"][0]["function"]["name"] == "http_get"
    assert sent[1] == {"role": "tool", "tool_call_id": "call_9", "content": "200 OK"}
