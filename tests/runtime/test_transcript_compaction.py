"""Transcript sinks + context compaction (Phase 2)."""

from __future__ import annotations

import json

from nexxr.contracts.llm import Message
from nexxr.runtime.compaction import compact, estimate_tokens
from nexxr.runtime.transcript import FileTranscript, MemoryTranscript, Transcript


# ---------------------------------------------------------------- transcript
def test_memory_transcript_records_in_order() -> None:
    t = MemoryTranscript()
    assert isinstance(t, Transcript)
    t.record("s1", {"k": 1})
    t.record("s1", {"k": 2})
    assert t.entries["s1"] == [{"k": 1}, {"k": 2}]


def test_file_transcript_writes_jsonl(tmp_path) -> None:
    t = FileTranscript(tmp_path)
    t.record("exp1/planner", {"turn": 1})
    t.record("exp1/planner", {"turn": 2})
    files = list(tmp_path.glob("*.jsonl"))
    assert len(files) == 1  # one file for the session (name sanitised)
    lines = files[0].read_text(encoding="utf-8").splitlines()
    assert [json.loads(line)["turn"] for line in lines] == [1, 2]


# ---------------------------------------------------------------- compaction
def test_estimate_tokens_grows_with_content() -> None:
    short = [Message("user", "hi")]
    long = [Message("user", "x" * 4000)]
    assert estimate_tokens(long) > estimate_tokens(short)


def test_compact_is_noop_when_small() -> None:
    msgs = [Message("user", "a"), Message("assistant", "b")]
    assert compact(msgs, window_tokens=10_000) == msgs


def test_compact_folds_long_history_and_keeps_recent() -> None:
    msgs = [Message("assistant" if i % 2 else "user", "y" * 400) for i in range(20)]
    out = compact(msgs, window_tokens=100, keep_recent=4)
    assert len(out) < len(msgs)
    assert "[Compacted context]" in out[0].content  # summary first (no system head here)
    assert out[-4:] == msgs[-4:]  # recent tail preserved verbatim


def test_compact_preserves_leading_system_message() -> None:
    msgs = [Message("system", "SYS")] + [Message("user", "z" * 400) for _ in range(20)]
    out = compact(msgs, window_tokens=100, keep_recent=3)
    assert out[0].role == "system" and out[0].content == "SYS"
    assert "[Compacted context]" in out[1].content


def test_compact_uses_injected_summarizer() -> None:
    msgs = [Message("user", "w" * 400) for _ in range(20)]
    out = compact(msgs, window_tokens=100, keep_recent=2, summarizer=lambda m: "SUMMARY")
    assert any("SUMMARY" in str(x.content) for x in out)
