"""Minimal observability surface for Allen Relay Fabric.

Collects counters and simple histograms for admission, routing decisions,
integrity failures, store size, and latency. Designed to be exportable to
OpenTelemetry later without changing call sites.
"""
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Dict, Any
import time
import threading

@dataclass
class Counter:
    value: int = 0
    def inc(self, n: int = 1):
        self.value += n

@dataclass
class Histogram:
    count: int = 0
    total: float = 0.0
    min_v: float = float("inf")
    max_v: float = float("-inf")
    def observe(self, v: float):
        self.count += 1
        self.total += v
        if v < self.min_v:
            self.min_v = v
        if v > self.max_v:
            self.max_v = v
    def mean(self) -> float:
        return self.total / self.count if self.count else 0.0

class Metrics:
    """Thread-safe local metrics registry (single process prototype)."""
    def __init__(self):
        self._lock = threading.Lock()
        self.counters: Dict[str, Counter] = defaultdict(Counter)
        self.histograms: Dict[str, Histogram] = defaultdict(Histogram)
        self.start_time = time.time()

    def inc(self, name: str, n: int = 1):
        with self._lock:
            self.counters[name].inc(n)

    def observe(self, name: str, value: float):
        with self._lock:
            self.histograms[name].observe(value)

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "uptime_s": round(time.time() - self.start_time, 3),
                "counters": {k: v.value for k, v in self.counters.items()},
                "histograms": {
                    k: {
                        "count": h.count,
                        "mean": round(h.mean(), 4),
                        "min": h.min_v if h.count else None,
                        "max": h.max_v if h.count else None,
                        "total": round(h.total, 4),
                    }
                    for k, h in self.histograms.items()
                },
            }

# Global default instance for the prototype service
default_metrics = Metrics()
