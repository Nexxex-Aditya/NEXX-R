"""The HTTP API (FastAPI): auth + the product flow. See docs/08-PLATFORM-AND-SANDBOX.md."""

from __future__ import annotations

from .app import create_app

__all__ = ["create_app"]
