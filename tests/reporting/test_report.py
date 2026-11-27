"""Report building from a run's findings (Phase 8)."""

from __future__ import annotations

from nexxr.contracts.product import ReportBuilder as ReportBuilderProto
from nexxr.db.memory import InMemoryFindingRecorder
from nexxr.reporting import ReportBuilder


async def _seeded() -> InMemoryFindingRecorder:
    rec = InMemoryFindingRecorder()
    await rec.add_finding({"summary": "Reflected XSS in /login", "severity": "high", "vuln_class": "xss", "dedup_key": "1"})
    await rec.add_finding({"summary": "SQLi in /search", "severity": "critical", "vuln_class": "sqli", "dedup_key": "2"})
    await rec.add_finding({"summary": "Prompt injection in chat", "severity": "medium", "vuln_class": "prompt_injection", "dedup_key": "3"})
    return rec


def test_builder_satisfies_protocol() -> None:
    assert isinstance(ReportBuilder(lambda _r: InMemoryFindingRecorder()), ReportBuilderProto)


async def test_report_maps_and_rolls_up() -> None:
    rec = await _seeded()
    report = await ReportBuilder(lambda _run_id: rec).build("run_1")

    assert report.run_id == "run_1"
    assert report.standards["total"] == 3
    # critical sorts first
    assert report.findings[0]["severity"] == "critical"
    # each finding carries standards refs + a remediation
    assert all(f["standards"] for f in report.findings)
    assert len(report.remediation) == 3
    # AI finding brought in the OWASP-LLM framework
    assert report.standards["by_framework"].get("OWASP-LLM", 0) >= 1
    assert report.standards["by_severity"] == {"critical": 1, "high": 1, "medium": 1}


async def test_empty_run_report() -> None:
    report = await ReportBuilder(lambda _r: InMemoryFindingRecorder()).build("run_x")
    assert report.findings == []
    assert report.standards["total"] == 0
