"""Fetch, normalize, and store greenhouse sensor data."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timezone

from greenhouse.processing.normalizer import (
    NormalizedRecord,
    normalize_entry,
)


@dataclass(frozen=True)
class IngestionResult:
    raw_entries: tuple[dict, ...]
    records: tuple[NormalizedRecord, ...]
    saved_count: int = 0
    new_entry_ids: tuple[int, ...] = ()


def resolve_plant_assignments(
    records: tuple[NormalizedRecord, ...],
    assignment_history: list[dict] | tuple[dict, ...],
) -> dict[int, str | None]:
    """
    Match each sensor record to the plant selected at its recorded time.

    Each history item must contain:
        changed_at: timezone-aware ISO timestamp
        plant_id: plant ID or None
    """
    events = []

    for item in assignment_history:
        changed_at = item.get("changed_at")
        if not isinstance(changed_at, str):
            continue

        try:
            timestamp = datetime.fromisoformat(
                changed_at.replace("Z", "+00:00")
            )
        except ValueError:
            continue

        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            continue

        events.append(
            (
                timestamp.astimezone(timezone.utc),
                item.get("plant_id"),
            )
        )

    events.sort(key=lambda event: event[0])

    assignments = {}

    for record in records:
        assigned_plant_id = None

        for changed_at, plant_id in events:
            if changed_at <= record.recorded_at:
                assigned_plant_id = plant_id
            else:
                break

        assignments[record.entry_id] = assigned_plant_id

    return assignments


class IngestionService:
    def __init__(self, client, mapping, database=None):
        self.client = client
        self.mapping = mapping
        self.database = database

    def ingest_latest(
        self,
        fetched_at: datetime | None = None,
        assignment_history: list[dict] | tuple[dict, ...] | None = None,
    ) -> IngestionResult:
        entry = self.client.get_latest_entry()
        return self._process_entries(
            [entry],
            fetched_at,
            assignment_history,
        )

    def ingest_recent(
        self,
        results: int = 100,
        fetched_at: datetime | None = None,
        assignment_history: list[dict] | tuple[dict, ...] | None = None,
    ) -> IngestionResult:
        entries = self.client.get_recent_entries(results=results)
        return self._process_entries(
            entries,
            fetched_at,
            assignment_history,
        )

    def _process_entries(
        self,
        entries: list[dict],
        fetched_at: datetime | None,
        assignment_history: list[dict] | tuple[dict, ...] | None = None,
    ) -> IngestionResult:

        raw_entries = tuple(deepcopy(entries))

        records = tuple(
            normalize_entry(
                entry=entry,
                mapping=self.mapping,
                fetched_at=fetched_at,
            )
            for entry in entries
        )

        new_entry_ids = ()

        if self.database is not None:
            if assignment_history is None:
                # Keep the original call compatible with existing clients.
                new_entry_ids = self.database.save_records_with_ids(records)
            else:
                plant_ids = resolve_plant_assignments(
                    records,
                    assignment_history,
                )
                new_entry_ids = self.database.save_records_with_ids(
                    records,
                    plant_ids,
                )

        return IngestionResult(
            raw_entries=raw_entries,
            records=records,
            saved_count=len(new_entry_ids),
            new_entry_ids=new_entry_ids,
        )