"""Independent specification oracle. Deliberately imports no relayfabric code.

Consumes the immutable input fixture, not a result from either measured server.
No shared aggregation, store, route, serializer or summary object with candidate.
"""
import hashlib
import json
from dataclasses import dataclass

THRESHOLD = 900
FIELDS = {"id", "scope", "node", "seq", "value", "detail", "type"}

class FidelityError(ValueError):
    """A request or result does not satisfy the explicit fidelity contract."""

def require(condition, message):
    if not condition:
        raise FidelityError(message)

def canonical(obj):
    # Independent implementation of the published canonical JSON specification.
    return json.dumps(obj, ensure_ascii=True, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("ascii")

def sha(data):
    return hashlib.sha256(data).hexdigest()

def observation(row, scope):
    require(type(row) is dict and set(row) == FIELDS, "observation fields")
    require(row["type"] == "observation.v1" and row["scope"] == scope, "scope/type")
    for key in ("id", "scope", "detail"):
        s = row[key]
        require(type(s) is str and bool(s) and all(32 <= ord(c) <= 126 for c in s),
                "invalid printable ASCII: " + key)
    require(len(row["scope"]) <= 128 and len(row["detail"]) <= 65536, "text bound")
    for key in ("seq", "node"):
        require(type(row[key]) is int and 0 <= row[key] <= 2**53 - 1, "integer bound")
    require(type(row["value"]) is int and -1000000 <= row["value"] <= 1000000,
            "value bound")

@dataclass(frozen=True)
class Expected:
    scope: str
    summary_bytes: bytes
    full_records: tuple
    required_records: tuple
    requires_full: bool

    @property
    def manifest(self):
        return json.loads(self.summary_bytes)["manifest_sha256"]

def expected(rows, scope, requested_ids, full=False):
    """Independent exact result computed from a complete authorized fixture."""
    require(type(scope) is str and isinstance(rows, (list, tuple))
            and 0 < len(rows) <= 512, "snapshot size")
    require(type(requested_ids) is list and len(requested_ids) <= 512 and
            all(type(i) is str for i in requested_ids), "requested IDs")
    require(len(requested_ids) == len(set(requested_ids)), "duplicate requested IDs")
    by_id = {}
    low, high, total, alerts = 1000001, -1000001, 0, 0
    for row in rows:
        observation(row, scope)
        key = row["id"]
        require(key not in by_id, "duplicate observation IDs")
        by_id[key] = row
        value = row["value"]
        low, high = min(low, value), max(high, value)
        total += value
        alerts += int(value >= THRESHOLD)
    require(set(requested_ids).issubset(by_id), "unavailable requested ID")
    require(abs(total) <= 2**53-1, "unsafe sum")
    ordered = sorted(by_id)
    record_bytes = {key: canonical(by_id[key]) for key in ordered}
    manifest = sha(canonical([[key, sha(record_bytes[key])] for key in ordered]))
    required = set(requested_ids) | {key for key in ordered if by_id[key]["value"] >= THRESHOLD}
    summary = {"type":"summary.v1","schema":"summary.v1","scope":scope,
               "count":len(ordered),"sum":total,"min":low,"max":high,
               "alerts":alerts,"threshold":THRESHOLD,"manifest_sha256":manifest}
    return Expected(scope, canonical(summary), tuple(record_bytes[k] for k in ordered),
                    tuple(record_bytes[k] for k in ordered if k in required),
                    bool(full or len(requested_ids) == len(rows)))

def verify(result, target):
    """Checks every returned field and record; no summary digest self-comparison."""
    require(type(result) is dict and set(result) == {
        "ok","version","summary","schema","route","records"
    }, "unexpected response envelope")
    require(result["ok"] is True and result["version"] == "arf/1" and
            result["schema"] == "summary.v1", "unsuccessful response or protocol")
    require(result["route"] in ("direct", "relay"), "unknown route")
    require(type(result["summary"]) is dict and
            canonical(result["summary"]) == target.summary_bytes, "summary/provenance mismatch")
    require(type(result["records"]) is list, "invalid records")
    records = tuple(canonical(r) for r in result["records"])
    wanted = target.full_records if result["route"] == "direct" else target.required_records
    require(not target.requires_full or result["route"] == "direct", "full retrieval not honored")
    require(records == wanted, "record fidelity/order/coverage mismatch")
    return True
