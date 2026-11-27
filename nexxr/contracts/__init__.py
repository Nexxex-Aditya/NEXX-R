"""Internal interface contracts (Protocols/ABCs) every NEXX-R component implements.

This package is the integration seam that keeps the platform layer, the cyber engine,
the self-improvement loop and the knowledge layer consistent inside one application:
components depend on these interfaces, not on each other's concrete types. See
docs/05-INTERNAL-INTERFACES.md.

Stability policy: these are versioned contracts. Changing a signature is a breaking
change that must be made here first, then in every implementer, with the relevant
tests updated in the same change.
"""

from __future__ import annotations

from .agents import (
    Planner,
    PlanOutcome,
    Retester,
    TriggerEvent,
    Worker,
    WriteCounts,
)
from .hooks import Decider, Decision, Hook, HookChain, HookEvent, HookResult
from .learning import (
    ActorLearning,
    LearningLoopHooks,
    Memory,
    Phase,
    Verdict,
    Verification,
)
from .llm import (
    LLMProvider,
    LLMRequest,
    LLMResponse,
    Message,
    ProviderError,
    StreamEvent,
    ToolCall,
    ToolSchema,
    Usage,
)
from .ontology import EvaluationGate, EvolutionAdapter, OntologyClient
from .product import (
    AccountStore,
    AnalysisOrchestrator,
    AnalysisRun,
    Artifact,
    ArtifactIntake,
    ArtifactKind,
    Organization,
    Report,
    ReportBuilder,
    Sandbox,
    SandboxProvider,
    ScopeAuthority,
    SecurityKey,
    Suite,
    VerificationStatus,
)
from .stores import (
    Asset,
    AssetStore,
    EdgeKind,
    ExplorationStore,
    Finding,
    FindingRecorder,
    Node,
    NODE_STATES,
    NodeKind,
)
from .tools import Tool, ToolContext, ToolFn, ToolResult

__all__ = [
    # llm
    "LLMProvider", "LLMRequest", "LLMResponse", "Message", "ProviderError",
    "StreamEvent", "ToolCall", "ToolSchema", "Usage",
    # tools
    "Tool", "ToolContext", "ToolFn", "ToolResult",
    # hooks
    "Hook", "HookChain", "HookEvent", "HookResult", "Decision", "Decider",
    # stores
    "Asset", "AssetStore", "ExplorationStore", "Finding", "FindingRecorder",
    "Node", "NodeKind", "EdgeKind", "NODE_STATES",
    # agents
    "Planner", "Worker", "Retester", "TriggerEvent", "PlanOutcome", "WriteCounts",
    # ontology / knowledge
    "OntologyClient", "EvolutionAdapter", "EvaluationGate",
    # learning
    "LearningLoopHooks", "Memory", "Verdict", "Verification", "ActorLearning", "Phase",
    # platform
    "AccountStore", "Organization", "SecurityKey",
    "ArtifactIntake", "Artifact", "ArtifactKind", "VerificationStatus",
    "SandboxProvider", "Sandbox", "ScopeAuthority",
    "AnalysisOrchestrator", "AnalysisRun", "Suite", "ReportBuilder", "Report",
]
