"""The orchestration engine: end-to-end loop + termination paths (Phase 5 exit gate)."""

from __future__ import annotations

from nexxr.agent import Planner, Worker
from nexxr.db.memory import (
    InMemoryAssetStore,
    InMemoryExplorationStore,
    InMemoryFindingRecorder,
)
from nexxr.engine import Engine, Task
from nexxr.runtime.providers.fake import FakeProvider, text_response, tool_response


def _task(planner_provider, worker_provider, goal: str = "prove /login is safe") -> Task:
    return Task(
        id=1, goal=goal,
        exploration=InMemoryExplorationStore(), assets=InMemoryAssetStore(),
        findings=InMemoryFindingRecorder(),
        planner=Planner(planner_provider), worker=Worker(worker_provider),
    )


async def test_full_goal_to_finding_loop() -> None:
    # round 1: planner queues an intent; the worker reports a finding.
    # round 2: planner proves the goal, citing the finding.
    planner = FakeProvider([
        tool_response("add_intent", {"text": "probe /login for reflection"}),
        text_response("queued one step"),
        tool_response("prove_goal", {"goal_id": 1, "evidence": "reflected XSS found and reported"}),
        text_response("goal met"),
    ])
    worker = FakeProvider([
        tool_response("add_finding", {"summary": "Reflected XSS in /login", "severity": "high"}),
        text_response("intent handled"),
    ])
    task = _task(planner, worker)

    result = await Engine().run_task(task)

    assert result.status == "done"
    assert result.goal_met is True
    assert result.rounds == 2
    assert result.findings == 1
    recorded = await task.findings.list_findings()
    assert recorded[0].severity == "high"
    # the intent node (id 2; the goal is id 1) was claimed and settled done
    intent_node = await task.exploration.node_detail(2)
    assert intent_node is not None and intent_node.state == "done"
    assert await task.exploration.has_open_goal() is False


async def test_stalls_when_planner_adds_nothing() -> None:
    planner = FakeProvider([text_response("nothing worth doing")])
    task = _task(planner, FakeProvider([]))
    result = await Engine().run_task(task)
    assert result.status == "stalled"
    assert result.rounds == 1
    assert result.goal_met is False


async def test_cancelled_by_stop() -> None:
    planner = FakeProvider(lambda req, i: text_response("x"))
    task = _task(planner, FakeProvider([]))

    def hook(round_no: int) -> None:
        if round_no == 1:
            task.stop()

    result = await Engine().run_task(task, round_hook=hook)
    assert result.status == "cancelled"
    assert result.rounds == 1


async def test_max_rounds_bounds_a_nonconverging_task() -> None:
    # planner always queues a new intent and never proves the goal
    planner = FakeProvider(
        lambda req, i: (
            tool_response("add_intent", {"text": f"step {i}"}, call_id=f"c{i}")
            if i % 2 == 0
            else text_response("queued")
        )
    )
    worker = FakeProvider(lambda req, i: text_response("done"))
    result = await Engine(max_rounds=3).run_task(_task(planner, worker))
    assert result.status == "max_rounds"
    assert result.rounds == 3


async def test_concurrent_frontier_runs_every_intent() -> None:
    planner = FakeProvider([
        tool_response("add_intent", {"text": "a"}, call_id="a"),
        tool_response("add_intent", {"text": "b"}, call_id="b"),
        tool_response("add_intent", {"text": "c"}, call_id="c"),
        text_response("queued three"),
        tool_response("prove_goal", {"goal_id": 1, "evidence": "all three checked"}),
        text_response("done"),
    ])
    worker = FakeProvider(lambda req, i: text_response("checked"))
    task = _task(planner, worker)

    result = await Engine(worker_concurrency=3).run_task(task)

    assert result.status == "done"
    # intents are ids 2,3,4 (goal is 1); all were claimed and settled done
    for node_id in (2, 3, 4):
        node = await task.exploration.node_detail(node_id)
        assert node is not None and node.state == "done"
