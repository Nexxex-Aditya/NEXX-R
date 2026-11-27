"""Migration discovery + application.

The baseline schema is ``db/schema.sql`` (idempotent, applied on every startup).
Incremental changes are numbered files in ``db/migrations/`` (e.g. ``0001_add_x.sql``),
applied in order and recorded in ``schema_migrations`` with their SHA-256. A published
migration is never edited; fix forward with a new one. :func:`check_no_drift` enforces
that rule.

The pure functions (discover/pending/drift/sha) are database-free and unit-tested; only
:func:`run_migrations` needs a live async connection.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_MIGRATION_RE = re.compile(r"^(\d+)[_-].+\.sql$")

SCHEMA_PATH = Path(__file__).with_name("schema.sql")
MIGRATIONS_DIR = Path(__file__).with_name("migrations")


class MigrationDriftError(Exception):
    """A migration's content changed after it was applied."""


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Migration:
    name: str
    sql: str
    sha256: str
    order: int


def discover_migrations(migrations_dir: str | Path = MIGRATIONS_DIR) -> list[Migration]:
    """Return numbered ``*.sql`` migrations in ``(order, name)`` order. Non-matching
    files are ignored."""
    directory = Path(migrations_dir)
    found: list[Migration] = []
    if not directory.is_dir():
        return found
    for path in directory.iterdir():
        match = _MIGRATION_RE.match(path.name)
        if not match or not path.is_file():
            continue
        sql = path.read_text(encoding="utf-8")
        found.append(Migration(path.name, sql, sha256_text(sql), int(match.group(1))))
    found.sort(key=lambda m: (m.order, m.name))
    return found


def compute_pending(discovered: list[Migration], applied_names: set[str]) -> list[Migration]:
    """Migrations not yet recorded as applied, in order."""
    return [m for m in discovered if m.name not in applied_names]


def check_no_drift(discovered: list[Migration], applied: dict[str, str]) -> None:
    """Raise if any already-applied migration's SHA differs from its file now."""
    for m in discovered:
        prior = applied.get(m.name)
        if prior is not None and prior != m.sha256:
            raise MigrationDriftError(
                f"migration {m.name} changed after being applied "
                f"(recorded {prior[:12]}…, file {m.sha256[:12]}…)"
            )


async def run_migrations(
    conn: Any,
    *,
    schema_path: Path = SCHEMA_PATH,
    migrations_dir: Path = MIGRATIONS_DIR,
) -> list[str]:
    """Apply the baseline schema then any pending migrations. Returns the names newly
    applied. ``conn`` is an open async connection exposing ``execute`` and a cursor;
    this is the only database-bound function here (integration-tested against Postgres).
    """
    await conn.execute(schema_path.read_text(encoding="utf-8"))

    rows = await (await conn.execute("SELECT name, sha256 FROM schema_migrations")).fetchall()
    applied = {name: sha for name, sha in rows}

    discovered = discover_migrations(migrations_dir)
    check_no_drift(discovered, applied)

    newly: list[str] = []
    for migration in compute_pending(discovered, set(applied)):
        await conn.execute(migration.sql)
        await conn.execute(
            "INSERT INTO schema_migrations (name, sha256) VALUES (%s, %s)",
            (migration.name, migration.sha256),
        )
        newly.append(migration.name)
    return newly
