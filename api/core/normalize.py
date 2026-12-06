"""Map every engine's payload into one Firecrawl-compatible document."""
from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timezone
from typing import Any


def _links(raw: Any, limit: int) -> list[str]:
    if not isinstance(raw, list):
        return []
    result: list[str] = []
    seen: set[str] = set()
    for item in raw:
        href = item.get("href") or item.get("url") if isinstance(item, dict) else item
        if not isinstance(href, str) or not href.startswith(("http://", "https://")) or href in seen:
            continue
        seen.add(href)
        result.append(href)
        if len(result) >= limit:
            break
    return result


def normalize(
    engine: str,
    raw: dict[str, Any],
    *,
    service: str,
    max_markdown_chars: int,
    max_links: int,
    cached: bool = False,
    elapsed_ms: float = 0.0,
) -> dict[str, Any]:
    data = raw.get("data") if isinstance(raw.get("data"), dict) else raw
    markdown = data.get("markdown", "")
    if not isinstance(markdown, str):
        markdown = str(markdown)
    truncated = len(markdown) > max_markdown_chars
    if truncated:
        markdown = markdown[:max_markdown_chars]

    upstream = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
    metadata = {
        "title": upstream.get("title"),
        "sourceURL": upstream.get("sourceURL") or data.get("url") or raw.get("url"),
        "statusCode": upstream.get("statusCode", 200),
        "fetchedAt": upstream.get("fetchedAt") or datetime.now(timezone.utc).isoformat(),
        "engine": upstream.get("engine") or engine,
    }
    for key, value in upstream.items():
        if key not in metadata and isinstance(value, (str, int, float, bool)):
            metadata[key] = value

    request_id = str(raw.get("id") or uuid.uuid4().hex)
    return {
        "success": True,
        "service": service,
        "id": request_id,
        "cached": bool(raw.get("cached", cached)),
        "data": {
            "markdown": markdown,
            "links": _links(data.get("links"), max_links),
            "metadata": metadata,
        },
        "usage": {
            "engine": engine,
            "elapsed_ms": round(elapsed_ms, 1),
            "markdown_chars": len(markdown),
            "truncated": truncated,
            "fingerprint": hashlib.sha256(markdown.encode("utf-8")).hexdigest()[:16],
        },
    }
