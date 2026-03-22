from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from windows_bridge.config import SNAPSHOTS_DIR
from windows_bridge.utils import timestamp_slug


def infer_regions(
    bounds: dict[str, int],
    elements: list[dict[str, Any]],
    browser: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    regions: list[dict[str, Any]] = []
    width = bounds["width"]
    height = bounds["height"]
    if browser and browser.get("supported"):
        toolbar_height = max(72, min(168, int(height * 0.16)))
        regions.append(
            {
                "id": "region_browser_toolbar",
                "kind": "browser_toolbar",
                "confidence": 0.9,
                "bounds": {
                    "left": bounds["left"],
                    "top": bounds["top"],
                    "right": bounds["right"],
                    "bottom": bounds["top"] + toolbar_height,
                    "width": width,
                    "height": toolbar_height,
                    "center_x": bounds["center_x"],
                    "center_y": bounds["top"] + (toolbar_height // 2),
                },
            }
        )
        regions.append(
            {
                "id": "region_page_viewport",
                "kind": "page_viewport",
                "confidence": 0.85,
                "bounds": {
                    "left": bounds["left"],
                    "top": bounds["top"] + toolbar_height,
                    "right": bounds["right"],
                    "bottom": bounds["bottom"],
                    "width": width,
                    "height": max(0, height - toolbar_height),
                    "center_x": bounds["center_x"],
                    "center_y": bounds["top"] + toolbar_height + max(0, height - toolbar_height) // 2,
                },
            }
        )
    left_heavy = [item for item in elements if item.get("bounds") and item["bounds"]["center_x"] <= bounds["left"] + int(width * 0.35)]
    if len(left_heavy) >= 4 and width >= 600:
        sidebar_width = max(220, min(int(width * 0.32), 420))
        top = bounds["top"] + (regions[0]["bounds"]["height"] if regions and regions[0]["kind"] == "browser_toolbar" else 0)
        sidebar_bounds = {
            "left": bounds["left"],
            "top": top,
            "right": bounds["left"] + sidebar_width,
            "bottom": bounds["bottom"],
            "width": sidebar_width,
            "height": bounds["bottom"] - top,
            "center_x": bounds["left"] + sidebar_width // 2,
            "center_y": top + (bounds["bottom"] - top) // 2,
        }
        regions.append({"id": "region_sidebar", "kind": "sidebar", "confidence": 0.7, "bounds": sidebar_bounds})
        content_bounds = {
            "left": sidebar_bounds["right"],
            "top": top,
            "right": bounds["right"],
            "bottom": bounds["bottom"],
            "width": max(0, bounds["right"] - sidebar_bounds["right"]),
            "height": bounds["bottom"] - top,
            "center_x": sidebar_bounds["right"] + max(0, bounds["right"] - sidebar_bounds["right"]) // 2,
            "center_y": top + (bounds["bottom"] - top) // 2,
        }
        content_kind = "canvas" if browser and browser.get("supported") else "content"
        regions.append({"id": f"region_{content_kind}", "kind": content_kind, "confidence": 0.6, "bounds": content_bounds})
    return regions


def summarize_capture(
    *,
    window: dict[str, Any] | None,
    elements: list[dict[str, Any]],
    ocr_items: list[dict[str, Any]],
    candidates: list[dict[str, Any]],
    browser: dict[str, Any] | None = None,
) -> dict[str, Any]:
    headings = [item.get("name") for item in elements if item.get("role") in {"text", "document"} and item.get("name")]
    buttons = [item.get("name") for item in elements if item.get("clickable") and item.get("name")]
    inputs = [
        {"name": item.get("name"), "value": item.get("value"), "role": item.get("role")}
        for item in elements
        if item.get("editable")
    ]
    warnings = []
    for item in ocr_items:
        text = str(item.get("text") or "")
        if any(keyword in text.lower() for keyword in ("warning", "error", "failed", "unsaved", "publish")):
            warnings.append(text)
    likely_mode = "browser" if browser and browser.get("supported") else "desktop"
    return {
        "active_app": (window or {}).get("title"),
        "likely_mode": likely_mode,
        "headings": headings[:8],
        "buttons": buttons[:8],
        "inputs": inputs[:8],
        "warnings": warnings[:8],
        "suggested_targets": [item.get("label") or item.get("name") for item in candidates[:8] if item.get("label") or item.get("name")],
    }


def draw_debug_overlay(
    image: np.ndarray,
    *,
    ocr_items: list[dict[str, Any]],
    elements: list[dict[str, Any]],
    candidates: list[dict[str, Any]],
    regions: list[dict[str, Any]],
) -> Path:
    canvas = image.copy()
    for item in regions:
        bounds = item["bounds"]
        cv2.rectangle(canvas, (bounds["left"], bounds["top"]), (bounds["right"], bounds["bottom"]), (255, 200, 0), 2)
        cv2.putText(canvas, item["kind"], (bounds["left"] + 4, max(14, bounds["top"] + 14)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 200, 0), 1)
    for item in ocr_items:
        bounds = item["bounds"]
        cv2.rectangle(canvas, (bounds["left"], bounds["top"]), (bounds["right"], bounds["bottom"]), (0, 255, 0), 1)
        cv2.putText(canvas, str(item["text"])[:40], (bounds["left"] + 2, max(12, bounds["top"] - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.35, (0, 255, 0), 1)
    for item in elements[:40]:
        bounds = item.get("bounds")
        if not bounds:
            continue
        color = (0, 120, 255) if item.get("clickable") else (180, 180, 180)
        cv2.rectangle(canvas, (bounds["left"], bounds["top"]), (bounds["right"], bounds["bottom"]), color, 1)
    for item in candidates[:25]:
        bounds = item["bounds"]
        cv2.circle(canvas, (bounds["center_x"], bounds["center_y"]), 4, (0, 0, 255), -1)
        cv2.putText(canvas, item["id"][-8:], (bounds["center_x"] + 6, bounds["center_y"]), cv2.FONT_HERSHEY_SIMPLEX, 0.3, (0, 0, 255), 1)
    path = SNAPSHOTS_DIR / timestamp_slug("overlay", "png")
    cv2.imwrite(str(path), canvas)
    return path


def image_signature(image: np.ndarray, bounds: dict[str, int] | None = None) -> str:
    frame = image
    if bounds is not None:
        frame = image[bounds["top"] : bounds["bottom"], bounds["left"] : bounds["right"]]
    encoded = cv2.imencode(".png", frame)[1].tobytes()
    return hashlib.sha256(encoded).hexdigest()
