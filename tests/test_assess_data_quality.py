
"""Tests for greenhouse sensor data-quality assessment."""

import csv
import json
import sys
import tempfile
import unittest

from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = PROJECT_ROOT / "scripts"

sys.path.insert(0, str(SCRIPTS_DIR))

from assess_data_quality import (
    assess_value,
    assess_records,
    read_csv,
    run_assessment,
)


class AssessValueTests(unittest.TestCase):

    def test_valid_temperature(self):
        self.assertEqual(
            assess_value("24.5", -10, 60, "exclude"),
            (24.5, "valid", True),
        )

    def test_zero_temperature_is_excluded(self):
        self.assertEqual(
            assess_value("0", -10, 60, "exclude"),
            (0.0, "zero_excluded", False),
        )

    def test_zero_soil_is_flagged_but_retained(self):
        self.assertEqual(
            assess_value("0", 0, 100, "review"),
            (0.0, "zero_review", True),
        )

    def test_zero_rain_is_valid(self):
        self.assertEqual(
            assess_value("0", 0, 1, "valid"),
            (0.0, "valid", True),
        )

    def test_missing_value(self):
        self.assertEqual(
            assess_value("", 0, 100, "review"),
            (None, "missing", False),
        )

    def test_invalid_value(self):
        self.assertEqual(
            assess_value("abc", 0, 100, "review"),
            (None, "invalid", False),
        )

    def test_out_of_range_value(self):
        self.assertEqual(
            assess_value("150", 0, 100, "review"),
            (150.0, "out_of_range", False),
        )

    def test_non_finite_value(self):
        self.assertEqual(
            assess_value("nan", 0, 100, "review"),
            (None, "invalid", False),
        )


class AssessRecordsTests(unittest.TestCase):

    def make_record(self):
        return {
            "entry_id": "1",
            "recorded_at": "2026-11-22T10:00:00+00:00",
            "fetched_at": "2026-11-22T10:01:00+00:00",
            "soil_moisture_pct": "0",
            "temperature_c": "0",
            "humidity_pct": "75",
            "light_raw": "0",
            "rain_status": "0",
            "pump_state": "0",
        }

    def test_feature_specific_quality(self):
        records, report = assess_records([self.make_record()])
        row = records[0]

        self.assertEqual(row["temperature_c_quality"], "zero_excluded")
        self.assertEqual(row["temperature_c_usable"], "false")

        self.assertEqual(row["soil_moisture_pct_quality"], "zero_review")
        self.assertEqual(row["soil_moisture_pct_usable"], "true")

        self.assertEqual(row["light_raw_quality"], "zero_review")
        self.assertEqual(row["light_raw_usable"], "true")

        self.assertEqual(row["rain_status_quality"], "valid")
        self.assertEqual(row["pump_state_quality"], "valid")

        self.assertEqual(report["total_records"], 1)

    def test_original_fields_are_preserved(self):
        original = self.make_record()
        records, _ = assess_records([original])

        self.assertEqual(
            records[0]["recorded_at"],
            original["recorded_at"],
        )
        self.assertEqual(
            records[0]["temperature_c"],
            original["temperature_c"],
        )

    def test_empty_records(self):
        records, report = assess_records([])

        self.assertEqual(records, [])
        self.assertEqual(report["total_records"], 0)

        for details in report["feature_quality"].values():
            self.assertEqual(details["usable"], 0)
            self.assertEqual(details["unusable"], 0)


class FileWorkflowTests(unittest.TestCase):

    def create_input_csv(self, path):
        record = AssessRecordsTests().make_record()

        with path.open(
            "w",
            newline="",
            encoding="utf-8",
        ) as file:
            writer = csv.DictWriter(
                file,
                fieldnames=list(record.keys()),
            )
            writer.writeheader()
            writer.writerow(record)

    def test_full_assessment_creates_outputs(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            input_path = root / "input.csv"
            output_dir = root / "output"

            self.create_input_csv(input_path)

            original_contents = input_path.read_text(
                encoding="utf-8"
            )

            result = run_assessment(input_path, output_dir)

            self.assertTrue(result["csv_path"].exists())
            self.assertTrue(result["report_path"].exists())

            self.assertEqual(
                input_path.read_text(encoding="utf-8"),
                original_contents,
            )

            report = json.loads(
                result["report_path"].read_text(encoding="utf-8")
            )

            self.assertEqual(report["total_records"], 1)

            with result["csv_path"].open(
                newline="",
                encoding="utf-8",
            ) as file:
                rows = list(csv.DictReader(file))

            self.assertEqual(len(rows), 1)
            self.assertEqual(
                rows[0]["temperature_c_quality"],
                "zero_excluded",
            )

    def test_missing_input_file(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(FileNotFoundError):
                read_csv(Path(temp) / "missing.csv")

    def test_missing_required_column(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "input.csv"
            path.write_text("temperature_c\n24\n", encoding="utf-8")

            with self.assertRaises(ValueError):
                read_csv(path)


if __name__ == "__main__":
    unittest.main()
