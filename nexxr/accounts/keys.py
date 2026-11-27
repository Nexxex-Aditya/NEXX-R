"""Security-key generation and hashing.

A security key is ``nxk_<key_id>.<secret>``: ``key_id`` is a public lookup handle,
``secret`` is the sensitive part. Only a salted hash of the secret is stored, so the
store never holds a usable key. Verification is constant-time.

Uses PBKDF2-HMAC-SHA256 (stdlib, always available). argon2/scrypt is a drop-in
hardening upgrade later.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets

_ROUNDS = 200_000
_DKLEN = 32
_SALT_BYTES = 16


def new_salt() -> bytes:
    return os.urandom(_SALT_BYTES)


def hash_secret(secret: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", secret.encode(), salt, _ROUNDS, dklen=_DKLEN)


def verify_secret(secret: str, salt: bytes, expected: bytes) -> bool:
    return hmac.compare_digest(hash_secret(secret, salt), expected)


def generate_key() -> tuple[str, str, str]:
    """Return ``(key_id, secret, plaintext)``. The plaintext is shown once; only a hash
    of ``secret`` is stored."""
    key_id = secrets.token_hex(6)
    secret = secrets.token_urlsafe(24)
    return key_id, secret, f"nxk_{key_id}.{secret}"


def parse_key(presented: str) -> tuple[str, str] | None:
    """Split a presented key into ``(key_id, secret)``, or None if malformed."""
    if not presented or not presented.startswith("nxk_"):
        return None
    rest = presented[4:]
    if "." not in rest:
        return None
    key_id, secret = rest.split(".", 1)
    if not key_id or not secret:
        return None
    return key_id, secret
