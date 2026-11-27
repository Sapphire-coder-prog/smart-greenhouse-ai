
"""Tests for greenhouse ML data preparation."""

from __future__ import annotations

import csv
import json
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from prepare_ml_data import (  # noqa: E402
    FEATURE_COLUMNS,
    prepare_rows,
    read_database,
    run_preparation,
    write_outputs,
)


def make_record(entry_id=1):
    return {
        "entry_id": entry_id,
        "recorded_at": "2026-11-23T07:23:26+00:00",
        "fetched_at": "2026-11-23T07:24:00+00:00",
        "soil_moisture_pct": 72.0,
        "temperature_c": 24.6,
        "humidity_pct": 60.0,
        "light_raw": 1500,
        "rain_status": 0,
        "pump_state": 1,
    }


def create_test_database(path):
    with closing(sqlite3.connect(path)) as connection:
        connection.execute(
            """
            CREATE TABLE sensor_records (
                entry_id INTEGER PRIMARY KEY,
                recorded_at TEXT NOT NULL,
                fetched_at TEXT NOT NULL,
                soil_moisture_pct REAL,
                temperature_c REAL,
                humidity_pct REAL,
                light_raw REAL,
                rain_status REAL,
                pump_state REAL,
                is_valid INTEGER,
                is_complete INTEGER,
                missing_fields TEXT,
                invalid_fields TEXT,
                raw_payload TEXT
            )
            """
        )

        connection.execute(
            """
            INSERT INTO sensor_records (
                entry_id, recorded_at, fetched_at,
                soil_moisture_pct, temperature_c, humidity_pct,
                light_raw, rain_status, pump_state,
                is_valid, is_complete, missing_fields,
                invalid_fields, raw_payload
            )
            VALUES (
                1, '2026-11-23T07:23:26+00:00',
                '2026-11-23T07:24:00+00:00',
                72, 24.6, 60, 1500, 0, 1,
                1, 1, '[]', '[]', '{}'
            )
            """
        )
        connection.commit()


class PrepareRowsTests(unittest.TestCase):

    def test_complete_record_is_preserved(self):
        rows, report = prepare_rows([make_record()])
        self.assertEqual(len(rows), 1)
        self.assertEqual(report["complete_records"], 1)

    def test_both_timestamps_are_preserved(self):
        rows, _ = prepare_rows([make_record()])
        self.assertIn("recorded_at", rows[0])
        self.assertIn("fetched_at", rows[0])

    def test_missing_feature_excludes_incomplete_row(self):
        record = make_record()
        record["temperature_c"] = None

        rows, report = prepare_rows([record])

        self.assertEqual(rows, [])
        self.assertEqual(report["incomplete_records"], 1)
        self.assertEqual(
            report["missing_values_by_column"]["temperature_c"],
            1,
        )

    def test_zero_values_are_retained_and_reported(self):
        record = make_record()
        record["soil_moisture_pct"] = 0

        rows, report = prepare_rows([record])

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["soil_moisture_pct"], 0)
        self.assertEqual(
            report["zero_values_by_column"]["soil_moisture_pct"],
            1,
        )

    def test_non_numeric_value_is_treated_as_missing(self):
        record = make_record()
        record["humidity_pct"] = "sensor-error"

        rows, report = prepare_rows([record])

        self.assertEqual(rows, [])
        self.assertEqual(
            report["missing_values_by_column"]["humidity_pct"],
            1,
        )

    def test_non_finite_value_is_treated_as_missing(self):
        record = make_record()
        record["light_raw"] = float("nan")

        rows, report = prepare_rows([record])

        self.assertEqual(rows, [])
        self.assertEqual(
            report["missing_values_by_column"]["light_raw"],
            1,
        )

    def test_empty_dataset_returns_empty_report(self):
        rows, report = prepare_rows([])

        self.assertEqual(rows, [])
        self.assertEqual(report["total_records"], 0)

    def test_all_expected_features_are_used(self):
        rows, _ = prepare_rows([make_record()])

        for column in FEATURE_COLUMNS:
            self.assertIn(column, rows[0])


class OutputTests(unittest.TestCase):

    def test_outputs_are_created(self):
        rows, report = prepare_rows([make_record()])

        with tempfile.TemporaryDirectory() as temp_dir:
            csv_path, report_path = write_outputs(
                rows, report, Path(temp_dir)
            )

            self.assertTrue(csv_path.exists())
            self.assertTrue(report_path.exists())

            with csv_path.open(
                encoding="utf-8",
                newline="",
            ) as file:
                saved_rows = list(csv.DictReader(file))

            self.assertEqual(len(saved_rows), 1)
            self.assertIn("recorded_at", saved_rows[0])
            self.assertIn("fetched_at", saved_rows[0])

            saved_report = json.loads(
                report_path.read_text(encoding="utf-8")
            )
            self.assertIn("numeric_summary", saved_report)

    def test_no_generated_labels(self):
        rows, report = prepare_rows([make_record()])

        with tempfile.TemporaryDirectory() as temp_dir:
            csv_path, report_path = write_outputs(
                rows, report, Path(temp_dir)
            )

            with csv_path.open(
                encoding="utf-8",
                newline="",
            ) as file:
                headers = next(csv.reader(file))

            self.assertNotIn("plant_health", headers)
            self.assertNotIn("growth_prediction", headers)

            saved_report = json.loads(
                report_path.read_text(encoding="utf-8")
            )
            self.assertIn("No labels", saved_report["note"])


class DatabaseTests(unittest.TestCase):

    def test_reads_records_without_changing_database(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "greenhouse.db"
            create_test_database(path)

            records = read_database(path)

            self.assertEqual(len(records), 1)
            self.assertEqual(records[0]["entry_id"], 1)

            with closing(sqlite3.connect(path)) as connection:
                count = connection.execute(
                    "SELECT COUNT(*) FROM sensor_records"
                ).fetchone()[0]

            self.assertEqual(count, 1)

    def test_missing_database_raises_error(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "missing.db"

            with self.assertRaises(FileNotFoundError):
                read_database(path)

    def test_full_preparation_creates_outputs(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            path = root / "greenhouse.db"
            create_test_database(path)

            result = run_preparation(path, root / "ml")

            self.assertEqual(result["report"]["total_records"], 1)
            self.assertTrue(result["csv_path"].exists())
            self.assertTrue(result["report_path"].exists())


if __name__ == "__main__":
    unittest.main()
