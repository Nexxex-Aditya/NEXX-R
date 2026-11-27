"""Build the customer deliverable from a run's findings.

`ReportBuilder` resolves a run's `FindingRecorder`, maps each finding to standards and
remediation (`nexxr.defense`), and assembles a `Report` with per-framework and
per-severity rollups. Implements `nexxr.contracts.product.ReportBuilder`.
"""

from __future__ import annotations

from collections.abc import Callable

from ..contracts.product import Report
from ..contracts.stores import FindingRecorder
from ..defense.standards import map_finding, refs_as_dicts

# How to find the findings recorded for a run id (the orchestrator provides this).
FindingsResolver = Callable[[str], FindingRecorder]

_SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}


class ReportBuilder:
    def __init__(self, resolve_findings: FindingsResolver) -> None:
        self._resolve = resolve_findings

    async def build(self, run_id: str) -> Report:
        recorder = self._resolve(run_id)
        findings = await recorder.list_findings()
        findings = sorted(findings, key=lambda f: _SEVERITY_ORDER.get(f.severity, 9))

        mapped: list[dict] = []
        remediation: list[dict] = []
        by_framework: dict[str, int] = {}
        by_severity: dict[str, int] = {}

        for finding in findings:
            mapping = map_finding(finding.vuln_class)
            mapped.append({
                "id": finding.id,
                "summary": finding.summary,
                "severity": finding.severity,
                "vuln_class": finding.vuln_class,
                "status": finding.status,
                "standards": refs_as_dicts(mapping),
            })
            remediation.append({"finding_id": finding.id, "action": mapping.remediation})
            by_severity[finding.severity] = by_severity.get(finding.severity, 0) + 1
            for ref in mapping.refs:
                by_framework[ref.framework] = by_framework.get(ref.framework, 0) + 1

        return Report(
            run_id=run_id,
            findings=mapped,
            remediation=remediation,
            standards={"total": len(findings), "by_framework": by_framework, "by_severity": by_severity},
        )
