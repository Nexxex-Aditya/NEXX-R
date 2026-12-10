"""Pinned defensive scanner adapters.

Each adapter runs a real tool over an extracted source tree and returns raw findings plus
an execution status. The registry is the shipped set of checks (spec §07): a check is
mandatory or optional, and an adapter that cannot run here reports UNAVAILABLE rather than
being silently skipped.

An adapter must never let "the tool did not really run" look like "the tool found nothing".
`BanditAdapter` therefore verifies the installed version against its pin before scanning,
accepts only a well-formed Bandit report, and lists every Python file Bandit could not
analyse as a coverage gap. The secrets (Gitleaks) and dependency (OSV-Scanner) checks are
declared but their pinned binaries are not installed here; they are optional, so they
never block a PASS, and they never pretend to have run.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import dataclass, field

BANDIT_PIN = "1.9.4"


@dataclass
class AdapterResult:
    status: str                  # execution status: ok | error | unsupported | unavailable
    detail: str
    findings: list[dict] = field(default_factory=list)   # normalized raw findings
    gaps: list[str] = field(default_factory=list)        # files the tool could not analyse
    tool_version: str | None = None                      # version that actually executed
    # The adapter reports only whether it executed and what it observed. The runner turns
    # "ok" into pass/fail using the release gating policy (severity threshold).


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
_PREFLIGHT_TIMEOUT_S = 30.0   # the version check has its own budget, separate from the scan


def _rel(path: str, root: str) -> str:
    return os.path.relpath(path, root).replace("\\", "/")


class BanditAdapter:
    """Real Python SAST via Bandit. Mandatory check for a Python source build.

    `python` and `module` select the interpreter and the module the scan runs (defaults:
    this interpreter, `bandit`); `pin` is the only version this adapter will accept.
    """

    name = "python-sast"
    tool = "bandit"
    mandatory = True

    def __init__(self, *, pin: str = BANDIT_PIN, python: str | None = None, module: str = "bandit") -> None:
        self.pin = pin
        self.version = pin
        self._python = python
        self._module = module

    def _interpreter(self) -> str:
        return self._python or sys.executable

    def installed_version(self) -> str | None:
        """The version of the scanner the run would execute, or None if it is not installed."""
        probe = f"import importlib.metadata as m; print(m.version({self._module!r}))"
        try:
            proc = subprocess.run([self._interpreter(), "-c", probe], capture_output=True,
                                  text=True, timeout=_PREFLIGHT_TIMEOUT_S)
        except (OSError, subprocess.TimeoutExpired):
            return None
        version = proc.stdout.strip()
        return version if proc.returncode == 0 and version else None

    @staticmethod
    def _python_files(root: str) -> list[str]:
        found: list[str] = []
        for directory, _sub, files in os.walk(root):
            found.extend(_rel(os.path.join(directory, f), root) for f in files if f.endswith(".py"))
        return sorted(found)

    @staticmethod
    def _report(proc: subprocess.CompletedProcess) -> dict | None:
        """A well-formed Bandit report, or None. Exit 0 = no issues, 1 = issues found."""
        if proc.returncode not in (0, 1):
            return None
        try:
            data = json.loads(proc.stdout)
        except (json.JSONDecodeError, TypeError):
            return None
        if not isinstance(data, dict):
            return None
        if not (isinstance(data.get("results"), list) and isinstance(data.get("errors"), list)
                and isinstance(data.get("metrics"), dict)):
            return None
        return data

    def run(self, root: str, *, timeout_s: float) -> AdapterResult:
        expected = self._python_files(root)
        if not expected:
            return AdapterResult("unsupported", "no Python source files in the build")

        installed = self.installed_version()
        if installed is None:
            return AdapterResult("unavailable", f"{self.tool} is not installed in the scanner runtime")
        if installed != self.pin:
            return AdapterResult("unavailable",
                                 f"{self.tool} {installed} is installed; this check requires {self.pin}",
                                 tool_version=installed)

        try:
            proc = subprocess.run(
                [self._interpreter(), "-m", self._module, "-r", root, "-f", "json", "-q"],
                capture_output=True, text=True, timeout=timeout_s,
            )
        except subprocess.TimeoutExpired:
            return AdapterResult("error", f"timed out after {timeout_s:g}s — check did not finish",
                                 tool_version=installed)
        except OSError as exc:
            return AdapterResult("error", f"scanner failed to start: {exc}", tool_version=installed)

        data = self._report(proc)
        if data is None:
            return AdapterResult("error", f"scanner exited {proc.returncode} without a valid report",
                                 tool_version=installed)

        findings = [self._normalize(r, root) for r in data["results"]]
        errored = {_rel(str(e.get("filename", "")), root) for e in data["errors"] if isinstance(e, dict)}
        observed = {_rel(str(f), root) for f in data["metrics"] if f != "_totals"}
        gaps = [f for f in expected if f in errored or f not in observed]
        detail = f"{len(findings)} finding(s)"
        if gaps:
            detail += f"; {len(gaps)} of {len(expected)} Python file(s) could not be analysed"
        return AdapterResult("ok", detail, findings, gaps=gaps, tool_version=installed)

    def _normalize(self, r: dict, root: str) -> dict:
        rule = str(r.get("test_id", ""))
        return {
            "rule_id": rule,
            "severity": _SEV.get(str(r.get("issue_severity", "")).upper(), "low"),
            "title": str(r.get("test_name") or r.get("issue_text", "")),
            "file": _rel(str(r.get("filename", "")), root),
            "line": int(r.get("line_number", 0) or 0),
            "evidence": (r.get("code") or "").strip()[:400],
            "repair": _BANDIT_REPAIR.get(rule, "Review the flagged code and remediate per secure-coding guidance for its class."),
        }


class StagedAdapter:
    """A declared check whose pinned tool is not installed in this environment.
    It reports UNAVAILABLE (never a silent skip) and is optional, so it cannot block a PASS."""

    mandatory = False

    def __init__(self, name: str, tool: str, needs: str) -> None:
        self.name = name
        self.tool = tool
        self.version = "(not installed)"
        self._needs = needs

    def run(self, root: str, *, timeout_s: float) -> AdapterResult:
        return AdapterResult("unavailable", self._needs)


def default_registry() -> list:
    """The shipped adapter registry. Bandit is real and mandatory; the secrets and
    dependency checks are declared but their pinned binaries are not installed (optional)."""
    return [
        BanditAdapter(),
        StagedAdapter("secrets", "gitleaks", "pinned Gitleaks binary is not installed in this environment"),
        StagedAdapter("dependencies", "osv-scanner",
                      "pinned OSV-Scanner binary and offline advisory database are not installed"),
    ]
