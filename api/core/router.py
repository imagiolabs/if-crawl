"""Engine selection with health-aware ordering and capability routing."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable

from api.adapters import EngineAdapter

PRIORITY = {"huntsman": 0, "crawl4ai": 1, "crawlee": 2}


@dataclass
class EngineSpec:
    adapter: EngineAdapter
    enabled: bool = True


class EngineRouter:
    def __init__(self, adapters: dict[str, EngineAdapter], enabled: Iterable[str], metrics: Any) -> None:
        self.adapters = adapters
        self.enabled = {name for name in enabled if name in adapters}
        self.metrics = metrics

    def _score(self, name: str) -> tuple[int, float, int]:
        stats = self.metrics.engine_stats().get(name, {})
        requests = stats.get("requests", 0)
        failed = stats.get("failed", 0)
        # Cold engines get a small penalty only relative to known-good ones.
        failure_rate = failed / requests if requests else 0.0
        return (int(failure_rate >= 0.5), stats.get("p95_ms", 0.0), PRIORITY.get(name, 99))

    def order(self, strategy: str, capability: str = "markdown") -> list[str]:
        names = [name for name in self.enabled if capability in self.adapters[name].capabilities]
        if strategy == "fallback":
            return sorted(names, key=lambda name: PRIORITY.get(name, 99))
        if strategy == "fastest":
            return sorted(names, key=self._score)
        return sorted(names, key=lambda name: (self._score(name)[0], PRIORITY.get(name, 99)))

    def health(self) -> dict[str, Any]:
        return {
            name: {
                "enabled": True,
                "capabilities": sorted(self.adapters[name].capabilities),
                **self.metrics.engine_stats().get(name, {}),
            }
            for name in sorted(self.enabled)
        }
