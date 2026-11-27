
"""Generate analytics from stored greenhouse data."""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from greenhouse.analytics import summarize_records
from greenhouse.db.database import Database


def main():
    database = Database(PROJECT_ROOT / "data" / "greenhouse.db")

    if not database.health_check():
        print("[ERROR] Database unavailable.")
        raise SystemExit(1)

    records = database.get_recent_records(limit=1000)
    summary = summarize_records(records)

    print("\nSMART GREENHOUSE AI - ANALYTICS")
    print("=" * 45)

    print(f"Total records: {summary['record_count']}")
    print(f"Valid records: {summary['valid_record_count']}")
    print(f"Incomplete records: {summary['incomplete_record_count']}")
    print(f"Pump ON records: {summary['pump_on_count']}")

    print("\nSENSOR STATISTICS")
    print("-" * 45)

    labels = {
        "soil_moisture_pct": "Soil moisture (%)",
        "temperature_c": "Temperature (C)",
        "humidity_pct": "Humidity (%)",
        "light_raw": "Light ADC (raw)",
    }

    for field, stats in summary["sensors"].items():
        print(f"\n{labels[field]}")
        print(f"  Samples: {stats['count']}")
        print(f"  Average: {stats['average']}")
        print(f"  Minimum: {stats['minimum']}")
        print(f"  Maximum: {stats['maximum']}")

    print("\nDATA TIME RANGE")
    print(f"First: {summary['first_recorded_at']}")
    print(f"Last:  {summary['last_recorded_at']}")

    print("\n[OK] Analytics completed.")


if __name__ == "__main__":
    main()
