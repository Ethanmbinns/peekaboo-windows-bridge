from __future__ import annotations

from dataclasses import dataclass, field
from threading import Lock
from typing import Any


@dataclass
class SnapshotRecord:
    snapshot_id: str
    payload: dict[str, Any]


@dataclass
class SnapshotStore:
    _records: dict[str, SnapshotRecord] = field(default_factory=dict)
    _lock: Lock = field(default_factory=Lock)

    def put(self, snapshot_id: str, payload: dict[str, Any]) -> None:
        with self._lock:
            self._records[snapshot_id] = SnapshotRecord(snapshot_id=snapshot_id, payload=payload)

    def get(self, snapshot_id: str) -> dict[str, Any] | None:
        with self._lock:
            record = self._records.get(snapshot_id)
            return None if record is None else record.payload

    def list_ids(self) -> list[str]:
        with self._lock:
            return sorted(self._records.keys())
