"""Crawlee adapter: browser-crawler sidecar (Apache-2.0, vendored)."""
from __future__ import annotations

from typing import Any

import httpx

from .base import EngineAdapter


class CrawleeAdapter(EngineAdapter):
    name = "crawlee"
    capabilities = frozenset({"markdown", "js", "links", "fingerprint"})

    async def health(self, client: httpx.AsyncClient) -> bool:
        try:
            response = await client.get(self.base_url + "/health", timeout=httpx.Timeout(4.0))
            return response.status_code == 200
        except httpx.HTTPError:
            return False

    async def scrape(self, payload: dict[str, Any], client: httpx.AsyncClient, timeout: float) -> dict[str, Any]:
        return await self._post("/scrape", payload, client, timeout)
