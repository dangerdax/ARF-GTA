"""v0.3 unit tests: cost model, schema, shadow, metrics, force_direct."""
import unittest
import tempfile
from pathlib import Path
from relayfabric.core import Store, encode, digest, summary
from relayfabric.cost import CostEstimate, choose_route_cost_aware, from_byte_sizes
from relayfabric.schema import validate_observation_v1, list_schemas, is_supported
from relayfabric.shadow import evaluate_workload, ShadowReport
from relayfabric.metrics import Metrics

def obs(i=0, scope="cell-0", value=900):
    return {
        "id": f"{scope}:{i}",
        "scope": scope,
        "node": i,
        "seq": 0,
        "value": value,
        "detail": "ascii-data",
        "type": "observation.v1",
    }

class CostTests(unittest.TestCase):
    def test_choose_prefers_cheaper(self):
        d = CostEstimate(network_bytes=10000)
        r = CostEstimate(network_bytes=2000)
        self.assertEqual(choose_route_cost_aware(d, r), "relay")

    def test_full_fidelity_forces_direct(self):
        d = CostEstimate(network_bytes=10000)
        r = CostEstimate(network_bytes=100)
        self.assertEqual(choose_route_cost_aware(d, r, full_fidelity_required=True), "direct")

    def test_margin_prevents_small_gains(self):
        d = CostEstimate(network_bytes=1000)
        r = CostEstimate(network_bytes=970)  # only 3 % better
        self.assertEqual(choose_route_cost_aware(d, r, min_relative_improvement=0.05), "direct")

    def test_from_byte_sizes(self):
        d, r = from_byte_sizes(5000, 1200)
        self.assertEqual(d.network_bytes, 5000)
        self.assertEqual(r.network_bytes, 1200)

class SchemaTests(unittest.TestCase):
    def test_list_and_support(self):
        self.assertIn("observation.v1", list_schemas())
        self.assertTrue(is_supported("summary.v1"))
        self.assertFalse(is_supported("observation.v99"))

    def test_validate_good(self):
        validate_observation_v1(obs())

    def test_validate_rejects_bad(self):
        bad = obs()
        bad["value"] = 2_000_000
        with self.assertRaises(ValueError):
            validate_observation_v1(bad)

class ShadowTests(unittest.TestCase):
    def test_evaluate_and_report(self):
        events = [obs(i, "cell-demo", 100 + i * 50) for i in range(8)]
        events[3]["value"] = 950  # alert
        r = evaluate_workload(events, "cell-demo", requested_ids=["cell-demo:1"])
        self.assertTrue(r.summary_match)
        self.assertIn(r.chosen, ("direct", "relay"))
        report = ShadowReport()
        report.add(r)
        s = report.summary()
        self.assertEqual(s["workloads"], 1)
        self.assertTrue(s["all_summary_match"])

class MetricsTests(unittest.TestCase):
    def test_counters_and_histograms(self):
        m = Metrics()
        m.inc("requests_total", 3)
        m.observe("request_latency_ms", 12.5)
        m.observe("request_latency_ms", 7.5)
        snap = m.snapshot()
        self.assertEqual(snap["counters"]["requests_total"], 3)
        self.assertEqual(snap["histograms"]["request_latency_ms"]["count"], 2)
        self.assertAlmostEqual(snap["histograms"]["request_latency_ms"]["mean"], 10.0)

if __name__ == "__main__":
    unittest.main()
