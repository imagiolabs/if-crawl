# Open-core boundary

| Layer | In this repository | Extension point |
|---|---|---|
| Crawling engines | Vendored Apache-2.0 sources | Add an adapter implementing `EngineAdapter` |
| Orchestrator | FastAPI app, router, cache, queue, SSRF guard, normalizer | Register engines in `api/main.py` |
| Billing | `NoopBilling` only | Register a `BillingAdapter` at startup |
| Deployment | Docker Compose reference | Any Docker-capable host |

The open core deliberately contains no payment credentials, no hosted-only endpoint URLs and no private infrastructure references. Commercial features belong in a host application that imports `api.main.app` and registers its own adapters.

## Attribution rule

Public product copy may use the name `if-crawl` only. The legal notices in `NOTICE` and `vendor/*/LICENSE` must ship with any redistribution. Do not remove the required Crawl4AI attribution:

> This product includes software developed by UncleCode (https://x.com/unclecode) as part of the Crawl4AI project (https://github.com/unclecode/crawl4ai).

## Adding an engine

1. Subclass `EngineAdapter` with a unique `name` and `capabilities`.
2. Implement `health()` and `scrape()`.
3. Register the instance in `api/main.py` and add a Docker service if needed.
4. Add unit tests with a fake HTTP transport; never require a paid account in tests.
