"""API-level tests using an in-process ASGI client and fake engines."""
import unittest

from fastapi.testclient import TestClient

from api.main import app

RAW = {
    "id": "test-id",
    "data": {
        "markdown": "# Example",
        "links": ["https://example.org/a"],
        "metadata": {"title": "Example", "sourceURL": "https://example.org/", "statusCode": 200},
    },
}


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.client.__enter__()

    def tearDown(self):
        self.client.__exit__(None, None, None)

    def _fake(self, name):
        async def scrape(payload, client, timeout):
            if name == "huntsman":
                raise __import__("fastapi").HTTPException(status_code=502, detail="huntsman down")
            raw = dict(RAW)
            raw["data"] = dict(RAW["data"])
            raw["data"]["metadata"] = dict(RAW["data"]["metadata"], engine=name)
            return raw
        return scrape

    def test_root_and_health(self):
        self.assertEqual(self.client.get("/").json()["service"], "if-crawl")
        health = self.client.get("/health").json()
        self.assertIn("engines", health)
        self.assertIn("metrics", health)

    def test_scrape_falls_back_and_caches(self):
        app.state.adapters["huntsman"].scrape = self._fake("huntsman")
        app.state.adapters["crawl4ai"].scrape = self._fake("crawl4ai")
        app.state.adapters["crawlee"].scrape = self._fake("crawlee")
        body = {"url": "https://8.8.8.8/", "engine": "fallback"}
        first = self.client.post("/v1/scrape", json=body)
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(first.headers["x-ifcrawl-engine"], "crawl4ai")
        self.assertEqual(first.json()["data"]["markdown"], "# Example")
        second = self.client.post("/v1/scrape", json=body)
        self.assertEqual(second.headers["x-ifcrawl-cache"], "hit")

    def test_scrape_rejects_private_target(self):
        response = self.client.post("/v1/scrape", json={"url": "http://127.0.0.1/"})
        self.assertEqual(response.status_code, 400)

    def test_batch_returns_job(self):
        app.state.adapters["huntsman"].scrape = self._fake("huntsman")
        app.state.adapters["crawl4ai"].scrape = self._fake("crawl4ai")
        response = self.client.post("/v1/batch", json={"urls": ["https://8.8.8.8/"], "scrapeOptions": {"url": "https://8.8.8.8/"}})
        self.assertEqual(response.status_code, 202, response.text)
        job_id = response.json()["id"]
        status = self.client.get(f"/v1/jobs/{job_id}").json()
        self.assertIn(status["status"], ("queued", "running", "completed", "failed"))

    def test_engines_endpoint(self):
        engines = self.client.get("/v1/engines").json()["engines"]
        self.assertIn("huntsman", engines)
        self.assertEqual(engines["crawl4ai"]["capabilities"], ["js", "links", "markdown", "structured"])


if __name__ == "__main__":
    unittest.main()
