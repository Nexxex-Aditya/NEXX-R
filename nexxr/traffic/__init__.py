"""Sandbox-internal recording proxy, replay, rewrite rules and the captured-traffic
model. The `RecordingAddon` runs inside mitmproxy; everything else is pure logic.
See docs/02-CYBER-MODULE.md.
"""

from __future__ import annotations

from .model import CapturedRequest, CapturedResponse, Exchange, decode_body
from .proxy import RecordingAddon
from .rewrite import RewriteEngine, RewriteRule
from .store import TrafficStore

__all__ = [
    "CapturedRequest", "CapturedResponse", "Exchange", "decode_body",
    "TrafficStore", "RewriteEngine", "RewriteRule", "RecordingAddon",
]
