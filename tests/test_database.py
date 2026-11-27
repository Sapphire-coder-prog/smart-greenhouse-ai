
"""Tests for SQLite database storage."""

import json
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from greenhouse.common.settings import load_settings
from greenhouse.db.database import Database
from greenhouse.processing.normalizer import normalize_entry


class DatabaseTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.mapping = load_settings(PROJECT_ROOT).mapping

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test.db"
        self.database = Database(self.db_path)
        self.database.initialize()

    def tearDown(self):
        self.temp_dir.cleanup()

    def make_record(self, entry_id=101, **overrides):
        entry = {
            "entry_id": entry_id,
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
        return normalize_entry(entry, self.mapping)

    def test_database_initializes(self):
        self.assertTrue(self.db_path.exists())
        self.assertTrue(self.database.health_check())

    def test_sensor_records_table_exists(self):
        with closing(self.database.connect()) as connection:
            result = connection.execute(
                """
                SELECT name FROM sqlite_master
                WHERE type='table' AND name='sensor_records'
                """
            ).fetchone()

        self.assertIsNotNone(result)

    def test_save_record(self):
        record = self.make_record()

        self.assertTrue(self.database.save_record(record))

    def test_retrieve_saved_record(self):
        self.database.save_record(self.make_record())

        saved = self.database.get_record(101)

        self.assertIsNotNone(saved)
        self.assertEqual(saved["temperature_c"], 24.5)
        self.assertEqual(saved["soil_moisture_pct"], 45.5)

    def test_duplicate_entry_is_not_inserted(self):
        record = self.make_record()

        self.assertTrue(self.database.save_record(record))
        self.assertFalse(self.database.save_record(record))

        self.assertEqual(len(self.database.get_recent_records()), 1)

    def test_save_multiple_records(self):
        records = (
            self.make_record(101),
            self.make_record(102),
            self.make_record(103),
        )

        saved = self.database.save_records(records)

        self.assertEqual(saved, 3)

    def test_original_payload_is_stored(self):
        record = self.make_record()
        self.database.save_record(record)

        saved = self.database.get_record(101)
        raw_payload = json.loads(saved["raw_payload"])

        self.assertEqual(raw_payload["field1"], "45.5")
        self.assertEqual(raw_payload["field7"], None)

    def test_missing_reading_quality_is_stored(self):
        record = self.make_record(field2=None)
        self.database.save_record(record)

        saved = self.database.get_record(101)

        self.assertEqual(saved["is_complete"], 0)
        self.assertIn(
            "temperature_c",
            json.loads(saved["missing_fields"]),
        )

    def test_recent_records_are_newest_first(self):
        self.database.save_records(
            (
                self.make_record(101),
                self.make_record(102),
                self.make_record(103),
            )
        )

        records = self.database.get_recent_records(limit=2)

        self.assertEqual(
            [record["entry_id"] for record in records],
            [103, 102],
        )

    def test_unknown_entry_returns_none(self):
        self.assertIsNone(self.database.get_record(999))

    def test_invalid_limit_is_rejected(self):
        with self.assertRaises(ValueError):
            self.database.get_recent_records(limit=0)


if __name__ == "__main__":
    unittest.main()
