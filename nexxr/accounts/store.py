"""Account store: organizations and their security keys.

Implements `nexxr.contracts.product.AccountStore`. Keys are stored only as salted
hashes; `verify_security_key` resolves a presented key to its organization in constant
time, rejecting unknown, revoked, or wrong keys and suspended orgs.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass, replace
from datetime import datetime, timezone

from ..contracts.product import Organization, SecurityKey
from .keys import generate_key, hash_secret, new_salt, parse_key, verify_secret


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class _KeyRecord:
    key: SecurityKey
    salt: bytes
    secret_hash: bytes


class InMemoryAccountStore:
    def __init__(self) -> None:
        self._orgs: dict[str, Organization] = {}
        self._keys: dict[str, _KeyRecord] = {}

    async def create_organization(self, name: str, admin_email: str) -> Organization:
        org_id = f"org_{secrets.token_hex(6)}"
        org = Organization(id=org_id, name=name, status="active")
        self._orgs[org_id] = org
        return org

    async def set_status(self, org_id: str, status: str) -> None:
        org = self._orgs.get(org_id)
        if org is not None:
            self._orgs[org_id] = replace(org, status=status)

    async def issue_security_key(self, org_id: str) -> tuple[SecurityKey, str]:
        if org_id not in self._orgs:
            raise KeyError(f"no organization {org_id}")
        key_id, secret, plaintext = generate_key()
        salt = new_salt()
        key = SecurityKey(key_id=key_id, org_id=org_id, created_at=_now(), revoked=False)
        self._keys[key_id] = _KeyRecord(key=key, salt=salt, secret_hash=hash_secret(secret, salt))
        return key, plaintext

    async def verify_security_key(self, presented: str) -> Organization | None:
        parsed = parse_key(presented)
        if parsed is None:
            return None
        key_id, secret = parsed
        record = self._keys.get(key_id)
        if record is None or record.key.revoked:
            return None
        if not verify_secret(secret, record.salt, record.secret_hash):
            return None
        org = self._orgs.get(record.key.org_id)
        if org is None or org.status != "active":
            return None
        return org

    async def revoke_security_key(self, key_id: str) -> None:
        record = self._keys.get(key_id)
        if record is not None:
            record.key = replace(record.key, revoked=True)

    async def authorize(self, org_id: str, action: str, resource: str) -> bool:
        org = self._orgs.get(org_id)
        return org is not None and org.status == "active"
