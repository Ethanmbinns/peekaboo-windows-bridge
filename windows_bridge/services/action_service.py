from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import cv2
import pyautogui

from windows_bridge.models import ActRequest, ObserveRequest
from windows_bridge.services.clipboard_service import ClipboardService
from windows_bridge.services.observation_service import ObservationService
from windows_bridge.storage import SessionStore
from windows_bridge.targeting import (
    find_tree_node,
    resolve_click_target,
    resolve_label_target,
    resolve_region_click,
    resolve_text_target,
)
from windows_bridge.utils import short_sleep
from windows_bridge.vision import image_signature


class ActionService:
    def __init__(self, sessions: SessionStore, observation_service: ObservationService, clipboard_service: ClipboardService) -> None:
        self.sessions = sessions
        self.observation_service = observation_service
        self.clipboard_service = clipboard_service

    def _normalize_key(self, key: str) -> str:
        mapping = {
            "CTRL": "ctrl",
            "CONTROL": "ctrl",
            "ALT": "alt",
            "SHIFT": "shift",
            "CMD": "win",
            "COMMAND": "win",
            "META": "win",
            "SUPER": "win",
            "ENTER": "enter",
            "RETURN": "enter",
            "ESC": "esc",
            "ESCAPE": "esc",
            "SPACE": "space",
            "TAB": "tab",
            "BACKSPACE": "backspace",
            "DELETE": "delete",
            "UP": "up",
            "DOWN": "down",
            "LEFT": "left",
            "RIGHT": "right",
            "PAGEUP": "pageup",
            "PAGEDOWN": "pagedown",
            "HOME": "home",
            "END": "end",
        }
        normalized = key.strip()
        if not normalized:
            raise RuntimeError("Key names must be non-empty.")
        upper = normalized.upper()
        if upper in mapping:
            return mapping[upper]
        if upper.startswith("ARROW"):
            return upper.replace("ARROW", "").lower()
        return normalized.lower()

    def _latest_observation(self, session_id: str, observation_id: str | None) -> dict[str, Any]:
        observation = self.sessions.get_observation(session_id, observation_id)
        if observation is None:
            raise RuntimeError(f"No observation found for session '{session_id}'. Call observe first.")
        return observation

    def _screen_point(self, capture: dict[str, Any], bounds: dict[str, int], coordinate_space: str) -> tuple[int, int]:
        if coordinate_space == "screen":
            return int(bounds["center_x"]), int(bounds["center_y"])
        obs_bounds = capture["bounds"]
        return obs_bounds["left"] + int(bounds["center_x"]), obs_bounds["top"] + int(bounds["center_y"])

    def _point_from_observation(self, observation: dict[str, Any], action: dict[str, Any], coordinate_space: str) -> tuple[int, int] | None:
        x = action.get("x")
        y = action.get("y")
        if x is not None and y is not None:
            if coordinate_space == "screen":
                return int(x), int(y)
            bounds = observation["capture"]["bounds"]
            return bounds["left"] + int(x), bounds["top"] + int(y)
        node = find_tree_node(observation["capture"], action)
        if node is None:
            return None
        bounds = node["bounds"]
        return int(bounds["center_x"]), int(bounds["center_y"])

    def _move_to_action_target(self, observation: dict[str, Any], action: dict[str, Any], coordinate_space: str) -> tuple[int, int]:
        point = self._point_from_observation(observation, action, coordinate_space)
        if point is None:
            raise RuntimeError("Action requires coordinates or an element selector.")
        pyautogui.moveTo(point[0], point[1], duration=float(action.get("duration", 0.0) or 0.0))
        return point

    def _text_query(self, action: dict[str, Any]) -> tuple[str, str, int, str | None]:
        text = str(action.get("text") or "").strip()
        if not text:
            raise RuntimeError("Semantic text actions require a non-empty text value.")
        match = str(action.get("match", "contains") or "contains").strip().lower()
        nth = int(action.get("nth", 1) or 1)
        region = action.get("region")
        return text, match, nth, str(region) if region else None

    def _semantic_point(self, observation: dict[str, Any], action: dict[str, Any]) -> tuple[tuple[int, int], dict[str, Any]]:
        capture = observation["capture"]
        action_type = str(action.get("type") or "")
        text, match, nth, region = self._text_query(action)
        if action_type == "click_text":
            resolved = resolve_click_target(capture, text=text, match=match, nth=nth, region=region)
            item = resolved["item"]
            point = self._screen_point(capture, item["bounds"], str(item.get("coordinate_space", "observation")))
            return point, {"matched_text": item.get("label") or item.get("name") or item.get("text"), "match_count": len(resolved["all_matches"])}
        if action_type == "click_label":
            resolved = resolve_label_target(capture, text=text, match=match, nth=nth, region=region)
            item = resolved["item"]
            point = self._screen_point(capture, item["bounds"], str(item.get("coordinate_space", "observation")))
            return point, {"matched_text": resolved.get("label", {}).get("text") or resolved.get("label", {}).get("name") or item.get("name")}
        if action_type == "click_right_of_text":
            resolved = resolve_text_target(capture, text=text, match=match, nth=nth, region=region)
            bounds = resolved["item"]["bounds"]
            point = (
                capture["bounds"]["left"] + int(bounds["right"]) + int(action.get("dx", 0) or 0),
                capture["bounds"]["top"] + int(bounds["center_y"]) + int(action.get("dy", 0) or 0),
            )
            return point, {"matched_text": resolved["item"].get("text") or resolved["item"].get("name")}
        if action_type == "click_below_text":
            resolved = resolve_text_target(capture, text=text, match=match, nth=nth, region=region)
            bounds = resolved["item"]["bounds"]
            point = (
                capture["bounds"]["left"] + int(bounds["center_x"]) + int(action.get("dx", 0) or 0),
                capture["bounds"]["top"] + int(bounds["bottom"]) + int(action.get("dy", 0) or 0),
            )
            return point, {"matched_text": resolved["item"].get("text") or resolved["item"].get("name")}
        if action_type == "click_inside_nearest_panel":
            resolved = resolve_region_click(capture, text=text, match=match, nth=nth)
            bounds = resolved["region"]["bounds"]
            point = self._screen_point(capture, bounds, "observation")
            return point, {"matched_text": resolved["text"].get("text") or resolved["text"].get("name"), "region_id": resolved["region"]["id"]}
        raise RuntimeError(f"Unsupported semantic click action: {action_type}")

    def _type(self, observation: dict[str, Any], action: dict[str, Any], coordinate_space: str) -> dict[str, Any]:
        text = action.get("text")
        if not isinstance(text, str) or not text:
            raise RuntimeError("Type actions require non-empty text.")
        if any(action.get(key) is not None for key in ("x", "y", "element_id", "automation_id", "name", "class_name", "control_type")):
            self._move_to_action_target(observation, action, coordinate_space)
            pyautogui.click()
        if bool(action.get("clear_first", False)):
            pyautogui.hotkey("ctrl", "a")
            pyautogui.press("backspace")
        used_clipboard = False
        if float(action.get("interval", 0.0) or 0.0) == 0.0 and len(text) > 1:
            try:
                used_clipboard = self.clipboard_service.paste_text(text)
            except Exception:  # noqa: BLE001
                used_clipboard = False
        if not used_clipboard:
            interval = float(action.get("interval", 0.0) or 0.02)
            pyautogui.write(text, interval=interval)
        return {"typed_length": len(text), "method": "clipboard_paste" if used_clipboard else "keystrokes"}

    def _type_into_text_near(self, observation: dict[str, Any], action: dict[str, Any]) -> dict[str, Any]:
        value = str(action.get("value") or action.get("input_text") or "").strip()
        if not value:
            raise RuntimeError("type_into_text_near requires a non-empty value.")
        text, match, nth, region = self._text_query(action)
        resolved = resolve_label_target(observation["capture"], text=text, match=match, nth=nth, region=region)
        item = resolved["item"]
        point = self._screen_point(observation["capture"], item["bounds"], str(item.get("coordinate_space", "observation")))
        pyautogui.click(*point)
        if bool(action.get("clear_first", True)):
            pyautogui.hotkey("ctrl", "a")
            pyautogui.press("backspace")
        used_clipboard = self.clipboard_service.paste_text(value)
        if not used_clipboard:
            pyautogui.write(value, interval=float(action.get("interval", 0.02) or 0.02))
        return {"x": point[0], "y": point[1], "typed_length": len(value), "method": "clipboard_paste" if used_clipboard else "keystrokes"}

    def _reobserve(self, session_id: str, source_config: dict[str, Any]) -> dict[str, Any]:
        return self.observation_service.observe(
            ObserveRequest(
                session_id=session_id,
                scope=source_config["scope"],
                window_selector=source_config.get("window_selector"),
                monitor=source_config.get("monitor", 1),
                include_tree=source_config.get("include_tree", False),
                include_ocr=source_config.get("include_ocr", False),
                browser_mode=source_config.get("browser_mode", False),
                include_elements=source_config.get("include_elements", False),
                include_clickable_candidates=source_config.get("include_clickable_candidates", False),
                include_regions=source_config.get("include_regions", False),
                include_summary=source_config.get("include_summary", False),
                debug_overlay=source_config.get("debug_overlay", False),
                image_format=source_config.get("image_format", "png"),
                image_quality=source_config.get("image_quality", 85),
            ),
            resolved_session_id=session_id,
        )

    def _wait_for(self, observation: dict[str, Any], action: dict[str, Any], predicate) -> tuple[dict[str, Any], dict[str, Any]]:
        timeout = float(action.get("timeout", 8.0) or 8.0)
        poll_interval = float(action.get("poll_interval", 0.5) or 0.5)
        start = time.monotonic()
        current = observation
        while True:
            if predicate(current):
                return current, {"waited_seconds": round(time.monotonic() - start, 3)}
            if time.monotonic() - start >= timeout:
                raise RuntimeError(f"Timed out after {timeout} seconds waiting for {action['type']}.")
            short_sleep(poll_interval)
            current = self._reobserve(observation["session_id"], current["config"])

    def _safe_match(self, func) -> bool:
        try:
            return bool(func())
        except Exception:  # noqa: BLE001
            return False

    def _wait_for_visual_change(self, observation: dict[str, Any], action: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
        region_name = action.get("region")
        region_bounds = None
        if region_name:
            for item in observation["capture"].get("regions") or []:
                if item["id"] == region_name or item["kind"] == region_name:
                    region_bounds = item["bounds"]
                    break
        baseline = cv2.imread(str(Path(observation["capture"]["image_path"])))
        baseline_signature = image_signature(baseline, region_bounds)

        def _predicate(candidate: dict[str, Any]) -> bool:
            image = cv2.imread(str(Path(candidate["capture"]["image_path"])))
            return image_signature(image, region_bounds) != baseline_signature

        return self._wait_for(observation, action, _predicate)

    def _compact_result(self, step: int, action_type: str, result: dict[str, Any]) -> dict[str, Any]:
        compact = {"step": step, "type": action_type, "ok": True}
        for key in (
            "x",
            "y",
            "button",
            "clicks",
            "typed_length",
            "method",
            "waited_seconds",
            "key",
            "keys",
            "scroll_x",
            "scroll_y",
            "requested_capture",
            "match_count",
            "matched_text",
            "region_id",
            "text",
        ):
            if key in result:
                compact[key] = result[key]
        return compact

    def act(self, payload: ActRequest) -> dict[str, Any]:
        current_observation = self._latest_observation(payload.session_id, payload.observation_id)
        results: list[dict[str, Any]] = []
        capture_requested = payload.capture_after
        for index, action in enumerate(payload.actions, start=1):
            action_type = str(action.get("type", "")).strip()
            if not action_type:
                raise RuntimeError("Each action requires a non-empty type.")
            if action_type == "screenshot":
                result = {"requested_capture": True}
                capture_requested = True
            elif action_type in {"click", "double_click", "right_click"}:
                point = self._move_to_action_target(current_observation, action, payload.coordinate_space)
                button = "right" if action_type == "right_click" else str(action.get("button", "left"))
                clicks = 2 if action_type == "double_click" else int(action.get("clicks", 1) or 1)
                pyautogui.click(x=point[0], y=point[1], button=button, clicks=clicks, interval=float(action.get("interval", 0.0) or 0.0))
                result = {"x": point[0], "y": point[1], "button": button, "clicks": clicks}
            elif action_type in {"click_text", "click_label", "click_right_of_text", "click_below_text", "click_inside_nearest_panel"}:
                point, metadata = self._semantic_point(current_observation, action)
                button = "right" if action_type == "right_click" else str(action.get("button", "left"))
                pyautogui.click(x=point[0], y=point[1], button=button, clicks=int(action.get("clicks", 1) or 1), interval=float(action.get("interval", 0.0) or 0.0))
                result = {"x": point[0], "y": point[1], "button": button, **metadata}
            elif action_type == "move":
                point = self._move_to_action_target(current_observation, action, payload.coordinate_space)
                result = {"x": point[0], "y": point[1]}
            elif action_type == "drag":
                start = self._point_from_observation(current_observation, action, payload.coordinate_space)
                end_x = action.get("end_x")
                end_y = action.get("end_y")
                if start is None or end_x is None or end_y is None:
                    raise RuntimeError("Drag requires x, y, end_x, and end_y.")
                if payload.coordinate_space == "screen":
                    end = (int(end_x), int(end_y))
                else:
                    bounds = current_observation["capture"]["bounds"]
                    end = (bounds["left"] + int(end_x), bounds["top"] + int(end_y))
                pyautogui.moveTo(start[0], start[1], duration=0.0)
                pyautogui.dragTo(end[0], end[1], duration=float(action.get("duration", 0.5) or 0.5), button=str(action.get("button", "left")))
                result = {"x": end[0], "y": end[1], "button": str(action.get("button", "left"))}
            elif action_type == "scroll":
                point = self._point_from_observation(current_observation, action, payload.coordinate_space)
                if point is not None:
                    pyautogui.moveTo(point[0], point[1], duration=0.0)
                scroll_x = int(action.get("scroll_x", action.get("scrollX", 0)) or 0)
                scroll_y = int(action.get("scroll_y", action.get("scrollY", 0)) or 0)
                if scroll_y:
                    pyautogui.scroll(scroll_y)
                if scroll_x:
                    pyautogui.hscroll(scroll_x)
                x, y = pyautogui.position()
                result = {"x": x, "y": y, "scroll_x": scroll_x, "scroll_y": scroll_y}
            elif action_type == "type":
                result = self._type(current_observation, action, payload.coordinate_space)
            elif action_type == "type_into_text_near":
                result = self._type_into_text_near(current_observation, action)
            elif action_type == "find_text":
                text, match, nth, region = self._text_query(action)
                resolved = resolve_text_target(current_observation["capture"], text=text, match=match, nth=nth, region=region)
                item = resolved["item"]
                result = {"text": item.get("text") or item.get("label") or item.get("name"), "match_count": len(resolved["all_matches"])}
            elif action_type == "press":
                key = self._normalize_key(str(action.get("key", "")))
                presses = int(action.get("presses", 1) or 1)
                interval = float(action.get("interval", 0.0) or 0.0)
                pyautogui.press(key, presses=presses, interval=interval)
                result = {"key": key, "presses": presses}
            elif action_type == "hotkey":
                keys = action.get("keys")
                if not isinstance(keys, list) or not keys:
                    raise RuntimeError("Hotkey actions require a keys array.")
                normalized = [self._normalize_key(str(key)) for key in keys]
                pyautogui.hotkey(*normalized)
                result = {"keys": normalized}
            elif action_type == "keypress":
                keys = action.get("keys")
                if not isinstance(keys, list) or not keys:
                    raise RuntimeError("Keypress actions require a keys array.")
                normalized = [self._normalize_key(str(key)) for key in keys]
                if len(normalized) == 1:
                    pyautogui.press(normalized[0])
                else:
                    pyautogui.hotkey(*normalized)
                result = {"keys": normalized}
            elif action_type == "wait":
                seconds = float(action.get("seconds", 1.0) or 1.0)
                short_sleep(seconds)
                result = {"waited_seconds": seconds}
            elif action_type == "wait_for_text":
                text, match, nth, region = self._text_query(action)
                current_observation, result = self._wait_for(
                    current_observation,
                    action,
                    lambda candidate: self._safe_match(lambda: resolve_text_target(candidate["capture"], text=text, match=match, nth=nth, region=region)),
                )
                result["matched_text"] = text
            elif action_type == "wait_for_element_name":
                text, match, nth, region = self._text_query(action)
                current_observation, result = self._wait_for(
                    current_observation,
                    action,
                    lambda candidate: self._safe_match(lambda: resolve_click_target(candidate["capture"], text=text, match=match, nth=nth, region=region)),
                )
                result["matched_text"] = text
            elif action_type == "wait_for_window_title":
                title = str(action.get("title") or action.get("text") or "").strip()
                if not title:
                    raise RuntimeError("wait_for_window_title requires a title or text value.")
                match_mode = str(action.get("match", "contains") or "contains").lower()
                current_observation, result = self._wait_for(
                    current_observation,
                    action,
                    lambda candidate: (
                        str(candidate["target"].get("window", {}).get("title") or "").casefold() == title.casefold()
                        if match_mode == "exact"
                        else title.casefold() in str(candidate["target"].get("window", {}).get("title") or "").casefold()
                    ),
                )
                result["matched_text"] = title
            elif action_type == "wait_for_visual_change":
                current_observation, result = self._wait_for_visual_change(current_observation, action)
            elif action_type == "paste_text":
                text = str(action.get("text") or "").strip()
                if not text:
                    raise RuntimeError("paste_text requires non-empty text.")
                point = self._point_from_observation(current_observation, action, payload.coordinate_space)
                if point is not None:
                    pyautogui.click(*point)
                ok = self.clipboard_service.paste_text(text)
                result = {"typed_length": len(text), "method": "clipboard_paste" if ok else "failed"}
            elif action_type == "paste_html":
                html = str(action.get("text") or "").strip()
                if not html:
                    raise RuntimeError("paste_html requires non-empty text.")
                point = self._point_from_observation(current_observation, action, payload.coordinate_space)
                if point is not None:
                    pyautogui.click(*point)
                ok = self.clipboard_service.paste_html(html)
                result = {"typed_length": len(html), "method": "clipboard_html_paste" if ok else "failed"}
            else:
                raise RuntimeError(f"Unsupported action type: {action_type}")
            results.append(self._compact_result(index, action_type, result))

        capture = None
        observation_id = None
        if capture_requested:
            next_observation = self._reobserve(payload.session_id, current_observation["config"])
            capture = next_observation["capture"]
            observation_id = next_observation["observation_id"]

        result: dict[str, Any] = {"actions_executed": len(payload.actions)}
        if payload.include_step_results:
            result["results"] = results if payload.compact else [dict(item) for item in results]
        return {
            "session_id": payload.session_id,
            "observation_id": observation_id,
            "result": result,
            "capture": capture,
        }
