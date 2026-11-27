"""Migration discovery / pending / drift logic (database-free)."""

from __future__ import annotations

import pytest

from nexxr.db.migrate import (
    MigrationDriftError,
    check_no_drift,
    compute_pending,
    discover_migrations,
    sha256_text,
)


def _write(d, name: str, body: str) -> None:
    (d / name).write_text(body, encoding="utf-8")


def test_discovery_orders_numerically_and_ignores_others(tmp_path) -> None:
    _write(tmp_path, "0002_second.sql", "SELECT 2;")
    _write(tmp_path, "0001_first.sql", "SELECT 1;")
    _write(tmp_path, "0010_tenth.sql", "SELECT 10;")
    _write(tmp_path, "notes.txt", "ignored")
    _write(tmp_path, "draft.sql", "ignored (no number prefix)")
    names = [m.name for m in discover_migrations(tmp_path)]
    assert names == ["0001_first.sql", "0002_second.sql", "0010_tenth.sql"]


def test_discovery_records_sha(tmp_path) -> None:
    _write(tmp_path, "0001_x.sql", "SELECT 1;")
    (migration,) = discover_migrations(tmp_path)
    assert migration.sha256 == sha256_text("SELECT 1;")


def test_missing_dir_is_empty(tmp_path) -> None:
    assert discover_migrations(tmp_path / "nope") == []


def test_compute_pending(tmp_path) -> None:
    _write(tmp_path, "0001_a.sql", "SELECT 1;")
    _write(tmp_path, "0002_b.sql", "SELECT 2;")
    discovered = discover_migrations(tmp_path)
    pending = compute_pending(discovered, applied_names={"0001_a.sql"})
    assert [m.name for m in pending] == ["0002_b.sql"]


def test_no_drift_passes_when_unchanged(tmp_path) -> None:
    _write(tmp_path, "0001_a.sql", "SELECT 1;")
    discovered = discover_migrations(tmp_path)
    check_no_drift(discovered, applied={"0001_a.sql": discovered[0].sha256})  # no raise


def test_drift_detected_when_applied_migration_changes(tmp_path) -> None:
    _write(tmp_path, "0001_a.sql", "SELECT 1;")
    discovered = discover_migrations(tmp_path)
    with pytest.raises(MigrationDriftError):
        check_no_drift(discovered, applied={"0001_a.sql": sha256_text("SELECT 999;")})


def test_real_migrations_dir_discovers_cleanly() -> None:
    # The shipped migrations dir (currently empty of numbered files) must not error.
    from nexxr.db.migrate import MIGRATIONS_DIR

    assert isinstance(discover_migrations(MIGRATIONS_DIR), list)
