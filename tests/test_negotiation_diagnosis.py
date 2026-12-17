"""Verify the frozen-log diagnostic, not a new adaptive policy."""
import csv
import json
import tempfile
import unittest
from pathlib import Path

from evaluation.negotiation_diagnosis import DEFAULT, analyze, read_rows


class NegotiationDiagnosisTest(unittest.TestCase):
    def test_frozen_evidence_accounting(self):
        result, waves, witnesses = analyze(DEFAULT)
        self.assertEqual(len(waves), 120)
        self.assertEqual(len(witnesses), 360)
        self.assertEqual(result["verified_response_counts"],
                         {"calibration": 5760, "holdout": 9600, "adaptive_arf": 1920})
        self.assertEqual(result["all"]["bad"], 37)
        self.assertEqual(result["all"]["severe"], 25)
        self.assertEqual(result["all"]["bad_same_strategy"], 25)
        self.assertEqual(result["all"]["bad_witness_route_gap_gt8"], 9)
        self.assertEqual(result["reference_selection_diagnostic"]["cold_estimate_on_post_append_without_hints"], 12)
        for row in waves:
            self.assertAlmostEqual(row["actual_J"] - row["best_J"],
                row["predicted_margin_J"] + row["source_residual_J"] +
                row["host_residual_J"] + row["wire_residual_J"])
            self.assertAlmostEqual(row["actual_J"] - row["best_J"],
                row["same_strategy_execution_gap_J"] + row["witness_route_gap_J"])

    def test_inconsistent_logged_objective_rejected(self):
        original = DEFAULT/"holdout.seed2026.telemetry.waves.csv"
        with original.open(newline="") as f:
            row = next(csv.DictReader(f))
        row["objective"] = str(float(row["objective"]) + 1)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/"inconsistent.csv"
            with p.open("w", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=list(row))
                writer.writeheader()
                writer.writerow(row)
            with self.assertRaisesRegex(ValueError, "inconsistent values"):
                list(read_rows(p))

if __name__ == "__main__":
    unittest.main()
