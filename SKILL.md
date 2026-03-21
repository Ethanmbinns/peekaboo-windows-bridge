---
name: peekaboo-windows-bridge
description: Use when an AI agent needs to control a local Windows PC through Peekaboo-Style Windows Bridge. Covers screenshot-first workflows, snapshot-relative clicks, compact batched actions, window state control, multi-monitor use, and safe fallback behavior.
---

# Peekaboo-Style Windows Bridge

Use this skill when you are controlling a Windows desktop through the local bridge in this repo.

Default assumption:

- the bridge is running locally on `http://127.0.0.1:8000`
- screenshots default to a tight crop of the active window
- `POST /actions/run` is the preferred control surface

## Core Rules

1. Use a screenshot-first loop.
2. Treat cropped screenshot coordinates as screenshot-local, not desktop-global.
3. Pass `snapshot_id` with any `x/y` derived from a screenshot.
4. Prefer one short action batch, then re-observe.
5. Prefer semantic window control over coordinate hacks.

If you ignore rule 3, you can misclick badly.

## Best Default Workflow

1. Capture the current view with `POST /actions/run` using `[{ "type": "screenshot" }]`.
2. Read the returned screenshot.
3. Decide on one or a few small actions.
4. Send them back through `POST /actions/run`.
5. Use the returned post-action capture to verify the result.
6. Repeat.

This is the stable pattern for browsers, CMS tools, desktop apps, and mixed UIA plus coordinate control.

## Why `snapshot_id` Matters

The bridge usually returns a cropped active-window screenshot, not a full desktop screenshot.

That means:

- plain `x/y` without `snapshot_id` are treated as desktop coordinates
- `x/y` with `snapshot_id` are treated as coordinates relative to the screenshot the model saw

Always send `snapshot_id` when clicking based on screenshot pixels.

Example:

```json
{
  "snapshot_id": "snap_abc123def456",
  "actions": [
    { "type": "click", "x": 240, "y": 180, "button": "left" }
  ]
}
```

## Preferred Endpoint

Use:

- `POST /actions/run`

This endpoint supports two payload styles:

- `actions`: preferred modern screenshot-first control flow
- `steps`: older scripted format

Prefer `actions` unless you specifically need the old format.

## `actions/run` Request Shape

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
  "include_screenshot_base64": false,
  "compact": true,
  "include_step_results": true
}
```

## Supported `actions`

- `screenshot`
- `click`
- `double_click`
- `move`
- `drag`
- `scroll`
- `keypress`
- `type`
- `wait`

Use small batches. Do not send long blind scripts.

## Response Shape

By default, `actions/run` returns a compact response:

- `snapshot_id`
- `capture`
- `results`
- optional `computer_call_output`

Important fields in `capture`:

- `image_url`
- `image_path`
- `bounds`
- `window`
- `mode`

If you want a smaller response:

- set `include_step_results` to `false`

## Screenshot-First Examples

### Get the current active-window screenshot

```json
{
  "actions": [
    { "type": "screenshot" }
  ],
  "capture_output": "screenshot",
  "screenshot_mode": "active_window",
  "compact": true,
  "include_step_results": false
}
```

### Click based on the screenshot you just saw

```json
{
  "snapshot_id": "snap_abc123def456",
  "actions": [
    { "type": "click", "x": 240, "y": 180, "button": "left" }
  ],
  "capture_output": "screenshot",
  "screenshot_mode": "active_window"
}
```

### Click, wait, verify

```json
{
  "snapshot_id": "snap_abc123def456",
  "actions": [
    { "type": "click", "x": 240, "y": 180, "button": "left" },
    { "type": "wait", "seconds": 1.0 }
  ],
  "capture_output": "screenshot",
  "screenshot_mode": "active_window"
}
```

## Typing Guidance

Use `type` for text input.

Important behavior:

- the bridge now prefers clipboard paste for multi-character strings when safe
- this is better for URLs, prompts, and longer text
- if clipboard use is not safe, it falls back to slower keystrokes

For URL bars or search boxes, `type` is preferred over many `keypress` calls.

Example:

```json
{
  "snapshot_id": "snap_abc123def456",
  "actions": [
    { "type": "click", "x": 300, "y": 52, "button": "left" },
    { "type": "type", "text": "https://example.com", "clear_first": true }
  ],
  "capture_output": "screenshot"
}
```

## Window Control

Prefer window APIs when the problem is really about window state or placement.

Useful routes:

- `POST /window/focus`
- `POST /window/get-monitor`
- `POST /window/move`
- `POST /window/resize`
- `POST /window/set-bounds`
- `POST /window/move-to-monitor`
- `POST /window/state`
- `POST /window/minimize`
- `POST /window/maximize`
- `POST /window/restore`

Use these instead of trying to click window chrome whenever possible.

## Multi-Monitor Rules

- monitor `0` means the combined virtual desktop
- monitor `1+` are physical monitors
- `screenshot(mode="monitor", monitor=N)` captures a specific monitor
- `screenshot_region(...)` uses absolute desktop coordinates
- windows can be moved between monitors semantically

If you are working from a window crop, keep using `snapshot_id` even on multi-monitor systems.

## When To Use `see`

Use `POST /see` when you need:

- a screenshot plus a UI Automation tree
- semantic element inspection
- `element_id`-based interaction

Use `actions/run` with screenshot capture when you mainly need visual control and verification.

## Selection Priority

Prefer targets in this order:

1. `snapshot_id + element_id`
2. `snapshot_id + automation_id`
3. `snapshot_id + name`
4. `snapshot_id + x/y`
5. desktop `x/y` only as a fallback

## Failure Recovery

If a click misses:

1. get a fresh screenshot
2. confirm the window did not move or resize
3. verify you used the latest `snapshot_id`
4. retry with a smaller action batch

If text is mangled:

1. refocus the input
2. use `type` rather than repeated `keypress`
3. prefer `clear_first`
4. verify with a new screenshot

If the wrong monitor or window is active:

1. use window routes first
2. then capture a new screenshot
3. only then resume clicking

## Safety

- never run long blind action chains
- use one risky action at a time
- re-observe after deletes, closes, form submits, or navigation
- prefer compact responses to keep context small

## Minimal Mental Model

Think of the bridge like this:

- screenshot gives the model eyes
- `snapshot_id` keeps screenshot coordinates honest
- `actions/run` is the main action loop
- window APIs handle layout and state
- every meaningful action should be followed by a new observation
