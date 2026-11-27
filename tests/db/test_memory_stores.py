"""In-memory store semantics (Phase 1). These are the reference the Postgres stores
must match. Also confirms the stores satisfy the contract Protocols."""

from __future__ import annotations

import pytest

from nexxr.contracts.stores import AssetStore, ExplorationStore, FindingRecorder, NodeKind
from nexxr.db.memory import (
    InMemoryAssetStore,
    InMemoryExplorationStore,
    InMemoryFindingRecorder,
)


def test_stores_satisfy_protocols() -> None:
    assert isinstance(InMemoryAssetStore(), AssetStore)
    assert isinstance(InMemoryExplorationStore(), ExplorationStore)
    assert isinstance(InMemoryFindingRecorder(), FindingRecorder)


# --------------------------------------------------------------------- assets
async def test_assets_insert_dedup_and_list() -> None:
    store = InMemoryAssetStore()
    first = await store.insert_assets(1, [{"kind": "endpoint", "value": "/login"}])
    again = await store.insert_assets(1, [{"kind": "endpoint", "value": "/login"}])
    assert first == again  # deduped: same id
    await store.insert_assets(1, [{"kind": "endpoint", "value": "/admin"}])
    hits = await store.list_assets("admin")
    assert [a.value for a in hits] == ["/admin"]


async def test_assets_dedup_is_per_artifact() -> None:
    store = InMemoryAssetStore()
    a = await store.insert_assets(1, [{"kind": "endpoint", "value": "/x"}])
    b = await store.insert_assets(2, [{"kind": "endpoint", "value": "/x"}])
    assert a != b  # same value, different artifact -> distinct assets


# ---------------------------------------------------------------- exploration
async def test_intent_lifecycle_claim_and_settle() -> None:
    store = InMemoryExplorationStore()
    store.seed_goal("prove the login is safe")
    assert await store.has_open_goal() is True

    intent_id = await store.add_intent({"text": "probe /login"}, priority=5, anchors=[], origin="planner")
    frontier = await store.frontier(10)
    assert [n.id for n in frontier] == [intent_id]
    assert await store.has_active_intent() is True  # open counts as active

    token = await store.claim_intent_token(intent_id, "worker-a")
    assert token
    # once claimed (running), it leaves the frontier and cannot be re-claimed
    assert await store.frontier(10) == []
    assert await store.claim_intent_token(intent_id, "worker-b") == ""

    await store.settle_intent_claim(intent_id, token, "done")
    assert await store.has_active_intent() is False
    node = await store.node_detail(intent_id)
    assert node is not None and node.state == "done"


async def test_settle_requires_matching_token() -> None:
    store = InMemoryExplorationStore()
    intent_id = await store.add_intent({}, 0, [], "planner")
    await store.claim_intent_token(intent_id, "w")
    with pytest.raises(PermissionError):
        await store.settle_intent_claim(intent_id, "wrong-token", "done")


async def test_frontier_orders_by_priority_then_id() -> None:
    store = InMemoryExplorationStore()
    low = await store.add_intent({"n": "low"}, priority=1, anchors=[], origin="p")
    high = await store.add_intent({"n": "high"}, priority=9, anchors=[], origin="p")
    order = [n.id for n in await store.frontier(10)]
    assert order == [high, low]


async def test_goal_fingerprint_changes_when_goal_proved() -> None:
    store = InMemoryExplorationStore()
    g = store.seed_goal("g")
    before = await store.open_goal_fingerprint()
    await store.prove_goal(g, {"evidence": "e"})
    after = await store.open_goal_fingerprint()
    assert before and before != after
    assert await store.has_open_goal() is False


async def test_add_fact_links_derived_from() -> None:
    store = InMemoryExplorationStore()
    intent_id = await store.add_intent({}, 0, [], "planner")
    fact_id = await store.add_fact({"text": "found a param"}, anchors=[], derived_from=intent_id)
    node = await store.node_detail(fact_id)
    assert node is not None and node.kind is NodeKind.FACT and node.state == "confirmed"


async def test_invalid_intent_state_rejected() -> None:
    store = InMemoryExplorationStore()
    intent_id = await store.add_intent({}, 0, [], "p")
    token = await store.claim_intent_token(intent_id, "w")
    with pytest.raises(ValueError):
        # 'met' is a goal state, not a legal state for an intent
        await store.settle_intent_claim(intent_id, token, "met")


# ------------------------------------------------------------------- findings
async def test_findings_add_dedup_list_and_traffic() -> None:
    rec = InMemoryFindingRecorder()
    fid = await rec.add_finding({"summary": "SQLi in /login", "severity": "high", "dedup_key": "sqli-login"})
    same = await rec.add_finding({"summary": "SQLi in /login", "severity": "high", "dedup_key": "sqli-login"})
    assert fid == same
    findings = await rec.list_findings()
    assert len(findings) == 1 and findings[0].severity == "high"

    assert await rec.traffic_exists("t-1") is False
    rec.seed_traffic("t-1")
    assert await rec.traffic_exists("t-1") is True
