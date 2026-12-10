"""A running scan must not freeze the API for everyone else.

The earlier route ran the scanner synchronously inside an async handler, so a 50 ms timer
on the same event loop fired only after the whole scan. `_SlowAdapter` is a test double that
blocks for a second, making the check independent of how fast Bandit is on the machine.
"""

from __future__ import annotations

import asyncio
import time

import httpx

from nexxr.app import assemble
from nexxr.scan.adapters import AdapterResult

from .conftest import CLEAN, zip_b64


class _SlowAdapter:
    name = "python-sast"
    tool = "slow-double"
    version = "1"
    mandatory = True

    def run(self, root: str, *, timeout_s: float) -> AdapterResult:
        time.sleep(1.0)
        return AdapterResult("ok", "no findings")


async def test_a_running_scan_does_not_block_other_requests(tmp_path):
    system = assemble(blob_dir=str(tmp_path), planner_factory=lambda: None, worker_factory=lambda: None)
    system.scan_runner.adapters = [_SlowAdapter()]
    transport = httpx.ASGITransport(app=system.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        oid = (await client.post("/orgs", json={"name": "o"})).json()["id"]
        key = (await client.post(f"/orgs/{oid}/keys")).json()["key"]
        system.app.state.access.bootstrap_approve(oid, "o")
        headers = {"Authorization": f"Bearer {key}"}
        pid = (await client.post("/projects", json={"name": "p"}, headers=headers)).json()["id"]
        build = (await client.post(f"/projects/{pid}/builds",
                                   json={"content_b64": zip_b64({"app/ok.py": CLEAN})}, headers=headers)).json()

        scan = asyncio.create_task(client.post(f"/projects/{pid}/runs", json={"build_id": build["id"]},
                                               headers=headers))
        started = time.perf_counter()
        await asyncio.sleep(0.05)               # a 50 ms timer on the same event loop
        timer_late_by = time.perf_counter() - started
        me = await client.get("/me", headers=headers)
        result = await scan

    assert result.status_code == 200 and result.json()["verdict"] == "PASS"
    assert me.status_code == 200
    assert timer_late_by < 0.5, f"event loop was blocked for {timer_late_by:.2f}s during a scan"
