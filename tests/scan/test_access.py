"""Sole-owner admission (spec §05) through the real API.

Signing up only requests access; only an approved workspace can use the scan workflow; owner
decisions need a single-use challenge confirmed by a hardware-key verifier, and with no
verifier configured every decision is refused. `_AcceptOnly` is a test double standing in for
the WebAuthn verifier — it is never used outside tests, and the server has no default one.
"""

from __future__ import annotations

from nexxr.accounts.access import AccessError, AccessRegistry

from .conftest import CLEAN


class _AcceptOnly:
    """Test double for the owner's hardware-key verifier: accepts one known assertion."""

    def __init__(self, good: str) -> None:
        self.good = good

    def verify(self, *, owner_id: str, challenge: str, assertion: str) -> bool:
        return assertion == self.good


def _challenge(env, owner, org_id, decision):
    return env.client.post("/owner/decisions/challenge", json={"org_id": org_id, "decision": decision},
                           headers=owner["headers"])


def _confirm(env, owner, challenge, assertion):
    return env.client.post("/owner/decisions/confirm", json={"challenge": challenge, "assertion": assertion},
                           headers=owner["headers"])


def test_signup_is_only_a_request(env):
    org = env.org("newcomer", approve=False)
    me = env.client.get("/me", headers=org["headers"]).json()
    assert me["access"] == "requested"
    resp = env.client.post("/projects", json={"name": "svc"}, headers=org["headers"])
    assert resp.status_code == 403 and "requested" in resp.json()["detail"]


def test_access_request_is_idempotent(env):
    owner = env.owner()
    org = env.org("newcomer", approve=False)
    first = env.client.post("/access-requests", json={"note": "please"}, headers=org["headers"]).json()
    again = env.client.post("/access-requests", json={"note": "again"}, headers=org["headers"]).json()
    assert first["org_id"] == again["org_id"] and again["state"] == "requested"
    queue = env.client.get("/owner/queue", headers=owner["headers"]).json()["requests"]
    assert [r["org_id"] for r in queue].count(org["id"]) == 1


def test_owner_queue_requires_the_owner(env):
    env.owner()
    other = env.org("someone")
    assert env.client.get("/owner/queue", headers=other["headers"]).status_code == 403


def test_without_a_verifier_every_decision_is_refused(env):
    owner = env.owner()
    org = env.org("newcomer", approve=False)
    assert _challenge(env, owner, org["id"], "approve").status_code == 503
    # A made-up "assertion" (the old bypass) is refused too — there is nothing to check it against.
    assert _confirm(env, owner, "made-up-challenge", "not-a-webauthn-assertion").status_code == 503
    assert env.client.get("/me", headers=org["headers"]).json()["access"] == "requested"
    queue = env.client.get("/owner/queue", headers=owner["headers"]).json()
    assert queue["verification"] == "not configured"


def test_confirmed_approval_unlocks_the_workspace(env):
    env.access.verifier = _AcceptOnly("valid-assertion")
    owner = env.owner()
    org = env.org("newcomer", approve=False)

    wrong = _challenge(env, owner, org["id"], "approve").json()["challenge"]
    assert _confirm(env, owner, wrong, "forged").status_code == 403
    assert _confirm(env, owner, wrong, "valid-assertion").status_code == 409   # consumed by the failed try

    good = _challenge(env, owner, org["id"], "approve").json()["challenge"]
    approved = _confirm(env, owner, good, "valid-assertion")
    assert approved.status_code == 200 and approved.json()["state"] == "approved"
    assert _confirm(env, owner, good, "valid-assertion").status_code == 409    # no replay

    assert env.client.post("/projects", json={"name": "svc"}, headers=org["headers"]).status_code == 200


def test_revocation_cuts_off_reads_and_new_work(env):
    env.access.verifier = _AcceptOnly("valid-assertion")
    owner = env.owner()
    org = env.org("customer")                        # approved out of band
    pid, run = env.scan(org["headers"], {"app/ok.py": CLEAN})
    assert run["verdict"] == "PASS"

    ch = _challenge(env, owner, org["id"], "revoke").json()["challenge"]
    assert _confirm(env, owner, ch, "valid-assertion").json()["state"] == "revoked"

    assert env.client.get(f"/scan/runs/{run['run_id']}", headers=org["headers"]).status_code == 403
    assert env.client.get(f"/scan/runs/{run['run_id']}/export", headers=org["headers"]).status_code == 403
    assert env.client.post("/projects", json={"name": "again"}, headers=org["headers"]).status_code == 403


def test_a_denied_workspace_cannot_scan(env):
    env.access.verifier = _AcceptOnly("valid-assertion")
    owner = env.owner()
    org = env.org("newcomer", approve=False)
    ch = _challenge(env, owner, org["id"], "deny").json()["challenge"]
    assert _confirm(env, owner, ch, "valid-assertion").json()["state"] == "denied"
    assert env.client.post("/projects", json={"name": "svc"}, headers=org["headers"]).status_code == 403


def test_challenge_expires_and_goes_stale():
    now = [1000.0]
    reg = AccessRegistry(verifier=_AcceptOnly("ok"), challenge_ttl_s=60, clock=lambda: now[0])
    reg.bootstrap_owner("own", "owner")
    reg.ensure_requested("org", "applicant")

    expired = reg.challenge(owner_id="own", org_id="org", decision="approve")["challenge"]
    now[0] += 61
    try:
        reg.confirm(owner_id="own", challenge=expired, assertion="ok")
        raise AssertionError("expired challenge was accepted")
    except AccessError as exc:
        assert exc.status == 410

    stale = reg.challenge(owner_id="own", org_id="org", decision="approve")["challenge"]
    reg.bootstrap_approve("org", "applicant")             # the request changes underneath
    try:
        reg.confirm(owner_id="own", challenge=stale, assertion="ok")
        raise AssertionError("stale challenge was accepted")
    except AccessError as exc:
        assert exc.status == 409
