"""Worker role: executes one intent and writes facts/findings (Phase 4 exit gate)."""

from __future__ import annotations

from nexxr.agent import Worker
from nexxr.contracts.agents import Worker as WorkerProto
from nexxr.db.memory import (
    InMemoryAssetStore,
    InMemoryExplorationStore,
    InMemoryFindingRecorder,
)
from nexxr.runtime.providers.fake import FakeProvider, text_response, tool_response


def _noop(_r) -> None:
    return None


def test_worker_satisfies_protocol() -> None:
    assert isinstance(Worker(FakeProvider([])), WorkerProto)


async def test_worker_records_fact_and_finding() -> None:
    exploration = InMemoryExplorationStore()
    assets = InMemoryAssetStore()
    findings = InMemoryFindingRecorder()
    intent_id = await exploration.add_intent({"text": "probe /login"}, 0, [], "planner")
    intent = await exploration.node_detail(intent_id)

    provider = FakeProvider([
        tool_response("record_fact", {"text": "/login reflects the 'next' parameter unescaped"}, call_id="c1"),
        tool_response("add_finding", {"summary": "Reflected XSS in /login", "severity": "high",
                                       "vuln_class": "xss"}, call_id="c2"),
        text_response("intent handled"),
    ])
    counts = await Worker(provider).execute(
        name="worker-a", task_id=1, assets=assets, exploration=exploration,
        findings=findings, intent=intent, hooks=None, emit=_noop,
    )
    assert counts.facts == 1
    assert counts.findings == 1
    recorded = await findings.list_findings()
    assert len(recorded) == 1
    assert recorded[0].severity == "high"
    assert recorded[0].node_id == intent_id  # finding anchored to the intent node


async def test_worker_counts_are_zero_when_nothing_written() -> None:
    exploration = InMemoryExplorationStore()
    intent_id = await exploration.add_intent({"text": "look around"}, 0, [], "planner")
    intent = await exploration.node_detail(intent_id)
    provider = FakeProvider([text_response("nothing of note")])
    counts = await Worker(provider).execute(
        name="w", task_id=1, assets=InMemoryAssetStore(), exploration=exploration,
        findings=InMemoryFindingRecorder(), intent=intent, hooks=None, emit=_noop,
    )
    assert (counts.facts, counts.findings, counts.assets) == (0, 0, 0)
