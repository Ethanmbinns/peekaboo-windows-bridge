from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

import numpy as np

from windows_bridge.utils import prefixed_id

try:
    from rapidocr_onnxruntime import RapidOCR
except Exception:  # noqa: BLE001
    RapidOCR = None


class OCRProvider(Protocol):
    @property
    def available(self) -> bool: ...

    def extract(self, image: np.ndarray) -> list[dict[str, Any]]: ...


def _bounds_from_points(points: list[list[float]]) -> dict[str, int]:
    xs = [float(point[0]) for point in points]
    ys = [float(point[1]) for point in points]
    left = int(min(xs))
    top = int(min(ys))
    right = int(max(xs))
    bottom = int(max(ys))
    return {
        "left": left,
        "top": top,
        "right": right,
        "bottom": bottom,
        "width": max(0, right - left),
        "height": max(0, bottom - top),
        "center_x": left + max(0, right - left) // 2,
        "center_y": top + max(0, bottom - top) // 2,
    }


def _line_and_block_ids(items: list[dict[str, Any]]) -> None:
    if not items:
        return
    ordered = sorted(items, key=lambda item: (item["bounds"]["top"], item["bounds"]["left"]))
    current_block = 0
    current_line = 0
    last_top = ordered[0]["bounds"]["top"]
    last_height = max(ordered[0]["bounds"]["height"], 1)
    for index, item in enumerate(ordered):
        top = item["bounds"]["top"]
        height = max(item["bounds"]["height"], 1)
        threshold = max(12, int(max(height, last_height) * 0.7))
        if index == 0:
            item["block_id"] = f"ocr_block_{current_block}"
            item["line_id"] = f"ocr_line_{current_line}"
        elif abs(top - last_top) <= threshold:
            item["block_id"] = f"ocr_block_{current_block}"
            item["line_id"] = f"ocr_line_{current_line}"
        else:
            current_line += 1
            if abs(top - last_top) > max(28, int(max(height, last_height) * 1.8)):
                current_block += 1
            item["block_id"] = f"ocr_block_{current_block}"
            item["line_id"] = f"ocr_line_{current_line}"
        last_top = top
        last_height = height


@dataclass
class RapidOCRProvider:
    _engine: Any | None = None

    @property
    def available(self) -> bool:
        return RapidOCR is not None

    def _lazy_engine(self) -> Any:
        if not self.available:
            raise RuntimeError("rapidocr-onnxruntime is not installed.")
        if self._engine is None:
            self._engine = RapidOCR()
        return self._engine

    def extract(self, image: np.ndarray) -> list[dict[str, Any]]:
        raw_items, _ = self._lazy_engine()(image)
        normalized: list[dict[str, Any]] = []
        for item in raw_items or []:
            if not isinstance(item, (list, tuple)) or len(item) < 3:
                continue
            points, text, confidence = item[0], str(item[1] or "").strip(), float(item[2] or 0.0)
            if not text:
                continue
            normalized.append(
                {
                    "id": prefixed_id("ocr"),
                    "text": text,
                    "confidence": round(confidence, 6),
                    "bounds": _bounds_from_points(points),
                    "source": "ocr",
                }
            )
        _line_and_block_ids(normalized)
        return normalized


class OCRService:
    def __init__(self, provider: OCRProvider | None = None) -> None:
        self.provider = provider or RapidOCRProvider()

    @property
    def available(self) -> bool:
        return self.provider.available

    def extract(self, image: np.ndarray) -> list[dict[str, Any]]:
        if not self.available:
            return []
        try:
            return self.provider.extract(image)
        except Exception:  # noqa: BLE001
            return []
