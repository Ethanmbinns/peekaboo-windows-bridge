from __future__ import annotations

import re
from typing import Any

import pyautogui

from windows_bridge.uia import flatten_tree, snapshot_from_hwnd
from windows_bridge.utils import safe_call


def is_chrome_window(window: dict[str, Any] | None) -> bool:
    if not window:
        return False
    process_name = str(window.get("process_name") or "").lower()
    exe = str(window.get("exe") or "").lower()
    title = str(window.get("title") or "").lower()
    return "chrome" in process_name or "chrome.exe" in exe or title.endswith(" - google chrome")


def _strip_title_suffix(title: str) -> str:
    for suffix in (" - Google Chrome", " - Chrome"):
        if title.endswith(suffix):
            return title[: -len(suffix)]
    return title


def _text_value(node: dict[str, Any]) -> str:
    return str(node.get("value") or node.get("name") or "").strip()


def _node_to_element(node: dict[str, Any], source: str = "browser") -> dict[str, Any]:
    role = str(node.get("control_type") or "").strip().lower() or "unknown"
    value = str(node.get("value") or "").strip() or None
    name = str(node.get("name") or value or "").strip()
    clickable_roles = {"button", "hyperlink", "tabitem", "menuitem", "splitbutton"}
    editable_roles = {"edit", "document"}
    return {
        "id": f"{source}:{node.get('element_id', node.get('id', '')) or name or role}",
        "source": source,
        "role": role,
        "name": name,
        "value": value,
        "bounds": node.get("bounds"),
        "confidence": 1.0,
        "clickable": role in clickable_roles,
        "editable": role in editable_roles,
        "enabled": bool(node.get("enabled", True)),
        "visible": bool(node.get("visible", True)),
        "parent_id": None,
        "region_id": None,
        "coordinate_space": "screen",
        "target": {
            "element_id": node.get("element_id"),
            "automation_id": node.get("automation_id"),
            "name": name or None,
            "control_type": node.get("control_type"),
        },
    }


def _detect_url(nodes: list[dict[str, Any]]) -> str | None:
    for node in nodes:
        auto = str(node.get("automation_id") or "").lower()
        value = _text_value(node)
        if not value:
            continue
        if "address" in auto or "search" in auto:
            return value
        if value.startswith(("http://", "https://", "www.")):
            return value
    return None


def _tab_elements(nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [_node_to_element(node) for node in nodes if str(node.get("control_type") or "").lower() == "tabitem" and node.get("bounds")]


def extract_browser_metadata(window: dict[str, Any] | None, tree: dict[str, Any] | None) -> dict[str, Any]:
    if not is_chrome_window(window):
        return {
            "supported": False,
            "reason": "Browser mode currently supports Google Chrome windows only.",
            "app": None,
            "page_title": None,
            "current_url": None,
            "scroll": None,
            "iframes": [],
            "tab_count": 0,
            "active_tab_title": None,
            "elements": [],
        }
    nodes = flatten_tree(tree) if tree else []
    active_tab_title = None
    page_title = _strip_title_suffix(str(window.get("title") or "").strip()) or None
    tabs = _tab_elements(nodes)
    if tabs:
        active_tab_title = tabs[0]["name"] or page_title
        page_title = active_tab_title or page_title
    url = _detect_url(nodes)
    browser_elements: list[dict[str, Any]] = []
    for node in nodes:
        role = str(node.get("control_type") or "").lower()
        if role not in {"button", "hyperlink", "edit", "tabitem", "document"}:
            continue
        element = _node_to_element(node)
        if element["name"] or element["value"]:
            browser_elements.append(element)
    return {
        "supported": True,
        "reason": None,
        "app": "chrome",
        "page_title": page_title,
        "current_url": url,
        "scroll": {"x": 0, "y": 0},
        "iframes": [],
        "tab_count": len(tabs),
        "active_tab_title": active_tab_title or page_title,
        "elements": browser_elements,
    }


def _tab_matches(tab: dict[str, Any], *, title_contains: str | None, title_regex: str | None) -> bool:
    name = str(tab.get("name") or "")
    if title_contains and title_contains.lower() not in name.lower():
        return False
    if title_regex and re.search(title_regex, name, flags=re.IGNORECASE) is None:
        return False
    return True


def focus_chrome_tab(window: dict[str, Any], selector: dict[str, Any]) -> dict[str, Any]:
    tree = snapshot_from_hwnd(int(window["hwnd"]), max_depth=4)
    browser = extract_browser_metadata(window, tree)
    if not browser["supported"]:
        raise RuntimeError(browser["reason"] or "Browser mode is not available for this window.")
    title_contains = selector.get("title_contains")
    title_regex = selector.get("title_regex")
    url_contains = selector.get("url_contains")
    if url_contains and browser.get("current_url") and url_contains.lower() in str(browser["current_url"]).lower():
        return browser
    tabs = [item for item in browser["elements"] if item["role"] == "tabitem"]
    for tab in tabs:
        if not _tab_matches(tab, title_contains=title_contains, title_regex=title_regex):
            continue
        bounds = tab["bounds"]
        pyautogui.click(int(bounds["center_x"]), int(bounds["center_y"]))
        return browser
    raise RuntimeError("No Chrome tab matched the provided selector.")


def browser_metadata_for_window(window: dict[str, Any] | None, *, tree: dict[str, Any] | None = None) -> dict[str, Any] | None:
    if not is_chrome_window(window):
        return None
    if tree is None and window is not None:
        tree = safe_call(lambda: snapshot_from_hwnd(int(window["hwnd"]), max_depth=4), None)
    return extract_browser_metadata(window, tree)
