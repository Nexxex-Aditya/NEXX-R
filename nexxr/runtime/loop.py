"""The agent tool-call loop.

Drives one role's conversation: build a request, call the provider, run any tool calls
through the hook chain and the tools, frame tool output as untrusted data, and repeat
until the model ends its turn, the turn cap is hit, or the token budget is spent. This
is the generic runtime every role (planner/worker/retester) runs on; it depends only on
the `nexxr.contracts` interfaces.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from ..contracts.hooks import Decision, HookChain, HookEvent, HookResult
from ..contracts.llm import LLMProvider, LLMRequest, Message, ToolSchema, Usage
from ..contracts.tools import Tool, ToolContext
from .boundary import UntrustedBoundary
from .compaction import compact
from .transcript import NullTranscript, Transcript


@dataclass
class AgentResult:
    final_text: str
    stop_reason: str              # "end_turn" | "max_turns" | "budget"
    turns: int
    tool_calls: int
    usage: Usage
    messages: list[Message] = field(default_factory=list)


def _add(a: Usage, b: Usage) -> Usage:
    return Usage(
        input_tokens=a.input_tokens + b.input_tokens,
        output_tokens=a.output_tokens + b.output_tokens,
        cache_read_tokens=a.cache_read_tokens + b.cache_read_tokens,
        cache_write_tokens=a.cache_write_tokens + b.cache_write_tokens,
    )


def _tool_result_block(call_id: str, content: str, *, is_error: bool) -> dict[str, Any]:
    return {"type": "tool_result", "tool_use_id": call_id, "content": content, "is_error": is_error}


def _as_text(content: str | list) -> str:
    return content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)


async def run_agent(
    *,
    provider: LLMProvider,
    system: str,
    user_input: str,
    context: ToolContext,
    tools: Sequence[Tool] = (),
    hooks: HookChain | None = None,
    max_turns: int = 12,
    token_budget: int | None = None,
    window_tokens: int = 0,
    boundary: UntrustedBoundary | None = None,
    transcript: Transcript | None = None,
    session_id: str = "",
) -> AgentResult:
    boundary = boundary or UntrustedBoundary()
    transcript = transcript or NullTranscript()
    tool_map = {t.name: t for t in tools}
    schemas = [ToolSchema(t.name, t.description, t.input_schema) for t in tools]
    system_full = system + (("\n\n" + boundary.intro()) if boundary.intro() else "")

    messages: list[Message] = [Message(role="user", content=user_input)]
    total = Usage()
    turns = 0
    tool_calls = 0
    final_text = ""
    stop_reason = "max_turns"

    while turns < max_turns:
        if token_budget is not None and (total.input_tokens + total.output_tokens) >= token_budget:
            stop_reason = "budget"
            break
        if window_tokens:
            messages = compact(messages, window_tokens=window_tokens)

        response = await provider.complete(
            LLMRequest(system=system_full, messages=messages, tools=schemas)
        )
        turns += 1
        total = _add(total, response.usage)
        transcript.record(session_id, {
            "type": "response", "turn": turns, "text": response.text,
            "tool_calls": [{"id": c.id, "name": c.name} for c in response.tool_calls],
            "stop_reason": response.stop_reason,
        })

        assistant_blocks: list[dict[str, Any]] = []
        if response.text:
            assistant_blocks.append({"type": "text", "text": response.text})
            final_text = response.text
        for call in response.tool_calls:
            assistant_blocks.append(
                {"type": "tool_use", "id": call.id, "name": call.name, "input": call.arguments}
            )
        messages.append(Message(role="assistant", content=assistant_blocks or response.text))

        if not response.tool_calls:
            stop_reason = "end_turn"
            break

        result_blocks: list[dict[str, Any]] = []
        for call in response.tool_calls:
            tool_calls += 1
            command = str(call.arguments.get("command", "")) if isinstance(call.arguments, dict) else ""
            decision = (
                await hooks.evaluate(
                    HookEvent(
                        task_id=context.task_id, role=context.role, tool_name=call.name,
                        arguments=call.arguments, command=command, intent_id=context.intent_id,
                    )
                )
                if hooks is not None
                else HookResult.allow()
            )

            if decision.decision in (Decision.DENY, Decision.ASK):
                note = "refused by gate" if decision.decision is Decision.DENY else "approval required; not executed"
                reason = f": {decision.reason}" if decision.reason else ""
                result_blocks.append(_tool_result_block(call.id, f"[{note}{reason}]", is_error=True))
                context.emit({"kind": "gate", "tool": call.name, "decision": decision.decision.value,
                              "by": decision.decided_by.value})
                continue

            tool = tool_map.get(call.name)
            if tool is None:
                result_blocks.append(_tool_result_block(call.id, f"[unknown tool: {call.name}]", is_error=True))
                continue

            args = (
                decision.modified_arguments
                if decision.decision is Decision.MODIFY and decision.modified_arguments is not None
                else call.arguments
            )
            try:
                result = await tool.run(context, args)
            except Exception as exc:  # a tool raising is a tool-level error, not a crash
                result_blocks.append(_tool_result_block(call.id, f"[tool error: {exc}]", is_error=True))
                continue

            text = _as_text(result.content)
            # Frame genuine tool output as untrusted data; our own error notes are trusted.
            content = text if result.is_error else boundary.frame(text)
            result_blocks.append(_tool_result_block(call.id, content, is_error=result.is_error))
            transcript.record(session_id, {"type": "tool_result", "tool": call.name, "is_error": result.is_error})

        messages.append(Message(role="user", content=result_blocks))

    return AgentResult(
        final_text=final_text, stop_reason=stop_reason, turns=turns,
        tool_calls=tool_calls, usage=total, messages=messages,
    )
