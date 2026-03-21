# Peekaboo-Style Windows Bridge

Peekaboo-Style Windows Bridge is an unofficial local Windows desktop automation bridge inspired by Peekaboo's tool shape.

It exposes:

- a local FastAPI server for screenshots, UI snapshots, window/app control, and input automation
- a stdio MCP server for AI tools such as `see`, `click`, `type_text`, `window_focus`, and `app_launch`
- a computer-use batch route that accepts action arrays like `click`, `double_click`, `scroll`, `keypress`, `type`, `wait`, `move`, `drag`, and `screenshot`
- low-level mouse and keyboard fallbacks for apps that do not expose rich UI Automation data

This project is not the official Peekaboo project. It is a Windows-native bridge designed around the same local, agent-friendly workflow.

## Features

- `see` captures a screenshot plus a Windows UI Automation tree for the active window or a selected window
- `screenshot` now defaults to a tight active-window crop instead of a full desktop image
- `screenshot` now returns a `snapshot_id`, so cropped-image coordinates can be translated back to real screen coordinates
- element-targeted actions via `snapshot_id` + `element_id`
- screenshots and short screen recordings
- mouse move, click, scroll, drag, and drop
- keyboard typing, key presses, and hotkeys
- safer multi-character typing that prefers clipboard paste for things like URLs
- screenshot-first action batching with a ready-to-forward `computer_call_output` payload when you want it
- visible window discovery plus focus, move, resize, set-bounds, and minimize/maximize/restore state control
- app listing, launching, and switching
- FastAPI and MCP backed by the same Windows bridge code

## Install

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Run The HTTP API

```powershell
python .\desktop_control_api.py
```

Default address:

`http://127.0.0.1:8000`

The default `screenshot` behavior is now active-window focused. Use explicit monitor or desktop modes when you want a larger capture.

## Run The MCP Server

```powershell
python .\windows_bridge_mcp.py
```

Example MCP config:

```json
{
  "mcpServers": {
    "windows-bridge": {
      "command": "python",
      "args": ["C:\\Users\\ethan\\Desktop\\desktop-use\\windows_bridge_mcp.py"]
    }
  }
}
```

## Main HTTP Routes

- `GET /health`
- `GET /list/screens`
- `GET /list/windows`
- `GET /list/apps`
- `POST /see`
- `GET /snapshots/{snapshot_id}`
- `POST /click`
- `POST /screen/screenshot-region`
- `POST /screen/record-region`
- `POST /type`
- `POST /press`
- `POST /hotkey`
- `POST /drag`
- `POST /scroll`
- `POST /window/focus`
- `POST /window/get-monitor`
- `POST /window/move`
- `POST /window/move-to-monitor`
- `POST /window/resize`
- `POST /window/set-bounds`
- `POST /window/state`
- `POST /window/minimize`
- `POST /window/maximize`
- `POST /window/restore`
- `POST /app/launch`
- `POST /app/switch`

By default the local HTTP API does not require a key.

If you want to enable one manually:

```powershell
$env:DESKTOP_API_KEY = "change-me"
python .\desktop_control_api.py
```

When `DESKTOP_API_KEY` is set, send:

`X-API-Key: <your key>`

## Action Sequences

`POST /actions/run` can now mix interactive steps and capture steps in one call.

Example:

```powershell
Invoke-RestMethod `
  -Method Post `
  -Uri http://127.0.0.1:8000/actions/run `
  -ContentType "application/json" `
  -Body '{
    "steps": [
      {
        "action": "click",
        "params": {
          "target": {
            "snapshot_id": "snap_example",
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
  }'
```

## Computer-Use Best Practice

`POST /actions/run` now supports both:

- the older `steps` format
- the screenshot-first `actions` format used by modern computer-use harnesses

In `actions` mode, the bridge runs each action in order and returns the updated screenshot payload after the batch finishes.

The default response is now compact:

- a small per-step `results` list
- a flattened `capture` summary with `image_path` and `image_url`
- optional `computer_call_output`

If you want an even smaller response, set:

- `include_step_results: false`

Supported action types in `actions` mode:

- `click`
- `double_click`
- `scroll`
- `keypress`
- `type`
- `wait`
- `move`
- `drag`
- `screenshot`

Important rule for this bridge:

- if the model acted on a cropped active-window screenshot, pass that screenshot's `snapshot_id` back with the action batch so `x/y` are translated correctly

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

Click, wait, then return the next screenshot:

```powershell
$shot = Invoke-RestMethod `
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

Invoke-RestMethod `
  -Method Post `
  -Uri http://127.0.0.1:8000/actions/run `
  -ContentType "application/json" `
  -Body (@{
    snapshot_id = $shot.snapshot_id
    call_id = "call_example"
    actions = @(
      @{
        type = "click"
        x = 240
        y = 180
        button = "left"
      },
      @{
        type = "wait"
        seconds = 1.0
      }
    )
    capture_output = "screenshot"
    screenshot_mode = "active_window"
    include_screenshot_base64 = $true
  } | ConvertTo-Json -Depth 6)
```

The response includes:

- `results` for each executed action
- `capture` with the new screenshot or `see` result
- `computer_call_output` when `call_id` and screenshot base64 are present

## `see` Example

```powershell
Invoke-RestMethod `
  -Method Post `
  -Uri http://127.0.0.1:8000/see `
  -ContentType "application/json" `
  -Body '{"mode":"active_window","max_depth":4}'
```

## Default Screenshot Example

This now returns a tight crop of the foreground window:

```powershell
Invoke-RestMethod `
  -Method Post `
  -Uri http://127.0.0.1:8000/screen/screenshot `
  -ContentType "application/json" `
  -Body '{}'
```

The response includes a `snapshot_id`. If you pick `x/y` from that cropped image, pass the `snapshot_id` back into `click` so the bridge can translate those coordinates correctly.

To force a full virtual desktop capture:

```powershell
Invoke-RestMethod `
  -Method Post `
  -Uri http://127.0.0.1:8000/screen/screenshot `
  -ContentType "application/json" `
  -Body '{"mode":"desktop"}'
```

## Multi-Monitor Notes

`GET /list/screens` now returns richer metadata for each monitor, including:

- `is_primary`
- `work_area`
- `dpi_x` and `dpi_y`
- `scale_x` and `scale_y`
- `orientation`

Monitor `0` is the combined virtual desktop. Physical monitors start at `1`.

## Region Screenshot Example

```powershell
Invoke-RestMethod `
  -Method Post `
  -Uri http://127.0.0.1:8000/screen/screenshot-region `
  -ContentType "application/json" `
  -Body '{"left":2560,"top":0,"width":800,"height":600,"format":"png"}'
```

## Move A Window To Another Monitor

```powershell
Invoke-RestMethod `
  -Method Post `
  -Uri http://127.0.0.1:8000/window/move-to-monitor `
  -ContentType "application/json" `
  -Body '{
    "selector": { "title_contains": "Notepad" },
    "monitor": 2,
    "position": "center",
    "use_work_area": true
  }'
```

## Snapshot-Based Click Example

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
      element_id = "0/3/2"
    }
    button = "left"
  } | ConvertTo-Json)
```

## Notes

- The bridge is designed for local use on Windows.
- Keep it bound to `127.0.0.1`.
- You can turn on HTTP auth by setting `DESKTOP_API_KEY`, but it is off by default to match Peekaboo's local behavior.
- Multi-monitor setups are supported for monitor capture, region capture, and window placement.
- UI Automation coverage varies by app. Electron, Win32, WPF, browsers, and Office apps behave differently.
- For apps with weak UIA support, use screenshots plus coordinate fallback.
- PyAutoGUI failsafe is enabled by default.
