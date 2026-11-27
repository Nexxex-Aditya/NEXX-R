"""Evidence: bind captured traffic to a finding and verify it.

A finding is only trustworthy if its claim is backed by what the artifact actually
returned. `verify_quotes` checks that each verbatim quote appears in the decoded
response body; `EvidenceStore.verify_finding` reports a finding as verified only when it
has at least one bound exchange whose quotes all appear in that exchange's captured
response. This is how a finding keeps its receipts.
"""

from __future__ import annotations

import secrets
from collections.abc import Sequence
from dataclasses import dataclass

from ..traffic.model import decode_body
from ..traffic.store import TrafficStore


@dataclass(frozen=True)
class QuoteCheck:
    verified: bool
    matched: tuple[str, ...]
    missing: tuple[str, ...]


def verify_quotes(quotes: Sequence[str], body: bytes, content_encoding: str = "") -> QuoteCheck:
    """Check each (non-empty) quote appears verbatim in the decoded body. With no quotes,
    nothing is verified (an evidence-free claim is not proof)."""
    text = decode_body(body, content_encoding).decode("utf-8", "replace")
    quotes = [q for q in quotes if q]
    matched = tuple(q for q in quotes if q in text)
    missing = tuple(q for q in quotes if q not in text)
    return QuoteCheck(verified=bool(quotes) and not missing, matched=matched, missing=missing)


@dataclass(frozen=True)
class EvidenceSnapshot:
    id: str
    exchange_ref: str
    finding_id: int
    quotes: tuple[str, ...]


class EvidenceStore:
    def __init__(self, traffic: TrafficStore) -> None:
        self._traffic = traffic
        self._by_id: dict[str, EvidenceSnapshot] = {}
        self._by_finding: dict[int, list[str]] = {}

    def bind(self, *, exchange_ref: str, finding_id: int, quotes: Sequence[str] = ()) -> str:
        """Bind a captured exchange to a finding as evidence. The exchange must exist."""
        if not self._traffic.exists(exchange_ref):
            raise KeyError(f"no captured exchange {exchange_ref}")
        evidence_id = secrets.token_hex(8)
        snapshot = EvidenceSnapshot(evidence_id, exchange_ref, int(finding_id), tuple(quotes))
        self._by_id[evidence_id] = snapshot
        self._by_finding.setdefault(int(finding_id), []).append(evidence_id)
        return evidence_id

    def for_finding(self, finding_id: int) -> list[EvidenceSnapshot]:
        return [self._by_id[e] for e in self._by_finding.get(int(finding_id), [])]

    def verify_finding(self, finding_id: int) -> bool:
        for snapshot in self.for_finding(finding_id):
            if not snapshot.quotes:
                continue
            exchange = self._traffic.get(snapshot.exchange_ref)
            if exchange is None or exchange.response is None:
                continue
            if verify_quotes(
                snapshot.quotes, exchange.response.body, exchange.response.content_encoding
            ).verified:
                return True
        return False
