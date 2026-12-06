"""Dependency-free smoke checks for the Imagio Crawl repository."""
import json
import os
import py_compile
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fail = []

for rel in ["api/main.py", "sidecars/crawl4ai/main.py"]:
    try:
        py_compile.compile(os.path.join(ROOT, rel), doraise=True)
        print("PASS compile", rel)
    except Exception as e:
        fail.append(f"compile {rel}: {e}")

notice = open(os.path.join(ROOT, "NOTICE"), encoding="utf-8").read()
for token in ["UncleCode", "Crawl4AI", "Apify", "Crawlee", "TulipFarm", "Huntsman", "Lightpanda", "AGPL-3.0"]:
    if token not in notice:
        fail.append(f"NOTICE missing {token}")
print("PASS NOTICE attributions" if not fail else "FAIL NOTICE")

compose = open(os.path.join(ROOT, "docker-compose.yml"), encoding="utf-8").read()
for svc in ["huntsman:", "crawl4ai-sidecar:", "crawlee-sidecar:", "if-crawl-api:"]:
    if svc not in compose:
        fail.append(f"compose missing {svc}")
print("PASS compose services")

pkg = json.load(open(os.path.join(ROOT, "sidecars/crawlee/package.json"), encoding="utf-8"))
if pkg.get("type") != "module" or "crawlee" not in pkg.get("dependencies", {}):
    fail.append("crawlee package.json invalid")
print("PASS crawlee package.json")

api = open(os.path.join(ROOT, "api/main.py"), encoding="utf-8").read()
for endpoint in ["/health", "/v1/scrape", "/v1/batch", "/v1/crawl", "/v1/extract"]:
    if f'"{endpoint}"' not in api:
        fail.append(f"api missing {endpoint}")
print("PASS API surface")

if fail:
    print("\n".join("FAIL " + x for x in fail))
    sys.exit(1)
print("ALL SMOKE CHECKS PASS")
