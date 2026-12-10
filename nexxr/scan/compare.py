"""Build-to-build comparison and the stable finding fingerprint.

A finding is matched across builds by (check, rule, file, normalized evidence) rather than
by line number, which shifts between builds. A prior finding is: fixed (gone on the new
build), present (still there), or could-not-verify (the check did not run on the new build,
or that finding's file could not be analysed there). Findings only on the new build are new.
"""

from __future__ import annotations

import hashlib

from .model import ScanRun


def fingerprint(check: str, rule_id: str, file: str, evidence: str) -> str:
    norm = "".join(evidence.split())
    raw = f"{check}|{rule_id}|{file}|{norm}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def compare_runs(run_a: ScanRun, run_b: ScanRun) -> dict:
    # A prior finding can only be judged on the new build if its check ran there and the
    # finding's own file was actually analysed.
    b_ran = {c.check for c in run_b.cases if c.outcome in ("pass", "fail")}
    b_gaps = {c.check: set(c.gaps) for c in run_b.cases}
    b_fps = {f.fingerprint for f in run_b.findings}
    a_fps = {f.fingerprint for f in run_a.findings}

    rows: list[dict] = []
    for f in run_a.findings:
        if f.check not in b_ran or f.file in b_gaps.get(f.check, set()):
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
