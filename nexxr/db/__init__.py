"""Persistence: dual knowledge graph, findings, platform state, and AES-GCM-sealed
secrets. Stores implement the `nexxr.contracts.stores` Protocols; an in-memory backend
(`memory`) and a Postgres backend (`postgres`) share the same semantics.
See docs/02-CYBER-MODULE.md.
"""

from __future__ import annotations

from .memory import InMemoryAssetStore, InMemoryExplorationStore, InMemoryFindingRecorder
from .migrate import (
    Migration,
    MigrationDriftError,
    discover_migrations,
    run_migrations,
    sha256_text,
)
from .secrets import SealError, SecretSealer, generate_key, sealer_from

__all__ = [
    # secrets
    "SecretSealer", "SealError", "generate_key", "sealer_from",
    # migrations
    "Migration", "MigrationDriftError", "discover_migrations", "run_migrations", "sha256_text",
    # in-memory stores
    "InMemoryAssetStore", "InMemoryExplorationStore", "InMemoryFindingRecorder",
]
