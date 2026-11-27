
"""Run an exploratory greenhouse environmental anomaly experiment.

This is unsupervised anomaly detection, not plant-health diagnosis.
Original database and input CSV files are never modified.
"""

import csv
import json
import math
from datetime import datetime
from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import IsolationForest


PROJECT_ROOT = Path(__file__).resolve().parents[1]

FEATURES = [
    "soil_moisture_pct",
    "temperature_c",
    "humidity_pct",
    "light_raw",
]

RANDOM_STATE = 42
N_ESTIMATORS = 200
CONTAMINATION_LEVELS = (0.03, 0.05, 0.10)
DEFAULT_CONTAMINATION = 0.05


def parse_bool(value):
    """Parse a CSV boolean value strictly."""
    return str(value).strip().lower() in {"true", "1", "yes"}


def parse_number(value):
    """Return a finite float, or None."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None

    return number if math.isfinite(number) else None


def load_training_data(input_path):
    """Load only rows with all four features marked usable."""
    input_path = Path(input_path)

    if not input_path.exists():
        raise FileNotFoundError(f"Input file not found: {input_path}")

    with input_path.open(
        "r",
        newline="",
        encoding="utf-8-sig",
    ) as file:
        reader = csv.DictReader(file)
        rows = list(reader)
        columns = set(reader.fieldnames or [])

    required = {
        "entry_id",
        "recorded_at",
        *FEATURES,
        *(f"{feature}_usable" for feature in FEATURES),
    }

    missing = required - columns

    if missing:
        raise ValueError(
            "Missing required CSV columns: "
            + ", ".join(sorted(missing))
        )

    selected = []
    excluded_count = 0
    seen_ids = set()

    for row in rows:
        entry_id = str(row.get("entry_id", "")).strip()

        if not entry_id or entry_id in seen_ids:
            excluded_count += 1
            continue

        try:
            datetime.fromisoformat(row["recorded_at"])
        except (TypeError, ValueError):
            excluded_count += 1
            continue

        values = {}

        for feature in FEATURES:
            if not parse_bool(row[f"{feature}_usable"]):
                break

            number = parse_number(row.get(feature))

            if number is None:
                break

            values[feature] = number

        if len(values) != len(FEATURES):
            excluded_count += 1
            continue

        seen_ids.add(entry_id)

        selected.append({
            "entry_id": entry_id,
            "recorded_at": row["recorded_at"],
            "values": values,
        })

    if len(selected) < 10:
        raise ValueError(
            "At least 10 complete observations are required "
            "for this exploratory experiment. "
            f"Found: {len(selected)}."
        )

    selected.sort(key=lambda item: item["recorded_at"])

    matrix = np.array(
        [
            [item["values"][feature] for feature in FEATURES]
            for item in selected
        ],
        dtype=float,
    )

    return selected, matrix, excluded_count, len(rows)


def iqr_baseline_flags(matrix):
    """Flag rows outside 1.5-IQR fences for any feature."""
    flags = np.zeros(len(matrix), dtype=bool)
    feature_details = {}

    for index, feature in enumerate(FEATURES):
        values = matrix[:, index]

        q1, q3 = np.percentile(values, [25, 75])
        iqr = q3 - q1

        lower = q1 - 1.5 * iqr
        upper = q3 + 1.5 * iqr

        feature_flags = (values < lower) | (values > upper)
        flags |= feature_flags

        feature_details[feature] = {
            "q1": float(q1),
            "q3": float(q3),
            "iqr": float(iqr),
            "lower_fence": float(lower),
            "upper_fence": float(upper),
            "flagged_count": int(feature_flags.sum()),
        }

    return flags, feature_details


def train_model(matrix, contamination=DEFAULT_CONTAMINATION):
    """Train a reproducible Isolation Forest model."""
    if not 0 < contamination <= 0.5:
        raise ValueError("Contamination must be greater than 0 and <= 0.5.")

    model = IsolationForest(
        n_estimators=N_ESTIMATORS,
        contamination=contamination,
        random_state=RANDOM_STATE,
    )

    model.fit(matrix)

    predictions = model.predict(matrix)
    scores = model.score_samples(matrix)

    # Isolation Forest uses -1 for anomalies and 1 for inliers.
    anomaly_flags = predictions == -1

    return model, anomaly_flags, scores


def run_experiment(
    project_root=PROJECT_ROOT,
    contamination=DEFAULT_CONTAMINATION,
):
    """Run the experiment and save separate output artifacts."""
    project_root = Path(project_root)

    input_path = (
        project_root
        / "data"
        / "ml"
        / "environmental_features_quality_assessed.csv"
    )

    output_dir = project_root / "data" / "ml"
    output_dir.mkdir(parents=True, exist_ok=True)

    model_path = output_dir / "isolation_forest_model.joblib"
    predictions_path = output_dir / "anomaly_predictions.csv"
    report_path = output_dir / "anomaly_experiment_report.json"

    observations, matrix, excluded_count, total_count = (
        load_training_data(input_path)
    )

    model, model_flags, scores = train_model(
        matrix,
        contamination=contamination,
    )

    baseline_flags, baseline_details = iqr_baseline_flags(matrix)

    # Sensitivity analysis: how many records are flagged when the
    # assumed anomaly proportion changes?
    sensitivity = {}

    for level in CONTAMINATION_LEVELS:
        _, flags, _ = train_model(matrix, contamination=level)

        sensitivity[str(level)] = {
            "assumed_contamination": level,
            "flagged_count": int(flags.sum()),
            "flagged_entry_ids": [
                observations[i]["entry_id"]
                for i in np.flatnonzero(flags)
            ],
        }

    model_ids = {
        observations[i]["entry_id"]
        for i in np.flatnonzero(model_flags)
    }

    baseline_ids = {
        observations[i]["entry_id"]
        for i in np.flatnonzero(baseline_flags)
    }

    overlap = model_ids & baseline_ids
    union = model_ids | baseline_ids

    # Persist the fitted model and its feature metadata.
    joblib.dump(
        {
            "model": model,
            "features": FEATURES,
            "contamination": contamination,
            "random_state": RANDOM_STATE,
            "training_observations": len(observations),
        },
        model_path,
    )

    # Save individual predictions without changing the source CSV.
    with predictions_path.open(
        "w",
        newline="",
        encoding="utf-8",
    ) as file:
        fieldnames = [
            "entry_id",
            "recorded_at",
            *FEATURES,
            "isolation_forest_anomaly",
            "anomaly_score",
            "iqr_baseline_anomaly",
            "model_baseline_agreement",
        ]

        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()

        for index, observation in enumerate(observations):
            writer.writerow({
                "entry_id": observation["entry_id"],
                "recorded_at": observation["recorded_at"],
                **observation["values"],
                "isolation_forest_anomaly": bool(model_flags[index]),
                "anomaly_score": round(float(scores[index]), 6),
                "iqr_baseline_anomaly": bool(baseline_flags[index]),
                "model_baseline_agreement": (
                    bool(model_flags[index]) == bool(baseline_flags[index])
                ),
            })

    report = {
        "experiment": "exploratory_environmental_anomaly_detection",
        "algorithm": "IsolationForest",
        "total_source_records": total_count,
        "excluded_records": excluded_count,
        "training_observations": len(observations),
        "features": FEATURES,
        "model_configuration": {
            "n_estimators": N_ESTIMATORS,
            "contamination": contamination,
            "random_state": RANDOM_STATE,
        },
        "isolation_forest": {
            "flagged_count": int(model_flags.sum()),
            "flagged_entry_ids": sorted(model_ids),
        },
        "iqr_baseline": {
            "method": "1.5 times the interquartile range",
            "flagged_count": int(baseline_flags.sum()),
            "flagged_entry_ids": sorted(baseline_ids),
            "feature_details": baseline_details,
        },
        "comparison": {
            "overlap_count": len(overlap),
            "overlap_entry_ids": sorted(overlap),
            "union_count": len(union),
            "jaccard_similarity": (
                round(len(overlap) / len(union), 4)
                if union else 1.0
            ),
        },
        "sensitivity_analysis": sensitivity,
        "interpretation": {
            "meaning": (
                "A flagged observation is unusual relative to this "
                "small dataset under the selected method."
            ),
            "not_established": [
                "Plant disease",
                "Plant health",
                "Sensor failure",
                "Future environmental conditions",
                "Plant growth",
            ],
            "evaluation_warning": (
                "No ground-truth anomaly labels are available. "
                "Flag counts and baseline agreement are descriptive, "
                "not accuracy or predictive-performance metrics."
            ),
        },
        "limitations": [
            "Only a small number of complete observations are available.",
            "Observations cover a short and discontinuous time period.",
            "The model has no verified normal/anomalous labels.",
            "The model describes this dataset and is not yet validated "
            "for deployment or future sensor readings.",
        ],
    }

    with report_path.open("w", encoding="utf-8") as file:
        json.dump(report, file, indent=4)

    print("\nANOMALY DETECTION EXPERIMENT COMPLETE")
    print("-------------------------------------")
    print(f"Source records: {total_count}")
    print(f"Excluded records: {excluded_count}")
    print(f"Training observations: {len(observations)}")
    print(f"Isolation Forest flags: {int(model_flags.sum())}")
    print(f"IQR baseline flags: {int(baseline_flags.sum())}")
    print(f"Agreement: {len(overlap)} shared flagged records")
    print(f"\nModel: {model_path}")
    print(f"Predictions: {predictions_path}")
    print(f"Report: {report_path}")

    return report


if __name__ == "__main__":
    run_experiment()
