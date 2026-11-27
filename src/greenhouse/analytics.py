
"""Calculate descriptive analytics from stored greenhouse records."""

from statistics import mean


NUMERIC_FIELDS = (
    "soil_moisture_pct",
    "temperature_c",
    "humidity_pct",
    "light_raw",
)


def _valid_numbers(records, field):
    return [
        float(record[field])
        for record in records
        if record.get(field) is not None
    ]


def summarize_records(records):
    """Return descriptive statistics for stored sensor records."""

    records = list(records)

    summary = {
        "record_count": len(records),
        "valid_record_count": sum(
            bool(record["is_valid"]) for record in records
        ),
        "incomplete_record_count": sum(
            not bool(record["is_complete"]) for record in records
        ),
        "pump_on_count": sum(
            record.get("pump_state") == 1 for record in records
        ),
        "sensors": {},
        "first_recorded_at": None,
        "last_recorded_at": None,
    }

    # Always include every known analytics field, even with no data.
    for field in NUMERIC_FIELDS:
        values = _valid_numbers(records, field)

        summary["sensors"][field] = {
            "count": len(values),
            "average": round(mean(values), 2) if values else None,
            "minimum": min(values) if values else None,
            "maximum": max(values) if values else None,
        }

    if not records:
        return summary

    timestamps = sorted(
        record["recorded_at"]
        for record in records
        if record.get("recorded_at")
    )

    if timestamps:
        summary["first_recorded_at"] = timestamps[0]
        summary["last_recorded_at"] = timestamps[-1]

    return summary
