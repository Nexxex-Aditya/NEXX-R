"""Wires gate decisions into the runtime's pre-tool-use hook chain. See docs/02-CYBER-MODULE.md."""

from __future__ import annotations

from .hooks import AuditHook, RulesHook, ScopeHook, build_guard

__all__ = ["build_guard", "ScopeHook", "RulesHook", "AuditHook"]
