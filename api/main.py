"""if-crawl unified API — Imagine further = if.

Firecrawl-compatible surface with a selectable engine (Huntsman, Crawl4AI, Crawlee)
or engine=auto with ordered fallback. No proxy pool, CAPTCHA bypass or private-network access.
"""
import ipaddress
import os
import secrets
import socket
import uuid
from urllib.parse import urlparse

import httpx
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

app = FastAPI(title="if-crawl", description="Imagine further = if. Unified crawling API over Huntsman, Crawl4AI and Crawlee.", version="0.1.0")

HUNTSMAN_URL = os.getenv("HUNTSMAN_URL", "http://127.0.0.1:8080").rstrip("/")
CRAWL4AI_URL = os.getenv("CRAWL4AI_URL", "http://127.0.0.1:8082").rstrip("/")
CRAWLEE_URL = os.getenv("CRAWLEE_URL", "http://127.0.0.1:8083").rstrip("/")
API_TOKEN = os.getenv("IMAGIO_API_TOKEN", "")

ENGINES = {
    "huntsman": HUNTSMAN_URL,
    "crawl4ai": CRAWL4AI_URL,
    "crawlee": CRAWLEE_URL,
}
AUTO_ORDER = ["huntsman", "crawl4ai", "crawlee"]


class ScrapeRequest(BaseModel):
    url: str
    engine: str = Field(default="auto", pattern="^(auto|huntsman|crawl4ai|crawlee)$")
    formats: list[str] = Field(default_factory=lambda: ["markdown"])
    onlyMainContent: bool = True
    waitFor: int = 0
    timeout: int = 30000
    maxAge: int = 0


class BatchRequest(BaseModel):
    urls: list[str] = Field(max_length=1000)
    scrapeOptions: ScrapeRequest | None = None


class CrawlRequest(BaseModel):
    url: str
    limit: int = Field(default=20, ge=1, le=1000)
    maxDepth: int = Field(default=2, ge=1, le=10)
    scrapeOptions: ScrapeRequest | None = None


class ExtractRequest(BaseModel):
    url: str
    schema: dict | None = None
    instruction: str | None = None


def require_auth(authorization: str | None) -> None:
    if not API_TOKEN:
        return
    expected = f"Bearer {API_TOKEN}"
    if not authorization or not secrets.compare_digest(authorization, expected):
        raise HTTPException(status_code=401, detail="unauthorized")


def public_url(value: str) -> str:
    u = urlparse(value)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise HTTPException(status_code=400, detail="invalid URL")
    host = u.hostname
    try:
        addr = ipaddress.ip_address(host)
        if addr.is_private or addr.is_loopback or addr.is_link_local or addr.is_reserved:
            raise HTTPException(status_code=400, detail="private targets are blocked")
    except ValueError:
        try:
            resolved = socket.gethostbyname(host)
            ip = ipaddress.ip_address(resolved)
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                raise HTTPException(status_code=400, detail="private targets are blocked")
        except socket.gaierror:
            raise HTTPException(status_code=400, detail="DNS resolution failed")
    return value


async def call_engine(engine: str, path: str, payload: dict, method: str = "POST") -> dict:
    url = ENGINES[engine] + path
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            if method == "GET":
                r = await client.get(url)
            else:
                r = await client.post(url, json=payload)
    except httpx.HTTPError as e:
        raise HTTPException(status_code=502, detail=f"engine unavailable: {type(e).__name__}")
    if r.status_code >= 400:
        raise HTTPException(status_code=502, detail=f"engine HTTP {r.status_code}")
    return r.json()


def normalize(engine: str, payload: dict) -> dict:
    data = payload.get("data", payload)
    return {
        "success": True,
        "service": "if-crawl",
        "id": payload.get("id") or uuid.uuid4().hex,
        "cached": bool(payload.get("cached", False)),
        "data": {
            "markdown": data.get("markdown", ""),
            "links": data.get("links", []),
            "metadata": {
                **(data.get("metadata") or {}),
                "engine": (data.get("metadata") or {}).get("engine") or engine,
                "sourceURL": (data.get("metadata") or {}).get("sourceURL") or data.get("url"),
            },
        },
    }


@app.get("/health")
async def health():
    result = {"status": "ok", "service": "if-crawl", "engines": {}}
    async with httpx.AsyncClient(timeout=4.0) as client:
        for name, base in ENGINES.items():
            try:
                r = await client.get(base + "/health")
                result["engines"][name] = r.status_code == 200
            except httpx.HTTPError:
                result["engines"][name] = False
    return result


@app.post("/v1/scrape")
async def scrape(body: ScrapeRequest, authorization: str | None = Header(default=None)):
    require_auth(authorization)
    url = public_url(body.url)
    payload = {
        "url": url,
        "formats": body.formats,
        "onlyMainContent": body.onlyMainContent,
        "waitFor": body.waitFor,
        "timeout": body.timeout,
        "maxAge": body.maxAge,
    }
    order = AUTO_ORDER if body.engine == "auto" else [body.engine]
    last = None
    for engine in order:
        try:
            path = "/v1/scrape" if engine == "huntsman" else "/scrape"
            result = await call_engine(engine, path, payload)
            return normalize(engine, result)
        except HTTPException as e:
            last = e
    raise last or HTTPException(status_code=502, detail="all engines failed")


@app.post("/v1/batch")
async def batch(body: BatchRequest, authorization: str | None = Header(default=None)):
    require_auth(authorization)
    for u in body.urls:
        public_url(u)
    urls = [public_url(u) for u in body.urls]
    return await call_engine("huntsman", "/v1/batch", {"urls": urls, "scrapeOptions": body.scrapeOptions.model_dump() if body.scrapeOptions else {}})


@app.post("/v1/crawl")
async def crawl(body: CrawlRequest, authorization: str | None = Header(default=None)):
    require_auth(authorization)
    url = public_url(body.url)
    return await call_engine("huntsman", "/v1/crawl", {"url": url, "limit": body.limit, "maxDepth": body.maxDepth})


@app.get("/v1/crawl/{job_id}")
async def crawl_status(job_id: str, offset: int = 0, authorization: str | None = Header(default=None)):
    require_auth(authorization)
    return await call_engine("huntsman", f"/v1/crawl/{job_id}?offset={offset}", {}, method="GET")


@app.post("/v1/extract")
async def extract(body: ExtractRequest, authorization: str | None = Header(default=None)):
    require_auth(authorization)
    url = public_url(body.url)
    return normalize("crawl4ai", await call_engine("crawl4ai", "/extract", {"url": url, "schema": body.schema, "instruction": body.instruction}))
