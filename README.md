# Peekaboo-Style Windows Bridge v2

Peekaboo-Style Windows Bridge v2 is an MCP-first local Windows automation bridge for AI agents.

The v2 design is built around six commands:

- `observe`
- `act`
- `window`
- `app`
- `clipboard`
- `file`

The default workflow is session-based and screenshot-first:

1. call `observe`
2. inspect the returned image
3. call `act` against that session
4. use the post-action capture to verify the result

This avoids the old “cropped window screenshot but desktop-relative click” bug class by making observation-local coordinates the default.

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

Main routes:

- `POST /observe`
- `POST /act`
- `POST /window`
- `POST /app`
- `POST /clipboard`
- `POST /file`

The API is open by default on localhost. If you set `DESKTOP_API_KEY`, send it as `X-API-Key`.

## Run The MCP Server

```powershell
python .\windows_bridge_mcp.py
```

Example MCP config:

```json
{
  "mcpServers": {
    "windows-bridge-v2": {
      "command": "python",
      "args": ["C:\\Users\\ethan\\Desktop\\desktop-use\\windows_bridge_mcp.py"]
    }
  }
}
```

## Quick Example

First observe:

```powershell
Invoke-RestMethod `
  -Method Post `
  -Uri http://127.0.0.1:8000/observe `
  -ContentType "application/json" `
  -Body '{"scope":"active_window"}'
```

Then act in that session:

```powershell
Invoke-RestMethod `
  -Method Post `
  -Uri http://127.0.0.1:8000/act `
  -ContentType "application/json" `
  -Body '{
    "session_id": "session_example",
    "actions": [
      { "type": "click", "x": 240, "y": 180 },
      { "type": "wait", "seconds": 1.0 }
    ]
  }'
```

Richer observation and semantic targeting:

```powershell
Invoke-RestMethod `
  -Method Post `
  -Uri http://127.0.0.1:8000/observe `
  -ContentType "application/json" `
  -Body '{
    "scope":"active_window",
    "include_ocr": true,
    "include_elements": true,
    "include_clickable_candidates": true,
    "include_regions": true,
    "include_summary": true,
    "browser_mode": true
  }'
```

```powershell
Invoke-RestMethod `
  -Method Post `
  -Uri http://127.0.0.1:8000/act `
  -ContentType "application/json" `
  -Body '{
    "session_id": "session_example",
    "actions": [
      { "type": "click_text", "text": "Publish", "match": "exact" },
      { "type": "wait_for_text", "text": "Update", "timeout": 8 }
    ]
  }'
```

## What v2 Adds

- session-based observation context
- observation-local coordinates by default
- built-in OCR with bounding boxes, confidence, and line/block ids
- merged discoverable elements, clickable candidates, regions, and summaries
- Chrome-aware browser mode and tab focusing
- semantic action types such as `click_text`, `type_into_text_near`, and `wait_for_text`
- compact normalized responses
- window state control
- app lifecycle control
- plain-text and HTML clipboard support
- user-level file operations

## Canonical AI Guide

The full AI/operator guide lives in [SKILL.md](./SKILL.md).

That file is the canonical source for:

- exact tool signatures
- every command example
- browser and CMS workflows
- multi-monitor guidance
- failure recovery
- anti-patterns

Use `SKILL.md` for agents. Keep this README for humans.
