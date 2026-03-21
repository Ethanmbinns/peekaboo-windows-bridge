from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator


class ElementQuery(BaseModel):
    snapshot_id: str | None = None
    element_id: str | None = None
    automation_id: str | None = None
    name: str | None = None
    class_name: str | None = None
    control_type: str | None = None
    hwnd: int | None = None
    x: int | None = Field(default=None, ge=0)
    y: int | None = Field(default=None, ge=0)


class SeeRequest(BaseModel):
    mode: Literal["desktop", "active_window", "window", "monitor"] = "active_window"
    hwnd: int | None = None
    title_contains: str | None = None
    monitor: int = Field(default=1, ge=0)
    max_depth: int = Field(default=4, ge=1, le=8)
    include_screenshot_base64: bool = False
    image_format: Literal["png", "jpeg"] = "png"


class ScreenshotRequest(BaseModel):
    mode: Literal["active_window", "window", "monitor", "desktop"] = "active_window"
    hwnd: int | None = None
    title_contains: str | None = None
    monitor: int = Field(default=1, ge=0)
    format: Literal["png", "jpeg"] = "png"
    return_base64: bool = False


class RegionScreenshotRequest(BaseModel):
    left: int
    top: int
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    format: Literal["png", "jpeg"] = "png"
    return_base64: bool = False


class RecordVideoRequest(BaseModel):
    duration_seconds: float = Field(default=5.0, ge=0.5, le=30.0)
    fps: int = Field(default=8, ge=1, le=30)
    monitor: int = Field(default=1, ge=0)


class RegionRecordRequest(BaseModel):
    left: int
    top: int
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    duration_seconds: float = Field(default=5.0, ge=0.5, le=30.0)
    fps: int = Field(default=8, ge=1, le=30)


class MoveRequest(BaseModel):
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    duration: float = Field(default=0.0, ge=0.0, le=10.0)


class ClickRequest(BaseModel):
    target: ElementQuery | None = None
    button: Literal["left", "middle", "right"] = "left"
    clicks: int = Field(default=1, ge=1, le=10)
    interval: float = Field(default=0.0, ge=0.0, le=2.0)
    duration: float = Field(default=0.0, ge=0.0, le=2.0)


class DragRequest(BaseModel):
    from_target: ElementQuery | None = None
    to_target: ElementQuery | None = None
    start_x: int | None = Field(default=None, ge=0)
    start_y: int | None = Field(default=None, ge=0)
    end_x: int | None = Field(default=None, ge=0)
    end_y: int | None = Field(default=None, ge=0)
    button: Literal["left", "middle", "right"] = "left"
    duration: float = Field(default=0.5, ge=0.0, le=30.0)


class ScrollRequest(BaseModel):
    target: ElementQuery | None = None
    clicks: int = Field(ge=-5000, le=5000)


class TypeRequest(BaseModel):
    text: str = Field(min_length=1, max_length=10000)
    target: ElementQuery | None = None
    clear_first: bool = False
    interval: float = Field(default=0.0, ge=0.0, le=1.0)


class PressRequest(BaseModel):
    key: str = Field(min_length=1, max_length=64)
    presses: int = Field(default=1, ge=1, le=50)
    interval: float = Field(default=0.0, ge=0.0, le=1.0)


class HotkeyRequest(BaseModel):
    keys: list[str] = Field(min_length=1, max_length=10)

    @field_validator("keys")
    @classmethod
    def validate_keys(cls, value: list[str]) -> list[str]:
        cleaned = [item.strip() for item in value if item.strip()]
        if not cleaned:
            raise ValueError("At least one non-empty key is required.")
        return cleaned


class WaitRequest(BaseModel):
    seconds: float = Field(ge=0.0, le=120.0)


class KeypressRequest(BaseModel):
    keys: list[str] = Field(min_length=1, max_length=20)

    @field_validator("keys")
    @classmethod
    def validate_keys(cls, value: list[str]) -> list[str]:
        cleaned = [item.strip() for item in value if item.strip()]
        if not cleaned:
            raise ValueError("At least one non-empty key is required.")
        return cleaned


class WindowSelector(BaseModel):
    hwnd: int | None = None
    title_contains: str | None = None
    pid: int | None = None


class WindowBoundsRequest(BaseModel):
    selector: WindowSelector
    left: int
    top: int
    width: int = Field(gt=0)
    height: int = Field(gt=0)


class WindowMoveRequest(BaseModel):
    selector: WindowSelector
    left: int
    top: int


class WindowResizeRequest(BaseModel):
    selector: WindowSelector
    width: int = Field(gt=0)
    height: int = Field(gt=0)


class WindowMoveToMonitorRequest(BaseModel):
    selector: WindowSelector
    monitor: int = Field(ge=1)
    position: Literal["center", "top_left", "preserve_offset"] = "center"
    use_work_area: bool = True


class WindowStateRequest(BaseModel):
    selector: WindowSelector
    state: Literal["minimize", "maximize", "restore"]


class AppLaunchRequest(BaseModel):
    command: str = Field(min_length=1)
    cwd: str | None = None


class AppSelector(BaseModel):
    pid: int | None = None
    exe: str | None = None
    title_contains: str | None = None


class RunStep(BaseModel):
    action: Literal[
        "move",
        "click",
        "double_click",
        "drag",
        "scroll",
        "screenshot",
        "screenshot_region",
        "see",
        "keypress",
        "record",
        "record_region",
        "type",
        "press",
        "hotkey",
        "wait",
    ]
    params: dict = Field(default_factory=dict)


class RunRequest(BaseModel):
    steps: list[RunStep] = Field(min_length=1, max_length=100)


class ComputerActionBatchRequest(BaseModel):
    actions: list[dict] = Field(min_length=1, max_length=100)
    snapshot_id: str | None = None
    call_id: str | None = None
    capture_output: Literal["screenshot", "see", "none"] = "screenshot"
    screenshot_mode: Literal["active_window", "window", "monitor", "desktop"] = "active_window"
    monitor: int = Field(default=1, ge=0)
    hwnd: int | None = None
    title_contains: str | None = None
    max_depth: int = Field(default=4, ge=1, le=8)
    include_screenshot_base64: bool = True
    compact: bool = True
    include_step_results: bool = True
