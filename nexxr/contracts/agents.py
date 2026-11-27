"""Agent role contracts.

The roles the engine drives. Keeping them as Protocols lets the engine treat a role
as a black box, and lets the self-improvement loop reuse the *same* worker/retester
as its Actor/Verifier (see `nexxr.contracts.learning`).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

from .hooks import Hook, HookChain
from .stores import AssetStore, ExplorationStore, FindingRecorder, Node

# A role accepts a single hook, a ready-made chain, or nothing. The engine passes a
# HookChain (the assembled guard); the learning loop may pass a single Hook; tests pass
# None. Roles normalise via `nexxr.agent._util.as_chain`.
RoleHooks = Hook | HookChain | None


@dataclass(frozen=True)
class TriggerEvent:
    """The concrete change that woke a planning round (worker done / finding),
    spelled out at the top of the planner prompt. Empty list ⇒ heartbeat."""

    kind: str
    node_id: int | None = None
    detail: str = ""


@dataclass(frozen=True)
class PlanOutcome:
    goal_met: bool
    reason: str


@dataclass(frozen=True)
class WriteCounts:
    """What a worker run produced (facts/findings/assets) — feeds budget + lessons."""

    facts: int = 0
    findings: int = 0
    assets: int = 0


Emit = Callable[[dict[str, Any]], None]


@runtime_checkable
class Planner(Protocol):
    """Sole intent generator. One `plan()` per wake-up is a fresh LLM session;
    cross-wake state (the todo chain, the knowledge block) is injected by the
    engine. Reads the graph, judges goals, emits 0..N intents."""

    async def plan(
        self,
        *,
        task_id: int,
        assets: AssetStore,
        exploration: ExplorationStore,
        goal: str,
        triggers: list[TriggerEvent],
        hooks: RoleHooks,
        emit: Emit,
    ) -> PlanOutcome: ...


@runtime_checkable
class Worker(Protocol):
    """Claims ONE intent, executes it with real tools behind the gate (against the
    sandboxed artifact only), writes facts/findings back, and stops. Does not
    generate new directions."""

    async def execute(
        self,
        *,
        name: str,
        task_id: int,
        assets: AssetStore,
        exploration: ExplorationStore,
        findings: FindingRecorder,
        intent: Node,
        hooks: RoleHooks,
        emit: Emit,
    ) -> WriteCounts: ...


@runtime_checkable
class Retester(Protocol):
    """Re-runs a finding to confirm it is still reproducible. Doubles as the
    self-improvement loop's independent Verifier for security tasks."""

    async def retest(self, *, finding_id: int, conditions: dict[str, Any]) -> str:
        """Returns a verdict: 'reproduced' | 'fixed' | 'inconclusive'."""
        ...
