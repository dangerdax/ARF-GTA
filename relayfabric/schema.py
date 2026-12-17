"""Schema registry and version lifecycle for observation contracts.
Keeps exact reduction contracts stable while allowing controlled evolution.
"""
from typing import Dict, Any

OBSERVATION_V1_REQUIRED = {"id", "scope", "node", "seq", "value", "detail", "type"}
OBSERVATION_V1_TYPE = "observation.v1"
SUMMARY_V1_TYPE = "summary.v1"

SUPPORTED_SCHEMAS = {
    "observation.v1": {
        "required": OBSERVATION_V1_REQUIRED,
        "type_value": OBSERVATION_V1_TYPE,
        "max_detail_len": 65536,
        "value_abs_max": 1_000_000,
        "node_max": 2**53 - 1,
        "seq_max": 2**53 - 1,
    },
    "summary.v1": {
        "type_value": SUMMARY_V1_TYPE,
        "required_fields": {
            "type", "scope", "count", "sum", "min", "max",
            "alerts", "manifest_sha256", "threshold"
        },
    },
}

# Placeholder for future controlled migrations
MIGRATIONS = {}

def schema_for(type_name: str) -> Dict[str, Any]:
    if type_name not in SUPPORTED_SCHEMAS:
        raise ValueError(f"unsupported schema: {type_name}")
    return SUPPORTED_SCHEMAS[type_name]

def is_supported(type_name: str) -> bool:
    return type_name in SUPPORTED_SCHEMAS

def list_schemas() -> list:
    return sorted(SUPPORTED_SCHEMAS.keys())

def validate_observation_v1(event: dict) -> None:
    """Strict validation matching core.validate but schema-aware."""
    schema = schema_for(OBSERVATION_V1_TYPE)
    required = schema["required"]
    if not isinstance(event, dict) or set(event) != required or event.get("type") != OBSERVATION_V1_TYPE:
        raise ValueError("invalid observation contract")
    for k in ("id", "scope", "detail"):
        v = event[k]
        if not isinstance(v, str) or not v or not v.isascii() or not v.isprintable():
            raise ValueError(f"invalid text field: {k}")
    for k in ("node", "seq", "value"):
        if type(event[k]) is not int:
            raise ValueError(f"non-integer observation field: {k}")
    if not (0 <= event["node"] <= schema["node_max"]):
        raise ValueError("node out of range")
    if not (0 <= event["seq"] <= schema["seq_max"]):
        raise ValueError("seq out of range")
    if len(event["detail"]) > schema["max_detail_len"]:
        raise ValueError("detail too long")
    if abs(event["value"]) > schema["value_abs_max"]:
        raise ValueError("value exceeds prototype bounds")
