# if-crawl — Imagine further = if

A self-hosted, open-core crawling API. One Firecrawl-compatible HTTP surface over three Apache-2.0 engines:

| Engine | Role |
|---|---|
| Huntsman | Primary Go engine: JS rendering, `/v1` API, SQLite queue/cache, robots.txt, SSRF guard |
| Crawl4AI | Optional Python engine: LLM-ready Markdown and CSS-schema extraction |
| Crawlee | Optional Node engine: Playwright crawling with browser fingerprinting |

`if-crawl` is the product and orchestrator name. Upstream projects are vendored under `vendor/` and remain under their own licenses. See `NOTICE`.

## What it is not

- No residential proxy pool, CAPTCHA solving or anti-bot bypass.
- No private-network access; private/loopback/link-local targets are blocked by default.
- No claim that all code is original — this is an integration and redistribution with attribution.

## Quick start

```bash
cp .env.example .env
docker compose up --build
curl -s localhost:8081/health
curl -s localhost:8081/v1/scrape \
  -H 'Content-Type: application/json' \
  -d '{"url":"https://example.com"}'
```

The public API listens on `8081`; engines are bound to loopback on `8080`, `8082`, `8083`.

## API

- `POST /v1/scrape` — `{url, engine, formats, onlyMainContent, waitFor, timeout, maxAge}`
  - `engine`: `auto` (default), `fastest`, `fallback`, or a named engine
  - Response: `{success, service, id, cached, data:{markdown, links, metadata}, usage}`
- `POST /v1/batch` — up to 1000 URLs, returns a job id
- `POST /v1/crawl` — bounded site crawl via the Huntsman queue
- `GET /v1/jobs/{id}` and `GET /v1/crawl/{id}` — job status and paginated results
- `POST /v1/extract` — structured extraction (Crawl4AI)
- `GET /v1/engines`, `GET /health`, `GET /metrics`, `GET /v1/cache`

Full contract: `docs/API.md`. Architecture: `docs/ARCHITECTURE.md`.

## Tests

```bash
python -m unittest discover -s tests -v
node --check sidecars/crawlee/main.js
```

No network or paid service is required for the test suite.

## Deployment

The orchestrator and engines are containers; a host with Docker is required. Serverless edge runtimes without Python, Docker or browser binaries cannot run this stack. See `docs/ARCHITECTURE.md`.

## License

Integration code: Apache-2.0. Upstream code keeps its own licenses and attribution notices in `NOTICE` and `vendor/*/LICENSE`.
