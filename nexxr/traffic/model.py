"""Captured-traffic data model.

The proxy records request/response exchanges inside the sandbox. These immutable
records are what findings bind to as evidence and what replay re-issues. Response
bodies may be compressed; `decode_body` normalises gzip/deflate (and brotli when
available) so a verbatim-quote check sees the real text.
"""

from __future__ import annotations

import gzip
import zlib
from dataclasses import dataclass, field

from ..gate.scope import target_host


def header(headers: dict[str, str], name: str) -> str:
    """Case-insensitive header lookup (last wins)."""
    name = name.lower()
    value = ""
    for key, val in headers.items():
        if key.lower() == name:
            value = val
    return value


def decode_body(body: bytes, encoding: str = "") -> bytes:
    """Decompress a body by its Content-Encoding. Fails open (returns the raw bytes)
    on anything it cannot decode, so a quote check stays conservative."""
    enc = (encoding or "").lower().strip()
    if enc in ("", "identity"):
        return body
    try:
        if enc == "gzip":
            return gzip.decompress(body)
        if enc == "deflate":
            try:
                return zlib.decompress(body)
            except zlib.error:
                return zlib.decompress(body, -zlib.MAX_WBITS)  # raw deflate
        if enc == "br":
            import brotli  # optional dependency

            return brotli.decompress(body)
    except Exception:
        return body
    return body


@dataclass(frozen=True)
class CapturedRequest:
    method: str
    url: str
    headers: dict[str, str] = field(default_factory=dict)
    body: bytes = b""

    @property
    def host(self) -> str:
        return target_host(self.url)


@dataclass(frozen=True)
class CapturedResponse:
    status: int
    headers: dict[str, str] = field(default_factory=dict)
    body: bytes = b""

    @property
    def content_encoding(self) -> str:
        return header(self.headers, "content-encoding")

    def decoded_body(self) -> bytes:
        return decode_body(self.body, self.content_encoding)

    def text(self) -> str:
        return self.decoded_body().decode("utf-8", "replace")


@dataclass(frozen=True)
class Exchange:
    id: str
    request: CapturedRequest
    response: CapturedResponse | None = None
    created_at: str = ""

    @property
    def host(self) -> str:
        return self.request.host
