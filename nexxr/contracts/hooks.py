"""Hook contract — the safety boundary.

Before every tool call the runtime runs the registered `PreToolUse` hooks in order;
the first non-`allow` decision wins. This is where `nexxr.guard` binds the execution
gate (`nexxr.gate`: approvals + scope/target authorization). It is the mechanism
behind "autonomy with brakes" and must never be bypassed.

Decision semantics:
  * ALLOW   — run the tool.
  * DENY    — refuse; the model receives a refusal as the tool result.
  * ASK     — suspend and require a human approval (recorded with the approver).
  * MODIFY  — run, but with arguments the hook rewrote (rare).

Every decision records who decided (`human | rule | model | system`) for the audit
trail. A hook must FAIL CLOSED: if it cannot evaluate a call, it denies.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Protocol, runtime_checkable


class Decision(str, Enum):
    ALLOW = "allow"
    DENY = "deny"
    ASK = "ask"
    MODIFY = "modify"


class Decider(str, Enum):
    HUMAN = "human"
    RULE = "rule"
    MODEL = "model"
    SYSTEM = "system"


@dataclass(frozen=True)
class HookEvent:
    """A pending tool call. `command` is the shell surface for command tools (what
    the argv-prefix gate parses); empty for other tools."""

    task_id: str
    role: str
    tool_name: str
    arguments: dict[str, Any]
    command: str = ""
    intent_id: int | None = None


@dataclass(frozen=True)
class HookResult:
    decision: Decision
    decided_by: Decider = Decider.RULE
    reason: str = ""
    modified_arguments: dict[str, Any] | None = None   # for MODIFY
    approval_id: str | None = None                      # for ASK: resume handle

    @classmethod
    def allow(cls, by: Decider = Decider.RULE) -> HookResult:
        return cls(Decision.ALLOW, by)


@runtime_checkable
class Hook(Protocol):
    async def pre_tool_use(self, event: HookEvent) -> HookResult:
        ...


@dataclass
class HookChain:
    """Ordered hooks; first non-ALLOW wins. The runtime owns one chain per role.
    A denial or unmet approval short-circuits the call."""

    hooks: list[Hook] = field(default_factory=list)

    async def evaluate(self, event: HookEvent) -> HookResult:
        for hook in self.hooks:
            result = await hook.pre_tool_use(event)
            if result.decision is not Decision.ALLOW:
                return result
        return HookResult.allow(Decider.SYSTEM)
