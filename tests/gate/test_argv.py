"""Argv gate: conservative allow-matching, thorough deny-scanning, fail-closed (Phase 3).

These are the security spec for command allow rules. A case is never relaxed to fit the
implementation; the implementation must satisfy the case.
"""

from __future__ import annotations

import pytest

from nexxr.gate.argv import (
    argv_allow_match,
    argv_scan_match,
    extract_commands,
    tokenize_simple,
)


# --------------------------------------------------- allow-matching (conservative)
@pytest.mark.parametrize(
    "command,matches",
    [
        ("git push", True),
        ("git push --force", True),        # flags after the prefix are fine
        ("git -C /repo push", False),      # prefix must match position for position
        ("git pull", False),
        ("git push | tee log", False),     # pipeline -> no allow
        ("git push && rm -rf /", False),   # list -> no allow
        ("git push; rm -rf /", False),     # sequence -> no allow
        ("env X=1 git push", False),       # wrapper -> no allow
        ("sudo git push", False),          # wrapper -> no allow
        ("FOO=bar git push", False),       # assignment prefix -> no allow
        ("git push > out", False),         # redirection -> no allow
        ("git push $(whoami)", False),     # substitution -> no allow
        ("git push `id`", False),          # backtick substitution -> no allow
    ],
)
def test_allow_git_push(command: str, matches: bool) -> None:
    assert argv_allow_match(["git", "push"], command) is matches


def test_unbalanced_quotes_fail_closed_for_allow() -> None:
    assert tokenize_simple("echo 'unterminated") is None
    assert argv_allow_match(["echo"], "echo 'unterminated") is False


def test_simple_command_tokenises() -> None:
    assert tokenize_simple("nmap -sV 10.0.0.1") == ["nmap", "-sV", "10.0.0.1"]


# ------------------------------------------------------ deny-scanning (thorough)
@pytest.mark.parametrize(
    "command",
    [
        "rm -rf /tmp/x",
        "echo hi | rm -rf /tmp/x",       # inside a pipeline
        "sudo rm -rf /tmp/x",            # behind a wrapper
        "env A=1 rm -rf /tmp/x",         # behind an assignment+wrapper
        "ls; rm -rf /tmp/x",             # after a sequence
        "true && rm -rf /tmp/x",         # after a list
        "xargs rm -rf",                  # wrapper exposes inner rm
    ],
)
def test_deny_scan_finds_rm_rf_everywhere(command: str) -> None:
    assert argv_scan_match(["rm", "-rf"], command) is True


def test_deny_scan_no_false_match() -> None:
    assert argv_scan_match(["rm", "-rf"], "ls -la | grep rm") is False


def test_deny_scan_unparseable_matches_fail_closed() -> None:
    # a substitution we cannot see into -> deny-scan returns True (conservative)
    assert argv_scan_match(["rm", "-rf"], "$(get-cmd)") is True
    assert argv_scan_match(["rm", "-rf"], "echo `rm -rf /`") is True


def test_extract_commands_splits_pipeline_and_strips_wrapper() -> None:
    cmds = extract_commands("sudo nmap -sV t | grep open")
    assert ["nmap", "-sV", "t"] in cmds
    assert ["grep", "open"] in cmds
