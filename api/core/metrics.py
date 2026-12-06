"""Small in-process metrics; no external dependency."""
from __future__ import annotations

import threading
import time
from collections import deque
from typing import Any


class Metrics:
    def __init__(self, window: int = 500) -> None:
        self.window = window
        self._counters: dict[str, int] = {}
        self._latency: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def count(self, name: str, amount: int = 1) -> None:
        with self._lock:
            self._counters[name] = self._counters.get(name, 0) + amount

    def record(self, engine: str, elapsed_ms: float, ok: bool) -> None:
        with self._lock:
            bucket = self._latency.setdefault(engine, deque(maxlen=self.window))
            bucket.append(elapsed_ms)
        self.count(f"engine.{engine}.requests")
        self.count(f"engine.{engine}.ok" if ok else f"engine.{engine}.failed")

    def engine_stats(self) -> dict[str, dict[str, Any]]:
        with self._lock:
            result: dict[str, dict[str, Any]] = {}
            for engine, values in self._latency.items():
                ordered = sorted(values)
                p50 = ordered[len(ordered) // 2] if ordered else 0.0
                p95 = ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))] if ordered else 0.0
                result[engine] = {
                    "requests": self._counters.get(f"engine.{engine}.requests", 0),
                    "ok": self._counters.get(f"engine.{engine}.ok", 0),
                    "failed": self._counters.get(f"engine.{engine}.failed", 0),
                    "p50_ms": round(p50, 1),
                    "p95_ms": round(p95, 1),
                }
            return result

    def snapshot(self) -> dict[str, Any]:
        return {
            "counters": dict(sorted(self._counters.items())),
            "engines": self.engine_stats(),
            "uptime_seconds": round(time.monotonic() - self._started, 1),
        }

    _started = time.monotonic()
