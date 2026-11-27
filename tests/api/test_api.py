"""End-to-end HTTP flow + auth + tenant isolation (Phase 8). Uses Starlette's TestClient."""

from __future__ import annotations

import pytest
from starlette.testclient import TestClient

from nexxr.accounts import InMemoryAccountStore
from nexxr.agent import Planner, Worker
from nexxr.api import create_app
from nexxr.intake import InMemoryArtifactIntake
from nexxr.redteam import EngineAnalysisOrchestrator
from nexxr.reporting import ReportBuilder
from nexxr.runtime.providers.fake import FakeProvider, text_response, tool_response
from nexxr.sandbox import LocalSandboxProvider


def _planner() -> Planner:
    return Planner(FakeProvider([
        tool_response("add_intent", {"text": "probe /login"}),
        text_response("queued"),
        tool_response("prove_goal", {"goal_id": 1, "evidence": "xss reported"}),
        text_response("done"),
    ]))


def _worker() -> Worker:
    return Worker(FakeProvider([
        tool_response("add_finding", {"summary": "Reflected XSS in /login", "severity": "high", "vuln_class": "xss"}),
        text_response("handled"),
    ]))


@pytest.fixture()
def client(tmp_path):
    accounts = InMemoryAccountStore()
    intake = InMemoryArtifactIntake()
    orchestrator = EngineAnalysisOrchestrator(planner_factory=_planner, worker_factory=_worker)
    app = create_app(
        accounts=accounts, intake=intake, sandbox_provider=LocalSandboxProvider(),
        orchestrator=orchestrator, report_builder=ReportBuilder(orchestrator.findings_for),
        blob_dir=str(tmp_path / "blobs"),
    )
    return TestClient(app)


def _enroll(client) -> str:
    org_id = client.post("/orgs", json={"name": "Acme"}).json()["id"]
    return client.post(f"/orgs/{org_id}/keys").json()["key"]


def test_full_flow(client) -> None:
    key = _enroll(client)
    h = {"Authorization": f"Bearer {key}"}

    up = client.post("/artifacts", json={"kind": "app", "content": "code", "surfaces": ["app:8080"]}, headers=h)
    assert up.status_code == 200
    art_id, challenge = up.json()["id"], up.json()["challenge"]

    ver = client.post(f"/artifacts/{art_id}/verify", json={"token": challenge}, headers=h)
    assert ver.json()["verification"] == "verified"

    sbx = client.post(f"/artifacts/{art_id}/sandbox", headers=h)
    assert sbx.status_code == 200
    sandbox_id = sbx.json()["sandbox_id"]

    run = client.post("/runs", json={"sandbox_id": sandbox_id, "suites": ["web"]}, headers=h)
    assert run.status_code == 200 and run.json()["status"] == "done"
    run_id = run.json()["run_id"]

    report = client.get(f"/runs/{run_id}/report", headers=h)
    assert report.status_code == 200
    body = report.json()
    assert body["standards"]["total"] == 1
    assert body["findings"][0]["vuln_class"] == "xss"


def test_auth_required(client) -> None:
    assert client.post("/artifacts", json={"kind": "app", "content": "x"}).status_code == 401
    assert client.post("/artifacts", json={"kind": "app", "content": "x"},
                       headers={"Authorization": "Bearer nxk_bad.key"}).status_code == 401


def test_cannot_provision_before_verified(client) -> None:
    key = _enroll(client)
    h = {"Authorization": f"Bearer {key}"}
    art_id = client.post("/artifacts", json={"kind": "app", "content": "x", "surfaces": ["app:8080"]}, headers=h).json()["id"]
    assert client.post(f"/artifacts/{art_id}/sandbox", headers=h).status_code == 409


def test_tenant_isolation(client) -> None:
    key_a = _enroll(client)
    art_id = client.post("/artifacts", json={"kind": "app", "content": "x"},
                         headers={"Authorization": f"Bearer {key_a}"}).json()["id"]
    # org B cannot see or verify org A's artifact
    key_b = _enroll(client)
    resp = client.post(f"/artifacts/{art_id}/verify", json={"token": "x"},
                       headers={"Authorization": f"Bearer {key_b}"})
    assert resp.status_code == 404
