---
name: peekaboo-windows-bridge
description: Use when an AI agent needs to control a local Windows PC through Peekaboo-Style Windows Bridge v2. Covers the session-based screenshot-first workflow, the six public commands, exact argument shapes, examples for every command, browser and CMS workflows, multi-monitor guidance, file and clipboard operations, failure recovery, and anti-patterns.
---

# Peekaboo-Style Windows Bridge v2

Use this skill when you are operating a Windows machine through the local bridge in this repo.

The bridge is MCP-first, but the HTTP API mirrors the same six commands:

- `observe`
- `act`
- `window`
- `app`
- `clipboard`
- `file`

## If You Only Remember 5 Rules

1. Start with `observe`.
2. Use the returned `session_id` for all later `act` calls.
3. Treat `x/y` inside `act` as observation-local by default.
4. Keep action batches short, then re-observe.
5. Use `window`, `app`, `clipboard`, and `file` instead of UI hacks when the task is really about system control.

## Mental Model

Think of the bridge like this:

- `observe` gives the model eyes and creates session context
- `act` uses the latest observation in that session unless you explicitly override it
- `window` handles window state and placement
- `app` handles process and application lifecycle
- `clipboard` handles text clipboard state
- `file` handles normal user-level file operations

The old bug class was:

- model sees a cropped window screenshot
- model clicks with coordinates treated as full-desktop coordinates
- click lands in the wrong place

v2 fixes that by making session observation coordinates the default.

## Default Assumptions

- the bridge is running locally on `http://127.0.0.1:8000`
- screenshots default to the active window unless you choose another scope
- MCP is the primary interface
- HTTP mirrors the MCP tools
- OCR is available through `include_ocr=true`
- richer browser metadata is Chrome-only and exposed via `browser_mode=true`

## Public Tools

### `health()`

Use this to confirm the bridge is alive and to inspect available screens.

MCP:

```python
health()
```

HTTP:

```http
GET /health
```

What it returns:

- overall status
- screen size
- failsafe state
- public v2 surfaces
- available monitor metadata

## `observe`

### Signature

MCP:

```python
observe(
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
)
```

HTTP:

```json
{
  "session_id": "optional-existing-session",
  "scope": "active_window",
  "window_selector": {
    "hwnd": 123,
    "title_contains": "Chrome",
    "title_regex": "Chrome$",
    "url_contains": "wordpress",
    "pid": 456
  },
  "monitor": 1,
  "include_tree": false,
  "include_ocr": false,
  "browser_mode": false,
  "include_elements": false,
  "include_clickable_candidates": false,
  "include_regions": false,
  "include_summary": false,
  "debug_overlay": false,
  "image_format": "png",
  "image_quality": 85
}
```

### Scope values

- `active_window`
- `window`
- `monitor`
- `desktop`

### When to use `include_tree`

Set `include_tree=true` when you want later `act` calls to target UI elements by:

- `element_id`
- `automation_id`
- `name`
- `class_name`
- `control_type`

If you only need visual clicks, keep it off to save context.

### Example: observe the active window

```python
observe()
```

### Example: observe a specific window by title

```python
observe(scope="window", title_contains="WordPress", include_tree=True)
```

### Example: observe a specific monitor

```python
observe(scope="monitor", monitor=2)
```

### Example: observe the full desktop

```python
observe(scope="desktop")
```

### What `observe` returns

- `session_id`
- `observation_id`
- `result.target`
- `capture`

Important `capture` fields:

- `kind`
- `mode`
- `image_path`
- `image_url`
- `bounds`
- `window`
- `monitor`
- `tree` when requested
- `ocr` when requested
- `elements` when requested
- `clickable_candidates` when requested
- `regions` when requested
- `summary` when requested
- `browser` when `browser_mode=true`
- `debug_overlay_path` and `debug_overlay_url` when requested

## `act`

### Signature

MCP:

```python
act(
    session_id: str,
    actions: list[dict],
    observation_id: str | None = None,
    capture_after: bool = True,
    include_step_results: bool = True,
    compact: bool = True,
    coordinate_space: str = "observation",
)
```

HTTP:

```json
{
  "session_id": "session_abc123",
  "observation_id": "optional-older-observation",
  "actions": [],
  "capture_after": true,
  "include_step_results": true,
  "compact": true,
  "coordinate_space": "observation"
}
```

### Coordinate behavior

Default:

- `coordinate_space="observation"`

That means:

- `x/y` are relative to the last observation image in the session

Only use:

- `coordinate_space="screen"`

when you intentionally want raw desktop coordinates.

### Supported action types

- `screenshot`
- `click`
- `double_click`
- `right_click`
- `move`
- `drag`
- `scroll`
- `type`
- `find_text`
- `click_text`
- `click_label`
- `type_into_text_near`
- `click_right_of_text`
- `click_below_text`
- `click_inside_nearest_panel`
- `press`
- `hotkey`
- `keypress`
- `wait`
- `wait_for_text`
- `wait_for_window_title`
- `wait_for_element_name`
- `wait_for_visual_change`
- `paste_text`
- `paste_html`

### Action examples

#### `screenshot`

Use when you want a fresh capture through `act`.

```python
act(
    session_id=session_id,
    actions=[{"type": "screenshot"}],
    include_step_results=False,
)
```

#### `click`

Observation-local click:

```python
act(
    session_id=session_id,
    actions=[{"type": "click", "x": 240, "y": 180}],
)
```

Element-based click:

```python
act(
    session_id=session_id,
    actions=[{"type": "click", "element_id": "0/3/2"}],
)
```

#### `double_click`

```python
act(
    session_id=session_id,
    actions=[{"type": "double_click", "x": 320, "y": 220}],
)
```

#### `right_click`

```python
act(
    session_id=session_id,
    actions=[{"type": "right_click", "x": 400, "y": 300}],
)
```

#### `move`

```python
act(
    session_id=session_id,
    actions=[{"type": "move", "x": 500, "y": 280}],
    capture_after=False,
)
```

#### `drag`

```python
act(
    session_id=session_id,
    actions=[{
        "type": "drag",
        "x": 220,
        "y": 320,
        "end_x": 520,
        "end_y": 320,
        "duration": 0.6
    }],
)
```

#### `scroll`

Vertical scroll:

```python
act(
    session_id=session_id,
    actions=[{"type": "scroll", "x": 700, "y": 500, "scroll_y": -600}],
)
```

Horizontal scroll:

```python
act(
    session_id=session_id,
    actions=[{"type": "scroll", "x": 700, "y": 500, "scroll_x": 400}],
)
```

#### `type`

Simple focused typing:

```python
act(
    session_id=session_id,
    actions=[{"type": "type", "text": "hello world"}],
)
```

Click and type:

```python
act(
    session_id=session_id,
    actions=[{
        "type": "type",
        "x": 300,
        "y": 52,
        "text": "https://example.com",
        "clear_first": True
    }],
)
```

Important typing behavior:

- multi-character strings prefer clipboard paste when safe
- this is better for URLs, prompts, and longer text
- if clipboard overwrite would be unsafe, the bridge falls back to slower keystrokes

#### `press`

```python
act(
    session_id=session_id,
    actions=[{"type": "press", "key": "enter"}],
)
```

Multiple presses:

```python
act(
    session_id=session_id,
    actions=[{"type": "press", "key": "tab", "presses": 3}],
)
```

#### `hotkey`

```python
act(
    session_id=session_id,
    actions=[{"type": "hotkey", "keys": ["ctrl", "l"]}],
)
```

#### `keypress`

Single key:

```python
act(
    session_id=session_id,
    actions=[{"type": "keypress", "keys": ["enter"]}],
)
```

Chord:

```python
act(
    session_id=session_id,
    actions=[{"type": "keypress", "keys": ["ctrl", "a"]}],
)
```

#### `wait`

```python
act(
    session_id=session_id,
    actions=[{"type": "wait", "seconds": 1.5}],
)
```

### Recommended `act` patterns

#### Short click-then-verify

```python
act(
    session_id=session_id,
    actions=[
        {"type": "click", "x": 240, "y": 180},
        {"type": "wait", "seconds": 1.0},
    ],
)
```

#### Smallest possible response

```python
act(
    session_id=session_id,
    actions=[{"type": "screenshot"}],
    include_step_results=False,
)
```

#### Explicit desktop coordinates

```python
act(
    session_id=session_id,
    coordinate_space="screen",
    actions=[{"type": "click", "x": 2560, "y": 400}],
)
```

## `window`

### Signature

MCP:

```python
window(
    command: str,
    hwnd: int | None = None,
    title_contains: str | None = None,
    pid: int | None = None,
    left: int | None = None,
    top: int | None = None,
    width: int | None = None,
    height: int | None = None,
    monitor: int | None = None,
    position: str = "center",
    use_work_area: bool = True,
)
```

### Commands and examples

#### `list`

```python
window(command="list")
```

#### `get_active`

```python
window(command="get_active")
```

#### `focus`

```python
window(command="focus", title_contains="Chrome")
```

#### `minimize`

```python
window(command="minimize", title_contains="Notepad")
```

#### `maximize`

```python
window(command="maximize", title_contains="Notepad")
```

#### `restore`

```python
window(command="restore", title_contains="Notepad")
```

#### `move`

```python
window(command="move", title_contains="Chrome", left=100, top=80)
```

#### `resize`

```python
window(command="resize", title_contains="Chrome", width=1280, height=900)
```

#### `set_bounds`

```python
window(
    command="set_bounds",
    title_contains="Chrome",
    left=40,
    top=40,
    width=1400,
    height=1000,
)
```

#### `move_to_monitor`

```python
window(
    command="move_to_monitor",
    title_contains="Chrome",
    monitor=2,
    position="center",
    use_work_area=True,
)
```

#### `get_monitor`

```python
window(command="get_monitor", title_contains="Chrome")
```

### When to use `window`

Use `window` instead of UI clicking when the task is really:

- bring this app to the front
- minimize, maximize, or restore it
- move it to another monitor
- standardize its position or size before acting

## `app`

### Signature

MCP:

```python
app(
    command: str,
    pid: int | None = None,
    exe: str | None = None,
    title_contains: str | None = None,
    launch_command: str | None = None,
    cwd: str | None = None,
)
```

### Commands and examples

#### `list`

```python
app(command="list")
```

#### `launch`

```python
app(command="launch", launch_command="notepad")
```

Launch with a working directory:

```python
app(command="launch", launch_command="code .", cwd="C:\\Users\\ethan\\Desktop")
```

#### `switch`

```python
app(command="switch", title_contains="Chrome")
```

#### `close`

```python
app(command="close", title_contains="Notepad")
```

#### `kill`

```python
app(command="kill", exe="notepad.exe")
```

## `clipboard`

### Signature

MCP:

```python
clipboard(command: str, text: str | None = None)
```

### Commands and examples

#### `get`

```python
clipboard(command="get")
```

#### `set`

```python
clipboard(command="set", text="hello from the bridge")
```

#### `clear`

```python
clipboard(command="clear")
```

### When to use `clipboard`

Use `clipboard` when:

- you want to inspect current text clipboard state
- you want to stage text for another app
- you want deterministic copy/paste workflows

## `file`

### Signature

MCP:

```python
file(
    command: str,
    path: str | None = None,
    destination: str | None = None,
    text: str | None = None,
    recursive: bool = False,
)
```

### Commands and examples

#### `list`

```python
file(command="list", path="C:\\Users\\ethan\\Desktop")
```

#### `read_text`

```python
file(command="read_text", path="C:\\Users\\ethan\\Desktop\\notes.txt")
```

#### `write_text`

```python
file(
    command="write_text",
    path="C:\\Users\\ethan\\Desktop\\notes.txt",
    text="hello world",
)
```

#### `append_text`

```python
file(
    command="append_text",
    path="C:\\Users\\ethan\\Desktop\\notes.txt",
    text="\nmore text",
)
```

#### `exists`

```python
file(command="exists", path="C:\\Users\\ethan\\Desktop\\notes.txt")
```

#### `mkdir`

```python
file(command="mkdir", path="C:\\Users\\ethan\\Desktop\\bridge-output")
```

#### `delete`

```python
file(command="delete", path="C:\\Users\\ethan\\Desktop\\old-file.txt")
```

#### `move`

```python
file(
    command="move",
    path="C:\\Users\\ethan\\Desktop\\old.txt",
    destination="C:\\Users\\ethan\\Desktop\\archive\\old.txt",
)
```

#### `copy`

```python
file(
    command="copy",
    path="C:\\Users\\ethan\\Desktop\\notes.txt",
    destination="C:\\Users\\ethan\\Desktop\\backup\\notes.txt",
)
```

#### `open`

```python
file(command="open", path="C:\\Users\\ethan\\Desktop\\notes.txt")
```

## Browser Workflow

Use this for websites and web apps.

1. `window(command="focus", title_contains="Chrome")`
2. `observe(scope="active_window", include_ocr=True, include_elements=True, include_clickable_candidates=True, browser_mode=True)`
3. `act(... click_text/type_into_text_near/wait_for_text ...)`
4. verify with returned `capture`

Example:

```python
obs = observe(scope="active_window")
act(
    session_id=obs["session_id"],
    actions=[
        {"type": "type", "x": 300, "y": 52, "text": "https://example.com", "clear_first": True},
        {"type": "press", "key": "enter"},
        {"type": "wait_for_text", "text": "Example Domain", "timeout": 8},
    ],
)
```

Chrome-only helpers:

- `observe(..., browser_mode=True)` adds page title, current URL, tab count, and browser-derived controls
- `window(command="focus_tab", title_contains="Home")` focuses a visible Chrome tab by title

## WordPress / CMS Workflow

Recommended pattern:

1. focus browser window
2. `observe(scope="active_window", include_tree=False)`
3. click one control
4. wait briefly
5. inspect the returned post-action capture
6. repeat

Do not queue long blind click chains.

If the editor surface is complicated:

- use `include_tree=True` and target stable elements
- otherwise stay visual and keep steps tiny

## Multi-Monitor Workflow

Key rules:

- monitor `0` in health data means the combined virtual desktop
- physical monitors start at `1`
- `observe(scope="monitor", monitor=N)` observes a specific display
- `window(command="move_to_monitor", ...)` repositions apps semantically

Example:

```python
window(command="move_to_monitor", title_contains="Chrome", monitor=2, position="center")
obs = observe(scope="monitor", monitor=2)
```

## File + Clipboard Workflow

Useful for cross-app automation.

Example:

```python
file(command="write_text", path="C:\\Users\\ethan\\Desktop\\payload.txt", text="hello")
clipboard(command="set", text="hello from clipboard")
obs = observe(scope="active_window")
act(session_id=obs["session_id"], actions=[{"type": "hotkey", "keys": ["ctrl", "v"]}])
```

## Window-State Workflow

Example:

```python
window(command="focus", title_contains="Chrome")
window(command="maximize", title_contains="Chrome")
obs = observe(scope="active_window")
```

## Failure Recovery

### If a click misses

1. get a fresh `observe`
2. make sure you are still using the same `session_id`
3. verify the app window did not move or resize
4. retry with a smaller action batch

### If text is mangled

1. refocus the input
2. prefer `type` over repeated `keypress`
3. use `clear_first` for URL bars and search boxes
4. verify with a fresh capture

### If a window is wrong or missing

1. use `window(command="list")` or `app(command="list")`
2. use `window(command="focus", ...)` or `app(command="switch", ...)`
3. then re-run `observe`

### If an element selector fails

1. re-run `observe(include_tree=True)`
2. verify the element still exists in the current UI
3. if the app has weak UI Automation support, fall back to observation-local `x/y`

## Anti-Patterns

Do not do these:

- long blind action chains
- desktop `x/y` when observation-local coordinates would work
- repeated raw keypresses for URLs or long text
- clicking window chrome for minimize/maximize/restore when `window` can do it directly
- using stale `observation_id` after a major layout change when precision matters

## Decision Rules

Use:

- `observe` when you need eyes
- `act` when you need in-app interaction
- `window` when the issue is state, focus, placement, or monitor
- `app` when the issue is launch/switch/close/kill
- `clipboard` when the issue is text transfer
- `file` when the issue is local files

That is the shortest reliable path through this bridge.
