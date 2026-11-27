"""Traffic store: hold captured exchanges, look them up, and replay them.

The in-memory store is the reference the proxy writes into and the evidence layer reads
from. `exists` backs the finding-proof check (a finding can only be proven against
traffic that was actually captured). Replay re-issues a stored request through an
injected sender, so it is testable without a network.
"""

from __future__ import annotations

import secrets
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone

from .model import CapturedRequest, CapturedResponse, Exchange

Sender = Callable[[CapturedRequest], Awaitable[CapturedResponse]]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class TrafficStore:
    def __init__(self) -> None:
        self._exchanges: dict[str, Exchange] = {}

    def record(
        self,
        exchange: Exchange | None = None,
        *,
        request: CapturedRequest | None = None,
        response: CapturedResponse | None = None,
    ) -> str:
        """Record an exchange (or build one from request/response). Returns its ref."""
        if exchange is None:
            if request is None:
                raise ValueError("record needs an exchange or a request")
            exchange = Exchange(id=secrets.token_hex(8), request=request, response=response, created_at=_now())
        ref = exchange.id or secrets.token_hex(8)
        if exchange.id != ref:
            exchange = Exchange(id=ref, request=exchange.request, response=exchange.response,
                                created_at=exchange.created_at or _now())
        self._exchanges[ref] = exchange
        return ref

    def get(self, ref: str) -> Exchange | None:
        return self._exchanges.get(ref)

    def exists(self, ref: str) -> bool:
        return ref in self._exchanges

    def list(self, host: str | None = None) -> list[Exchange]:
        items = list(self._exchanges.values())
        if host is not None:
            items = [e for e in items if e.host == host]
        return items

    async def replay(self, ref: str, sender: Sender) -> CapturedResponse:
        """Re-issue the stored request's method/url/headers/body via `sender`."""
        exchange = self._exchanges.get(ref)
        if exchange is None:
            raise KeyError(f"no exchange {ref}")
        return await sender(exchange.request)
