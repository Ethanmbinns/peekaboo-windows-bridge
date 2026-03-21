from __future__ import annotations

import uvicorn
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from windows_bridge.bridge import bridge
from windows_bridge.config import API_KEY, CAPTURES_DIR, HOST, PORT
from windows_bridge.models import (
    AppLaunchRequest,
    AppSelector,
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
    WindowSelector,
    WindowStateRequest,
)


def require_api_key(x_api_key: str | None = Header(default=None)) -> None:
    if not API_KEY:
        return
    if x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key header.")


def as_http_error(func, *args, **kwargs):
    try:
        return func(*args, **kwargs)
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc


app = FastAPI(
    title="Windows Bridge API",
    version="2.0.0",
    description=(
        "A Windows-native desktop automation bridge with screenshots, UI Automation snapshots, "
        "semantic element targeting, window/app controls, and low-level mouse/keyboard fallbacks."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1", "http://localhost"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/captures", StaticFiles(directory=str(CAPTURES_DIR)), name="captures")


@app.get("/")
def root(_: None = Depends(require_api_key)) -> dict:
    return {
        "name": "Windows Bridge API",
        "version": app.version,
        "auth_required": bool(API_KEY),
        "auth_header": "X-API-Key" if API_KEY else None,
        "captures_dir": str(CAPTURES_DIR),
        "mcp_entrypoint": "python .\\windows_bridge_mcp.py",
        "computer_actions_route": "/actions/run",
    }


@app.get("/health")
def health() -> dict:
    return bridge.health()


@app.get("/list/screens")
def list_screens(_: None = Depends(require_api_key)) -> dict:
    return {"screens": as_http_error(bridge.list_screens)}


@app.get("/list/windows")
def list_windows(_: None = Depends(require_api_key)) -> dict:
    return {"windows": as_http_error(bridge.list_windows)}


@app.get("/list/apps")
def list_apps(_: None = Depends(require_api_key)) -> dict:
    return {"apps": as_http_error(bridge.list_apps)}


@app.post("/see")
def see(payload: SeeRequest, _: None = Depends(require_api_key)) -> dict:
    return as_http_error(bridge.see, payload)


@app.get("/snapshots/{snapshot_id}")
def get_snapshot(snapshot_id: str, _: None = Depends(require_api_key)) -> dict:
    return as_http_error(bridge.get_snapshot, snapshot_id)


@app.post("/screen/screenshot")
def screenshot(payload: ScreenshotRequest, _: None = Depends(require_api_key)) -> dict:
    return as_http_error(bridge.screenshot, payload)


@app.post("/screen/screenshot-region")
def screenshot_region(payload: RegionScreenshotRequest, _: None = Depends(require_api_key)) -> dict:
    return as_http_error(bridge.screenshot_region, payload)


@app.post("/screen/record")
def record(payload: RecordVideoRequest, _: None = Depends(require_api_key)) -> dict:
    return as_http_error(bridge.record_video, payload)


@app.post("/screen/record-region")
def record_region(payload: RegionRecordRequest, _: None = Depends(require_api_key)) -> dict:
    return as_http_error(bridge.record_region, payload)


@app.post("/move")
@app.post("/mouse/move")
def move(payload: MoveRequest, _: None = Depends(require_api_key)) -> dict:
    return as_http_error(bridge.move, payload)


@app.post("/click")
@app.post("/mouse/click")
def click(payload: ClickRequest, _: None = Depends(require_api_key)) -> dict:
    return as_http_error(bridge.click, payload)


@app.post("/drag")
@app.post("/mouse/drag")
def drag(payload: DragRequest, _: None = Depends(require_api_key)) -> dict:
    return as_http_error(bridge.drag, payload)


@app.post("/scroll")
@app.post("/mouse/scroll")
def scroll(payload: ScrollRequest, _: None = Depends(require_api_key)) -> dict:
    return as_http_error(bridge.scroll, payload)


@app.post("/type")
@app.post("/keyboard/type")
def type_text(payload: TypeRequest, _: None = Depends(require_api_key)) -> dict:
    return as_http_error(bridge.type_text, payload)


@app.post("/press")
@app.post("/keyboard/press")
def press(payload: PressRequest, _: None = Depends(require_api_key)) -> dict:
    return as_http_error(bridge.press, payload)


@app.post("/hotkey")
@app.post("/keyboard/hotkey")
def hotkey(payload: HotkeyRequest, _: None = Depends(require_api_key)) -> dict:
    return as_http_error(bridge.hotkey, payload)


@app.post("/wait")
@app.post("/actions/wait")
def wait(payload: WaitRequest, _: None = Depends(require_api_key)) -> dict:
    return as_http_error(bridge.wait, payload)


@app.post("/actions/run")
def run_actions(payload: dict, _: None = Depends(require_api_key)) -> dict:
    if "steps" in payload:
        return as_http_error(bridge.run, RunRequest(**payload))
    return as_http_error(bridge.run_computer_actions, ComputerActionBatchRequest(**payload))


@app.post("/openai/computer/actions")
def run_openai_computer_actions(payload: ComputerActionBatchRequest, _: None = Depends(require_api_key)) -> dict:
    return as_http_error(bridge.run_computer_actions, payload)


@app.post("/window/focus")
def window_focus(payload: WindowSelector, _: None = Depends(require_api_key)) -> dict:
    return as_http_error(bridge.focus_window, payload.model_dump())


@app.post("/window/move")
def window_move(payload: WindowMoveRequest, _: None = Depends(require_api_key)) -> dict:
    return as_http_error(bridge.move_window, payload)


@app.post("/window/resize")
def window_resize(payload: WindowResizeRequest, _: None = Depends(require_api_key)) -> dict:
    return as_http_error(bridge.resize_window, payload)


@app.post("/window/set-bounds")
def window_set_bounds(payload: WindowBoundsRequest, _: None = Depends(require_api_key)) -> dict:
    return as_http_error(bridge.set_window_bounds, payload)


@app.post("/window/get-monitor")
def window_get_monitor(payload: WindowSelector, _: None = Depends(require_api_key)) -> dict:
    return as_http_error(bridge.get_window_monitor, payload.model_dump())


@app.post("/window/move-to-monitor")
def window_move_to_monitor(payload: WindowMoveToMonitorRequest, _: None = Depends(require_api_key)) -> dict:
    return as_http_error(bridge.move_window_to_monitor, payload)


@app.post("/window/state")
def window_state(payload: WindowStateRequest, _: None = Depends(require_api_key)) -> dict:
    return as_http_error(bridge.set_window_state, payload)


@app.post("/window/minimize")
def window_minimize(payload: WindowSelector, _: None = Depends(require_api_key)) -> dict:
    return as_http_error(bridge.set_window_state, WindowStateRequest(selector=payload, state="minimize"))


@app.post("/window/maximize")
def window_maximize(payload: WindowSelector, _: None = Depends(require_api_key)) -> dict:
    return as_http_error(bridge.set_window_state, WindowStateRequest(selector=payload, state="maximize"))


@app.post("/window/restore")
def window_restore(payload: WindowSelector, _: None = Depends(require_api_key)) -> dict:
    return as_http_error(bridge.set_window_state, WindowStateRequest(selector=payload, state="restore"))


@app.post("/window/close")
def window_close(payload: WindowSelector, _: None = Depends(require_api_key)) -> dict:
    return as_http_error(bridge.close_window, payload.model_dump())


@app.post("/app/launch")
def app_launch(payload: AppLaunchRequest, _: None = Depends(require_api_key)) -> dict:
    return as_http_error(bridge.launch_app, payload)


@app.post("/app/switch")
def app_switch(payload: AppSelector, _: None = Depends(require_api_key)) -> dict:
    return as_http_error(bridge.switch_app, payload.model_dump())


def print_startup_banner() -> None:
    print()
    print("Windows Bridge API")
    print(f"Listening on: http://{HOST}:{PORT}")
    if API_KEY:
        print(f"API key: {API_KEY}")
        print("Header: X-API-Key")
    else:
        print("API key: disabled for local use")
    print(f"Captures: {CAPTURES_DIR}")
    print("MCP entrypoint: python .\\windows_bridge_mcp.py")
    print()


def main() -> None:
    print_startup_banner()
    uvicorn.run("windows_bridge.http_server:app", host=HOST, port=PORT, reload=False)
