"""Artifact intake: upload, ownership verification, registry.

Implements `nexxr.contracts.product.ArtifactIntake`. An artifact starts `PENDING`;
analysis is refused until it is `VERIFIED`. Verification does two things: it re-hashes
the stored bundle to detect tampering since upload, and it checks a proof of ownership
(here, the issued control token). A mismatch rejects the artifact.

The bundle bytes live in object storage in production; this in-memory intake keeps the
local bundle path and digest, which is enough for the gate semantics and their tests.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from ..contracts.product import Artifact, ArtifactKind, VerificationStatus


def _digest_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


@dataclass
class _Record:
    artifact: Artifact
    blob_path: str
    challenge: str


class InMemoryArtifactIntake:
    def __init__(self) -> None:
        self._records: dict[str, _Record] = {}

    async def upload(self, org_id: str, kind: ArtifactKind | str, blob_path: str) -> Artifact:
        if not Path(blob_path).is_file():
            raise FileNotFoundError(blob_path)
        artifact = Artifact(
            id=f"art_{secrets.token_hex(6)}",
            org_id=org_id,
            kind=ArtifactKind(kind) if not isinstance(kind, ArtifactKind) else kind,
            digest=_digest_file(blob_path),
            verification=VerificationStatus.PENDING,
            metadata={},
        )
        self._records[artifact.id] = _Record(artifact, blob_path, secrets.token_hex(16))
        return artifact

    def challenge(self, artifact_id: str) -> str:
        """The ownership challenge the uploader must prove control of."""
        return self._records[artifact_id].challenge

    def set_surfaces(self, artifact_id: str, surfaces: list[str]) -> None:
        record = self._records[artifact_id]
        record.artifact = replace(
            record.artifact, metadata={**record.artifact.metadata, "surfaces": list(surfaces)}
        )

    async def verify_ownership(self, artifact_id: str, proof: dict[str, Any]) -> VerificationStatus:
        record = self._records.get(artifact_id)
        if record is None:
            raise KeyError(f"no artifact {artifact_id}")
        # Tamper check: the bundle must be byte-identical to what was uploaded.
        if _digest_file(record.blob_path) != record.artifact.digest:
            record.artifact = replace(record.artifact, verification=VerificationStatus.REJECTED)
            return VerificationStatus.REJECTED
        token = str(proof.get("token", "")) if isinstance(proof, dict) else ""
        verified = bool(token) and hmac.compare_digest(token, record.challenge)
        status = VerificationStatus.VERIFIED if verified else VerificationStatus.REJECTED
        record.artifact = replace(record.artifact, verification=status)
        return status

    async def get(self, artifact_id: str) -> Artifact | None:
        record = self._records.get(artifact_id)
        return record.artifact if record else None

    async def is_analyzable(self, artifact_id: str) -> bool:
        artifact = await self.get(artifact_id)
        return artifact is not None and artifact.verification is VerificationStatus.VERIFIED
