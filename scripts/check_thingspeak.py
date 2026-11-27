
"""Check the live ThingSpeak connection and recent data freshness."""

from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from greenhouse.common.errors import ConfigError
from greenhouse.common.settings import load_settings
from greenhouse.ingestion.thingspeak_client import (
    ThingSpeakClient,
    ThingSpeakError,
)


def main() -> int:
    print("Checking recent ThingSpeak data...")
    print()

    try:
        settings = load_settings(PROJECT_ROOT)
        client = ThingSpeakClient(settings.thingspeak)

        print("[INFO] Requesting the 10 most recent entries...")
        entries = client.get_recent_entries(results=10)

        if not entries:
            print("[WARNING] No entries were returned.")
            return 1

        print(f"[OK] Retrieved {len(entries)} entries.")
        print()
        print("Recent entries (oldest to newest)")
        print("-" * 105)

        for entry in entries:
            timestamp = entry.get("created_at")
            entry_id = entry.get("entry_id")

            print(
                f"ID: {str(entry_id):<8} "
                f"Time: {str(timestamp):<25} "
                f"Soil: {str(entry.get('field1')):<8} "
                f"Temp: {str(entry.get('field2')):<10} "
                f"Humidity: {str(entry.get('field3')):<10} "
                f"Light: {str(entry.get('field4')):<8} "
                f"Rain: {str(entry.get('field5')):<5} "
                f"Pump: {str(entry.get('field6'))}"
            )

        print("-" * 105)

        timestamps = [
            datetime.fromisoformat(
                entry["created_at"].replace("Z", "+00:00")
            )
            for entry in entries
        ]

        if len(timestamps) >= 2:
            intervals = [
                (timestamps[i] - timestamps[i - 1]).total_seconds()
                for i in range(1, len(timestamps))
            ]

            print()
            print("Upload interval analysis")
            print(f"  Oldest entry : {timestamps[0].isoformat()}")
            print(f"  Newest entry : {timestamps[-1].isoformat()}")
            print(f"  Average gap  : {sum(intervals) / len(intervals):.1f} seconds")
            print(f"  Smallest gap : {min(intervals):.1f} seconds")
            print(f"  Largest gap  : {max(intervals):.1f} seconds")

        print()
        print("[OK] Recent data inspection completed.")
        return 0

    except ConfigError as error:
        print("[CONFIGURATION ERROR]")
        print(error)
        return 1

    except ThingSpeakError as error:
        print("[THINGSPEAK ERROR]")
        print(error)
        return 1


if __name__ == "__main__":
    sys.exit(main())
