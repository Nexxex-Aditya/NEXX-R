"""The defensive-scan workflow through the real API, with the real Bandit scanner.

Covers the three verdict cases — a verified failure, a fully completed pass, and a run with
zero findings because a required check did not finish — plus tenant isolation, build
comparison, export-matches-verdict and unsafe-archive rejection. HTTP + real scanner.
"""

from __future__ import annotations

from .conftest import CLEAN, VULN, zip_b64


def test_verified_failure(env):
    org = env.org()
    pid, build = env.build(org["headers"], {"app/run.py": VULN})
    run = env.client.post(f"/projects/{pid}/runs", json={"build_id": build["id"]},
                          headers=org["headers"]).json()

    assert run["verdict"] == "FAIL"
    assert run["status"] == "complete"
    assert run["coverage"] == {"done": 1, "required": 1}

    findings = env.client.get(f"/scan/runs/{run['run_id']}/findings", headers=org["headers"]).json()["findings"]
    assert findings, "expected real Bandit findings"
    first = findings[0]
    assert first["rule_id"].startswith("B")
    assert first["file"] == "app/run.py" and first["line"] >= 1
    assert first["evidence"] and first["repair"]
    assert build["digest"]


def test_fully_completed_pass(env):
    org = env.org()
    _, run = env.scan(org["headers"], {"app/ok.py": CLEAN})
    assert run["verdict"] == "PASS"
    assert run["status"] == "complete"
    assert run["coverage"] == {"done": 1, "required": 1}
    assert run["findings_total"] == 0


def test_required_check_that_did_not_finish_is_insufficient(env):
    org = env.org()
    _, run = env.scan(org["headers"], {"app/run.py": VULN}, timeout_s=0.01)
    assert run["verdict"] == "INSUFFICIENT"
    assert run["status"] == "partial"
    assert run["findings_total"] == 0
    case = {c["check"]: c for c in run["cases"]}["python-sast"]
    assert case["outcome"] == "error" and case["completed"] is False


def test_tenant_isolation_direct_url(env):
    owner = env.org("first")
    pid, run = env.scan(owner["headers"], {"app/run.py": VULN})
    other = env.org("second")
    assert env.client.get(f"/scan/runs/{run['run_id']}", headers=other["headers"]).status_code == 404
    assert env.client.get(f"/projects/{pid}", headers=other["headers"]).status_code == 404


def test_build_comparison_marks_fixed(env):
    org = env.org()
    pid, r1 = env.scan(org["headers"], {"app/run.py": VULN})
    _, r2 = env.scan(org["headers"], {"app/run.py": CLEAN}, project=pid)
    comparison = env.client.get(f"/projects/{pid}/compare?base={r1['run_id']}&head={r2['run_id']}",
                                headers=org["headers"]).json()
    assert comparison["summary"].get("fixed", 0) >= 1
    assert "could_not_verify" not in comparison["summary"]


def test_export_matches_displayed_verdict(env):
    org = env.org()
    _, run = env.scan(org["headers"], {"app/run.py": VULN})
    export = env.client.get(f"/scan/runs/{run['run_id']}/export", headers=org["headers"]).json()
    assert export["verdict"] == run["verdict"] == "FAIL"
    assert export["coverage"] == run["coverage"]
    assert len(export["findings"]) == run["findings_total"]


def test_unsafe_archive_rejected(env):
    org = env.org()
    pid = env.client.post("/projects", json={"name": "svc"}, headers=org["headers"]).json()["id"]
    resp = env.client.post(f"/projects/{pid}/builds", json={"content_b64": zip_b64({"../evil.py": CLEAN})},
                           headers=org["headers"])
    assert resp.status_code == 400
    assert "rejected archive" in resp.json()["detail"]
