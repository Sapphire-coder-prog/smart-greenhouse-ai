
"""Load greenhouse data for the dashboard."""

from pathlib import Path

from greenhouse.db.database import Database
from greenhouse.analytics import summarize_records


def load_dashboard_data(project_root: Path):
    database = Database(
        project_root / "data" / "greenhouse.db"
    )

    if not database.health_check():
        raise RuntimeError("Greenhouse database is unavailable.")

    records = database.get_recent_records(limit=1000)
    summary = summarize_records(records)

    return records, summary


def find_suspicious_readings(records):
    """Flag zero readings for review, without declaring sensor failure."""

    warnings = []

    for record in records:
        for field in ("temperature_c", "humidity_pct"):
            if record.get(field) == 0:
                warnings.append({
                    "entry_id": record["entry_id"],
                    "field": field,
                    "value": 0,
                    "message": (
                        "Zero reading requires sensor/data verification."
                    ),
                })

    return warnings
