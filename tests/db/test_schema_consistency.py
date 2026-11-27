"""The SQL CHECK constraints must match the Python enums (they must never drift)."""

from __future__ import annotations

import re

from nexxr.contracts.stores import NODE_STATES, NodeKind
from nexxr.db.migrate import SCHEMA_PATH

_SCHEMA = SCHEMA_PATH.read_text(encoding="utf-8")

# Matches lines like:  (kind = 'intent' AND state IN ('open','running',...))
_PAIR_RE = re.compile(r"kind\s*=\s*'(\w+)'\s*AND\s*state\s*IN\s*\(([^)]*)\)")


def _states_from_schema() -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for kind, states in _PAIR_RE.findall(_SCHEMA):
        out[kind] = {s.strip().strip("'") for s in states.split(",")}
    return out


def test_node_state_check_matches_enum() -> None:
    from_schema = _states_from_schema()
    from_python = {kind.value: set(states) for kind, states in NODE_STATES.items()}
    assert from_schema == from_python


def test_every_node_kind_is_allowed_in_kind_check() -> None:
    match = re.search(r"ck_node_kind CHECK \(kind IN \(([^)]*)\)\)", _SCHEMA)
    assert match is not None
    kinds = {s.strip().strip("'") for s in match.group(1).split(",")}
    assert kinds == {k.value for k in NodeKind}
