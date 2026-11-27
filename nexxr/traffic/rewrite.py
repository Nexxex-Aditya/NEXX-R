"""Declarative traffic rewrite rules.

A rule matches a request (by method + url regex) and, in its phase, transforms the
message: set/remove headers and optionally substitute in the body. Request rules apply
to the outgoing request; response rules apply to the response with the originating
request available for matching. Rules are pure transforms over the immutable model,
so they are deterministic and unit-tested; the proxy applies them in order.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace

from .model import CapturedRequest, CapturedResponse


def _without(headers: dict[str, str], names: tuple[str, ...]) -> dict[str, str]:
    drop = {n.lower() for n in names}
    return {k: v for k, v in headers.items() if k.lower() not in drop}


@dataclass(frozen=True)
class RewriteRule:
    phase: str                                   # "request" | "response"
    url_regex: str = ""
    methods: tuple[str, ...] = ()
    set_headers: dict[str, str] = field(default_factory=dict)
    remove_headers: tuple[str, ...] = ()
    body_sub: tuple[str, str] | None = None      # (regex, replacement) over the (text) body

    def _matches(self, method: str, url: str) -> bool:
        if self.methods and method.upper() not in {m.upper() for m in self.methods}:
            return False
        if self.url_regex and not re.search(self.url_regex, url):
            return False
        return True

    def _rewrite_headers(self, headers: dict[str, str]) -> dict[str, str]:
        new = _without(headers, self.remove_headers)
        new.update(self.set_headers)
        return new

    def _rewrite_body(self, body: bytes) -> bytes:
        if self.body_sub is None:
            return body
        pattern, repl = self.body_sub
        return re.sub(pattern.encode(), repl.encode(), body)

    def apply_to_request(self, request: CapturedRequest) -> CapturedRequest:
        if self.phase != "request" or not self._matches(request.method, request.url):
            return request
        return replace(
            request,
            headers=self._rewrite_headers(request.headers),
            body=self._rewrite_body(request.body),
        )

    def apply_to_response(self, request: CapturedRequest, response: CapturedResponse) -> CapturedResponse:
        if self.phase != "response" or not self._matches(request.method, request.url):
            return response
        return replace(
            response,
            headers=self._rewrite_headers(response.headers),
            body=self._rewrite_body(response.body),
        )


@dataclass
class RewriteEngine:
    rules: list[RewriteRule] = field(default_factory=list)

    def on_request(self, request: CapturedRequest) -> CapturedRequest:
        for rule in self.rules:
            request = rule.apply_to_request(request)
        return request

    def on_response(self, request: CapturedRequest, response: CapturedResponse) -> CapturedResponse:
        for rule in self.rules:
            response = rule.apply_to_response(request, response)
        return response
