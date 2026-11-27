
"""Assess the quality of greenhouse sensor data.

The source CSV is never modified. A separate assessed CSV and JSON
report are generated under data/ml/.
"""

import csv
import json
import math
import sys
from collections import Counter
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]

INPUT_FILE = PROJECT_ROOT / "data" / "ml" / "environmental_features.csv"
OUTPUT_DIR = PROJECT_ROOT / "data" / "ml"

OUTPUT_CSV = OUTPUT_DIR / "environmental_features_quality_assessed.csv"
OUTPUT_REPORT = OUTPUT_DIR / "data_quality_report.json"


# Feature ranges are based on the sensor measurement scales.
FEATURE_RULES = {
    "soil_moisture_pct": {
        "minimum": 0,
        "maximum": 100,
        "zero_policy": "review",
    },
    "temperature_c": {
        "minimum": -10,
        "maximum": 60,
        "zero_policy": "exclude",
    },
    "humidity_pct": {
        "minimum": 0,
        "maximum": 100,
        "zero_policy": "exclude",
    },
    "light_raw": {
        "minimum": 0,
        "maximum": 4095,
        "zero_policy": "review",
    },
    "rain_status": {
        "minimum": 0,
        "maximum": 1,
        "zero_policy": "valid",
    },
    "pump_state": {
        "minimum": 0,
        "maximum": 1,
        "zero_policy": "valid",
    },
}


def parse_number(value: Any) -> float | None:
    """Convert a value to a finite float."""
    if value is None or str(value).strip() == "":
        return None

    try:
        number = float(value)
    except (TypeError, ValueError):
        return None

    if not math.isfinite(number):
        return None

    return number


def assess_value(
    value: Any,
    minimum: float,
    maximum: float,
    zero_policy: str,
) -> tuple[float | None, str, bool]:
    """Return normalized value, quality status and usability."""

    number = parse_number(value)

    if number is None:
        if value is None or str(value).strip() == "":
            return None, "missing", False
        return None, "invalid", False

    if number < minimum or number > maximum:
        return number, "out_of_range", False

    if number == 0:
        if zero_policy == "exclude":
            return number, "zero_excluded", False

        if zero_policy == "review":
            return number, "zero_review", True

    return number, "valid", True


def read_csv(path: Path) -> list[dict[str, str]]:
    """Read source records without modifying the source file."""

    if not path.exists():
        raise FileNotFoundError(f"Input CSV not found: {path}")

    with path.open("r", newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)

        if not reader.fieldnames:
            raise ValueError("Input CSV has no header.")

        missing_columns = [
            name for name in FEATURE_RULES
            if name not in reader.fieldnames
        ]

        if missing_columns:
            raise ValueError(
                f"Input CSV is missing required columns: {missing_columns}"
            )

        return list(reader)


def assess_records(
    records: list[dict[str, str]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Assess every sensor independently."""

    assessed_records = []
    feature_stats = {
        feature: Counter()
        for feature in FEATURE_RULES
    }

    for original in records:
        row = dict(original)
        row_flags = []

        for feature, rules in FEATURE_RULES.items():
            number, status, usable = assess_value(
                original.get(feature),
                rules["minimum"],
                rules["maximum"],
                rules["zero_policy"],
            )

            row[f"{feature}_quality"] = status
            row[f"{feature}_usable"] = str(usable).lower()

            stats = feature_stats[feature]
            stats["total"] += 1
            stats[status] += 1

            if usable:
                stats["usable"] += 1
            else:
                stats["unusable"] += 1

            if status != "valid":
                row_flags.append(f"{feature}:{status}")

        row["quality_flags"] = ";".join(row_flags)
        assessed_records.append(row)

    report = {
        "total_records": len(records),
        "feature_quality": {},
        "methodology": {
            "temperature_c": "Zero readings excluded from temperature analysis.",
            "humidity_pct": "Zero readings excluded from humidity analysis.",
            "soil_moisture_pct": "Zero readings flagged for review but retained.",
            "light_raw": "Zero readings flagged for review but retained.",
            "rain_status": "Zero is a valid no-rain state.",
            "pump_state": "Zero is a valid pump-off state.",
            "original_data_modified": False,
        },
    }

    for feature, counts in feature_stats.items():
        total = counts["total"]
        usable = counts["usable"]

        report["feature_quality"][feature] = {
            "total": total,
            "usable": usable,
            "unusable": counts["unusable"],
            "usable_percentage": round(
                usable / total * 100, 2
            ) if total else 0,
            "status_counts": dict(counts),
        }

    return assessed_records, report


def write_outputs(
    records: list[dict[str, Any]],
    report: dict[str, Any],
    output_dir: Path,
) -> tuple[Path, Path]:
    """Write separate assessed CSV and JSON report."""

    output_dir.mkdir(parents=True, exist_ok=True)

    csv_path = output_dir / OUTPUT_CSV.name
    report_path = output_dir / OUTPUT_REPORT.name

    if records:
        fieldnames = list(records[0].keys())
    else:
        fieldnames = (
            list(FEATURE_RULES)
            + [
                f"{feature}_quality"
                for feature in FEATURE_RULES
            ]
            + [
                f"{feature}_usable"
                for feature in FEATURE_RULES
            ]
            + ["quality_flags"]
        )

    with csv_path.open(
        "w",
        newline="",
        encoding="utf-8",
    ) as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(records)

    report_path.write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )

    return csv_path, report_path


def run_assessment(
    input_path: Path,
    output_dir: Path,
) -> dict[str, Any]:
    records = read_csv(input_path)

    assessed_records, report = assess_records(records)

    csv_path, report_path = write_outputs(
        assessed_records,
        report,
        output_dir,
    )

    return {
        "report": report,
        "csv_path": csv_path,
        "report_path": report_path,
    }


def main() -> int:
    try:
        result = run_assessment(INPUT_FILE, OUTPUT_DIR)

    except Exception as exc:
        print(f"Data quality assessment failed: {exc}")
        return 1

    report = result["report"]

    print("\nDATA QUALITY ASSESSMENT COMPLETE")
    print("--------------------------------")
    print(f"Total records: {report['total_records']}")

    for feature, details in report["feature_quality"].items():
        print(
            f"{feature}: "
            f"{details['usable']} usable / "
            f"{details['unusable']} unusable "
            f"({details['usable_percentage']}%)"
        )

    print(f"\nAssessed CSV: {result['csv_path']}")
    print(f"Quality report: {result['report_path']}")
    print("\nOriginal database and source CSV were not modified.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
