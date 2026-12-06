# if-crawl — Imagine further = if

A self-hosted, Firecrawl-compatible crawling API assembled from three Apache-2.0 open-source projects. `if-crawl` is the orchestrator and public product name; Huntsman, Crawl4AI and Crawlee are engines behind it. An Imagio x402 billing contract enables per-call sale through the Imagio relay.

This is **an integration and redistribution**, not a claim that all code was written by Imagio Labs. See `NOTICE` and `vendor/*/LICENSE` for the required upstream attributions.

## What is combined

| Component | Upstream | Role here |
|---|---|---|
| Huntsman | `TulipFarm/huntsman` (Apache-2.0) | Primary Go scraping engine, Firecrawl-compatible `/v1/scrape`, batch/crawl queue, MCP, robots.txt, SSRF guard, Lightpanda JS rendering |
| Crawl4AI | `unclecode/crawl4ai` (Apache-2.0, attribution required) | Optional Python sidecar for LLM-ready Markdown and structured schema extraction |
| Crawlee | `apify/crawlee` (Apache-2.0) | Optional Node sidecar for Playwright-based crawling and browser fingerprinting |

Upstream source trees are vendored under `vendor/` with generated website docs, large assets and `.git` history excluded.

## Unified API

`POST /v1/scrape` accepts a Firecrawl-style body plus an `engine` selector: `auto` (default, ordered fallback Huntsman → Crawl4AI → Crawlee), `huntsman`, `crawl4ai` or `crawlee`.

```json
{
  "url": "https://example.com",
  "engine": "huntsman",
  "formats": ["markdown"],
  "onlyMainContent": true,
  "waitFor": 0,
  "timeout": 30000
}
```

Response is Firecrawl-compatible: `{ success, id, cached, data: { markdown, links, metadata } }`.

Other endpoints:
- `POST /v1/batch` — queue URLs (Huntsman engine)
- `POST /v1/crawl` / `GET /v1/crawl/{id}` — site crawl
- `POST /v1/extract` — structured extraction (Crawl4AI engine)
- `GET /health` — service and sidecar health

`GET /mcp` remains available on the Huntsman engine for agents.

## Honest boundaries

- `engine=huntsman` renders JavaScript with Lightpanda (AGPL-3.0, unmodified, separate process — see `vendor/huntsman/NOTICE`).
- `engine=crawlee` uses Playwright; browser binaries are not bundled and must be installed at deploy time.
- No residential proxy pool, CAPTCHA solving or anti-bot bypass is bundled. Do not claim them.
- Respect `robots.txt` by default; private/loopback targets are blocked.

## Run

```bash
docker compose up --build
curl -s localhost:8081/v1/scrape -H 'Content-Type: application/json' \
  -d '{"url":"https://example.com"}'
```

The orchestrator listens on `8081`; Huntsman on `8080`.

## Sell through x402

`docs/X402.md` describes the Imagio relay endpoint contract and pricing. Do not publish a price or settlement without founder approval.

## License

Imagio integration code: Apache-2.0. Upstream code keeps its own licenses and attribution notices in `NOTICE`.
