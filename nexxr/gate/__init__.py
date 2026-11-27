"""Execution safety gate: command-argv parsing, scope/target authority, DNS pinning,
redirect re-checks, and operator rules. Security-critical; fail closed.
See docs/02-CYBER-MODULE.md.
"""

from __future__ import annotations

from .argv import argv_allow_match, argv_scan_match, extract_commands, tokenize_simple
from .dial import PinDecision, check_redirect_chain, pin_target
from .rules import Rule, RuleSet
from .scope import DenyAllScopeAuthority, SandboxScopeAuthority, target_host

__all__ = [
    "argv_allow_match", "argv_scan_match", "extract_commands", "tokenize_simple",
    "Rule", "RuleSet",
    "SandboxScopeAuthority", "DenyAllScopeAuthority", "target_host",
    "pin_target", "check_redirect_chain", "PinDecision",
]
