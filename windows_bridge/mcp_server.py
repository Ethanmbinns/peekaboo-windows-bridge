from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from windows_bridge.bridge import bridge
from windows_bridge.models import ActRequest, AppCommandRequest, ClipboardCommandRequest, FileCommandRequest, ObserveRequest, WindowCommandRequest


mcp = FastMCP("Windows Bridge v2", json_response=True)


@mcp.tool()
def health() -> dict:
    """Return bridge health and supported v2 surfaces."""
    return bridge.health()


@mcp.tool()
def observe(
    session_id: str | None = None,
    scope: str = "active_window",
    hwnd: int | None = None,
    title_contains: str | None = None,
    title_regex: str | None = None,
    url_contains: str | None = None,
    pid: int | None = None,
    monitor: int = 1,
    include_tree: bool = False,
    include_ocr: bool = False,
    browser_mode: bool = False,
    include_elements: bool = False,
    include_clickable_candidates: bool = False,
    include_regions: bool = False,
    include_summary: bool = False,
    debug_overlay: bool = False,
    image_format: str = "png",
    image_quality: int = 85,
) -> dict:
    """Capture the current UI state and create or update a session observation."""
    window_selector = None
    if any(value is not None for value in (hwnd, title_contains, title_regex, url_contains, pid)):
        window_selector = {"hwnd": hwnd, "title_contains": title_contains, "title_regex": title_regex, "url_contains": url_contains, "pid": pid}
    return bridge.observe(
        ObserveRequest(
            session_id=session_id,
            scope=scope,
            window_selector=window_selector,
            monitor=monitor,
            include_tree=include_tree,
            include_ocr=include_ocr,
            browser_mode=browser_mode,
            include_elements=include_elements,
            include_clickable_candidates=include_clickable_candidates,
            include_regions=include_regions,
            include_summary=include_summary,
            debug_overlay=debug_overlay,
            image_format=image_format,
            image_quality=image_quality,
        )
    )


@mcp.tool()
def act(
    session_id: str,
    actions: list[dict],
    observation_id: str | None = None,
    capture_after: bool = True,
    include_step_results: bool = True,
    compact: bool = True,
    coordinate_space: str = "observation",
) -> dict:
    """Run actions against the latest observation in a session and optionally capture the result."""
    return bridge.act(
        ActRequest(
            session_id=session_id,
            observation_id=observation_id,
            actions=actions,
            capture_after=capture_after,
            include_step_results=include_step_results,
            compact=compact,
            coordinate_space=coordinate_space,
        )
    )


@mcp.tool()
def window(
    command: str,
    hwnd: int | None = None,
    title_contains: str | None = None,
    title_regex: str | None = None,
    url_contains: str | None = None,
    pid: int | None = None,
    left: int | None = None,
    top: int | None = None,
    width: int | None = None,
    height: int | None = None,
    monitor: int | None = None,
    position: str = "center",
    use_work_area: bool = True,
) -> dict:
    """Inspect or control windows with one normalized command surface."""
    selector = None
    if any(value is not None for value in (hwnd, title_contains, title_regex, url_contains, pid)):
        selector = {"hwnd": hwnd, "title_contains": title_contains, "title_regex": title_regex, "url_contains": url_contains, "pid": pid}
    return bridge.window(
        WindowCommandRequest(
            command=command,
            selector=selector,
            left=left,
            top=top,
            width=width,
            height=height,
            monitor=monitor,
            position=position,
            use_work_area=use_work_area,
        )
    )


@mcp.tool()
def app(
    command: str,
    pid: int | None = None,
    exe: str | None = None,
    title_contains: str | None = None,
    launch_command: str | None = None,
    cwd: str | None = None,
) -> dict:
    """Inspect or control apps and processes with one normalized command surface."""
    return bridge.app(
        AppCommandRequest(
            command=command,
            pid=pid,
            exe=exe,
            title_contains=title_contains,
            launch_command=launch_command,
            cwd=cwd,
        )
    )


@mcp.tool()
def clipboard(command: str, text: str | None = None, format: str = "plain") -> dict:
    """Read or update the text clipboard."""
    return bridge.clipboard(ClipboardCommandRequest(command=command, text=text, format=format))


@mcp.tool()
def file(
    command: str,
    path: str | None = None,
    destination: str | None = None,
    text: str | None = None,
    recursive: bool = False,
) -> dict:
    """Perform user-level file operations."""
    return bridge.file(
        FileCommandRequest(
            command=command,
            path=path,
            destination=destination,
            text=text,
            recursive=recursive,
        )
    )


def main() -> None:
    mcp.run()
