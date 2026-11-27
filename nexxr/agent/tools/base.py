"""A light adapter for defining tools as async functions.

Most role tools are small closures over the task's stores. `FunctionTool` wraps one so
it satisfies `nexxr.contracts.tools.Tool` without a bespoke class each time.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from ...contracts.tools import ToolContext, ToolResult

ToolFn = Callable[[ToolContext, dict[str, Any]], Awaitable[ToolResult]]


@dataclass
class FunctionTool:
    name: str
    description: str
    input_schema: dict[str, Any]
    fn: ToolFn

    async def run(self, ctx: ToolContext, arguments: dict[str, Any]) -> ToolResult:
        return await self.fn(ctx, arguments)


def object_schema(required: list[str] | None = None, **properties: dict) -> dict[str, Any]:
    """Build a JSON-Schema object for a tool's input."""
    schema: dict[str, Any] = {"type": "object", "properties": properties}
    if required:
        schema["required"] = required
    return schema


def ok(text: str) -> ToolResult:
    return ToolResult(content=text)


def err(text: str) -> ToolResult:
    return ToolResult(content=text, is_error=True)
