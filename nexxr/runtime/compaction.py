"""Context compaction.

When the running message history is estimated to exceed the model's window, older
turns are folded into a summary so the conversation can continue. A real summariser (an
LLM call) can be injected; the default is a deterministic, dependency-free digest used
by tests and as a safe fallback.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence

from ..contracts.llm import Message

Summarizer = Callable[[Sequence[Message]], str]


def _as_text(content: str | list) -> str:
    return content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)


def estimate_tokens(messages: Sequence[Message]) -> int:
    """Rough token estimate (~4 chars/token). Good enough to drive compaction."""
    return sum(max(1, len(_as_text(m.content)) // 4) for m in messages)


def _default_summary(messages: Sequence[Message]) -> str:
    lines = []
    for m in messages:
        text = _as_text(m.content).replace("\n", " ")
        lines.append(f"- {m.role}: {text[:200]}")
    return "earlier turns, condensed:\n" + "\n".join(lines)


def compact(
    messages: Sequence[Message],
    *,
    window_tokens: int,
    keep_recent: int = 6,
    summarizer: Summarizer | None = None,
) -> list[Message]:
    """Return a (possibly) shortened history.

    No-op when the history is within ``window_tokens`` or too short to fold. Otherwise a
    leading system message (if any) is preserved, the middle is replaced by one summary
    message, and the most recent ``keep_recent`` messages are kept verbatim.
    """
    msgs = list(messages)
    if estimate_tokens(msgs) <= window_tokens or len(msgs) <= keep_recent + 1:
        return msgs

    head: list[Message] = []
    body = msgs
    if msgs and msgs[0].role == "system":
        head, body = [msgs[0]], msgs[1:]

    if len(body) <= keep_recent:
        return msgs  # nothing to fold once the head is set aside

    fold, recent = body[:-keep_recent], body[-keep_recent:]
    summary_text = summarizer(fold) if summarizer else _default_summary(fold)
    summary = Message(role="user", content=f"[Compacted context]\n{summary_text}")
    return [*head, summary, *recent]
