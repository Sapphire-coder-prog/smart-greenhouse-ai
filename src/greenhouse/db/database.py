
"""SQLite database setup and sensor record and prediction storage."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

from greenhouse.processing.normalizer import NormalizedRecord


SCHEMA = """
CREATE TABLE IF NOT EXISTS sensor_records (
    entry_id INTEGER PRIMARY KEY,
    plant_id TEXT,
    recorded_at TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    soil_moisture_pct REAL,
    temperature_c REAL,
    humidity_pct REAL,
    light_raw INTEGER,
    rain_status INTEGER,
    pump_state INTEGER,
    is_valid INTEGER NOT NULL,
    is_complete INTEGER NOT NULL,
    missing_fields TEXT NOT NULL,
    invalid_fields TEXT NOT NULL,
    raw_payload TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS anomaly_predictions (
    entry_id INTEGER PRIMARY KEY,
    model_version TEXT NOT NULL,
    algorithm TEXT NOT NULL,
    is_anomaly INTEGER NOT NULL,
    anomaly_score REAL NOT NULL,
    predicted_at TEXT NOT NULL,
    FOREIGN KEY (entry_id)
        REFERENCES sensor_records(entry_id)
        ON DELETE CASCADE
);
"""


class Database:
    def __init__(self, database_path: str | Path):
        self.database_path = Path(database_path)

    def connect(self) -> sqlite3.Connection:
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def initialize(self) -> None:
        """Create tables and safely migrate existing databases."""
        with closing(self.connect()) as connection:
            with connection:
                connection.executescript(SCHEMA)

                columns = {
                    row["name"]
                    for row in connection.execute(
                        "PRAGMA table_info(sensor_records)"
                    ).fetchall()
                }

                if "plant_id" not in columns:
                    connection.execute(
                        "ALTER TABLE sensor_records ADD COLUMN plant_id TEXT"
                    )

    def health_check(self) -> bool:
        try:
            with closing(self.connect()) as connection:
                result = connection.execute("SELECT 1").fetchone()
                return result[0] == 1
        except sqlite3.Error:
            return False

    @staticmethod
    def _record_values(record: NormalizedRecord) -> tuple:
        values = record.values
        quality = record.quality

        invalid_fields = [
            {
                "field_name": issue.field_name,
                "reason": issue.reason,
            }
            for issue in quality.invalid_fields
        ]

        return (
            record.entry_id,
            record.recorded_at.isoformat(),
            record.fetched_at.isoformat(),
            values.get("soil_moisture_pct"),
            values.get("temperature_c"),
            values.get("humidity_pct"),
            values.get("light_raw"),
            values.get("rain_status"),
            values.get("pump_state"),
            int(quality.is_valid),
            int(quality.is_complete),
            json.dumps(quality.missing_fields),
            json.dumps(invalid_fields),
            json.dumps(record.raw_payload),
        )

    @staticmethod
    def _insert_record(
        connection: sqlite3.Connection,
        record: NormalizedRecord,
        plant_id: str | None = None,
    ) -> bool:
        cursor = connection.execute(
            """
            INSERT OR IGNORE INTO sensor_records (
                entry_id, plant_id, recorded_at, fetched_at,
                soil_moisture_pct, temperature_c,
                humidity_pct, light_raw, rain_status,
                pump_state, is_valid, is_complete,
                missing_fields, invalid_fields, raw_payload
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record.entry_id,
                plant_id,
                *Database._record_values(record)[1:],
            ),
        )
        return cursor.rowcount == 1

    def save_record(
        self,
        record: NormalizedRecord,
        plant_id: str | None = None,
    ) -> bool:
        """Save one record with an optional plant assignment."""
        with closing(self.connect()) as connection:
            with connection:
                return self._insert_record(connection, record, plant_id)

    def save_records_with_ids(
        self,
        records: tuple[NormalizedRecord, ...],
        plant_ids_by_entry_id: dict[int, str | None] | None = None,
    ) -> tuple[int, ...]:
        """Atomically save records and return IDs newly inserted."""
        inserted_ids = []
        plant_ids_by_entry_id = plant_ids_by_entry_id or {}

        with closing(self.connect()) as connection:
            with connection:
                for record in records:
                    plant_id = plant_ids_by_entry_id.get(record.entry_id)

                    if self._insert_record(connection, record, plant_id):
                        inserted_ids.append(record.entry_id)

        return tuple(inserted_ids)

    def save_records(
        self,
        records: tuple[NormalizedRecord, ...],
    ) -> int:
        """Save multiple records and return the number inserted."""
        return len(self.save_records_with_ids(records))

    def get_record(self, entry_id: int) -> dict[str, Any] | None:
        """Retrieve a sensor record by its ThingSpeak entry ID."""
        with closing(self.connect()) as connection:
            row = connection.execute(
                "SELECT * FROM sensor_records WHERE entry_id = ?",
                (entry_id,),
            ).fetchone()

        return dict(row) if row else None

    def get_recent_records(self, limit: int = 100) -> list[dict[str, Any]]:
        """Retrieve recent records, newest first."""
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("limit must be a positive integer.")

        with closing(self.connect()) as connection:
            rows = connection.execute(
                """
                SELECT * FROM sensor_records
                ORDER BY entry_id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()

        return [dict(row) for row in rows]

    def get_existing_prediction_ids(
        self,
        entry_ids: tuple[int, ...],
    ) -> set[int]:
        """Return IDs that already have an ML prediction."""
        if not entry_ids:
            return set()

        placeholders = ",".join("?" for _ in entry_ids)

        with closing(self.connect()) as connection:
            rows = connection.execute(
                f"""
                SELECT entry_id
                FROM anomaly_predictions
                WHERE entry_id IN ({placeholders})
                """,
                entry_ids,
            ).fetchall()

        return {int(row["entry_id"]) for row in rows}

    def save_anomaly_predictions(
        self,
        predictions: tuple[dict[str, Any], ...],
    ) -> int:
        """Save predictions without replacing existing predictions."""
        if not predictions:
            return 0

        from datetime import datetime, timezone

        saved = 0
        predicted_at = datetime.now(timezone.utc).isoformat()

        with closing(self.connect()) as connection:
            with connection:
                for prediction in predictions:
                    cursor = connection.execute(
                        """
                        INSERT OR IGNORE INTO anomaly_predictions (
                            entry_id,
                            model_version,
                            algorithm,
                            is_anomaly,
                            anomaly_score,
                            predicted_at
                        )
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            prediction["entry_id"],
                            prediction["model_version"],
                            prediction["algorithm"],
                            int(prediction["is_anomaly"]),
                            float(prediction["anomaly_score"]),
                            predicted_at,
                        ),
                    )
                    saved += cursor.rowcount

        return saved

    def get_recent_anomaly_predictions(
        self,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """Retrieve saved ML predictions, newest first."""
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("limit must be a positive integer.")

        with closing(self.connect()) as connection:
            rows = connection.execute(
                """
                SELECT
                    p.*,
                    s.recorded_at,
                    s.soil_moisture_pct,
                    s.temperature_c,
                    s.humidity_pct,
                    s.light_raw
                FROM anomaly_predictions AS p
                JOIN sensor_records AS s
                    ON s.entry_id = p.entry_id
                ORDER BY p.entry_id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()

        return [dict(row) for row in rows]
