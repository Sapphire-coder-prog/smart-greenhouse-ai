"""Load and validate config/thingspeak_mapping.toml.

This module only READS and CHECKS the mapping file. It never calls ThingSpeak
and it never guesses a value: anything the hardware team has not confirmed
stays "pending".
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from greenhouse.common.errors import ConfigError
from greenhouse.common.toml_files import read_toml

PENDING = "pending"
STATUS_PENDING = "pending"
STATUS_CONFIRMED = "confirmed"
STATUS_NOT_AVAILABLE = "not_available"
VALID_STATUSES = (STATUS_PENDING, STATUS_CONFIRMED, STATUS_NOT_AVAILABLE)

# The internal field names the project is prepared to store. They are OUR
# names. Listing one here does not claim that the hardware provides it.
KNOWN_FIELD_NAMES = (
    "temperature_c",
    "humidity_pct",
    "soil_raw",
    "soil_moisture_pct",
    "light_raw",
    "light_status",
    "rain_raw",
    "rain_status",
    "pump_state",
)

# A ThingSpeak channel has at most eight fields, named field1 to field8.
_THINGSPEAK_FIELD = re.compile(r"^field[1-8]$")

_WHERE = "config/thingspeak_mapping.toml"


@dataclass(frozen=True)
class MappingField:
    """What we know about one internal sensor field."""

    name: str
    status: str
    # Every other setting from the TOML table (thingspeak_field, unit_or_meaning, ...).
    details: dict[str, Any] = field(default_factory=dict)

    def is_fully_pending(self) -> bool:
        """True if the status AND every hardware-dependent value is still 'pending'."""
        hardware_values = [v for k, v in self.details.items() if k != "notes"]
        return self.status == STATUS_PENDING and all(v == PENDING for v in hardware_values)


@dataclass(frozen=True)
class SensorMapping:
    """The whole mapping file, checked and ready to use."""

    mapping_version: str
    upload_interval_seconds: str | int
    fields: dict[str, MappingField]

    def absent_fields(self) -> list[str]:
        """Known internal fields that have no entry in the file (treated as empty)."""
        return [name for name in KNOWN_FIELD_NAMES if name not in self.fields]

    def is_fully_pending(self) -> bool:
        """True if nothing has been confirmed yet (the expected state at Step 1)."""
        return self.upload_interval_seconds == PENDING and all(
            f.is_fully_pending() for f in self.fields.values()
        )


def _is_nonempty_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _check_field(name: str, table: Any, problems: list[str]) -> MappingField | None:
    where = f"{_WHERE}, section [fields.{name}]"
    if not isinstance(table, dict):
        problems.append(f"{where} must be a table (a group of key = value lines).")
        return None

    status = table.get("status")
    if status not in VALID_STATUSES:
        problems.append(
            f"{where}: 'status' must be one of "
            f"{', '.join(repr(s) for s in VALID_STATUSES)}."
        )
        return None

    if status == STATUS_CONFIRMED:
        ts_field = table.get("thingspeak_field")
        if not (isinstance(ts_field, str) and _THINGSPEAK_FIELD.match(ts_field)):
            problems.append(
                f"{where}: status is 'confirmed', so 'thingspeak_field' must be "
                "one of field1 ... field8."
            )
        if not _is_nonempty_text(table.get("unit_or_meaning")) or table.get(
            "unit_or_meaning"
        ) == PENDING:
            problems.append(
                f"{where}: status is 'confirmed', so 'unit_or_meaning' must be filled in."
            )

    details = {key: value for key, value in table.items() if key != "status"}
    return MappingField(name=name, status=status, details=details)


def load_mapping(path: Path) -> SensorMapping:
    """Read and validate the mapping file. Raises ConfigError if it is wrong."""
    data = read_toml(path, "the ThingSpeak mapping file")
    problems: list[str] = []

    # [meta] -> mapping_version
    meta = data.get("meta")
    mapping_version = meta.get("mapping_version") if isinstance(meta, dict) else None
    if not _is_nonempty_text(mapping_version):
        problems.append(
            f"{_WHERE} needs a [meta] section with mapping_version = \"...\" (text)."
        )

    # [channel] -> upload_interval_seconds ("pending" or a positive whole number)
    channel = data.get("channel")
    interval = channel.get("upload_interval_seconds") if isinstance(channel, dict) else None
    interval_ok = interval == PENDING or (
        isinstance(interval, int) and not isinstance(interval, bool) and interval > 0
    )
    if not interval_ok:
        problems.append(
            f"{_WHERE}, section [channel]: 'upload_interval_seconds' must be "
            "\"pending\" or a positive whole number such as 60."
        )

    # [fields.<name>] tables
    fields_table = data.get("fields")
    fields: dict[str, MappingField] = {}
    if not isinstance(fields_table, dict):
        problems.append(f"{_WHERE} needs [fields.<name>] sections, one per sensor field.")
    else:
        for name, table in fields_table.items():
            if name not in KNOWN_FIELD_NAMES:
                problems.append(
                    f"{_WHERE}: unknown field name '{name}'. Allowed names: "
                    f"{', '.join(KNOWN_FIELD_NAMES)}. (Check for a typo.)"
                )
                continue
            checked = _check_field(name, table, problems)
            if checked is not None:
                fields[name] = checked

    if problems:
        raise ConfigError(problems)
    return SensorMapping(
        mapping_version=mapping_version.strip(),
        upload_interval_seconds=interval,
        fields=fields,
    )
