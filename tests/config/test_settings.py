"""Config resolution + DSN redaction (Phase 1)."""

from __future__ import annotations

import pytest

from nexxr.config.settings import Settings, redact_dsn


def _settings(**env: str) -> Settings:
    # _env_file=None disables .env so tests are hermetic.
    return Settings(_env_file=None, **env)


def test_defaults_build_a_dsn() -> None:
    s = _settings()
    assert s.postgres_dsn() == "postgresql://nexxr@127.0.0.1:5432/nexxr?sslmode=disable"


def test_password_is_percent_encoded() -> None:
    s = _settings(pg_password="p@ss/w#rd")
    dsn = s.postgres_dsn()
    assert "p%40ss%2Fw%23rd" in dsn
    assert "p@ss/w#rd" not in dsn


def test_full_dsn_overrides_parts() -> None:
    s = _settings(pg_dsn="postgresql://u:pw@db:6000/x?sslmode=require", pg_host="ignored")
    assert s.postgres_dsn() == "postgresql://u:pw@db:6000/x?sslmode=require"


def test_env_overrides_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NEXXR_PG_HOST", "db.internal")
    monkeypatch.setenv("NEXXR_PG_PORT", "6543")
    s = Settings(_env_file=None)
    assert s.pg_host == "db.internal"
    assert s.pg_port == 6543


@pytest.mark.parametrize(
    "dsn,expected",
    [
        ("postgresql://u:secret@h:5432/d", "postgresql://u:***@h:5432/d"),
        ("postgresql://u@h:5432/d", "postgresql://u@h:5432/d"),  # no password, unchanged
        ("", ""),
    ],
)
def test_redact_dsn(dsn: str, expected: str) -> None:
    assert redact_dsn(dsn) == expected


def test_redacted_dsn_hides_password() -> None:
    s = _settings(pg_password="supersecret")
    assert "supersecret" not in s.redacted_dsn()
    assert "***" in s.redacted_dsn()
