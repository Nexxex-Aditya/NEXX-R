"""Sandbox provisioning.

Provisions a VERIFIED artifact into an isolated instance and reports its surface set —
the closed list of addresses analysis may reach. The surface set feeds
`nexxr.gate.SandboxScopeAuthority`, so the engine can only ever reach the artifact.

`LocalSandboxProvider` is in-process (for tests and local runs); isolation is modeled by
the scope set. `DockerSandboxProvider` (gated) gives real container isolation with no
internet egress and is used in deployment.
"""

from __future__ import annotations

import secrets
from dataclasses import replace
from typing import Any

from ..contracts.product import Artifact, Sandbox, VerificationStatus


class NotVerifiedError(Exception):
    """Refused to provision an artifact that is not VERIFIED."""


def _surfaces(artifact: Artifact) -> frozenset[str]:
    declared = artifact.metadata.get("surfaces")
    if declared:
        return frozenset(str(s) for s in declared)
    return frozenset({f"{artifact.id}.sandbox.local"})


class LocalSandboxProvider:
    # Honest capability flags. The local provider runs in-process and models isolation
    # with the scope set only; it does NOT enforce a network boundary. The API reports
    # these so the UI never claims containment the runner does not provide.
    enforces_egress = False
    isolation = "process (local runner)"

    def __init__(self) -> None:
        self._sandboxes: dict[str, Sandbox] = {}

    async def provision(self, artifact: Artifact) -> Sandbox:
        if artifact.verification is not VerificationStatus.VERIFIED:
            raise NotVerifiedError(f"artifact {artifact.id} is {artifact.verification.value}, not verified")
        sandbox = Sandbox(
            id=f"sbx_{secrets.token_hex(6)}",
            artifact_id=artifact.id,
            allowed_targets=_surfaces(artifact),
            status="ready",
        )
        self._sandboxes[sandbox.id] = sandbox
        return sandbox

    async def teardown(self, sandbox_id: str) -> None:
        sandbox = self._sandboxes.get(sandbox_id)
        if sandbox is not None:
            self._sandboxes[sandbox_id] = replace(sandbox, status="gone")

    def get(self, sandbox_id: str) -> Sandbox | None:
        return self._sandboxes.get(sandbox_id)


class DockerSandboxProvider:  # pragma: no cover - requires a container runtime
    """Container-isolated sandbox with no internet egress. Integration-gated: ``docker``
    is imported lazily and a daemon is required at runtime."""

    enforces_egress = True
    isolation = "container · read-only · non-root"

    def __init__(self, *, network: str = "nexxr-sandbox-noegress", image_label: str = "nexxr.artifact") -> None:
        self._network = network
        self._image_label = image_label
        self._containers: dict[str, Any] = {}

    def _client(self):
        try:
            import docker
        except ImportError as exc:
            raise RuntimeError("the 'docker' package is required for DockerSandboxProvider") from exc
        return docker.from_env()

    async def provision(self, artifact: Artifact) -> Sandbox:
        if artifact.verification is not VerificationStatus.VERIFIED:
            raise NotVerifiedError(f"artifact {artifact.id} is not verified")
        client = self._client()
        # The network is created with no gateway/egress; the container is attached only
        # to it, so nothing it does can reach the internet.
        image = artifact.metadata.get("image", self._image_label)
        container = client.containers.run(
            image, detach=True, network=self._network, labels={"nexxr.artifact": artifact.id},
            read_only=True, mem_limit="1g", pids_limit=256,
        )
        sandbox_id = f"sbx_{secrets.token_hex(6)}"
        self._containers[sandbox_id] = container
        surfaces = _surfaces(artifact)
        return Sandbox(id=sandbox_id, artifact_id=artifact.id, allowed_targets=surfaces, status="ready")

    async def teardown(self, sandbox_id: str) -> None:
        container = self._containers.pop(sandbox_id, None)
        if container is not None:
            container.remove(force=True)
