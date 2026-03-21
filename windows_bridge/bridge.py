from __future__ import annotations

import base64
from pathlib import Path
from typing import Any

import cv2
import mss
import numpy as np
import pyautogui
import win32clipboard
import win32con

from windows_bridge.config import CAPTURES_DIR, FAILSAFE_ENABLED, JPEG_QUALITY, SNAPSHOT_MAX_DEPTH, SNAPSHOTS_DIR, VIDEOS_DIR
from windows_bridge.models import (
    AppLaunchRequest,
    ClickRequest,
    ComputerActionBatchRequest,
    DragRequest,
    ElementQuery,
    HotkeyRequest,
    KeypressRequest,
    MoveRequest,
    PressRequest,
    RegionRecordRequest,
    RegionScreenshotRequest,
    RecordVideoRequest,
    RunRequest,
    ScrollRequest,
    ScreenshotRequest,
    SeeRequest,
    TypeRequest,
    WaitRequest,
    WindowBoundsRequest,
    WindowMoveToMonitorRequest,
    WindowMoveRequest,
    WindowResizeRequest,
    WindowStateRequest,
)
from windows_bridge.storage import SnapshotStore
from windows_bridge.uia import find_in_tree, snapshot_from_hwnd
from windows_bridge.utils import short_sleep, snapshot_id, timestamp_slug, utc_now_iso, write_json
from windows_bridge.windows import (
    close_window,
    focus_window,
    get_foreground_window,
    get_monitor,
    get_window_monitor,
    launch_app,
    list_apps,
    list_monitors,
    list_windows,
    monitor_to_dict,
    move_window_to_monitor,
    resolve_window,
    set_window_state,
    set_window_bounds,
    switch_to_app,
)


pyautogui.FAILSAFE = FAILSAFE_ENABLED
pyautogui.PAUSE = 0


class WindowsBridge:
    def __init__(self) -> None:
        self.snapshots = SnapshotStore()

    def health(self) -> dict[str, Any]:
        width, height = pyautogui.size()
        return {
            "status": "ok",
            "screen_size": {"width": width, "height": height},
            "failsafe": pyautogui.FAILSAFE,
        }

    def list_screens(self) -> list[dict[str, int]]:
        return list_monitors()

    def list_windows(self) -> list[dict[str, Any]]:
        return list_windows()

    def list_apps(self) -> list[dict[str, Any]]:
        return list_apps()

    def get_snapshot(self, snapshot_id_value: str) -> dict[str, Any]:
        snapshot = self.snapshots.get(snapshot_id_value)
        if snapshot is None:
            raise RuntimeError(f"Snapshot '{snapshot_id_value}' was not found.")
        return snapshot

    def _monitor_spec(self, monitor_index: int) -> dict[str, int]:
        with mss.mss() as sct:
            monitors = sct.monitors
            if monitor_index < 0 or monitor_index >= len(monitors):
                raise RuntimeError(f"Monitor index must be between 0 and {len(monitors) - 1}.")
            return monitors[monitor_index]

    def _capture_rect(self, rect: dict[str, int], image_format: str) -> bytes:
        with mss.mss() as sct:
            shot = sct.grab(rect)
            frame = np.array(shot)[:, :, :3]
            success, encoded = cv2.imencode(
                ".jpg" if image_format == "jpeg" else ".png",
                frame,
                [int(cv2.IMWRITE_JPEG_QUALITY), JPEG_QUALITY] if image_format == "jpeg" else [],
            )
            if not success:
                raise RuntimeError("Failed to encode capture.")
            return encoded.tobytes()

    def _save_capture(self, image_bytes: bytes, filename: str) -> Path:
        path = SNAPSHOTS_DIR / filename
        path.write_bytes(image_bytes)
        return path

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

    def _compact_capture(self, capture: dict[str, Any] | None) -> dict[str, Any] | None:
        if capture is None:
            return None
        if "screenshot" in capture:
            screenshot = capture["screenshot"]
            compact = {
                "snapshot_id": capture.get("snapshot_id"),
                "kind": "snapshot",
                "mode": capture.get("target", {}).get("mode"),
                "bounds": capture.get("bounds"),
                "format": screenshot.get("format"),
                "image_path": screenshot.get("path"),
                "image_url": self._capture_url(screenshot.get("path", "")),
                "window": self._window_summary(capture.get("target", {}).get("window")),
                "monitor": capture.get("target", {}).get("monitor"),
            }
            if screenshot.get("base64"):
                compact["base64"] = screenshot["base64"]
            if capture.get("tree") is not None:
                compact["tree"] = capture["tree"]
            return compact
        compact = {
            "snapshot_id": capture.get("snapshot_id"),
            "kind": "image",
            "mode": capture.get("mode"),
            "bounds": capture.get("bounds"),
            "format": capture.get("format"),
            "image_path": capture.get("path"),
            "image_url": self._capture_url(capture.get("path", "")),
            "window": self._window_summary(capture.get("window")),
            "monitor": capture.get("monitor"),
        }
        if capture.get("base64"):
            compact["base64"] = capture["base64"]
        return compact

    def _compact_action_result(self, action_type: str, result: dict[str, Any]) -> dict[str, Any]:
        compact = {
            "step": result.get("step"),
            "type": action_type,
            "ok": result.get("ok", True),
        }
        for key in ("x", "y", "button", "clicks", "typed_length", "method", "waited_seconds", "key", "keys", "scroll_x", "scroll_y"):
            if key in result:
                compact[key] = result[key]
        if action_type == "screenshot" and result.get("requested_capture"):
            compact["requested_capture"] = True
        if action_type == "drag" and "path" in result:
            compact["path"] = result["path"]
        return compact

    def screenshot(self, payload: ScreenshotRequest) -> dict[str, Any]:
        response: dict[str, Any]
        if payload.mode == "desktop":
            monitor = self._monitor_spec(0)
            image_bytes = self._capture_rect(monitor, payload.format)
            filename = timestamp_slug("desktop", "jpg" if payload.format == "jpeg" else "png")
            path = self._save_capture(image_bytes, filename)
            response = {
                "ok": True,
                "filename": filename,
                "path": str(path),
                "mode": "desktop",
                "monitor": 0,
                "monitor_bounds": get_monitor(0)["bounds"],
                "bounds": get_monitor(0)["bounds"],
                "format": payload.format,
            }
        elif payload.mode == "monitor":
            monitor = self._monitor_spec(payload.monitor)
            image_bytes = self._capture_rect(monitor, payload.format)
            filename = timestamp_slug("monitor", "jpg" if payload.format == "jpeg" else "png")
            path = self._save_capture(image_bytes, filename)
            response = {
                "ok": True,
                "filename": filename,
                "path": str(path),
                "mode": "monitor",
                "monitor": payload.monitor,
                "monitor_bounds": get_monitor(payload.monitor)["bounds"],
                "bounds": get_monitor(payload.monitor)["bounds"],
                "format": payload.format,
            }
        else:
            if payload.mode == "active_window":
                window = get_foreground_window()
            else:
                window = resolve_window({"hwnd": payload.hwnd, "title_contains": payload.title_contains})
            path = self._capture_window(int(window["hwnd"]), payload.format)
            image_bytes = path.read_bytes()
            response = {
                "ok": True,
                "filename": path.name,
                "path": str(path),
                "mode": payload.mode,
                "window": window,
                "bounds": window["bounds"],
                "format": payload.format,
            }
        snap_id = snapshot_id()
        snapshot_record = {
            "snapshot_id": snap_id,
            "created_at": utc_now_iso(),
            "target": {
                "mode": response["mode"],
                "window": response.get("window"),
                "monitor": response.get("monitor"),
            },
            "screenshot": {
                "filename": response["filename"],
                "path": response["path"],
                "format": response["format"],
            },
            "bounds": response["bounds"],
            "tree": None,
        }
        self.snapshots.put(snap_id, snapshot_record)
        write_json(SNAPSHOTS_DIR / f"{snap_id}.json", snapshot_record)
        response["snapshot_id"] = snap_id
        response["coordinate_space"] = "snapshot"
        if payload.return_base64:
            response["base64"] = base64.b64encode(image_bytes).decode("ascii")
        return response

    def screenshot_region(self, payload: RegionScreenshotRequest) -> dict[str, Any]:
        rect = {
            "left": payload.left,
            "top": payload.top,
            "width": payload.width,
            "height": payload.height,
        }
        image_bytes = self._capture_rect(rect, payload.format)
        filename = timestamp_slug("region", "jpg" if payload.format == "jpeg" else "png")
        path = self._save_capture(image_bytes, filename)
        response: dict[str, Any] = {
            "ok": True,
            "filename": filename,
            "path": str(path),
            "region": {
                "left": payload.left,
                "top": payload.top,
                "width": payload.width,
                "height": payload.height,
                "right": payload.left + payload.width,
                "bottom": payload.top + payload.height,
            },
            "format": payload.format,
        }
        if payload.return_base64:
            response["base64"] = base64.b64encode(image_bytes).decode("ascii")
        return response

    def record_video(self, payload: RecordVideoRequest) -> dict[str, Any]:
        monitor = self._monitor_spec(payload.monitor)
        monitor_meta = get_monitor(payload.monitor)
        filename = timestamp_slug("recording", "mp4")
        path = VIDEOS_DIR / filename
        writer = cv2.VideoWriter(
            str(path),
            cv2.VideoWriter_fourcc(*"mp4v"),
            float(payload.fps),
            (monitor["width"], monitor["height"]),
        )
        if not writer.isOpened():
            raise RuntimeError("Unable to open video writer.")
        total_frames = max(1, int(payload.duration_seconds * payload.fps))
        seconds_per_frame = 1.0 / payload.fps
        try:
            with mss.mss() as sct:
                for _ in range(total_frames):
                    started = cv2.getTickCount()
                    shot = sct.grab(monitor)
                    frame = np.array(shot)[:, :, :3]
                    writer.write(frame)
                    elapsed = (cv2.getTickCount() - started) / cv2.getTickFrequency()
                    short_sleep(max(0.0, seconds_per_frame - elapsed))
        finally:
            writer.release()
        return {
            "ok": True,
            "filename": filename,
            "path": str(path),
            "duration_seconds": payload.duration_seconds,
            "fps": payload.fps,
            "monitor": payload.monitor,
            "monitor_bounds": monitor_meta["bounds"],
        }

    def record_region(self, payload: RegionRecordRequest) -> dict[str, Any]:
        rect = {
            "left": payload.left,
            "top": payload.top,
            "width": payload.width,
            "height": payload.height,
        }
        filename = timestamp_slug("region_recording", "mp4")
        path = VIDEOS_DIR / filename
        writer = cv2.VideoWriter(
            str(path),
            cv2.VideoWriter_fourcc(*"mp4v"),
            float(payload.fps),
            (payload.width, payload.height),
        )
        if not writer.isOpened():
            raise RuntimeError("Unable to open video writer.")
        total_frames = max(1, int(payload.duration_seconds * payload.fps))
        seconds_per_frame = 1.0 / payload.fps
        try:
            with mss.mss() as sct:
                for _ in range(total_frames):
                    started = cv2.getTickCount()
                    shot = sct.grab(rect)
                    frame = np.array(shot)[:, :, :3]
                    writer.write(frame)
                    elapsed = (cv2.getTickCount() - started) / cv2.getTickFrequency()
                    short_sleep(max(0.0, seconds_per_frame - elapsed))
        finally:
            writer.release()
        return {
            "ok": True,
            "filename": filename,
            "path": str(path),
            "duration_seconds": payload.duration_seconds,
            "fps": payload.fps,
            "region": {
                "left": payload.left,
                "top": payload.top,
                "width": payload.width,
                "height": payload.height,
                "right": payload.left + payload.width,
                "bottom": payload.top + payload.height,
            },
        }

    def _capture_window(self, hwnd: int, image_format: str) -> Path:
        window = resolve_window({"hwnd": hwnd})
        bounds = window["bounds"]
        rect = {
            "left": bounds["left"],
            "top": bounds["top"],
            "width": bounds["width"],
            "height": bounds["height"],
        }
        image_bytes = self._capture_rect(rect, image_format)
        filename = timestamp_slug("window", "jpg" if image_format == "jpeg" else "png")
        return self._save_capture(image_bytes, filename)

    def see(self, payload: SeeRequest) -> dict[str, Any]:
        max_depth = min(payload.max_depth, SNAPSHOT_MAX_DEPTH)
        monitor_bounds = None
        if payload.mode == "desktop":
            shot = self.screenshot(ScreenshotRequest(mode="desktop", monitor=0, format=payload.image_format))
            tree = {
                "element_id": "0",
                "name": "Desktop",
                "control_type": "Desktop",
                "automation_id": "",
                "class_name": "",
                "handle": None,
                "enabled": True,
                "visible": True,
                "focused": False,
                "bounds": shot["monitor_bounds"],
                "children": [],
            }
            target = {"mode": "desktop"}
            monitor_bounds = shot["bounds"]
        elif payload.mode == "monitor":
            shot = self.screenshot(ScreenshotRequest(mode="monitor", monitor=payload.monitor, format=payload.image_format))
            tree = {
                "element_id": "0",
                "name": f"Monitor {payload.monitor}",
                "control_type": "Monitor",
                "automation_id": "",
                "class_name": "",
                "handle": None,
                "enabled": True,
                "visible": True,
                "focused": False,
                "bounds": shot["monitor_bounds"],
                "children": [],
            }
            target = {"mode": "monitor", "monitor": payload.monitor}
            monitor_bounds = shot["monitor_bounds"]
        else:
            if payload.mode == "active_window":
                window = get_foreground_window()
            else:
                window = resolve_window({"hwnd": payload.hwnd, "title_contains": payload.title_contains})
            shot_path = self._capture_window(window["hwnd"], payload.image_format)
            tree = snapshot_from_hwnd(int(window["hwnd"]), max_depth=max_depth)
            shot = {
                "filename": shot_path.name,
                "path": str(shot_path),
                "format": payload.image_format,
            }
            target = {"mode": payload.mode, "window": window}
            monitor_bounds = window["bounds"]

        snap_id = snapshot_id()
        record: dict[str, Any] = {
            "snapshot_id": snap_id,
            "created_at": utc_now_iso(),
            "target": target,
            "screenshot": shot,
            "tree": tree,
        }
        if monitor_bounds is not None:
            record["bounds"] = monitor_bounds
        if payload.include_screenshot_base64:
            record["screenshot"]["base64"] = base64.b64encode(Path(shot["path"]).read_bytes()).decode("ascii")
        self.snapshots.put(snap_id, record)
        write_json(SNAPSHOTS_DIR / f"{snap_id}.json", record)
        return record

    def _resolve_node(self, target: ElementQuery | None) -> tuple[dict[str, Any] | None, tuple[int, int] | None]:
        if target is None:
            return None, None
        if target.snapshot_id:
            snapshot = self.get_snapshot(target.snapshot_id)
            if target.x is not None and target.y is not None:
                bounds = snapshot.get("bounds")
                if not bounds:
                    raise RuntimeError("Snapshot coordinates are unavailable for this snapshot.")
                return None, (bounds["left"] + target.x, bounds["top"] + target.y)
            tree = snapshot.get("tree")
            if not tree:
                raise RuntimeError("This snapshot does not contain a UI tree. Use snapshot-local coordinates instead.")
            node = find_in_tree(
                tree,
                element_id=target.element_id,
                automation_id=target.automation_id,
                name=target.name,
                class_name=target.class_name,
                control_type=target.control_type,
            )
            if node is None:
                raise RuntimeError("No matching element was found in the snapshot.")
            bounds = node["bounds"]
            return node, (bounds["center_x"], bounds["center_y"])
        if target.x is not None and target.y is not None:
            return None, (target.x, target.y)
        if target.hwnd:
            window = resolve_window({"hwnd": target.hwnd})
            bounds = window["bounds"]
            return None, (bounds["center_x"], bounds["center_y"])
        if target.name or target.automation_id or target.element_id:
            active = get_foreground_window()
            live_tree = snapshot_from_hwnd(int(active["hwnd"]), max_depth=SNAPSHOT_MAX_DEPTH)
            node = find_in_tree(
                live_tree,
                automation_id=target.automation_id,
                name=target.name,
                class_name=target.class_name,
                control_type=target.control_type,
                element_id=target.element_id,
            )
            if node is None:
                raise RuntimeError("No matching element was found in the active window.")
            bounds = node["bounds"]
            return node, (bounds["center_x"], bounds["center_y"])
        raise RuntimeError("Target must include coordinates or a resolvable element selector.")

    def _normalize_key_name(self, key: str) -> str:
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
            raise RuntimeError("Keypress actions require non-empty key names.")
        upper = normalized.upper()
        if upper in mapping:
            return mapping[upper]
        if upper.startswith("ARROW"):
            return upper.replace("ARROW", "").lower()
        return normalized.lower()

    def _computer_target(
        self,
        payload: ComputerActionBatchRequest,
        action: dict[str, Any],
    ) -> ElementQuery | None:
        x = action.get("x")
        y = action.get("y")
        if x is None or y is None:
            return None
        if payload.snapshot_id:
            return ElementQuery(snapshot_id=payload.snapshot_id, x=int(x), y=int(y))
        return ElementQuery(x=int(x), y=int(y))

    def _computer_capture(self, payload: ComputerActionBatchRequest) -> dict[str, Any] | None:
        if payload.capture_output == "none":
            return None
        if payload.capture_output == "see":
            return self.see(
                SeeRequest(
                    mode=payload.screenshot_mode,
                    hwnd=payload.hwnd,
                    title_contains=payload.title_contains,
                    monitor=payload.monitor,
                    max_depth=payload.max_depth,
                    include_screenshot_base64=payload.include_screenshot_base64,
                )
            )
        return self.screenshot(
            ScreenshotRequest(
                mode=payload.screenshot_mode,
                hwnd=payload.hwnd,
                title_contains=payload.title_contains,
                monitor=payload.monitor,
                return_base64=payload.include_screenshot_base64,
            )
        )

    def _computer_call_output(
        self,
        call_id: str | None,
        capture: dict[str, Any] | None,
    ) -> dict[str, Any] | None:
        if not call_id or capture is None:
            return None
        image_base64 = capture.get("base64")
        if image_base64 is None:
            screenshot = capture.get("screenshot")
            if isinstance(screenshot, dict):
                image_base64 = screenshot.get("base64")
        if not image_base64:
            return None
        image_format = capture.get("format")
        if image_format is None:
            screenshot = capture.get("screenshot")
            if isinstance(screenshot, dict):
                image_format = screenshot.get("format", "png")
        return {
            "type": "computer_call_output",
            "call_id": call_id,
            "output": {
                "type": "computer_screenshot",
                "image_url": f"data:image/{image_format or 'png'};base64,{image_base64}",
                "detail": "original",
            },
        }

    def _clipboard_text_state(self) -> tuple[bool, str | None]:
        try:
            win32clipboard.OpenClipboard()
            count = win32clipboard.CountClipboardFormats()
            if win32clipboard.IsClipboardFormatAvailable(win32con.CF_UNICODETEXT):
                return True, str(win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT))
            return count == 0, None
        finally:
            try:
                win32clipboard.CloseClipboard()
            except Exception:  # noqa: BLE001
                pass

    def _set_clipboard_text(self, text: str) -> None:
        try:
            win32clipboard.OpenClipboard()
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardText(text, win32con.CF_UNICODETEXT)
        finally:
            try:
                win32clipboard.CloseClipboard()
            except Exception:  # noqa: BLE001
                pass

    def _clear_clipboard(self) -> None:
        try:
            win32clipboard.OpenClipboard()
            win32clipboard.EmptyClipboard()
        finally:
            try:
                win32clipboard.CloseClipboard()
            except Exception:  # noqa: BLE001
                pass

    def _type_via_clipboard(self, text: str) -> bool:
        clipboard_safe, previous_text = self._clipboard_text_state()
        if not clipboard_safe:
            return False
        self._set_clipboard_text(text)
        try:
            pyautogui.hotkey("ctrl", "v")
            short_sleep(0.05)
        finally:
            if previous_text is None:
                self._clear_clipboard()
            else:
                self._set_clipboard_text(previous_text)
        return True

    def move(self, payload: MoveRequest) -> dict[str, Any]:
        pyautogui.moveTo(payload.x, payload.y, duration=payload.duration)
        x, y = pyautogui.position()
        return {"ok": True, "x": x, "y": y}

    def click(self, payload: ClickRequest) -> dict[str, Any]:
        _node, point = self._resolve_node(payload.target)
        if point is not None:
            x, y = point
            pyautogui.moveTo(x, y, duration=payload.duration)
            pyautogui.click(x=x, y=y, button=payload.button, clicks=payload.clicks, interval=payload.interval)
        else:
            pyautogui.click(button=payload.button, clicks=payload.clicks, interval=payload.interval)
        x, y = pyautogui.position()
        return {"ok": True, "x": x, "y": y, "button": payload.button, "clicks": payload.clicks}

    def drag(self, payload: DragRequest) -> dict[str, Any]:
        if payload.from_target is not None:
            _, start = self._resolve_node(payload.from_target)
        else:
            start = (payload.start_x, payload.start_y)
        if payload.to_target is not None:
            _, end = self._resolve_node(payload.to_target)
        else:
            end = (payload.end_x, payload.end_y)
        if not start or None in start or not end or None in end:
            raise RuntimeError("Drag requires both a start and end target.")
        pyautogui.moveTo(int(start[0]), int(start[1]), duration=0.0)
        pyautogui.dragTo(int(end[0]), int(end[1]), duration=payload.duration, button=payload.button)
        x, y = pyautogui.position()
        return {"ok": True, "x": x, "y": y, "button": payload.button}

    def scroll(self, payload: ScrollRequest) -> dict[str, Any]:
        _node, point = self._resolve_node(payload.target)
        if point is not None:
            pyautogui.moveTo(point[0], point[1], duration=0.0)
        pyautogui.scroll(payload.clicks)
        x, y = pyautogui.position()
        return {"ok": True, "x": x, "y": y, "clicks": payload.clicks}

    def keypress(self, payload: KeypressRequest) -> dict[str, Any]:
        normalized = [self._normalize_key_name(key) for key in payload.keys]
        if len(normalized) == 1:
            pyautogui.press(normalized[0])
        else:
            pyautogui.hotkey(*normalized)
        return {"ok": True, "keys": normalized}

    def type_text(self, payload: TypeRequest) -> dict[str, Any]:
        if payload.target is not None:
            self.click(ClickRequest(target=payload.target))
        if payload.clear_first:
            pyautogui.hotkey("ctrl", "a")
            pyautogui.press("backspace")
        used_clipboard = False
        if payload.interval == 0.0 and len(payload.text) > 1:
            try:
                used_clipboard = self._type_via_clipboard(payload.text)
            except Exception:  # noqa: BLE001
                used_clipboard = False
        if not used_clipboard:
            interval = payload.interval if payload.interval > 0 else 0.02
            pyautogui.write(payload.text, interval=interval)
        return {
            "ok": True,
            "typed_length": len(payload.text),
            "method": "clipboard_paste" if used_clipboard else "keystrokes",
        }

    def press(self, payload: PressRequest) -> dict[str, Any]:
        pyautogui.press(payload.key, presses=payload.presses, interval=payload.interval)
        return {"ok": True, "key": payload.key, "presses": payload.presses}

    def hotkey(self, payload: HotkeyRequest) -> dict[str, Any]:
        pyautogui.hotkey(*payload.keys)
        return {"ok": True, "keys": payload.keys}

    def wait(self, payload: WaitRequest) -> dict[str, Any]:
        short_sleep(payload.seconds)
        return {"ok": True, "waited_seconds": payload.seconds}

    def run(self, payload: RunRequest) -> dict[str, Any]:
        results: list[dict[str, Any]] = []
        for index, step in enumerate(payload.steps, start=1):
            if step.action == "move":
                result = self.move(MoveRequest(**step.params))
            elif step.action == "click":
                result = self.click(ClickRequest(**step.params))
            elif step.action == "double_click":
                double_click_params = dict(step.params)
                double_click_params["clicks"] = 2
                result = self.click(ClickRequest(**double_click_params))
            elif step.action == "drag":
                result = self.drag(DragRequest(**step.params))
            elif step.action == "scroll":
                result = self.scroll(ScrollRequest(**step.params))
            elif step.action == "screenshot":
                result = self.screenshot(ScreenshotRequest(**step.params))
            elif step.action == "screenshot_region":
                result = self.screenshot_region(RegionScreenshotRequest(**step.params))
            elif step.action == "see":
                result = self.see(SeeRequest(**step.params))
            elif step.action == "keypress":
                result = self.keypress(KeypressRequest(**step.params))
            elif step.action == "record":
                result = self.record_video(RecordVideoRequest(**step.params))
            elif step.action == "record_region":
                result = self.record_region(RegionRecordRequest(**step.params))
            elif step.action == "type":
                result = self.type_text(TypeRequest(**step.params))
            elif step.action == "press":
                result = self.press(PressRequest(**step.params))
            elif step.action == "hotkey":
                result = self.hotkey(HotkeyRequest(**step.params))
            elif step.action == "wait":
                result = self.wait(WaitRequest(**step.params))
            else:
                raise RuntimeError(f"Unsupported action: {step.action}")
            result["step"] = index
            results.append(result)
        return {"ok": True, "results": results}

    def run_computer_actions(self, payload: ComputerActionBatchRequest) -> dict[str, Any]:
        results: list[dict[str, Any]] = []
        for index, action in enumerate(payload.actions, start=1):
            action_type = str(action.get("type", "")).strip()
            if not action_type:
                raise RuntimeError("Each computer action requires a non-empty 'type'.")
            if action_type == "click":
                result = self.click(
                    ClickRequest(
                        target=self._computer_target(payload, action),
                        button=str(action.get("button", "left")),
                    )
                )
            elif action_type == "double_click":
                result = self.click(
                    ClickRequest(
                        target=self._computer_target(payload, action),
                        button=str(action.get("button", "left")),
                        clicks=2,
                    )
                )
            elif action_type == "move":
                target = self._computer_target(payload, action)
                if target is None:
                    raise RuntimeError("Move actions require x and y.")
                _, point = self._resolve_node(target)
                if point is None:
                    raise RuntimeError("Move actions require coordinates.")
                result = self.move(MoveRequest(x=int(point[0]), y=int(point[1])))
            elif action_type == "drag":
                path = action.get("path")
                if isinstance(path, list) and len(path) >= 2:
                    points = []
                    for point in path:
                        point_target = self._computer_target(
                            payload,
                            {"x": point.get("x"), "y": point.get("y")},
                        )
                        if point_target is None:
                            raise RuntimeError("Drag path entries require x and y.")
                        _, resolved = self._resolve_node(point_target)
                        if resolved is None:
                            raise RuntimeError("Drag path coordinates could not be resolved.")
                        points.append((int(resolved[0]), int(resolved[1])))
                    pyautogui.moveTo(points[0][0], points[0][1], duration=0.0)
                    pyautogui.mouseDown(button=str(action.get("button", "left")))
                    try:
                        for x, y in points[1:]:
                            pyautogui.moveTo(x, y, duration=0.15)
                    finally:
                        pyautogui.mouseUp(button=str(action.get("button", "left")))
                    result = {"ok": True, "path": points, "button": str(action.get("button", "left"))}
                else:
                    start_x = action.get("x", action.get("start_x"))
                    start_y = action.get("y", action.get("start_y"))
                    end_x = action.get("end_x")
                    end_y = action.get("end_y")
                    if None in (start_x, start_y, end_x, end_y):
                        raise RuntimeError("Drag actions require x/y and end_x/end_y, or a path.")
                    from_target = self._computer_target(payload, {"x": start_x, "y": start_y})
                    to_target = self._computer_target(payload, {"x": end_x, "y": end_y})
                    result = self.drag(
                        DragRequest(
                            from_target=from_target,
                            to_target=to_target,
                            button=str(action.get("button", "left")),
                            duration=float(action.get("duration", 0.5)),
                        )
                    )
            elif action_type == "scroll":
                target = self._computer_target(payload, action)
                if target is not None:
                    _, point = self._resolve_node(target)
                    if point is not None:
                        pyautogui.moveTo(point[0], point[1], duration=0.0)
                scroll_x = int(action.get("scrollX", action.get("scroll_x", 0)) or 0)
                scroll_y = int(action.get("scrollY", action.get("scroll_y", 0)) or 0)
                if scroll_y:
                    pyautogui.scroll(scroll_y)
                if scroll_x:
                    pyautogui.hscroll(scroll_x)
                x, y = pyautogui.position()
                result = {"ok": True, "x": x, "y": y, "scroll_x": scroll_x, "scroll_y": scroll_y}
            elif action_type == "keypress":
                keys = action.get("keys")
                if not isinstance(keys, list):
                    raise RuntimeError("Keypress actions require a 'keys' array.")
                result = self.keypress(KeypressRequest(keys=[str(key) for key in keys]))
            elif action_type == "type":
                text = action.get("text")
                if not isinstance(text, str) or not text:
                    raise RuntimeError("Type actions require non-empty text.")
                target = self._computer_target(payload, action)
                result = self.type_text(
                    TypeRequest(
                        text=text,
                        target=target,
                        clear_first=bool(action.get("clear_first", False)),
                        interval=float(action.get("interval", 0.0)),
                    )
                )
            elif action_type == "wait":
                result = self.wait(WaitRequest(seconds=float(action.get("seconds", 2.0))))
            elif action_type == "screenshot":
                result = {"ok": True, "requested_capture": True}
            else:
                raise RuntimeError(f"Unsupported computer action: {action_type}")
            result["step"] = index
            result["type"] = action_type
            results.append(result)

        capture = self._computer_capture(payload)
        response: dict[str, Any] = {
            "ok": True,
            "snapshot_id": capture.get("snapshot_id") if capture else None,
            "coordinate_space": "snapshot" if payload.snapshot_id else "screen",
            "results": [self._compact_action_result(item["type"], item) for item in results] if payload.compact else results,
            "capture": self._compact_capture(capture) if payload.compact else capture,
        }
        if not payload.include_step_results:
            response.pop("results", None)
        computer_call_output = self._computer_call_output(payload.call_id, capture)
        if computer_call_output is not None:
            response["computer_call_output"] = computer_call_output
        return response

    def focus_window(self, selector: dict[str, Any]) -> dict[str, Any]:
        window = resolve_window(selector)
        return focus_window(int(window["hwnd"]))

    def move_window(self, payload: WindowMoveRequest) -> dict[str, Any]:
        window = resolve_window(payload.selector.model_dump())
        bounds = window["bounds"]
        return set_window_bounds(int(window["hwnd"]), payload.left, payload.top, bounds["width"], bounds["height"])

    def resize_window(self, payload: WindowResizeRequest) -> dict[str, Any]:
        window = resolve_window(payload.selector.model_dump())
        bounds = window["bounds"]
        return set_window_bounds(int(window["hwnd"]), bounds["left"], bounds["top"], payload.width, payload.height)

    def set_window_bounds(self, payload: WindowBoundsRequest) -> dict[str, Any]:
        window = resolve_window(payload.selector.model_dump())
        return set_window_bounds(int(window["hwnd"]), payload.left, payload.top, payload.width, payload.height)

    def get_window_monitor(self, selector: dict[str, Any]) -> dict[str, Any]:
        window = resolve_window(selector)
        monitor = get_window_monitor(int(window["hwnd"]))
        return {"window": window, "monitor": monitor}

    def move_window_to_monitor(self, payload: WindowMoveToMonitorRequest) -> dict[str, Any]:
        window = resolve_window(payload.selector.model_dump())
        return move_window_to_monitor(
            int(window["hwnd"]),
            payload.monitor,
            position=payload.position,
            use_work_area=payload.use_work_area,
        )

    def set_window_state(self, payload: WindowStateRequest) -> dict[str, Any]:
        window = resolve_window(payload.selector.model_dump())
        return set_window_state(int(window["hwnd"]), payload.state)

    def close_window(self, selector: dict[str, Any]) -> dict[str, Any]:
        window = resolve_window(selector)
        return close_window(int(window["hwnd"]))

    def launch_app(self, payload: AppLaunchRequest) -> dict[str, Any]:
        return launch_app(payload.command, payload.cwd)

    def switch_app(self, selector: dict[str, Any]) -> dict[str, Any]:
        return switch_to_app(selector)


bridge = WindowsBridge()
