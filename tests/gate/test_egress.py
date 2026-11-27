"""Noise governor token-bucket pacing (Phase 3)."""

from __future__ import annotations

from nexxr.egress import NoiseGovernor, Profile, resolve_profile


def test_burst_then_throttled_same_instant() -> None:
    gov = NoiseGovernor(Profile(rate_per_sec=1.0, burst=2))
    assert gov.allow("app", now=0.0) is True
    assert gov.allow("app", now=0.0) is True   # burst of 2
    assert gov.allow("app", now=0.0) is False  # depleted


def test_refill_over_time() -> None:
    gov = NoiseGovernor(Profile(rate_per_sec=1.0, burst=1))
    assert gov.allow("app", now=0.0) is True
    assert gov.allow("app", now=0.0) is False
    assert gov.allow("app", now=1.0) is True   # one token refilled after 1s


def test_per_host_isolation() -> None:
    gov = NoiseGovernor(Profile(rate_per_sec=1.0, burst=1))
    assert gov.allow("a", now=0.0) is True
    assert gov.allow("a", now=0.0) is False
    assert gov.allow("b", now=0.0) is True     # host b has its own bucket


def test_retry_after_estimates_wait() -> None:
    gov = NoiseGovernor(Profile(rate_per_sec=2.0, burst=1))
    gov.allow("app", now=0.0)
    assert gov.retry_after("app", now=0.0) == 0.5  # 1 token / 2 per sec


def test_backoff_extends_cooldown() -> None:
    gov = NoiseGovernor(Profile(rate_per_sec=100.0, burst=100))
    gov.backoff("app", seconds=5.0, now=0.0)
    assert gov.allow("app", now=1.0) is False     # still cooling down
    assert gov.allow("app", now=6.0) is True


def test_profile_resolution_defaults() -> None:
    assert resolve_profile("quiet").burst == 1
    assert resolve_profile("nonsense").rate_per_sec == resolve_profile("balanced").rate_per_sec
