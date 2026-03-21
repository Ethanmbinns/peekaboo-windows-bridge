from __future__ import annotations

import os
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent
CAPTURES_DIR = BASE_DIR / "captures"
SNAPSHOTS_DIR = CAPTURES_DIR / "snapshots"
VIDEOS_DIR = CAPTURES_DIR / "videos"

for directory in (CAPTURES_DIR, SNAPSHOTS_DIR, VIDEOS_DIR):
    directory.mkdir(parents=True, exist_ok=True)

HOST = os.getenv("DESKTOP_API_HOST", "127.0.0.1")
PORT = int(os.getenv("DESKTOP_API_PORT", "8000"))
API_KEY = os.getenv("DESKTOP_API_KEY")
JPEG_QUALITY = max(1, min(95, int(os.getenv("DESKTOP_API_JPEG_QUALITY", "85"))))
FAILSAFE_ENABLED = os.getenv("DESKTOP_API_FAILSAFE", "1") != "0"
SNAPSHOT_MAX_DEPTH = max(1, min(8, int(os.getenv("DESKTOP_API_MAX_DEPTH", "4"))))
