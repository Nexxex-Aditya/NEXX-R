"""Guard — binds the gate into the runtime's pre-tool-use hook chain.

Assembles, per role, the hooks that run before every tool call:

  * ``AuditHook``  — records the attempt (observational; always allows).
  * ``RulesHook``  — applies operator allow/deny/ask rules to the command.
  * ``ScopeHook``  — denies any network target that is not the sandboxed artifact,
    and denies **all** targets when no sandbox is set (deny-by-default).

An explicit allow rule means "do not deny here", not "bypass scope": the scope boundary
always applies. Anything the chain cannot reason about fails closed.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from ..contracts.hooks import Decider, Decision, HookChain, HookEvent, HookResult
from ..contracts.product import Sandbox
from ..gate.rules import RuleSet

DEFAULT_TARGET_KEYS: tuple[str, ...] = ("url", "target", "endpoint", "host", "uri")


def _targets(arguments: Any, keys: Sequence[str]) -> list[str]:
    if not isinstance(arguments, dict):
        return []
    return [str(arguments[k]) for k in keys if arguments.get(k)]


class AuditHook:
    def __init__(self, sink: Callable[[dict[str, Any]], None]) -> None:
        self._sink = sink

    async def pre_tool_use(self, event: HookEvent) -> HookResult:
        self._sink({
            "task_id": event.task_id, "role": event.role, "tool": event.tool_name,
            "command": event.command, "arguments": event.arguments,
        })
        return HookResult.allow(Decider.SYSTEM)


class RulesHook:
    def __init__(self, ruleset: RuleSet) -> None:
        self._ruleset = ruleset

    async def pre_tool_use(self, event: HookEvent) -> HookResult:
        command = event.command
        if not command and isinstance(event.arguments, dict):
            command = str(event.arguments.get("command", ""))
        if not command:
            return HookResult.allow()
        return self._ruleset.evaluate(command) or HookResult.allow()


class ScopeHook:
    """Enforces that network targets are the sandboxed artifact only."""

    def __init__(
        self,
        authority: Any,
        sandbox: Sandbox | None,
        target_keys: Sequence[str] = DEFAULT_TARGET_KEYS,
    ) -> None:
        self._authority = authority
        self._sandbox = sandbox
        self._keys = tuple(target_keys)

    async def pre_tool_use(self, event: HookEvent) -> HookResult:
        targets = _targets(event.arguments, self._keys)
        if not targets:
            return HookResult.allow()  # no network target we can see
        if self._sandbox is None:
            return HookResult(Decision.DENY, Decider.SYSTEM, reason="no sandbox: all targets out of scope")
        for target in targets:
            if not self._authority.is_in_scope(self._sandbox, target):
                return HookResult(Decision.DENY, Decider.SYSTEM, reason=f"target out of scope: {target}")
        return HookResult.allow()


def build_guard(
    *,
    authority: Any,
    sandbox: Sandbox | None,
    ruleset: RuleSet | None = None,
    audit: Callable[[dict[str, Any]], None] | None = None,
    target_keys: Sequence[str] = DEFAULT_TARGET_KEYS,
) -> HookChain:
    hooks: list[Any] = []
    if audit is not None:
        hooks.append(AuditHook(audit))
    if ruleset is not None:
        hooks.append(RulesHook(ruleset))
    hooks.append(ScopeHook(authority, sandbox, target_keys))
    return HookChain(hooks)
