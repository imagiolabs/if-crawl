# if-crawl HTTP API

Base URL: `http://localhost:8081` in the default compose setup. All bodies are JSON.

## `POST /v1/scrape`

| Field | Type | Default | Notes |
|---|---|---|---|
| `url` | string | required | absolute public HTTP(S) URL |
| `engine` | enum | `auto` | `auto`, `fastest`, `fallback`, `huntsman`, `crawl4ai`, `crawlee` |
| `formats` | string[] | `["markdown"]` | only `markdown` is supported |
| `onlyMainContent` | bool | `true` | |
| `waitFor` | int (ms) | `0` | must be less than `timeout` |
| `waitSelector` | string | `""` | CSS selector / JS condition |
| `timeout` | int (ms) | `30000` | 100..120000 |
| `maxAge` | int (ms) or null | engine default | 0..604800000 |
| `cache` | bool | `true` | |
| `force` | bool | `false` | bypass cache read |

Response:

```json
{
  "success": true,
  "service": "if-crawl",
  "id": "...",
  "cached": false,
  "data": {
    "markdown": "# Example",
    "links": ["https://example.org/a"],
    "metadata": {"title": "Example", "sourceURL": "https://example.org/", "statusCode": 200, "engine": "huntsman"}
  },
  "usage": {"engine": "huntsman", "elapsed_ms": 120.5, "markdown_chars": 9, "truncated": false, "fingerprint": "..."}
}
```

Headers: `X-IFCRAWL-ENGINE`, `X-IFCRAWL-CACHE`.

## `POST /v1/batch`

`{"urls": ["..."], "scrapeOptions": { ... }}` → `202 {"id": "...", "status": "queued", "status_url": "/v1/jobs/{id}"}`. Up to 1000 URLs.

## `POST /v1/crawl`

`{"url": "...", "limit": 20, "maxDepth": 2, "scrapeOptions": {...}}` → `202` job reference. The orchestrator starts a Huntsman crawl and polls it to completion.

## `GET /v1/jobs/{id}` / `GET /v1/crawl/{id}`

Query: `offset` (default 0), `limit` (1..1000, default 100).

```json
{"id":"...","kind":"crawl","status":"completed","total":20,"completed":18,"failed":2,
 "results":[...],"next":100,"error":"","elapsed_ms":1234}
```

## `POST /v1/extract`

`{"url":"...", "schema":{"baseSelector":"article","fields":[...]}, "instruction":"..."}`. Returns the scrape document plus `data.structured`. Unsupported schema shapes return `data.extraction_note` instead of inventing a result.

## Observability

- `GET /health` — engine booleans, cache stats, job count, metrics
- `GET /metrics` — counters, engine p50/p95, router health
- `GET /v1/engines` — enabled engines, capabilities and stats
- `GET /v1/cache`, `DELETE /v1/cache` — cache stats / clear

## Errors

| Status | Meaning |
|---|---|
| 400 | invalid body, URL, credentials, blocked target |
| 401 | bearer token configured and missing/invalid |
| 402 | billing adapter denied the request |
| 429 | per-identity rate limit, or job queue full |
| 502 | all engines failed / engine returned bad data |
| 503 | required capability disabled or no engines enabled |
