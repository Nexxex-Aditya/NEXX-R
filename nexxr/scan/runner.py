"""Run the pinned adapters over a build and record the result.

For each adapter it records a CheckCase (did it run? pass/fail/error/unavailable) and
collects findings, then the API-side verdict and coverage are computed from the cases. A
per-check wall-clock timeout makes the "required check did not finish" path real: a tight
budget genuinely times the scanner out, which the verdict treats as INSUFFICIENT.
"""

from __future__ import annotations

import secrets
import time

from .compare import fingerprint
from .model import Build, CheckCase, Project, RunStatus, ScanFinding, ScanRun
from .store import ScanStore
from .verdict import compute_verdict, coverage

# A check fails the release gate only on findings at or above this severity. Lower
# findings are still recorded and shown, but do not by themselves fail a build.
GATING_SEVERITIES = frozenset({"critical", "high"})


class ScanRunner:
    def __init__(self, store: ScanStore, adapters: list | None = None,
                 gating: frozenset[str] = GATING_SEVERITIES) -> None:
        self.store = store
        self._gating = gating
        from .adapters import default_registry
        self.adapters = adapters if adapters is not None else default_registry()

    def _case(self, adapter, result, case_findings: list[ScanFinding]) -> CheckCase:
        gaps = list(getattr(result, "gaps", []) or [])
        if result.status != "ok":
            outcome, detail = result.status, result.detail   # error | unsupported | unavailable
        else:
            gating_hits = sum(1 for f in case_findings if f.severity in self._gating)
            gap_note = f"; {len(gaps)} file(s) could not be analysed" if gaps else ""
            if gating_hits:
                # A verified failure stands even when coverage is incomplete (§08); the gap
                # is still recorded, so the run reports FAIL *and* partial coverage.
                outcome, detail = "fail", f"{gating_hits} gating, {len(case_findings)} total{gap_note}"
            elif gaps:
                # Files the scanner could not analyse are unknown, never clean.
                outcome = "error"
                detail = f"{len(gaps)} file(s) could not be analysed — check incomplete"
                if case_findings:
                    detail += f" ({len(case_findings)} advisory finding(s) elsewhere)"
            elif not case_findings:
                outcome, detail = "pass", "no findings"
            else:
                outcome, detail = "pass", f"{len(case_findings)} advisory (none gating)"
        version = getattr(result, "tool_version", None) or adapter.version
        return CheckCase(check=adapter.name, adapter=f"{adapter.tool} {version}",
                         mandatory=adapter.mandatory, outcome=outcome, detail=detail,
                         findings=len(case_findings), gaps=gaps)

    def run_scan(self, *, project: Project, build: Build, timeout_s: float = 120.0) -> ScanRun:
        cases: list[CheckCase] = []
        findings: list[ScanFinding] = []
        for adapter in self.adapters:
            result = adapter.run(build.path, timeout_s=timeout_s)
            case_findings = [self._finding(adapter.name, raw) for raw in result.findings]
            cases.append(self._case(adapter, result, case_findings))
            findings.extend(case_findings)

        verdict = compute_verdict(cases)
        done, required = coverage(cases)
        status = RunStatus.COMPLETE.value if done == required else RunStatus.PARTIAL.value
        now = time.time()
        run = ScanRun(
            id=f"run_{secrets.token_hex(6)}", project_id=project.id, org_id=project.org_id,
            build_id=build.id, build_digest=build.digest, status=status, verdict=verdict,
            coverage_done=done, coverage_required=required, cases=cases, findings=findings,
            created_at=now, finished_at=now,
        )
        return self.store.add_run(run)

    def _finding(self, check: str, raw: dict) -> ScanFinding:
        return ScanFinding(
            id=f"fnd_{secrets.token_hex(5)}", check=check, rule_id=raw["rule_id"],
            severity=raw["severity"], title=raw["title"], file=raw["file"], line=raw["line"],
            evidence=raw["evidence"], repair=raw["repair"],
            fingerprint=fingerprint(check, raw["rule_id"], raw["file"], raw["evidence"]),
        )
