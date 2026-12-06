# if-crawl architecture

## Shape

```
                         HTTP client (agent, app, CLI)
                                  |
                          if-crawl orchestrator
                          FastAPI :8080 (compose :8081)
                                  |
     +----------------------------+-----------------------------+
     |                            |                             |
 Huntsman engine             Crawl4AI engine              Crawlee engine
 Go binary :8080             Python sidecar :8082          Node sidecar :8083
 SQLite queue/cache          vendored source              Playwright Chromium
 Lightpanda JS render        CSS-schema extraction        browser crawling
     |                            |                             |
  vendor/huntsman             vendor/crawl4ai              vendor/crawlee
```

The orchestrator is the product surface. Engines are interchangeable behind a small adapter contract; no caller needs to know which one served a page.

## Request path

1. FastAPI validates the body with Pydantic models (`api/models.py`).
2. Auth + rate limit + optional billing extension point (`api/core/billing.py`).
3. `public_url()` resolves DNS and rejects private, reserved, multicast, credential-bearing and (by default) nonstandard-port targets.
4. Cache lookup keyed by the normalised engine payload.
5. Router selects an engine order from the strategy (`auto`, `fastest`, `fallback`, named).
6. Adapter calls the engine; failures are recorded and the next engine is tried.
7. `normalize()` maps every engine payload to one Firecrawl-compatible document.
8. Successful results are cached; metrics and billing hooks are updated.

## Why the orchestrator is the product

- One stable API while engines evolve independently.
- Capability routing: `structured` only goes to Crawl4AI; `batch`/`crawl` only to Huntsman.
- Honest fallback: a failed engine is recorded, not hidden.
- Open-core boundary: the billing adapter can be replaced by a host without forking the core.

## Runtime requirements

- Docker with enough CPU/RAM for a browser (Crawlee) and a Python browser (Crawl4AI).
- Browser binaries are installed at image build time, not committed.
- Engines are bound to loopback; only the orchestrator is exposed.

Serverless edge runtimes (e.g. Cloudflare Workers) cannot run Python, Docker or headless browsers. They can only host a reduced static-HTML endpoint; that is a different product and is not part of this repository.

## Safety invariants

- Private targets blocked at the orchestrator and inside Huntsman's dialer.
- `robots.txt` respected by default in Huntsman.
- No proxy pool and no anti-bot evasion code.
- Unknown request fields rejected by Huntsman; the orchestrator sends only supported keys.
- Job queue and cache are bounded; rate limiting is per identity.

## Known limits

- In-process cache and queue are per replica; no shared state across replicas.
- `fastest` uses observed latency from the current process only.
- Crawl4AI extraction accepts a Crawl4AI CSS schema (`baseSelector` + `fields`); other schema formats are reported as unsupported rather than guessed.
- Opening arbitrary public URLs can still hit slow or hostile sites; timeouts and size caps apply.
