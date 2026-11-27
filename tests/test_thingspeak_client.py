
"""Automated tests for the ThingSpeak read-only client."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import Mock

import requests


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from greenhouse.common.secret import Secret  # noqa: E402
from greenhouse.common.settings import ThingSpeakSettings  # noqa: E402
from greenhouse.ingestion.thingspeak_client import (  # noqa: E402
    ThingSpeakClient,
    ThingSpeakConfigurationError,
    ThingSpeakEmptyFeedError,
    ThingSpeakHTTPError,
    ThingSpeakRequestError,
    ThingSpeakResponseError,
)


TEST_CHANNEL_ID = "1234567"
TEST_API_KEY = "TEST_SECRET_API_KEY"


def make_settings(
    channel_id: str = TEST_CHANNEL_ID,
    api_key: str | None = TEST_API_KEY,
) -> ThingSpeakSettings:
    """Create test credentials without using the real .env file."""

    secret = Secret(api_key) if api_key is not None else None

    return ThingSpeakSettings(
        channel_id=channel_id,
        read_api_key=secret,
    )


def make_entry(entry_id: int = 101) -> dict:
    """Create a fake ThingSpeak entry."""

    return {
        "entry_id": entry_id,
        "created_at": "2026-11-25T10:00:00Z",
        "field1": "25.5",
        "field2": "1800",
        "field3": None,
    }


def make_response(data, status_code: int = 200) -> Mock:
    """Create a fake HTTP response."""

    response = Mock()
    response.status_code = status_code
    response.json.return_value = data
    return response


class ThingSpeakClientTests(unittest.TestCase):

    def setUp(self) -> None:
        self.session = Mock()
        self.client = ThingSpeakClient(
            settings=make_settings(),
            session=self.session,
        )

    # --------------------------------------------------------
    # Successful requests
    # --------------------------------------------------------

    def test_latest_entry_retrieval(self) -> None:
        entry = make_entry()
        self.session.get.return_value = make_response(entry)

        result = self.client.get_latest_entry()

        self.assertEqual(result["entry_id"], 101)
        self.assertEqual(
            result["created_at"],
            "2026-11-25T10:00:00Z",
        )
        self.assertEqual(result["field1"], "25.5")
        self.assertEqual(result["field2"], "1800")

        for number in range(1, 9):
            self.assertIn(f"field{number}", result)

        self.assertIsNone(result["field3"])
        self.assertIsNone(result["field8"])

        args, kwargs = self.session.get.call_args

        self.assertTrue(
            args[0].endswith("/channels/1234567/feeds/last.json")
        )
        self.assertEqual(kwargs["timeout"], 10)
        self.assertEqual(
            kwargs["params"]["api_key"],
            TEST_API_KEY,
        )

    def test_historical_entry_retrieval(self) -> None:
        entries = [
            make_entry(101),
            make_entry(102),
            make_entry(103),
        ]

        self.session.get.return_value = make_response(
            {"feeds": entries}
        )

        result = self.client.get_recent_entries(results=3)

        self.assertEqual(len(result), 3)
        self.assertEqual(
            [entry["entry_id"] for entry in result],
            [101, 102, 103],
        )

        _, kwargs = self.session.get.call_args

        self.assertEqual(kwargs["params"]["results"], 3)
        self.assertEqual(
            kwargs["params"]["api_key"],
            TEST_API_KEY,
        )

    # --------------------------------------------------------
    # Empty feed
    # --------------------------------------------------------

    def test_empty_historical_feed_returns_empty_list(self) -> None:
        self.session.get.return_value = make_response(
            {"feeds": []}
        )

        result = self.client.get_recent_entries()

        self.assertEqual(result, [])

    def test_empty_latest_feed_raises_error(self) -> None:
        self.session.get.return_value = make_response(
            {"status": "No entries"}
        )

        with self.assertRaises(ThingSpeakEmptyFeedError):
            self.client.get_latest_entry()

    def test_latest_entry_with_only_one_metadata_field_is_invalid(self) -> None:
        self.session.get.return_value = make_response(
            {"entry_id": 101}
        )

        with self.assertRaises(ThingSpeakResponseError):
            self.client.get_latest_entry()

    # --------------------------------------------------------
    # HTTP and connection errors
    # --------------------------------------------------------

    def test_http_error(self) -> None:
        self.session.get.return_value = make_response(
            {"error": "Unauthorized"},
            status_code=401,
        )

        with self.assertRaises(ThingSpeakHTTPError) as context:
            self.client.get_latest_entry()

        self.assertEqual(context.exception.status_code, 401)

    def test_connection_timeout(self) -> None:
        self.session.get.side_effect = requests.exceptions.Timeout(
            "Simulated timeout"
        )

        with self.assertRaises(ThingSpeakRequestError) as context:
            self.client.get_latest_entry()

        self.assertIn("timed out", str(context.exception).lower())

    def test_connection_error(self) -> None:
        self.session.get.side_effect = requests.exceptions.ConnectionError(
            "Simulated connection failure"
        )

        with self.assertRaises(ThingSpeakRequestError):
            self.client.get_latest_entry()

    def test_unexpected_session_error_is_sanitised(self) -> None:
        self.session.get.side_effect = RuntimeError(
            f"Unexpected failure involving {TEST_API_KEY}"
        )

        with self.assertRaises(ThingSpeakRequestError) as context:
            self.client.get_latest_entry()

        self.assertNotIn(TEST_API_KEY, str(context.exception))
        self.assertIn("unexpected error", str(context.exception).lower())

    # --------------------------------------------------------
    # Invalid HTTP responses
    # --------------------------------------------------------

    def test_invalid_json(self) -> None:
        response = Mock()
        response.status_code = 200
        response.json.side_effect = ValueError("Invalid JSON")

        self.session.get.return_value = response

        with self.assertRaises(ThingSpeakResponseError):
            self.client.get_latest_entry()

    def test_unexpected_json_error_is_sanitised(self) -> None:
        response = Mock()
        response.status_code = 200
        response.json.side_effect = RuntimeError(
            f"Unexpected JSON failure involving {TEST_API_KEY}"
        )

        self.session.get.return_value = response

        with self.assertRaises(ThingSpeakResponseError) as context:
            self.client.get_latest_entry()

        self.assertNotIn(TEST_API_KEY, str(context.exception))

    def test_invalid_http_status_type_is_rejected(self) -> None:
        response = Mock()
        response.status_code = "200"
        self.session.get.return_value = response

        with self.assertRaises(ThingSpeakResponseError):
            self.client.get_latest_entry()

    def test_unreadable_http_status_is_rejected(self) -> None:
        response = Mock(
            status_code=property(
                lambda self: (_ for _ in ()).throw(RuntimeError())
            )
        )
        type(response).status_code = property(
            lambda self: (_ for _ in ()).throw(RuntimeError())
        )
        self.session.get.return_value = response

        with self.assertRaises(ThingSpeakResponseError):
            self.client.get_latest_entry()

    def test_invalid_historical_response(self) -> None:
        self.session.get.return_value = make_response(
            {"unexpected": "response"}
        )

        with self.assertRaises(ThingSpeakResponseError):
            self.client.get_recent_entries()

    # --------------------------------------------------------
    # Entry ID validation
    # --------------------------------------------------------

    def test_valid_positive_entry_id_is_accepted(self) -> None:
        entry = make_entry(101)
        result = ThingSpeakClient._normalise_entry(entry)

        self.assertEqual(result["entry_id"], 101)

    def test_zero_entry_id_is_rejected(self) -> None:
        with self.assertRaises(ThingSpeakResponseError):
            ThingSpeakClient._normalise_entry(make_entry(0))

    def test_negative_entry_id_is_rejected(self) -> None:
        with self.assertRaises(ThingSpeakResponseError):
            ThingSpeakClient._normalise_entry(make_entry(-1))

    def test_string_entry_id_is_rejected(self) -> None:
        entry = make_entry()
        entry["entry_id"] = "101"

        with self.assertRaises(ThingSpeakResponseError):
            ThingSpeakClient._normalise_entry(entry)

    def test_boolean_entry_id_is_rejected(self) -> None:
        entry = make_entry()
        entry["entry_id"] = True

        with self.assertRaises(ThingSpeakResponseError):
            ThingSpeakClient._normalise_entry(entry)

    # --------------------------------------------------------
    # Timestamp validation
    # --------------------------------------------------------

    def test_utc_timestamp_is_accepted(self) -> None:
        entry = make_entry()
        entry["created_at"] = "2026-11-25T10:00:00Z"

        result = ThingSpeakClient._normalise_entry(entry)

        self.assertEqual(
            result["created_at"],
            "2026-11-25T10:00:00Z",
        )

    def test_timestamp_with_offset_is_accepted(self) -> None:
        entry = make_entry()
        entry["created_at"] = "2026-11-25T15:30:00+05:30"

        result = ThingSpeakClient._normalise_entry(entry)

        self.assertEqual(
            result["created_at"],
            "2026-11-25T15:30:00+05:30",
        )

    def test_invalid_timestamp_is_rejected(self) -> None:
        entry = make_entry()
        entry["created_at"] = "not-a-date"

        with self.assertRaises(ThingSpeakResponseError):
            ThingSpeakClient._normalise_entry(entry)

    def test_empty_timestamp_is_rejected(self) -> None:
        entry = make_entry()
        entry["created_at"] = ""

        with self.assertRaises(ThingSpeakResponseError):
            ThingSpeakClient._normalise_entry(entry)

    def test_timezone_naive_timestamp_is_rejected(self) -> None:
        entry = make_entry()
        entry["created_at"] = "2026-11-25T10:00:00"

        with self.assertRaises(ThingSpeakResponseError):
            ThingSpeakClient._normalise_entry(entry)

    def test_non_string_timestamp_is_rejected(self) -> None:
        entry = make_entry()
        entry["created_at"] = 123456789

        with self.assertRaises(ThingSpeakResponseError):
            ThingSpeakClient._normalise_entry(entry)

    # --------------------------------------------------------
    # Credentials and configuration validation
    # --------------------------------------------------------

    def test_missing_channel_id_is_rejected(self) -> None:
        with self.assertRaises(ThingSpeakConfigurationError):
            ThingSpeakClient(
                settings=make_settings(channel_id=""),
                session=self.session,
            )

    def test_non_numeric_channel_id_is_rejected(self) -> None:
        with self.assertRaises(ThingSpeakConfigurationError):
            ThingSpeakClient(
                settings=make_settings(channel_id="not-a-number"),
                session=self.session,
            )

    def test_missing_api_key_is_allowed_for_public_channel(self) -> None:
        client = ThingSpeakClient(
            settings=make_settings(api_key=None),
            session=self.session,
        )

        self.session.get.return_value = make_response(make_entry())

        client.get_latest_entry()

        _, kwargs = self.session.get.call_args

        self.assertNotIn("api_key", kwargs["params"])

    def test_private_channel_error_with_missing_key(self) -> None:
        client = ThingSpeakClient(
            settings=make_settings(api_key=None),
            session=self.session,
        )

        self.session.get.return_value = make_response(
            {"error": "Unauthorized"},
            status_code=401,
        )

        with self.assertRaises(ThingSpeakHTTPError):
            client.get_latest_entry()

    def test_invalid_results_count_is_rejected(self) -> None:
        for invalid_value in (0, 8001, True, 1.5):
            with self.subTest(results=invalid_value):
                with self.assertRaises(ThingSpeakConfigurationError):
                    self.client.get_recent_entries(results=invalid_value)

    def test_invalid_timeout_is_rejected(self) -> None:
        for invalid_timeout in (0, -1, True, 1.5):
            with self.subTest(timeout=invalid_timeout):
                with self.assertRaises(ThingSpeakConfigurationError):
                    ThingSpeakClient(
                        settings=make_settings(),
                        session=self.session,
                        timeout_seconds=invalid_timeout,
                    )

    # --------------------------------------------------------
    # Secret protection
    # --------------------------------------------------------

    def test_api_key_is_not_exposed_in_http_error(self) -> None:
        self.session.get.return_value = make_response(
            {"error": "Unauthorized"},
            status_code=401,
        )

        with self.assertRaises(ThingSpeakHTTPError) as context:
            self.client.get_latest_entry()

        self.assertNotIn(TEST_API_KEY, str(context.exception))

    def test_api_key_is_not_exposed_in_timeout_error(self) -> None:
        self.session.get.side_effect = requests.exceptions.Timeout(
            f"Timeout involving {TEST_API_KEY}"
        )

        with self.assertRaises(ThingSpeakRequestError) as context:
            self.client.get_latest_entry()

        self.assertNotIn(TEST_API_KEY, str(context.exception))

    def test_api_key_is_not_exposed_in_unexpected_error(self) -> None:
        self.session.get.side_effect = RuntimeError(
            f"Unexpected failure involving {TEST_API_KEY}"
        )

        with self.assertRaises(ThingSpeakRequestError) as context:
            self.client.get_latest_entry()

        self.assertNotIn(TEST_API_KEY, str(context.exception))


if __name__ == "__main__":
    unittest.main()
