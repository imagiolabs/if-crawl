"""Huntsman adapter: the primary JS-rendering engine (Apache-2.0, vendored)."""
from __future__ import annotations

from typing import Any

import httpx

from fastapi import HTTPException

from .base import EngineAdapter


class HuntsmanAdapter(EngineAdapter):
    name = "huntsman"
    capabilities = frozenset({"markdown", "js", "batch", "crawl", "links"})

    async def health(self, client: httpx.AsyncClient) -> bool:
        try:
            response = await client.get(self.base_url + "/health", timeout=httpx.Timeout(4.0))
            return response.status_code == 200
        except httpx.HTTPError:
            return False

    async def scrape(self, payload: dict[str, Any], client: httpx.AsyncClient, timeout: float) -> dict[str, Any]:
        # Huntsman rejects unknown fields; send only its documented Request keys.
        strict = {key: payload[key] for key in (
            "url", "formats", "waitFor", "waitSelector", "timeout", "maxAge", "onlyMainContent"
        ) if key in payload}
        body = await self._post("/v1/scrape", strict, client, timeout)
        if body.get("success") is False:
            raise HTTPException(status_code=502, detail=f"huntsman: {str(body.get('error'))[:200]}")
        return body

    async def start_crawl(self, payload: dict[str, Any], client: httpx.AsyncClient, timeout: float) -> dict[str, Any]:
        return await self._post("/v1/crawl", payload, client, timeout)

    async def crawl_status(self, crawl_id: str, offset: int, client: httpx.AsyncClient, timeout: float) -> dict[str, Any]:
        return await self._get(f"/v1/crawl/{crawl_id}?offset={offset}", client, timeout)
