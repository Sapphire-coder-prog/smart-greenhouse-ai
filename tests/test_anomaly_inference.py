
"""Tests for automatic anomaly inference on newly synced records."""

import sys
import tempfile
import unittest
from contextlib import closing
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import joblib
import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

# Load inference directly because greenhouse.analytics is an existing
# Python module, not a package.
INFERENCE_PATH = (
    PROJECT_ROOT
    / "src"
    / "greenhouse"
    / "analytics"
    / "anomaly_inference.py"
)

SPEC = spec_from_file_location(
    "greenhouse_anomaly_inference",
    INFERENCE_PATH,
)

if SPEC is None or SPEC.loader is None:
    raise ImportError(f"Cannot load inference module: {INFERENCE_PATH}")

INFERENCE_MODULE = module_from_spec(SPEC)
SPEC.loader.exec_module(INFERENCE_MODULE)

run_anomaly_inference = INFERENCE_MODULE.run_anomaly_inference

from greenhouse.db.database import Database


class FakeModel:
    def predict(self, matrix):
        return np.array([
            1 if row[0] > 50 else -1
            for row in matrix
        ])

    def score_samples(self, matrix):
        return np.array([
            -0.1 if row[0] > 50 else -0.7
            for row in matrix
        ])


class AnomalyInferenceTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.project_root = Path(self.temp_dir.name)

        self.database = Database(
            self.project_root / "data" / "greenhouse.db"
        )
        self.database.initialize()

        self.model_dir = self.project_root / "data" / "ml"
        self.model_dir.mkdir(parents=True)

        bundle = {
            "model": FakeModel(),
            "features": [
                "soil_moisture_pct",
                "temperature_c",
                "humidity_pct",
                "light_raw",
            ],
            "contamination": 0.05,
            "random_state": 42,
            "training_observations": 54,
        }

        joblib.dump(
            bundle,
            self.model_dir / "isolation_forest_model.joblib",
        )

        self.insert_record(101, soil=60)
        self.insert_record(102, soil=40)

    def tearDown(self):
        self.temp_dir.cleanup()

    def insert_record(
        self,
        entry_id,
        soil=60,
        temperature=24.5,
        humidity=65,
        light=1800,
    ):
        with closing(self.database.connect()) as connection:
            with connection:
                connection.execute(
                    """
                    INSERT INTO sensor_records (
                        entry_id, recorded_at, fetched_at,
                        soil_moisture_pct, temperature_c,
                        humidity_pct, light_raw, rain_status,
                        pump_state, is_valid, is_complete,
                        missing_fields, invalid_fields, raw_payload
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        entry_id,
                        "2026-11-28T10:00:00+00:00",
                        "2026-11-28T10:00:01+00:00",
                        soil,
                        temperature,
                        humidity,
                        light,
                        0,
                        0,
                        1,
                        1,
                        "[]",
                        "[]",
                        "{}",
                    ),
                )

    def test_predicts_new_eligible_records(self):
        result = run_anomaly_inference(
            self.project_root,
            (101, 102),
        )

        self.assertEqual(result["requested"], 2)
        self.assertEqual(result["predicted"], 2)
        self.assertEqual(result["flagged"], 1)

        predictions = self.database.get_recent_anomaly_predictions()

        self.assertEqual(len(predictions), 2)

    def test_skips_records_already_predicted(self):
        self.database.save_anomaly_predictions((
            {
                "entry_id": 101,
                "model_version": "test",
                "algorithm": "IsolationForest",
                "is_anomaly": True,
                "anomaly_score": -0.5,
            },
        ))

        result = run_anomaly_inference(
            self.project_root,
            (101,),
        )

        self.assertEqual(result["already_predicted"], 1)
        self.assertEqual(result["predicted"], 0)

    def test_skips_ineligible_records(self):
        self.insert_record(103, temperature=0)

        result = run_anomaly_inference(
            self.project_root,
            (103,),
        )

        self.assertEqual(result["predicted"], 0)
        self.assertEqual(result["skipped"], 1)

    def test_empty_entry_ids(self):
        result = run_anomaly_inference(
            self.project_root,
            (),
        )

        self.assertEqual(result["requested"], 0)
        self.assertEqual(result["predicted"], 0)

    def test_missing_model_raises_error(self):
        model_path = (
            self.model_dir / "isolation_forest_model.joblib"
        )
        model_path.unlink()

        with self.assertRaises(FileNotFoundError):
            run_anomaly_inference(
                self.project_root,
                (101,),
            )


if __name__ == "__main__":
    unittest.main()
