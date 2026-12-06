"""Configuration for if-crawl. All knobs are environment variables."""
from __future__ import annotations

import os
from dataclasses import dataclass


def _int(name: str, default: int, minimum: int = 0, maximum: int | None = None) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError:
        return default
    if value < minimum:
        return default
    if maximum is not None and value > maximum:
        return default
    return value


def _float(name: str, default: float, minimum: float = 0.0) -> float:
    try:
        value = float(os.getenv(name, str(default)))
    except ValueError:
        return default
    return value if value >= minimum else default


def _bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Config:
    service_name: str = "if-crawl"
    version: str = "0.2.0"

    huntsman_url: str = "http://127.0.0.1:8080"
    crawl4ai_url: str = "http://127.0.0.1:8082"
    crawlee_url: str = "http://127.0.0.1:8083"

    api_token: str = ""
    engine_timeout_seconds: float = 60.0
    max_markdown_chars: int = 500_000
    max_links: int = 200

    cache_ttl_seconds: int = 3600
    cache_max_entries: int = 2048

    queue_max_jobs: int = 512
    queue_concurrency: int = 4
    crawl_poll_seconds: float = 1.0
    crawl_max_wait_seconds: int = 300

    rate_limit_per_minute: int = 120
    allow_private_targets: bool = False
    allow_nonstandard_ports: bool = False
    enabled_engines: str = "huntsman,crawl4ai,crawlee"


def load_config() -> Config:
    return Config(
        huntsman_url=os.getenv("HUNTSMAN_URL", "http://127.0.0.1:8080").rstrip("/"),
        crawl4ai_url=os.getenv("CRAWL4AI_URL", "http://127.0.0.1:8082").rstrip("/"),
        crawlee_url=os.getenv("CRAWLEE_URL", "http://127.0.0.1:8083").rstrip("/"),
        api_token=os.getenv("IMAGIO_API_TOKEN", ""),
        engine_timeout_seconds=_float("IFCRAWL_ENGINE_TIMEOUT", 60.0, 1.0),
        max_markdown_chars=_int("IFCRAWL_MAX_MARKDOWN_CHARS", 500_000, 1000),
        max_links=_int("IFCRAWL_MAX_LINKS", 200, 1, 5000),
        cache_ttl_seconds=_int("IFCRAWL_CACHE_TTL", 3600, 0),
        cache_max_entries=_int("IFCRAWL_CACHE_MAX", 2048, 1),
        queue_max_jobs=_int("IFCRAWL_QUEUE_MAX", 512, 1),
        queue_concurrency=_int("IFCRAWL_QUEUE_CONCURRENCY", 4, 1, 64),
        crawl_poll_seconds=_float("IFCRAWL_CRAWL_POLL", 1.0, 0.1),
        crawl_max_wait_seconds=_int("IFCRAWL_CRAWL_MAX_WAIT", 300, 5),
        rate_limit_per_minute=_int("IFCRAWL_RATE_LIMIT", 120, 1),
        allow_private_targets=_bool("IFCRAWL_ALLOW_PRIVATE"),
        allow_nonstandard_ports=_bool("IFCRAWL_ALLOW_PORTS"),
        enabled_engines=os.getenv("IFCRAWL_ENGINES", "huntsman,crawl4ai,crawlee"),
    )
