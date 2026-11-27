
"""Apply the existing Isolation Forest model to newly synced records."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import joblib
import numpy as np


FEATURES = [
    "soil_moisture_pct",
    "temperature_c",
    "humidity_pct",
    "light_raw",
]

FEATURE_RULES = {
    "soil_moisture_pct": (0, 100, "review"),
    "temperature_c": (-10, 60, "exclude"),
    "humidity_pct": (0, 100, "exclude"),
    "light_raw": (0, 4095, "review"),
}


def feature_is_usable(feature: str, value: Any) -> bool:
    """Apply the same feature-level rules as data-quality assessment."""
    if isinstance(value, bool) or value is None:
        return False

    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return False

    if not math.isfinite(number):
        return False

    minimum, maximum, zero_policy = FEATURE_RULES[feature]

    if number < minimum or number > maximum:
        return False

    if number == 0 and zero_policy == "exclude":
        return False

    return True


def model_version(bundle: dict) -> str:
    """Build a readable identifier for the currently loaded model."""
    return (
        "isolation-forest"
        f"-n{bundle.get('training_observations', 'unknown')}"
        f"-r{bundle.get('random_state', 'unknown')}"
        f"-c{bundle.get('contamination', 'unknown')}"
    )


def run_anomaly_inference(
    project_root: str | Path,
    entry_ids: tuple[int, ...],
) -> dict[str, Any]:
    """Predict only on new, eligible records and persist results."""

    from greenhouse.db.database import Database

    project_root = Path(project_root)

    database = Database(
        project_root / "data" / "greenhouse.db"
    )
    database.initialize()

    summary = {
        "requested": len(entry_ids),
        "predicted": 0,
        "flagged": 0,
        "skipped": 0,
        "already_predicted": 0,
        "model_version": None,
    }

    if not entry_ids:
        return summary

    existing_ids = database.get_existing_prediction_ids(entry_ids)
    summary["already_predicted"] = len(existing_ids)

    model_path = (
        project_root
        / "data"
        / "ml"
        / "isolation_forest_model.joblib"
    )

    if not model_path.exists():
        raise FileNotFoundError(
            f"Trained anomaly model not found: {model_path}"
        )

    bundle = joblib.load(model_path)

    if not isinstance(bundle, dict):
        raise ValueError("Unexpected anomaly model artifact format.")

    if bundle.get("features") != FEATURES:
        raise ValueError(
            "Model feature order does not match the inference pipeline."
        )

    model = bundle.get("model")

    if model is None or not hasattr(model, "predict"):
        raise ValueError("The model artifact has no usable prediction model.")

    version = model_version(bundle)
    summary["model_version"] = version

    eligible_records = []
    skipped = 0

    for entry_id in entry_ids:
        if entry_id in existing_ids:
            continue

        record = database.get_record(entry_id)

        if record is None:
            skipped += 1
            continue

        values = {
            feature: record.get(feature)
            for feature in FEATURES
        }

        if not all(
            feature_is_usable(feature, values[feature])
            for feature in FEATURES
        ):
            skipped += 1
            continue

        eligible_records.append({
            "entry_id": entry_id,
            "values": values,
        })

    summary["skipped"] = skipped

    if not eligible_records:
        return summary

    matrix = np.asarray(
        [
            [
                float(item["values"][feature])
                for feature in FEATURES
            ]
            for item in eligible_records
        ],
        dtype=float,
    )

    predictions = model.predict(matrix)
    scores = model.score_samples(matrix)

    prediction_rows = []

    for index, item in enumerate(eligible_records):
        prediction_rows.append({
            "entry_id": item["entry_id"],
            "model_version": version,
            "algorithm": "IsolationForest",
            "is_anomaly": int(predictions[index]) == -1,
            "anomaly_score": float(scores[index]),
        })

    saved_count = database.save_anomaly_predictions(
        tuple(prediction_rows)
    )

    summary["predicted"] = saved_count
    summary["flagged"] = sum(
        1
        for row in prediction_rows
        if row["is_anomaly"]
    ) if saved_count else 0

    return summary
