"""Pinned dialing + redirect re-checking (decision logic).

Two properties, enforced here independent of the socket layer:

  * **Pin at dial time.** A host is resolved at the moment of connection and the
    connection is allowed only to the addresses compared then — DNS cannot change
    between an allow decision and the connect (DNS rebinding).
  * **Re-check every redirect hop.** A redirect is not trusted; each hop is put back
    through the scope check before it is followed.

The resolver and scope predicate are injected, so this is unit-tested without real DNS
or sockets. The socket binding that uses these decisions lands with the sandbox proxy.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from .scope import target_host

Resolver = Callable[[str], set[str]]
InScope = Callable[[str], bool]


@dataclass(frozen=True)
class PinDecision:
    allowed: bool
    host: str
    addresses: frozenset[str]
    reason: str


def pin_target(target: str, *, in_scope: InScope, resolve: Resolver) -> PinDecision:
    """Decide whether ``target`` may be dialed, pinning the addresses resolved now."""
    host = target_host(target)
    if not host:
        return PinDecision(False, "", frozenset(), "no host")
    if not in_scope(target):
        return PinDecision(False, host, frozenset(), "out of scope")
    try:
        addresses = frozenset(resolve(host))
    except Exception as exc:  # resolution failure -> fail closed
        return PinDecision(False, host, frozenset(), f"resolve error: {exc}")
    if not addresses:
        return PinDecision(False, host, frozenset(), "unresolved")
    return PinDecision(True, host, addresses, "pinned")


def check_redirect_chain(urls: list[str], *, in_scope: InScope, resolve: Resolver) -> PinDecision:
    """Re-check each hop. Returns the first denial, or the final allowed pin. An empty
    chain is denied."""
    decision = PinDecision(False, "", frozenset(), "empty chain")
    for url in urls:
        decision = pin_target(url, in_scope=in_scope, resolve=resolve)
        if not decision.allowed:
            return decision
    return decision
