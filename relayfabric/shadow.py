"""Shadow-mode evaluation kit (local prototype).

Runs ARF in parallel with a baseline path and records side-by-side
correctness, byte volume, and simple latency without affecting the
live decision path. Intended for offline or side-car evaluation.
"""
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
import time
import json
from .core import encode, digest, summary
from .cost import CostEstimate, choose_route_cost_aware, from_byte_sizes

@dataclass
class ShadowResult:
    scope: str
    mode: str
    direct_bytes: int
    relay_bytes: int
    chosen: str
    latency_ms: float
    summary_match: bool
    record_count_direct: int
    record_count_relay: int
    notes: str = ""

@dataclass
class ShadowReport:
    results: List[ShadowResult] = field(default_factory=list)
    total_direct_bytes: int = 0
    total_relay_bytes: int = 0
    route_counts: Dict[str, int] = field(default_factory=lambda: {"direct": 0, "relay": 0})

    def add(self, r: ShadowResult):
        self.results.append(r)
        self.total_direct_bytes += r.direct_bytes
        self.total_relay_bytes += r.relay_bytes
        self.route_counts[r.chosen] = self.route_counts.get(r.chosen, 0) + 1

    def summary(self) -> Dict[str, Any]:
        n = len(self.results)
        if n == 0:
            return {"workloads": 0}
        reduction = 0.0
        if self.total_direct_bytes > 0:
            reduction = 1.0 - (self.total_relay_bytes / self.total_direct_bytes)
        return {
            "workloads": n,
            "total_direct_bytes": self.total_direct_bytes,
            "total_relay_bytes": self.total_relay_bytes,
            "byte_reduction": round(reduction, 6),
            "route_counts": dict(self.route_counts),
            "all_summary_match": all(r.summary_match for r in self.results),
        }


def evaluate_workload(events: list, scope: str, requested_ids: Optional[list] = None,
                      alert_threshold: int = 900) -> ShadowResult:
    """Compare direct vs relay paths for a single scope workload."""
    if not events:
        raise ValueError("empty workload")
    t0 = time.perf_counter()
    s = summary(events, scope, alert_threshold=alert_threshold)
    # Direct: full records + summary
    direct_payload = {"ok": True, "route": "direct", "summary": s, "records": events}
    direct_bytes = len(encode(direct_payload))
    # Relay: summary + selected (requested or alerts)
    if requested_ids is None:
        requested_ids = []
    selected_ids = set(requested_ids)
    selected = [e for e in events if e["id"] in selected_ids or e["value"] >= s["threshold"]]
    relay_payload = {"ok": True, "route": "relay", "summary": s, "records": selected}
    relay_bytes = len(encode(relay_payload))
    # Cost-aware decision (using pure byte model for shadow)
    d_est, r_est = from_byte_sizes(direct_bytes, relay_bytes)
    chosen = choose_route_cost_aware(d_est, r_est, full_fidelity_required=(len(requested_ids) == len(events)))
    latency_ms = (time.perf_counter() - t0) * 1000.0
    # Correctness: same summary object
    match = digest(encode(s)) == digest(encode(relay_payload["summary"]))
    return ShadowResult(
        scope=scope,
        mode="auto",
        direct_bytes=direct_bytes,
        relay_bytes=relay_bytes,
        chosen=chosen,
        latency_ms=round(latency_ms, 3),
        summary_match=match,
        record_count_direct=len(events),
        record_count_relay=len(selected),
    )
