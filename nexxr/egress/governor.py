"""Noise governor: pace the requests the engine sends to the sandboxed artifact.

A per-host token bucket caps the request rate, with a burst allowance and a cooldown
that a 429/503 can extend (backoff). Profiles (``quiet`` / ``balanced`` / ``aggressive``)
pick the rate/burst/concurrency. The clock is injectable, so the logic is unit-tested
without real time.
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class Profile:
    rate_per_sec: float
    burst: int
    max_inflight: int = 1


PROFILES: dict[str, Profile] = {
    "quiet": Profile(rate_per_sec=0.5, burst=1, max_inflight=1),
    "balanced": Profile(rate_per_sec=2.0, burst=4, max_inflight=3),
    "aggressive": Profile(rate_per_sec=10.0, burst=10, max_inflight=8),
}

DEFAULT_PROFILE = "balanced"


def resolve_profile(name: str | None = None) -> Profile:
    key = (name or os.environ.get("NEXXR_NOISE_PROFILE", DEFAULT_PROFILE)).strip().lower()
    return PROFILES.get(key, PROFILES[DEFAULT_PROFILE])


class _Bucket:
    def __init__(self, rate: float, burst: int, now: float) -> None:
        self._rate = rate
        self._capacity = float(burst)
        self._tokens = float(burst)
        self._updated = now
        self._cooldown_until = 0.0

    def _refill(self, now: float) -> None:
        if now > self._updated:
            self._tokens = min(self._capacity, self._tokens + (now - self._updated) * self._rate)
            self._updated = now

    def take(self, now: float) -> bool:
        if now < self._cooldown_until:
            return False
        self._refill(now)
        if self._tokens >= 1.0:
            self._tokens -= 1.0
            return True
        return False

    def retry_after(self, now: float) -> float:
        cooldown = max(0.0, self._cooldown_until - now)
        self._refill(now)
        token_wait = 0.0 if self._tokens >= 1.0 else (1.0 - self._tokens) / self._rate
        return max(cooldown, token_wait)

    def penalize(self, now: float, seconds: float) -> None:
        self._cooldown_until = max(self._cooldown_until, now + seconds)


class NoiseGovernor:
    def __init__(self, profile: str | Profile | None = None, *, clock: Callable[[], float] = time.monotonic) -> None:
        self.profile = profile if isinstance(profile, Profile) else resolve_profile(profile)
        self._clock = clock
        self._buckets: dict[str, _Bucket] = {}

    def _bucket(self, host: str, now: float) -> _Bucket:
        bucket = self._buckets.get(host)
        if bucket is None:
            bucket = _Bucket(self.profile.rate_per_sec, self.profile.burst, now)
            self._buckets[host] = bucket
        return bucket

    def allow(self, host: str, *, now: float | None = None) -> bool:
        now = self._clock() if now is None else now
        return self._bucket(host, now).take(now)

    def retry_after(self, host: str, *, now: float | None = None) -> float:
        now = self._clock() if now is None else now
        return self._bucket(host, now).retry_after(now)

    def backoff(self, host: str, seconds: float, *, now: float | None = None) -> None:
        """Extend a host's cooldown after a 429/503."""
        now = self._clock() if now is None else now
        self._bucket(host, now).penalize(now, seconds)
