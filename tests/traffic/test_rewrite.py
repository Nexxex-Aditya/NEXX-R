"""Rewrite-rule matching + transforms (Phase 6)."""

from __future__ import annotations

from nexxr.traffic.model import CapturedRequest, CapturedResponse
from nexxr.traffic.rewrite import RewriteEngine, RewriteRule


def test_request_header_set_and_remove_when_matched() -> None:
    rule = RewriteRule(phase="request", url_regex=r"/api/",
                       set_headers={"X-Test": "1"}, remove_headers=("Cookie",))
    req = CapturedRequest("GET", "http://app/api/users", {"Cookie": "secret", "Accept": "*/*"})
    out = RewriteEngine([rule]).on_request(req)
    assert out.headers == {"Accept": "*/*", "X-Test": "1"}


def test_request_rule_does_not_apply_when_url_unmatched() -> None:
    rule = RewriteRule(phase="request", url_regex=r"/api/", set_headers={"X": "1"})
    req = CapturedRequest("GET", "http://app/home", {})
    assert RewriteEngine([rule]).on_request(req).headers == {}


def test_method_filter() -> None:
    rule = RewriteRule(phase="request", methods=("POST",), set_headers={"X": "1"})
    get = CapturedRequest("GET", "http://app/x", {})
    post = CapturedRequest("POST", "http://app/x", {})
    engine = RewriteEngine([rule])
    assert engine.on_request(get).headers == {}
    assert engine.on_request(post).headers == {"X": "1"}


def test_response_body_substitution() -> None:
    rule = RewriteRule(phase="response", url_regex=r"/", body_sub=(r"admin", "REDACTED"))
    req = CapturedRequest("GET", "http://app/", {})
    resp = CapturedResponse(200, {}, b"welcome admin user admin")
    out = RewriteEngine([rule]).on_response(req, resp)
    assert out.body == b"welcome REDACTED user REDACTED"


def test_request_phase_rule_leaves_responses_untouched() -> None:
    rule = RewriteRule(phase="request", set_headers={"X": "1"})
    req = CapturedRequest("GET", "http://app/", {})
    resp = CapturedResponse(200, {"A": "b"}, b"body")
    assert RewriteEngine([rule]).on_response(req, resp).headers == {"A": "b"}
