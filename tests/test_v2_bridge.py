from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np

from windows_bridge.bridge import WindowsBridge
from windows_bridge.models import ActRequest, AppCommandRequest, ClipboardCommandRequest, FileCommandRequest, ObserveRequest, WindowCommandRequest
from windows_bridge.services.action_service import ActionService
from windows_bridge.services.clipboard_service import ClipboardService
from windows_bridge.services.file_service import FileService
from windows_bridge.services.observation_service import ObservationService
from windows_bridge.services.system_service import SystemService
from windows_bridge.storage import SessionStore
from windows_bridge.utils import observation_id, utc_now_iso


def _observation_record(session_id: str, obs_id: str, *, left: int, top: int, scope: str = "active_window") -> dict:
    return {
        "session_id": session_id,
        "observation_id": obs_id,
        "created_at": utc_now_iso(),
        "target": {
            "scope": scope,
            "window": {"hwnd": 123, "title": "Example", "pid": 999, "state": "normal"},
            "monitor": {"index": 1},
            "window_selector": {"hwnd": 123},
        },
        "capture": {
            "kind": "observation",
            "mode": scope,
            "image_path": "C:\\fake.png",
            "image_url": "/captures/fake.png",
            "bounds": {
                "left": left,
                "top": top,
                "right": left + 500,
                "bottom": top + 300,
                "width": 500,
                "height": 300,
                "center_x": left + 250,
                "center_y": top + 150,
            },
        },
        "config": {
            "session_id": session_id,
            "scope": scope,
            "window_selector": {"hwnd": 123},
            "monitor": 1,
            "include_tree": False,
            "include_ocr": False,
            "browser_mode": False,
            "include_elements": False,
            "include_clickable_candidates": False,
            "include_regions": False,
            "include_summary": False,
            "debug_overlay": False,
            "image_format": "png",
            "image_quality": 85,
        },
    }


class FakeObservationService:
    def __init__(self, sessions: SessionStore) -> None:
        self.sessions = sessions
        self.counter = 0

    def observe(self, payload: ObserveRequest, *, resolved_session_id: str) -> dict:
        self.counter += 1
        record = _observation_record(
            resolved_session_id,
            observation_id(),
            left=100 * self.counter,
            top=50 * self.counter,
            scope=payload.scope,
        )
        self.sessions.put_observation(resolved_session_id, record["observation_id"], record)
        return record


class FakeClipboardService:
    def __init__(self, paste_result: bool = True) -> None:
        self.paste_result = paste_result
        self.last_text: str | None = None

    def paste_text(self, text: str) -> bool:
        self.last_text = text
        return self.paste_result

    def paste_html(self, text: str) -> bool:
        self.last_text = text
        return self.paste_result

    def get(self, format: str = "plain") -> dict:
        return {"text": self.last_text, "has_text": self.last_text is not None, "format_count": 0, "format": format}

    def set(self, text: str, format: str = "plain") -> dict:
        self.last_text = text
        return {"text": text, "length": len(text), "format": format}

    def clear(self) -> dict:
        self.last_text = None
        return {"cleared": True}


class ActionServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.sessions = SessionStore()
        self.clipboard = FakeClipboardService()
        self.observations = FakeObservationService(self.sessions)
        self.service = ActionService(self.sessions, self.observations, self.clipboard)

    def test_session_local_coordinate_translation_for_active_window_monitor_and_desktop(self) -> None:
        for scope, left, top in (("active_window", 20, 30), ("monitor", 200, 150), ("desktop", 400, 300)):
            session = f"session-{scope}"
            obs = _observation_record(session, observation_id(), left=left, top=top, scope=scope)
            self.sessions.put_observation(session, obs["observation_id"], obs)
            with (
                patch("windows_bridge.services.action_service.pyautogui.moveTo") as move_to,
                patch("windows_bridge.services.action_service.pyautogui.click"),
            ):
                self.service.act(
                    ActRequest(
                        session_id=session,
                        actions=[{"type": "click", "x": 10, "y": 15}],
                        capture_after=False,
                    )
                )
                move_to.assert_called_with(left + 10, top + 15, duration=0.0)

    def test_act_defaults_to_latest_observation(self) -> None:
        first = _observation_record("session-1", "obs-old", left=10, top=10)
        second = _observation_record("session-1", "obs-new", left=100, top=200)
        self.sessions.put_observation("session-1", "obs-old", first)
        self.sessions.put_observation("session-1", "obs-new", second)
        with (
            patch("windows_bridge.services.action_service.pyautogui.moveTo") as move_to,
            patch("windows_bridge.services.action_service.pyautogui.click"),
        ):
            self.service.act(
                ActRequest(
                    session_id="session-1",
                    actions=[{"type": "click", "x": 5, "y": 7}],
                    capture_after=False,
                )
            )
            move_to.assert_called_with(105, 207, duration=0.0)

    def test_type_prefers_clipboard_fallback(self) -> None:
        obs = _observation_record("session-type", observation_id(), left=0, top=0)
        self.sessions.put_observation("session-type", obs["observation_id"], obs)
        with (
            patch("windows_bridge.services.action_service.pyautogui.click"),
            patch("windows_bridge.services.action_service.pyautogui.write") as write_text,
        ):
            response = self.service.act(
                ActRequest(
                    session_id="session-type",
                    actions=[{"type": "type", "text": "https://example.com"}],
                    capture_after=False,
                )
            )
            self.assertEqual(response["result"]["results"][0]["method"], "clipboard_paste")
            write_text.assert_not_called()

    def test_observe_then_act_returns_new_observation_when_capture_after_true(self) -> None:
        bridge = WindowsBridge()
        bridge.observation_service = FakeObservationService(bridge.sessions)
        bridge.clipboard_service = FakeClipboardService()
        bridge.action_service = ActionService(bridge.sessions, bridge.observation_service, bridge.clipboard_service)
        first = bridge.observe(ObserveRequest(scope="active_window"))
        with (
            patch("windows_bridge.services.action_service.pyautogui.moveTo"),
            patch("windows_bridge.services.action_service.pyautogui.click"),
        ):
            second = bridge.act(
                ActRequest(
                    session_id=first["session_id"],
                    actions=[{"type": "click", "x": 10, "y": 10}],
                )
            )
        self.assertNotEqual(first["observation_id"], second["observation_id"])
        self.assertIn("capture", second)

    def test_click_text_uses_observation_local_candidates(self) -> None:
        obs = _observation_record("session-text", observation_id(), left=100, top=50)
        obs["capture"]["ocr"] = [
            {
                "id": "ocr_publish",
                "text": "Publish",
                "confidence": 0.98,
                "bounds": {"left": 20, "top": 10, "right": 80, "bottom": 30, "width": 60, "height": 20, "center_x": 50, "center_y": 20},
                "line_id": "ocr_line_0",
                "block_id": "ocr_block_0",
                "source": "ocr",
            }
        ]
        obs["capture"]["clickable_candidates"] = [
            {
                "id": "candidate:ocr_publish",
                "label": "Publish",
                "bounds": {"left": 20, "top": 10, "right": 80, "bottom": 30, "width": 60, "height": 20, "center_x": 50, "center_y": 20},
                "confidence": 0.98,
                "source": "ocr",
                "role": "text",
                "target_id": "ocr_publish",
                "coordinate_space": "observation",
            }
        ]
        self.sessions.put_observation("session-text", obs["observation_id"], obs)
        with patch("windows_bridge.services.action_service.pyautogui.click") as click:
            self.service.act(
                ActRequest(
                    session_id="session-text",
                    actions=[{"type": "click_text", "text": "Publish"}],
                    capture_after=False,
                )
            )
            click.assert_called_with(x=150, y=70, button="left", clicks=1, interval=0.0)

    def test_type_into_text_near_targets_editable_element(self) -> None:
        obs = _observation_record("session-form", observation_id(), left=100, top=50)
        obs["capture"]["ocr"] = [
            {
                "id": "ocr_email",
                "text": "Email",
                "confidence": 0.95,
                "bounds": {"left": 10, "top": 10, "right": 60, "bottom": 30, "width": 50, "height": 20, "center_x": 35, "center_y": 20},
                "line_id": "ocr_line_0",
                "block_id": "ocr_block_0",
                "source": "ocr",
            }
        ]
        obs["capture"]["browser"] = {
            "supported": True,
            "elements": [
                {
                    "id": "browser:email-input",
                    "source": "browser",
                    "role": "edit",
                    "name": "Email input",
                    "value": "",
                    "bounds": {"left": 80, "top": 8, "right": 220, "bottom": 34, "width": 140, "height": 26, "center_x": 150, "center_y": 21},
                    "confidence": 1.0,
                    "clickable": False,
                    "editable": True,
                    "enabled": True,
                    "visible": True,
                    "parent_id": None,
                    "region_id": None,
                    "coordinate_space": "observation",
                    "target": None,
                }
            ],
        }
        self.sessions.put_observation("session-form", obs["observation_id"], obs)
        with (
            patch("windows_bridge.services.action_service.pyautogui.click") as click,
            patch.object(self.clipboard, "paste_text", return_value=True) as paste_text,
        ):
            self.service.act(
                ActRequest(
                    session_id="session-form",
                    actions=[{"type": "type_into_text_near", "text": "Email", "value": "user@example.com"}],
                    capture_after=False,
                )
            )
            click.assert_called_with(250, 71)
            paste_text.assert_called_once_with("user@example.com")

    def test_wait_for_text_reobserves_until_match(self) -> None:
        initial = _observation_record("session-wait", observation_id(), left=0, top=0)
        matched = _observation_record("session-wait", observation_id(), left=0, top=0)
        matched["capture"]["ocr"] = [
            {
                "id": "ocr_ready",
                "text": "Ready",
                "confidence": 0.9,
                "bounds": {"left": 0, "top": 0, "right": 50, "bottom": 20, "width": 50, "height": 20, "center_x": 25, "center_y": 10},
                "line_id": "ocr_line_0",
                "block_id": "ocr_block_0",
                "source": "ocr",
            }
        ]
        self.sessions.put_observation("session-wait", initial["observation_id"], initial)
        with patch.object(self.service, "_reobserve", return_value=matched) as reobserve:
            response = self.service.act(
                ActRequest(
                    session_id="session-wait",
                    actions=[{"type": "wait_for_text", "text": "Ready", "timeout": 1, "poll_interval": 0}],
                    capture_after=False,
                )
            )
            self.assertEqual(response["result"]["results"][0]["matched_text"], "Ready")
            reobserve.assert_called_once()


class BridgeShapeTests(unittest.TestCase):
    def test_compact_response_shaping_for_public_surfaces(self) -> None:
        bridge = WindowsBridge()
        bridge.observation_service.observe = MagicMock(
            return_value={
                "observation_id": "obs_123",
                "target": {"scope": "active_window"},
                "capture": {"kind": "observation", "image_url": "/captures/test.png", "bounds": {"left": 0, "top": 0}},
            }
        )
        bridge.action_service.act = MagicMock(
            return_value={
                "session_id": "session_123",
                "observation_id": "obs_124",
                "result": {"actions_executed": 1, "results": [{"step": 1, "type": "click", "ok": True}]},
                "capture": {"kind": "observation", "image_url": "/captures/after.png"},
            }
        )
        bridge.system_service.window = MagicMock(return_value={"window": {"hwnd": 1, "state": "normal"}})
        bridge.system_service.app = MagicMock(return_value={"apps": []})
        bridge.clipboard_service.get = MagicMock(return_value={"text": "hello", "has_text": True, "format_count": 1})
        bridge.file_service.handle = MagicMock(return_value={"path": "C:\\temp", "exists": True})

        observe_response = bridge.observe(ObserveRequest())
        act_response = bridge.act(ActRequest(session_id="session_123", actions=[{"type": "wait", "seconds": 0}], capture_after=False))
        window_response = bridge.window(WindowCommandRequest(command="list"))
        app_response = bridge.app(AppCommandRequest(command="list"))
        clipboard_response = bridge.clipboard(ClipboardCommandRequest(command="get"))
        file_response = bridge.file(FileCommandRequest(command="exists", path="C:\\temp"))

        self.assertTrue(observe_response["ok"])
        self.assertIn("capture", observe_response)
        self.assertTrue(act_response["ok"])
        self.assertIn("result", act_response)
        self.assertEqual(window_response["result"]["window"]["state"], "normal")
        self.assertIn("apps", app_response["result"])
        self.assertNotIn("format_count", clipboard_response["result"])
        self.assertTrue(file_response["result"]["exists"])


class SystemServiceTests(unittest.TestCase):
    def test_window_state_commands_dispatch(self) -> None:
        service = SystemService()
        with (
            patch("windows_bridge.services.system_service.resolve_window", return_value={"hwnd": 10, "bounds": {"left": 0, "top": 0, "width": 100, "height": 100}}),
            patch("windows_bridge.services.system_service.set_window_state", side_effect=lambda hwnd, state: {"window": {"hwnd": hwnd, "state": state}}),
        ):
            self.assertEqual(service.window(WindowCommandRequest(command="minimize", selector={"hwnd": 10}))["window"]["state"], "minimize")
            self.assertEqual(service.window(WindowCommandRequest(command="maximize", selector={"hwnd": 10}))["window"]["state"], "maximize")
            self.assertEqual(service.window(WindowCommandRequest(command="restore", selector={"hwnd": 10}))["window"]["state"], "restore")

    def test_move_window_to_another_monitor_dispatches(self) -> None:
        service = SystemService()
        with (
            patch("windows_bridge.services.system_service.resolve_window", return_value={"hwnd": 10, "bounds": {"left": 0, "top": 0, "width": 100, "height": 100}}),
            patch("windows_bridge.services.system_service.move_window_to_monitor", return_value={"hwnd": 10, "state": "normal", "monitor": {"index": 2}}),
        ):
            response = service.window(
                WindowCommandRequest(command="move_to_monitor", selector={"hwnd": 10}, monitor=2, position="center")
            )
            self.assertEqual(response["window"]["monitor"]["index"], 2)

    def test_focus_tab_dispatches_browser_response(self) -> None:
        service = SystemService()
        with (
            patch("windows_bridge.services.system_service.resolve_window", return_value={"hwnd": 10, "bounds": {"left": 0, "top": 0, "width": 100, "height": 100}}),
            patch("windows_bridge.services.system_service.focus_tab", return_value={"window": {"hwnd": 10}, "browser": {"supported": True, "tab_count": 3}}),
        ):
            response = service.window(WindowCommandRequest(command="focus_tab", selector={"hwnd": 10, "title_contains": "Home"}))
            self.assertTrue(response["browser"]["supported"])
            self.assertEqual(response["browser"]["tab_count"], 3)


class ObservationServiceTests(unittest.TestCase):
    def test_observe_includes_enriched_metadata(self) -> None:
        class FakeOCRProvider:
            available = True

            def extract(self, image: np.ndarray) -> list[dict]:
                return [
                    {
                        "id": "ocr_publish",
                        "text": "Publish",
                        "confidence": 0.98,
                        "bounds": {"left": 20, "top": 12, "right": 90, "bottom": 36, "width": 70, "height": 24, "center_x": 55, "center_y": 24},
                        "line_id": "ocr_line_0",
                        "block_id": "ocr_block_0",
                        "source": "ocr",
                    }
                ]

        sessions = SessionStore()
        service = ObservationService(sessions, ocr_service=MagicMock(extract=FakeOCRProvider().extract, available=True))
        tree = {
            "element_id": "0",
            "name": "Chrome",
            "control_type": "Window",
            "automation_id": "",
            "class_name": "Chrome_WidgetWin_1",
            "value": "",
            "handle": 1,
            "enabled": True,
            "visible": True,
            "focused": True,
            "bounds": {"left": 100, "top": 200, "right": 500, "bottom": 500, "width": 400, "height": 300, "center_x": 300, "center_y": 350},
            "children": [
                {
                    "element_id": "0/0",
                    "name": "Publish",
                    "control_type": "Button",
                    "automation_id": "publish",
                    "class_name": "Button",
                    "value": "",
                    "handle": None,
                    "enabled": True,
                    "visible": True,
                    "focused": False,
                    "bounds": {"left": 120, "top": 220, "right": 220, "bottom": 250, "width": 100, "height": 30, "center_x": 170, "center_y": 235},
                    "children": [],
                }
            ],
        }
        fake_window = {
            "hwnd": 1,
            "title": "Home - Google Chrome",
            "pid": 999,
            "state": "normal",
            "process_name": "chrome.exe",
            "exe": "chrome.exe",
            "monitor": {"index": 1},
            "bounds": {"left": 100, "top": 200, "right": 500, "bottom": 500, "width": 400, "height": 300, "center_x": 300, "center_y": 350},
        }
        with (
            patch.object(service, "_resolve_target", return_value=({"scope": "active_window", "window": {"hwnd": 1, "title": "Home - Google Chrome", "pid": 999, "state": "normal"}, "monitor": {"index": 1}, "window_selector": {"hwnd": 1}}, fake_window, fake_window["bounds"])),
            patch.object(service, "_encode_rect", return_value=(b"png", np.zeros((300, 400, 3), dtype=np.uint8))),
            patch.object(service, "_save_capture", return_value=Path("C:\\temp\\observation.png")),
            patch.object(service, "_build_tree", return_value=tree),
            patch("windows_bridge.services.observation_service.extract_browser_metadata", return_value={"supported": True, "reason": None, "app": "chrome", "page_title": "Home", "current_url": "https://example.com", "scroll": {"x": 0, "y": 0}, "iframes": [], "tab_count": 1, "active_tab_title": "Home", "elements": []}),
        ):
            record = service.observe(
                ObserveRequest(
                    scope="active_window",
                    include_ocr=True,
                    include_elements=True,
                    include_clickable_candidates=True,
                    include_regions=True,
                    include_summary=True,
                    browser_mode=True,
                ),
                resolved_session_id="session-enriched",
            )
        capture = record["capture"]
        self.assertEqual(capture["ocr"][0]["text"], "Publish")
        self.assertTrue(capture["browser"]["supported"])
        self.assertTrue(capture["elements"])
        self.assertTrue(capture["clickable_candidates"])
        self.assertTrue(capture["regions"])
        self.assertIn("buttons", capture["summary"])


class FileServiceTests(unittest.TestCase):
    def test_file_commands_on_temp_workspace(self) -> None:
        service = FileService()
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            folder = root / "docs"
            file_path = folder / "notes.txt"
            moved_path = root / "moved.txt"
            copied_path = root / "copied.txt"

            service.handle("mkdir", str(folder), None, None, False)
            service.handle("write_text", str(file_path), None, "hello", False)
            service.handle("append_text", str(file_path), None, " world", False)
            contents = service.handle("read_text", str(file_path), None, None, False)
            listing = service.handle("list", str(folder), None, None, False)
            exists = service.handle("exists", str(file_path), None, None, False)
            moved = service.handle("move", str(file_path), str(moved_path), None, False)
            copied = service.handle("copy", str(moved_path), str(copied_path), None, False)
            with patch("windows_bridge.services.file_service.os.startfile") as startfile:
                opened = service.handle("open", str(copied_path), None, None, False)
                startfile.assert_called_once()

            self.assertEqual(contents["text"], "hello world")
            self.assertEqual(len(listing["entries"]), 1)
            self.assertTrue(exists["exists"])
            self.assertTrue(Path(moved["destination"]).exists())
            self.assertTrue(Path(copied["destination"]).exists())
            self.assertTrue(opened["opened"])
            deleted = service.handle("delete", str(copied_path), None, None, False)
            self.assertTrue(deleted["deleted"])


class ClipboardBridgeTests(unittest.TestCase):
    def test_clipboard_set_get_clear(self) -> None:
        bridge = WindowsBridge()
        bridge.clipboard_service = FakeClipboardService()
        set_result = bridge.clipboard(ClipboardCommandRequest(command="set", text="hello"))
        get_result = bridge.clipboard(ClipboardCommandRequest(command="get"))
        clear_result = bridge.clipboard(ClipboardCommandRequest(command="clear"))

        self.assertEqual(set_result["result"]["text"], "hello")
        self.assertEqual(get_result["result"]["text"], "hello")
        self.assertTrue(clear_result["result"]["cleared"])

    def test_clipboard_html_format_is_forwarded(self) -> None:
        bridge = WindowsBridge()
        bridge.clipboard_service = FakeClipboardService()
        set_result = bridge.clipboard(ClipboardCommandRequest(command="set", text="<b>hello</b>", format="html"))
        get_result = bridge.clipboard(ClipboardCommandRequest(command="get", format="html"))
        self.assertEqual(set_result["result"]["format"], "html")
        self.assertEqual(get_result["result"]["format"], "html")


if __name__ == "__main__":
    unittest.main()
