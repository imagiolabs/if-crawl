"""Engine adapter contract."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

import httpx

from fastapi import HTTPException


class EngineError(HTTPException):
    def __init__(self, engine: str, status: int, detail: str) -> None:
        super().__init__(status_code=502, detail=f"{engine}: {detail} (engine HTTP {status})")
        self.engine = engine


class EngineAdapter(ABC):
    name: str
    capabilities: frozenset[str]

    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")

    @abstractmethod
    async def health(self, client: httpx.AsyncClient) -> bool:
        ...

    @abstractmethod
    async def scrape(self, payload: dict[str, Any], client: httpx.AsyncClient, timeout: float) -> dict[str, Any]:
        ...

    async def _post(self, path: str, payload: dict[str, Any], client: httpx.AsyncClient, timeout: float) -> dict[str, Any]:
        try:
            response = await client.post(
                self.base_url + path,
                json=payload,
                timeout=httpx.Timeout(timeout),
            )
        except httpx.HTTPError as exc:
            raise HTTPException(status_code=502, detail=f"{self.name} unreachable: {type(exc).__name__}")
        if response.status_code >= 400:
            raise EngineError(self.name, response.status_code, response.text[:200])
        try:
            body = response.json()
        except ValueError:
            raise HTTPException(status_code=502, detail=f"{self.name} returned invalid JSON")
        if not isinstance(body, dict):
            raise HTTPException(status_code=502, detail=f"{self.name} returned a non-object response")
        return body

    async def _get(self, path: str, client: httpx.AsyncClient, timeout: float) -> dict[str, Any]:
        try:
            response = await client.get(self.base_url + path, timeout=httpx.Timeout(timeout))
        except httpx.HTTPError as exc:
            raise HTTPException(status_code=502, detail=f"{self.name} unreachable: {type(exc).__name__}")
        if response.status_code >= 400:
            raise EngineError(self.name, response.status_code, response.text[:200])
        try:
            body = response.json()
        except ValueError:
            raise HTTPException(status_code=502, detail=f"{self.name} returned invalid JSON")
        return body if isinstance(body, dict) else {}
