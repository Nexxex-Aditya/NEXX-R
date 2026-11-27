"""Pinned defensive scanner adapters.

Each adapter runs a real tool over an extracted source tree and returns raw findings plus
an execution outcome. The registry is the shipped set of checks (spec §07): a check is
mandatory or optional, and an adapter not deployed here reports UNAVAILABLE rather than
being silently skipped — so coverage stays honest.

`BanditAdapter` is real and runs locally with no account (metrics are not sent). The
secrets (Gitleaks) and dependency (OSV) adapters are declared but report UNAVAILABLE
until their pinned images are staged; they are optional, so they never block a PASS.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import dataclass, field


@dataclass
class AdapterResult:
    status: str                  # execution status: ok | error | unsupported | unavailable
    detail: str
    findings: list[dict] = field(default_factory=list)   # normalized raw findings
    # The adapter reports only whether it executed and what it observed. The runner
    # turns "ok" into pass/fail using the release gating policy (severity threshold),
    # so a low-severity advisory does not by itself fail a build.


# Concrete repair guidance for the Bandit rules we expect; a generic fallback otherwise.
_BANDIT_REPAIR = {
    "B602": "Avoid shell=True; pass arguments as a list to subprocess and never interpolate input.",
    "B603": "Validate and allowlist the executable and arguments; do not pass untrusted input.",
    "B605": "Avoid os.system; use subprocess with an argument list and no shell.",
    "B301": "Do not unpickle untrusted data; use a safe format such as JSON.",
    "B307": "Avoid eval on untrusted input; parse explicitly or use ast.literal_eval.",
    "B303": "Replace the weak hash (MD5/SHA1) with SHA-256+ for security contexts.",
    "B105": "Remove the hardcoded secret; load it from a secret manager or environment.",
    "B106": "Remove the hardcoded password argument; inject it from a secret store.",
    "B107": "Remove the hardcoded default password; require it to be supplied securely.",
    "B201": "Disable Flask debug mode in production; it exposes the Werkzeug console.",
    "B608": "Use parameterized queries; never build SQL by string concatenation.",
    "B501": "Enable TLS certificate verification (verify=True).",
    "B113": "Set an explicit request timeout to avoid hangs and resource exhaustion.",
}

_SEV = {"LOW": "low", "MEDIUM": "medium", "HIGH": "high"}


class BanditAdapter:
    """Real Python SAST via Bandit. Mandatory check for a Python source build."""

    name = "python-sast"
    tool = "bandit"
    version = "1.9.4"
    mandatory = True

    def _has_python(self, root: str) -> bool:
        for _dir, _sub, files in os.walk(root):
            if any(f.endswith(".py") for f in files):
                return True
        return False

    def run(self, root: str, *, timeout_s: float) -> AdapterResult:
        if not self._has_python(root):
            return AdapterResult("unsupported", "no Python source files in the build")
        try:
            proc = subprocess.run(
                [sys.executable, "-m", "bandit", "-r", root, "-f", "json", "-q"],
                capture_output=True, text=True, timeout=timeout_s,
            )
        except subprocess.TimeoutExpired:
            return AdapterResult("error", f"timed out after {timeout_s:g}s — check did not finish")
        except Exception as exc:  # scanner failed to launch
            return AdapterResult("error", f"scanner failed to run: {exc}")
        try:
            data = json.loads(proc.stdout or "{}")
        except json.JSONDecodeError:
            return AdapterResult("error", "scanner output was not parseable")
        findings = [self._normalize(r, root) for r in data.get("results", [])]
        return AdapterResult("ok", f"{len(findings)} finding(s)", findings)

    def _normalize(self, r: dict, root: str) -> dict:
        rel = os.path.relpath(r.get("filename", ""), root).replace("\\", "/")
        rule = str(r.get("test_id", ""))
        return {
            "rule_id": rule,
            "severity": _SEV.get(str(r.get("issue_severity", "")).upper(), "low"),
            "title": str(r.get("test_name") or r.get("issue_text", "")),
            "file": rel,
            "line": int(r.get("line_number", 0) or 0),
            "evidence": (r.get("code") or "").strip()[:400],
            "repair": _BANDIT_REPAIR.get(rule, "Review the flagged code and remediate per secure-coding guidance for its class."),
        }


class StagedAdapter:
    """A declared check whose pinned tool image is not deployed in this environment yet.
    It reports UNAVAILABLE (never a silent skip) and is optional, so it cannot block a PASS."""

    mandatory = False

    def __init__(self, name: str, tool: str, needs: str) -> None:
        self.name = name
        self.tool = tool
        self.version = "(staging)"
        self._needs = needs

    def run(self, root: str, *, timeout_s: float) -> AdapterResult:
        return AdapterResult("unavailable", self._needs)


def default_registry() -> list:
    """The shipped adapter registry. Bandit is real and mandatory; the secrets and
    dependency checks are declared but staged (optional)."""
    return [
        BanditAdapter(),
        StagedAdapter("secrets", "gitleaks", "needs the pinned Gitleaks image (Linux staging)"),
        StagedAdapter("dependencies", "osv-scanner", "needs the pinned OSV advisory DB (Linux staging)"),
    ]
