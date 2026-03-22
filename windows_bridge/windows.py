from __future__ import annotations

import ctypes
import re
import subprocess
from typing import Any

import psutil
import pyautogui
import win32api
import win32con
import win32gui
import win32process

from windows_bridge.browser import browser_metadata_for_window, focus_chrome_tab
from windows_bridge.utils import safe_call


pyautogui.PAUSE = 0
USER32 = ctypes.windll.user32


def rect_to_dict(rect: Any) -> dict[str, int]:
    left, top, right, bottom = int(rect.left), int(rect.top), int(rect.right), int(rect.bottom)
    return bounds_dict(left, top, right - left, bottom - top)


def bounds_dict(left: int, top: int, width: int, height: int) -> dict[str, int]:
    return {
        "left": int(left),
        "top": int(top),
        "right": int(left + width),
        "bottom": int(top + height),
        "width": int(width),
        "height": int(height),
        "center_x": int(left + (width / 2)),
        "center_y": int(top + (height / 2)),
    }


def monitor_to_dict(monitor: dict[str, int], index: int) -> dict[str, int]:
    return {
        "index": index,
        "left": monitor["left"],
        "top": monitor["top"],
        "width": monitor["width"],
        "height": monitor["height"],
        "right": monitor["left"] + monitor["width"],
        "bottom": monitor["top"] + monitor["height"],
    }


def _orientation_label(value: int) -> str:
    mapping = {
        0: "landscape",
        1: "portrait",
        2: "landscape_flipped",
        3: "portrait_flipped",
    }
    return mapping.get(int(value), "unknown")


def _monitor_dpi(hmonitor: int) -> tuple[int, int]:
    try:
        shcore = ctypes.windll.shcore
        dpi_x = ctypes.c_uint()
        dpi_y = ctypes.c_uint()
        result = shcore.GetDpiForMonitor(int(hmonitor), 0, ctypes.byref(dpi_x), ctypes.byref(dpi_y))
        if result == 0:
            return int(dpi_x.value), int(dpi_y.value)
    except Exception:  # noqa: BLE001
        pass
    return 96, 96


def _windows_monitor_records() -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for hmonitor, _hdc, _rect in win32api.EnumDisplayMonitors():
        info = win32api.GetMonitorInfo(hmonitor)
        left, top, right, bottom = info["Monitor"]
        work_left, work_top, work_right, work_bottom = info["Work"]
        settings = safe_call(lambda: win32api.EnumDisplaySettings(info["Device"], win32con.ENUM_CURRENT_SETTINGS), None)
        orientation = _orientation_label(getattr(settings, "DisplayOrientation", 0) if settings else 0)
        dpi_x, dpi_y = _monitor_dpi(hmonitor)
        records.append(
            {
                "handle": int(hmonitor),
                "device": info["Device"],
                "is_primary": bool(info["Flags"] & win32con.MONITORINFOF_PRIMARY),
                "bounds": bounds_dict(left, top, right - left, bottom - top),
                "work_area": bounds_dict(work_left, work_top, work_right - work_left, work_bottom - work_top),
                "dpi_x": dpi_x,
                "dpi_y": dpi_y,
                "scale_x": round(dpi_x / 96, 3),
                "scale_y": round(dpi_y / 96, 3),
                "orientation": orientation,
            }
        )
    records.sort(key=lambda item: (item["bounds"]["left"], item["bounds"]["top"]))
    return records


def list_monitors() -> list[dict[str, Any]]:
    records = _windows_monitor_records()
    if not records:
        return []
    combined_left = min(item["bounds"]["left"] for item in records)
    combined_top = min(item["bounds"]["top"] for item in records)
    combined_right = max(item["bounds"]["right"] for item in records)
    combined_bottom = max(item["bounds"]["bottom"] for item in records)
    monitors: list[dict[str, Any]] = [
        {
            "index": 0,
            "name": "All Monitors",
            "device": "virtual-desktop",
            "is_primary": False,
            "is_virtual": True,
            "bounds": bounds_dict(
                combined_left,
                combined_top,
                combined_right - combined_left,
                combined_bottom - combined_top,
            ),
            "work_area": bounds_dict(
                combined_left,
                combined_top,
                combined_right - combined_left,
                combined_bottom - combined_top,
            ),
            "dpi_x": None,
            "dpi_y": None,
            "scale_x": None,
            "scale_y": None,
            "orientation": "mixed",
        }
    ]
    for index, record in enumerate(records, start=1):
        monitors.append(
            {
                "index": index,
                "name": f"Monitor {index}",
                "device": record["device"],
                "handle": record["handle"],
                "is_primary": record["is_primary"],
                "is_virtual": False,
                "bounds": record["bounds"],
                "work_area": record["work_area"],
                "dpi_x": record["dpi_x"],
                "dpi_y": record["dpi_y"],
                "scale_x": record["scale_x"],
                "scale_y": record["scale_y"],
                "orientation": record["orientation"],
            }
        )
    return monitors


def get_monitor(index: int) -> dict[str, Any]:
    for monitor in list_monitors():
        if int(monitor["index"]) == int(index):
            return monitor
    raise RuntimeError(f"Monitor {index} was not found.")


def get_window_monitor(hwnd: int) -> dict[str, Any]:
    hmonitor = win32api.MonitorFromWindow(int(hwnd), win32con.MONITOR_DEFAULTTONEAREST)
    info = win32api.GetMonitorInfo(hmonitor)
    left, top, right, bottom = info["Monitor"]
    for monitor in list_monitors():
        bounds = monitor["bounds"]
        if (
            bounds["left"] == left
            and bounds["top"] == top
            and bounds["right"] == right
            and bounds["bottom"] == bottom
        ):
            return monitor
    raise RuntimeError("Unable to resolve the window's monitor.")


def _window_pid(hwnd: int) -> int:
    return win32process.GetWindowThreadProcessId(hwnd)[1]


def _process_info(pid: int) -> tuple[str | None, str | None]:
    try:
        process = psutil.Process(pid)
        return process.name(), process.exe()
    except Exception:  # noqa: BLE001
        return None, None


def _build_window_info(hwnd: int) -> dict[str, Any]:
    rect = win32gui.GetWindowRect(hwnd)
    title = win32gui.GetWindowText(hwnd)
    pid = _window_pid(hwnd)
    process_name, exe = _process_info(pid)
    visible = bool(win32gui.IsWindowVisible(hwnd))
    minimized = bool(win32gui.IsIconic(hwnd))
    maximized = bool(USER32.IsZoomed(int(hwnd)))
    class_name = safe_call(lambda: win32gui.GetClassName(hwnd), "")
    left, top, right, bottom = rect
    state = "minimized" if minimized else "maximized" if maximized else "normal"
    return {
        "hwnd": int(hwnd),
        "title": title,
        "pid": int(pid),
        "process_name": process_name,
        "exe": exe,
        "class_name": class_name,
        "visible": visible,
        "minimized": minimized,
        "maximized": maximized,
        "state": state,
        "bounds": bounds_dict(left, top, right - left, bottom - top),
        "monitor": safe_call(lambda: get_window_monitor(hwnd), None),
        "is_foreground": int(hwnd) == int(win32gui.GetForegroundWindow()),
    }


def list_windows(include_browser: bool = False) -> list[dict[str, Any]]:
    windows: list[dict[str, Any]] = []

    def _enum(hwnd: int, _: int) -> None:
        if not win32gui.IsWindow(hwnd):
            return
        title = win32gui.GetWindowText(hwnd)
        if not title.strip():
            return
        if not win32gui.IsWindowVisible(hwnd):
            return
        windows.append(_build_window_info(hwnd))

    win32gui.EnumWindows(_enum, 0)
    if include_browser:
        for window in windows:
            browser = browser_metadata_for_window(window)
            if browser is not None:
                window["browser"] = {
                    "supported": bool(browser.get("supported")),
                    "page_title": browser.get("page_title"),
                    "current_url": browser.get("current_url"),
                    "tab_count": browser.get("tab_count", 0),
                    "active_tab_title": browser.get("active_tab_title"),
                }
    windows.sort(key=lambda item: (not item["is_foreground"], item["title"].lower()))
    return windows


def list_apps() -> list[dict[str, Any]]:
    apps: dict[int, dict[str, Any]] = {}
    for window in list_windows():
        pid = int(window["pid"])
        record = apps.setdefault(
            pid,
            {
                "pid": pid,
                "process_name": window["process_name"],
                "exe": window["exe"],
                "windows": [],
            },
        )
        record["windows"].append(
            {
                "hwnd": window["hwnd"],
                "title": window["title"],
                "is_foreground": window["is_foreground"],
            }
        )
    return sorted(apps.values(), key=lambda item: (item["process_name"] or "", item["pid"]))


def get_foreground_window() -> dict[str, Any]:
    hwnd = win32gui.GetForegroundWindow()
    if not hwnd:
        raise RuntimeError("No foreground window is available.")
    return _build_window_info(hwnd)


def resolve_window(selector: dict[str, Any]) -> dict[str, Any]:
    hwnd = selector.get("hwnd")
    if hwnd:
        return _build_window_info(int(hwnd))

    windows = list_windows(include_browser=bool(selector.get("url_contains")))
    pid = selector.get("pid")
    title_contains = (selector.get("title_contains") or "").lower()
    title_regex = selector.get("title_regex")
    url_contains = (selector.get("url_contains") or "").lower()

    for window in windows:
        if pid and int(window["pid"]) != int(pid):
            continue
        if title_contains and title_contains not in window["title"].lower():
            continue
        if title_regex and re.search(str(title_regex), window["title"], flags=re.IGNORECASE) is None:
            continue
        if url_contains:
            browser = window.get("browser") or browser_metadata_for_window(window)
            current_url = str((browser or {}).get("current_url") or "").lower()
            if url_contains not in current_url:
                continue
        return window

    raise RuntimeError("Window not found for the provided selector.")


def focus_window(hwnd: int) -> dict[str, Any]:
    win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    win32gui.SetForegroundWindow(hwnd)
    return _build_window_info(hwnd)


def set_window_bounds(hwnd: int, left: int, top: int, width: int, height: int) -> dict[str, Any]:
    win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    win32gui.MoveWindow(hwnd, int(left), int(top), int(width), int(height), True)
    return _build_window_info(hwnd)


def close_window(hwnd: int) -> dict[str, Any]:
    info = _build_window_info(hwnd)
    win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
    return {"ok": True, "window": info}


def set_window_state(hwnd: int, state: str) -> dict[str, Any]:
    mapping = {
        "minimize": win32con.SW_MINIMIZE,
        "maximize": win32con.SW_MAXIMIZE,
        "restore": win32con.SW_RESTORE,
    }
    if state not in mapping:
        raise RuntimeError(f"Unsupported window state: {state}")
    win32gui.ShowWindow(int(hwnd), mapping[state])
    if state != "minimize":
        try:
            win32gui.SetForegroundWindow(int(hwnd))
        except Exception:  # noqa: BLE001
            pass
    info = _build_window_info(int(hwnd))
    return {"ok": True, "state": state, "window": info}


def launch_app(command: str, cwd: str | None = None) -> dict[str, Any]:
    process = subprocess.Popen(command, cwd=cwd, shell=True)  # noqa: S602
    return {"ok": True, "pid": process.pid, "command": command, "cwd": cwd}


def quit_app(pid: int) -> dict[str, Any]:
    process = psutil.Process(pid)
    process.terminate()
    return {"ok": True, "pid": pid}


def switch_to_app(selector: dict[str, Any]) -> dict[str, Any]:
    pid = selector.get("pid")
    exe = (selector.get("exe") or "").lower()
    title_contains = (selector.get("title_contains") or "").lower()
    for window in list_windows():
        if pid and int(window["pid"]) != int(pid):
            continue
        if exe and (window["exe"] or "").lower() != exe:
            continue
        if title_contains and title_contains not in window["title"].lower():
            continue
        return focus_window(int(window["hwnd"]))
    raise RuntimeError("No matching application window found.")


def focus_tab(selector: dict[str, Any]) -> dict[str, Any]:
    window = resolve_window(selector)
    focus_window(int(window["hwnd"]))
    browser = focus_chrome_tab(window, selector)
    return {"window": _build_window_info(int(window["hwnd"])), "browser": browser}


def move_window_to_monitor(hwnd: int, monitor_index: int, position: str = "center", use_work_area: bool = True) -> dict[str, Any]:
    window = _build_window_info(hwnd)
    source_monitor = get_window_monitor(hwnd)
    target_monitor = get_monitor(monitor_index)
    if target_monitor["is_virtual"]:
        raise RuntimeError("Target monitor must be a specific physical monitor, not the combined desktop.")

    target_bounds = target_monitor["work_area"] if use_work_area else target_monitor["bounds"]
    source_bounds = source_monitor["work_area"] if use_work_area else source_monitor["bounds"]
    width = window["bounds"]["width"]
    height = window["bounds"]["height"]

    if position == "center":
        new_left = target_bounds["left"] + max(0, (target_bounds["width"] - width) // 2)
        new_top = target_bounds["top"] + max(0, (target_bounds["height"] - height) // 2)
    elif position == "top_left":
        new_left = target_bounds["left"]
        new_top = target_bounds["top"]
    else:
        offset_x = window["bounds"]["left"] - source_bounds["left"]
        offset_y = window["bounds"]["top"] - source_bounds["top"]
        max_left = target_bounds["right"] - width
        max_top = target_bounds["bottom"] - height
        new_left = min(max(target_bounds["left"], target_bounds["left"] + offset_x), max_left)
        new_top = min(max(target_bounds["top"], target_bounds["top"] + offset_y), max_top)

    new_left = int(new_left)
    new_top = int(new_top)
    return set_window_bounds(int(hwnd), new_left, new_top, width, height)
