"""if-crawl — open-core, Firecrawl-compatible crawling API.

One public surface over three vendored Apache-2.0 engines (Huntsman, Crawl4AI,
Crawlee). No proxy pool, CAPTCHA bypass or private-network access is provided.
"""
from __future__ import annotations

import asyncio
import hmac
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from typing import Any

import httpx
from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError

from .adapters import Crawl4AIAdapter, CrawleeAdapter, EngineAdapter, HuntsmanAdapter
from .config import Config, load_config
from .core.billing import Billing
from .core.cache import TTLCache, cache_key
from .core.metrics import Metrics
from .core.normalize import normalize
from .core.queue import Job, JobQueue
from .core.router import EngineRouter
from .core.security import public_url
from .models import BatchRequest, CrawlRequest, ExtractRequest, ScrapeRequest

config = load_config()
billing = Billing()
_rate_windows: dict[str, deque[float]] = defaultdict(deque)


@asynccontextmanager
async def lifespan(app: FastAPI):
    cache = TTLCache(config.cache_ttl_seconds, config.cache_max_entries)
    metrics = Metrics()
    adapters: dict[str, EngineAdapter] = {
        "huntsman": HuntsmanAdapter(config.huntsman_url),
        "crawl4ai": Crawl4AIAdapter(config.crawl4ai_url),
        "crawlee": CrawleeAdapter(config.crawlee_url),
    }
    enabled = [name.strip() for name in config.enabled_engines.split(",") if name.strip()]
    router = EngineRouter(adapters, enabled, metrics)
    queue = JobQueue(config.queue_max_jobs, config.queue_concurrency)
    app.state.config = config
    app.state.cache = cache
    app.state.metrics = metrics
    app.state.adapters = adapters
    app.state.router = router
    app.state.queue = queue
    app.state.client = httpx.AsyncClient(follow_redirects=False, limits=httpx.Limits(max_connections=64))
    metrics._started = time.monotonic()
    try:
        yield
    finally:
        await queue.shutdown()
        await app.state.client.aclose()


app = FastAPI(
    title="if-crawl",
    description="Imagine further = if. Open-core crawling API over Huntsman, Crawl4AI and Crawlee.",
    version=config.version,
    lifespan=lifespan,
)


def _state(request: Request) -> tuple[Config, TTLCache, Metrics, EngineRouter, JobQueue, httpx.AsyncClient]:
    s = request.app.state
    return s.config, s.cache, s.metrics, s.router, s.queue, s.client


async def _identity(request: Request, authorization: str | None) -> str:
    cfg, _, _, _, _, _ = _state(request)
    if cfg.api_token:
        if not authorization or not hmac.compare_digest(authorization, f"Bearer {cfg.api_token}"):
            raise HTTPException(status_code=401, detail="unauthorized")
        identity = "token:" + authorization[-8:]
    else:
        identity = "anonymous"
    now = time.monotonic()
    window = _rate_windows[identity]
    while window and now - window[0] > 60:
        window.popleft()
    if len(window) >= cfg.rate_limit_per_minute:
        raise HTTPException(status_code=429, detail="rate limit exceeded")
    window.append(now)
    if not await billing.authorize(request.url.path, None if identity == "anonymous" else identity):
        raise HTTPException(status_code=402, detail="payment required")
    return identity


def _payload(options: ScrapeRequest, url: str) -> dict[str, Any]:
    return {
        "url": url,
        "formats": options.formats,
        "waitFor": options.waitFor,
        "waitSelector": options.waitSelector,
        "timeout": options.timeout,
        "maxAge": options.maxAge,
        "onlyMainContent": options.onlyMainContent,
    }


async def _scrape_core(
    request: Request,
    url: str,
    options: ScrapeRequest,
) -> tuple[dict[str, Any], str, bool]:
    cfg, cache, metrics, router, _, client = _state(request)
    safe = public_url(
        url,
        allow_private=cfg.allow_private_targets,
        allow_ports=cfg.allow_nonstandard_ports,
    )
    payload = _payload(options, safe)
    key = cache_key(payload)
    if options.cache and not options.force:
        hit = cache.get(key)
        if hit is not None:
            return hit, hit.get("usage", {}).get("engine", "cache"), True

    strategy = options.engine if options.engine in ("auto", "fastest", "fallback") else "auto"
    forced = None if strategy == "auto" and options.engine == "auto" else options.engine
    names = [forced] if forced in router.enabled else router.order(strategy)
    if not names:
        raise HTTPException(status_code=503, detail="no engines available")

    last: HTTPException | None = None
    for name in names:
        adapter = router.adapters[name]
        started = time.perf_counter()
        try:
            raw = await adapter.scrape(payload, client, cfg.engine_timeout_seconds)
        except HTTPException as exc:
            last = exc
            metrics.record(name, (time.perf_counter() - started) * 1000, False)
            continue
        elapsed = (time.perf_counter() - started) * 1000
        metrics.record(name, elapsed, True)
        result = normalize(
            name, raw,
            service=cfg.service_name,
            max_markdown_chars=cfg.max_markdown_chars,
            max_links=cfg.max_links,
            elapsed_ms=elapsed,
        )
        cache.set(key, result)
        return result, name, False
    raise last or HTTPException(status_code=502, detail="all engines failed")


@app.get("/")
async def root(request: Request) -> dict[str, Any]:
    cfg, _, _, router, _, _ = _state(request)
    return {
        "service": cfg.service_name,
        "version": cfg.version,
        "tagline": "Imagine further = if",
        "engines": sorted(router.enabled),
        "endpoints": [
            "POST /v1/scrape", "POST /v1/batch", "POST /v1/crawl",
            "GET /v1/crawl/{id}", "GET /v1/jobs/{id}", "POST /v1/extract",
            "GET /v1/engines", "GET /health", "GET /metrics",
        ],
        "docs": "/docs",
    }


@app.get("/health")
async def health(request: Request) -> dict[str, Any]:
    cfg, cache, metrics, router, queue, client = _state(request)
    engine_health: dict[str, bool] = {}
    for name in sorted(router.enabled):
        engine_health[name] = await router.adapters[name].health(client)
    return {
        "status": "ok" if any(engine_health.values()) else "degraded",
        "service": cfg.service_name,
        "version": cfg.version,
        "engines": engine_health,
        "cache": cache.stats(),
        "jobs": len(queue.jobs),
        "metrics": metrics.snapshot(),
    }


@app.get("/metrics")
async def metrics_endpoint(request: Request) -> dict[str, Any]:
    _, cache, metrics, router, queue, _ = _state(request)
    return {**metrics.snapshot(), "cache": cache.stats(), "jobs": len(queue.jobs), "engines": router.health()}


@app.get("/v1/engines")
async def engines(request: Request) -> dict[str, Any]:
    _, _, _, router, _, _ = _state(request)
    return {"engines": router.health()}


@app.post("/v1/scrape")
async def scrape(
    body: ScrapeRequest,
    request: Request,
    authorization: str | None = Header(default=None),
) -> Any:
    from fastapi.responses import JSONResponse

    await _identity(request, authorization)
    result, engine, cached = await _scrape_core(request, body.url, body)
    billing.record("/v1/scrape", None, {"engine": engine, "cached": cached, "success": True})
    return JSONResponse(
        result,
        headers={"X-IFCRAWL-ENGINE": engine, "X-IFCRAWL-CACHE": "hit" if cached else "miss"},
    )


@app.post("/v1/batch", status_code=202)
async def batch(
    body: BatchRequest,
    request: Request,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    cfg, _, _, router, queue, client = _state(request)
    await _identity(request, authorization)
    options = body.scrapeOptions or ScrapeRequest(url=body.urls[0])
    safe_urls = [
        public_url(u, allow_private=cfg.allow_private_targets, allow_ports=cfg.allow_nonstandard_ports)
        for u in body.urls
    ]
    if "batch" not in router.adapters["huntsman"].capabilities:
        raise HTTPException(status_code=503, detail="batch engine unavailable")

    async def work(job: Job, semaphore: asyncio.Semaphore) -> None:
        for url in safe_urls:
            async with semaphore:
                try:
                    result, _, _ = await _scrape_core(request, url, options)
                    job.results.append(result)
                    job.completed += 1
                except HTTPException as exc:
                    job.failed += 1
                    job.results.append({"success": False, "url": url, "error": str(exc.detail)})

    job = queue.submit("batch", len(safe_urls), work, {"urls": safe_urls})
    return {"id": job.id, "status": job.status, "status_url": f"/v1/jobs/{job.id}"}


@app.post("/v1/crawl", status_code=202)
async def crawl(
    body: CrawlRequest,
    request: Request,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    cfg, _, _, router, queue, client = _state(request)
    await _identity(request, authorization)
    safe = public_url(body.url, allow_private=cfg.allow_private_targets, allow_ports=cfg.allow_nonstandard_ports)
    adapter = router.adapters["huntsman"]

    async def work(job: Job, semaphore: asyncio.Semaphore) -> None:
        async with semaphore:
            scrape_options = body.scrapeOptions or ScrapeRequest(url=safe)
            started = await adapter.start_crawl({
                "url": safe,
                "limit": body.limit,
                "maxDepth": body.maxDepth,
                "scrapeOptions": _payload(scrape_options, safe),
            }, client, cfg.engine_timeout_seconds)
            crawl_id = started.get("id") or started.get("crawlId")
            if not crawl_id:
                raise RuntimeError("engine did not return a crawl id")
            seen: set[str] = set()
            offset = 0
            deadline = time.monotonic() + cfg.crawl_max_wait_seconds
            while time.monotonic() < deadline:
                status = await adapter.crawl_status(crawl_id, offset, client, cfg.engine_timeout_seconds)
                for item in status.get("jobs", []) or []:
                    if item.get("id") in seen:
                        continue
                    seen.add(item.get("id"))
                    if item.get("status") == "completed" and item.get("data"):
                        job.results.append(normalize(
                            "huntsman", item,
                            service=cfg.service_name,
                            max_markdown_chars=cfg.max_markdown_chars,
                            max_links=cfg.max_links,
                        ))
                        job.completed += 1
                    elif item.get("status") == "failed":
                        job.failed += 1
                if status.get("status") in ("completed", "failed"):
                    break
                if status.get("next") is not None:
                    offset = int(status["next"])
                elif status.get("total") and seen and len(seen) >= int(status["total"]):
                    break
                await asyncio.sleep(cfg.crawl_poll_seconds)

    job = queue.submit("crawl", body.limit, work, {"url": safe, "engine_crawl_id": ""})
    return {"id": job.id, "status": job.status, "status_url": f"/v1/crawl/{job.id}"}


@app.get("/v1/jobs/{job_id}")
async def job_status(
    job_id: str,
    request: Request,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=1000),
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    await _identity(request, authorization)
    _, _, _, _, queue, _ = _state(request)
    return queue.get(job_id).view(offset, limit)


@app.get("/v1/crawl/{job_id}")
async def crawl_status(
    job_id: str,
    request: Request,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=1000),
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    return await job_status(job_id, request, offset, limit, authorization)


@app.post("/v1/extract")
async def extract(
    body: ExtractRequest,
    request: Request,
    authorization: str | None = Header(default=None),
) -> Any:
    from fastapi.responses import JSONResponse

    cfg, _, metrics, router, _, client = _state(request)
    await _identity(request, authorization)
    if "crawl4ai" not in router.enabled:
        raise HTTPException(status_code=503, detail="structured extraction engine is disabled")
    safe = public_url(body.url, allow_private=cfg.allow_private_targets, allow_ports=cfg.allow_nonstandard_ports)
    started = time.perf_counter()
    raw = await router.adapters["crawl4ai"].extract(
        {"url": safe, "schema": body.extractionSchema, "instruction": body.instruction},
        client, cfg.engine_timeout_seconds,
    )
    elapsed = (time.perf_counter() - started) * 1000
    metrics.record("crawl4ai", elapsed, True)
    result = normalize(
        "crawl4ai", raw,
        service=cfg.service_name,
        max_markdown_chars=cfg.max_markdown_chars,
        max_links=cfg.max_links,
        elapsed_ms=elapsed,
    )
    raw_data = raw.get("data") if isinstance(raw.get("data"), dict) else raw
    result["data"]["structured"] = raw_data.get("structured")
    return JSONResponse(result, headers={"X-IFCRAWL-ENGINE": "crawl4ai"})


@app.get("/v1/cache")
async def cache_stats(request: Request, authorization: str | None = Header(default=None)) -> dict[str, Any]:
    await _identity(request, authorization)
    _, cache, _, _, _, _ = _state(request)
    return cache.stats()


@app.delete("/v1/cache")
async def cache_clear(request: Request, authorization: str | None = Header(default=None)) -> dict[str, Any]:
    await _identity(request, authorization)
    _, cache, _, _, _, _ = _state(request)
    return {"cleared": cache.clear()}


@app.exception_handler(RequestValidationError)
async def request_validation_handler(request: Request, exc: RequestValidationError) -> Any:
    from fastapi.responses import JSONResponse

    return JSONResponse(
        {"success": False, "error": "invalid request", "detail": exc.errors()[:5]},
        status_code=400,
    )


@app.exception_handler(ValidationError)
async def model_validation_handler(request: Request, exc: ValidationError) -> Any:
    from fastapi.responses import JSONResponse

    return JSONResponse(
        {"success": False, "error": "invalid request", "detail": exc.errors()[:5]},
        status_code=400,
    )
