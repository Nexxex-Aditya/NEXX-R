"""Organizations + security keys: issue, verify, revoke, isolate (Phase 7)."""

from __future__ import annotations

from nexxr.accounts import InMemoryAccountStore
from nexxr.contracts.product import AccountStore


def test_store_satisfies_protocol() -> None:
    assert isinstance(InMemoryAccountStore(), AccountStore)


async def test_issue_and_verify_key() -> None:
    store = InMemoryAccountStore()
    org = await store.create_organization("Acme", "admin@acme.test")
    key, plaintext = await store.issue_security_key(org.id)
    assert plaintext.startswith("nxk_")
    resolved = await store.verify_security_key(plaintext)
    assert resolved is not None and resolved.id == org.id


async def test_plaintext_is_not_stored() -> None:
    store = InMemoryAccountStore()
    org = await store.create_organization("Acme", "a@b.test")
    _, plaintext = await store.issue_security_key(org.id)
    secret = plaintext.split(".", 1)[1]
    # the raw secret must not appear anywhere in the stored key records
    stored = store._keys  # internal, for the test
    assert all(secret.encode() not in rec.secret_hash for rec in stored.values())


async def test_wrong_key_rejected() -> None:
    store = InMemoryAccountStore()
    org = await store.create_organization("Acme", "a@b.test")
    await store.issue_security_key(org.id)
    assert await store.verify_security_key("nxk_deadbeef.not-the-secret") is None
    assert await store.verify_security_key("garbage") is None


async def test_revoked_key_rejected() -> None:
    store = InMemoryAccountStore()
    org = await store.create_organization("Acme", "a@b.test")
    key, plaintext = await store.issue_security_key(org.id)
    await store.revoke_security_key(key.key_id)
    assert await store.verify_security_key(plaintext) is None


async def test_suspended_org_key_rejected() -> None:
    store = InMemoryAccountStore()
    org = await store.create_organization("Acme", "a@b.test")
    _, plaintext = await store.issue_security_key(org.id)
    await store.set_status(org.id, "suspended")
    assert await store.verify_security_key(plaintext) is None


async def test_two_orgs_get_distinct_keys() -> None:
    store = InMemoryAccountStore()
    a = await store.create_organization("A", "a@a.test")
    b = await store.create_organization("B", "b@b.test")
    _, ka = await store.issue_security_key(a.id)
    _, kb = await store.issue_security_key(b.id)
    assert (await store.verify_security_key(ka)).id == a.id
    assert (await store.verify_security_key(kb)).id == b.id
    assert ka != kb
