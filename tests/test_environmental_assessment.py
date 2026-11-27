import unittest

from greenhouse.environmental_assessment import (
    assess_environment,
    assess_feature,
)


class EnvironmentalAssessmentTests(unittest.TestCase):

    def setUp(self):
        self.thresholds = {
            "soil_moisture_pct": {"min": 30, "max": 70},
            "temperature_c": {"min": 18, "max": 28},
            "humidity_pct": {"min": 40, "max": 80},
            "light_raw": {"min": 500, "max": 3000},
        }

    def test_reading_within_configured_range(self):
        result = assess_feature(
            "temperature_c",
            24,
            self.thresholds,
        )

        self.assertEqual(
            result["status"],
            "within_configured_range",
        )

    def test_reading_below_configured_range(self):
        result = assess_feature(
            "soil_moisture_pct",
            20,
            self.thresholds,
        )

        self.assertEqual(
            result["status"],
            "below_configured_range",
        )

    def test_reading_above_configured_range(self):
        result = assess_feature(
            "temperature_c",
            35,
            self.thresholds,
        )

        self.assertEqual(
            result["status"],
            "above_configured_range",
        )

    def test_unconfigured_range_is_not_guessed(self):
        result = assess_feature(
            "temperature_c",
            24,
        )

        self.assertEqual(
            result["status"],
            "range_not_configured",
        )

    def test_missing_reading(self):
        result = assess_feature(
            "humidity_pct",
            None,
            self.thresholds,
        )

        self.assertEqual(
            result["status"],
            "missing_or_invalid",
        )

    def test_sensor_value_out_of_bounds(self):
        result = assess_feature(
            "soil_moisture_pct",
            120,
            self.thresholds,
        )

        self.assertEqual(
            result["status"],
            "sensor_value_out_of_bounds",
        )

    def test_zero_soil_moisture_is_valid_sensor_value(self):
        result = assess_feature(
            "soil_moisture_pct",
            0,
            self.thresholds,
        )

        self.assertEqual(
            result["status"],
            "below_configured_range",
        )

    def test_zero_light_is_not_automatically_invalid(self):
        result = assess_feature(
            "light_raw",
            0,
            self.thresholds,
        )

        self.assertEqual(
            result["status"],
            "below_configured_range",
        )

    def test_rain_detected(self):
        result = assess_feature("rain_status", 1)

        self.assertEqual(result["status"], "rain_detected")

    def test_no_rain_detected(self):
        result = assess_feature("rain_status", 0)

        self.assertEqual(result["status"], "no_rain_detected")

    def test_pump_on(self):
        result = assess_feature("pump_state", 1)

        self.assertEqual(result["status"], "pump_on")

    def test_pump_off(self):
        result = assess_feature("pump_state", 0)

        self.assertEqual(result["status"], "pump_off")

    def test_invalid_binary_value(self):
        result = assess_feature("rain_status", 2)

        self.assertEqual(result["status"], "invalid_binary_value")

    def test_invalid_threshold_order(self):
        with self.assertRaises(ValueError):
            assess_feature(
                "temperature_c",
                24,
                {"temperature_c": {"min": 30, "max": 20}},
            )

    def test_threshold_outside_sensor_limits(self):
        with self.assertRaises(ValueError):
            assess_feature(
                "soil_moisture_pct",
                50,
                {"soil_moisture_pct": {"min": -10, "max": 70}},
            )

    def test_overall_status_with_no_thresholds(self):
        result = assess_environment({
            "soil_moisture_pct": 50,
        })

        self.assertEqual(
            result["overall_status"],
            "insufficient_configuration",
        )

    def test_overall_status_needs_attention(self):
        result = assess_environment(
            {
                "soil_moisture_pct": 20,
                "temperature_c": 24,
                "humidity_pct": 60,
                "light_raw": 1000,
            },
            self.thresholds,
        )

        self.assertEqual(
            result["overall_status"],
            "needs_attention",
        )

    def test_overall_status_within_ranges(self):
        result = assess_environment(
            {
                "soil_moisture_pct": 50,
                "temperature_c": 24,
                "humidity_pct": 60,
                "light_raw": 1000,
                "rain_status": 0,
                "pump_state": 0,
            },
            self.thresholds,
        )

        self.assertEqual(
            result["overall_status"],
            "within_configured_ranges",
        )

    def test_plant_health_is_never_claimed(self):
        result = assess_environment(
            {"temperature_c": 24},
            {"temperature_c": {"min": 18, "max": 28}},
        )

        self.assertFalse(
            result["context"]["plant_health_confirmed"]
        )

    def test_unsupported_threshold_feature(self):
        with self.assertRaises(ValueError):
            assess_environment(
                {"rain_status": 0},
                {"rain_status": {"min": 0, "max": 1}},
            )

    def test_unsupported_sensor_feature(self):
        with self.assertRaises(ValueError):
            assess_feature("soil_raw", 2000)


if __name__ == "__main__":
    unittest.main()