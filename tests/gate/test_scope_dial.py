"""Scope authority (deny-by-default) + pinned dialing / redirect re-checking (Phase 3)."""

from __future__ import annotations

from nexxr.contracts.product import Sandbox
from nexxr.gate.dial import check_redirect_chain, pin_target
from nexxr.gate.scope import DenyAllScopeAuthority, SandboxScopeAuthority, target_host


def _sandbox(*targets: str) -> Sandbox:
    return Sandbox(id="s1", artifact_id="a1", allowed_targets=frozenset(targets), status="ready")


# ----------------------------------------------------------------- scope
def test_target_host_parsing() -> None:
    assert target_host("http://app:8080/login") == "app"
    assert target_host("app:8080") == "app"
    assert target_host("10.0.0.5") == "10.0.0.5"
    assert target_host("[2001:db8::1]:443") == "2001:db8::1"
    assert target_host("") == ""


def test_deny_all_is_default() -> None:
    authority = DenyAllScopeAuthority()
    assert authority.is_in_scope(_sandbox("app:8080"), "http://app:8080/") is False


def test_in_scope_only_for_artifact_surfaces() -> None:
    authority = SandboxScopeAuthority()
    sandbox = _sandbox("app:8080", "10.0.0.5")
    assert authority.is_in_scope(sandbox, "http://app:8080/login") is True
    assert authority.is_in_scope(sandbox, "http://10.0.0.5/") is True
    # everything else is out of scope
    assert authority.is_in_scope(sandbox, "https://example.com/") is False
    assert authority.is_in_scope(sandbox, "http://169.254.169.254/") is False  # cloud metadata
    assert authority.is_in_scope(sandbox, "http://other-tenant/") is False


def test_gone_sandbox_denies() -> None:
    authority = SandboxScopeAuthority()
    sandbox = Sandbox(id="s", artifact_id="a", allowed_targets=frozenset({"app"}), status="gone")
    assert authority.is_in_scope(sandbox, "http://app/") is False


# ------------------------------------------------------------------ dial
def _in_scope_app(target: str) -> bool:
    return target_host(target) == "app"


def _resolver(host: str) -> set[str]:
    return {"10.0.0.9"} if host == "app" else set()


def test_pin_allows_in_scope_and_pins_addresses() -> None:
    d = pin_target("http://app/x", in_scope=_in_scope_app, resolve=_resolver)
    assert d.allowed is True and d.addresses == frozenset({"10.0.0.9"})


def test_pin_denies_out_of_scope() -> None:
    d = pin_target("http://evil.com/", in_scope=_in_scope_app, resolve=_resolver)
    assert d.allowed is False and d.reason == "out of scope"


def test_pin_denies_unresolvable_in_scope_host() -> None:
    d = pin_target("http://app/", in_scope=lambda t: True, resolve=lambda h: set())
    assert d.allowed is False and d.reason == "unresolved"


def test_redirect_chain_rechecks_every_hop() -> None:
    # starts in scope, then redirects off-scope -> the whole chain is denied
    chain = ["http://app/start", "http://app/next", "http://evil.com/gotcha"]
    d = check_redirect_chain(chain, in_scope=_in_scope_app, resolve=_resolver)
    assert d.allowed is False and d.host == "evil.com"


def test_redirect_chain_all_in_scope_allowed() -> None:
    chain = ["http://app/a", "http://app/b"]
    d = check_redirect_chain(chain, in_scope=_in_scope_app, resolve=_resolver)
    assert d.allowed is True


def test_empty_chain_denied() -> None:
    assert check_redirect_chain([], in_scope=_in_scope_app, resolve=_resolver).allowed is False
