from __future__ import annotations

import base64
from pathlib import Path
from typing import Any

import cv2
import mss
import numpy as np

from windows_bridge.browser import extract_browser_metadata
from windows_bridge.config import CAPTURES_DIR, SNAPSHOT_MAX_DEPTH, SNAPSHOTS_DIR
from windows_bridge.models import ObserveRequest
from windows_bridge.ocr import OCRService
from windows_bridge.storage import SessionStore
from windows_bridge.targeting import assign_regions, build_clickable_candidates, localize_elements, merged_elements
from windows_bridge.uia import snapshot_from_hwnd
from windows_bridge.utils import observation_id, timestamp_slug, utc_now_iso, write_json
from windows_bridge.vision import draw_debug_overlay, infer_regions, summarize_capture
from windows_bridge.windows import get_foreground_window, get_monitor, resolve_window


class ObservationService:
    def __init__(self, sessions: SessionStore, ocr_service: OCRService | None = None) -> None:
        self.sessions = sessions
        self.ocr_service = ocr_service or OCRService()

    def _capture_url(self, path_value: str) -> str | None:
        try:
            relative = Path(path_value).resolve().relative_to(CAPTURES_DIR.resolve())
            return f"/captures/{relative.as_posix()}"
        except Exception:  # noqa: BLE001
            return None

    def _window_summary(self, window: dict[str, Any] | None) -> dict[str, Any] | None:
        if not window:
            return None
        return {
            "hwnd": window.get("hwnd"),
            "title": window.get("title"),
            "pid": window.get("pid"),
            "state": window.get("state"),
        }

    def _encode_rect(self, rect: dict[str, int], image_format: str, image_quality: int) -> tuple[bytes, np.ndarray]:
        with mss.mss() as sct:
            shot = sct.grab(rect)
            frame = np.array(shot)[:, :, :3]
            params = [int(cv2.IMWRITE_JPEG_QUALITY), image_quality] if image_format == "jpeg" else []
            success, encoded = cv2.imencode(".jpg" if image_format == "jpeg" else ".png", frame, params)
            if not success:
                raise RuntimeError("Failed to encode capture.")
            return encoded.tobytes(), frame

    def _save_capture(self, image_bytes: bytes, image_format: str, prefix: str) -> Path:
        filename = timestamp_slug(prefix, "jpg" if image_format == "jpeg" else "png")
        path = SNAPSHOTS_DIR / filename
        path.write_bytes(image_bytes)
        return path

    def _resolve_target(self, payload: ObserveRequest) -> tuple[dict[str, Any], dict[str, Any], dict[str, int]]:
        if payload.scope == "desktop":
            monitor = get_monitor(0)
            bounds = monitor["bounds"]
            target = {"scope": "desktop", "window": None, "monitor": monitor, "window_selector": None}
            return target, monitor, bounds
        if payload.scope == "monitor":
            monitor = get_monitor(payload.monitor)
            bounds = monitor["bounds"]
            target = {"scope": "monitor", "window": None, "monitor": monitor, "window_selector": None}
            return target, monitor, bounds
        if payload.scope == "active_window":
            window = get_foreground_window()
            target = {
                "scope": "active_window",
                "window": self._window_summary(window),
                "monitor": window.get("monitor"),
                "window_selector": {"hwnd": window["hwnd"]},
            }
            return target, window, window["bounds"]
        if payload.window_selector is None:
            raise RuntimeError("Observe scope 'window' requires window_selector.")
        window = resolve_window(payload.window_selector.model_dump())
        target = {
            "scope": "window",
            "window": self._window_summary(window),
            "monitor": window.get("monitor"),
            "window_selector": payload.window_selector.model_dump(),
        }
        return target, window, window["bounds"]

    def _needs_tree(self, payload: ObserveRequest) -> bool:
        return any(
            (
                payload.include_tree,
                payload.browser_mode,
                payload.include_elements,
                payload.include_clickable_candidates,
                payload.include_summary,
            )
        )

    def _build_tree(self, payload: ObserveRequest, target: dict[str, Any], resolved: dict[str, Any], bounds: dict[str, int]) -> dict[str, Any] | None:
        if not self._needs_tree(payload):
            return None
        scope = target["scope"]
        if scope in {"active_window", "window"}:
            return snapshot_from_hwnd(int(resolved["hwnd"]), max_depth=min(SNAPSHOT_MAX_DEPTH, 4))
        return {
            "element_id": "0",
            "name": "Desktop" if scope == "desktop" else f"Monitor {resolved['index']}",
            "control_type": "Desktop" if scope == "desktop" else "Monitor",
            "automation_id": "",
            "class_name": "",
            "handle": None,
            "enabled": True,
            "visible": True,
            "focused": scope == "desktop",
            "bounds": bounds,
            "children": [],
        }

    def _should_collect_ocr(self, payload: ObserveRequest) -> bool:
        return any(
            (
                payload.include_ocr,
                payload.include_elements,
                payload.include_clickable_candidates,
                payload.include_summary,
                payload.debug_overlay,
            )
        )

    def observe(self, payload: ObserveRequest, *, resolved_session_id: str) -> dict[str, Any]:
        target, resolved, bounds = self._resolve_target(payload)
        image_bytes, image = self._encode_rect(
            {
                "left": bounds["left"],
                "top": bounds["top"],
                "width": bounds["width"],
                "height": bounds["height"],
            },
            payload.image_format,
            payload.image_quality,
        )
        image_path = self._save_capture(image_bytes, payload.image_format, "observation")
        capture: dict[str, Any] = {
            "kind": "observation",
            "mode": payload.scope,
            "image_path": str(image_path),
            "image_url": self._capture_url(str(image_path)),
            "bounds": bounds,
            "window": target["window"],
            "monitor": target["monitor"],
        }
        tree = self._build_tree(payload, target, resolved, bounds)
        if tree is not None:
            capture["tree"] = tree
        ocr_items = self.ocr_service.extract(image) if self._should_collect_ocr(payload) else []
        if payload.include_ocr:
            capture["ocr"] = ocr_items
        browser = None
        if target["scope"] in {"active_window", "window"} and (
            payload.browser_mode or payload.include_elements or payload.include_clickable_candidates or payload.include_summary or payload.include_regions
        ):
            browser = extract_browser_metadata(resolved, tree)
            if browser and browser.get("elements"):
                browser = {**browser, "elements": localize_elements(list(browser["elements"]), bounds)}
        if payload.browser_mode:
            capture["browser"] = browser or {
                "supported": False,
                "reason": "Browser mode requires a window-scoped Chrome observation.",
                "app": None,
                "page_title": None,
                "current_url": None,
                "scroll": None,
                "iframes": [],
                "tab_count": 0,
                "active_tab_title": None,
                "elements": [],
            }
        base_capture = {"tree": None, "ocr": ocr_items, "browser": browser}
        tree_elements = localize_elements(merged_elements({"tree": tree, "ocr": [], "browser": None}), bounds) if tree is not None else []
        elements = tree_elements + merged_elements(base_capture)
        regions = infer_regions(
            {
                "left": 0,
                "top": 0,
                "right": bounds["width"],
                "bottom": bounds["height"],
                "width": bounds["width"],
                "height": bounds["height"],
                "center_x": bounds["width"] // 2,
                "center_y": bounds["height"] // 2,
            },
            elements,
            browser,
        ) if (payload.include_regions or payload.include_elements or payload.include_clickable_candidates or payload.include_summary or payload.debug_overlay) else []
        elements = assign_regions(elements, regions)
        candidates = build_clickable_candidates(elements, ocr_items) if (payload.include_clickable_candidates or payload.include_summary or payload.debug_overlay) else []
        if payload.include_regions:
            capture["regions"] = regions
        if payload.include_elements:
            capture["elements"] = elements
        if payload.include_clickable_candidates:
            capture["clickable_candidates"] = candidates
        if payload.include_summary:
            capture["summary"] = summarize_capture(
                window=target["window"],
                elements=elements,
                ocr_items=ocr_items,
                candidates=candidates,
                browser=browser,
            )
        if payload.debug_overlay:
            overlay_path = draw_debug_overlay(
                image,
                ocr_items=ocr_items,
                elements=elements,
                candidates=candidates,
                regions=regions,
            )
            capture["debug_overlay_path"] = str(overlay_path)
            capture["debug_overlay_url"] = self._capture_url(str(overlay_path))
        record = {
            "session_id": resolved_session_id,
            "observation_id": observation_id(),
            "created_at": utc_now_iso(),
            "target": target,
            "capture": capture,
            "config": payload.model_dump(),
        }
        self.sessions.put_observation(resolved_session_id, record["observation_id"], record)
        write_json(SNAPSHOTS_DIR / f"{record['observation_id']}.json", record)
        return record

    def image_data_url(self, capture: dict[str, Any]) -> str:
        path = Path(capture["image_path"])
        raw = base64.b64encode(path.read_bytes()).decode("ascii")
        ext = "jpeg" if path.suffix.lower() == ".jpg" else path.suffix.lower().lstrip(".") or "png"
        return f"data:image/{ext};base64,{raw}"
