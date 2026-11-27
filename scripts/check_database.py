
"""Inspect stored greenhouse records."""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from greenhouse.db.database import Database


def main():
    database = Database(PROJECT_ROOT / "data" / "greenhouse.db")

    if not database.health_check():
        print("[ERROR] Database health check failed.")
        raise SystemExit(1)

    records = database.get_recent_records(limit=5)

    print("\nSmart Greenhouse AI - Database Check")
    print("=" * 42)
    print(f"Database healthy: Yes")
    print(f"Recent records retrieved: {len(records)}")

    if not records:
        print("No records found.")
        return

    for record in records:
        print(
            f"Entry {record['entry_id']} | "
            f"Time: {record['recorded_at']} | "
            f"Soil: {record['soil_moisture_pct']}% | "
            f"Temp: {record['temperature_c']} C | "
            f"Humidity: {record['humidity_pct']}% | "
            f"Pump: {record['pump_state']}"
        )

    print("\n[OK] Database inspection completed.")


if __name__ == "__main__":
    main()
