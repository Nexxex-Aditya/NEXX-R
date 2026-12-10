"""Secret sealing — AES-256-GCM with per-column AAD.

API keys, provider credentials, captured auth headers and the like are stored sealed,
never in plaintext. Each value is encrypted under the process master key with a fresh
random nonce, and the associated data (AAD) is bound to ``"<table>.<column>"``. The AAD
binding means a sealed ciphertext cannot be lifted from one column and replayed into
another: opening it with a different (table, column) fails authentication.

Storage layout of a sealed blob: ``nonce(12) || ciphertext_with_tag``.
"""

from __future__ import annotations

import base64
import os
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

NONCE_BYTES = 12
KEY_BYTES = 32
_TAG_BYTES = 16


class SealError(Exception):
    """A sealed value could not be opened (wrong key, wrong AAD, or tampering)."""


def generate_key() -> bytes:
    """A fresh 32-byte (256-bit) master key."""
    # Positional on purpose: the parameter's name differs across cryptography releases
    # (e.g. 44.x vs 49.x), so a keyword call breaks on some versions pyproject allows.
    return AESGCM.generate_key(256)


def _aad(table: str, column: str) -> bytes:
    if not table or not column:
        raise ValueError("table and column are required for AAD binding")
    return f"{table}.{column}".encode()


class SecretSealer:
    """Seals/opens values under one master key. Thread-safe (AESGCM is stateless)."""

    def __init__(self, key: bytes) -> None:
        if len(key) != KEY_BYTES:
            raise ValueError(f"master key must be {KEY_BYTES} bytes, got {len(key)}")
        self._aes = AESGCM(key)

    def seal(self, plaintext: str | bytes, *, table: str, column: str) -> bytes:
        """Return ``nonce || ciphertext`` for ``plaintext`` bound to (table, column)."""
        data = plaintext.encode() if isinstance(plaintext, str) else plaintext
        nonce = os.urandom(NONCE_BYTES)
        ciphertext = self._aes.encrypt(nonce, data, _aad(table, column))
        return nonce + ciphertext

    def open(self, blob: bytes, *, table: str, column: str) -> bytes:
        """Recover the plaintext bytes, or raise :class:`SealError`."""
        if len(blob) < NONCE_BYTES + _TAG_BYTES:
            raise SealError("sealed value too short")
        nonce, ciphertext = blob[:NONCE_BYTES], blob[NONCE_BYTES:]
        try:
            return self._aes.decrypt(nonce, ciphertext, _aad(table, column))
        except InvalidTag as exc:
            raise SealError("cannot open sealed value (wrong key/AAD or tampered)") from exc

    def seal_b64(self, plaintext: str | bytes, *, table: str, column: str) -> str:
        """Seal and base64-encode, for storage in a text column."""
        return base64.b64encode(self.seal(plaintext, table=table, column=column)).decode()

    def open_b64(self, blob_b64: str, *, table: str, column: str) -> bytes:
        try:
            raw = base64.b64decode(blob_b64, validate=True)
        except (ValueError, TypeError) as exc:
            raise SealError("sealed value is not valid base64") from exc
        return self.open(raw, table=table, column=column)


def load_or_create_key(key_dir: str) -> bytes:
    """Load ``<key_dir>/master.key`` (base64), creating it on first use.

    The key file is written with owner-only permissions where the platform supports it.
    Keys live under ``key_dir`` (not the browsable data dir)."""
    directory = Path(key_dir)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "master.key"
    if path.exists():
        key = base64.b64decode(path.read_text(encoding="utf-8").strip())
        if len(key) != KEY_BYTES:
            raise ValueError(f"{path} does not contain a {KEY_BYTES}-byte key")
        return key
    key = generate_key()
    path.write_text(base64.b64encode(key).decode(), encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass  # best-effort (e.g. on Windows filesystems without POSIX modes)
    return key


def sealer_from(*, master_key_b64: str = "", key_dir: str = "./keys") -> SecretSealer:
    """Build a sealer from an explicit base64 key, else from the key dir."""
    if master_key_b64:
        key = base64.b64decode(master_key_b64)
        return SecretSealer(key)
    return SecretSealer(load_or_create_key(key_dir))
