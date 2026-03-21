from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from windows_bridge.bridge import bridge
from windows_bridge.models import (
    AppLaunchRequest,
    ClickRequest,
    ComputerActionBatchRequest,
    DragRequest,
    HotkeyRequest,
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


mcp = FastMCP("Windows Bridge", json_response=True)


@mcp.tool()
def health() -> dict:
    """Return bridge health and screen info."""
    return bridge.health()


@mcp.tool()
def see(
    mode: str = "active_window",
    hwnd: int | None = None,
    title_contains: str | None = None,
    monitor: int = 1,
    max_depth: int = 4,
    include_screenshot_base64: bool = False,
    image_format: str = "png",
) -> dict:
    """Capture a screenshot and UI Automation tree snapshot."""
    return bridge.see(
        SeeRequest(
            mode=mode,
            hwnd=hwnd,
            title_contains=title_contains,
            monitor=monitor,
            max_depth=max_depth,
            include_screenshot_base64=include_screenshot_base64,
            image_format=image_format,
        )
    )


@mcp.tool()
def screenshot(
    mode: str = "active_window",
    monitor: int = 1,
    hwnd: int | None = None,
    title_contains: str | None = None,
    image_format: str = "png",
    return_base64: bool = False,
) -> dict:
    """Capture a screenshot. Defaults to a tight active-window crop."""
    return bridge.screenshot(
        ScreenshotRequest(
            mode=mode,
            monitor=monitor,
            hwnd=hwnd,
            title_contains=title_contains,
            format=image_format,
            return_base64=return_base64,
        )
    )


@mcp.tool()
def screenshot_region(
    left: int,
    top: int,
    width: int,
    height: int,
    image_format: str = "png",
    return_base64: bool = False,
) -> dict:
    """Capture a screenshot of an absolute screen region."""
    return bridge.screenshot_region(
        RegionScreenshotRequest(
            left=left,
            top=top,
            width=width,
            height=height,
            format=image_format,
            return_base64=return_base64,
        )
    )


@mcp.tool()
def record(duration_seconds: float = 5.0, fps: int = 8, monitor: int = 1) -> dict:
    """Record a short monitor video."""
    return bridge.record_video(RecordVideoRequest(duration_seconds=duration_seconds, fps=fps, monitor=monitor))


@mcp.tool()
def record_region(left: int, top: int, width: int, height: int, duration_seconds: float = 5.0, fps: int = 8) -> dict:
    """Record a short video of an absolute screen region."""
    return bridge.record_region(
        RegionRecordRequest(
            left=left,
            top=top,
            width=width,
            height=height,
            duration_seconds=duration_seconds,
            fps=fps,
        )
    )


@mcp.tool()
def list_windows() -> dict:
    """List visible top-level windows."""
    return {"windows": bridge.list_windows()}


@mcp.tool()
def list_apps() -> dict:
    """List running apps with visible windows."""
    return {"apps": bridge.list_apps()}


@mcp.tool()
def list_screens() -> dict:
    """List monitor bounds."""
    return {"screens": bridge.list_screens()}


@mcp.tool()
def click(
    snapshot_id: str | None = None,
    element_id: str | None = None,
    automation_id: str | None = None,
    name: str | None = None,
    x: int | None = None,
    y: int | None = None,
    button: str = "left",
    clicks: int = 1,
    interval: float = 0.0,
    duration: float = 0.0,
) -> dict:
    """Click an element from a snapshot or explicit coordinates."""
    target = None
    if any(value is not None for value in (snapshot_id, element_id, automation_id, name, x, y)):
        target = {
            "snapshot_id": snapshot_id,
            "element_id": element_id,
            "automation_id": automation_id,
            "name": name,
            "x": x,
            "y": y,
        }
    return bridge.click(
        ClickRequest(
            target=target,
            button=button,
            clicks=clicks,
            interval=interval,
            duration=duration,
        )
    )


@mcp.tool()
def move(x: int, y: int, duration: float = 0.0) -> dict:
    """Move the mouse cursor."""
    return bridge.move(MoveRequest(x=x, y=y, duration=duration))


@mcp.tool()
def drag(
    start_x: int | None = None,
    start_y: int | None = None,
    end_x: int | None = None,
    end_y: int | None = None,
    from_snapshot_id: str | None = None,
    from_element_id: str | None = None,
    to_snapshot_id: str | None = None,
    to_element_id: str | None = None,
    button: str = "left",
    duration: float = 0.5,
) -> dict:
    """Drag from one coordinate or snapshot element to another."""
    from_target = None
    to_target = None
    if from_snapshot_id or from_element_id:
        from_target = {"snapshot_id": from_snapshot_id, "element_id": from_element_id}
    if to_snapshot_id or to_element_id:
        to_target = {"snapshot_id": to_snapshot_id, "element_id": to_element_id}
    return bridge.drag(
        DragRequest(
            from_target=from_target,
            to_target=to_target,
            start_x=start_x,
            start_y=start_y,
            end_x=end_x,
            end_y=end_y,
            button=button,
            duration=duration,
        )
    )


@mcp.tool()
def scroll(clicks: int, snapshot_id: str | None = None, element_id: str | None = None) -> dict:
    """Scroll at the current cursor or a snapshot element."""
    target = None
    if snapshot_id or element_id:
        target = {"snapshot_id": snapshot_id, "element_id": element_id}
    return bridge.scroll(ScrollRequest(target=target, clicks=clicks))


@mcp.tool()
def type_text(
    text: str,
    snapshot_id: str | None = None,
    element_id: str | None = None,
    clear_first: bool = False,
    interval: float = 0.0,
) -> dict:
    """Type text, optionally after focusing a snapshot element."""
    target = None
    if snapshot_id or element_id:
        target = {"snapshot_id": snapshot_id, "element_id": element_id}
    return bridge.type_text(TypeRequest(text=text, target=target, clear_first=clear_first, interval=interval))


@mcp.tool()
def press(key: str, presses: int = 1, interval: float = 0.0) -> dict:
    """Press a keyboard key."""
    return bridge.press(PressRequest(key=key, presses=presses, interval=interval))


@mcp.tool()
def hotkey(keys: list[str]) -> dict:
    """Press a keyboard shortcut."""
    return bridge.hotkey(HotkeyRequest(keys=keys))


@mcp.tool()
def wait(seconds: float) -> dict:
    """Pause briefly."""
    return bridge.wait(WaitRequest(seconds=seconds))


@mcp.tool()
def run_steps(steps: list[dict]) -> dict:
    """Run a short scripted sequence that can mix actions like click, wait, screenshot, and see."""
    return bridge.run(RunRequest(steps=steps))


@mcp.tool()
def run_actions(
    actions: list[dict],
    snapshot_id: str | None = None,
    call_id: str | None = None,
    capture_output: str = "screenshot",
    screenshot_mode: str = "active_window",
    monitor: int = 1,
    hwnd: int | None = None,
    title_contains: str | None = None,
    max_depth: int = 4,
    include_screenshot_base64: bool = True,
    compact: bool = True,
    include_step_results: bool = True,
) -> dict:
    """Run screenshot-first computer-use actions and return the post-action capture payload."""
    return bridge.run_computer_actions(
        ComputerActionBatchRequest(
            actions=actions,
            snapshot_id=snapshot_id,
            call_id=call_id,
            capture_output=capture_output,
            screenshot_mode=screenshot_mode,
            monitor=monitor,
            hwnd=hwnd,
            title_contains=title_contains,
            max_depth=max_depth,
            include_screenshot_base64=include_screenshot_base64,
            compact=compact,
            include_step_results=include_step_results,
        )
    )


@mcp.tool()
def openai_computer_actions(
    actions: list[dict],
    snapshot_id: str | None = None,
    call_id: str | None = None,
    capture_output: str = "screenshot",
    screenshot_mode: str = "active_window",
    monitor: int = 1,
    hwnd: int | None = None,
    title_contains: str | None = None,
    max_depth: int = 4,
    include_screenshot_base64: bool = True,
    compact: bool = True,
    include_step_results: bool = True,
) -> dict:
    """Backward-compatible alias for run_actions(...)."""
    return run_actions(
        actions=actions,
        snapshot_id=snapshot_id,
        call_id=call_id,
        capture_output=capture_output,
        screenshot_mode=screenshot_mode,
        monitor=monitor,
        hwnd=hwnd,
        title_contains=title_contains,
        max_depth=max_depth,
        include_screenshot_base64=include_screenshot_base64,
        compact=compact,
        include_step_results=include_step_results,
    )


@mcp.tool()
def window_focus(hwnd: int | None = None, title_contains: str | None = None, pid: int | None = None) -> dict:
    """Focus a window."""
    return bridge.focus_window({"hwnd": hwnd, "title_contains": title_contains, "pid": pid})


@mcp.tool()
def window_move(left: int, top: int, hwnd: int | None = None, title_contains: str | None = None, pid: int | None = None) -> dict:
    """Move a window while preserving its current size."""
    return bridge.move_window(
        WindowMoveRequest(selector={"hwnd": hwnd, "title_contains": title_contains, "pid": pid}, left=left, top=top)
    )


@mcp.tool()
def window_resize(width: int, height: int, hwnd: int | None = None, title_contains: str | None = None, pid: int | None = None) -> dict:
    """Resize a window while preserving its current position."""
    return bridge.resize_window(
        WindowResizeRequest(
            selector={"hwnd": hwnd, "title_contains": title_contains, "pid": pid},
            width=width,
            height=height,
        )
    )


@mcp.tool()
def window_set_bounds(
    left: int,
    top: int,
    width: int,
    height: int,
    hwnd: int | None = None,
    title_contains: str | None = None,
    pid: int | None = None,
) -> dict:
    """Set a window's bounds."""
    return bridge.set_window_bounds(
        WindowBoundsRequest(
            selector={"hwnd": hwnd, "title_contains": title_contains, "pid": pid},
            left=left,
            top=top,
            width=width,
            height=height,
        )
    )


@mcp.tool()
def window_get_monitor(hwnd: int | None = None, title_contains: str | None = None, pid: int | None = None) -> dict:
    """Return the monitor that currently contains the selected window."""
    return bridge.get_window_monitor({"hwnd": hwnd, "title_contains": title_contains, "pid": pid})


@mcp.tool()
def window_move_to_monitor(
    monitor: int,
    hwnd: int | None = None,
    title_contains: str | None = None,
    pid: int | None = None,
    position: str = "center",
    use_work_area: bool = True,
) -> dict:
    """Move a window to a specific monitor."""
    return bridge.move_window_to_monitor(
        WindowMoveToMonitorRequest(
            selector={"hwnd": hwnd, "title_contains": title_contains, "pid": pid},
            monitor=monitor,
            position=position,
            use_work_area=use_work_area,
        )
    )


@mcp.tool()
def window_state(state: str, hwnd: int | None = None, title_contains: str | None = None, pid: int | None = None) -> dict:
    """Set a window state to minimize, maximize, or restore."""
    return bridge.set_window_state(
        WindowStateRequest(selector={"hwnd": hwnd, "title_contains": title_contains, "pid": pid}, state=state)
    )


@mcp.tool()
def window_minimize(hwnd: int | None = None, title_contains: str | None = None, pid: int | None = None) -> dict:
    """Minimize a window."""
    return window_state(state="minimize", hwnd=hwnd, title_contains=title_contains, pid=pid)


@mcp.tool()
def window_maximize(hwnd: int | None = None, title_contains: str | None = None, pid: int | None = None) -> dict:
    """Maximize a window."""
    return window_state(state="maximize", hwnd=hwnd, title_contains=title_contains, pid=pid)


@mcp.tool()
def window_restore(hwnd: int | None = None, title_contains: str | None = None, pid: int | None = None) -> dict:
    """Restore a window."""
    return window_state(state="restore", hwnd=hwnd, title_contains=title_contains, pid=pid)


@mcp.tool()
def app_launch(command: str, cwd: str | None = None) -> dict:
    """Launch an app or shell command."""
    return bridge.launch_app(AppLaunchRequest(command=command, cwd=cwd))


@mcp.tool()
def app_switch(pid: int | None = None, exe: str | None = None, title_contains: str | None = None) -> dict:
    """Bring an app window to the foreground."""
    return bridge.switch_app({"pid": pid, "exe": exe, "title_contains": title_contains})


def main() -> None:
    mcp.run()
