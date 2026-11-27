
"""Convert raw ThingSpeak entries into validated sensor records.

The original ThingSpeak payload is preserved separately from the
normalised sensor values. Missing and invalid readings are tracked
independently.
"""

from __future__ import annotations

import math
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any


class NormalizationError(ValueError):
    """Raised when an entry's required metadata cannot be normalised."""


@dataclass(frozen=True)
class FieldIssue:
    field_name: str
    reason: str


@dataclass(frozen=True)
class DataQuality:
    is_valid: bool
    is_complete: bool
    missing_fields: tuple[str, ...]
    invalid_fields: tuple[FieldIssue, ...]


@dataclass(frozen=True)
class NormalizedRecord:
    entry_id: int
    recorded_at: datetime
    fetched_at: datetime
    raw_payload: dict[str, Any]
    values: dict[str, float | int | None]
    quality: DataQuality


def _parse_timestamp(value: Any, name: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise NormalizationError(
            f"{name} must be a non-empty timestamp string."
        )

    try:
        parsed = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )
    except ValueError as exc:
        raise NormalizationError(
            f"{name} is not a valid ISO 8601 timestamp."
        ) from exc

    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise NormalizationError(
            f"{name} must include a timezone."
        )

    return parsed.astimezone(timezone.utc)


def _parse_number(value: Any) -> float | None:
    """Parse a finite numeric reading."""
    if value is None or isinstance(value, bool):
        return None

    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None

    if not math.isfinite(number):
        return None

    return number


def _validate_value(
    field_name: str,
    value: Any,
    details: dict[str, Any],
) -> tuple[float | int | None, str | None]:
    """Return the validated value and an optional issue reason."""

    number = _parse_number(value)

    if number is None:
        return None, "Value is not a valid finite number."

    if field_name in ("soil_moisture_pct", "humidity_pct"):
        if not 0 <= number <= 100:
            return None, "Value must be between 0 and 100."
        return number, None

    if field_name == "temperature_c":
        minimum = details.get("plausible_min")
        maximum = details.get("plausible_max")

        if minimum is not None and number < float(minimum):
            return None, (
                f"Value is below the configured minimum ({minimum})."
            )

        if maximum is not None and number > float(maximum):
            return None, (
                f"Value is above the configured maximum ({maximum})."
            )

        return number, None

    if field_name == "light_raw":
        if not 0 <= number <= 4095:
            return None, "ADC value must be between 0 and 4095."

        if not number.is_integer():
            return None, "ADC value must be a whole number."

        return int(number), None

    if field_name in ("rain_status", "pump_state"):
        if number not in (0, 1):
            return None, "Status value must be either 0 or 1."

        return int(number), None

    return None, "No validation rule is defined for this field."


def normalize_entry(
    entry: dict[str, Any],
    mapping: Any,
    fetched_at: datetime | None = None,
) -> NormalizedRecord:
    """Normalise one ThingSpeak entry using the configured mapping.

    Only confirmed mappings are processed. The original payload is
    copied without modifying its field values.
    """

    if not isinstance(entry, dict):
        raise NormalizationError(
            "ThingSpeak entry must be a dictionary."
        )

    entry_id = entry.get("entry_id")

    if (
        isinstance(entry_id, bool)
        or not isinstance(entry_id, int)
        or entry_id <= 0
    ):
        raise NormalizationError(
            "entry_id must be a positive integer."
        )

    recorded_at = _parse_timestamp(
        entry.get("created_at"),
        "created_at",
    )

    if fetched_at is None:
        fetched_at = datetime.now(timezone.utc)

    elif (
        not isinstance(fetched_at, datetime)
        or fetched_at.tzinfo is None
        or fetched_at.utcoffset() is None
    ):
        raise NormalizationError(
            "fetched_at must be a timezone-aware datetime."
        )

    else:
        fetched_at = fetched_at.astimezone(timezone.utc)

    raw_payload = deepcopy(entry)

    values: dict[str, float | int | None] = {}
    missing_fields: list[str] = []
    invalid_fields: list[FieldIssue] = []

    # mapping.fields is a dictionary:
    # field name -> MappingField object.
    for field_name, field in mapping.fields.items():

        if field.status != "confirmed":
            continue

        details = field.details
        thingspeak_field = details.get("thingspeak_field")

        if not isinstance(thingspeak_field, str):
            values[field_name] = None

            invalid_fields.append(
                FieldIssue(
                    field_name,
                    "Confirmed mapping has no ThingSpeak field.",
                )
            )
            continue

        raw_value = raw_payload.get(thingspeak_field)

        if raw_value is None or (
            isinstance(raw_value, str)
            and not raw_value.strip()
        ):
            values[field_name] = None
            missing_fields.append(field_name)
            continue

        validated_value, issue = _validate_value(
            field_name,
            raw_value,
            details,
        )

        values[field_name] = validated_value

        if issue is not None:
            invalid_fields.append(
                FieldIssue(field_name, issue)
            )

    quality = DataQuality(
        is_valid=len(invalid_fields) == 0,
        is_complete=len(missing_fields) == 0,
        missing_fields=tuple(missing_fields),
        invalid_fields=tuple(invalid_fields),
    )

    return NormalizedRecord(
        entry_id=entry_id,
        recorded_at=recorded_at,
        fetched_at=fetched_at,
        raw_payload=raw_payload,
        values=values,
        quality=quality,
    )
