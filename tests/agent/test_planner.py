"""Planner role: queues intents and proves goals via its tools (Phase 4)."""

from __future__ import annotations

from nexxr.agent import Planner
from nexxr.contracts.agents import Planner as PlannerProto
from nexxr.db.memory import InMemoryAssetStore, InMemoryExplorationStore
from nexxr.runtime.providers.fake import FakeProvider, text_response, tool_response


def _noop(_r) -> None:
    return None


def test_planner_satisfies_protocol() -> None:
    assert isinstance(Planner(FakeProvider([])), PlannerProto)


async def test_planner_queues_an_intent() -> None:
    exploration = InMemoryExplorationStore()
    exploration.seed_goal("prove /login is safe")
    provider = FakeProvider([
        tool_response("add_intent", {"text": "probe /login for reflection", "priority": 5}),
        text_response("queued one step"),
    ])
    outcome = await Planner(provider).plan(
        task_id=1, assets=InMemoryAssetStore(), exploration=exploration,
        goal="prove /login is safe", triggers=[], hooks=None, emit=_noop,
    )
    assert outcome.goal_met is False
    frontier = await exploration.frontier(10)
    assert len(frontier) == 1
    assert "probe /login" in frontier[0].payload["text"]


async def test_planner_proves_goal() -> None:
    exploration = InMemoryExplorationStore()
    exploration.seed_goal("prove /login is safe")  # goal id 1
    provider = FakeProvider([
        tool_response("prove_goal", {"goal_id": 1, "evidence": "no auth bypass across 20 probes"}),
        text_response("done"),
    ])
    outcome = await Planner(provider).plan(
        task_id=1, assets=InMemoryAssetStore(), exploration=exploration,
        goal="prove /login is safe", triggers=[], hooks=None, emit=_noop,
    )
    assert outcome.goal_met is True
    assert "no auth bypass" in outcome.reason
    assert await exploration.has_open_goal() is False
