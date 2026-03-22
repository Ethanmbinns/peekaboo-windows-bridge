from __future__ import annotations

import html
import re
from typing import Any

import pyautogui
import win32clipboard
import win32con

from windows_bridge.utils import short_sleep


class ClipboardService:
    def __init__(self) -> None:
        self.html_format = win32clipboard.RegisterClipboardFormat("HTML Format")

    def _open(self) -> None:
        win32clipboard.OpenClipboard()

    def _close(self) -> None:
        try:
            win32clipboard.CloseClipboard()
        except Exception:  # noqa: BLE001
            pass

    def _plain_from_html(self, value: str) -> str:
        without_tags = re.sub(r"<[^>]+>", "", value)
        return html.unescape(without_tags)

    def _build_cf_html(self, fragment: str) -> bytes:
        body = f"<html><body><!--StartFragment-->{fragment}<!--EndFragment--></body></html>"
        header_template = (
            "Version:0.9\r\n"
            "StartHTML:{start_html:010d}\r\n"
            "EndHTML:{end_html:010d}\r\n"
            "StartFragment:{start_fragment:010d}\r\n"
            "EndFragment:{end_fragment:010d}\r\n"
        )
        empty_header = header_template.format(start_html=0, end_html=0, start_fragment=0, end_fragment=0)
        start_html = len(empty_header.encode("utf-8"))
        html_bytes = body.encode("utf-8")
        start_fragment = start_html + body.index("<!--StartFragment-->") + len("<!--StartFragment-->")
        end_fragment = start_html + body.index("<!--EndFragment-->")
        end_html = start_html + len(html_bytes)
        header = header_template.format(
            start_html=start_html,
            end_html=end_html,
            start_fragment=start_fragment,
            end_fragment=end_fragment,
        )
        return header.encode("utf-8") + html_bytes

    def get(self, format: str = "plain") -> dict[str, Any]:
        try:
            try:
                self._open()
            except Exception:  # noqa: BLE001
                return {"text": None, "has_text": False, "format_count": 0, "available": False, "format": format}
            try:
                try:
                    format_count = int(win32clipboard.CountClipboardFormats())
                except Exception:  # noqa: BLE001
                    format_count = 0
                if format == "html":
                    has_html = bool(win32clipboard.IsClipboardFormatAvailable(self.html_format))
                    raw = win32clipboard.GetClipboardData(self.html_format) if has_html else None
                    if isinstance(raw, bytes):
                        text = raw.decode("utf-8", errors="ignore")
                    else:
                        text = str(raw) if raw is not None else None
                    return {"text": text, "has_text": has_html, "format_count": format_count, "available": True, "format": format}
                has_text = bool(win32clipboard.IsClipboardFormatAvailable(win32con.CF_UNICODETEXT))
                text = str(win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)) if has_text else None
                return {"text": text, "has_text": has_text, "format_count": format_count, "available": True, "format": format}
            finally:
                self._close()
        except Exception:  # noqa: BLE001
            return {"text": None, "has_text": False, "format_count": 0, "available": False, "format": format}

    def set(self, text: str, format: str = "plain") -> dict[str, Any]:
        try:
            self._open()
            win32clipboard.EmptyClipboard()
            if format == "html":
                win32clipboard.SetClipboardData(self.html_format, self._build_cf_html(text))
                win32clipboard.SetClipboardText(self._plain_from_html(text), win32con.CF_UNICODETEXT)
            else:
                win32clipboard.SetClipboardText(text, win32con.CF_UNICODETEXT)
            return {"text": text, "length": len(text), "format": format}
        finally:
            self._close()

    def clear(self) -> dict[str, Any]:
        try:
            self._open()
            win32clipboard.EmptyClipboard()
            return {"cleared": True}
        finally:
            self._close()

    def _snapshot(self) -> dict[str, Any]:
        return {"plain": self.get("plain"), "html": self.get("html")}

    def _restore(self, snapshot: dict[str, Any]) -> None:
        if snapshot["html"]["has_text"] and snapshot["html"]["text"] is not None:
            self.set(snapshot["html"]["text"], format="html")
        elif snapshot["plain"]["has_text"] and snapshot["plain"]["text"] is not None:
            self.set(snapshot["plain"]["text"], format="plain")
        else:
            self.clear()

    def paste_text(self, text: str) -> bool:
        previous = self._snapshot()
        if not previous["plain"]["available"]:
            return False
        self.set(text, format="plain")
        try:
            pyautogui.hotkey("ctrl", "v")
            short_sleep(0.05)
        finally:
            self._restore(previous)
        return True

    def paste_html(self, text: str) -> bool:
        previous = self._snapshot()
        if not previous["plain"]["available"]:
            return False
        self.set(text, format="html")
        try:
            pyautogui.hotkey("ctrl", "v")
            short_sleep(0.05)
        finally:
            self._restore(previous)
        return True
