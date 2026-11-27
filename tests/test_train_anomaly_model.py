
"""Tests for the exploratory anomaly detection experiment."""

import csv
import json
import tempfile
import unittest
from pathlib import Path
import sys

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from train_anomaly_model import (
    FEATURES,
    iqr_baseline_flags,
    load_training_data,
    run_experiment,
    train_model,
)


class AnomalyExperimentTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

        self.ml_dir = self.root / "data" / "ml"
        self.ml_dir.mkdir(parents=True)

        self.input_path = (
            self.ml_dir
            / "environmental_features_quality_assessed.csv"
        )

        self.rows = []

        for index in range(20):
            self.rows.append({
                "entry_id": str(index + 1),
                "recorded_at": (
                    f"2026-11-22T10:{index:02d}:00+00:00"
                ),
                "soil_moisture_pct": str(40 + index),
                "temperature_c": str(20 + index * 0.1),
                "humidity_pct": str(60 + index * 0.2),
                "light_raw": str(1000 + index * 10),
                "soil_moisture_pct_usable": "True",
                "temperature_c_usable": "True",
                "humidity_pct_usable": "True",
                "light_raw_usable": "True",
            })

        self.write_rows()

    def tearDown(self):
        self.temp_dir.cleanup()

    def write_rows(self):
        fieldnames = list(self.rows[0].keys())

        with self.input_path.open(
            "w",
            newline="",
            encoding="utf-8",
        ) as file:
            writer = csv.DictWriter(file, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(self.rows)

    def test_loads_complete_observations(self):
        observations, matrix, excluded, total = (
            load_training_data(self.input_path)
        )

        self.assertEqual(len(observations), 20)
        self.assertEqual(matrix.shape, (20, 4))
        self.assertEqual(excluded, 0)
        self.assertEqual(total, 20)

    def test_excludes_unusable_observation(self):
        self.rows[0]["temperature_c_usable"] = "False"
        self.write_rows()

        observations, matrix, excluded, total = (
            load_training_data(self.input_path)
        )

        self.assertEqual(len(observations), 19)
        self.assertEqual(matrix.shape, (19, 4))
        self.assertEqual(excluded, 1)
        self.assertEqual(total, 20)

    def test_excludes_non_numeric_observation(self):
        self.rows[0]["humidity_pct"] = "invalid"
        self.write_rows()

        observations, _, excluded, _ = load_training_data(
            self.input_path
        )

        self.assertEqual(len(observations), 19)
        self.assertEqual(excluded, 1)

    def test_rejects_missing_columns(self):
        with self.input_path.open(
            "w",
            newline="",
            encoding="utf-8",
        ) as file:
            writer = csv.DictWriter(
                file,
                fieldnames=["entry_id", "recorded_at"],
            )
            writer.writeheader()
            writer.writerow({
                "entry_id": "1",
                "recorded_at": "2026-11-22T10:00:00+00:00",
            })

        with self.assertRaises(ValueError):
            load_training_data(self.input_path)

    def test_requires_minimum_observations(self):
        self.rows = self.rows[:9]
        self.write_rows()

        with self.assertRaises(ValueError):
            load_training_data(self.input_path)

    def test_model_is_reproducible(self):
        matrix = np.array([
            [40 + i, 20 + i * 0.1, 60 + i * 0.2, 1000 + i * 10]
            for i in range(20)
        ], dtype=float)

        _, flags_a, scores_a = train_model(matrix)
        _, flags_b, scores_b = train_model(matrix)

        np.testing.assert_array_equal(flags_a, flags_b)
        np.testing.assert_allclose(scores_a, scores_b)

    def test_rejects_invalid_contamination(self):
        matrix = np.ones((20, 4))

        with self.assertRaises(ValueError):
            train_model(matrix, contamination=0)

        with self.assertRaises(ValueError):
            train_model(matrix, contamination=0.8)

    def test_iqr_baseline_returns_valid_flags(self):
        matrix = np.array([
            [40 + i, 20 + i * 0.1, 60 + i * 0.2, 1000 + i * 10]
            for i in range(20)
        ], dtype=float)

        flags, details = iqr_baseline_flags(matrix)

        self.assertEqual(len(flags), 20)
        self.assertEqual(set(details), set(FEATURES))

    def test_run_creates_separate_artifacts(self):
        original_bytes = self.input_path.read_bytes()

        report = run_experiment(self.root)

        self.assertEqual(report["training_observations"], 20)

        self.assertTrue(
            (self.ml_dir / "isolation_forest_model.joblib").exists()
        )
        self.assertTrue(
            (self.ml_dir / "anomaly_predictions.csv").exists()
        )
        self.assertTrue(
            (self.ml_dir / "anomaly_experiment_report.json").exists()
        )

        self.assertEqual(
            self.input_path.read_bytes(),
            original_bytes,
        )

    def test_report_does_not_claim_accuracy(self):
        report = run_experiment(self.root)

        report_text = json.dumps(report).lower()

        self.assertIn("no ground-truth anomaly labels", report_text)
        self.assertIn("not accuracy", report_text)


if __name__ == "__main__":
    unittest.main()
