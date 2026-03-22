from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator


class WindowSelector(BaseModel):
    hwnd: int | None = None
    title_contains: str | None = None
    title_regex: str | None = None
    url_contains: str | None = None
    pid: int | None = None


class ObserveRequest(BaseModel):
    session_id: str | None = None
    scope: Literal["active_window", "window", "monitor", "desktop"] = "active_window"
    window_selector: WindowSelector | None = None
    monitor: int = Field(default=1, ge=0)
    include_tree: bool = False
    include_ocr: bool = False
    browser_mode: bool = False
    include_elements: bool = False
    include_clickable_candidates: bool = False
    include_regions: bool = False
    include_summary: bool = False
    debug_overlay: bool = False
    image_format: Literal["png", "jpeg"] = "png"
    image_quality: int = Field(default=85, ge=1, le=95)


class ActRequest(BaseModel):
    session_id: str = Field(min_length=1)
    observation_id: str | None = None
    actions: list[dict] = Field(min_length=1, max_length=100)
    capture_after: bool = True
    include_step_results: bool = True
    compact: bool = True
    coordinate_space: Literal["observation", "screen"] = "observation"


class WindowCommandRequest(BaseModel):
    command: Literal[
        "list",
        "get_active",
        "focus",
        "focus_tab",
        "minimize",
        "maximize",
        "restore",
        "move",
        "resize",
        "set_bounds",
        "move_to_monitor",
        "get_monitor",
    ]
    selector: WindowSelector | None = None
    left: int | None = None
    top: int | None = None
    width: int | None = Field(default=None, gt=0)
    height: int | None = Field(default=None, gt=0)
    monitor: int | None = Field(default=None, ge=1)
    position: Literal["center", "top_left", "preserve_offset"] = "center"
    use_work_area: bool = True


class AppCommandRequest(BaseModel):
    command: Literal["list", "launch", "switch", "close", "kill"]
    pid: int | None = None
    exe: str | None = None
    title_contains: str | None = None
    launch_command: str | None = None
    cwd: str | None = None


class ClipboardCommandRequest(BaseModel):
    command: Literal["get", "set", "clear"]
    text: str | None = None
    format: Literal["plain", "html"] = "plain"


class FileCommandRequest(BaseModel):
    command: Literal["list", "read_text", "write_text", "append_text", "exists", "mkdir", "delete", "move", "copy", "open"]
    path: str | None = None
    destination: str | None = None
    text: str | None = None
    recursive: bool = False


class ActionTarget(BaseModel):
    x: int | None = Field(default=None, ge=0)
    y: int | None = Field(default=None, ge=0)
    end_x: int | None = Field(default=None, ge=0)
    end_y: int | None = Field(default=None, ge=0)
    element_id: str | None = None
    automation_id: str | None = None
    name: str | None = None
    class_name: str | None = None
    control_type: str | None = None


class KeyList(BaseModel):
    keys: list[str] = Field(min_length=1, max_length=20)

    @field_validator("keys")
    @classmethod
    def validate_keys(cls, value: list[str]) -> list[str]:
        cleaned = [item.strip() for item in value if item.strip()]
        if not cleaned:
            raise ValueError("At least one non-empty key is required.")
        return cleaned
