"""Dependency-free repository smoke checks (no network, no paid service)."""
import json
import os
import py_compile
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fail = []


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as handle:
        return handle.read()


for rel in ["api/main.py", "api/config.py", "api/models.py", "api/core/security.py",
            "api/core/cache.py", "api/core/router.py", "api/core/queue.py",
            "api/core/normalize.py", "api/core/billing.py", "api/core/metrics.py",
            "api/adapters/base.py", "api/adapters/huntsman.py",
            "api/adapters/crawl4ai.py", "api/adapters/crawlee.py",
            "sidecars/crawl4ai/main.py"]:
    try:
        py_compile.compile(os.path.join(ROOT, rel), doraise=True)
        print("PASS compile", rel)
    except Exception as exc:
        fail.append(f"compile {rel}: {exc}")

notice = read("NOTICE")
for token in ["UncleCode", "Crawl4AI", "Apify", "Crawlee", "TulipFarm", "Huntsman", "Lightpanda", "AGPL-3.0"]:
    if token not in notice:
        fail.append(f"NOTICE missing {token}")
print("PASS NOTICE attributions")

compose = read("docker-compose.yml")
for svc in ["huntsman:", "crawl4ai-sidecar:", "crawlee-sidecar:", "if-crawl-api:"]:
    if svc not in compose:
        fail.append(f"compose missing {svc}")
print("PASS compose services")

pkg = json.loads(read("sidecars/crawlee/package.json"))
if "@crawlee/playwright" not in pkg.get("dependencies", {}):
    fail.append("crawlee package.json missing engine dependency")
print("PASS crawlee package.json")

api = read("api/main.py")
for endpoint in ["/health", "/metrics", "/v1/engines", "/v1/scrape", "/v1/batch",
                 "/v1/crawl", "/v1/jobs/", "/v1/extract", "/v1/cache"]:
    if f'"{endpoint}' not in api and f"'{endpoint}" not in api:
        fail.append(f"api missing {endpoint}")
print("PASS API surface")

public_files = ["README.md", "NOTICE", "docs/ARCHITECTURE.md", "docs/API.md",
                "docs/OPEN_CORE.md", "docs/X402.md", "docker-compose.yml",
                ".env.example", "api/main.py", "api/config.py"]
for rel in public_files:
    text = read(rel)
    if re.search(r"[A-Z]:\\|relay\.imagiolabs\.com|0xcdd0|GR7LmHZK", text):
        fail.append(f"internal reference in public file: {rel}")
print("PASS public-file hygiene")

for rel in ["docs/ARCHITECTURE.md", "docs/API.md", "docs/OPEN_CORE.md", "docs/X402.md", ".env.example"]:
    if not os.path.getsize(os.path.join(ROOT, rel)):
        fail.append(f"empty file {rel}")
print("PASS docs present")

if fail:
    print("\n".join("FAIL " + item for item in fail))
    sys.exit(1)
print("ALL SMOKE CHECKS PASS")
