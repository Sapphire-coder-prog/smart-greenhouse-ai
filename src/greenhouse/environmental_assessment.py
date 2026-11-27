
"""Transparent, configurable environmental condition assessment."""

import math


SENSOR_LIMITS = {
    "soil_moisture_pct": (0, 100),
    "temperature_c": (-10, 60),
    "humidity_pct": (0, 100),
    "light_raw": (0, 4095),
    "rain_status": (0, 1),
    "pump_state": (0, 1),
}

CONTINUOUS_FEATURES = (
    "soil_moisture_pct",
    "temperature_c",
    "humidity_pct",
    "light_raw",
)

BINARY_FEATURES = ("rain_status", "pump_state")


def _parse_value(value):
    """Return a finite numeric value or None."""
    if value is None or isinstance(value, bool):
        return None

    try:
        number = float(value)
    except (TypeError, ValueError):
        return None

    return number if math.isfinite(number) else None


def _validate_threshold(feature, threshold):
    """Validate a configured minimum and maximum."""
    if not isinstance(threshold, dict):
        raise ValueError(f"Invalid threshold configuration: {feature}")

    minimum = _parse_value(threshold.get("min"))
    maximum = _parse_value(threshold.get("max"))

    if minimum is None or maximum is None:
        raise ValueError(
            f"{feature} requires numeric 'min' and 'max' thresholds."
        )

    physical_min, physical_max = SENSOR_LIMITS[feature]

    if minimum > maximum:
        raise ValueError(
            f"{feature}: minimum cannot exceed maximum."
        )

    if minimum < physical_min or maximum > physical_max:
        raise ValueError(
            f"{feature}: thresholds exceed the sensor's accepted range."
        )

    return minimum, maximum


def assess_feature(feature, value, thresholds=None):
    """Assess one sensor reading without inferring plant health."""

    if feature not in SENSOR_LIMITS:
        raise ValueError(f"Unsupported sensor feature: {feature}")

    parsed = _parse_value(value)

    if parsed is None:
        return {
            "value": value,
            "status": "missing_or_invalid",
            "message": "No usable numeric reading is available.",
        }

    physical_min, physical_max = SENSOR_LIMITS[feature]

    # Validate binary sensor readings.
    if feature in BINARY_FEATURES:
        if parsed not in (0, 1):
            return {
                "value": parsed,
                "status": "invalid_binary_value",
                "message": "Binary sensor value must be 0 or 1.",
            }

        if feature == "rain_status":
            status = (
                "rain_detected"
                if parsed == 1
                else "no_rain_detected"
            )
            message = (
                "Rain sensor reports rain."
                if parsed == 1
                else "Rain sensor does not report rain."
            )
        else:
            status = "pump_on" if parsed == 1 else "pump_off"
            message = (
                "Pump is reported as ON."
                if parsed == 1
                else "Pump is reported as OFF."
            )

        return {
            "value": int(parsed),
            "status": status,
            "message": message,
        }

    # Validate continuous sensor readings against physical limits.
    if not physical_min <= parsed <= physical_max:
        return {
            "value": parsed,
            "status": "sensor_value_out_of_bounds",
            "message": (
                f"Reading is outside the accepted sensor range "
                f"({physical_min} to {physical_max})."
            ),
        }

    # No plant-specific target range has been supplied.
    if thresholds is None or feature not in thresholds:
        return {
            "value": parsed,
            "status": "range_not_configured",
            "message": (
                "Reading is within physical sensor limits, "
                "but no plant-specific target range is configured."
            ),
        }

    minimum, maximum = _validate_threshold(
        feature,
        thresholds[feature],
    )

    if parsed < minimum:
        status = "below_configured_range"
        message = (
            f"Reading is below the configured minimum of {minimum}."
        )

    elif parsed > maximum:
        status = "above_configured_range"
        message = (
            f"Reading is above the configured maximum of {maximum}."
        )

    else:
        status = "within_configured_range"
        message = "Reading is within the configured target range."

    return {
        "value": parsed,
        "status": status,
        "configured_range": {
            "min": minimum,
            "max": maximum,
        },
        "message": message,
    }


def assess_environment(readings, thresholds=None):
    """
    Assess environmental readings against explicitly supplied ranges.

    thresholds example:
    {
        "soil_moisture_pct": {"min": 30, "max": 70},
        "temperature_c": {"min": 18, "max": 28}
    }

    Example ranges above are illustrative only, not recommended
    universal plant thresholds.
    """

    if not isinstance(readings, dict):
        raise ValueError("Readings must be supplied as a dictionary.")

    if thresholds is None:
        thresholds = {}

    if not isinstance(thresholds, dict):
        raise ValueError("Thresholds must be supplied as a dictionary.")

    unsupported = set(thresholds) - set(CONTINUOUS_FEATURES)

    if unsupported:
        raise ValueError(
            "Thresholds are not supported for: "
            + ", ".join(sorted(unsupported))
        )

    # Validate every configured range before assessing readings.
    for feature, threshold in thresholds.items():
        _validate_threshold(feature, threshold)

    results = {}

    for feature in CONTINUOUS_FEATURES + BINARY_FEATURES:
        results[feature] = assess_feature(
            feature,
            readings.get(feature),
            thresholds,
        )

    configured_results = [
        results[feature]
        for feature in thresholds
    ]

    if not configured_results:
        overall_status = "insufficient_configuration"

    elif any(
        result["status"] in {
            "below_configured_range",
            "above_configured_range",
            "sensor_value_out_of_bounds",
            "missing_or_invalid",
        }
        for result in configured_results
    ):
        overall_status = "needs_attention"

    elif any(
        result["status"] == "missing_or_invalid"
        for result in results.values()
    ):
        overall_status = "incomplete_data"

    else:
        overall_status = "within_configured_ranges"

    return {
        "overall_status": overall_status,
        "configured_features": list(thresholds.keys()),
        "features": results,
        "context": {
            "assessment_type": "rule_based_environmental_assessment",
            "plant_health_confirmed": False,
            "growth_prediction_performed": False,
            "thresholds_are_plant_specific": True,
        },
    }
