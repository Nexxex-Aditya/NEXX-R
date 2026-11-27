"""The orchestration engine: the event-driven loop collapsed into a driver.

Each round the planner judges the goal and queues intents; the engine then claims and
executes the frontier of open intents with workers (behind the gate), writing facts and
findings back; a graph change wakes the planner again. The loop ends when the goal is
proven, exploration stalls (no open intents and nothing running), the round budget is
spent, or the task is stopped.

Worker execution is sequential by default (deterministic); set ``worker_concurrency`` >1
to run independent intents together once real providers are in use.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from ..contracts.agents import Planner, Worker
from ..contracts.hooks import Hook, HookChain
from ..contracts.stores import AssetStore, ExplorationStore, FindingRecorder

RoundHook = Callable[[int], Any]


def _noop(_record: Any) -> None:
    return None


@dataclass
class Task:
    id: int
    goal: str
    exploration: ExplorationStore
    assets: AssetStore
    findings: FindingRecorder
    planner: Planner
    worker: Worker
    hooks: Hook | HookChain | None = None
    emit: Callable[[dict[str, Any]], None] = _noop
    _stopped: bool = field(default=False, init=False)

    def stop(self) -> None:
        self._stopped = True

    @property
    def stopped(self) -> bool:
        return self._stopped


@dataclass(frozen=True)
class TaskResult:
    status: str                 # done | stalled | max_rounds | cancelled
    rounds: int
    facts: int
    findings: int
    goal_met: bool
    reason: str = ""


class Engine:
    def __init__(
        self,
        *,
        max_rounds: int = 50,
        frontier_limit: int = 10,
        worker_concurrency: int = 1,
    ) -> None:
        self.max_rounds = max_rounds
        self.frontier_limit = frontier_limit
        self.worker_concurrency = max(1, worker_concurrency)

    async def run_task(self, task: Task, *, round_hook: RoundHook | None = None) -> TaskResult:
        if not await task.exploration.has_open_goal():
            await task.exploration.add_goal(task.goal)

        facts = findings = 0
        rounds = 0
        while rounds < self.max_rounds:
            if task.stopped:
                return TaskResult("cancelled", rounds, facts, findings, False)
            rounds += 1
            if round_hook is not None:
                round_hook(rounds)
            if task.stopped:
                return TaskResult("cancelled", rounds, facts, findings, False)

            outcome = await task.planner.plan(
                task_id=task.id, assets=task.assets, exploration=task.exploration,
                goal=task.goal, triggers=[], hooks=task.hooks, emit=task.emit,
            )
            task.emit({"kind": "round", "round": rounds, "goal_met": outcome.goal_met})
            if outcome.goal_met:
                return TaskResult("done", rounds, facts, findings, True, outcome.reason)

            frontier = await task.exploration.frontier(self.frontier_limit)
            if not frontier:
                # no new direction and nothing claimable -> exploration has stalled
                return TaskResult("stalled", rounds, facts, findings, False)

            got_facts, got_findings = await self._run_frontier(task, frontier)
            facts += got_facts
            findings += got_findings

        return TaskResult("max_rounds", rounds, facts, findings, False)

    async def _run_frontier(self, task: Task, frontier: list) -> tuple[int, int]:
        totals = {"facts": 0, "findings": 0}

        async def run_one(intent: Any) -> None:
            token = await task.exploration.claim_intent_token(intent.id, "worker")
            if not token:
                return  # someone else claimed it
            try:
                counts = await task.worker.execute(
                    name="worker", task_id=task.id, assets=task.assets,
                    exploration=task.exploration, findings=task.findings,
                    intent=intent, hooks=task.hooks, emit=task.emit,
                )
                totals["facts"] += counts.facts
                totals["findings"] += counts.findings
                await task.exploration.settle_intent_claim(intent.id, token, "done")
            except Exception:
                # a failed run releases the claim back to 'open' for a later retry
                await task.exploration.settle_intent_claim(intent.id, token, "open")
                raise

        if self.worker_concurrency <= 1:
            for intent in frontier:
                if task.stopped:
                    break
                await run_one(intent)
        else:
            import anyio

            limiter = anyio.Semaphore(self.worker_concurrency)

            async def _guarded(intent: Any) -> None:
                async with limiter:
                    if not task.stopped:
                        await run_one(intent)

            async with anyio.create_task_group() as group:
                for intent in frontier:
                    group.start_soon(_guarded, intent)

        return totals["facts"], totals["findings"]
