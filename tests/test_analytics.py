
"""Tests for greenhouse analytics."""

import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from greenhouse.analytics import summarize_records


def make_record(
    soil=50,
    temperature=25,
    humidity=60,
    light=2000,
    pump=0,
    valid=1,
    complete=1,
    timestamp="2026-11-27T10:00:00+00:00",
):
    return {
        "soil_moisture_pct": soil,
        "temperature_c": temperature,
        "humidity_pct": humidity,
        "light_raw": light,
        "pump_state": pump,
        "is_valid": valid,
        "is_complete": complete,
        "recorded_at": timestamp,
    }


class AnalyticsTests(unittest.TestCase):

    def test_empty_records(self):
        result = summarize_records([])
        self.assertEqual(result["record_count"], 0)
        self.assertIsNone(
            result["sensors"]["soil_moisture_pct"]["average"]
        )

    def test_record_count(self):
        result = summarize_records([
            make_record(),
            make_record(),
        ])
        self.assertEqual(result["record_count"], 2)

    def test_sensor_average(self):
        result = summarize_records([
            make_record(soil=40),
            make_record(soil=60),
        ])
        self.assertEqual(
            result["sensors"]["soil_moisture_pct"]["average"],
            50.0,
        )

    def test_missing_values_are_ignored(self):
        result = summarize_records([
            make_record(temperature=20),
            make_record(temperature=None),
        ])
        self.assertEqual(
            result["sensors"]["temperature_c"]["count"],
            1,
        )

    def test_pump_on_count(self):
        result = summarize_records([
            make_record(pump=1),
            make_record(pump=0),
            make_record(pump=1),
        ])
        self.assertEqual(result["pump_on_count"], 2)

    def test_quality_counts(self):
        result = summarize_records([
            make_record(valid=1, complete=1),
            make_record(valid=0, complete=1),
            make_record(valid=1, complete=0),
        ])
        self.assertEqual(result["valid_record_count"], 2)
        self.assertEqual(result["incomplete_record_count"], 1)

    def test_timestamp_order(self):
        result = summarize_records([
            make_record(timestamp="2026-11-27T11:00:00+00:00"),
            make_record(timestamp="2026-11-27T09:00:00+00:00"),
        ])
        self.assertEqual(
            result["first_recorded_at"],
            "2026-11-27T09:00:00+00:00",
        )


if __name__ == "__main__":
    unittest.main()
