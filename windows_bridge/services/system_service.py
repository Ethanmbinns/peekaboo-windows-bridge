from __future__ import annotations

from typing import Any

from windows_bridge.models import AppCommandRequest, WindowCommandRequest
from windows_bridge.windows import (
    close_window,
    focus_tab,
    focus_window,
    get_foreground_window,
    get_window_monitor,
    launch_app,
    list_apps,
    list_monitors,
    list_windows,
    move_window_to_monitor,
    quit_app,
    resolve_window,
    set_window_bounds,
    set_window_state,
    switch_to_app,
)


class SystemService:
    def screens(self) -> list[dict[str, Any]]:
        return list_monitors()

    def window(self, payload: WindowCommandRequest) -> dict[str, Any]:
        command = payload.command
        if command == "list":
            return {"windows": list_windows(include_browser=True)}
        if command == "get_active":
            return {"window": get_foreground_window()}
        if payload.selector is None:
            raise RuntimeError(f"Window command '{command}' requires a selector.")
        selector = payload.selector.model_dump()
        window = resolve_window(selector)
        if command == "focus":
            return {"window": focus_window(int(window["hwnd"]))}
        if command == "focus_tab":
            focused = focus_tab(selector)
            return {"window": focused["window"], "browser": focused["browser"]}
        if command in {"minimize", "maximize", "restore"}:
            return {"window": set_window_state(int(window["hwnd"]), command)["window"]}
        if command == "move":
            if payload.left is None or payload.top is None:
                raise RuntimeError("Window move requires left and top.")
            bounds = window["bounds"]
            return {"window": set_window_bounds(int(window["hwnd"]), payload.left, payload.top, bounds["width"], bounds["height"])}
        if command == "resize":
            if payload.width is None or payload.height is None:
                raise RuntimeError("Window resize requires width and height.")
            bounds = window["bounds"]
            return {"window": set_window_bounds(int(window["hwnd"]), bounds["left"], bounds["top"], payload.width, payload.height)}
        if command == "set_bounds":
            if None in (payload.left, payload.top, payload.width, payload.height):
                raise RuntimeError("Window set_bounds requires left, top, width, and height.")
            return {
                "window": set_window_bounds(
                    int(window["hwnd"]),
                    int(payload.left),
                    int(payload.top),
                    int(payload.width),
                    int(payload.height),
                )
            }
        if command == "move_to_monitor":
            if payload.monitor is None:
                raise RuntimeError("Window move_to_monitor requires monitor.")
            return {
                "window": move_window_to_monitor(
                    int(window["hwnd"]),
                    payload.monitor,
                    position=payload.position,
                    use_work_area=payload.use_work_area,
                )
            }
        if command == "get_monitor":
            return {"window": window, "monitor": get_window_monitor(int(window["hwnd"]))}
        raise RuntimeError(f"Unsupported window command: {command}")

    def _resolve_app(self, payload: AppCommandRequest) -> dict[str, Any]:
        for app in list_apps():
            if payload.pid and int(app["pid"]) != int(payload.pid):
                continue
            if payload.exe and (app["exe"] or "").lower() != payload.exe.lower():
                continue
            if payload.title_contains:
                needle = payload.title_contains.lower()
                if not any(needle in (window["title"] or "").lower() for window in app["windows"]):
                    continue
            return app
        raise RuntimeError("No matching application was found.")

    def app(self, payload: AppCommandRequest) -> dict[str, Any]:
        if payload.command == "list":
            return {"apps": list_apps()}
        if payload.command == "launch":
            if not payload.launch_command:
                raise RuntimeError("App launch requires launch_command.")
            return {"app": launch_app(payload.launch_command, payload.cwd)}
        if payload.command == "switch":
            return {"window": switch_to_app(payload.model_dump(include={"pid", "exe", "title_contains"}))}
        app = self._resolve_app(payload)
        if payload.command == "close":
            if not app["windows"]:
                raise RuntimeError("App has no visible windows to close.")
            closed = close_window(int(app["windows"][0]["hwnd"]))
            return {"app": app, "closed_window": closed["window"]}
        if payload.command == "kill":
            return {"app": app, "process": quit_app(int(app["pid"]))}
        raise RuntimeError(f"Unsupported app command: {payload.command}")
