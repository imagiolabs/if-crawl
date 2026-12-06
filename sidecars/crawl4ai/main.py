"""Crawl4AI sidecar: LLM-ready Markdown and CSS-schema extraction.

The upstream Apache-2.0 source lives in vendor/crawl4ai and is imported from
there. Attribution is recorded in the repository NOTICE.
"""
from __future__ import annotations

import os
import sys
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

VENDOR = os.getenv("IFCRAWL_CRAWL4AI_VENDOR", "/vendor/crawl4ai")
if os.path.isdir(VENDOR) and VENDOR not in sys.path:
    sys.path.insert(0, VENDOR)

app = FastAPI(title="if-crawl / crawl4ai engine", version="0.2.0")


class ScrapeBody(BaseModel):
    url: str
    formats: list[str] = ["markdown"]
    onlyMainContent: bool = True
    waitFor: int = 0
    waitSelector: str = ""
    timeout: int = 30000
    maxAge: int | None = None


class ExtractBody(BaseModel):
    url: str
    schema: dict[str, Any] | None = None
    instruction: str = ""


def _crawl4ai():
    try:
        from crawl4ai import AsyncWebCrawler, CrawlerRunConfig
    except ImportError as exc:
        raise HTTPException(status_code=503, detail=f"Crawl4AI unavailable: {exc}")
    return AsyncWebCrawler, CrawlerRunConfig


@app.get("/health")
async def health() -> dict[str, Any]:
    available = True
    try:
        _crawl4ai()
    except HTTPException:
        available = False
    return {"status": "ok" if available else "degraded", "engine": "crawl4ai", "installed": available}


def _config_kwargs(body: ScrapeBody) -> dict[str, Any]:
    kwargs: dict[str, Any] = {
        "only_main_content": body.onlyMainContent,
        "wait_until": "domcontentloaded",
        "page_timeout": body.timeout,
    }
    if body.waitSelector:
        kwargs["wait_for"] = body.waitSelector
    return kwargs


async def _run(url: str, kwargs: dict[str, Any]) -> Any:
    AsyncWebCrawler, CrawlerRunConfig = _crawl4ai()
    try:
        config = CrawlerRunConfig(**kwargs)
        async with AsyncWebCrawler() as crawler:
            return await crawler.arun(url=url, config=config)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Crawl4AI failed: {type(exc).__name__}: {str(exc)[:160]}")


def _document(result: Any, url: str, structured: Any = None, note: str = "") -> dict[str, Any]:
    links = getattr(result, "links", {}) or {}
    flat = links.get("internal", []) + links.get("external", []) if isinstance(links, dict) else list(links)
    hrefs: list[str] = []
    for item in flat:
        href = item.get("href") if isinstance(item, dict) else item
        if isinstance(href, str) and href.startswith(("http://", "https://")) and href not in hrefs:
            hrefs.append(href)
    metadata = getattr(result, "metadata", {}) or {}
    data: dict[str, Any] = {
        "markdown": getattr(result, "markdown", "") or "",
        "links": hrefs[:200],
        "metadata": {
            "title": metadata.get("title") if isinstance(metadata, dict) else None,
            "sourceURL": url,
            "statusCode": getattr(result, "status_code", 200),
            "engine": "crawl4ai",
        },
    }
    if structured is not None or note:
        data["structured"] = structured
        data["extraction_note"] = note
    return {"data": data}


@app.post("/scrape")
async def scrape(body: ScrapeBody) -> dict[str, Any]:
    result = await _run(body.url, _config_kwargs(body))
    return _document(result, body.url)


@app.post("/extract")
async def extract(body: ExtractBody) -> dict[str, Any]:
    kwargs = _config_kwargs(ScrapeBody(url=body.url))
    structured = None
    note = ""
    schema = body.schema
    if isinstance(schema, dict) and "fields" in schema and "baseSelector" in schema:
        try:
            from crawl4ai import JsonCssExtractionStrategy
            kwargs["extraction_strategy"] = JsonCssExtractionStrategy(schema=schema)
        except ImportError as exc:
            raise HTTPException(status_code=503, detail=f"extraction strategy unavailable: {exc}")
    elif schema is not None:
        note = "unsupported schema format; provide a Crawl4AI CSS schema with baseSelector and fields"
    result = await _run(body.url, kwargs)
    extracted = getattr(result, "extracted_content", None)
    if extracted and not note:
        structured = extracted
    return _document(result, body.url, structured, note)
