"""Check internal consistency of archived observations; not a fresh lab rerun."""
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from fusion_release.security_state import verify_snapshot

def verify(report):
    exact = warm = checks = denials = 0
    pairs = {}
    for case in report["cases"]:
        for row in case["rows"]:
            assert row["oracle"] == "PASS"
            exact += 1
            key = (case["case"], row["profile"], row["trial"], row["strategy"])
            arm = row["arm"]
            assert arm not in pairs.setdefault(key, {})
            pairs[key][arm] = row
        for row in case["warm"]:
            assert row["exact"] is True
            warm += 1
        for row in case["admission"]:
            assert row["expected"] == row["observed"]
            checks += 1
            if row["expected"] != 200:
                assert row["body_bytes"] == 0
                denials += 1
        assert len(case["journals"]) == 2
        for entry in case["journals"]:
            assert verify_snapshot(entry["snapshot"])
            assert entry["snapshot"]["generation"] == 4
    deltas = []
    ratios = []
    cpu_deltas = []
    for arms in pairs.values():
        legacy, hardened = arms["legacy"], arms["mtls"]
        assert all(legacy[k] == hardened[k] for k in ("layout", "http_body_bytes", "requests"))
        deltas.append((hardened["wall_ns"] - legacy["wall_ns"]) / 1e6)
        ratios.append(hardened["wall_ns"] / legacy["wall_ns"])
        cpu_deltas.append((hardened["server_cpu_ns"] - legacy["server_cpu_ns"]) / 1e6)
    assert (exact, warm, len(pairs), checks, denials) == (72, 12, 36, 60, 30)
    s = report["summary"]
    assert (s["exact"], s["warm_seeds"], s["paired"], s["identical_body_and_requests"], s["admission_checks"], s["matched_denials"]) == (72, 12, 36, 36, 60, 30)
    for key, values in (("median_wall_delta_ms", deltas), ("median_wall_ratio", ratios), ("median_server_cpu_delta_ms", cpu_deltas)):
        assert abs(s[key] - statistics.median(values)) < 1e-6, key
    j = report["journal_benchmark"]
    assert j["writes"] == 200 and j["retained"] == 64 and j["head_sequence"] == 201
    return {"exact": exact, "warm": warm, "pairs": len(pairs), "admission_checks": checks,
            "matching_empty_denials": denials, "journal_snapshots": 6}

if __name__ == "__main__":
    report = json.loads(Path(sys.argv[1]).read_text())
    print(json.dumps(verify(report), sort_keys=True))
