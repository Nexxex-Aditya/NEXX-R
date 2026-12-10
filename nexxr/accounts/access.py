"""Sole-owner admission: access states, owner-confirmed decisions, single-use challenges.

Spec §05. Every workspace starts as ``requested``. The owner moves it with a decision:
approve (requested, denied or revoked -> approved), deny (requested -> denied) or revoke
(approved -> revoked). A denied or revoked workspace needs a fresh approval to return.

Each decision is confirmed with the owner's hardware key: the server issues a short-lived
challenge bound to (owner, workspace, decision, access version) and accepts it once, only
if the configured verifier accepts the owner's assertion over it. With no verifier
configured no challenge is issued and nothing can be decided — the server fails closed.

The owner is bootstrapped out of band (deployment configuration, the demo seed, tests),
never through an HTTP route, never from the first sign-up or a client-supplied field.
"""

from __future__ import annotations

import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol

REQUESTED = "requested"
APPROVED = "approved"
DENIED = "denied"
REVOKED = "revoked"

_FROM = {
    "approve": frozenset({REQUESTED, DENIED, REVOKED}),
    "deny": frozenset({REQUESTED}),
    "revoke": frozenset({APPROVED}),
}
_TO = {"approve": APPROVED, "deny": DENIED, "revoke": REVOKED}


class OwnerKeyVerifier(Protocol):
    """Checks the owner's hardware-key (WebAuthn) assertion over a server-issued challenge."""

    def verify(self, *, owner_id: str, challenge: str, assertion: str) -> bool: ...


class AccessError(Exception):
    """A refused admission action, carrying the HTTP status the API should return."""

    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail


@dataclass
class AccessRecord:
    org_id: str
    org_name: str
    state: str
    note: str = ""
    version: int = 0
    requested_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)

    def as_dict(self) -> dict:
        return {"org_id": self.org_id, "org": self.org_name, "state": self.state,
                "note": self.note, "version": self.version,
                "requested_at": self.requested_at, "updated_at": self.updated_at}


@dataclass
class _Challenge:
    owner_id: str
    org_id: str
    decision: str
    version: int
    expires_at: float


class AccessRegistry:
    def __init__(self, *, verifier: OwnerKeyVerifier | None = None,
                 challenge_ttl_s: float = 120.0, clock: Callable[[], float] = time.time) -> None:
        self.verifier = verifier
        self.owner_id: str | None = None
        self._ttl = challenge_ttl_s
        self._clock = clock
        self._records: dict[str, AccessRecord] = {}
        self._challenges: dict[str, _Challenge] = {}
        self._audit: list[dict] = []

    # ----------------------------------------------------- out-of-band bootstrap
    def bootstrap_owner(self, org_id: str, org_name: str) -> None:
        """Name the sole owner. Deployment configuration / demo seed / tests only."""
        self.owner_id = org_id
        self._approve_out_of_band(org_id, org_name, "bootstrap-owner")

    def bootstrap_approve(self, org_id: str, org_name: str) -> None:
        """Approve a workspace without a hardware-key decision. Seed and tests only."""
        self._approve_out_of_band(org_id, org_name, "bootstrap-approve")

    def _approve_out_of_band(self, org_id: str, org_name: str, how: str) -> None:
        now = self._clock()
        rec = self._records.get(org_id)
        if rec is None:
            self._records[org_id] = AccessRecord(org_id, org_name, APPROVED,
                                                 requested_at=now, updated_at=now)
        else:
            rec.state, rec.updated_at = APPROVED, now
            rec.version += 1
        self._audit.append({"org_id": org_id, "org": org_name, "decision": how, "at": now})

    # ----------------------------------------------------------- workspace side
    def ensure_requested(self, org_id: str, org_name: str, note: str = "") -> AccessRecord:
        """One request per workspace: returns the existing record if there is one."""
        rec = self._records.get(org_id)
        if rec is None:
            now = self._clock()
            rec = AccessRecord(org_id, org_name, REQUESTED, note=note[:280],
                               requested_at=now, updated_at=now)
            self._records[org_id] = rec
        elif note and rec.state == REQUESTED:
            rec.note = note[:280]          # the pending request's purpose note can be updated
        return rec

    def state(self, org_id: str) -> str | None:
        rec = self._records.get(org_id)
        return rec.state if rec is not None else None

    def is_owner(self, org_id: str) -> bool:
        return self.owner_id is not None and org_id == self.owner_id

    # --------------------------------------------------------------- owner side
    @property
    def verification_configured(self) -> bool:
        return self.verifier is not None

    def queue(self) -> list[dict]:
        return [r.as_dict() for r in sorted(self._records.values(), key=lambda r: r.requested_at)]

    def audit(self) -> list[dict]:
        return list(self._audit)

    def _owner_verifier(self, owner_id: str) -> OwnerKeyVerifier:
        if not self.is_owner(owner_id):
            raise AccessError(403, "owner authorization required")
        if self.verifier is None:
            raise AccessError(503, "owner hardware-key verification is not configured on this server")
        return self.verifier

    def challenge(self, *, owner_id: str, org_id: str, decision: str) -> dict:
        self._owner_verifier(owner_id)
        if decision not in _TO:
            raise AccessError(400, "decision must be approve, deny or revoke")
        rec = self._records.get(org_id)
        if rec is None:
            raise AccessError(404, "no such access request")
        if rec.state not in _FROM[decision]:
            raise AccessError(409, f"cannot {decision} a workspace whose access is {rec.state}")
        nonce = secrets.token_urlsafe(32)
        self._challenges[nonce] = _Challenge(owner_id, org_id, decision, rec.version,
                                             self._clock() + self._ttl)
        return {"challenge": nonce, "org_id": org_id, "decision": decision, "expires_in_s": self._ttl}

    def confirm(self, *, owner_id: str, challenge: str, assertion: str) -> AccessRecord:
        verifier = self._owner_verifier(owner_id)
        ch = self._challenges.pop(challenge, None)      # single use: consumed before verification
        if ch is None:
            raise AccessError(409, "challenge is unknown or was already used")
        if ch.owner_id != owner_id:
            raise AccessError(403, "challenge was issued to a different owner")
        if self._clock() > ch.expires_at:
            raise AccessError(410, "challenge expired; request a new one")
        rec = self._records.get(ch.org_id)
        if rec is None:
            raise AccessError(404, "no such access request")
        if rec.version != ch.version or rec.state not in _FROM[ch.decision]:
            raise AccessError(409, "the request changed after the challenge was issued")
        if not verifier.verify(owner_id=owner_id, challenge=challenge, assertion=assertion):
            raise AccessError(403, "hardware-key assertion was rejected")
        now = self._clock()
        rec.state, rec.updated_at = _TO[ch.decision], now
        rec.version += 1
        self._audit.append({"org_id": rec.org_id, "org": rec.org_name, "decision": ch.decision, "at": now})
        return rec
