"""Raw conversation persistence.

The loop records each request/response/tool-result as a JSONL entry per session so a
run can be replayed and audited. Backends: in-memory (tests), file (JSONL), and null.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

_SAFE = re.compile(r"[^A-Za-z0-9._-]+")


def _safe_name(session_id: str) -> str:
    return _SAFE.sub("_", session_id).strip("_") or "session"


@runtime_checkable
class Transcript(Protocol):
    def record(self, session_id: str, entry: dict[str, Any]) -> None: ...


class NullTranscript:
    """Discards everything (default)."""

    def record(self, session_id: str, entry: dict[str, Any]) -> None:  # noqa: D401
        return None


class MemoryTranscript:
    """Keeps entries in memory, keyed by session id (tests)."""

    def __init__(self) -> None:
        self.entries: dict[str, list[dict[str, Any]]] = {}

    def record(self, session_id: str, entry: dict[str, Any]) -> None:
        self.entries.setdefault(session_id, []).append(entry)


class FileTranscript:
    """Appends one JSON object per line to ``<dir>/<session>.jsonl``."""

    def __init__(self, directory: str | Path) -> None:
        self.dir = Path(directory)
        self.dir.mkdir(parents=True, exist_ok=True)

    def record(self, session_id: str, entry: dict[str, Any]) -> None:
        path = self.dir / f"{_safe_name(session_id)}.jsonl"
        with path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(entry, ensure_ascii=False) + "\n")
