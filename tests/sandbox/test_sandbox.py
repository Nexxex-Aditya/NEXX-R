"""Sandbox provisioning + scope wiring, end to end through the platform (Phase 7)."""

from __future__ import annotations

import pytest

from nexxr.accounts import InMemoryAccountStore
from nexxr.contracts.hooks import Decision, HookEvent
from nexxr.contracts.product import SandboxProvider
from nexxr.gate.scope import SandboxScopeAuthority
from nexxr.guard import build_guard
from nexxr.intake import InMemoryArtifactIntake
from nexxr.sandbox import LocalSandboxProvider, NotVerifiedError


def _bundle(tmp_path) -> str:
    path = tmp_path / "bundle.tar"
    path.write_bytes(b"artifact-bytes")
    return str(path)


def test_provider_satisfies_protocol() -> None:
    assert isinstance(LocalSandboxProvider(), SandboxProvider)


async def test_cannot_provision_unverified_artifact(tmp_path) -> None:
    intake = InMemoryArtifactIntake()
    art = await intake.upload("org_1", "app", _bundle(tmp_path))  # still PENDING
    with pytest.raises(NotVerifiedError):
        await LocalSandboxProvider().provision(art)


async def _verified_artifact(tmp_path, surfaces=("app:8080",)):
    accounts = InMemoryAccountStore()
    org = await accounts.create_organization("Acme", "a@b.test")
    intake = InMemoryArtifactIntake()
    art = await intake.upload(org.id, "app", _bundle(tmp_path))
    await intake.verify_ownership(art.id, {"token": intake.challenge(art.id)})
    intake.set_surfaces(art.id, list(surfaces))
    return await intake.get(art.id)


async def test_provision_verified_artifact_scopes_to_its_surfaces(tmp_path) -> None:
    art = await _verified_artifact(tmp_path, surfaces=("app:8080", "10.0.0.5"))
    provider = LocalSandboxProvider()
    sandbox = await provider.provision(art)
    assert sandbox.status == "ready"

    authority = SandboxScopeAuthority()
    assert authority.is_in_scope(sandbox, "http://app:8080/login") is True
    assert authority.is_in_scope(sandbox, "http://10.0.0.5/") is True
    assert authority.is_in_scope(sandbox, "https://evil.example/") is False

    await provider.teardown(sandbox.id)
    gone = provider.get(sandbox.id)
    assert gone.status == "gone"
    assert authority.is_in_scope(gone, "http://app:8080/") is False  # torn down -> nothing in scope


async def test_guard_built_from_sandbox_blocks_out_of_scope(tmp_path) -> None:
    art = await _verified_artifact(tmp_path, surfaces=("app:8080",))
    sandbox = await LocalSandboxProvider().provision(art)
    chain = build_guard(authority=SandboxScopeAuthority(), sandbox=sandbox)

    def _event(url: str) -> HookEvent:
        return HookEvent(task_id="t", role="worker", tool_name="http_request", arguments={"url": url})

    assert (await chain.evaluate(_event("http://app:8080/login"))).decision is Decision.ALLOW
    assert (await chain.evaluate(_event("http://169.254.169.254/"))).decision is Decision.DENY
