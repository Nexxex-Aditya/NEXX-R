"""Scope authority — the hard product boundary.

A target is in scope only when it is one of the sandboxed artifact's own surfaces.
Everything else — live sites, third-party systems, the open internet — is out of scope.
The default authority denies everything, so before a sandbox is provisioned nothing is
reachable (fail closed). Combined with the sandbox's no-egress network policy, this makes
a non-artifact target structurally unreachable, not merely disallowed.
"""

from __future__ import annotations

from urllib.parse import urlsplit

from ..contracts.product import Sandbox


def target_host(target: str) -> str:
    """Extract the host from a URL, ``host:port``, or bare host (IPv6-aware). Empty on
    anything we cannot read a host from."""
    t = (target or "").strip()
    if not t:
        return ""
    if "://" in t:
        return urlsplit(t).hostname or ""
    t = t.split("/", 1)[0]  # drop any path
    if t.startswith("[") and "]" in t:  # [ipv6]:port
        return t[1 : t.index("]")]
    return t.split(":", 1)[0]


class DenyAllScopeAuthority:
    """Denies every target. The default until a sandbox defines its surfaces."""

    def is_in_scope(self, sandbox: Sandbox, target: str) -> bool:
        return False


class SandboxScopeAuthority:
    """In scope only for a host in the sandbox's ``allowed_targets`` surface set."""

    def is_in_scope(self, sandbox: Sandbox, target: str) -> bool:
        if sandbox is None or sandbox.status == "gone":
            return False
        host = target_host(target)
        if not host:
            return False
        allowed = {target_host(a) or a for a in sandbox.allowed_targets}
        return host in allowed
