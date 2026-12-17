"""Local capability discovery and bounded dispatch. No dynamic code loading.
v0.3: integrated with cost model for selection ranking.
"""
from dataclasses import dataclass
from typing import Callable
from .core import Budget
from .cost import CostEstimate

@dataclass(frozen=True)
class Capability:
    name: str
    version: int
    worker: str
    scope: str
    cost_units: int
    handler: Callable
    healthy: bool = True

class Facilitator:
    """Deterministic facilitator; no model is required on the hot path.
    Allowed scopes are trusted caller-provided in this local-only prototype."""
    def __init__(self, budget: Budget):
        self.budget = budget
        self.capabilities = []

    def register(self, cap):
        if cap.cost_units <= 0 or cap.version <= 0 or not callable(cap.handler):
            raise ValueError("invalid capability")
        if any((c.name, c.version, c.worker, c.scope) == (cap.name, cap.version, cap.worker, cap.scope)
               for c in self.capabilities):
            raise ValueError("duplicate registration")
        self.capabilities.append(cap)

    def execute(self, name, version, task_scope, allowed_scopes, payload, now):
        if task_scope not in allowed_scopes:
            raise PermissionError("unauthorized task scope")
        candidates = [c for c in self.capabilities
                      if c.healthy and c.name == name and c.version == version and c.scope == task_scope]
        if not candidates:
            raise LookupError("no authorized compatible capability")
        selected = min(candidates, key=lambda c: (c.cost_units, c.worker))
        if not self.budget.admit(now, cost=selected.cost_units):
            raise RuntimeError("budget exhausted or queue saturated; defer")
        try:
            return {"worker": selected.worker, "result": selected.handler(payload)}
        finally:
            self.budget.complete()

def choose_route(direct_bytes, relay_bytes, *, full_fidelity_required=False, margin=0.05):
    """Legacy pure-byte chooser kept for compatibility. Prefer cost.choose_route_cost_aware."""
    import math
    if (not all(type(x) in (float, int) and math.isfinite(x) for x in (direct_bytes, relay_bytes, margin))
            or direct_bytes <= 0 or relay_bytes < 0 or not 0 <= margin < 1):
        raise ValueError("invalid byte estimates")
    if full_fidelity_required or relay_bytes > direct_bytes * (1 - margin):
        return "direct"
    return "relay"
