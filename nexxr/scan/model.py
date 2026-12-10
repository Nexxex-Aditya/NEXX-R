"""Scan domain model: builds, runs, check cases, findings and the release verdict.

The API computes status, coverage and verdict from these — the UI never decides a
verdict. A run makes explicit what finished and what remains unknown, so a partial run
("2 of 3 required checks completed") can never be mistaken for a pass.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class RunStatus(str, Enum):
    QUEUED = "queued"
    SCANNING = "scanning"
    COMPLETE = "complete"    # every required check executed (verdict is PASS or FAIL)
    PARTIAL = "partial"      # a required check did not execute (verdict is INSUFFICIENT)
    FAILED = "failed"        # the run itself failed
    CANCELLED = "cancelled"


class CaseOutcome(str, Enum):
    PASS = "pass"            # check ran, found nothing
    FAIL = "fail"            # check ran, found a security issue
    ERROR = "error"          # check failed to execute / did not finish (e.g. timed out)
    SKIPPED = "skipped"
    UNSUPPORTED = "unsupported"   # the build has nothing for this check
    UNAVAILABLE = "unavailable"   # adapter not deployed here (needs staging)


# Outcomes that count as "the required check completed".
_COMPLETED = {CaseOutcome.PASS.value, CaseOutcome.FAIL.value}


class Verdict(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    INSUFFICIENT = "INSUFFICIENT"


@dataclass
class ScanFinding:
    id: str
    check: str
    rule_id: str
    severity: str          # critical | high | medium | low | info
    title: str
    file: str
    line: int
    evidence: str          # the observed offending source (sanitized, length-capped)
    repair: str
    fingerprint: str       # rule + file + normalized evidence — stable across line shifts

    def as_dict(self) -> dict:
        return {
            "id": self.id, "check": self.check, "rule_id": self.rule_id,
            "severity": self.severity, "title": self.title, "file": self.file,
            "line": self.line, "evidence": self.evidence, "repair": self.repair,
            "fingerprint": self.fingerprint,
        }


@dataclass
class CheckCase:
    check: str             # logical check name, e.g. "python-sast"
    adapter: str           # concrete tool + version that executed, e.g. "bandit 1.9.4"
    mandatory: bool
    outcome: str           # CaseOutcome value
    detail: str            # human-readable: "2 findings", "timed out after 0.01s", ...
    findings: int
    gaps: list[str] = field(default_factory=list)   # files the check could not analyse

    @property
    def completed(self) -> bool:
        """The check ran to the end and observed every file it was responsible for."""
        return self.outcome in _COMPLETED and not self.gaps

    def as_dict(self) -> dict:
        return {
            "check": self.check, "adapter": self.adapter, "mandatory": self.mandatory,
            "outcome": self.outcome, "detail": self.detail, "findings": self.findings,
            "completed": self.completed, "gaps": list(self.gaps),
        }


@dataclass
class Build:
    id: str
    project_id: str
    org_id: str
    digest: str
    filename: str
    files: int
    path: str              # extracted source root (server-side only; never serialized)
    created_at: float

    def as_dict(self) -> dict:
        return {"id": self.id, "project_id": self.project_id, "digest": self.digest,
                "filename": self.filename, "files": self.files, "created_at": self.created_at}


@dataclass
class ScanRun:
    id: str
    project_id: str
    org_id: str
    build_id: str
    build_digest: str
    status: str            # RunStatus value
    verdict: str           # Verdict value
    coverage_done: int
    coverage_required: int
    cases: list[CheckCase]
    findings: list[ScanFinding]
    created_at: float
    finished_at: float | None = None

    def summary(self) -> dict:
        """Compact view for lists (no findings)."""
        return {
            "run_id": self.id, "project_id": self.project_id, "build_id": self.build_id,
            "build_digest": self.build_digest, "status": self.status, "verdict": self.verdict,
            "coverage": {"done": self.coverage_done, "required": self.coverage_required},
            "findings_total": len(self.findings), "created_at": self.created_at,
            "finished_at": self.finished_at,
        }

    def detail(self) -> dict:
        d = self.summary()
        d["cases"] = [c.as_dict() for c in self.cases]
        return d


@dataclass
class Project:
    id: str
    org_id: str
    name: str
    created_at: float
    builds: list[str] = field(default_factory=list)   # build ids, newest last
    runs: list[str] = field(default_factory=list)      # run ids, newest last
