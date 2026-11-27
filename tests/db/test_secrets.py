"""AES-256-GCM secret sealing (Phase 1)."""

from __future__ import annotations

import base64

import pytest

from nexxr.db.secrets import (
    KEY_BYTES,
    SealError,
    SecretSealer,
    generate_key,
    load_or_create_key,
    sealer_from,
)


def _sealer() -> SecretSealer:
    return SecretSealer(generate_key())


def test_generated_key_length() -> None:
    assert len(generate_key()) == KEY_BYTES


def test_round_trip() -> None:
    s = _sealer()
    blob = s.seal("hunter2", table="llm_profiles", column="api_key")
    assert s.open(blob, table="llm_profiles", column="api_key") == b"hunter2"


def test_nonce_is_fresh_each_seal() -> None:
    s = _sealer()
    a = s.seal("x", table="t", column="c")
    b = s.seal("x", table="t", column="c")
    assert a != b  # same plaintext, different ciphertext (random nonce)


def test_wrong_column_aad_fails() -> None:
    s = _sealer()
    blob = s.seal("secret", table="t", column="col_a")
    with pytest.raises(SealError):
        s.open(blob, table="t", column="col_b")  # moved to another column


def test_wrong_table_aad_fails() -> None:
    s = _sealer()
    blob = s.seal("secret", table="table_a", column="c")
    with pytest.raises(SealError):
        s.open(blob, table="table_b", column="c")


def test_wrong_key_fails() -> None:
    blob = _sealer().seal("secret", table="t", column="c")
    other = SecretSealer(generate_key())
    with pytest.raises(SealError):
        other.open(blob, table="t", column="c")


def test_tamper_detected() -> None:
    s = _sealer()
    blob = bytearray(s.seal("secret", table="t", column="c"))
    blob[-1] ^= 0x01  # flip a tag bit
    with pytest.raises(SealError):
        s.open(bytes(blob), table="t", column="c")


def test_short_blob_rejected() -> None:
    with pytest.raises(SealError):
        _sealer().open(b"tooshort", table="t", column="c")


def test_b64_round_trip() -> None:
    s = _sealer()
    token = s.seal_b64("abc", table="t", column="c")
    assert isinstance(token, str)
    assert s.open_b64(token, table="t", column="c") == b"abc"


def test_b64_rejects_garbage() -> None:
    with pytest.raises(SealError):
        _sealer().open_b64("not base64!!!", table="t", column="c")


def test_missing_aad_component_rejected() -> None:
    with pytest.raises(ValueError):
        _sealer().seal("x", table="", column="c")


def test_bad_key_length_rejected() -> None:
    with pytest.raises(ValueError):
        SecretSealer(b"short")


def test_load_or_create_key_persists(tmp_path) -> None:
    key_dir = str(tmp_path / "keys")
    first = load_or_create_key(key_dir)
    second = load_or_create_key(key_dir)  # reused, not regenerated
    assert first == second
    assert len(first) == KEY_BYTES


def test_sealer_from_explicit_key() -> None:
    key_b64 = base64.b64encode(generate_key()).decode()
    s = sealer_from(master_key_b64=key_b64)
    blob = s.seal("v", table="t", column="c")
    assert s.open(blob, table="t", column="c") == b"v"
