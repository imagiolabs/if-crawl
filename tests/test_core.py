"""Dependency-free unit tests for the open core."""
import asyncio
import time
import unittest

from fastapi import HTTPException

from api.core.billing import Billing
from api.core.cache import TTLCache, cache_key
from api.core.metrics import Metrics
from api.core.normalize import normalize
from api.core.queue import JobQueue
from api.core.router import EngineRouter
from api.core.security import public_url
from api.adapters import Crawl4AIAdapter, CrawleeAdapter, HuntsmanAdapter


class SecurityTests(unittest.TestCase):
    def test_blocks_private_literals(self):
        for url in ("http://127.0.0.1/", "http://10.0.0.5/a", "http://[::1]/", "http://169.254.169.254/"):
            with self.subTest(url=url), self.assertRaises(HTTPException):
                public_url(url)

    def test_allows_public_literal_and_normalises(self):
        self.assertEqual(public_url("https://8.8.8.8/x#frag"), "https://8.8.8.8/x")

    def test_rejects_credentials_and_ports(self):
        with self.assertRaises(HTTPException):
            public_url("https://user:pass@example.com/")
        with self.assertRaises(HTTPException):
            public_url("http://8.8.8.8:8080/")
        self.assertEqual(public_url("http://8.8.8.8:8080/", allow_ports=True), "http://8.8.8.8:8080/")


class CacheTests(unittest.TestCase):
    def test_ttl_and_lru(self):
        cache = TTLCache(ttl_seconds=1, max_entries=2)
        cache.set("a", 1)
        cache.set("b", 2)
        self.assertEqual(cache.get("a"), 1)
        cache.set("c", 3)
        self.assertIsNone(cache.get("b"))
        self.assertEqual(cache.stats()["entries"], 2)
        time.sleep(1.05)
        self.assertIsNone(cache.get("a"))
        self.assertEqual(cache_key({"b": 2, "a": 1}), cache_key({"a": 1, "b": 2}))


class NormalizeTests(unittest.TestCase):
    def test_huntsman_job_shape(self):
        raw = {
            "id": "abc",
            "cached": True,
            "data": {
                "markdown": "# Hello",
                "links": ["https://a.test/1", "https://a.test/1", "not-a-url"],
                "metadata": {"title": "Hello", "sourceURL": "https://a.test/", "statusCode": 200, "engine": "lightpanda"},
            },
        }
        result = normalize("huntsman", raw, service="if-crawl", max_markdown_chars=100, max_links=10,
                           cached=True, elapsed_ms=12.3)
        self.assertTrue(result["success"])
        self.assertEqual(result["service"], "if-crawl")
        self.assertEqual(result["data"]["links"], ["https://a.test/1"])
        self.assertEqual(result["data"]["metadata"]["engine"], "lightpanda")
        self.assertEqual(result["usage"]["elapsed_ms"], 12.3)

    def test_markdown_truncation(self):
        raw = {"data": {"markdown": "x" * 50, "links": []}}
        result = normalize("crawl4ai", raw, service="if-crawl", max_markdown_chars=10, max_links=5)
        self.assertEqual(len(result["data"]["markdown"]), 10)
        self.assertTrue(result["usage"]["truncated"])


class RouterTests(unittest.TestCase):
    def test_capability_and_strategy_order(self):
        metrics = Metrics()
        adapters = {
            "huntsman": HuntsmanAdapter("http://h"),
            "crawl4ai": Crawl4AIAdapter("http://c"),
            "crawlee": CrawleeAdapter("http://k"),
        }
        router = EngineRouter(adapters, ["huntsman", "crawl4ai", "crawlee"], metrics)
        self.assertEqual(router.order("fallback")[0], "huntsman")
        self.assertEqual(router.order("auto", "structured"), ["crawl4ai"])
        self.assertEqual(set(router.order("auto", "batch")), {"huntsman"})
        metrics.record("huntsman", 100, False)
        metrics.record("huntsman", 100, False)
        self.assertNotEqual(router.order("auto")[0], "huntsman")


class BillingTests(unittest.TestCase):
    def test_noop_and_registration(self):
        billing = Billing()
        self.assertTrue(asyncio.run(billing.authorize("/v1/scrape", None)))

        class Deny:
            name = "deny"

            async def authorize(self, route, identity):
                return False

            async def record(self, route, identity, outcome):
                return None

        billing.register(Deny())
        self.assertFalse(asyncio.run(billing.authorize("/v1/scrape", None)))


class QueueTests(unittest.TestCase):
    def test_job_lifecycle(self):
        async def scenario():
            queue = JobQueue(4, 2)

            async def work(job, semaphore):
                async with semaphore:
                    job.results.append({"ok": True})
                    job.completed += 1

            job = queue.submit("batch", 1, work)
            for _ in range(50):
                if job.status == "completed":
                    break
                await asyncio.sleep(0.01)
            self.assertEqual(job.status, "completed")
            self.assertEqual(job.view()["results"], [{"ok": True}])
            await queue.shutdown()

        asyncio.run(scenario())


if __name__ == "__main__":
    unittest.main()
