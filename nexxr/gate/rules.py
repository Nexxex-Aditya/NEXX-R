"""Intercept rules: operator-configured allow/deny/ask over a command string.

A rule matches by ``string`` (substring), ``regex``, or ``argv`` (prefix). The argv
matcher deliberately differs by action: an ``allow`` uses the conservative
single-simple-command match, while ``deny``/``ask`` use the thorough scan that also sees
inside pipelines and wrappers. Rules are evaluated in order; the first match wins. No
match returns ``None`` so the caller (guard) applies its default (deny for network).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

from ..contracts.hooks import Decider, Decision, HookResult
from .argv import argv_allow_match, argv_scan_match

MatchType = Literal["string", "regex", "argv"]
_MAX_ARGV = 8


@dataclass(frozen=True)
class Rule:
    match_type: MatchType
    pattern: str | list[str]
    action: Decision
    note: str = ""

    def __post_init__(self) -> None:
        if self.match_type == "argv":
            if not isinstance(self.pattern, list) or not (1 <= len(self.pattern) <= _MAX_ARGV):
                raise ValueError("argv pattern must be a list of 1..8 tokens")
            if any((not isinstance(t, str) or t == "") for t in self.pattern):
                raise ValueError("argv tokens must be non-empty strings")
        else:
            if not isinstance(self.pattern, str) or self.pattern == "":
                raise ValueError(f"{self.match_type} pattern must be a non-empty string")
            if self.match_type == "regex":
                try:
                    re.compile(self.pattern)  # fail fast on a bad regex
                except re.error as exc:
                    raise ValueError(f"invalid regex pattern: {exc}") from exc

    def matches(self, command: str) -> bool:
        if self.match_type == "string":
            return str(self.pattern) in command
        if self.match_type == "regex":
            return re.search(str(self.pattern), command) is not None
        pattern = list(self.pattern)  # argv
        if self.action is Decision.ALLOW:
            return argv_allow_match(pattern, command)
        return argv_scan_match(pattern, command)


@dataclass
class RuleSet:
    rules: list[Rule] = field(default_factory=list)

    def evaluate(self, command: str) -> HookResult | None:
        """First matching rule's decision, or None if nothing matched."""
        for rule in self.rules:
            if rule.matches(command):
                return HookResult(
                    decision=rule.action,
                    decided_by=Decider.RULE,
                    reason=rule.note or f"{rule.match_type} rule",
                )
        return None
