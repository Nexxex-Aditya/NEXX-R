"""Artifact intake: upload, ownership verification, tamper detection, refuse-until-verified."""

from __future__ import annotations

import pytest

from nexxr.contracts.product import ArtifactIntake, ArtifactKind, VerificationStatus
from nexxr.intake import InMemoryArtifactIntake


def _bundle(tmp_path, content: bytes = b"print('hi')\n") -> str:
    path = tmp_path / "bundle.tar"
    path.write_bytes(content)
    return str(path)


def test_store_satisfies_protocol() -> None:
    assert isinstance(InMemoryArtifactIntake(), ArtifactIntake)


async def test_upload_is_pending_and_not_analyzable(tmp_path) -> None:
    intake = InMemoryArtifactIntake()
    art = await intake.upload("org_1", ArtifactKind.CODE, _bundle(tmp_path))
    assert art.verification is VerificationStatus.PENDING
    assert await intake.is_analyzable(art.id) is False


async def test_verify_with_correct_challenge(tmp_path) -> None:
    intake = InMemoryArtifactIntake()
    art = await intake.upload("org_1", "app", _bundle(tmp_path))
    token = intake.challenge(art.id)
    status = await intake.verify_ownership(art.id, {"token": token})
    assert status is VerificationStatus.VERIFIED
    assert await intake.is_analyzable(art.id) is True


async def test_verify_with_wrong_token_rejected(tmp_path) -> None:
    intake = InMemoryArtifactIntake()
    art = await intake.upload("org_1", "app", _bundle(tmp_path))
    assert await intake.verify_ownership(art.id, {"token": "wrong"}) is VerificationStatus.REJECTED
    assert await intake.is_analyzable(art.id) is False


async def test_tampered_bundle_is_rejected(tmp_path) -> None:
    intake = InMemoryArtifactIntake()
    path = _bundle(tmp_path, b"original")
    art = await intake.upload("org_1", "app", path)
    token = intake.challenge(art.id)
    # someone swaps the bundle after upload
    (tmp_path / "bundle.tar").write_bytes(b"malicious-swap")
    assert await intake.verify_ownership(art.id, {"token": token}) is VerificationStatus.REJECTED


async def test_verify_unknown_artifact_errors() -> None:
    with pytest.raises(KeyError):
        await InMemoryArtifactIntake().verify_ownership("nope", {"token": "x"})
