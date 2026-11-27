"""Defensive scan subsystem: real pinned scanners over uploaded builds, with a
server-computed coverage and release verdict, and build-to-build comparison."""

from __future__ import annotations

from .archive import ArchiveError, Limits, safe_extract
from .compare import compare_runs, fingerprint
from .model import (
    Build,
    CaseOutcome,
    CheckCase,
    Project,
    RunStatus,
    ScanFinding,
    ScanRun,
    Verdict,
)
from .runner import ScanRunner
from .store import ScanStore
from .verdict import compute_verdict, coverage

__all__ = [
    "ArchiveError", "Limits", "safe_extract", "compare_runs", "fingerprint",
    "Build", "CaseOutcome", "CheckCase", "Project", "RunStatus", "ScanFinding",
    "ScanRun", "Verdict", "ScanRunner", "ScanStore", "compute_verdict", "coverage",
]
