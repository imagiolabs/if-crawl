"""Crawl4AI sidecar. Uses vendored upstream Apache-2.0 Crawl4AI with attribution in NOTICE."""
import os
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI(title="Imagio Crawl4AI sidecar", version="0.1.0")


class ScrapeBody(BaseModel):
    url: str
    formats: list[str] = ["markdown"]
    onlyMainContent: bool = True
    waitFor: int = 0
    timeout: int = 30000


class ExtractBody(BaseModel):
    url: str
    schema: dict | None = None
    instruction: str | None = None


@app.get("/health")
async def health():
    return {"status": "ok", "engine": "crawl4ai"}


async def crawl(url: str, config_kwargs: dict):
    try:
        from crawl4ai import AsyncWebCrawler, CrawlerRunConfig
    except ImportError as e:
        raise HTTPException(status_code=503, detail=f"crawl4ai not installed: {e}")
    try:
        config = CrawlerRunConfig(**config_kwargs)
        async with AsyncWebCrawler() as crawler:
            result = await crawler.arun(url=url, config=config)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"crawl4ai failed: {type(e).__name__}: {str(e)[:160]}")
    return result


@app.post("/scrape")
async def scrape(body: ScrapeBody):
    result = await crawl(body.url, {
        "only_main_content": body.onlyMainContent,
        "wait_until": "networkidle",
        "page_timeout": body.timeout,
    })
    links = getattr(result, "links", {}) or {}
    flat = links.get("internal", []) + links.get("external", []) if isinstance(links, dict) else []
    urls = [x.get("href") if isinstance(x, dict) else str(x) for x in flat]
    return {
        "data": {
            "markdown": getattr(result, "markdown", "") or "",
            "links": [u for u in urls if u][:100],
            "metadata": {
                "title": (getattr(result, "metadata", {}) or {}).get("title"),
                "sourceURL": body.url,
                "statusCode": getattr(result, "status_code", 200),
                "engine": "crawl4ai",
            },
        }
    }


@app.post("/extract")
async def extract(body: ExtractBody):
    kwargs = {"only_main_content": True}
    if body.schema:
        kwargs["extraction_schema"] = body.schema
    result = await crawl(body.url, kwargs)
    return {
        "data": {
            "markdown": getattr(result, "markdown", "") or "",
            "structured": getattr(result, "extracted_content", None),
            "metadata": {"sourceURL": body.url, "engine": "crawl4ai", "instruction": body.instruction},
        }
    }
