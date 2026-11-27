"""Postgres-backed stores (async, psycopg 3).

These mirror the reference semantics of `nexxr.db.memory` against a real database and
implement the same contracts. `psycopg` / `psycopg_pool` are imported lazily so the
rest of `nexxr.db` is usable without them installed; construct `Database` only when a
database is configured. Exercised by `tests/db/test_postgres_integration.py`, which is
skipped unless `NEXXR_TEST_DSN` is set.
"""

from __future__ import annotations

import secrets as _secrets
from typing import Any

from ..contracts.stores import Asset, Finding, Node, NodeKind, NODE_STATES
from .migrate import run_migrations


class Database:
    """Owns an async connection pool and applies migrations."""

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn
        self._pool: Any = None

    async def open(self) -> "Database":
        try:
            from psycopg_pool import AsyncConnectionPool
        except ImportError as exc:  # pragma: no cover - env-dependent
            raise RuntimeError("psycopg[pool] is required for the Postgres backend") from exc
        self._pool = AsyncConnectionPool(self._dsn, open=False)
        await self._pool.open()
        return self

    async def close(self) -> None:
        if self._pool is not None:
            await self._pool.close()

    @property
    def pool(self) -> Any:
        if self._pool is None:
            raise RuntimeError("Database.open() was not called")
        return self._pool

    async def migrate(self) -> list[str]:
        async with self.pool.connection() as conn:
            return await run_migrations(conn)


def _dedup_key(obs: dict[str, Any]) -> str:
    return str(obs.get("dedup_key") or f"{obs.get('kind', '')}:{obs.get('value', '')}")


class PgAssetStore:
    def __init__(self, pool: Any, artifact_default: int | None = None) -> None:
        self._pool = pool
        self._artifact_default = artifact_default

    async def insert_assets(self, artifact_id: int, observations: list[dict[str, Any]]) -> list[int]:
        import json

        ids: list[int] = []
        async with self._pool.connection() as conn:
            for obs in observations:
                cur = await conn.execute(
                    """
                    INSERT INTO assets (artifact_id, kind, value, parent_id, fingerprint, dedup_key)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    ON CONFLICT (artifact_id, dedup_key)
                    DO UPDATE SET value = EXCLUDED.value
                    RETURNING id
                    """,
                    (artifact_id, obs.get("kind", ""), obs.get("value", ""),
                     obs.get("parent_id"), json.dumps(obs.get("fingerprint", {})), _dedup_key(obs)),
                )
                row = await cur.fetchone()
                ids.append(int(row[0]))
        return ids

    async def list_assets(self, query: str, limit: int = 50) -> list[Asset]:
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                """
                SELECT id, kind, value, artifact_id, parent_id, fingerprint
                FROM assets WHERE value ILIKE %s ORDER BY id LIMIT %s
                """,
                (f"%{query}%", limit),
            )
            rows = await cur.fetchall()
        return [
            Asset(id=r[0], kind=r[1], value=r[2], artifact_id=r[3], parent_id=r[4],
                  fingerprint=r[5] or {})
            for r in rows
        ]


class PgExplorationStore:
    def __init__(self, pool: Any, exploration_id: int) -> None:
        self._pool = pool
        self.exploration_id = exploration_id

    @staticmethod
    def _check_state(kind: NodeKind, state: str) -> None:
        if state not in NODE_STATES[kind]:
            raise ValueError(f"invalid state {state!r} for node kind {kind.value!r}")

    async def add_goal(self, text: str) -> int:
        import json

        async with self._pool.connection() as conn:
            cur = await conn.execute(
                "INSERT INTO exploration_nodes (exploration_id, kind, payload, state) "
                "VALUES (%s, 'goal', %s, 'open') RETURNING id",
                (self.exploration_id, json.dumps({"text": text})),
            )
            return int((await cur.fetchone())[0])

    async def add_intent(self, payload: dict[str, Any], priority: int, anchors: list[int], origin: str) -> int:
        import json

        async with self._pool.connection() as conn:
            cur = await conn.execute(
                """
                INSERT INTO exploration_nodes (exploration_id, kind, payload, priority, state, origin)
                VALUES (%s, 'intent', %s, %s, 'open', %s) RETURNING id
                """,
                (self.exploration_id, json.dumps(payload), priority, origin),
            )
            intent_id = int((await cur.fetchone())[0])
            for asset_id in anchors:
                await conn.execute(
                    "INSERT INTO exploration_anchors (node_id, asset_id) VALUES (%s, %s) "
                    "ON CONFLICT DO NOTHING",
                    (intent_id, asset_id),
                )
        return intent_id

    async def frontier(self, limit: int) -> list[Node]:
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                """
                SELECT id, kind, payload, priority, state, owner FROM exploration_nodes
                WHERE exploration_id = %s AND kind = 'intent' AND state = 'open'
                ORDER BY priority DESC, id LIMIT %s
                """,
                (self.exploration_id, limit),
            )
            rows = await cur.fetchall()
        return [Node(id=r[0], exploration_id=self.exploration_id, kind=NodeKind(r[1]),
                     payload=r[2] or {}, priority=r[3], state=r[4], owner=r[5] or "") for r in rows]

    async def _exists(self, conn: Any, where: str) -> bool:
        cur = await conn.execute(
            f"SELECT EXISTS (SELECT 1 FROM exploration_nodes WHERE exploration_id = %s AND {where})",
            (self.exploration_id,),
        )
        return bool((await cur.fetchone())[0])

    async def has_open_goal(self) -> bool:
        async with self._pool.connection() as conn:
            return await self._exists(conn, "kind = 'goal' AND state = 'open'")

    async def has_active_intent(self) -> bool:
        async with self._pool.connection() as conn:
            return await self._exists(conn, "kind = 'intent' AND state IN ('open','running','paused')")

    async def open_goal_fingerprint(self) -> str:
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                "SELECT id FROM exploration_nodes WHERE exploration_id = %s AND kind = 'goal' "
                "AND state = 'open' ORDER BY id",
                (self.exploration_id,),
            )
            return ",".join(str(r[0]) for r in await cur.fetchall())

    async def prove_goal(self, goal_id: int, proof: dict[str, Any]) -> None:
        import json

        async with self._pool.connection() as conn:
            cur = await conn.execute(
                "UPDATE exploration_nodes SET state = 'met', payload = payload || %s, updated_at = now() "
                "WHERE id = %s AND kind = 'goal' RETURNING id",
                (json.dumps({"proof": proof}), goal_id),
            )
            if await cur.fetchone() is None:
                raise KeyError(f"no goal node {goal_id}")

    async def claim_intent_token(self, intent_id: int, worker: str) -> str:
        token = _secrets.token_hex(16)
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                """
                UPDATE exploration_nodes
                SET state = 'running', owner = %s, claim_token = %s, claimed_at = now(), heartbeat_at = now()
                WHERE id = %s AND kind = 'intent' AND state = 'open'
                RETURNING claim_token
                """,
                (worker, token, intent_id),
            )
            row = await cur.fetchone()
        return str(row[0]) if row else ""

    async def settle_intent_claim(self, intent_id: int, token: str, state: str) -> None:
        self._check_state(NodeKind.INTENT, state)
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                "UPDATE exploration_nodes SET state = %s, updated_at = now() "
                "WHERE id = %s AND kind = 'intent' AND claim_token = %s RETURNING id",
                (state, intent_id, token),
            )
            if await cur.fetchone() is None:
                raise PermissionError("claim token mismatch or no such intent")

    async def add_fact(self, payload: dict[str, Any], anchors: list[int], derived_from: int) -> int:
        import json

        async with self._pool.connection() as conn:
            cur = await conn.execute(
                "INSERT INTO exploration_nodes (exploration_id, kind, payload, state) "
                "VALUES (%s, 'fact', %s, 'confirmed') RETURNING id",
                (self.exploration_id, json.dumps(payload)),
            )
            fact_id = int((await cur.fetchone())[0])
            if derived_from:
                await conn.execute(
                    "INSERT INTO exploration_edges (exploration_id, src_id, dst_id, kind) "
                    "VALUES (%s, %s, %s, 'derived_from') ON CONFLICT DO NOTHING",
                    (self.exploration_id, fact_id, derived_from),
                )
            for asset_id in anchors:
                await conn.execute(
                    "INSERT INTO exploration_anchors (node_id, asset_id) VALUES (%s, %s) "
                    "ON CONFLICT DO NOTHING",
                    (fact_id, asset_id),
                )
        return fact_id

    async def node_detail(self, node_id: int) -> Node | None:
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                "SELECT id, exploration_id, kind, payload, priority, state, owner "
                "FROM exploration_nodes WHERE id = %s",
                (node_id,),
            )
            r = await cur.fetchone()
        if r is None:
            return None
        return Node(id=r[0], exploration_id=r[1], kind=NodeKind(r[2]), payload=r[3] or {},
                    priority=r[4], state=r[5], owner=r[6] or "")


class PgFindingRecorder:
    def __init__(self, pool: Any, task_id: int) -> None:
        self._pool = pool
        self.task_id = task_id

    async def add_finding(self, finding: dict[str, Any]) -> int:
        dedup = str(finding.get("dedup_key") or finding.get("summary", ""))
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                """
                INSERT INTO findings (task_id, node_id, summary, severity, vuln_class, status, poe_level, dedup_key)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (task_id, dedup_key) DO UPDATE SET summary = findings.summary
                RETURNING id
                """,
                (self.task_id, finding.get("node_id"), finding.get("summary", ""),
                 finding.get("severity", "info"), finding.get("vuln_class", ""),
                 finding.get("status", "pending"), finding.get("poe_level", ""), dedup),
            )
            return int((await cur.fetchone())[0])

    async def list_findings(self) -> list[Finding]:
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                "SELECT id, node_id, summary, severity, vuln_class, status, poe_level "
                "FROM findings WHERE task_id = %s ORDER BY id",
                (self.task_id,),
            )
            rows = await cur.fetchall()
        return [Finding(id=r[0], node_id=r[1] or 0, summary=r[2], severity=r[3], vuln_class=r[4],
                        status=r[5], poe_level=r[6]) for r in rows]

    async def traffic_exists(self, traffic_ref: str) -> bool:
        # Evidence/traffic bindings arrive in Phase 6; until then, no proof exists.
        return False
