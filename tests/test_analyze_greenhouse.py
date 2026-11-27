
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))
sys.path.insert(0, str(PROJECT_ROOT))

from scripts import analyze_greenhouse


class AnalyzeGreenhouseTests(unittest.TestCase):

    @patch.object(analyze_greenhouse, "Database")
    def test_report_uses_database_records(self, mock_class):
        database = Mock()
        database.health_check.return_value = True
        database.get_recent_records.return_value = []
        mock_class.return_value = database

        with patch("builtins.print"):
            analyze_greenhouse.main()

        database.get_recent_records.assert_called_once_with(limit=1000)

    @patch.object(analyze_greenhouse, "Database")
    def test_unavailable_database_exits(self, mock_class):
        database = Mock()
        database.health_check.return_value = False
        mock_class.return_value = database

        with self.assertRaises(SystemExit):
            analyze_greenhouse.main()


if __name__ == "__main__":
    unittest.main()
