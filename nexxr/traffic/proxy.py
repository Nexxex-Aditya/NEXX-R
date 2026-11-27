"""Recording proxy addon (mitmproxy).

Integration-gated: this is a mitmproxy addon, driven by a running mitmproxy process at
runtime, so it is not exercised by the default suite (the model/store/rewrite/evidence
logic it relies on is). Load `RecordingAddon` into mitmproxy inside the sandbox:

  * on each request it enforces the scope boundary at the network layer (defense in
    depth with the gate) — an out-of-scope destination is killed, never forwarded;
  * it applies the rewrite rules;
  * on each response it records the exchange (bodies truncated) into the TrafficStore,
    where findings bind to it as evidence.
"""

from __future__ import annotations

import secrets
from collections.abc import Callable
from datetime import datetime, timezone

from .model import CapturedRequest, CapturedResponse, Exchange
from .rewrite import RewriteEngine
from .store import TrafficStore

InScope = Callable[[str], bool]
_DEFAULT_BODY_LIMIT = 256 * 1024


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _truncate(body: bytes, limit: int) -> bytes:
    return body[:limit] if limit and len(body) > limit else body


class RecordingAddon:  # pragma: no cover - requires a running mitmproxy
    def __init__(
        self,
        store: TrafficStore,
        rewrite: RewriteEngine | None = None,
        in_scope: InScope | None = None,
        body_limit: int = _DEFAULT_BODY_LIMIT,
    ) -> None:
        self.store = store
        self.rewrite = rewrite or RewriteEngine()
        self.in_scope = in_scope
        self.body_limit = body_limit

    # --- mitmproxy hooks ----------------------------------------------------
    def request(self, flow) -> None:
        if self.in_scope is not None and not self.in_scope(flow.request.url):
            flow.kill()  # out of scope: never forwarded off the sandbox
            return
        rewritten = self.rewrite.on_request(self._to_request(flow.request))
        self._apply_request(flow.request, rewritten)

    def response(self, flow) -> None:
        request = self._to_request(flow.request)
        response = self.rewrite.on_response(request, self._to_response(flow.response))
        self._apply_response(flow.response, response)
        self.store.record(Exchange(
            id=secrets.token_hex(8),
            request=CapturedRequest(request.method, request.url, request.headers,
                                    _truncate(request.body, self.body_limit)),
            response=CapturedResponse(response.status, response.headers,
                                      _truncate(response.body, self.body_limit)),
            created_at=_now(),
        ))

    # --- conversions to/from the mitmproxy flow -----------------------------
    @staticmethod
    def _to_request(r) -> CapturedRequest:
        return CapturedRequest(method=r.method, url=r.url, headers=dict(r.headers),
                               body=bytes(r.raw_content or b""))

    @staticmethod
    def _to_response(r) -> CapturedResponse:
        return CapturedResponse(status=r.status_code, headers=dict(r.headers),
                                body=bytes(r.raw_content or b""))

    @staticmethod
    def _apply_request(r, new: CapturedRequest) -> None:
        r.headers.clear()
        for key, value in new.headers.items():
            r.headers[key] = value
        r.set_content(new.body)

    @staticmethod
    def _apply_response(r, new: CapturedResponse) -> None:
        r.status_code = new.status
        r.headers.clear()
        for key, value in new.headers.items():
            r.headers[key] = value
        r.set_content(new.body)
