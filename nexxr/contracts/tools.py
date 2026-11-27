"""Tool contract.

A tool has a name, a human description, a JSON-Schema input, and an async `run`.
Every tool call is mediated by the runtime, which runs the `Hook` chain
(`nexxr.contracts.hooks`) *before* `run` and frames the result as untrusted data
*after* it.

Tool sets per role are assembled in `nexxr/agent/`. A tool never reaches the network
directly: command/HTTP tools go through the sandbox-internal recording proxy
(`nexxr.traffic`) and the pinned dialer (`nexxr.gate`), and only ever reach the
sandboxed artifact.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable


@dataclass
class ToolContext:
    """Per-call context handed to a tool. Carries identity for auditing and the
    emit callback for the activity trace."""

    task_id: str
    role: str                      # "planner" | "worker" | "retester" | ...
    intent_id: int | None = None
    work_dir: str = ""
    emit: Callable[[dict[str, Any]], None] = lambda _record: None
    values: dict[str, Any] = field(default_factory=dict)  # proxy addr, CA path, budget handle


@dataclass(frozen=True)
class ToolResult:
    """Outcome of a tool call. `content` is what the model sees — the runtime wraps
    it in the untrusted-output boundary before it re-enters the prompt. `is_error`
    marks a tool-level failure (not a transport error)."""

    content: str | list[dict[str, Any]]
    is_error: bool = False
    meta: dict[str, Any] = field(default_factory=dict)  # structured side data for the engine


@runtime_checkable
class Tool(Protocol):
    name: str
    description: str
    input_schema: dict[str, Any]

    async def run(self, ctx: ToolContext, arguments: dict[str, Any]) -> ToolResult:
        ...


ToolFn = Callable[[ToolContext, dict[str, Any]], Awaitable[ToolResult]]
