"""Small shared helpers for the roles."""

from __future__ import annotations

from typing import Any

from ..contracts.hooks import Hook, HookChain


def as_chain(hooks: Hook | HookChain | None) -> HookChain | None:
    """Normalise the engine's hook argument to a HookChain for the runtime loop."""
    if hooks is None or isinstance(hooks, HookChain):
        return hooks
    return HookChain([hooks])


def noop_emit(_record: Any) -> None:
    return None
