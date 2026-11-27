"""Platform-layer contracts: accounts, intake, sandbox, analysis, reporting.

These define the SaaS boundary around the engine. The single most important one is
`ScopeAuthority`: it encodes the product's hard safety invariant — **analysis may
touch only the customer's own uploaded, ownership-verified artifact inside the
sandbox, never a live/third-party/internet target.** Every tool call's destination is
checked against it; anything that is not the sandboxed artifact is denied by
construction. See docs/08-PLATFORM-AND-SANDBOX.md.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Protocol, runtime_checkable


# --------------------------------------------------------------------------- accounts
@dataclass(frozen=True)
class Organization:
    id: str
    name: str
    status: str                    # pending | active | suspended


@dataclass(frozen=True)
class SecurityKey:
    """A per-organization credential for sandbox access. Only a hash is stored; the
    plaintext is shown once at issuance (handled outside this contract)."""

    key_id: str
    org_id: str
    created_at: str
    revoked: bool = False


@runtime_checkable
class AccountStore(Protocol):
    async def create_organization(self, name: str, admin_email: str) -> Organization: ...
    async def issue_security_key(self, org_id: str) -> tuple[SecurityKey, str]:
        """Returns the stored key record and the one-time plaintext to show once."""
        ...
    async def verify_security_key(self, presented: str) -> Organization | None:
        """Resolve a presented key to its org, or None if invalid/revoked."""
        ...
    async def authorize(self, org_id: str, action: str, resource: str) -> bool: ...


# ----------------------------------------------------------------------------- intake
class ArtifactKind(str, Enum):
    CODE = "code"            # a repository / source tree
    APP = "app"             # a deployable prototype (container/image/bundle)
    MODEL = "model"         # an AI system / model-serving prototype
    MIXED = "mixed"


class VerificationStatus(str, Enum):
    PENDING = "pending"
    VERIFIED = "verified"
    REJECTED = "rejected"


@dataclass(frozen=True)
class Artifact:
    id: str
    org_id: str
    kind: ArtifactKind
    digest: str                    # content hash of the uploaded bundle
    verification: VerificationStatus
    metadata: dict[str, Any] = field(default_factory=dict)


@runtime_checkable
class ArtifactIntake(Protocol):
    async def upload(self, org_id: str, kind: ArtifactKind, blob_path: str) -> Artifact: ...
    async def verify_ownership(self, artifact_id: str, proof: dict[str, Any]) -> VerificationStatus:
        """Confirm the uploader owns/controls the artifact (e.g. a signed challenge,
        a control token embedded in the source). Analysis is refused until VERIFIED."""
        ...
    async def get(self, artifact_id: str) -> Artifact | None: ...


# ---------------------------------------------------------------------------- sandbox
@dataclass(frozen=True)
class Sandbox:
    """A running, isolated instance of one verified artifact. `allowed_targets` is the
    closed set of addresses analysis may reach — the artifact's own surfaces only."""

    id: str
    artifact_id: str
    allowed_targets: frozenset[str]
    status: str                    # provisioning | ready | tearing_down | gone


@runtime_checkable
class ScopeAuthority(Protocol):
    """The hard boundary. `is_in_scope` returns True only for the sandboxed
    artifact's own surfaces. The execution gate (`nexxr.gate`) consults this before
    any network tool runs and DENIES everything else — no live or internet target is
    ever in scope. Fail closed on any doubt."""

    def is_in_scope(self, sandbox: Sandbox, target: str) -> bool: ...


@runtime_checkable
class SandboxProvider(Protocol):
    async def provision(self, artifact: Artifact) -> Sandbox:
        """Deploy a VERIFIED artifact into isolation with no egress to the internet."""
        ...
    async def teardown(self, sandbox_id: str) -> None: ...


# --------------------------------------------------------------------- analysis + report
class Suite(str, Enum):
    WEB = "web"               # web/app surface (OWASP Top 10 class)
    API = "api"               # API security
    AI = "ai"                 # AI/LLM red-team (prompt injection, guardrail robustness, leakage)
    CODE = "code"             # static/code analysis of the uploaded source
    CONFIG = "config"         # configuration / infrastructure review


@dataclass(frozen=True)
class AnalysisRun:
    id: str
    org_id: str
    artifact_id: str
    sandbox_id: str
    suites: tuple[Suite, ...]
    status: str                    # queued | running | done | failed | stopped


@runtime_checkable
class AnalysisOrchestrator(Protocol):
    async def start_run(self, sandbox: Sandbox, suites: list[Suite]) -> AnalysisRun: ...
    async def status(self, run_id: str) -> AnalysisRun: ...
    async def stop(self, run_id: str) -> None: ...


@dataclass(frozen=True)
class Report:
    run_id: str
    findings: list[dict[str, Any]]      # standards-mapped, severity-rated
    remediation: list[dict[str, Any]]   # concrete improvement suggestions
    standards: dict[str, Any] = field(default_factory=dict)  # OWASP / NIST AI RMF mapping


@runtime_checkable
class ReportBuilder(Protocol):
    async def build(self, run_id: str) -> Report: ...
