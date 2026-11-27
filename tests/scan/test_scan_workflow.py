"""The defensive-scan workflow through the real API, with the real Bandit scanner.

Covers the three verdict cases the milestone requires — a verified failure, a fully
completed pass, and a run with zero findings because a required check did not finish —
plus tenant isolation, build comparison, the owner console gate, and that the JSON export
matches the displayed verdict. These exercise HTTP + the real scanner (no mocks).
"""

from __future__ import annotations

import base64
import io
import zipfile

import pytest
from starlette.testclient import TestClient

from nexxr.app import assemble

VULN = "import subprocess\nPASSWORD = \"hunter2\"\n\n\ndef run(cmd):\n    subprocess.call(cmd, shell=True)\n"
CLEAN = "def add(a, b):\n    return a + b\n"


def _zip_b64(files: dict[str, str]) -> str:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for path, content in files.items():
            zf.writestr(path, content)
    return base64.b64encode(buf.getvalue()).decode()


@pytest.fixture
def system_client(tmp_path):
    system = assemble(blob_dir=str(tmp_path), planner_factory=lambda: None, worker_factory=lambda: None)
    return system, TestClient(system.app)


def _org(client: TestClient) -> dict[str, str]:
    oid = client.post("/orgs", json={"name": "acme"}).json()["id"]
    key = client.post(f"/orgs/{oid}/keys").json()["key"]
    return {"id": oid, "headers": {"Authorization": f"Bearer {key}"}}


def _project_with_build(client, headers, files):
    pid = client.post("/projects", json={"name": "svc"}, headers=headers).json()["id"]
    build = client.post(f"/projects/{pid}/builds",
                        json={"filename": "b.zip", "content_b64": _zip_b64(files)},
                        headers=headers).json()
    return pid, build


def test_verified_failure(system_client):
    _, client = system_client
    org = _org(client)
    pid, build = _project_with_build(client, org["headers"], {"app/run.py": VULN})
    run = client.post(f"/projects/{pid}/runs", json={"build_id": build["id"]},
                      headers=org["headers"]).json()

    assert run["verdict"] == "FAIL"
    assert run["status"] == "complete"
    assert run["coverage"] == {"done": 1, "required": 1}

    findings = client.get(f"/scan/runs/{run['run_id']}/findings", headers=org["headers"]).json()["findings"]
    assert findings, "expected real Bandit findings"
    first = findings[0]
    assert first["rule_id"].startswith("B")          # e.g. B602 / B105
    assert first["file"] == "app/run.py" and first["line"] >= 1
    assert first["evidence"] and first["repair"]
    assert build["digest"]                            # build identity present


def test_fully_completed_pass(system_client):
    _, client = system_client
    org = _org(client)
    pid, build = _project_with_build(client, org["headers"], {"app/ok.py": CLEAN})
    run = client.post(f"/projects/{pid}/runs", json={"build_id": build["id"]},
                      headers=org["headers"]).json()

    assert run["verdict"] == "PASS"
    assert run["status"] == "complete"
    assert run["coverage"] == {"done": 1, "required": 1}
    assert run["findings_total"] == 0


def test_required_check_failed_is_insufficient(system_client):
    """Zero findings because the required scanner did not finish (tight timeout) -> INSUFFICIENT."""
    _, client = system_client
    org = _org(client)
    pid, build = _project_with_build(client, org["headers"], {"app/run.py": VULN})
    run = client.post(f"/projects/{pid}/runs",
                      json={"build_id": build["id"], "timeout_s": 0.01},
                      headers=org["headers"]).json()

    assert run["verdict"] == "INSUFFICIENT"
    assert run["status"] == "partial"
    assert run["findings_total"] == 0
    cases = {c["check"]: c for c in run["cases"]}
    assert cases["python-sast"]["outcome"] == "error"
    assert cases["python-sast"]["completed"] is False


def test_tenant_isolation_direct_url(system_client):
    _, client = system_client
    owner = _org(client)
    pid, build = _project_with_build(client, owner["headers"], {"app/run.py": VULN})
    run = client.post(f"/projects/{pid}/runs", json={"build_id": build["id"]},
                      headers=owner["headers"]).json()

    other = _org(client)
    assert client.get(f"/scan/runs/{run['run_id']}", headers=other["headers"]).status_code == 404
    assert client.get(f"/projects/{pid}", headers=other["headers"]).status_code == 404


def test_build_comparison_marks_fixed(system_client):
    _, client = system_client
    org = _org(client)
    pid = client.post("/projects", json={"name": "svc"}, headers=org["headers"]).json()["id"]
    b1 = client.post(f"/projects/{pid}/builds", json={"content_b64": _zip_b64({"app/run.py": VULN})},
                     headers=org["headers"]).json()
    b2 = client.post(f"/projects/{pid}/builds", json={"content_b64": _zip_b64({"app/run.py": CLEAN})},
                     headers=org["headers"]).json()
    r1 = client.post(f"/projects/{pid}/runs", json={"build_id": b1["id"]}, headers=org["headers"]).json()
    r2 = client.post(f"/projects/{pid}/runs", json={"build_id": b2["id"]}, headers=org["headers"]).json()

    comparison = client.get(f"/projects/{pid}/compare?base={r1['run_id']}&head={r2['run_id']}",
                            headers=org["headers"]).json()
    assert comparison["summary"].get("fixed", 0) >= 1


def test_owner_console_authz_and_hardware_key_gate(system_client):
    system, client = system_client
    owner = _org(client)
    system.app.state.owner_org_id = owner["id"]           # bootstrapped out of band
    user = _org(client)

    req = client.post("/access-requests", json={"note": "please"}, headers=user["headers"]).json()
    assert client.get("/owner/queue", headers=user["headers"]).status_code == 403   # non-owner
    queue = client.get("/owner/queue", headers=owner["headers"]).json()
    assert any(r["id"] == req["id"] for r in queue["requests"])

    decided = client.post("/owner/decisions", json={"request_id": req["id"], "decision": "approve"},
                          headers=owner["headers"])
    assert decided.status_code == 428   # hardware-key confirmation required (owner device)


def test_export_matches_displayed_verdict(system_client):
    _, client = system_client
    org = _org(client)
    pid, build = _project_with_build(client, org["headers"], {"app/run.py": VULN})
    run = client.post(f"/projects/{pid}/runs", json={"build_id": build["id"]},
                      headers=org["headers"]).json()
    export = client.get(f"/scan/runs/{run['run_id']}/export", headers=org["headers"]).json()

    assert export["verdict"] == run["verdict"] == "FAIL"
    assert export["coverage"] == run["coverage"]
    assert len(export["findings"]) == run["findings_total"]


def test_unsafe_archive_rejected(system_client):
    _, client = system_client
    org = _org(client)
    pid = client.post("/projects", json={"name": "svc"}, headers=org["headers"]).json()["id"]
    # path traversal must be rejected at intake
    resp = client.post(f"/projects/{pid}/builds",
                       json={"content_b64": _zip_b64({"../evil.py": CLEAN})},
                       headers=org["headers"])
    assert resp.status_code == 400
    assert "rejected archive" in resp.json()["detail"]
