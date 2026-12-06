"""Open-core billing extension point.

The public core never embeds a payment provider. A host (self-hosted deployment,
x402 relay, or commercial wrapper) registers an adapter at startup; the default
adapter is a no-op, which keeps the open source service fully usable offline.
"""
from __future__ import annotations

import asyncio
from typing import Any, Protocol


class BillingAdapter(Protocol):
    name: str

    async def authorize(self, route: str, identity: str | None) -> bool:
        ...

    async def record(self, route: str, identity: str | None, outcome: dict[str, Any]) -> None:
        ...


class NoopBilling:
    name = "none"

    async def authorize(self, route: str, identity: str | None) -> bool:
        return True

    async def record(self, route: str, identity: str | None, outcome: dict[str, Any]) -> None:
        return None


class Billing:
    def __init__(self) -> None:
        self.adapter: BillingAdapter = NoopBilling()

    def register(self, adapter: BillingAdapter) -> None:
        self.adapter = adapter

    async def authorize(self, route: str, identity: str | None) -> bool:
        try:
            return bool(await self.adapter.authorize(route, identity))
        except Exception:
            return False

    def record(self, route: str, identity: str | None, outcome: dict[str, Any]) -> None:
        async def _safe_record() -> None:
            try:
                await self.adapter.record(route, identity, outcome)
            except Exception:
                pass

        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        loop.create_task(_safe_record())
