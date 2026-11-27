
"""Tests for database inspection."""

import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))
sys.path.insert(0, str(PROJECT_ROOT))

from scripts import check_database


class CheckDatabaseTests(unittest.TestCase):

    @patch.object(check_database, "Database")
    def test_database_health_check(self, mock_database_class):
        database = Mock()
        database.health_check.return_value = True
        database.get_recent_records.return_value = []
        mock_database_class.return_value = database

        with patch("builtins.print"):
            check_database.main()

        database.health_check.assert_called_once()
        database.get_recent_records.assert_called_once_with(limit=5)

    @patch.object(check_database, "Database")
    def test_failed_health_check_exits(self, mock_database_class):
        database = Mock()
        database.health_check.return_value = False
        mock_database_class.return_value = database

        with self.assertRaises(SystemExit):
            check_database.main()


if __name__ == "__main__":
    unittest.main()
