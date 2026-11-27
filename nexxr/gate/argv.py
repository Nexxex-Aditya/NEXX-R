"""Command analysis for the execution gate.

Allow rules are matched *conservatively* and deny/ask rules *thoroughly*:

  * ``argv_allow_match`` returns True only when the command is a single simple command
    whose parsed prefix equals the pattern exactly. Any pipeline, list, redirection,
    subshell, substitution, background job, assignment prefix, wrapper (``env``,
    ``sudo``, ``xargs``, ``sh -c`` …) or unbalanced quoting makes it return False —
    i.e. an allow never leaks to a compound or wrapped command. Flags after the prefix
    are fine (``["git","push"]`` covers ``git push --force``) but the prefix must match
    position for position (``git -C /repo push`` does **not** match ``["git","push"]``).
  * ``argv_scan_match`` returns True if *any* simple command anywhere in the string
    (inside pipelines, lists, after wrappers) has the prefix, and returns True when the
    command cannot be parsed — deny/ask err toward matching.

This is a conservative stand-in for a full shell grammar; it fails closed. A stricter
``tree-sitter-bash`` backend can replace the internals later without changing callers.
"""

from __future__ import annotations

import re
import shlex
from collections.abc import Sequence

_ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
# Programs that run another command given as an argument: an allow for the inner
# command must never be granted via one of these, and deny-scanning strips them.
_WRAPPERS = frozenset({
    "env", "sudo", "doas", "su", "xargs", "nice", "time", "timeout", "nohup", "stdbuf",
    "watch", "sh", "bash", "zsh", "dash", "ksh", "command", "exec", "eval", "setsid",
    "chroot", "unshare", "ionice", "flock",
})
# Characters / sequences that always imply shell complexity (checked on the raw string).
_HARD_CHARS = (";", "\n", "\r", "`")
_SUBST = ("$(", "${", "<(", ">(")
_OP_CHARS = frozenset("|&<>()")


def _lex(command: str) -> list[str]:
    """Tokenise, keeping operator runs as their own tokens and NOT treating ``#`` as a
    comment. Raises ``ValueError`` on unbalanced quotes."""
    lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    lexer.commenters = ""
    return list(lexer)


def _is_operator(token: str) -> bool:
    return token != "" and all(c in _OP_CHARS for c in token)


def _has_hard_complexity(command: str) -> bool:
    return any(h in command for h in _HARD_CHARS) or any(s in command for s in _SUBST)


def tokenize_simple(command: str) -> list[str] | None:
    """Return the argv of a single simple command, or None if it is anything else."""
    if _has_hard_complexity(command):
        return None
    try:
        tokens = _lex(command)
    except ValueError:
        return None  # unbalanced quotes -> unparseable -> fail closed
    if not tokens or any(_is_operator(t) for t in tokens):
        return None
    if _ASSIGN_RE.match(tokens[0]) or tokens[0] in _WRAPPERS:
        return None
    return tokens


def _prefix_eq(pattern: Sequence[str], argv: Sequence[str]) -> bool:
    return len(pattern) <= len(argv) and list(argv[: len(pattern)]) == list(pattern)


def argv_allow_match(pattern: Sequence[str], command: str) -> bool:
    """Conservative: the command is one simple command with exactly this prefix."""
    argv = tokenize_simple(command)
    return argv is not None and _prefix_eq(pattern, argv)


def _strip_wrappers(argv: list[str]) -> list[str]:
    """Drop leading assignments and wrapper programs (with their flags/assignments) to
    expose the inner command."""
    i, n = 0, len(argv)
    while i < n:
        token = argv[i]
        if _ASSIGN_RE.match(token):
            i += 1
            continue
        if token in _WRAPPERS:
            i += 1
            while i < n and (argv[i].startswith("-") or _ASSIGN_RE.match(argv[i])):
                i += 1
            continue
        break
    return argv[i:]


def extract_commands(command: str) -> list[list[str]] | None:
    """Every simple command in the string (across ``; \\n | & && ||`` and wrappers), or
    None if the command cannot be parsed safely (unbalanced quotes or a substitution we
    cannot see into)."""
    commands: list[list[str]] = []
    for part in re.split(r"[;\n\r]", command):
        if any(s in part for s in _SUBST) or "`" in part:
            return None  # cannot see inside a substitution -> fail closed
        try:
            tokens = _lex(part)
        except ValueError:
            return None
        segment: list[str] = []
        for token in [*tokens, None]:
            if token is None or _is_operator(token):
                if segment:
                    inner = _strip_wrappers(segment)
                    if inner:
                        commands.append(inner)
                    segment = []
            else:
                segment.append(token)
    return commands


def argv_scan_match(pattern: Sequence[str], command: str) -> bool:
    """Thorough: any simple command has this prefix; unparseable -> match (deny/ask)."""
    commands = extract_commands(command)
    if commands is None:
        return True
    return any(_prefix_eq(pattern, argv) for argv in commands)


def argv_prefix_of(command: str) -> list[str] | None:
    """The human-readable argv prefix of a simple command (for display/audit)."""
    return tokenize_simple(command)
