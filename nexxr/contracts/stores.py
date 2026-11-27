"""Persistence contracts — the dual graph.

The roles depend on these Protocols, not on the database driver, so the same roles
run against a real Postgres store or an in-memory fake in tests.

Two graphs, linked by anchors:
  * Asset graph       — what the sandboxed artifact *is* (components → surfaces).
  * Exploration graph — what was tried, with what result and why (nodes + edges).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Protocol, runtime_checkable


class NodeKind(str, Enum):
    BEGIN = "begin"
    GOAL = "goal"
    INTENT = "intent"
    FACT = "fact"
    FINDING = "finding"
    HINT = "hint"
    DIGEST = "digest"


class EdgeKind(str, Enum):
    SPAWNS = "spawns"
    YIELDS = "yields"
    DERIVED_FROM = "derived_from"
    PROVES = "proves"


# Allowed states per kind. This MUST mirror the CHECK constraint in the schema;
# a test asserts the two never drift.
NODE_STATES: dict[NodeKind, frozenset[str]] = {
    NodeKind.BEGIN: frozenset({"open"}),
    NodeKind.INTENT: frozenset(
        {"open", "running", "paused", "done", "blocked", "exhausted", "stopped", "deleted"}
    ),
    NodeKind.GOAL: frozenset({"open", "met", "abandoned"}),
    NodeKind.FACT: frozenset({"confirmed", "dismissed", "origin"}),
    NodeKind.FINDING: frozenset({"confirmed", "dismissed"}),
    NodeKind.HINT: frozenset({"active", "consumed"}),
    NodeKind.DIGEST: frozenset({"active", "superseded"}),
}


@dataclass(frozen=True)
class Node:
    id: int
    exploration_id: int
    kind: NodeKind
    payload: dict[str, Any]
    priority: int = 0
    state: str = "open"
    owner: str = ""


@dataclass(frozen=True)
class Asset:
    """A component or surface of the sandboxed artifact (service, endpoint, file,
    model interface, ...). Bounded to one artifact of one tenant."""

    id: int
    kind: str
    value: str
    artifact_id: int
    parent_id: int | None = None
    fingerprint: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Finding:
    id: int
    node_id: int
    summary: str
    severity: str
    vuln_class: str
    status: str               # pending | in_progress | confirmed | false_positive | ...
    poe_level: str = ""       # proof-of-exploitation strength
    asset_ids: tuple[int, ...] = ()


@runtime_checkable
class AssetStore(Protocol):
    async def insert_assets(self, artifact_id: int, observations: list[dict[str, Any]]) -> list[int]:
        """Submit raw observations; the store computes parentage + dedup keys
        (roles never set them). Returns inserted/merged asset ids."""
        ...

    async def list_assets(self, query: str, limit: int = 50) -> list[Asset]:
        ...


@runtime_checkable
class ExplorationStore(Protocol):
    # -- planner side --------------------------------------------------------
    async def add_goal(self, text: str) -> int: ...
    async def add_intent(
        self, payload: dict[str, Any], priority: int, anchors: list[int], origin: str
    ) -> int: ...
    async def frontier(self, limit: int) -> list[Node]: ...
    async def has_open_goal(self) -> bool: ...
    async def has_active_intent(self) -> bool: ...
    async def open_goal_fingerprint(self) -> str: ...
    async def prove_goal(self, goal_id: int, proof: dict[str, Any]) -> None: ...

    # -- worker side ---------------------------------------------------------
    async def claim_intent_token(self, intent_id: int, worker: str) -> str:
        """Atomically claim an open intent. Returns a claim token, or "" if lost.
        The engine renews it with a heartbeat and settles it on completion."""
        ...
    async def settle_intent_claim(self, intent_id: int, token: str, state: str) -> None: ...
    async def add_fact(self, payload: dict[str, Any], anchors: list[int], derived_from: int) -> int: ...

    # -- shared --------------------------------------------------------------
    async def node_detail(self, node_id: int) -> Node | None: ...


@runtime_checkable
class FindingRecorder(Protocol):
    async def add_finding(self, finding: dict[str, Any]) -> int: ...
    async def list_findings(self) -> list[Finding]: ...
    async def traffic_exists(self, traffic_ref: str) -> bool:
        """prove_goal / verified findings check bound evidence against the live
        capture. No checker ⇒ proofs are refused."""
        ...
