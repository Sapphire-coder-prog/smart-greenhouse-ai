
"""Fetch ThingSpeak data, normalize it, and store it in SQLite."""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from greenhouse.common.settings import load_settings
from greenhouse.db.database import Database
from greenhouse.ingestion.service import IngestionService


def run_sync(
    project_root: Path = PROJECT_ROOT,
    results: int = 100,
    assignment_history: list[dict] | tuple[dict, ...] | None = None,
):
    """Fetch recent readings and store them with timestamp-based plant IDs."""
    settings = load_settings(project_root)

    database = Database(
        project_root / "data" / "greenhouse.db"
    )
    database.initialize()

    from greenhouse.ingestion.thingspeak_client import ThingSpeakClient

    client = ThingSpeakClient(settings.thingspeak)

    service = IngestionService(
        client=client,
        mapping=settings.mapping,
        database=database,
    )

    return service.ingest_recent(
        results=results,
        assignment_history=assignment_history,
    )


def main():
    print("\nSmart Greenhouse Microclimate Monitor - Data Sync")
    print("=" * 48)

    try:
        result = run_sync()

        print(f"\nEntries fetched: {len(result.raw_entries)}")
        print(f"Records normalized: {len(result.records)}")
        print(f"New records saved: {result.saved_count}")

        invalid = sum(
            not record.quality.is_valid
            for record in result.records
        )
        incomplete = sum(
            not record.quality.is_complete
            for record in result.records
        )

        print(f"Records with invalid readings: {invalid}")
        print(f"Records with missing readings: {incomplete}")
        print("\n[OK] Sync completed.")

    except Exception as exc:
        print(f"\n[ERROR] Sync failed: {exc}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
