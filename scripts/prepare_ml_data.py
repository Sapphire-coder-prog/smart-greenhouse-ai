
"""Explore and prepare real greenhouse sensor records for ML."""

from __future__ import annotations

import csv
import json
import sqlite3
import sys
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from greenhouse.common.settings import load_settings  # noqa: E402


FEATURE_COLUMNS = (
    "soil_moisture_pct",
    "temperature_c",
    "humidity_pct",
    "light_raw",
    "rain_status",
    "pump_state",
)

REQUIRED_COLUMNS = (
    "entry_id",
    "recorded_at",
    "fetched_at",
    *FEATURE_COLUMNS,
)


def read_database(database_path: Path) -> list[dict[str, Any]]:
    if not database_path.exists():
        raise FileNotFoundError(f"Database not found: {database_path}")

    with closing(sqlite3.connect(database_path)) as connection:
        connection.row_factory = sqlite3.Row

        table = connection.execute(
            """
            SELECT name FROM sqlite_master
            WHERE type = 'table' AND name = 'sensor_records'
            """
        ).fetchone()

        if table is None:
            raise RuntimeError("Table 'sensor_records' was not found.")

        columns = {
            row["name"]
            for row in connection.execute(
                "PRAGMA table_info(sensor_records)"
            )
        }

        missing = set(REQUIRED_COLUMNS) - columns
        if missing:
            raise RuntimeError(
                "Database is missing required columns: "
                + ", ".join(sorted(missing))
            )

        rows = connection.execute(
            """
            SELECT entry_id, recorded_at, fetched_at,
                   soil_moisture_pct, temperature_c,
                   humidity_pct, light_raw, rain_status, pump_state
            FROM sensor_records
            ORDER BY recorded_at ASC
            """
        ).fetchall()

    return [dict(row) for row in rows]


def to_number(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None

    try:
        number = float(value)
    except (TypeError, ValueError):
        return None

    if not (float("-inf") < number < float("inf")):
        return None

    return number


def prepare_rows(
    records: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    prepared = []
    missing_counts: Counter[str] = Counter()
    zero_counts: Counter[str] = Counter()
    incomplete_rows = 0

    for record in records:
        row = {
            "entry_id": record.get("entry_id"),
            "recorded_at": record.get("recorded_at"),
            "fetched_at": record.get("fetched_at"),
        }

        complete = True

        for column in FEATURE_COLUMNS:
            number = to_number(record.get(column))

            if number is None:
                missing_counts[column] += 1
                complete = False
            else:
                row[column] = number
                if number == 0:
                    zero_counts[column] += 1

        if complete:
            prepared.append(row)
        else:
            incomplete_rows += 1

    report = {
        "total_records": len(records),
        "complete_records": len(prepared),
        "incomplete_records": incomplete_rows,
        "missing_values_by_column": dict(missing_counts),
        "zero_values_by_column": dict(zero_counts),
        "feature_columns": list(FEATURE_COLUMNS),
        "note": (
            "Zero values are retained and flagged for review. "
            "No labels have been generated."
        ),
    }

    return prepared, report


def numeric_summary(
    rows: list[dict[str, Any]],
) -> dict[str, dict[str, float | int | None]]:
    summary = {}

    for column in FEATURE_COLUMNS:
        values = [row[column] for row in rows]

        summary[column] = {
            "count": len(values),
            "minimum": min(values) if values else None,
            "maximum": max(values) if values else None,
            "average": sum(values) / len(values) if values else None,
        }

    return summary


def write_outputs(
    rows: list[dict[str, Any]],
    report: dict[str, Any],
    output_dir: Path,
) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)

    csv_path = output_dir / "environmental_features.csv"
    report_path = output_dir / "data_exploration_report.json"

    fieldnames = [
        "entry_id",
        "recorded_at",
        "fetched_at",
        *FEATURE_COLUMNS,
    ]

    with csv_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    timestamps = [
        row["recorded_at"]
        for row in rows
        if row.get("recorded_at")
    ]

    final_report = {
        **report,
        "numeric_summary": numeric_summary(rows),
        "first_complete_record": min(timestamps) if timestamps else None,
        "last_complete_record": max(timestamps) if timestamps else None,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
    }

    report_path.write_text(
        json.dumps(final_report, indent=2),
        encoding="utf-8",
    )

    return csv_path, report_path


def run_preparation(
    database_path: Path,
    output_dir: Path,
) -> dict[str, Any]:
    records = read_database(database_path)
    rows, report = prepare_rows(records)

    csv_path, report_path = write_outputs(
        rows,
        report,
        output_dir,
    )

    final_report = json.loads(
        report_path.read_text(encoding="utf-8")
    )

    return {
        "report": final_report,
        "csv_path": csv_path,
        "report_path": report_path,
    }


def main() -> int:
    try:
        settings = load_settings(project_root=PROJECT_ROOT)
        database_path = Path(settings.paths.database_file)

        if not database_path.is_absolute():
            database_path = PROJECT_ROOT / database_path

        result = run_preparation(
            database_path,
            PROJECT_ROOT / "data" / "ml",
        )

    except Exception as exc:
        print(f"ML data preparation failed: {exc}")
        return 1

    report = result["report"]

    print("\nML DATA EXPLORATION COMPLETE")
    print("--------------------------------")
    print(f"Total records:      {report['total_records']}")
    print(f"Complete records:   {report['complete_records']}")
    print(f"Incomplete records: {report['incomplete_records']}")

    print("\nMissing values:")
    print(json.dumps(report["missing_values_by_column"], indent=2))

    print("\nZero values to review:")
    print(json.dumps(report["zero_values_by_column"], indent=2))

    print("\nNumeric summary:")
    print(json.dumps(report["numeric_summary"], indent=2))

    print(f"\nPrepared CSV: {result['csv_path']}")
    print(f"Exploration report: {result['report_path']}")
    print("\nNo model was trained and no labels were generated.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
