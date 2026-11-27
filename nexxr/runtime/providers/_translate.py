"""Shared translation between NEXX-R's canonical message blocks and provider wire
formats. The loop builds messages as content-block lists:

  * text:        {"type": "text", "text": ...}
  * tool_use:    {"type": "tool_use", "id": ..., "name": ..., "input": {...}}
  * tool_result: {"type": "tool_result", "tool_use_id": ..., "content": ..., "is_error": bool}

Both real adapters use these helpers so the canonical shape has one definition.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from ...contracts.llm import Message, ToolSchema


def blocks(content: str | list) -> list[dict[str, Any]]:
    """Normalise a message's content to a list of blocks."""
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    return list(content)


def to_anthropic_messages(messages: Sequence[Message]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for m in messages:
        role = "assistant" if m.role == "assistant" else "user"
        out.append({"role": role, "content": blocks(m.content)})
    return out


def anthropic_tools(tools: Sequence[ToolSchema]) -> list[dict[str, Any]]:
    return [{"name": t.name, "description": t.description, "input_schema": t.input_schema} for t in tools]


def openai_tools(tools: Sequence[ToolSchema]) -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {"name": t.name, "description": t.description, "parameters": t.input_schema},
        }
        for t in tools
    ]
