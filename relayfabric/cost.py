"""Multi-factor cost model for adaptive route decisions.

J(p) = network_cost + compute_cost + storage_cost + retry_cost + amortized_platform
Units are arbitrary but consistent. Callers supply measured or estimated values.
The model never invents energy generation; it only ranks feasible paths.
"""
from dataclasses import dataclass, field
from typing import Optional, Dict, Any
import math

@dataclass
class CostEstimate:
    network_bytes: float = 0.0
    compute_ms: float = 0.0
    storage_bytes: float = 0.0
    retry_penalty: float = 0.0
    model_tokens: float = 0.0          # future AI path
    platform_amortized: float = 0.0
    # weights (can be tuned per deployment)
    w_network: float = 1.0
    w_compute: float = 0.01            # ms -> relative cost
    w_storage: float = 0.000001
    w_retry: float = 2.0
    w_model: float = 0.001
    w_platform: float = 1.0

    def total(self) -> float:
        return (
            self.w_network * self.network_bytes
            + self.w_compute * self.compute_ms
            + self.w_storage * self.storage_bytes
            + self.w_retry * self.retry_penalty
            + self.w_model * self.model_tokens
            + self.w_platform * self.platform_amortized
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "network_bytes": self.network_bytes,
            "compute_ms": self.compute_ms,
            "storage_bytes": self.storage_bytes,
            "retry_penalty": self.retry_penalty,
            "model_tokens": self.model_tokens,
            "platform_amortized": self.platform_amortized,
            "total": self.total(),
        }


def choose_route_cost_aware(
    direct: CostEstimate,
    relay: CostEstimate,
    *,
    full_fidelity_required: bool = False,
    min_relative_improvement: float = 0.05,
    max_absolute_overhead: Optional[float] = None,
) -> str:
    """Select the lower-cost feasible path.

    Rules:
    - If full fidelity is required → always direct.
    - If relay does not improve total cost by at least min_relative_improvement → direct.
    - If max_absolute_overhead is set and relay exceeds it → direct.
    - Otherwise choose the lower total.
    """
    if full_fidelity_required:
        return "direct"

    d = direct.total()
    r = relay.total()

    if not (math.isfinite(d) and math.isfinite(r)) or d <= 0:
        return "direct"

    if max_absolute_overhead is not None and r > max_absolute_overhead:
        return "direct"

    if r > d * (1.0 - min_relative_improvement):
        return "direct"

    return "relay" if r < d else "direct"


def from_byte_sizes(direct_bytes: int, relay_bytes: int, compute_ms_direct: float = 0.0,
                   compute_ms_relay: float = 0.0) -> tuple[CostEstimate, CostEstimate]:
    """Convenience constructor from the v0.2 byte measurements."""
    direct = CostEstimate(network_bytes=float(direct_bytes), compute_ms=compute_ms_direct)
    relay = CostEstimate(network_bytes=float(relay_bytes), compute_ms=compute_ms_relay)
    return direct, relay
