from __future__ import annotations

from typing import Any

import pyautogui

from windows_bridge.config import FAILSAFE_ENABLED
from windows_bridge.models import ActRequest, AppCommandRequest, ClipboardCommandRequest, FileCommandRequest, ObserveRequest, WindowCommandRequest
from windows_bridge.services.action_service import ActionService
from windows_bridge.services.clipboard_service import ClipboardService
from windows_bridge.services.file_service import FileService
from windows_bridge.services.observation_service import ObservationService
from windows_bridge.services.system_service import SystemService
from windows_bridge.storage import SessionStore
from windows_bridge.utils import session_id


pyautogui.FAILSAFE = FAILSAFE_ENABLED
pyautogui.PAUSE = 0


class WindowsBridge:
    def __init__(self) -> None:
        self.sessions = SessionStore()
        self.clipboard_service = ClipboardService()
        self.file_service = FileService()
        self.observation_service = ObservationService(self.sessions)
        self.system_service = SystemService()
        self.action_service = ActionService(self.sessions, self.observation_service, self.clipboard_service)

    def health(self) -> dict[str, Any]:
        width, height = pyautogui.size()
        return {
            "ok": True,
            "result": {
                "status": "ok",
                "screen_size": {"width": width, "height": height},
                "failsafe": pyautogui.FAILSAFE,
                "surfaces": ["observe", "act", "window", "app", "clipboard", "file"],
                "ocr_available": self.observation_service.ocr_service.available,
                "screens": self.system_service.screens(),
            },
        }

    def observe(self, payload: ObserveRequest) -> dict[str, Any]:
        resolved_session_id = payload.session_id or session_id()
        self.sessions.ensure_session(resolved_session_id)
        record = self.observation_service.observe(payload, resolved_session_id=resolved_session_id)
        return {
            "ok": True,
            "session_id": resolved_session_id,
            "observation_id": record["observation_id"],
            "result": {
                "target": record["target"],
                "bounds": record["capture"]["bounds"],
            },
            "capture": record["capture"],
        }

    def act(self, payload: ActRequest) -> dict[str, Any]:
        action_result = self.action_service.act(payload)
        response: dict[str, Any] = {
            "ok": True,
            "session_id": action_result["session_id"],
            "result": action_result["result"],
        }
        if action_result.get("observation_id") is not None:
            response["observation_id"] = action_result["observation_id"]
        if action_result.get("capture") is not None:
            response["capture"] = action_result["capture"]
        return response

    def window(self, payload: WindowCommandRequest) -> dict[str, Any]:
        return {"ok": True, "result": self.system_service.window(payload)}

    def app(self, payload: AppCommandRequest) -> dict[str, Any]:
        return {"ok": True, "result": self.system_service.app(payload)}

    def clipboard(self, payload: ClipboardCommandRequest) -> dict[str, Any]:
        if payload.command == "get":
            result = self.clipboard_service.get(payload.format)
            result.pop("format_count", None)
        elif payload.command == "set":
            if payload.text is None:
                raise RuntimeError("Clipboard set requires text.")
            result = self.clipboard_service.set(payload.text, payload.format)
        elif payload.command == "clear":
            result = self.clipboard_service.clear()
        else:
            raise RuntimeError(f"Unsupported clipboard command: {payload.command}")
        return {"ok": True, "result": result}

    def file(self, payload: FileCommandRequest) -> dict[str, Any]:
        result = self.file_service.handle(payload.command, payload.path, payload.destination, payload.text, payload.recursive)
        return {"ok": True, "result": result}


bridge = WindowsBridge()
