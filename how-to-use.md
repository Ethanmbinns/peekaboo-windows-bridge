# How To Use Peekaboo-Style Windows Bridge As An AI Agent

Peekaboo-Style Windows Bridge is meant to be used like a local Peekaboo-style desktop tool:

1. observe the current UI
2. choose the smallest safe next action
3. act
4. observe again and verify

The most important rule is: do not chain blind actions. Re-check the screen after every meaningful step.

## Access Model

There are two ways to use the bridge:

- HTTP API on `http://127.0.0.1:8000`
- MCP server over stdio from `python .\windows_bridge_mcp.py`

## Auth

The local HTTP API is open by default.

That means:

- no API key is required unless the operator explicitly sets `DESKTOP_API_KEY`
- the MCP server never needs the HTTP header because it talks to the bridge directly

If `DESKTOP_API_KEY` is set, include:

- `X-API-Key: <key>`

## Multi-Monitor Support

The bridge supports multiple monitors directly.

Useful rules:

- monitor `0` means the combined virtual desktop
- monitor `1` and above are physical displays
- `list_screens` returns richer metadata, including primary monitor status, work area, DPI, scale, and orientation
- windows can be moved between monitors with semantic window tools

Use these tools when working across displays:

- `list_screens`
- `see(mode="monitor", monitor=N)`
- `screenshot(monitor=N)`
- `screenshot_region(...)`
- `record_region(...)`
- `window_get_monitor(...)`
- `window_move_to_monitor(...)`

## Screenshot Default

The generic `screenshot` tool now defaults to:

- the active window only

That is intentional. It makes click targeting much easier than a full-desktop image.

It also returns a `snapshot_id`, so image-local `x/y` coordinates from that crop can be translated back to the real screen.

If you want something larger, request it explicitly:

- `screenshot(mode="monitor", monitor=2)`
- `screenshot(mode="desktop")`
- `screenshot_region(...)`

For screenshot-first action batches, this matters a lot:

- if the model saw a cropped active-window screenshot, send that screenshot's `snapshot_id` with the next action batch
- that makes the model's `x/y` coordinates resolve relative to the image it actually saw

## Core Workflow

Use this loop for almost everything:

1. `list_windows` or `list_apps` if you need to discover the target app
2. `window_focus` or `app_switch` if the right window is not active
3. `see`
4. inspect the screenshot and UI tree
5. perform one action
6. `see` again
7. verify the result before continuing

This is the preferred order because `element_id` values are tied to a specific snapshot.

For screenshot-first computer-use specifically, the matching loop is:

1. send a screenshot-first action batch with `[{ "type": "screenshot" }]`
2. give that returned screenshot to the model
3. execute the model's returned `actions[]` in order
4. return the post-batch screenshot as `computer_call_output`

## Best Tool Order

Prefer tools in this order:

1. `see`
2. semantic actions against a fresh snapshot
3. window and app controls
4. raw coordinates as a fallback

In practice that means:

1. prefer `snapshot_id + element_id`
2. then `snapshot_id + automation_id`
3. then `snapshot_id + name`
4. only then use `x/y`

## Main Concepts

### Snapshot

A snapshot is created by `see`, and also by `screenshot`.

It contains:

- `snapshot_id`
- a screenshot file path
- the target window or monitor metadata
- a UI Automation tree when available

You should treat `element_id` values as valid only for that snapshot. If the UI changes, capture a new one.

### Semantic Targeting

The bridge is strongest when you act on UI elements rather than coordinates.

Good:

```json
{
  "target": {
    "snapshot_id": "snap_abc123def456",
    "element_id": "0/2/1"
  }
}
```

Less reliable:

```json
{
  "target": {
    "x": 1430,
    "y": 812
  }
}
```

## HTTP Usage

### Health

Use this first to confirm the service is alive:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
```

### Capture The Current Window

```powershell
Invoke-RestMethod `
  -Method Post `
  -Uri http://127.0.0.1:8000/see `
  -ContentType "application/json" `
  -Body '{"mode":"active_window","max_depth":4}'
```

### Default Screenshot Behavior

This returns the foreground window crop:

```powershell
Invoke-RestMethod `
  -Method Post `
  -Uri http://127.0.0.1:8000/screen/screenshot `
  -ContentType "application/json" `
  -Body '{}'
```

### Click Using Coordinates From A Cropped Screenshot

If you visually pick `x/y` from a cropped screenshot, send them back with the returned `snapshot_id`:

```powershell
$shot = Invoke-RestMethod `
  -Method Post `
  -Uri http://127.0.0.1:8000/screen/screenshot `
  -ContentType "application/json" `
  -Body '{}'

Invoke-RestMethod `
  -Method Post `
  -Uri http://127.0.0.1:8000/click `
  -ContentType "application/json" `
  -Body (@{
    target = @{
      snapshot_id = $shot.snapshot_id
      x = 240
      y = 180
    }
    button = "left"
  } | ConvertTo-Json -Depth 5)
```

Those `x/y` values are interpreted relative to the cropped screenshot, not the full desktop.

### Capture A Snapshot And Click An Element

```powershell
$snapshot = Invoke-RestMethod `
  -Method Post `
  -Uri http://127.0.0.1:8000/see `
  -ContentType "application/json" `
  -Body '{"mode":"active_window","max_depth":4}'

Invoke-RestMethod `
  -Method Post `
  -Uri http://127.0.0.1:8000/click `
  -ContentType "application/json" `
  -Body (@{
    target = @{
      snapshot_id = $snapshot.snapshot_id
      element_id = "0/1/0"
    }
    button = "left"
  } | ConvertTo-Json -Depth 5)
```

### Capture Just One Region On A Secondary Monitor

```powershell
Invoke-RestMethod `
  -Method Post `
  -Uri http://127.0.0.1:8000/screen/screenshot-region `
  -ContentType "application/json" `
  -Body '{"left":2560,"top":0,"width":1024,"height":768,"format":"png"}'
```

### Type Into A Focused Or Targeted Element

```powershell
Invoke-RestMethod `
  -Method Post `
  -Uri http://127.0.0.1:8000/type `
  -ContentType "application/json" `
  -Body (@{
    text = "hello from windows bridge"
    target = @{
      snapshot_id = $snapshot.snapshot_id
      element_id = "0/1/0"
    }
    clear_first = $true
    interval = 0.02
  } | ConvertTo-Json -Depth 5)
```

### Enable Auth If The Operator Configured It

If the operator launched the server with `DESKTOP_API_KEY`, add headers:

```powershell
$headers = @{ "X-API-Key" = "change-me" }
Invoke-RestMethod `
  -Method Post `
  -Uri http://127.0.0.1:8000/see `
  -Headers $headers `
  -ContentType "application/json" `
  -Body '{"mode":"active_window","max_depth":4}'
```

## MCP Usage

The MCP server exposes these high-value tools:

- `health`
- `see`
- `list_windows`
- `list_apps`
- `list_screens`
- `click`
- `type_text`
- `drag`
- `scroll`
- `press`
- `hotkey`
- `wait`
- `window_focus`
- `window_move`
- `window_resize`
- `window_set_bounds`
- `app_launch`
- `app_switch`

Typical MCP flow:

1. call `list_windows`
2. call `window_focus` if needed
3. call `see`
4. inspect the returned tree
5. call `click(snapshot_id=..., element_id=...)`
6. call `see` again

If you want the best general-purpose AI workflow, use:

- `POST /actions/run` with `actions`
- or MCP `run_actions(...)`

If you want fewer round-trips, `run_steps(...)` can now batch mixed actions such as:

- `click`
- `wait`
- `screenshot`
- `see`
- `type`
- `press`

`run_actions(...)` accepts action objects in this shape:

- `click`
- `double_click`
- `scroll`
- `keypress`
- `type`
- `wait`
- `move`
- `drag`
- `screenshot`

By default, `run_actions(...)` now returns a compact response:

- small per-step results
- a flattened `capture` object
- `image_url` for the saved screenshot under `/captures/...`

If you want the smallest possible response, set:

- `include_step_results=false`

For multi-monitor workflows:

1. call `list_screens`
2. identify the target monitor
3. use `window_move_to_monitor` if needed
4. use `see(mode="monitor", monitor=...)` or `screenshot_region(...)`
5. act and verify

## Important Tools

### `see`

Use `see` before every meaningful action.

Common inputs:

```json
{
  "mode": "active_window",
  "max_depth": 4,
  "image_format": "png"
}
```

Modes:

- `active_window`
- `window`
- `monitor`
- `desktop`

### `click`

Preferred target forms:

- `snapshot_id + element_id`
- `snapshot_id + automation_id`
- `snapshot_id + name`
- `snapshot_id + x/y` for cropped-image coordinates
- plain `x/y` only for full desktop coordinates

### `run_steps`

Use `run_steps` when you want one request to perform a short sequence and return each intermediate result.

Example shape:

```json
{
  "steps": [
    {
      "action": "click",
      "params": {
        "target": {
          "snapshot_id": "snap_abc123def456",
          "element_id": "0/1/0"
        }
      }
    },
    {
      "action": "wait",
      "params": {
        "seconds": 1.0
      }
    },
    {
      "action": "screenshot",
      "params": {}
    }
  ]
}
```

Supported batch actions now include:

- `move`
- `click`
- `drag`
- `scroll`
- `screenshot`
- `screenshot_region`
- `see`
- `record`
- `record_region`
- `type`
- `press`
- `hotkey`
- `wait`

### `POST /actions/run`

Use this when your agent is following the screenshot-first computer-use pattern.

Request shape:

```json
{
  "snapshot_id": "snap_abc123def456",
  "call_id": "call_001",
  "actions": [
    { "type": "click", "x": 240, "y": 180, "button": "left" },
    { "type": "wait", "seconds": 1.0 }
  ],
  "capture_output": "screenshot",
  "screenshot_mode": "active_window",
  "include_screenshot_base64": true
}
```

Notes:

- `snapshot_id` is strongly recommended when the screenshot the model saw was an active-window crop
- `capture_output` can be `screenshot`, `see`, or `none`
- `call_id` is optional, but if you include it the bridge returns a ready-made `computer_call_output` object
- if you send `steps` instead of `actions`, the bridge still supports the older scripted sequence format
- `compact` defaults to `true` for `actions`
- `include_step_results` defaults to `true`

Screenshot-first example:

```powershell
Invoke-RestMethod `
  -Method Post `
  -Uri http://127.0.0.1:8000/actions/run `
  -ContentType "application/json" `
  -Body '{
    "actions": [
      { "type": "screenshot" }
    ],
    "capture_output": "screenshot",
    "screenshot_mode": "active_window",
    "include_screenshot_base64": true
  }'
```

The response includes:

- `results`
- `capture`
- `snapshot_id`
- `computer_call_output` when `call_id` is present and screenshot base64 was requested

### `type_text`

Use this after you know the target input is correct.

Recommended:

- click or target the input first
- use `clear_first=true` only when replacing existing text
- for multi-character strings such as URLs, the bridge now prefers clipboard paste over raw keystrokes when it is safe to do so

### `drag`

Use non-zero duration for stability.

Recommended order:

1. `see`
2. confirm source and destination
3. `drag`
4. `see` again

### `screenshot_region` and `record_region`

Use these when:

- the desktop is too large to inspect comfortably as a whole
- the app is only relevant in part of a monitor
- you want to debug a drag target or an animation in one area

These operate on absolute desktop coordinates, not monitor-relative coordinates.

### `window_*`

Use window tools instead of coordinate hacks whenever possible.

These are especially useful for:

- bringing a window to the foreground
- minimizing, maximizing, or restoring the window
- checking which monitor currently contains a window
- moving a window to a specific monitor
- moving a window fully onscreen
- resizing a window before interacting with it

### `app_*`

Use app tools when the session needs bootstrapping:

- launch the app
- switch to the app
- then start snapshot-driven interaction

## Recommended Patterns

### Pattern: Open A Known App And Work In It

1. `app_launch`
2. `wait`
3. `app_switch`
4. `see`
5. interact using element targets

### Pattern: Work In The Active Window

1. `see(mode="active_window")`
2. inspect the tree
3. `click`
4. `see`
5. `type_text` or `press`

### Pattern: UI Automation Is Weak

If the tree is poor or missing useful nodes:

1. use `see` for the screenshot
2. reason visually
3. use coordinate fallback
4. verify with a fresh snapshot

## Failure Recovery

If a click misses:

1. take a new snapshot
2. confirm the window is still focused
3. verify the target `element_id` still exists
4. try a semantic selector again
5. only then use coordinates

If typing goes to the wrong place:

1. take a new snapshot
2. identify the intended input
3. click or target that input
4. verify focus if possible
5. type again

If a window is not found:

1. call `list_windows`
2. match by title or pid
3. use `window_focus` or `app_switch`
4. call `see` again

## High-Risk Actions

Treat these as risky:

- `alt+f4`
- `ctrl+w`
- destructive delete actions
- overwrite dialogs
- shortcuts with immediate side effects

For risky actions:

1. take a new snapshot before the action
2. perform exactly one risky action
3. take a new snapshot immediately after

## Minimal Example

To open Notepad and type text:

1. `app_launch(command="notepad")`
2. `wait(seconds=1.0)`
3. `app_switch(title_contains="Notepad")`
4. `see(mode="active_window")`
5. identify the editor element from the tree
6. `type_text(text="hello from windows bridge", snapshot_id=..., element_id=...)`
7. `see(mode="active_window")`
8. verify the text is present

## Final Rule

Use the bridge like this:

- observe
- target
- act
- verify

That is the stable way to control a Windows desktop with an AI agent.
