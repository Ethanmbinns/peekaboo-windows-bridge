from __future__ import annotations

from typing import Any

import pyautogui

from windows_bridge.models import ActRequest, ObserveRequest
from windows_bridge.services.clipboard_service import ClipboardService
from windows_bridge.services.observation_service import ObservationService
from windows_bridge.storage import SessionStore
from windows_bridge.uia import find_in_tree
from windows_bridge.utils import short_sleep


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

    def _point_from_observation(self, observation: dict[str, Any], action: dict[str, Any], coordinate_space: str) -> tuple[int, int] | None:
        x = action.get("x")
        y = action.get("y")
        if x is not None and y is not None:
            if coordinate_space == "screen":
                return int(x), int(y)
            bounds = observation["capture"]["bounds"]
            return bounds["left"] + int(x), bounds["top"] + int(y)
        tree = observation["capture"].get("tree")
        if tree is None:
            return None
        node = find_in_tree(
            tree,
            element_id=action.get("element_id"),
            automation_id=action.get("automation_id"),
            name=action.get("name"),
            class_name=action.get("class_name"),
            control_type=action.get("control_type"),
        )
        if node is None:
            raise RuntimeError("No matching element was found in the latest observation.")
        bounds = node["bounds"]
        return int(bounds["center_x"]), int(bounds["center_y"])

    def _move_to_action_target(self, observation: dict[str, Any], action: dict[str, Any], coordinate_space: str) -> tuple[int, int]:
        point = self._point_from_observation(observation, action, coordinate_space)
        if point is None:
            raise RuntimeError("Action requires coordinates or an element selector.")
        pyautogui.moveTo(point[0], point[1], duration=float(action.get("duration", 0.0) or 0.0))
        return point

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

    def _compact_result(self, step: int, action_type: str, result: dict[str, Any]) -> dict[str, Any]:
        compact = {"step": step, "type": action_type, "ok": True}
        for key in ("x", "y", "button", "clicks", "typed_length", "method", "waited_seconds", "key", "keys", "scroll_x", "scroll_y"):
            if key in result:
                compact[key] = result[key]
        if "requested_capture" in result:
            compact["requested_capture"] = result["requested_capture"]
        return compact

    def act(self, payload: ActRequest) -> dict[str, Any]:
        observation = self._latest_observation(payload.session_id, payload.observation_id)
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
                point = self._move_to_action_target(observation, action, payload.coordinate_space)
                button = "right" if action_type == "right_click" else str(action.get("button", "left"))
                clicks = 2 if action_type == "double_click" else int(action.get("clicks", 1) or 1)
                pyautogui.click(x=point[0], y=point[1], button=button, clicks=clicks, interval=float(action.get("interval", 0.0) or 0.0))
                result = {"x": point[0], "y": point[1], "button": button, "clicks": clicks}
            elif action_type == "move":
                point = self._move_to_action_target(observation, action, payload.coordinate_space)
                result = {"x": point[0], "y": point[1]}
            elif action_type == "drag":
                start = self._point_from_observation(observation, action, payload.coordinate_space)
                end_x = action.get("end_x")
                end_y = action.get("end_y")
                if start is None or end_x is None or end_y is None:
                    raise RuntimeError("Drag requires x, y, end_x, and end_y.")
                if payload.coordinate_space == "screen":
                    end = (int(end_x), int(end_y))
                else:
                    bounds = observation["capture"]["bounds"]
                    end = (bounds["left"] + int(end_x), bounds["top"] + int(end_y))
                pyautogui.moveTo(start[0], start[1], duration=0.0)
                pyautogui.dragTo(end[0], end[1], duration=float(action.get("duration", 0.5) or 0.5), button=str(action.get("button", "left")))
                result = {"x": end[0], "y": end[1], "button": str(action.get("button", "left"))}
            elif action_type == "scroll":
                point = self._point_from_observation(observation, action, payload.coordinate_space)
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
                result = self._type(observation, action, payload.coordinate_space)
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
            else:
                raise RuntimeError(f"Unsupported action type: {action_type}")
            results.append(self._compact_result(index, action_type, result))

        capture = None
        observation_id = None
        if capture_requested:
            source_config = observation["config"]
            next_observation = self.observation_service.observe(
                ObserveRequest(
                    session_id=payload.session_id,
                    scope=source_config["scope"],
                    window_selector=source_config.get("window_selector"),
                    monitor=source_config.get("monitor", 1),
                    include_tree=source_config.get("include_tree", False),
                    include_ocr=source_config.get("include_ocr", False),
                    image_format=source_config.get("image_format", "png"),
                    image_quality=source_config.get("image_quality", 85),
                ),
                resolved_session_id=payload.session_id,
            )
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
