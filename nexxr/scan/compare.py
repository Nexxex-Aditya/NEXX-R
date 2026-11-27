"""Build-to-build comparison and the stable finding fingerprint.

A finding is matched across builds by (check, rule, file, normalized evidence) rather than
by line number, which shifts between builds. A prior finding is: fixed (gone on the new
build), present (still there), or could-not-verify (the check did not complete on the new
build). Findings only on the new build are new.
"""

from __future__ import annotations

import hashlib

from .model import ScanRun


def fingerprint(check: str, rule_id: str, file: str, evidence: str) -> str:
    norm = "".join(evidence.split())
    raw = f"{check}|{rule_id}|{file}|{norm}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def compare_runs(run_a: ScanRun, run_b: ScanRun) -> dict:
    b_completed_checks = {c.check for c in run_b.cases if c.completed}
    b_fps = {f.fingerprint for f in run_b.findings}
    a_fps = {f.fingerprint for f in run_a.findings}

    rows: list[dict] = []
    for f in run_a.findings:
        if f.check not in b_completed_checks:
            state = "could_not_verify"
        elif f.fingerprint in b_fps:
            state = "present"
        else:
            state = "fixed"
        rows.append({**f.as_dict(), "state": state})
    for f in run_b.findings:
        if f.fingerprint not in a_fps:
            rows.append({**f.as_dict(), "state": "new"})

    summary: dict[str, int] = {}
    for r in rows:
        summary[r["state"]] = summary.get(r["state"], 0) + 1
    return {"base": run_a.summary(), "head": run_b.summary(), "summary": summary, "rows": rows}
