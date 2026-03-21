from __future__ import annotations

from typing import Any

import pyautogui
import win32clipboard
import win32con

from windows_bridge.utils import short_sleep


class ClipboardService:
    def get(self) -> dict[str, Any]:
        try:
            try:
                win32clipboard.OpenClipboard()
            except Exception:  # noqa: BLE001
                return {"text": None, "has_text": False, "format_count": 0, "available": False}
            try:
                try:
                    format_count = int(win32clipboard.CountClipboardFormats())
                except Exception:  # noqa: BLE001
                    format_count = 0
                has_text = bool(win32clipboard.IsClipboardFormatAvailable(win32con.CF_UNICODETEXT))
                text = str(win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)) if has_text else None
                return {"text": text, "has_text": has_text, "format_count": format_count, "available": True}
            finally:
                try:
                    win32clipboard.CloseClipboard()
                except Exception:  # noqa: BLE001
                    pass
        except Exception:  # noqa: BLE001
            return {"text": None, "has_text": False, "format_count": 0, "available": False}

    def set(self, text: str) -> dict[str, Any]:
        try:
            win32clipboard.OpenClipboard()
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardText(text, win32con.CF_UNICODETEXT)
            return {"text": text, "length": len(text)}
        finally:
            try:
                win32clipboard.CloseClipboard()
            except Exception:  # noqa: BLE001
                pass

    def clear(self) -> dict[str, Any]:
        try:
            win32clipboard.OpenClipboard()
            win32clipboard.EmptyClipboard()
            return {"cleared": True}
        finally:
            try:
                win32clipboard.CloseClipboard()
            except Exception:  # noqa: BLE001
                pass

    def paste_text(self, text: str) -> bool:
        previous = self.get()
        if previous["text"] is None and previous["has_text"] is False and previous["format_count"] > 0:
            return False
        self.set(text)
        try:
            pyautogui.hotkey("ctrl", "v")
            short_sleep(0.05)
        finally:
            if previous["has_text"]:
                self.set(previous["text"] or "")
            else:
                self.clear()
        return True
