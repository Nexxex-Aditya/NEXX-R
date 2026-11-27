"""In-memory stores implementing the persistence contracts.

These are real implementations of `AssetStore`, `ExplorationStore` and
`FindingRecorder` (`nexxr.contracts.stores`) backed by plain dicts. They let the
engine, roles and learning loop be developed and tested without a Postgres service,
and they are the reference semantics the Postgres stores (`nexxr.db.postgres`) must
match. Single-event-loop use; not safe across threads.
"""

from __future__ import annotations

import secrets as _secrets
from dataclasses import dataclass, field
from typing import Any

from ..contracts.stores import Asset, Finding, Node, NodeKind, NODE_STATES


def _dedup_key(obs: dict[str, Any]) -> str:
    return str(obs.get("dedup_key") or f"{obs.get('kind', '')}:{obs.get('value', '')}")


class InMemoryAssetStore:
    """Asset graph in memory. Dedup is per (artifact, dedup_key)."""

    def __init__(self) -> None:
        self._assets: dict[int, Asset] = {}
        self._by_key: dict[tuple[int, str], int] = {}
        self._seq = 0

    async def insert_assets(self, artifact_id: int, observations: list[dict[str, Any]]) -> list[int]:
        ids: list[int] = []
        for obs in observations:
            key = (artifact_id, _dedup_key(obs))
            existing = self._by_key.get(key)
            if existing is not None:
                ids.append(existing)
                continue
            self._seq += 1
            asset = Asset(
                id=self._seq,
                kind=str(obs.get("kind", "")),
                value=str(obs.get("value", "")),
                artifact_id=artifact_id,
                parent_id=obs.get("parent_id"),
                fingerprint=dict(obs.get("fingerprint", {})),
            )
            self._assets[asset.id] = asset
            self._by_key[key] = asset.id
            ids.append(asset.id)
        return ids

    async def list_assets(self, query: str, limit: int = 50) -> list[Asset]:
        q = query.lower()
        hits = [a for a in self._assets.values() if q in a.value.lower()]
        hits.sort(key=lambda a: a.id)
        return hits[:limit]


@dataclass
class _NodeRow:
    id: int
    exploration_id: int
    kind: NodeKind
    payload: dict[str, Any]
    priority: int = 0
    state: str = "open"
    owner: str = ""
    anchors: list[int] = field(default_factory=list)
    claim_token: str = ""

    def to_node(self) -> Node:
        return Node(
            id=self.id,
            exploration_id=self.exploration_id,
            kind=self.kind,
            payload=self.payload,
            priority=self.priority,
            state=self.state,
            owner=self.owner,
        )


_ACTIVE_INTENT_STATES = {"open", "running", "paused"}


class InMemoryExplorationStore:
    """Exploration graph for one exploration. `exploration_id` defaults to 1."""

    def __init__(self, exploration_id: int = 1) -> None:
        self.exploration_id = exploration_id
        self._nodes: dict[int, _NodeRow] = {}
        self._edges: list[tuple[int, int, str]] = []
        self._seq = 0

    def _validate_state(self, kind: NodeKind, state: str) -> None:
        if state not in NODE_STATES[kind]:
            raise ValueError(f"invalid state {state!r} for node kind {kind.value!r}")

    def _add(self, kind: NodeKind, payload: dict[str, Any], *, priority: int = 0,
             state: str = "open", origin: str = "", anchors: list[int] | None = None) -> int:
        self._validate_state(kind, state)
        self._seq += 1
        self._nodes[self._seq] = _NodeRow(
            id=self._seq, exploration_id=self.exploration_id, kind=kind, payload=payload,
            priority=priority, state=state, owner=origin, anchors=list(anchors or []),
        )
        return self._seq

    async def add_goal(self, text: str) -> int:
        return self._add(NodeKind.GOAL, {"text": text}, state="open")

    # -- seeding helper (sync convenience for tests/bootstrap) -----------------
    def seed_goal(self, text: str) -> int:
        return self._add(NodeKind.GOAL, {"text": text}, state="open")

    # -- planner side ----------------------------------------------------------
    async def add_intent(
        self, payload: dict[str, Any], priority: int, anchors: list[int], origin: str
    ) -> int:
        return self._add(NodeKind.INTENT, payload, priority=priority, state="open",
                         origin=origin, anchors=anchors)

    async def frontier(self, limit: int) -> list[Node]:
        open_intents = [n for n in self._nodes.values()
                        if n.kind is NodeKind.INTENT and n.state == "open"]
        open_intents.sort(key=lambda n: (-n.priority, n.id))
        return [n.to_node() for n in open_intents[:limit]]

    async def has_open_goal(self) -> bool:
        return any(n.kind is NodeKind.GOAL and n.state == "open" for n in self._nodes.values())

    async def has_active_intent(self) -> bool:
        return any(n.kind is NodeKind.INTENT and n.state in _ACTIVE_INTENT_STATES
                   for n in self._nodes.values())

    async def open_goal_fingerprint(self) -> str:
        ids = sorted(n.id for n in self._nodes.values()
                     if n.kind is NodeKind.GOAL and n.state == "open")
        return ",".join(str(i) for i in ids)

    async def prove_goal(self, goal_id: int, proof: dict[str, Any]) -> None:
        node = self._nodes.get(goal_id)
        if node is None or node.kind is not NodeKind.GOAL:
            raise KeyError(f"no goal node {goal_id}")
        node.state = "met"
        node.payload = {**node.payload, "proof": proof}

    # -- worker side -----------------------------------------------------------
    async def claim_intent_token(self, intent_id: int, worker: str) -> str:
        node = self._nodes.get(intent_id)
        if node is None or node.kind is not NodeKind.INTENT or node.state != "open":
            return ""  # already claimed or not claimable
        node.state = "running"
        node.owner = worker
        node.claim_token = _secrets.token_hex(16)
        return node.claim_token

    async def settle_intent_claim(self, intent_id: int, token: str, state: str) -> None:
        node = self._nodes.get(intent_id)
        if node is None or node.kind is not NodeKind.INTENT:
            raise KeyError(f"no intent node {intent_id}")
        if node.claim_token != token:
            raise PermissionError("claim token mismatch")
        self._validate_state(NodeKind.INTENT, state)
        node.state = state
        if state in {"done", "stopped", "exhausted", "deleted"}:
            node.claim_token = ""

    async def add_fact(self, payload: dict[str, Any], anchors: list[int], derived_from: int) -> int:
        fact_id = self._add(NodeKind.FACT, payload, state="confirmed", anchors=anchors)
        if derived_from:
            self._edges.append((fact_id, derived_from, "derived_from"))
        return fact_id

    # -- shared ----------------------------------------------------------------
    async def node_detail(self, node_id: int) -> Node | None:
        node = self._nodes.get(node_id)
        return node.to_node() if node else None


class InMemoryFindingRecorder:
    """Findings in memory, deduped per (task, dedup_key)."""

    def __init__(self) -> None:
        self._findings: dict[int, Finding] = {}
        self._by_key: dict[str, int] = {}
        self._traffic: set[str] = set()
        self._seq = 0

    def seed_traffic(self, ref: str) -> None:
        self._traffic.add(ref)

    async def add_finding(self, finding: dict[str, Any]) -> int:
        key = str(finding.get("dedup_key") or finding.get("summary", ""))
        existing = self._by_key.get(key)
        if existing is not None:
            return existing
        self._seq += 1
        self._findings[self._seq] = Finding(
            id=self._seq,
            node_id=int(finding.get("node_id", 0)),
            summary=str(finding.get("summary", "")),
            severity=str(finding.get("severity", "info")),
            vuln_class=str(finding.get("vuln_class", "")),
            status=str(finding.get("status", "pending")),
            poe_level=str(finding.get("poe_level", "")),
            asset_ids=tuple(finding.get("asset_ids", ())),
        )
        self._by_key[key] = self._seq
        return self._seq

    async def list_findings(self) -> list[Finding]:
        return [self._findings[i] for i in sorted(self._findings)]

    async def traffic_exists(self, traffic_ref: str) -> bool:
        return traffic_ref in self._traffic
