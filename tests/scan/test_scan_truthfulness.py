"""A scan must never report "the tool did not really run" as "the tool found nothing".

Each test reproduces a way the earlier adapter produced a false PASS — an unparseable file,
a missing scanner, a mismatched scanner version — and checks the honest outcome instead.
All of them run the real Bandit (or the real absence of a module) through the HTTP API.
"""

from __future__ import annotations

import importlib.metadata

from nexxr.scan.adapters import BanditAdapter

from .conftest import BROKEN, CLEAN, VULN


def _case(run: dict, check: str = "python-sast") -> dict:
    return {c["check"]: c for c in run["cases"]}[check]


def test_unparseable_file_is_a_coverage_gap_not_a_pass(env):
    org = env.org()
    _, run = env.scan(org["headers"], {"app/run.py": BROKEN})
    assert run["verdict"] == "INSUFFICIENT"
    assert run["status"] == "partial"
    case = _case(run)
    assert case["outcome"] == "error"
    assert case["gaps"] == ["app/run.py"]
    assert case["completed"] is False


def test_verified_failure_stands_even_with_an_unanalysed_file(env):
    org = env.org()
    _, run = env.scan(org["headers"], {"app/a.py": VULN, "app/b.py": BROKEN})
    assert run["verdict"] == "FAIL"                       # verified high finding in app/a.py
    assert run["status"] == "partial"                     # ...but coverage is incomplete
    assert run["coverage"] == {"done": 0, "required": 1}
    case = _case(run)
    assert case["outcome"] == "fail" and case["gaps"] == ["app/b.py"]


def test_missing_scanner_is_unavailable_not_a_pass(env):
    env.system.scan_runner.adapters = [BanditAdapter(module="nexxr_no_such_scanner_module")]
    org = env.org()
    _, run = env.scan(org["headers"], {"app/run.py": VULN})
    assert run["verdict"] == "INSUFFICIENT"
    case = _case(run)
    assert case["outcome"] == "unavailable"
    assert "not installed" in case["detail"]


def test_scanner_version_mismatch_is_unavailable(env):
    env.system.scan_runner.adapters = [BanditAdapter(pin="0.0.0")]
    org = env.org()
    _, run = env.scan(org["headers"], {"app/ok.py": CLEAN})
    installed = importlib.metadata.version("bandit")
    assert run["verdict"] == "INSUFFICIENT"
    case = _case(run)
    assert case["outcome"] == "unavailable"
    assert f"{installed} is installed" in case["detail"] and "requires 0.0.0" in case["detail"]


def test_adapter_label_reports_the_version_that_executed(env):
    org = env.org()
    _, run = env.scan(org["headers"], {"app/ok.py": CLEAN})
    assert _case(run)["adapter"] == f"bandit {importlib.metadata.version('bandit')}"


def test_comparison_cannot_call_a_finding_fixed_when_its_file_was_not_analysed(env):
    org = env.org()
    pid, base = env.scan(org["headers"], {"app/run.py": VULN})
    _, head = env.scan(org["headers"], {"app/run.py": BROKEN}, project=pid)   # same file, now unparseable
    comparison = env.client.get(f"/projects/{pid}/compare?base={base['run_id']}&head={head['run_id']}",
                                headers=org["headers"]).json()
    assert comparison["summary"].get("fixed", 0) == 0
    assert comparison["summary"].get("could_not_verify", 0) >= 1
