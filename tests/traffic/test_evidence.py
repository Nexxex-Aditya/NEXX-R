"""Evidence binding + verbatim-quote verification (Phase 6)."""

from __future__ import annotations

import gzip

import pytest

from nexxr.evidence import EvidenceStore, verify_quotes
from nexxr.traffic.model import CapturedRequest, CapturedResponse
from nexxr.traffic.store import TrafficStore


def test_verify_quotes_all_present() -> None:
    body = b"<p>Hello <script>alert(1)</script></p>"
    check = verify_quotes(["<script>alert(1)</script>"], body)
    assert check.verified is True


def test_verify_quotes_missing_one_fails() -> None:
    check = verify_quotes(["present", "absent"], b"this contains present only")
    assert check.verified is False
    assert check.missing == ("absent",)


def test_verify_quotes_no_quotes_is_not_proof() -> None:
    assert verify_quotes([], b"anything").verified is False


def test_verify_quotes_decodes_gzip() -> None:
    body = gzip.compress(b"reflected payload: <img src=x onerror=1>")
    check = verify_quotes(["<img src=x onerror=1>"], body, content_encoding="gzip")
    assert check.verified is True


def _store_with_exchange(body: bytes, encoding: str = "") -> tuple[TrafficStore, str]:
    store = TrafficStore()
    headers = {"Content-Encoding": encoding} if encoding else {}
    ref = store.record(
        request=CapturedRequest("GET", "http://app/x"),
        response=CapturedResponse(200, headers, body),
    )
    return store, ref


def test_bind_requires_existing_exchange() -> None:
    store = TrafficStore()
    with pytest.raises(KeyError):
        EvidenceStore(store).bind(exchange_ref="missing", finding_id=1, quotes=["x"])


def test_finding_verified_when_quote_in_captured_response() -> None:
    store, ref = _store_with_exchange(b"<html><script>alert(1)</script></html>")
    evidence = EvidenceStore(store)
    evidence.bind(exchange_ref=ref, finding_id=42, quotes=["<script>alert(1)</script>"])
    assert evidence.verify_finding(42) is True


def test_finding_unverified_when_quote_absent() -> None:
    store, ref = _store_with_exchange(b"<html>nothing here</html>")
    evidence = EvidenceStore(store)
    evidence.bind(exchange_ref=ref, finding_id=7, quotes=["<script>alert(1)</script>"])
    assert evidence.verify_finding(7) is False


def test_finding_unverified_without_any_evidence() -> None:
    store, _ = _store_with_exchange(b"body")
    assert EvidenceStore(store).verify_finding(99) is False
