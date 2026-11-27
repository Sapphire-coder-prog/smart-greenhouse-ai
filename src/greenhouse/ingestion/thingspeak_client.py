
"""Read-only client for retrieving raw data from ThingSpeak."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import requests

from greenhouse.common.secret import Secret
from greenhouse.common.settings import ThingSpeakSettings


THINGSPEAK_BASE_URL = "https://api.thingspeak.com"
DEFAULT_TIMEOUT_SECONDS = 10
MAX_RESULTS = 8000

SENSOR_FIELD_NAMES = tuple(f"field{i}" for i in range(1, 9))


# ------------------------------------------------------------
# Custom errors
# ------------------------------------------------------------

class ThingSpeakError(Exception):
    """Base error for ThingSpeak client problems."""


class ThingSpeakConfigurationError(ThingSpeakError):
    """Raised when the ThingSpeak configuration is invalid."""


class ThingSpeakRequestError(ThingSpeakError):
    """Raised when a request cannot reach ThingSpeak."""


class ThingSpeakHTTPError(ThingSpeakError):
    """Raised when ThingSpeak returns an unsuccessful HTTP status."""

    def __init__(self, status_code: int) -> None:
        self.status_code = status_code
        super().__init__(
            f"ThingSpeak returned HTTP status {status_code}. "
            "Check the channel ID and read permissions."
        )


class ThingSpeakResponseError(ThingSpeakError):
    """Raised when ThingSpeak returns unexpected or invalid data."""


class ThingSpeakEmptyFeedError(ThingSpeakError):
    """Raised when the latest-entry endpoint has no available entry."""


# ------------------------------------------------------------
# ThingSpeak client
# ------------------------------------------------------------

class ThingSpeakClient:
    """Retrieve raw channel readings from ThingSpeak.

    This client is READ-ONLY. It never uploads or modifies data.

    A Read API Key is optional for public channels. For private
    channels, ThingSpeak requires a valid Read API Key.
    """

    def __init__(
        self,
        settings: ThingSpeakSettings,
        session: requests.Session | None = None,
        timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
    ) -> None:

        if not isinstance(settings, ThingSpeakSettings):
            raise ThingSpeakConfigurationError(
                "A valid ThingSpeakSettings object is required."
            )

        channel_id = settings.channel_id.strip()

        if not channel_id:
            raise ThingSpeakConfigurationError(
                "ThingSpeak Channel ID is missing."
            )

        if not channel_id.isdigit():
            raise ThingSpeakConfigurationError(
                "ThingSpeak Channel ID must contain digits only."
            )

        if (
            not isinstance(timeout_seconds, int)
            or isinstance(timeout_seconds, bool)
            or timeout_seconds <= 0
        ):
            raise ThingSpeakConfigurationError(
                "Request timeout must be a positive whole number."
            )

        api_key = settings.read_api_key

        if api_key is not None and not isinstance(api_key, Secret):
            raise ThingSpeakConfigurationError(
                "Read API Key must come from the existing Secret configuration."
            )

        self._channel_id = channel_id
        self._api_key = api_key
        self._timeout_seconds = timeout_seconds
        self._session = (
            session if session is not None else requests.Session()
        )

    # --------------------------------------------------------
    # Internal helpers
    # --------------------------------------------------------

    def _build_params(
        self,
        extra_params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Build request parameters."""

        params = dict(extra_params or {})

        if self._api_key is not None:
            params["api_key"] = self._api_key.reveal()

        return params

    def _get_json(
        self,
        endpoint: str,
        params: dict[str, Any] | None = None,
    ) -> Any:
        """Make a GET request and return its JSON response.

        Error messages never include the request URL, parameters,
        or original exception text because these may expose secrets.
        """

        url = (
            f"{THINGSPEAK_BASE_URL}/channels/"
            f"{self._channel_id}/{endpoint}"
        )

        try:
            response = self._session.get(
                url,
                params=self._build_params(params),
                timeout=self._timeout_seconds,
            )

        except requests.exceptions.Timeout:
            raise ThingSpeakRequestError(
                "The request to ThingSpeak timed out. Try again later."
            ) from None

        except requests.exceptions.RequestException:
            raise ThingSpeakRequestError(
                "Could not connect to ThingSpeak. Check your internet connection."
            ) from None

        except Exception:
            raise ThingSpeakRequestError(
                "An unexpected error occurred while contacting ThingSpeak."
            ) from None

        try:
            status_code = response.status_code

        except Exception:
            raise ThingSpeakResponseError(
                "ThingSpeak returned an invalid HTTP response."
            ) from None

        if (
            not isinstance(status_code, int)
            or isinstance(status_code, bool)
        ):
            raise ThingSpeakResponseError(
                "ThingSpeak returned an invalid HTTP status code."
            )

        if status_code < 200 or status_code >= 300:
            raise ThingSpeakHTTPError(status_code)

        try:
            return response.json()

        except Exception:
            raise ThingSpeakResponseError(
                "ThingSpeak returned invalid or unreadable JSON data."
            ) from None

    @staticmethod
    def _validate_entry_id(entry_id: Any) -> None:
        """Require a positive integer entry ID."""

        if (
            not isinstance(entry_id, int)
            or isinstance(entry_id, bool)
            or entry_id <= 0
        ):
            raise ThingSpeakResponseError(
                "ThingSpeak entry contains an invalid entry ID."
            )

    @staticmethod
    def _validate_timestamp(created_at: Any) -> None:
        """Require a valid timezone-aware ISO 8601 timestamp."""

        if not isinstance(created_at, str) or not created_at.strip():
            raise ThingSpeakResponseError(
                "ThingSpeak entry contains an invalid timestamp."
            )

        try:
            # Python 3.12 supports ISO timestamps with UTC offset.
            # Replacing Z also supports the standard UTC suffix.
            parsed = datetime.fromisoformat(
                created_at.strip().replace("Z", "+00:00")
            )

        except ValueError:
            raise ThingSpeakResponseError(
                "ThingSpeak entry contains an invalid timestamp."
            ) from None

        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ThingSpeakResponseError(
                "ThingSpeak timestamp must include a timezone."
            )

    @staticmethod
    def _normalise_entry(entry: Any) -> dict[str, Any]:
        """Validate an entry while preserving its raw values."""

        if not isinstance(entry, dict):
            raise ThingSpeakResponseError(
                "ThingSpeak returned an entry in an unexpected format."
            )

        if "entry_id" not in entry or "created_at" not in entry:
            raise ThingSpeakResponseError(
                "ThingSpeak entry is missing its ID or timestamp."
            )

        ThingSpeakClient._validate_entry_id(entry["entry_id"])
        ThingSpeakClient._validate_timestamp(entry["created_at"])

        # Preserve all original response fields.
        result = dict(entry)

        # Guarantee that field1 through field8 exist.
        # Empty sensor values remain None.
        for field_name in SENSOR_FIELD_NAMES:
            result[field_name] = entry.get(field_name)

        return result

    # --------------------------------------------------------
    # Public methods
    # --------------------------------------------------------

    def get_latest_entry(self) -> dict[str, Any]:
        """Fetch the latest entry from the channel."""

        data = self._get_json("feeds/last.json")

        if not isinstance(data, dict):
            raise ThingSpeakResponseError(
                "ThingSpeak returned an unexpected latest-entry response."
            )

        # An empty response or a response without either metadata
        # field indicates that no latest entry is available.
        if "entry_id" not in data and "created_at" not in data:
            raise ThingSpeakEmptyFeedError(
                "No latest entry is available in this ThingSpeak channel."
            )

        return self._normalise_entry(data)

    def get_recent_entries(self, results: int = 100) -> list[dict[str, Any]]:
        """Fetch a configurable number of recent channel entries."""

        if (
            not isinstance(results, int)
            or isinstance(results, bool)
            or not 1 <= results <= MAX_RESULTS
        ):
            raise ThingSpeakConfigurationError(
                f"Results must be a whole number between 1 and {MAX_RESULTS}."
            )

        data = self._get_json(
            "feeds.json",
            params={"results": results},
        )

        if not isinstance(data, dict):
            raise ThingSpeakResponseError(
                "ThingSpeak returned an unexpected historical-data response."
            )

        feeds = data.get("feeds")

        if not isinstance(feeds, list):
            raise ThingSpeakResponseError(
                "ThingSpeak response does not contain a valid feeds list."
            )

        return [
            self._normalise_entry(entry)
            for entry in feeds
        ]
