from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from windows_bridge.bridge import WindowsBridge
from windows_bridge.models import ActRequest, AppCommandRequest, ClipboardCommandRequest, FileCommandRequest, ObserveRequest, WindowCommandRequest
from windows_bridge.services.action_service import ActionService
from windows_bridge.services.clipboard_service import ClipboardService
from windows_bridge.services.file_service import FileService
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

    def get(self) -> dict:
        return {"text": self.last_text, "has_text": self.last_text is not None, "format_count": 0}

    def set(self, text: str) -> dict:
        self.last_text = text
        return {"text": text, "length": len(text)}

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


if __name__ == "__main__":
    unittest.main()
