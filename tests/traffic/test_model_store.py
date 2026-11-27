"""Traffic model (body decode) + store (record/get/exists/replay) — Phase 6."""

from __future__ import annotations

import gzip
import zlib

from nexxr.traffic.model import CapturedRequest, CapturedResponse, Exchange, decode_body
from nexxr.traffic.store import TrafficStore


def test_decode_identity_and_gzip_and_deflate() -> None:
    raw = b"<html>reflected: <script>alert(1)</script></html>"
    assert decode_body(raw, "") == raw
    assert decode_body(gzip.compress(raw), "gzip") == raw
    assert decode_body(zlib.compress(raw), "deflate") == raw


def test_decode_fails_open_on_garbage() -> None:
    assert decode_body(b"not-gzip", "gzip") == b"not-gzip"


def test_response_text_decodes() -> None:
    resp = CapturedResponse(status=200, headers={"Content-Encoding": "gzip"}, body=gzip.compress(b"hello"))
    assert resp.text() == "hello"


def test_request_host_from_url() -> None:
    assert CapturedRequest(method="GET", url="http://app:8080/login").host == "app"


def test_store_record_get_exists() -> None:
    store = TrafficStore()
    ref = store.record(request=CapturedRequest("GET", "http://app/x"),
                       response=CapturedResponse(200, {}, b"ok"))
    assert store.exists(ref) is True
    assert store.exists("nope") is False
    exchange = store.get(ref)
    assert exchange is not None and exchange.response.body == b"ok"


def test_store_list_filters_by_host() -> None:
    store = TrafficStore()
    store.record(request=CapturedRequest("GET", "http://app/a"))
    store.record(request=CapturedRequest("GET", "http://other/b"))
    assert [e.host for e in store.list(host="app")] == ["app"]


async def test_replay_reissues_the_stored_request() -> None:
    store = TrafficStore()
    ref = store.record(request=CapturedRequest("POST", "http://app/login", {}, b"user=admin"))

    seen: dict = {}

    async def sender(req: CapturedRequest) -> CapturedResponse:
        seen["method"] = req.method
        seen["body"] = req.body
        return CapturedResponse(200, {}, b"replayed")

    response = await store.replay(ref, sender)
    assert response.body == b"replayed"
    assert seen == {"method": "POST", "body": b"user=admin"}
