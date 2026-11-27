
"""Analyze whether the greenhouse dataset is ready for ML exploration."""

import csv
import json
import math
from datetime import datetime
from pathlib import Path
from statistics import mean, median


PROJECT_ROOT = Path(__file__).resolve().parents[1]

INPUT_FILE = (
    PROJECT_ROOT
    / "data"
    / "ml"
    / "environmental_features_quality_assessed.csv"
)

OUTPUT_FILE = (
    PROJECT_ROOT
    / "data"
    / "ml"
    / "ml_readiness_report.json"
)

FEATURES = [
    "soil_moisture_pct",
    "temperature_c",
    "humidity_pct",
    "light_raw",
    "rain_status",
    "pump_state",
]

CONTINUOUS_FEATURES = [
    "soil_moisture_pct",
    "temperature_c",
    "humidity_pct",
    "light_raw",
]


def parse_bool(value):
    return str(value).strip().lower() in {"true", "1", "yes"}


def parse_number(value):
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError):
        return None


def percentile(values, fraction):
    ordered = sorted(values)

    if not ordered:
        return None

    position = (len(ordered) - 1) * fraction
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower

    return ordered[lower] * (1 - weight) + ordered[upper] * weight


def calculate_correlation(x_values, y_values):
    if len(x_values) < 5:
        return None

    x_mean = mean(x_values)
    y_mean = mean(y_values)

    numerator = sum(
        (x - x_mean) * (y - y_mean)
        for x, y in zip(x_values, y_values)
    )

    x_denominator = sum((x - x_mean) ** 2 for x in x_values)
    y_denominator = sum((y - y_mean) ** 2 for y in y_values)

    denominator = math.sqrt(x_denominator * y_denominator)

    if denominator == 0:
        return None

    return round(numerator / denominator, 4)


def analyze_dataset(input_path):
    with open(input_path, "r", newline="", encoding="utf-8-sig") as file:
        rows = list(csv.DictReader(file))

    if not rows:
        raise ValueError("The input CSV contains no records.")

    required = {"recorded_at", *FEATURES}
    missing = required - set(rows[0].keys())

    if missing:
        raise ValueError(
            f"Missing required CSV columns: {', '.join(sorted(missing))}"
        )

    # Sampling interval analysis
    timestamps = []

    for row in rows:
        try:
            timestamps.append(datetime.fromisoformat(row["recorded_at"]))
        except (TypeError, ValueError):
            continue

    timestamps.sort()

    intervals = [
        (later - earlier).total_seconds()
        for earlier, later in zip(timestamps, timestamps[1:])
    ]

    positive_intervals = [value for value in intervals if value > 0]

    sampling = {
        "records": len(rows),
        "valid_timestamps": len(timestamps),
        "invalid_timestamps": len(rows) - len(timestamps),
        "duplicate_timestamps": len(intervals) - len(positive_intervals),
        "median_interval_seconds": (
            round(median(positive_intervals), 2)
            if positive_intervals else None
        ),
        "minimum_interval_seconds": (
            min(positive_intervals) if positive_intervals else None
        ),
        "maximum_interval_seconds": (
            max(positive_intervals) if positive_intervals else None
        ),
        "p90_interval_seconds": (
            round(percentile(positive_intervals, 0.90), 2)
            if positive_intervals else None
        ),
    }

    # Feature distributions: only observations marked usable are included.
    distributions = {}
    usable_values = {}

    for feature in FEATURES:
        usable_column = f"{feature}_usable"
        values = []

        for row in rows:
            if usable_column not in row:
                raise ValueError(
                    f"Missing quality column: {usable_column}"
                )

            if not parse_bool(row[usable_column]):
                continue

            number = parse_number(row.get(feature))

            if number is not None:
                values.append(number)

        usable_values[feature] = values

        distributions[feature] = {
            "usable_count": len(values),
            "excluded_count": len(rows) - len(values),
            "minimum": min(values) if values else None,
            "maximum": max(values) if values else None,
            "mean": round(mean(values), 4) if values else None,
            "median": round(median(values), 4) if values else None,
            "standard_deviation": (
                round(
                    math.sqrt(
                        sum((value - mean(values)) ** 2 for value in values)
                        / (len(values) - 1)
                    ),
                    4,
                )
                if len(values) > 1 else None
            ),
            "unique_values": len(set(values)),
        }

    # Pairwise correlations for continuous environmental features only.
    correlations = {}

    for i, first in enumerate(CONTINUOUS_FEATURES):
        for second in CONTINUOUS_FEATURES[i + 1:]:
            paired_x = []
            paired_y = []

            for row in rows:
                if not (
                    parse_bool(row[f"{first}_usable"])
                    and parse_bool(row[f"{second}_usable"])
                ):
                    continue

                x = parse_number(row.get(first))
                y = parse_number(row.get(second))

                if x is not None and y is not None:
                    paired_x.append(x)
                    paired_y.append(y)

            correlations[f"{first}__{second}"] = {
                "paired_observations": len(paired_x),
                "pearson_r": calculate_correlation(paired_x, paired_y),
            }

    report = {
        "total_records": len(rows),
        "sampling_analysis": sampling,
        "feature_distributions": distributions,
        "continuous_feature_correlations": correlations,
        "methodology": {
            "distribution_rule": (
                "Only values marked usable in the quality-assessed CSV "
                "are included."
            ),
            "correlation_rule": (
                "Pearson correlation calculated pairwise using usable "
                "observations. At least five pairs are required."
            ),
            "correlation_scope": (
                "Continuous environmental features only. Correlation "
                "does not establish causation."
            ),
            "limitations": (
                "This analysis does not train a model, create labels, "
                "or establish plant health or growth."
            ),
        },
    }

    return report


def run_analysis(project_root=PROJECT_ROOT):
    input_path = (
        Path(project_root)
        / "data"
        / "ml"
        / "environmental_features_quality_assessed.csv"
    )

    output_path = (
        Path(project_root)
        / "data"
        / "ml"
        / "ml_readiness_report.json"
    )

    if not input_path.exists():
        raise FileNotFoundError(
            f"Input file not found: {input_path}"
        )

    report = analyze_dataset(input_path)

    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "w", encoding="utf-8") as file:
        json.dump(report, file, indent=4)

    print("\nML READINESS ANALYSIS COMPLETE")
    print("--------------------------------")

    print(f"Total records: {report['total_records']}")

    sampling = report["sampling_analysis"]
    print(
        "Median sampling interval: "
        f"{sampling['median_interval_seconds']} seconds"
    )
    print(
        "Maximum sampling gap: "
        f"{sampling['maximum_interval_seconds']} seconds"
    )

    print("\nFeature distributions:")

    for feature, stats in report["feature_distributions"].items():
        print(
            f"{feature}: {stats['usable_count']} usable observations, "
            f"{stats['unique_values']} unique values"
        )

    print(f"\nReport saved: {output_path}")


if __name__ == "__main__":
    run_analysis()
