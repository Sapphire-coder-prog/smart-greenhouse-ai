
import csv
import tempfile
import unittest
from pathlib import Path

from scripts.analyze_ml_readiness import (
    analyze_dataset,
    calculate_correlation,
    percentile,
)


class MLReadinessTests(unittest.TestCase):

    def test_perfect_positive_correlation(self):
        self.assertEqual(
            calculate_correlation(
                [1, 2, 3, 4, 5],
                [2, 4, 6, 8, 10],
            ),
            1.0,
        )

    def test_perfect_negative_correlation(self):
        self.assertEqual(
            calculate_correlation(
                [1, 2, 3, 4, 5],
                [10, 8, 6, 4, 2],
            ),
            -1.0,
        )

    def test_insufficient_correlation_data(self):
        self.assertIsNone(
            calculate_correlation([1, 2, 3], [2, 4, 6])
        )

    def test_constant_values_have_no_correlation(self):
        self.assertIsNone(
            calculate_correlation([2, 2, 2, 2, 2], [1, 2, 3, 4, 5])
        )

    def test_percentile(self):
        self.assertEqual(percentile([1, 2, 3, 4, 5], 0.5), 3)

    def test_empty_percentile(self):
        self.assertIsNone(percentile([], 0.5))

    def test_analysis_excludes_unusable_values(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.csv"

            fields = [
                "recorded_at",
                "soil_moisture_pct",
                "soil_moisture_pct_usable",
                "temperature_c",
                "temperature_c_usable",
                "humidity_pct",
                "humidity_pct_usable",
                "light_raw",
                "light_raw_usable",
                "rain_status",
                "rain_status_usable",
                "pump_state",
                "pump_state_usable",
            ]

            rows = []

            for i in range(6):
                rows.append({
                    "recorded_at": f"2026-11-20T10:0{i}:00+00:00",
                    "soil_moisture_pct": str(i * 10),
                    "soil_moisture_pct_usable": "True",
                    "temperature_c": str(i + 10),
                    "temperature_c_usable": (
                        "False" if i == 0 else "True"
                    ),
                    "humidity_pct": str(i + 30),
                    "humidity_pct_usable": "True",
                    "light_raw": str(i * 100),
                    "light_raw_usable": "True",
                    "rain_status": str(i % 2),
                    "rain_status_usable": "True",
                    "pump_state": str(i % 2),
                    "pump_state_usable": "True",
                })

            with open(path, "w", newline="", encoding="utf-8") as file:
                writer = csv.DictWriter(file, fieldnames=fields)
                writer.writeheader()
                writer.writerows(rows)

            report = analyze_dataset(path)

            self.assertEqual(report["total_records"], 6)
            self.assertEqual(
                report["feature_distributions"]["temperature_c"][
                    "usable_count"
                ],
                5,
            )
            self.assertEqual(
                report["sampling_analysis"]["median_interval_seconds"],
                60,
            )

    def test_empty_csv_raises_error(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "empty.csv"
            path.write_text("recorded_at\n", encoding="utf-8")

            with self.assertRaises(ValueError):
                analyze_dataset(path)


if __name__ == "__main__":
    unittest.main()
