"""Analysis orchestration: run the engine against a provisioned sandbox.

`start_run` builds the scope-bound guard for the sandbox, assembles a task with a goal
derived from the requested suites, and drives the engine. It keeps each run's findings
so the reporting layer can read them. Implements
`nexxr.contracts.product.AnalysisOrchestrator`.
"""

from __future__ import annotations

import secrets
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from itertools import count

from ..contracts.agents import Planner, Worker
from ..contracts.product import AnalysisRun, Sandbox, Suite
from ..contracts.stores import AssetStore, ExplorationStore, FindingRecorder
from ..db.memory import InMemoryAssetStore, InMemoryExplorationStore, InMemoryFindingRecorder
from ..engine import Engine, Task, TaskResult
from ..gate.scope import SandboxScopeAuthority
from ..guard import build_guard

Stores = tuple[ExplorationStore, AssetStore, FindingRecorder]
_COMPLETED = {"done", "stalled", "max_rounds"}


def _default_stores() -> Stores:
    return InMemoryExplorationStore(), InMemoryAssetStore(), InMemoryFindingRecorder()


def _as_suites(suites: Sequence[Suite | str]) -> tuple[Suite, ...]:
    return tuple(s if isinstance(s, Suite) else Suite(s) for s in suites)


def _goal_for(suites: tuple[Suite, ...]) -> str:
    names = ", ".join(s.value for s in suites) or "general"
    return f"Assess the sandboxed artifact for security issues across: {names}."


@dataclass
class _RunState:
    run: AnalysisRun
    findings: FindingRecorder
    result: TaskResult


class EngineAnalysisOrchestrator:
    def __init__(
        self,
        *,
        planner_factory: Callable[[], Planner],
        worker_factory: Callable[[], Worker],
        engine: Engine | None = None,
        authority=None,
        store_factory: Callable[[], Stores] = _default_stores,
        org_id: str = "",
    ) -> None:
        self._planner_factory = planner_factory
        self._worker_factory = worker_factory
        self._engine = engine or Engine()
        self._authority = authority or SandboxScopeAuthority()
        self._store_factory = store_factory
        self._org_id = org_id
        self._runs: dict[str, _RunState] = {}
        self._ids = count(1)

    async def start_run(self, sandbox: Sandbox, suites: list[Suite]) -> AnalysisRun:
        suites_norm = _as_suites(suites)
        exploration, assets, findings = self._store_factory()
        guard = build_guard(authority=self._authority, sandbox=sandbox)
        task = Task(
            id=next(self._ids), goal=_goal_for(suites_norm),
            exploration=exploration, assets=assets, findings=findings,
            planner=self._planner_factory(), worker=self._worker_factory(), hooks=guard,
        )
        result = await self._engine.run_task(task)
        status = "done" if result.status in _COMPLETED else (
            "stopped" if result.status == "cancelled" else "failed"
        )
        run_id = f"run_{secrets.token_hex(6)}"
        run = AnalysisRun(
            id=run_id, org_id=self._org_id, artifact_id=sandbox.artifact_id,
            sandbox_id=sandbox.id, suites=suites_norm, status=status,
        )
        self._runs[run_id] = _RunState(run, findings, result)
        return run

    async def status(self, run_id: str) -> AnalysisRun:
        return self._runs[run_id].run

    async def stop(self, run_id: str) -> None:
        state = self._runs.get(run_id)
        if state is not None:
            state.run = replace(state.run, status="stopped")

    def findings_for(self, run_id: str) -> FindingRecorder:
        return self._runs[run_id].findings

    def result_for(self, run_id: str) -> TaskResult:
        return self._runs[run_id].result
