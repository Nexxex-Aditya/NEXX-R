"""Postgres integration: schema applies, migrations record, stores behave like the
in-memory reference.

Skipped unless BOTH hold:
  * psycopg / psycopg_pool are installed, and
  * NEXXR_TEST_DSN points at a disposable test database.

In CI this runs against a `postgres:16` service; locally set, e.g.:
    NEXXR_TEST_DSN=postgresql://nexxr:nexxr@127.0.0.1:5432/nexxr_test
"""

from __future__ import annotations

import os

import pytest

pytest.importorskip("psycopg")
pytest.importorskip("psycopg_pool")

DSN = os.environ.get("NEXXR_TEST_DSN")
pytestmark = pytest.mark.skipif(not DSN, reason="set NEXXR_TEST_DSN to run Postgres integration tests")

from nexxr.db.postgres import (  # noqa: E402  (after importorskip)
    Database,
    PgAssetStore,
    PgExplorationStore,
    PgFindingRecorder,
)


async def _fresh_db() -> Database:
    db = await Database(DSN).open()
    # Hermetic: drop and rebuild the schema objects this test touches.
    async with db.pool.connection() as conn:
        await conn.execute(
            "DROP TABLE IF EXISTS activity, finding_assets, findings, exploration_anchors, "
            "exploration_edges, exploration_nodes, explorations, tasks, assets, artifacts, "
            "organizations, schema_migrations CASCADE"
        )
    await db.migrate()
    return db


async def _seed_task(db: Database) -> tuple[int, int, int]:
    async with db.pool.connection() as conn:
        org = int((await (await conn.execute(
            "INSERT INTO organizations (name, status) VALUES ('t','active') RETURNING id")).fetchone())[0])
        art = int((await (await conn.execute(
            "INSERT INTO artifacts (org_id, kind, digest, verification) VALUES (%s,'app','d','verified') "
            "RETURNING id", (org,))).fetchone())[0])
        task = int((await (await conn.execute(
            "INSERT INTO tasks (org_id, artifact_id, goal) VALUES (%s,%s,'g') RETURNING id",
            (org, art))).fetchone())[0])
        expl = int((await (await conn.execute(
            "INSERT INTO explorations (task_id) VALUES (%s) RETURNING id", (task,))).fetchone())[0])
    return art, task, expl


async def test_migrations_apply_and_are_idempotent() -> None:
    db = await _fresh_db()
    try:
        # second migrate run applies nothing new and does not error
        assert await db.migrate() == []
    finally:
        await db.close()


async def test_asset_insert_dedup_and_list() -> None:
    db = await _fresh_db()
    try:
        art, _, _ = await _seed_task(db)
        store = PgAssetStore(db.pool)
        a = await store.insert_assets(art, [{"kind": "endpoint", "value": "/login"}])
        again = await store.insert_assets(art, [{"kind": "endpoint", "value": "/login"}])
        assert a == again
        assert [x.value for x in await store.list_assets("login")] == ["/login"]
    finally:
        await db.close()


async def test_intent_claim_settle_and_prove_goal() -> None:
    db = await _fresh_db()
    try:
        _, _, expl = await _seed_task(db)
        store = PgExplorationStore(db.pool, expl)
        async with db.pool.connection() as conn:
            goal = int((await (await conn.execute(
                "INSERT INTO exploration_nodes (exploration_id, kind, state) VALUES (%s,'goal','open') "
                "RETURNING id", (expl,))).fetchone())[0])

        assert await store.has_open_goal() is True
        intent = await store.add_intent({"text": "probe"}, 5, [], "planner")
        assert [n.id for n in await store.frontier(10)] == [intent]

        token = await store.claim_intent_token(intent, "w")
        assert token
        assert await store.claim_intent_token(intent, "w2") == ""  # already claimed
        await store.settle_intent_claim(intent, token, "done")
        assert await store.has_active_intent() is False

        await store.prove_goal(goal, {"evidence": "e"})
        assert await store.has_open_goal() is False
    finally:
        await db.close()


async def test_findings_dedup_and_list() -> None:
    db = await _fresh_db()
    try:
        _, task, _ = await _seed_task(db)
        rec = PgFindingRecorder(db.pool, task)
        fid = await rec.add_finding({"summary": "SQLi", "severity": "high", "dedup_key": "k"})
        assert await rec.add_finding({"summary": "SQLi", "severity": "high", "dedup_key": "k"}) == fid
        assert len(await rec.list_findings()) == 1
    finally:
        await db.close()
