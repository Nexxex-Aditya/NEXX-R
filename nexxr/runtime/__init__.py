"""The agent runtime: LLM providers, the tool-call loop, the untrusted-output boundary,
context compaction and transcripts. Everything here depends only on `nexxr.contracts`,
so roles and the engine build on it without importing a concrete SDK. Real provider SDKs
are imported lazily. See docs/02-CYBER-MODULE.md.
"""

from __future__ import annotations

from .boundary import UntrustedBoundary, boundary_enabled
from .compaction import compact, estimate_tokens
from .loop import AgentResult, run_agent
from .providers import FakeProvider, get_provider, text_response, tool_response
from .transcript import FileTranscript, MemoryTranscript, NullTranscript, Transcript

__all__ = [
    "run_agent", "AgentResult",
    "UntrustedBoundary", "boundary_enabled",
    "compact", "estimate_tokens",
    "FakeProvider", "get_provider", "text_response", "tool_response",
    "Transcript", "NullTranscript", "MemoryTranscript", "FileTranscript",
]
