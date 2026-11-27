
"""Tests for the integrated ingestion service."""

import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from greenhouse.common.settings import load_settings
from greenhouse.ingestion.service import IngestionService


class IngestionServiceTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.mapping = load_settings(PROJECT_ROOT).mapping

    def make_entry(self, entry_id=101):
        return {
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

    def setUp(self):
        self.client = Mock()
        self.database = Mock()
        self.database.save_records_with_ids.return_value = (101,)

        self.service = IngestionService(
            client=self.client,
            mapping=self.mapping,
            database=self.database,
        )

    def test_ingest_latest_and_save(self):
        self.client.get_latest_entry.return_value = self.make_entry()

        result = self.service.ingest_latest()

        self.assertEqual(len(result.records), 1)
        self.assertEqual(result.saved_count, 1)
        self.assertEqual(result.new_entry_ids, (101,))
        self.database.save_records_with_ids.assert_called_once()

    def test_ingest_recent_and_save(self):
        entries = [
            self.make_entry(101),
            self.make_entry(102),
            self.make_entry(103),
        ]
        self.client.get_recent_entries.return_value = entries
        self.database.save_records_with_ids.return_value = (101, 102, 103)

        result = self.service.ingest_recent(results=3)

        self.assertEqual(len(result.records), 3)
        self.assertEqual(result.saved_count, 3)
        self.assertEqual(result.new_entry_ids, (101, 102, 103))
        self.database.save_records_with_ids.assert_called_once()

    def test_duplicate_records_can_be_skipped(self):
        self.client.get_latest_entry.return_value = self.make_entry()
        self.database.save_records_with_ids.return_value = ()

        result = self.service.ingest_latest()

        self.assertEqual(result.saved_count, 0)
        self.assertEqual(result.new_entry_ids, ())

    def test_ingestion_without_database(self):
        service = IngestionService(
            client=self.client,
            mapping=self.mapping,
        )
        self.client.get_latest_entry.return_value = self.make_entry()

        result = service.ingest_latest()

        self.assertEqual(len(result.records), 1)
        self.assertEqual(result.saved_count, 0)
        self.assertEqual(result.new_entry_ids, ())
        self.database.save_records_with_ids.assert_not_called()

    def test_fetch_time_is_preserved(self):
        fetch_time = datetime(
            2026, 11, 27, 12, 0, tzinfo=timezone.utc
        )
        self.client.get_latest_entry.return_value = self.make_entry()

        result = self.service.ingest_latest(fetched_at=fetch_time)

        self.assertEqual(result.records[0].fetched_at, fetch_time)

    def test_empty_recent_entries(self):
        self.client.get_recent_entries.return_value = []
        self.database.save_records_with_ids.return_value = ()

        result = self.service.ingest_recent()

        self.assertEqual(result.records, ())
        self.assertEqual(result.saved_count, 0)
        self.assertEqual(result.new_entry_ids, ())

    def test_client_error_is_propagated(self):
        self.client.get_latest_entry.side_effect = RuntimeError(
            "Connection failed"
        )

        with self.assertRaises(RuntimeError):
            self.service.ingest_latest()


if __name__ == "__main__":
    unittest.main()
