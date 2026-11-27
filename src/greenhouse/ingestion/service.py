
"""Fetch, normalize, and store greenhouse sensor data."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime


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


class IngestionService:

    def __init__(self, client, mapping, database=None):
        self.client = client
        self.mapping = mapping
        self.database = database

    def ingest_latest(
        self,
        fetched_at: datetime | None = None,
    ) -> IngestionResult:
        entry = self.client.get_latest_entry()
        return self._process_entries([entry], fetched_at)

    def ingest_recent(
        self,
        results: int = 100,
        fetched_at: datetime | None = None,
    ) -> IngestionResult:
        entries = self.client.get_recent_entries(results=results)
        return self._process_entries(entries, fetched_at)

    def _process_entries(
        self,
        entries: list[dict],
        fetched_at: datetime | None,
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
            new_entry_ids = self.database.save_records_with_ids(records)

        return IngestionResult(
            raw_entries=raw_entries,
            records=records,
            saved_count=len(new_entry_ids),
            new_entry_ids=new_entry_ids,
        )
