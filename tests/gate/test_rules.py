"""Intercept rule evaluation (Phase 3)."""

from __future__ import annotations

import pytest

from nexxr.contracts.hooks import Decision
from nexxr.gate.rules import Rule, RuleSet


def test_string_rule_substring() -> None:
    rs = RuleSet([Rule("string", "rm -rf", Decision.DENY, note="no recursive delete")])
    assert rs.evaluate("sudo rm -rf /").decision is Decision.DENY
    assert rs.evaluate("ls -la") is None


def test_regex_rule() -> None:
    rs = RuleSet([Rule("regex", r"\bcurl\b.*evil\.com", Decision.DENY)])
    assert rs.evaluate("curl http://evil.com").decision is Decision.DENY
    assert rs.evaluate("curl http://ok.com") is None


def test_argv_allow_is_conservative() -> None:
    rs = RuleSet([Rule("argv", ["git", "push"], Decision.ALLOW)])
    assert rs.evaluate("git push --force").decision is Decision.ALLOW
    assert rs.evaluate("sudo git push") is None  # wrapper: allow does not leak


def test_argv_deny_is_thorough() -> None:
    rs = RuleSet([Rule("argv", ["rm", "-rf"], Decision.DENY)])
    assert rs.evaluate("echo x | rm -rf /tmp").decision is Decision.DENY  # inside a pipeline


def test_first_match_wins() -> None:
    rs = RuleSet([
        Rule("argv", ["git", "push"], Decision.ALLOW),
        Rule("string", "git", Decision.DENY),
    ])
    assert rs.evaluate("git push").decision is Decision.ALLOW  # allow rule first


def test_order_matters_deny_first() -> None:
    rs = RuleSet([
        Rule("string", "push", Decision.ASK),
        Rule("argv", ["git", "push"], Decision.ALLOW),
    ])
    assert rs.evaluate("git push").decision is Decision.ASK


@pytest.mark.parametrize("bad", [[], ["a"] * 9, ["", "x"]])
def test_bad_argv_pattern_rejected(bad) -> None:
    with pytest.raises(ValueError):
        Rule("argv", bad, Decision.DENY)


def test_bad_regex_rejected() -> None:
    with pytest.raises(ValueError):
        Rule("regex", "(unclosed", Decision.DENY)


def test_empty_string_pattern_rejected() -> None:
    with pytest.raises(ValueError):
        Rule("string", "", Decision.DENY)
