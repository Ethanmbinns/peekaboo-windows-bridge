from __future__ import annotations

import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, TypeVar


T = TypeVar("T")


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def timestamp_slug(prefix: str, ext: str) -> str:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    return f"{prefix}_{stamp}.{ext}"


def prefixed_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def session_id() -> str:
    return prefixed_id("session")


def observation_id() -> str:
    return prefixed_id("obs")


def safe_call(func: Callable[[], T], default: T) -> T:
    try:
        return func()
    except Exception:  # noqa: BLE001
        return default


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def short_sleep(seconds: float) -> None:
    if seconds > 0:
        time.sleep(seconds)
