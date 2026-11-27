"""Configuration resolution: file + environment, environment wins.

Settings are read from environment variables prefixed ``NEXXR_`` (and an optional
``.env`` file). The one rule that matters for safety: the Postgres DSN is never logged
raw — use :func:`redact_dsn` / :meth:`Settings.redacted_dsn` for any log line.
"""

from __future__ import annotations

from functools import lru_cache
from urllib.parse import quote, urlsplit, urlunsplit

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def redact_dsn(dsn: str) -> str:
    """Return ``dsn`` with any password replaced by ``***``.

    Robust to a missing password or a malformed DSN (returns ``***`` if it cannot be
    parsed at all, never the raw string)."""
    if not dsn:
        return ""
    try:
        parts = urlsplit(dsn)
    except ValueError:
        return "***"
    if not parts.password:
        return dsn
    user = parts.username or ""
    host = parts.hostname or ""
    port = f":{parts.port}" if parts.port else ""
    cred = f"{user}:***" if user else "***"
    sep = "@" if (user or host or port) else ""
    netloc = f"{cred}{sep}{host}{port}"
    return urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))


class Settings(BaseSettings):
    """Resolved NEXX-R configuration. Environment (``NEXXR_*``) overrides file."""

    model_config = SettingsConfigDict(
        env_prefix="NEXXR_", env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # --- Postgres (parts; or a full DSN that overrides them) ----------------
    pg_host: str = "127.0.0.1"
    pg_port: int = 5432
    pg_user: str = "nexxr"
    pg_password: str = ""
    pg_dbname: str = "nexxr"
    pg_sslmode: str = "disable"
    pg_dsn: str = ""  # NEXXR_PG_DSN wins over the parts above when set

    # --- paths --------------------------------------------------------------
    data_dir: str = "./data"
    key_dir: str = "./keys"

    # --- secret sealing -----------------------------------------------------
    # Base64 (standard) of a 32-byte master key for AES-256-GCM sealing. Empty =
    # load/generate from key_dir at startup (see nexxr.db.secrets).
    master_key_b64: str = Field(default="")

    def postgres_dsn(self) -> str:
        """Full connection URL. Password is percent-encoded so it may contain
        ``/ ? # @ : %`` or spaces."""
        if self.pg_dsn:
            return self.pg_dsn
        user = quote(self.pg_user, safe="")
        pw = quote(self.pg_password, safe="")
        cred = f"{user}:{pw}" if self.pg_password else user
        return (
            f"postgresql://{cred}@{self.pg_host}:{self.pg_port}"
            f"/{self.pg_dbname}?sslmode={self.pg_sslmode}"
        )

    def redacted_dsn(self) -> str:
        """The DSN safe to write to a log."""
        return redact_dsn(self.postgres_dsn())


@lru_cache(maxsize=1)
def load() -> Settings:
    """Load settings once per process."""
    return Settings()
