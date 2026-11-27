
"""Tests for ThingSpeak entry normalisation."""

import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from greenhouse.common.settings import load_settings
from greenhouse.processing.normalizer import (
    NormalizationError,
    normalize_entry,
)


class NormalizerTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.settings = load_settings(PROJECT_ROOT)
        cls.mapping = cls.settings.mapping

    def make_entry(self, **overrides):
        entry = {
            "entry_id": 101,
            "created_at": "2026-11-27T10:00:00Z",
            "field1": "45.5",
            "field2": "24.5",
            "field3": "65",
            "field4": "1800",
            "field5": "0",
            "field6": "1",
            "field7": None,
            "field8": None,
        }
        entry.update(overrides)
        return entry

    def test_valid_entry_is_normalized(self):
        record = normalize_entry(self.make_entry(), self.mapping)

        self.assertEqual(record.entry_id, 101)
        self.assertEqual(record.values["soil_moisture_pct"], 45.5)
        self.assertEqual(record.values["temperature_c"], 24.5)
        self.assertEqual(record.values["humidity_pct"], 65)
        self.assertEqual(record.values["light_raw"], 1800)
        self.assertEqual(record.values["rain_status"], 0)
        self.assertEqual(record.values["pump_state"], 1)
        self.assertTrue(record.quality.is_valid)
        self.assertTrue(record.quality.is_complete)

    def test_original_payload_is_preserved(self):
        entry = self.make_entry()
        original = entry.copy()

        record = normalize_entry(entry, self.mapping)

        self.assertEqual(entry, original)
        self.assertEqual(record.raw_payload, original)

    def test_missing_reading_is_not_replaced_with_zero(self):
        record = normalize_entry(
            self.make_entry(field2=None),
            self.mapping,
        )

        self.assertIsNone(record.values["temperature_c"])
        self.assertIn("temperature_c", record.quality.missing_fields)
        self.assertTrue(record.quality.is_valid)
        self.assertFalse(record.quality.is_complete)

    def test_invalid_numeric_reading_is_reported(self):
        record = normalize_entry(
            self.make_entry(field2="not-a-number"),
            self.mapping,
        )

        self.assertIsNone(record.values["temperature_c"])
        self.assertFalse(record.quality.is_valid)
        self.assertTrue(
            any(
                issue.field_name == "temperature_c"
                for issue in record.quality.invalid_fields
            )
        )

    def test_soil_moisture_zero_is_numerically_valid(self):
        record = normalize_entry(
            self.make_entry(field1="0"),
            self.mapping,
        )

        self.assertEqual(record.values["soil_moisture_pct"], 0)
        self.assertTrue(record.quality.is_valid)

    def test_percentage_above_100_is_invalid(self):
        record = normalize_entry(
            self.make_entry(field3="105"),
            self.mapping,
        )

        self.assertIsNone(record.values["humidity_pct"])
        self.assertFalse(record.quality.is_valid)

    def test_light_adc_out_of_range_is_invalid(self):
        record = normalize_entry(
            self.make_entry(field4="4200"),
            self.mapping,
        )

        self.assertIsNone(record.values["light_raw"])
        self.assertFalse(record.quality.is_valid)

    def test_invalid_binary_status_is_reported(self):
        record = normalize_entry(
            self.make_entry(field5="2"),
            self.mapping,
        )

        self.assertIsNone(record.values["rain_status"])
        self.assertFalse(record.quality.is_valid)

    def test_unavailable_and_pending_fields_are_not_processed(self):
        record = normalize_entry(self.make_entry(), self.mapping)

        self.assertNotIn("soil_raw", record.values)
        self.assertNotIn("rain_raw", record.values)
        self.assertNotIn("light_status", record.values)

    def test_unknown_payload_fields_are_preserved(self):
        entry = self.make_entry(extra_sensor="example")

        record = normalize_entry(entry, self.mapping)

        self.assertEqual(record.raw_payload["extra_sensor"], "example")

    def test_timestamps_are_normalized_to_utc(self):
        record = normalize_entry(
            self.make_entry(
                created_at="2026-11-27T15:30:00+05:30"
            ),
            self.mapping,
        )

        self.assertEqual(
            record.recorded_at,
            datetime(2026, 11, 27, 10, 0, tzinfo=timezone.utc),
        )

    def test_injected_fetch_time_is_preserved_in_utc(self):
        fetch_time = datetime(
            2026, 11, 27, 12, 0, tzinfo=timezone.utc
        )

        record = normalize_entry(
            self.make_entry(),
            self.mapping,
            fetched_at=fetch_time,
        )

        self.assertEqual(record.fetched_at, fetch_time)

    def test_invalid_entry_id_raises_error(self):
        with self.assertRaises(NormalizationError):
            normalize_entry(
                self.make_entry(entry_id=0),
                self.mapping,
            )

    def test_timezone_naive_timestamp_raises_error(self):
        with self.assertRaises(NormalizationError):
            normalize_entry(
                self.make_entry(
                    created_at="2026-11-27T10:00:00"
                ),
                self.mapping,
            )

    def test_naive_fetch_time_raises_error(self):
        with self.assertRaises(NormalizationError):
            normalize_entry(
                self.make_entry(),
                self.mapping,
                fetched_at=datetime(2026, 11, 27, 12, 0),
            )


if __name__ == "__main__":
    unittest.main()
