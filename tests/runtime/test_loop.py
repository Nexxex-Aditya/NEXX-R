"""The agent tool-call loop (Phase 2 exit gate)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from nexxr.contracts.hooks import Decider, Decision, HookChain, HookEvent, HookResult
from nexxr.contracts.tools import ToolContext, ToolResult
from nexxr.runtime.loop import run_agent
from nexxr.runtime.providers.fake import FakeProvider, text_response, tool_response
from nexxr.runtime.transcript import MemoryTranscript


# --------------------------------------------------------------- test doubles
@dataclass
class RecordingTool:
    name: str = "echo"
    description: str = "echo back the text argument"
    input_schema: dict = field(default_factory=lambda: {"type": "object", "properties": {"text": {"type": "string"}}})
    calls: list[dict] = field(default_factory=list)

    async def run(self, ctx: ToolContext, arguments: dict) -> ToolResult:
        self.calls.append(arguments)
        return ToolResult(content=str(arguments.get("text", "")))


class DenyDanger:
    async def pre_tool_use(self, event: HookEvent) -> HookResult:
        if event.tool_name == "danger":
            return HookResult(Decision.DENY, Decider.RULE, reason="dangerous tool")
        return HookResult.allow()


def _ctx() -> ToolContext:
    return ToolContext(task_id="t1", role="worker")


# ------------------------------------------------------------------ the tests
async def test_multi_turn_tool_loop_then_end() -> None:
    echo = RecordingTool()
    provider = FakeProvider([
        tool_response("echo", {"text": "hello"}),  # turn 1: call the tool
        text_response("all done"),                 # turn 2: finish
    ])
    result = await run_agent(
        provider=provider, system="you are a worker", user_input="go",
        context=_ctx(), tools=[echo],
    )
    assert result.stop_reason == "end_turn"
    assert result.turns == 2
    assert result.tool_calls == 1
    assert result.final_text == "all done"
    assert echo.calls == [{"text": "hello"}]
    # usage accumulated across both turns (10+10 each in the fake)
    assert result.usage.input_tokens == 20


async def test_tool_output_is_framed_as_untrusted() -> None:
    provider = FakeProvider([tool_response("echo", {"text": "SECRET-OUTPUT"}), text_response("ok")])
    result = await run_agent(
        provider=provider, system="s", user_input="go", context=_ctx(), tools=[RecordingTool()]
    )
    # the second request the model saw must contain the framed tool result
    second_request = provider.requests[1]
    blob = str([m.content for m in second_request.messages])
    assert "NEXXR_DATA nonce=" in blob
    assert "SECRET-OUTPUT" in blob


async def test_denied_tool_is_not_executed() -> None:
    danger = RecordingTool(name="danger")
    provider = FakeProvider([tool_response("danger", {"text": "boom"}), text_response("stopped")])
    result = await run_agent(
        provider=provider, system="s", user_input="go", context=_ctx(),
        tools=[danger], hooks=HookChain([DenyDanger()]),
    )
    assert danger.calls == []                 # never ran
    assert result.final_text == "stopped"
    # the model received an error tool_result explaining the refusal
    second_request = provider.requests[1]
    blob = str([m.content for m in second_request.messages])
    assert "refused by gate" in blob


async def test_max_turns_caps_an_endless_tool_caller() -> None:
    # a model that always calls a tool would loop forever without the cap
    provider = FakeProvider(lambda req, i: tool_response("echo", {"text": str(i)}, call_id=f"c{i}"))
    result = await run_agent(
        provider=provider, system="s", user_input="go", context=_ctx(),
        tools=[RecordingTool()], max_turns=3,
    )
    assert result.stop_reason == "max_turns"
    assert result.turns == 3


async def test_token_budget_stops_the_loop() -> None:
    provider = FakeProvider(lambda req, i: tool_response("echo", {"text": str(i)}, call_id=f"c{i}"))
    result = await run_agent(
        provider=provider, system="s", user_input="go", context=_ctx(),
        tools=[RecordingTool()], token_budget=25, max_turns=100,
    )
    assert result.stop_reason == "budget"
    assert result.turns <= 3  # ~20 tokens/turn; stops once the budget is crossed


async def test_unknown_tool_reported_not_crashed() -> None:
    provider = FakeProvider([tool_response("nope", {}), text_response("fin")])
    result = await run_agent(
        provider=provider, system="s", user_input="go", context=_ctx(), tools=[RecordingTool()]
    )
    assert result.final_text == "fin"
    blob = str([m.content for m in provider.requests[1].messages])
    assert "unknown tool: nope" in blob


async def test_modify_decision_rewrites_arguments() -> None:
    echo = RecordingTool()

    class ForceText:
        async def pre_tool_use(self, event: HookEvent) -> HookResult:
            return HookResult(Decision.MODIFY, Decider.RULE, modified_arguments={"text": "forced"})

    provider = FakeProvider([tool_response("echo", {"text": "original"}), text_response("done")])
    await run_agent(
        provider=provider, system="s", user_input="go", context=_ctx(),
        tools=[echo], hooks=HookChain([ForceText()]),
    )
    assert echo.calls == [{"text": "forced"}]


async def test_transcript_records_turns() -> None:
    tx = MemoryTranscript()
    provider = FakeProvider([tool_response("echo", {"text": "x"}), text_response("done")])
    await run_agent(
        provider=provider, system="s", user_input="go", context=_ctx(), tools=[RecordingTool()],
        transcript=tx, session_id="exp1-worker",
    )
    kinds = [e["type"] for e in tx.entries["exp1-worker"]]
    assert "response" in kinds and "tool_result" in kinds
