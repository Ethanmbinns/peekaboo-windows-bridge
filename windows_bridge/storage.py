from __future__ import annotations

from dataclasses import dataclass, field
from threading import Lock
from typing import Any


@dataclass
class ObservationRecord:
    observation_id: str
    payload: dict[str, Any]


@dataclass
class SessionRecord:
    session_id: str
    latest_observation_id: str | None = None
    observations: dict[str, ObservationRecord] = field(default_factory=dict)


@dataclass
class SessionStore:
    _records: dict[str, SessionRecord] = field(default_factory=dict)
    _lock: Lock = field(default_factory=Lock)

    def ensure_session(self, session_id: str) -> SessionRecord:
        with self._lock:
            return self._records.setdefault(session_id, SessionRecord(session_id=session_id))

    def get_session(self, session_id: str) -> SessionRecord | None:
        with self._lock:
            return self._records.get(session_id)

    def put_observation(self, session_id: str, observation_id: str, payload: dict[str, Any]) -> None:
        with self._lock:
            session = self._records.setdefault(session_id, SessionRecord(session_id=session_id))
            session.observations[observation_id] = ObservationRecord(observation_id=observation_id, payload=payload)
            session.latest_observation_id = observation_id

    def get_observation(self, session_id: str, observation_id: str | None = None) -> dict[str, Any] | None:
        with self._lock:
            session = self._records.get(session_id)
            if session is None:
                return None
            resolved_id = observation_id or session.latest_observation_id
            if resolved_id is None:
                return None
            record = session.observations.get(resolved_id)
            return None if record is None else record.payload
